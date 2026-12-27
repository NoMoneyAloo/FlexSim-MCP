# FlexSim MCP 本機建模助手

此版本適用 Windows 11 x64、Autodesk FlexSim 2027.0.4（27.0.4.456）及 Codex CLI 0.177.4。Codex 以 stdio 啟動本機 Python MCP，透過 FlexSim 的訊息迴圈操作正在顯示的模型。v0.4.0 共 109 個工具，沿用 v0.3.1 安裝器。

## v0.4.0 倉儲配置與流程建模

[下載 v0.4.0 原始碼 ZIP](https://github.com/NoMoneyAloo/FlexSim-MCP/archive/refs/tags/v0.4.0.zip) · [安裝與升級](docs/INSTALLATION.md) · [工具索引](docs/TOOLS.md) · [驗收紀錄](docs/TEST_REPORT.md)

本次整合 v0.3.1 之後的更新。可用 MCP 建立和修改 Process Flow、預覽與還原 FlexScript、設定 Token 標籤與分支，以及配置空貨架、查核實體庫存和建立雙向直軌。倉儲操作的範例見[倉儲指引](skills/flexsim/references/storage.md)。發行內容為本機 MCP、Bridge、安裝工具及操作文件，不含使用者模型。

在固定目錄執行 `install.bat` 後重開 Codex，從桌面捷徑另開可信模型副本。連線並確認 `server_build` 和 `bridge_build` 均為 `0.4.0`、`bridge_version` 為 `11`。更新不會替換執行中視窗的 Bridge。

## v0.3.7 修改貨架規格

Bridge 11 可透過 `flexsim_configure_layout` 設定空貨架的深度和每跨每層的格數。先確認 `rack_dimensions=true`，另存並重設後核對單格尺寸與容量。詳見[倉儲指引](skills/flexsim/references/storage.md)。

## v0.3.6 量測倉庫、配置儲格與追蹤板號

Bridge 10 新增五個工具。可以量測世界外框、調整空貨架及平面暫存區的原生儲格、批次定位、建立雙向直軌，並以實體板號核對格位。TaskExecuter 新增 OnReset 欄位。詳見[倉儲操作](skills/flexsim/references/storage.md)和[實機驗收](docs/TEST_REPORT.md)。

## v0.3.5 設定 Token 數值標籤並分流

可建立原生 `AssignLabels`，替進入活動的 Token 設定一個固定數值，再由 `Decide` 比對標籤。設定出口 2 為命中埠時，相等走出口 2，缺值或不相等走出口 1。支援零值，無須撰寫程式。既有自訂標籤活動受保護。原生 `PushToList`、`PullFromList` 尚未開放建立。

完整退出再開啟 Codex，用 `start.bat` 另開可信副本，確認 Bridge 9 及兩個標籤能力。詳見[指令範例](docs/USAGE.md)、[工具參數](docs/TOOLS.md)、[能力缺口](docs/MCP_GAPS.md)與[實機驗收](docs/TEST_REPORT.md)。

## v0.3.4 讀寫及還原 FlexScript

可以讓 Codex 查看物件事件、時間公式與 Process Flow 活動的程式，建立 CustomCode，並用 Token 標籤控制 Decide 分支。先列出支援欄位，預覽完整程式差異及語法檢查結果，確認後才寫入並回讀。保留原始碼、數值或原本未設定的事件狀態，供同一工作階段還原。

完整退出並重開 Codex。用 `start.bat` 另開可信的模型副本，確認 Bridge 8 以上、`script_edit=true`，模型停止於時間 0。可以說「只在指定副本列出所有 CustomCode，讀取其中一段，預覽加入中文註解的差異，先不要寫入。」詳見[可改欄位](docs/TOOLS.md)和[操作範例](docs/USAGE.md)。

## v0.3.3 建立、分流及修改 Process Flow

可建立獨立的 General 流程，新增雙出口 Decide，依固定出口或模型時間分流。支援多路匯入、斷開指定連線、保留出口編號改接下游，以及確認後刪除已斷開的活動和空圖。先閱讀[可操作的活動與連線限制](docs/TOOLS.md)及[指令範例](docs/USAGE.md)。

安裝或更新後完整退出並重開 Codex。用 `start.bat` 另開可信副本，在新對話確認 Bridge 7 以上及 `flow_graph=true`。新建輸出埠需要模型中已有可用的普通 Process Flow 連線樣板。現有視窗可保留原狀。

## v0.3.2 在 Process Flow 新增活動與連線

在已有的流程圖內新增 InterArrivalSource、Delay 與 Sink，再用節點編號和名稱連成單向流程。支援相鄰的堆疊連線。間隔配置可使用模型內現有的普通連線作為樣板。詳細條件見[工具索引](docs/TOOLS.md)和[操作範例](docs/USAGE.md)。

從 `start.bat` 或捷徑另開信任的模型副本，並開啟 Codex 新對話。確認 Bridge 6 以上、`flow_build` 為 true，且模型已停止於時間 0。已經開啟的舊版視窗會保留其原有 Bridge。新活動不會自動執行或存檔。

可以對 Codex 說「只操作我指定的副本。在既有的一般 Process Flow 中選一處空白，堆疊新增每 10 秒產生一個 Token 的來源、兩段各 2 秒的延遲及 Sink，依順序連接並回讀驗證。先不要執行或存檔。」

## v0.3.1 修改模型資源

新增 13 個編輯工具。可改模型參數、建立與改名群組及全域清單、調整群組成員、增減清單項目、修改流程與節點名稱、設定固定 Delay，以及交換 Decide 的兩個輸出。詳見[編輯範圍](docs/TOOLS.md)和[使用範例](docs/USAGE.md)。

從新版捷徑開啟可信副本，再開 Codex 新對話。明確選取視窗並確認 `bridge_version` 至少為 5、`resource_edits` 包含所需操作。編輯要求模型停止，除清單項目外還需模型時間為 0。工具先記錄原值，再修改並另行回讀。它們不會自動重設或存檔。

可對 Codex 說「只操作指定副本。先核對參數表中的每小時訂單量，如果是 100 就改成 120，否則保留原值。回讀核對，不要重設、執行或存檔。」

## v0.3.0 讀取既有模型

新增 8 個唯讀工具，涵蓋模型參數、全域 Lists、Groups 和 Process Flow。可跨頁讀取群組成員及指定數字、文字或物件分區的清單內容，也可依流程內編號辨識同名活動與分支。詳見[工具規格](docs/TOOLS.md)及[讀取範例](docs/USAGE.md)。

更新時在原安裝位置執行 `install.bat`，保留工作中的視窗，用新捷徑開啟可信的模型副本，在 Codex 新對話中確認已連線到支援所需操作的 Bridge 版本。已啟動的舊版 FlexSim 視窗無法自動換成新 Bridge。透過 GitHub ZIP 安裝時，先解壓縮到固定位置。儲存庫不含 .fsm 模型。

可直接對 Codex 說「使用 FlexSim 技能連線到我指定的副本，列出所有模型參數、群組、全域清單和流程。按節點編號整理每條流程的連線，讀完所有分頁，不執行或修改模型。」

[0.1.1 修正首頁 New 無法建檔](docs/NEW_MODEL.md)。請由捷徑開新視窗載入新版，原有工作視窗不會被自動修改。

## 每天怎麼用

1. 開啟桌面的 **FlexSim MCP 2027** 捷徑，或執行本目錄的 `start.bat`。在該視窗開啟模型或新增空白模型。也能將已信任的 .fsm 拖放至 start.bat。
2. 在 Codex 開新對話，輸入「使用 FlexSim 技能列出能連線的視窗、模型路徑與時間，先不要修改」。若出現工具授權，按實際要做的操作確認。
3. 核對目標後直接說出建模或模擬需求。多視窗請指定檔案名稱或路徑。先確認模型時間單位，再設定秒數。

既有的原生 FlexSim 視窗若未在啟動時載入 Bridge，只能列出程序。請先保留未存修改，再由捷徑開啟需要操作的檔案。不要把同一模型同時在兩個視窗編輯。MCP 可重連已載入 Bridge 的視窗，不要求每天貼腳本、手動執行 Python 或重新安裝。

## 0.2.0 新功能

透過 `flexsim_get_capabilities` 確認 `bridge_version` 至少為 3。資源庫有 39 種可建立的類別，支援原生到達排程，以及先預覽再確認的有限移除。新模型可使用兩個有實機驗收的案例，詳見[操作與實測結果](docs/SCENARIOS.md)。

- A／B／C 產線 由 Flow Control 根據產品工序派工，20 件均於時間零投入。平均週期為 274.75 秒。
- 5 × 4 AGV 路網 有 31 條雙向路徑，單車完成 20 次取貨及卸貨，每站停留 3 秒。

## 已驗證的產線

Source1 → Queue1 → Processor1 → Processor2 → Processor3 → Sink1。首件於時間 0 到達，每 10 秒一件。暖機 0、模擬 28,800 秒。

| 加工時間（秒） | Sink 完工數 | 實測件／小時 | 最忙加工站 |
|---|---:|---:|---|
| 10、15、20 | 1,438 | 179.75 | Processor3 |
| 10、15、12 | 1,918 | 239.75 | Processor2 |
| 10、18、12，由 Codex 自然語言修改 | 1,598 | 199.75 | 18 秒站為理論限制 |

另存模型不會保存完整模擬檢查點，重開後時間為 0。可查閱[實測摘要](docs/TEST_REPORT.md#驗收摘要)。

## 使用邊界

- 頂層 39 種類別支援放置。Source、Queue、Processor、Sink 另支援一般物流連線、數值屬性、純量標籤、統計及小型 Global Tables。Bridge 8 支援指定 Trigger 和程式欄位。沒有任意指令執行入口，也無法自動讀取編譯器歷史訊息。
- 修改會直接影響執行中的模型。一般編輯不自動覆寫模型檔。若需要另存，明確要求另存至新檔，FlexSim 會改變目前存檔位置，後續需重新選取實例。原值紀錄無法替代完整模型備份。
- 只使用信任的模型和自訂程式碼。Reset 和 Run 可能觸發該模型原本的程式。每次寫入完成後檢查回讀。逾時先查狀態，不要直接重試。
- `doctor.bat` 檢查執行環境與連線。首次安裝或更新用 `install.bat`。安裝程式保留既有環境及無關設定。當前機器已安裝。

## 文件

[安裝與移除](docs/INSTALLATION.md) · [指令範例](docs/USAGE.md) · [工具清單](docs/TOOLS.md) · [測試結果](docs/TEST_REPORT.md) · [故障排除](docs/TROUBLESHOOTING.md) · [可行性](docs/FEASIBILITY.md) · [技術架構](docs/ARCHITECTURE.md) · [後續擴充](docs/ROADMAP.md) · [Skill](skills/flexsim/SKILL.md)

## 本機版本紀錄

在已建立 Git 儲存庫的專案目錄執行 `git log --oneline --decorate -10` 查看最近十次更新，或用 `git diff --stat v0.1.1 v0.2.0` 比較兩版。最初三個版本從原始發行包補建，提交日期是匯入日期。GitHub 原始碼 ZIP 不含模型。早期驗收模型雜湊可由 [範例驗收資料](examples/results.json) 核對。ZIP 不含 Git 歷史。
