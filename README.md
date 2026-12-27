# FlexSim MCP 本機建模助手

透過 Codex 在本機操作 FlexSim，建立產線、配置倉儲與 Process Flow、執行模擬並核對結果。Codex 以 stdio 啟動 Python MCP 服務，再透過 Bridge 與 FlexSim 通訊。

[更新日誌與下載（GitHub Releases）](https://github.com/NoMoneyAloo/FlexSim-MCP/releases) · [安裝與移除](docs/INSTALLATION.md) · [指令範例](docs/USAGE.md) · [工具清單](docs/TOOLS.md)

## 開始使用

適用 Windows 11 x64 與 Autodesk FlexSim 2027.0.4（27.0.4.456），已使用 Codex CLI 0.177.4 驗證。

首次安裝或升級時，將專案放到固定目錄，執行 `install.bat`，再完整退出並重開 Codex。可用 `doctor.bat` 檢查執行環境與連線。

## 怎麼用

1. 開啟桌面的 **FlexSim MCP 2027** 捷徑，或執行本目錄的 `start.bat`。在該視窗開啟模型或新增空白模型。
2. 在 Codex 開新對話，輸入「連接flexsim，並且在這裡建模」。若出現工具授權，按實際要做的操作確認。
3. 核對目標後直接說出建模或模擬需求。多視窗請指定檔案名稱或路徑。先確認模型時間單位，再設定秒數。

既有的原生 FlexSim 視窗若未在啟動時載入 Bridge，只能列出程序。請先保留未存修改，再由捷徑開啟需要操作的檔案。不要把同一模型同時在兩個視窗編輯。MCP 可重連已載入 Bridge 的視窗，不要求每天貼腳本、手動執行 Python 或重新安裝。

要保留原始模型時，請在工作副本上操作。載入模型可能觸發其中的程式，請只開啟信任的檔案。可用 `flexsim_get_capabilities` 確認目前連線支援的操作。

## 文件

[倉儲配置](skills/flexsim/references/storage.md) · [建模案例](docs/SCENARIOS.md) · [測試結果](docs/TEST_REPORT.md) · [故障排除](docs/TROUBLESHOOTING.md) · [可行性](docs/FEASIBILITY.md) · [技術架構](docs/ARCHITECTURE.md) · [後續擴充](docs/ROADMAP.md) · [Skill](skills/flexsim/SKILL.md)
