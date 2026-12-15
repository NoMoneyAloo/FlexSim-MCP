# 物件、屬性與標籤

## 從模型辨識物件

先讀取 `flexsim_list_objects`。用 `flexsim_get_object_info` 核對名稱、類別、路徑及座標。以回傳的 `name` 指定物件，保留中文、空格與大小寫。不要用「Processor2」推斷類別。若改過名、外觀像別的機台，或同名結果不唯一，依識別資訊及實際類別重新比對。路徑範例 `MODEL:/MCP_Test_Queue` 來自 2027.0.4 的實機回讀。

| 類別 | 一般物流用途 | 優先檢查的屬性 |
|---|---|---|
| Source | 生成 FlowItem，從輸出埠送出 | `InterArrivalTime`、`TimeZeroArrival` 及 `ArrivalStyle`，切換模式見[排程](scenarios.md) |
| Queue | 暫存等待下游接收的物件 | `MaxContent`、是否啟用批次 |
| Processor | 設置後加工，完成時可能被下游阻擋 | `ProcessTime`、`SetupTime`、`MaxContent` |
| Sink | 接收離開系統的物件 | 以 Input 累計作為完工件數 |

以上為 [Source](https://docs.flexsim.com/en/27.0/Reference/3DObjects/FixedResources/Source/Source.html)、[Queue](https://docs.flexsim.com/en/27.0/Reference/3DObjects/FixedResources/Queue/Queue.html)、[Processor](https://docs.flexsim.com/en/27.0/Reference/3DObjects/FixedResources/Processor/Processor.html) 及[固定資源](https://docs.flexsim.com/en/27.0/Reference/3DObjects/FixedResources/FixedResourcesConcepts/FixedResourcesConcepts.html)的檢查重點。實際可改項目以 `flexsim_list_properties` 及工具 schema 為準。不要將 GUI 上每個欄位都當成可寫的 MCP 屬性。

若 Source 依排程或序列到達，改 `InterArrivalTime` 不會啟用間隔模式。間隔模式從上一件離站時計時，下游阻擋可能延後到達。若需固定到達節拍，先確保下游可立即接收。Source、Queue 與 Processor 另查 `UseTransport` 和 `SendToPort`。

## 最小建模範例

1. 在已確認的空白模型，用 `flexsim_create_object` 建立名為「待加工 區」的 Queue，指定座標 (0, 0, 0)。重讀同名物件核對類別與位置。若名稱已存在，先判斷是否為既有目標，避免覆寫或自行加尾碼。
2. 建多站時可依模型長度單位沿 X 軸排列，例如 (−6, 0, 0)、(−2, 0, 0)、(2, 0, 0)、(6, 0, 0)。確認實際尺寸或間距足夠。用 `flexsim_move_object` 調整位置，用 `flexsim_rename_object` 改名後，以新名稱重讀，再查原有連線。
3. 將「加工站 甲」的固定加工時間改成 15 秒時，先用 `flexsim_get_property` 取得 `ProcessTime` 舊值。模型每單位有 s 秒時，寫入 15 ÷ s。使用 `flexsim_set_property` 後再讀同一屬性，驗證數值與單位。
4. 若原值為程式碼或分布，改成常數會取代原邏輯。保留原始內容與恢復方法，確認請求涵蓋此變更。程式碼不應自行求值。Bridge 應使用 Object 的 `getProperty` 和 `setProperty` 方法，避免直接寫入未確認的樹節點。

## 數值和標籤

時間與座標使用有限數值。容量用正整數，固定到達間隔與加工時間須符合工具允許範圍。Setup 可以為 0。處理能力大於 1 的 Processor 可能並行加工，狀態統計也有額外限制，不套用單機公式。

查 `flexsim_get_labels` 後區分新增與更新。比如用 `flexsim_create_label` 新增 Operation，值為「鑽孔」，或用 `flexsim_set_label` 把既有 Priority 改成數值 2。再用 `flexsim_get_label` 查值和型別。JobID 如需保留前導零，用字串。ProcessTime 標籤只存資料，不會自動改變同名機台屬性。固定物件上的 Label 不會自動套用到每件 FlowItem。
