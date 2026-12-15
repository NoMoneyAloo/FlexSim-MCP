# Flow Connection 與連線查驗

一般物流由上游 Output Port 指向下游 Input Port。Source 只向外送出，Sink 只接收。兩端 Port Rank 從 1 起算，輸出埠與輸入埠各自排序，號碼可能不同。Center Port 表示物件關係，例如指定人員，不能用來推斷產品去向。

## 依序建立生產線

要建立 Source1 → Queue1 → Processor1 → Sink1，先以 `flexsim_get_connections` 及 `flexsim_list_ports` 檢查四個物件。確認沒有同名、反向、重複或不合預期的分支。

- 全部缺少且工具已提供時，用 `flexsim_connect_sequence` 傳入依物流排序的名稱。
- 已有部分正確連線時，用 `flexsim_connect_objects` 補缺少的邊。若工具回報重複，重新核對實際方向及埠號。
- 只在要求移除且目標唯一時用 `flexsim_disconnect_objects`，之後重讀兩端。其他連線的埠號可能重排，需要重查依埠號分流的邏輯。
- 重新讀取連線，按順序核對三條有向邊、每個輸出埠所指向的輸入埠及反向查詢。不要用整體邊數替代逐條確認。

## 方向正確但產品未移動

先看下游容量和狀態，再看 Pull、批次、搬運資源與輸出條件。多個輸出時，`SendToPort` 可能是動態程式碼。傳回 0 表示送往第一個可用出口，正整數表示指定輸出埠，−1 則暫不釋放。僅在工具允許的數值範圍內調整，先保存舊值。指定埠號須存在，並確認相鄰物件就是所需目的地。不要透過強制移動 FlowItem 掩蓋堵塞。

## API 依據

本機 2027 `help/CommandReference/Commands.xml` 的 `contextdragconnection` 對應 A 連線。專用模型已驗證 Q 解除一般連線。分別由 `opipno`、`ipopno` 對照另一端埠號。物件的 `inObjects`、`outObjects` 及 `centerObjects` 見 `help/FlexScriptAPIReference/Tree/Object.xml`。物流順序依據 [Autodesk 2027 固定資源](https://docs.flexsim.com/en/27.0/Reference/3DObjects/FixedResources/FixedResourcesConcepts/FixedResourcesConcepts.html)。
