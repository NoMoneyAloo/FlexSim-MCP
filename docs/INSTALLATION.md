# Windows 安裝與維護

本版適用於 Windows 11 x64 與 FlexSim 2027.0.4。實測 Python 3.14.10、Codex CLI 0.177.4、mcp 1.30.0、Pydantic 2.14.4。完整依賴見 requirements.lock。

## 更新到 0.4.0

保留未儲存的工作。使用 Git 取得新版，或下載 [v0.4.0 原始碼 ZIP](https://github.com/NoMoneyAloo/FlexSim-MCP/archive/refs/tags/v0.4.0.zip)，將解壓後含 install.bat 的目錄內容更新至原安裝位置。保留本機 .venv、.git 與私人檔案。執行 install.bat 以同步操作指引。

安裝器沿用 0.3.1。程式更新後完整退出並重開 Codex。doctor.bat 應列出 109 個工具。從捷徑或 start.bat 另開可信副本，連線後查 `flexsim_get_capabilities`，確認 `server_build` 和 `bridge_build` 均為 0.4.0、`bridge_version` 為 11，`rack_dimensions`、`geometry`、`storage_contents`、`layout`、`storage_grid`、`guideways`、`flow_assign_labels`、`flow_label_decision`、`script_edit` 和 `flow_graph` 均為 true。`resource_edits` 仍列出 20 個操作。保留舊版視窗及未儲存模型，新的倉儲與軌道工具需使用新版視窗。

## 安裝或更新

執行 install.bat 即會尋找可用的 64 位 Python 3.12 至 3.14，驗證或建立專案虛擬環境，安裝鎖定依賴並執行 pip check。其他 Python 小版本尚未做完整實機驗收。需能連到套件來源並已安裝及授權 FlexSim 2027。配置使用目前使用者帳號。

- scripts/configure.py 依 [Codex MCP 文件](https://developers.openai.com/codex/mcp) 及本機 CLI 說明，以隔離的 CODEX_HOME 執行 codex mcp add flexsim，核對輸出後才合併設定。原設定先以 config.toml.flexsim.時間.bak 備份，其他設定維持原位。
- Skill 來源為 skills/flexsim，安裝至使用者家目錄的 .agents/skills/flexsim。符合 [Codex Skills](https://developers.openai.com/codex/skills) 的個人探索位置。本機透過 skills/list 讀到已啟用的 user 範圍技能。
- 使用者桌面建立 FlexSim MCP 2027.lnk，指向 start.bat。不同來源的同名捷徑、Skill 或 MCP 設定會保留並報告衝突。安裝所有權記錄在 CODEX_HOME 下的 flexsim-mcp.install.json。
- 實際啟動器依安裝登錄偵測程式，為每次啟動在 %LOCALAPPDATA%\FlexSimMCP\sessions 下建立獨立的受保護目錄並產生固定啟動腳本。更新 Bridge 後請在保存變更後使用捷徑啟動新視窗。既有實例保留啟動當時的版本。

## 檢查

用 doctor.bat 看 registered、skill、tools、processes 和 instances。已安裝但沒有開啟模型時，offline 會提示如何啟動。診斷包含檔案路徑，不宜直接公開。CLI 可使用 `codex mcp get flexsim`，應指向本專案 .venv 與 run.py。新安裝後開新對話。如工作階段尚未刷新，可重開 Codex。一般工具授權由 Codex 管理，不會自動放寬全域權限。

## 移除

先保留工作中模型和需要的備份。於專案目錄執行 `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\uninstall.ps1`。移除腳本只處理本次加入且未遭外部變更的設定區段、Skill 和捷徑。安全起見保留專案、.venv、備份、歷史和模型，已啟動 Bridge 隨對應的 FlexSim 實例結束。
