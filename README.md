# Codex 專案建立器

在這個倉庫開啟 Codex，就能用繁體中文描述新專案。主代理負責釐清需求、準備專案規則及驗收，`initial_agent` 依核准的規格建立骨架和環境。新專案只帶走選定的審查角色，搬到另一台電腦仍能使用相對路徑找到它們。

## 接收者第一次使用

1. 先取得私人倉庫的讀取權限。準備 Git、Python 3.11 以上與支援專案角色及 `config/read` 的 Codex CLI，使用自己的登入方式。工具只使用 Python 標準函式庫。在 macOS 上以 Codex CLI 0.180.0 驗證。
2. 在 GitHub 的 Code 選單複製倉庫 URL，在終端機執行下列指令。第一個檢查只讀取檔案，不啟動 Codex。

```sh
git clone "https://github.com/Alex5025/codex-project-creator.git" codex-project-creator
cd codex-project-creator
python3 scripts/check-project-agents.py . --files-only
python3 scripts/enable-agents.py --list
```

3. 閱讀 [主代理規則](AGENTS.md)、[專案設定](.codex/config.toml) 和 [角色檔](.codex/global-agents/)。確認內容後在此目錄執行 `codex`，由你決定是否信任這個目錄。若使用隔離的 `CODEX_HOME`，檢查和開啟 Codex 時使用同一環境。工具不會替你變更全域信任。
4. 另開終端機，回到倉庫根目錄執行下列指令。預期先看到 23 個角色通過檔案檢查，再看到專案層、啟用值、來源及路徑均已核對。這只驗證設定，沒有逐一執行各角色。

```sh
python3 scripts/check-project-agents.py .
```

5. 在建立器的 Codex 對話中試用下面的需求。把路徑換成自己的空白位置。新專案的信任與建立器分開處理。

> 幫我在 ~/Projects/hello-cli 建立一個 Python 3.11 命令列專案。輸入名字後印出問候語。請建立專案專屬 AGENTS.md，選用 testing_reviewer，先核對代理載入，再委派 initial_agent 建立骨架。完成後測試正常與空白輸入，列出實際調用的角色。不安裝額外套件，不上傳遠端。

完成後在新專案目錄開啟新的 Codex 工作階段。若要與團隊分享，將該專案的 `AGENTS.md`、`.codex/config.toml` 及選定的 `.codex/global-agents/*.toml` 一起提交。

## 將角色加入已有專案

主代理會先為目標撰寫規則。也可以手動在目標的 `AGENTS.md` 列出角色和分工，例如「由 testing_reviewer 審查測試，由 security_reviewer 檢查外部輸入」。保留已有內容，再從本倉庫根目錄執行下列指令。

```sh
target="$HOME/Projects/hello-cli"
python3 scripts/enable-agents.py "$target" testing_reviewer security_reviewer
python3 scripts/enable-agents.py "$target" testing_reviewer security_reviewer --apply
python3 scripts/check-project-agents.py "$target" --files-only
python3 scripts/check-project-agents.py "$target"
```

1. 第一行啟用指令預覽新增檔案，第二行才寫入。相同內容可重跑，遇到同名但內容不同、停用中的 agents 或目標角色目錄為符號連結時會停止。先檢查差異，保留自訂內容。
2. 角色以實體檔案複製，既有 TOML 保留原內容，缺少的登記附加在末尾。內容沒有自動同步。更新建立器後，已建立的專案仍沿用原版本。
3. `initial_agent` 留在建立器中。需要建立骨架時，回到建立器工作階段分派。任務名稱可以自行命名，實際角色名稱必須來自 `--list`。
4. 只有靜態檢查通過時，仍需讓接收者確認目標的專案信任。若顯示「專案層已停用」，檢查當前根目錄、Codex 使用的設定目錄與信任狀態。若顯示「來源不符」，檢查上層設定、角色覆寫及檔案位置。

## 可攜範圍

| 序號 | 內容 | 用途 |
|---|---|---|
| 1 | [AGENTS.md](AGENTS.md) | 主代理的需求、規劃、初始化分工及驗收流程 |
| 2 | [專案建立角色](AGENTS.md#5-子代理調用清單) | 1 個初始化代理與 15 個技術審查代理 |
| 3 | [其他角色](AGENTS.md#6-其他可用角色) | Apple 行事曆、提醒事項、備忘錄、Google 行事曆、Notion、英文學習、英文訂正 |
| 4 | [啟用工具](scripts/enable-agents.py)與[驗證工具](scripts/check-project-agents.py) | 選擇角色、預覽、寫入、核對 Codex 實際生效的設定 |

主代理依角色用途與使用者授權分派。Codex 內建角色、模型、登入、個人對話、記憶、信任清單、憑證、外掛、MCP 及私人服務資料不隨倉庫移轉。Apple 行事曆與提醒事項需要接收者提供相容的 EventKit CLI，Apple 備忘錄需本機權限或能用的連線，Google Calendar 與 Notion 需各自授權。未提供工具時仍可用專案建立流程。英文學習角色沒有預設的私人筆記位置。

## 回歸測試

```sh
python3 -B -m unittest discover -s tests -v
```

測試會在暫存目錄建立獨立的目標和 Codex 設定，檢查預覽、重跑、保留自訂內容、錯誤登記、符號連結及信任前後的載入結果。沒有 Codex CLI 時會略過實際載入測試。
