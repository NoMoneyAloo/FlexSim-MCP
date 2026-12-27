# Process Flow 建圖、分支與修改

先用 `flexsim_list_instances` 核對指定副本，再以 `flexsim_connect(instance_id)` 連線。核對路徑、model_id、時間單位、停止狀態與時間 0。查 `flexsim_get_capabilities` 與 flow_activity_types。Bridge 6 僅能在既有流程建立來源、固定 Delay、Sink 與線性連線。Bridge 7 起且 `flow_graph=true` 才能建圖、分支、重接及刪除。CustomCode 需要 Bridge 8。未經授權不要重設、執行或存檔。

## 規劃與建圖

1. 先以 `flexsim_list_process_flows` 和 `flexsim_get_process_flow` 讀齊各頁。物件附掛流程會在多個執行個體產生 Token。若要獨立的一般流程，用 `flexsim_create_process_flow(name)` 新建 General。不可覆蓋同名流程。初始 Displays 為原生顯示區塊，保留它。
2. 以 `flexsim_create_process_flow_activity` 在空白處建點。name 指流程，activity_name 在圖中必須唯一。x、y 為畫布座標。InterArrivalSource 要正數 inter_arrival_time，arrival_at_time_zero 預設 true。Delay 要非負固定 delay。Sink 不帶時間。以上時間均用模型單位。
3. Decide 的 decision_port 可選 1 或 2，預設 1。預設固定走該出口。若設 decision_time（正整數，最高十億），判斷活動收到 Token 時的模型時間。小於門檻走指定埠，等於或超過門檻走另一埠。建點工具不接受腳本。編輯現有 Decision 前須查欄位清單，帶有子節點的受管時間規則不開放腳本覆寫。
4. 每次讀回節點，按實際 id 及原名填入 name、source_id、target_id、expected_source、expected_target，呼叫 `flexsim_connect_process_flow_activities`。同圖內從來源、Delay 或 Decide 連到 Delay、Decide 或 Sink。Decide 依連線先後分配輸出埠 1、2，其他來源只允許一個出口。不可建立迴圈或重複連線。
5. 相同 x 且下游 y 等於上游 y 加 height 時可接 next 堆疊。涉及 Decide 的連線與多路合流需用 port。合流的目的端必須沒有堆疊前驅，第一次接線就應留出間距。多路輸入各自通過，不會等待其他分支。新建 port 需要同一模型已有普通連線樣板，無名稱、標題、鎖定物件或控制點。遇 connector_template_missing 先回報已完成項目，保留目前圖形。

## Bridge 9 的 AssignLabels 與標籤分流

1. 確認 `flow_assign_labels=true` 及 `flow_label_decision=true`。用 `flexsim_create_process_flow_activity` 新增活動。以下兩次呼叫的參數以已建立且空白的 LabelRouting 圖為例。每次只送一個物件，回讀核對再繼續。

   ```json
   {"name":"LabelRouting","activity_type":"AssignLabels","activity_name":"SetLane","x":240,"y":60,"label_name":"LaneCode","label_value":0}
   ```

   ```json
   {"name":"LabelRouting","activity_type":"Decide","activity_name":"Route","x":240,"y":180,"decision_label":"LaneCode","decision_value":0,"decision_port":2}
   ```

2. 僅支援替進入的 Token 指派單一固定數值。名稱符合 `^[A-Za-z_][A-Za-z0-9_]{0,63}$`，排除 Token 屬性及方法（忽略大小寫）。數值範圍為 −10¹² 至 10¹²，禁止布林值、字串與公式。需要多列、物件或運算式時先回報限制。原生 PushToList、PullFromList 尚未開放建立。
3. 讀取 `flexsim_get_process_flow`，核對 SetLane 的 `label_managed=1`、`label_name` 和 `label_value`。只允許這類指派改名、接線、重接、斷線及確認後刪除孤立節點。先接來源到 SetLane，再把 SetLane 唯一的出口接到 Route。依序接上兩個下游，核對 port 1 和 2 的實際目標。
4. 核對 Route 的 `decision_label`、`decision_value`、`decision_port`。標籤和比對值須成對，不能同時設 `decision_time`。只有數值相等時走指定埠（預設 1），其他情況含缺值與非數字走另一埠。上例數字 0 走埠 2，文字「0」走埠 1。這項規則不支援以腳本工具直接覆寫。
5. 有授權才重設和執行。以兩個 Sink 的 `tokens_in` 對照來源、分流條件及停留數量。區分已有模型的總統計與新流程的獨立計數。

## Bridge 8 的 CustomCode

1. 用 `flexsim_create_process_flow_activity` 指定 activity_type 為 `CustomCode`，只傳流程名、活動名與座標。檢查新增活動的 `code_empty=1`。它可接收多條 port 輸入，與 Delay 一樣只有一個出口，可斷線與改接。
2. 確認 `script_edit=true`。以 `flexsim_list_scripts(name, scope="flow")` 查該活動的 `Code`，依[腳本操作指引](flexscript.md)使用目前的 node_id 和 expected_name 讀取、預覽、確認及寫回。只需修改現有程式時，直接選取原活動。
3. 寫入後以 `flexsim_get_script` 比對完整內容。`code_empty` 只能辨識是否空白。活動連到生產中的流程前，先在可信副本驗證 Token 的路徑和程式副作用。

## 斷線、重接與刪除

- 優先用 `flexsim_reconnect_process_flow_activities` 更換下游。沿用上面的五項參數，另傳 new_target_id、expected_new_target，保留來源出口編號。不會移動活動。
- `flexsim_disconnect_process_flow_activities` 使用原本五項連線參數。拔掉 Decide 的埠 1 時，舊埠 2 會成為埠 1。需要交換兩條輸出可用 `flexsim_swap_process_flow_outputs`。操作後核對每條邊的 target 與順序。
- 刪除需要明確授權。檢查其他引用後，用 `flexsim_delete_process_flow_activity(name, node_id, expected_name, confirm=true)` 刪除已斷開、名稱唯一的支援活動。CustomCode 還需 `code_empty=1`。若回傳 `script_not_empty`，保留原內容，勿為了刪除而擅自清空。刪除後重新列舉，節點與目的編號會改變。不可把舊 ID 用在下一次修改。
- `flexsim_delete_process_flow(name, confirm=true)` 只刪空白 General 圖。保留含活動、連線或顯示內容的圖。不自動連帶刪除物件，不能保證找到自訂程式內的文字引用。
- 每次檢查 verified、history 並重新查詢。逾時或失敗時勿直接重播修改。history 不能代替模型備份。執行前確認每個來源有去處、Decide 接妥兩端、路徑通至 Sink。獲得模擬授權後查 Delay 的 token_count、Sink 的 tokens_in，統計是現有執行個體的合計。新節點的統計可能在下次重設才出現。
