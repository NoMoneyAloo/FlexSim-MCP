---
name: flexsim
description: 使用本機 FlexSim MCP 讀取及修改模型、執行模擬、比較瓶頸，並預覽、寫入、還原及診斷 FlexScript。適用於 FlexSim 的離散事件模擬（Discrete Event Simulation）、生產線（Production Line）、暫存區（Queue）、加工站（Processor）、FlowItem、倉儲模擬、AGV、Model Parameters、Lists、Groups、Process Flow、CustomCode、Trigger 與 Simulation Statistics。涉及進階模組時先查本機支援範圍。
---

# FlexSim 本機建模

使用者要操作 FlexSim 時，透過目前 Codex 工作階段提供的 `flexsim_*` 工具實際執行。只問概念時可以直接解釋。從工具的輸入結構確認參數，檢查回傳的 `ok`、`data` 與 `error`。工具缺席或支援不足時說明限制，不把預測、離線檔案或範例當成實機結果。

## 先辨識目標

1. 用 `flexsim_list_instances` 辨識已載入 Bridge 的視窗。一般 FlexSim 視窗不一定可連線。多個執行個體時依使用者指定的識別碼或路徑比對，仍不唯一才請使用者選擇。不要自行選第一個。
2. 用 `flexsim_connect(instance_id)` 綁定目標，再查 `flexsim_ping`、`flexsim_get_capabilities` 及 `flexsim_get_status`。核對目前模型、時間單位與模擬狀態。任何寫入前都要有本次工作階段的有效連線。
3. 用 `flexsim_get_model_info`、`flexsim_list_objects` 及 `flexsim_get_connections` 了解結構。列舉範圍為頂層物件，不含子模型內部。大型模型按需分頁，避免把一頁資料說成全部。模型或工作階段變更後，丟棄舊物件參照，重新比對目標和相關設定。

## 依請求選讀

| 需求 | 只載入需要的文件 |
|---|---|
| 模型參數、全域清單與分區、群組成員、Process Flow 節點和連線 | [inspection.md](references/inspection.md) |
| 量測外框、倉儲格位、追蹤板號、批次定位、雙向直軌 | [storage.md](references/storage.md) |
| 建立與刪除 Process Flow、AssignLabels 數值指派、Decide 分流、合流、斷線、重接與 Token 驗證 | [flow-build.md](references/flow-build.md) |
| 修改參數、群組、全域 List、Process Flow 名稱、延遲與分支 | [resource-edits.md](references/resource-edits.md) |
| 列舉資源庫、移除、清空、到達排程、工序派工、Cycle Time、AGV 停靠與取卸貨 | [scenarios.md](references/scenarios.md) |
| 建立、改名、移動、修改時間、容量或 Label | [objects.md](references/objects.md) |
| 串聯產線、檢查方向與 Port Rank | [connections.md](references/connections.md) |
| 啟停、等待、統計、比較產能與瓶頸 | [simulation.md](references/simulation.md) |
| 列出、讀取、預覽、寫入及還原 FlexScript，核對 Trigger、CustomCode、屬性與事件參數 | [flexscript.md](references/flexscript.md) |
| 系統中斷、編譯錯誤、物件停滯或資料異常 | [debugging.md](references/debugging.md) |
| Global Tables、欄列及 CSV 的 API 範圍 | [global-tables.md](references/global-tables.md) |

## 修改與驗證

- 使用桌面「FlexSim MCP 2027」捷徑載入 Bridge。未載入的原生視窗只會在 processes 出現，不能從它推定使用者要改其他已連線的模型。若只看到未命名模型，先確認使用者已在該視窗建立或開啟目標。讀取或修改前比對路徑及 model_id。
- `flexsim_save_model_as_copy` 是另存新檔。只有使用者明確同意變更目前檔案路徑時才使用。它會建立新 .fsm、改變後續存檔位置並使舊連線失效。回報新路徑，再次確認目標、重新連線。一般屬性修改會記錄原值，不必自動另存。
- v0.4.0 有 109 個工具。調整空 Rack 深度或每跨格數需 Bridge 11 以上且 `rack_dimensions=true`。倉儲幾何、格位、雙向直軌及 TaskExecuter 的 OnReset 需 Bridge 10 以上。腳本編輯需 Bridge 8 以上且 `script_edit=true`。原生 AssignLabels 與標籤比對需 Bridge 9 以上，分別核對 `flow_assign_labels` 與 `flow_label_decision`。保留舊視窗，若工具未更新，完整退出再開啟 Codex，用 `start.bat` 另開可信副本。以實際連線的能力清單為準。
- 修改 FlexScript 前先讀[腳本操作指引](references/flexscript.md)。用 `flexsim_list_scripts` 找到確切欄位，再用 `flexsim_get_script` 核對原值。預覽、寫入及還原均須明確連線、模型已停止且時間為 0。只提交已核對差異且獲明確授權的可信程式。程式可能在後續事件觸發時執行。
- `flexsim_preview_script` 的 valid 僅表示單一候選程式的語法預檢結果。全模型檢查 `flexsim_check_model_flexscript` 會將結果送到 FlexSim 編譯器主控台，valid=null 不代表通過。`flexsim_get_errors` 僅有 MCP 與 Bridge 錯誤。

- 模擬執行時只讀取或依指示暫停，等停止後再修改。檢查物件是否重名、類別與連接方向是否符合需求，保留原值。先建立缺少的物件，再設定屬性和連線。只變更使用者要求的部分。不要為了建模而擅自中止他人的模擬、重設統計或覆存檔案。
- 每次修改後另發讀取請求，核對物件名稱、類別、座標、目標值或雙向 Port。批次若僅完成部分，先列出成功和未完成項目。逾時、失聯或核對不符時，停止相依寫入，重新查證後才決定下一步。
- 重跑前保存比較所需的原始統計與實驗設定。確認已獲准重設，再用 `flexsim_reset`、`flexsim_run_until`、`flexsim_wait_until_finished`，最後查實際停止時間與統計。只要求繼續時保留當前進度。
- 排錯先記錄第一個錯誤與位置，查相關設定及程式碼，保存可還原狀態後進行最小修正。用同一條件重試並回報核對結果。無法取得的指標標成未知或不支援。

## 能力邊界與維護

優先操作 Source、Queue、Processor、Sink 和一般物流連線。進階物件、AGV、Process Flow、Trigger、任意腳本、刪除及表格操作均以實際工具清單與能力回應為準。不可繞過 Bridge 用任意程式執行替代缺少的功能。

擴充時在專案的工具模組與 Bridge 加入經實測的操作和驗證，補測試及能力宣告。將領域知識放入對應的 `references/` 文件，新增主題時在上表提供入口。安裝後核對技能的載入路徑與實際工具版本。
