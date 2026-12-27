# FlexSim MCP 本機建模助手

透過 Codex 在本機操作 FlexSim，建立產線、配置倉儲與 Process Flow、執行模擬並核對結果。Codex 以 stdio 啟動 Python MCP 服務，再透過 Bridge 與 FlexSim 通訊。

[更新日誌與下載（GitHub Releases）](https://github.com/NoMoneyAloo/FlexSim-MCP/releases) · [安裝與移除](docs/INSTALLATION.md) · [指令範例](docs/USAGE.md) · [工具清單](docs/TOOLS.md)

## 開始使用

適用 Windows 11 x64 與 Autodesk FlexSim 2027.0.4（27.0.4.456），已使用 Codex CLI 0.177.4 驗證。

首次安裝或升級時，將專案放到固定目錄，執行 `install.bat`，再完整退出並重開 Codex。可用 `doctor.bat` 檢查執行環境與連線。

## 每天怎麼用

1. 開啟桌面的 **FlexSim MCP 2027** 捷徑，或執行本目錄的 `start.bat`。在該視窗開啟模型或新增空白模型。也能將已信任的 .fsm 拖放至 start.bat。
2. 在 Codex 開新對話，輸入「使用 FlexSim 技能列出能連線的視窗、模型路徑與時間，先不要修改」。若出現工具授權，按實際要做的操作確認。
3. 核對目標後直接說出建模或模擬需求。多視窗請指定檔案名稱或路徑。先確認模型時間單位，再設定秒數。

既有的原生 FlexSim 視窗若未在啟動時載入 Bridge，只能列出程序。請先保留未存修改，再由捷徑開啟需要操作的檔案。不要把同一模型同時在兩個視窗編輯。MCP 可重連已載入 Bridge 的視窗，不要求每天貼腳本、手動執行 Python 或重新安裝。

要保留原始模型時，請在工作副本上操作。載入模型可能觸發其中的程式，請只開啟信任的檔案。可用 `flexsim_get_capabilities` 確認目前連線支援的操作。

## 已驗證的產線

Source1 → Queue1 → Processor1 → Processor2 → Processor3 → Sink1。首件於時間 0 到達，每 10 秒一件。暖機 0、模擬 28,800 秒。

| 加工時間（秒） | Sink 完工數 | 實測件／小時 | 最忙加工站 |
|---|---:|---:|---|
| 10、15、20 | 1,438 | 179.75 | Processor3 |
| 10、15、12 | 1,918 | 239.75 | Processor2 |
| 10、18、12，由 Codex 自然語言修改 | 1,598 | 199.75 | 18 秒站為理論限制 |

另存模型不會保存完整模擬檢查點，重開後時間為 0。可查閱[實測摘要](docs/TEST_REPORT.md#驗收摘要)。

## 使用邊界

- 頂層 39 種類別支援放置。Source、Queue、Processor、Sink 另支援一般物流連線、數值屬性、純量標籤、統計及小型 Global Tables。可讀寫的 Trigger 和程式欄位見[腳本操作指引](skills/flexsim/references/flexscript.md)。沒有任意指令執行入口，也無法自動讀取編譯器歷史訊息。
- 修改會直接影響執行中的模型。一般編輯不自動覆寫模型檔。若需要另存，明確要求另存至新檔，FlexSim 會改變目前存檔位置，後續需重新選取實例。原值紀錄無法替代完整模型備份。
- 只使用信任的模型和自訂程式碼。Reset 和 Run 可能觸發該模型原本的程式。每次寫入完成後檢查回讀。逾時先查狀態，不要直接重試。

## 文件

[倉儲配置](skills/flexsim/references/storage.md) · [建模案例](docs/SCENARIOS.md) · [測試結果](docs/TEST_REPORT.md) · [故障排除](docs/TROUBLESHOOTING.md) · [可行性](docs/FEASIBILITY.md) · [技術架構](docs/ARCHITECTURE.md) · [後續擴充](docs/ROADMAP.md) · [Skill](skills/flexsim/SKILL.md)
