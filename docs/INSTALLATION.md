# Windows 安裝與維護

本機部署於 `D:\Projects\FlexSim-MCP`。Autodesk FlexSim 位於 `D:\AutoDesk\FlexSim 2027\program\flexsim.exe`。基礎 Python 是 D:\anaconda\python.exe 3.14.10，獨立環境為專案 .venv。未修改 IE 或基礎環境。未變更 FlexSim 安裝目錄。實測 Codex CLI 0.177.4、mcp 1.30.0、Pydantic 2.14.4。完整依賴見 requirements.lock。

## 更新到 0.3.1

保留未儲存的工作。請在原安裝目錄更新程式、bridge、scripts 與 skills 等版本檔案，再執行 install.bat。勿以 ZIP 取代本機 .venv、.git 或私人檔案。重新開啟 Codex 對話並從捷徑另開 FlexSim，舊視窗保留原 Bridge。doctor.bat 應列出 93 個工具。連接後以 flexsim_get_capabilities 確認 bridge_version 為 5、model_inspection 為 true，以及 resource_edits 列出 13 個編輯操作。若仍是 Bridge 4，舊視窗可讀取四類資源，編輯需要從新版捷徑另開視窗。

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
