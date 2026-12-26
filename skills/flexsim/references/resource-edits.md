# 修改模型資源與流程

v0.3.1 需要 Bridge 5。先用 `flexsim_list_instances` 核對目標路徑，以 `flexsim_connect(instance_id)` 明確連線。查 `flexsim_get_capabilities` 和 `flexsim_get_status`，核對模型、時間單位及停止狀態。參數、群組和流程限模型時間 0，只有清單項目可在其他停止時間修改。未獲同意不要暫停、重設或存檔。

依[讀取指引](inspection.md)查完整分頁，記錄原值、順序和相關引用。一次只做一項變更，檢查 `ok` 後另發讀取請求核對。保留 `history` 路徑供追查，工具不自動復原。逾時、失聯或結果不符時停止後續修改，重新核對實際狀態，勿直接重送。

## 模型參數

- `flexsim_set_model_parameter(table, name, value, expected_value)` 的 `expected_value` 取自同一張表剛讀到的原值。只改 `status=ok` 的儲存值。數字與整數須符合上下限，布林用 0 或 1。若有群組引用，另核對實際成員數。

## 群組

- `flexsim_rename_group(name, new_name)` 修改群組名稱。改名前先核對字串引用，改後核對成員與參數所指向的群組。
- `flexsim_create_group(name)` 建立名稱唯一的空群組。
- `flexsim_add_group_member(name, member)` 將名稱唯一的既有頂層物件加入群組末端。不可重複加入。
- `flexsim_remove_group_member(name, member)` 只移除直接成員關係，保留物件。移除後再加入可能改變成員順序。

## 全域清單

在時間 0 可用 `flexsim_create_global_list(name)` 建立空白 General List，也可用 `flexsim_rename_global_list(name, new_name)` 修改全域清單名稱。改名前先檢查字串引用，改後核對流程的清單綁定。

新增與移除資料只適用無欄位且無等待請求的全域 General List。操作可能觸發模型事件並改變統計。先用 `flexsim_get_list` 查同一分區，以該分區的 `total` 填入 `expected_total`，不要用跨分區的 `content`。讀寫均以 `partition` 指定數字或字串，或以 `partition_object` 指定唯一頂層物件，兩者省略時為數字 0。

- `flexsim_push_list_entry` 傳入 `name`、`expected_total` 和 `value` 或 `object_name`，在分區末端加入一筆。
- `flexsim_remove_list_entry` 傳入 `name`、`expected_total`、從 1 起算的 `rank` 及原值 `expected_value` 或原物件名 `expected_object`。移除後重讀排名。

## Process Flow

先用 `flexsim_get_process_flow` 核對流程名、節點編號、原名與連線。每次更動後重新取得 `node_id`。改名可能使程式或字串引用失效，無法核對相關引用時先不要改名。

- `flexsim_rename_process_flow(name, new_name)` 修改流程名稱。
- `flexsim_rename_process_flow_node(name, node_id, expected_name, new_name)` 修改指定節點名稱。
- `flexsim_set_process_flow_delay(name, node_id, expected_name, expected_delay, delay)` 只改 `delay_kind=constant` 且可讀到 `delay` 的固定延遲，先核對原值與單位。
- `flexsim_swap_process_flow_outputs(name, node_id, expected_name, first_target, second_target)` 只適用於恰有兩個輸出的 Decide。依輸出埠順序傳入目前兩個相異的目的節點編號，交換後逐埠核對。
