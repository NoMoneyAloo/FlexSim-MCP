# Bridge 3 的資源庫、移除、排程與模型案例

先確認使用者指定的視窗及 model_id，明確連線。檢查 bridge_version ≥ 3。若為舊版視窗，保留既有工作，從 start.bat 開啟新版。

## 資源庫與移除

用 flexsim_list_library 逐頁查詢到 next_offset 為空。group 需完全符合 groups 中的名稱。只用 creatable=true 的 object_type。保留 Conveyor:: 或 AGV:: 前綴。建立後比對 class_path、名稱及位置。倉儲物件尺寸可能超過預設間距。路網、輸送帶、倉儲和任務執行者可另外生成系統管理物件。只放置物件無法驗證派工或物流。AGV 路段有初始端點設定，建立一般路網或修改路網前須確認另有可用工具。

移除須已停止、模型時間為零且沒有待執行事件。只處理無一般埠及中心埠連線、無內容及子物件的頂層 Source、Queue、Processor、Sink。受管案例物件也受限制。無法排除外部腳本引用。不可擅自重設、解除連線或移除其他物件來滿足條件。

1. 對單一目標呼叫 flexsim_preview_removal(name)。只有使用者要求清空時才省略 name。預覽不移除任何物件。
2. 回報檔案、目標名稱、數量與保留表格，核對使用者的明確刪除授權。移除無法自動復原。history 只有原值紀錄。如需另存備份，先取得改變目前存檔位置的明確授權，另存後重連、重新預覽。
3. 用同一工作階段的 confirmation_token 和 confirm=true 呼叫相符的 flexsim_delete_object 或 flexsim_clear_model。票券至多有效 120 秒，只限一次。重查剩餘物件及表格。若失敗或逾時先查現況，禁止盲目重送。

## 原生到達表

先查 flexsim_get_arrival_schedule。修改須在時間零。flexsim_set_arrival_schedule 的 rows 範例為 `[{"time":0,"product":"A","quantity":5},{"time":2,"product":"B","quantity":10}]`。使用模型時間單位，時間非遞減，最多 100 列、合計 10000 件。只改簡單三欄表，停用重複。flexsim_set_arrival_mode 接受 inter_arrival 和 schedule，切換後核對原表。修改到達設定須在下一次獲准重設後才驗證實際產出。

## 有限批次與停止

兩種案例都需要新建的空白模型，無既有全域表、時間單位為秒、模擬及暖機時間皆為 0。勿為建立案例清除既有模型。不要對受管物件改名、重接、改寫程式屬性或修改內部標籤與資料表。必要時用新模型重建不同參數。

- 工序案例用 flexsim_create_job_shop。省略 products 即為預設 A／B／C。自訂例為 `[{"product":"零件甲","quantity":3,"route":[{"station":1,"seconds":2.5},{"station":2,"seconds":4}]}]`。最多 32 種不同產品、8 站、每種最多 10 步。每件一列，工序與統計兩張表各限 400 格。第 0 秒投入全部產品，每步經對應 Buffer 和 Workstation 後回 Flow Control。完工後讀 flexsim_get_cycle_times。僅報告通過實際進出數、工時與事件核對的結果。
- 單車案例用 flexsim_create_agv_grid，點間距為 4 個模型長度單位。單件貨由第 1 站出發，依序到其他 19 站再返回。各站停留 3 秒。完成後查 flexsim_get_agv_grid 的 complete、unload_stops、routes、vehicle。首次重設前的導航成本尚未就緒。此案例只驗證單車固定任務。

獲准實跑後，flexsim_reset，再 flexsim_run_until。兩個預設案例可用 time=2000、speed=100000。自訂工序請依工作量調整時間上限。用 flexsim_wait_until_finished(return_on_empty=true) 等候，事件耗盡後若 running=1 且 pending_events=0，在這次受託執行的有限案例呼叫 flexsim_stop 並核對停止狀態。事件耗盡不保證完成，仍須查案例工具。回報實際時間和是否達到上限，勿以時間上限代替完工時間。
