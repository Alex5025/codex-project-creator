#!/usr/bin/env python3
"""將所選角色加入已有 AGENTS.md 的專案。預設僅預覽，不涉及全域信任。"""

import argparse
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import tomllib


ROOT = Path(__file__).resolve().parents[1]
FOLDER = "global-agents"


def regular(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"拒絕操作連結或非一般檔案 {path}")


def catalogue():
    directory = ROOT / ".codex"
    if directory.is_symlink() or (directory / FOLDER).is_symlink():
        raise ValueError("來源角色必須存放在倉庫內的實體目錄")
    config = directory / "config.toml"
    regular(config)
    agents = tomllib.loads(config.read_text(encoding="utf-8"))["agents"]
    roles = {}
    for name, entry in agents.items():
        if not isinstance(entry, dict):
            continue
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
            raise ValueError(f"不支援的角色名 {name}")
        path = directory / FOLDER / (name.replace("_", "-") + ".toml")
        if entry.get("config_file") != path.relative_to(directory).as_posix():
            raise ValueError(f"{name} 來源路徑不符")
        regular(path)
        data = path.read_bytes()
        role = tomllib.loads(data.decode("utf-8"))
        if role.get("name") != name or not role.get("developer_instructions", "").strip():
            raise ValueError(f"{name} 來源檔內容不符")
        roles[name] = (path.name, data, role["description"])
    return roles


def plan(root, names, roles):
    if not root.is_dir() or root == ROOT or root.is_relative_to(ROOT / ".codex"):
        raise ValueError("請指定獨立存在的目標專案根目錄")
    instructions = root / "AGENTS.md"
    regular(instructions)
    if not instructions.exists():
        raise ValueError("請先由主代理撰寫目標專案的 AGENTS.md，列出角色名稱和分工")
    rules = instructions.read_text(encoding="utf-8")
    directory = root / ".codex"
    for item in (directory, directory / FOLDER):
        if item.is_symlink() or (item.exists() and not item.is_dir()):
            raise ValueError(f"拒絕寫入連結或非目錄 {item}")
    config = directory / "config.toml"
    regular(config)
    previous = config.read_bytes() if config.exists() else None
    text = (previous or b"").decode("utf-8")
    document = tomllib.loads(text)
    agents = document.get("agents", {})
    if not isinstance(agents, dict) or ("agents" in document and agents.get("enabled") is not True):
        raise ValueError("現有 agents 未明確啟用，請審閱後自行整合")
    additions = [] if "agents" in document else ["[agents]\nenabled = true"]
    copies = []
    for name in dict.fromkeys(names):
        if name not in roles:
            raise ValueError(f"未知角色 {name}，請使用 --list 查詢")
        if name == "initial_agent":
            raise ValueError("initial_agent 已由建立器提供，請在建立器中執行初始化")
        if not re.search(rf"(?<![a-zA-Z0-9_]){name}(?![a-zA-Z0-9_])", rules):
            raise ValueError(f"請先在 AGENTS.md 說明 {name} 的分工")
        filename, contents, _ = roles[name]
        relative = f"{FOLDER}/{filename}"
        target = directory / relative
        regular(target)
        if target.exists():
            if target.read_bytes() != contents:
                raise ValueError(f"{target} 已有不同內容，保留原檔")
        else:
            copies.append((target, contents))
        if name in agents:
            entry = agents[name]
            if not isinstance(entry, dict) or entry.get("config_file") != relative:
                raise ValueError(f"{name} 已指向其他設定，請先人工核對")
        else:
            additions.append(f'[agents.{name}]\nconfig_file = "{relative}"')

    updated = previous
    if additions:
        text += ("\n\n" if text else "") + "\n\n".join(additions) + "\n"
        tomllib.loads(text)
        updated = text.encode("utf-8")
    return config, previous, updated, copies


def apply(config, previous, updated, copies):
    # 先排除整批衝突，再寫入角色。最後才更新登記，可安全重試部分完成的工作。
    if copies:
        copies[0][0].parent.mkdir(parents=True, exist_ok=True)
    for target, contents in copies:
        with target.open("xb") as stream:
            stream.write(contents)
    if updated == previous:
        return
    config.parent.mkdir(exist_ok=True)
    if previous is None:
        with config.open("xb") as stream:
            stream.write(updated)
        return
    with tempfile.NamedTemporaryFile(dir=config.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(updated)
    try:
        regular(config)
        if config.read_bytes() != previous:
            raise ValueError("設定已在操作期間變更，請重新預覽")
        os.chmod(temp, stat.S_IMODE(config.stat().st_mode))
        os.replace(temp, config)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="列出建立器內的自訂角色")
    parser.add_argument("--apply", action="store_true", help="實際寫入目標，預設只預覽")
    parser.add_argument("root", nargs="?", type=Path, help="目標根目錄")
    parser.add_argument("roles", nargs="*", help="一個或多個角色名稱")
    args = parser.parse_args()
    roles = catalogue()
    if args.list:
        if args.root or args.apply:
            parser.error("--list 請單獨使用")
        for name, (_, _, description) in roles.items():
            print(name, "（建立器專用）" if name == "initial_agent" else "", description)
        return
    if not args.root or not args.roles:
        parser.error("請提供目標根目錄與至少一個角色")
    root = args.root.expanduser().resolve(strict=True)
    config, previous, updated, copies = plan(root, args.roles, roles)
    print("目標", str(root).replace(str(Path.home()), "~"))
    for target, _ in copies:
        print("新增", target.relative_to(root))
    if previous != updated:
        print("更新" if previous is not None else "新增", config.relative_to(root))
    if not copies and previous == updated:
        print("內容相符，無須改動。")
    elif args.apply:
        apply(config, previous, updated, copies)
        print("角色已寫入。請執行 check-project-agents.py 檢查實際載入。")
    else:
        print("只預覽，尚未寫入。確認後在同一指令加上 --apply。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("無法啟用。 " + str(error).replace(str(Path.home()), "~"), file=sys.stderr)
        sys.exit(1)
