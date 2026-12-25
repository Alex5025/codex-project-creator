#!/usr/bin/env python3
"""檢查專案代理設定及 Codex 實際載入結果，不變更信任或執行代理。需要 Python 3.11+。"""

import argparse
import json
import re
import signal
import subprocess
import sys
import tomllib
from pathlib import Path


def read_config(root):
    # 只取 config/read，不開啟對話，不輸出含其他專案或憑證的完整回應。
    messages = [
        {"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "project_check", "version": "1.0"}
        }},
        {"method": "initialized"},
        {"id": 2, "method": "config/read", "params": {"includeLayers": True, "cwd": str(root)}},
    ]

    def timed_out(*_):
        raise TimeoutError("等待 Codex 回應超過 20 秒")

    with subprocess.Popen(
        ["codex", "--strict-config", "app-server", "--stdio"], cwd=root, text=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as proc:
        signal.signal(signal.SIGALRM, timed_out)
        signal.alarm(20)
        try:
            # 分別等候啟動和讀回完成，提前關閉標準輸入會中止請求。
            for message in messages:
                proc.stdin.write(json.dumps(message) + "\n")
                proc.stdin.flush()
                if "id" not in message:
                    continue
                for line in proc.stdout:
                    reply = json.loads(line)
                    if reply.get("id") != message["id"]:
                        continue
                    if "error" in reply:
                        raise ValueError(reply["error"]["message"])
                    if message["method"] == "config/read":
                        return reply["result"]
                    break
                else:
                    raise ValueError("Codex 未回應，請檢查 CLI 版本及設定。")
        finally:
            signal.alarm(0)
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()


def check(root, files_only=False):
    folder = root / ".codex"
    for path in (root / "AGENTS.md", folder, folder / "config.toml", folder / "global-agents"):
        if path.is_symlink():
            raise ValueError(f"可攜專案不應依賴外部連結 {path}")
    rules = (root / "AGENTS.md").read_text(encoding="utf-8")
    agents = tomllib.loads((folder / "config.toml").read_text(encoding="utf-8")).get("agents", {})
    if agents.get("enabled") is not True:
        raise ValueError("專案未明確啟用 agents.enabled")
    roles = {name: cfg for name, cfg in agents.items() if isinstance(cfg, dict)}
    if not roles:
        raise ValueError("專案未登記角色")
    if root == Path(__file__).resolve().parents[1] and "initial_agent" not in roles:
        raise ValueError("建立器缺少 initial_agent")
    assigned = set(re.findall(r"`([a-z_]+_reviewer)`", rules))
    missing = assigned.difference(roles)
    if missing:
        raise ValueError("規則列出的審查角色未登記。" + "、".join(sorted(missing)))
    if root == Path(__file__).resolve().parents[1]:
        registered = {cfg.get("config_file") for cfg in roles.values()}
        available = {p.relative_to(folder).as_posix() for p in (folder / "global-agents").glob("*.toml")}
        if registered != available or len(registered) != len(roles):
            raise ValueError("建立器角色清單與實體檔不一致")
    for name, cfg in roles.items():
        if not re.search(rf"(?<![a-zA-Z0-9_]){re.escape(name)}(?![a-zA-Z0-9_])", rules):
            raise ValueError(f"AGENTS.md 未說明 {name} 的分工")
        if not cfg.get("config_file"):
            raise ValueError(f"{name} 缺少 config_file")
        file = folder / cfg["config_file"]
        if file.is_symlink() or not file.resolve().is_relative_to(folder.resolve()):
            raise ValueError(f"{name} 角色檔必須隨專案提供")
        role = tomllib.loads(file.read_text(encoding="utf-8"))
        if role.get("name") != name or not role.get("developer_instructions", "").strip():
            raise ValueError(f"角色名稱或指令不符，請檢查 {file}")
    print(f"{root.name} 檔案檢查通過，已登記 {len(roles)} 個角色。", flush=True)
    if files_only:
        print("僅檢查檔案，未驗證 Codex 實際載入。")
        return
    data = read_config(root)
    layer = next((item for item in data.get("layers") or []
                  if item["name"].get("type") == "project"
                  and Path(item["name"]["dotCodexFolder"]).resolve() == folder.resolve()), None)
    if not layer:
        raise ValueError("Codex 找不到目標專案層")
    if layer.get("disabledReason"):
        raise ValueError("專案層已停用。 " + layer["disabledReason"])
    effective = data["config"].get("agents") or {}
    if effective.get("enabled") is not True:
        raise ValueError("agents.enabled 未生效")
    fields = ["agents.enabled"]
    for name, cfg in roles.items():
        actual = (effective.get(name) or {}).get("config_file")
        if not actual or not (folder / cfg["config_file"]).samefile(actual):
            raise ValueError(f"{name} 的實際設定檔不符")
        fields.append(f"agents.{name}.config_file")
    for key in fields:
        if data["origins"].get(key, {}).get("name") != layer["name"]:
            raise ValueError(f"{key} 的生效來源並非目標專案")
    print(f"{root.name} 專案層、啟用值、角色來源與路徑均已核對。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="要驗證的專案根目錄")
    parser.add_argument("--files-only", action="store_true", help="只讀檔案，不啟動 Codex")
    args = parser.parse_args()
    try:
        check(args.root.expanduser().resolve(strict=True), args.files_only)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        print("驗證失敗。 " + str(error).replace(str(Path.home()), "~"), file=sys.stderr)
        sys.exit(1)
