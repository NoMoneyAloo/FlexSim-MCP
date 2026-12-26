# MCP 工具索引

共 93 個工具。參數後的 ? 表示可省略，實際型別與預設值由 MCP tools/list 提供。工具成功回應含 operation_id、ok、data 與 error。輸入格式錯誤可能由 SDK 先回報 isError。一般讀寫失敗看 error.code 及操作識別碼。

Bridge 3 可建立 39 類，請從資源庫選用標記為可建立的 object_type。舊 Bridge 可放置 Source、Queue、Processor、Sink。支援的固定值依物件類別選用 InterArrivalTime、TimeZeroArrival、ProcessTime、SetupTime、MaxContent、UseTransport、SendToPort。ArrivalStyle 由專用工具切換。輸出埠 0 表示使用可用埠規則，指定正整數前查實際連線。分頁 offset 從 0 起，limit 為 1 至 100。物件埠與表格列欄從 1 起。表格限制與 CSV 格式詳見 [表格規則](../skills/flexsim/references/global-tables.md)。

## 系統與連線

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_list_instances()` | 列出程序和有 Bridge 的實例。依 path 與 instance_id 選定 |
| `flexsim_connect(instance_id)` | 綁定目前模型，後續寫入需先執行此操作 |
| `flexsim_reconnect(instance_id)` | 重新查詢目標並建立新綁定，不重播命令 |
| `flexsim_ping()` | 往返測試並讀取當前狀態 |
| `flexsim_get_version()` | 查詢 Windows 安裝登錄的執行檔與 Build |
| `flexsim_get_status()` | 讀取執行旗標、時間單位、暖機與停止時間 |
| `flexsim_get_capabilities()` | 檢查 Bridge 版本與實際支援邊界 |

## Bridge 5 模型資源編輯

請先明確連線，讀取目標及舊值，確認 `flexsim_get_capabilities` 的 `resource_edits` 包含目標操作。此處 13 個工具均需模型停止。除新增或移除清單項目外，還需要模型時間為 0。工具不主動 Reset、Run 或存檔。修改會記錄原值並另行回讀。遇到錯誤先核對模型，不要直接重送。

| 工具 | 用途與限制 |
|---|---|
| `flexsim_set_model_parameter(table, name, value, expected_value)` | 修改名稱唯一的儲存式數值、整數或布林參數。須符合原值、型別與界限。涉及群組時另查實際成員數 |
| `flexsim_create_group(name)` | 建立空白群組 |
| `flexsim_rename_group(name, new_name)` | 改名並核對成員數 |
| `flexsim_add_group_member(name, member)` | 加入名稱唯一的既有頂層物件，拒絕重複成員 |
| `flexsim_remove_group_member(name, member)` | 移除一個直接成員關係，保留物件 |
| `flexsim_create_global_list(name)` | 建立沒有欄位的全域 General List |
| `flexsim_rename_global_list(name, new_name)` | 重新命名全域清單並核對摘要 |
| `flexsim_push_list_entry(name, expected_total, value?, object_name?, partition?, partition_object?)` | 在分區末端加入一個數值、字串或頂層物件。值與物件名擇一 |
| `flexsim_remove_list_entry(name, expected_total, rank, expected_value?, expected_object?, partition?, partition_object?)` | 以分區內序號及預期原值或頂層物件名移除一筆 |
| `flexsim_rename_process_flow(name, new_name)` | 重新命名流程 |
| `flexsim_rename_process_flow_node(name, node_id, expected_name, new_name)` | 以流程名稱、節點編號和原名定位，不改顯示區塊 |
| `flexsim_set_process_flow_delay(name, node_id, expected_name, expected_delay, delay)` | 僅修改 delay_kind 為 constant 的 Delay，數值使用模型時間單位 |
| `flexsim_swap_process_flow_outputs(name, node_id, expected_name, first_target, second_target)` | 只交換具有兩個輸出的 Decide，按原埠順序傳入兩個不同的目標編號 |

清單項目增刪限於沒有自訂欄位或等待請求的全域 General List。使用指定分區的 total 作為 expected_total，rank 自 1 起算，分區參數與讀取工具相同。原生操作可能影響事件與統計。改名不會改寫腳本中的文字引用。詳見[編輯指引](../skills/flexsim/references/resource-edits.md)。

## Bridge 4 模型資源讀取

先以 `flexsim_get_capabilities` 確認 model_inspection 為 true。以下工具都不改模型。比對完整名稱，缺少目標會回傳 not_found，同名目標回傳 ambiguous_name。所有分頁結果帶有 total、offset、limit 及 next_offset。最後一頁 next_offset 是 null，offset 從 0 起算，limit 預設 50、最大 100。

| 工具 | 讀取結果 |
|---|---|
| `flexsim_list_model_parameters(table?, offset?, limit?)` | parameters 內含表名、參數名稱、表內序號、型別碼、單位及可讀值。省略 table 會列出各表的參數 |
| `flexsim_get_model_parameter(name, table?)` | parameter 為唯一符合的參數。可讀取已驗證的數值、整數與布林儲存值，布林顯示 0 或 1 |
| `flexsim_list_groups(offset?, limit?)` | groups 內含名稱和直接成員數 |
| `flexsim_get_group(name, offset?, limit?)` | members 按群組順序列出成員序號、名稱、類別和路徑，不遞迴展開子群組 |
| `flexsim_list_lists(offset?, limit?)` | lists 內含全域 List 類別、欄位、跨分區 content、backorders 和可取得的分區數 |
| `flexsim_get_list(name, partition?, partition_object?, offset?, limit?)` | entries 適用單一分區。partition 可為數字或字串，預設數字 0。要查物件分區，請只填 partition_object，指定唯一頂層物件名。other_partitions_content 為其餘分區筆數 |
| `flexsim_list_process_flows(offset?, limit?)` | flows 列出流程名稱和直接節點數，含顯示及資源節點 |
| `flexsim_get_process_flow(name, offset?, limit?)` | nodes 含編號、名稱、類型、List 綁定與 edges。next 為順序連線，port 為帶埠號的分支。target 是流程內的節點編號，無法解析則為 null。Bridge 5 另回傳 Delay 的 delay_kind 及可讀的固定值 delay |

不計算自訂欄位、不執行使用者公式、不呼叫 pull。只在參數 status 為 ok 時使用 value。欄位名稱最多列出 100 個。List 內容僅摘要純量及節點參照。流程內 local 清單只標示來源，不讀每個執行個體的私有資料。跨頁回覆可能來自不同模擬時間，詳見[判讀規則](../skills/flexsim/references/inspection.md)。

## 模型檢查

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_get_model_info()` | 讀取模型路徑、識別碼、時間及物件總數 |
| `flexsim_list_objects(offset?, limit?)` | 分頁列出名稱、類別、位置、雙向埠、屬性和標籤 |
| `flexsim_find_object(name)` | 依完整名稱取得唯一的頂層物件 |
| `flexsim_get_object_info(name)` | 取得單一物件的詳細資訊 |
| `flexsim_get_model_tree(offset?, limit?)` | 分頁列出第一層 3D 物件路徑 |
| `flexsim_get_model_summary(offset?, limit?)` | 統計當頁類別與輸出連線數 |
| `flexsim_validate_model(offset?, limit?)` | 檢查頁內重名、缺埠與雙端埠序，不涵蓋編譯 |

## 物件與屬性

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_create_object(object_type, name, x?, y?, z?)` | 建立單一物件並核對類別與 XYZ |
| `flexsim_create_objects(objects)` | 批次建立至多 32 個，省略 x 時自動間隔 4 單位 |
| `flexsim_move_object(name, x, y, z?)` | 改變位置並保存舊值，省略 z 會採 0 |
| `flexsim_rename_object(name, new_name)` | 以唯一名稱重新命名，支援中文和內部空格 |
| `flexsim_list_properties(name)` | 列出指定物件的可查屬性與目前值 |
| `flexsim_get_property(name, property_name)` | 取得常數或原始屬性文字 |
| `flexsim_set_property(name, property_name, value)` | 設定數值並回讀。寫入固定時間可能取代原分布公式 |

## 物流連線

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_connect_objects(source, target)` | 新增單向 A 連線，驗證正反兩端 |
| `flexsim_disconnect_objects(source, target)` | 斷開唯一的指定一般物流連線，核對兩端 |
| `flexsim_connect_sequence(names)` | 按次序串接 2 到 32 個不同名稱的物件 |
| `flexsim_list_ports(name)` | 回傳每一埠的本端序號、對方名稱和對方序號 |
| `flexsim_get_connections(offset?, limit?)` | 按來源物件分頁回傳方向及雙向 Port Rank |

## 固定物件標籤

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_get_labels(name)` | 列出固定物件上的標籤。複合型別為 null |
| `flexsim_get_label(name, label)` | 按名稱查詢標籤值 |
| `flexsim_create_label(name, label, value)` | 建立新數值或字串標籤，重名即拒絕 |
| `flexsim_set_label(name, label, value)` | 更新既有純量標籤 |
| `flexsim_delete_label(name, label)` | 移除既有純量標籤，保留舊值供還原 |

## 模擬控制

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_get_time()` | 讀取模型時間及每單位秒數 |
| `flexsim_get_simulation_status()` | 查詢停止、就緒或執行中的狀態 |
| `flexsim_reset()` | 重設已停模型，清除當前進度與統計 |
| `flexsim_set_stop_time(time)` | 設定第一個絕對停止時間，必須晚於模型時間 |
| `flexsim_run(speed?)` | 啟動或續跑，speed 為 0 時沿用原速 |
| `flexsim_run_until(time, speed?)` | 設定絕對目標並立即開始，另用等待工具確認 |
| `flexsim_stop()` | 停止，保留進度 |
| `flexsim_pause()` | 暫停，與 Stop 使用相同的引擎操作 |
| `flexsim_wait_until_finished(timeout?, return_on_empty?)` | 等待模型停止，真實秒數預設 45，上限 3600。return_on_empty 可在事件耗盡時提早返回。取消或返回均不會主動停止模型 |

## 統計與分析

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_get_statistics(offset?, limit?)` | 分頁查詢原始統計和衍生指標 |
| `flexsim_get_object_statistics(name)` | 查單一物件統計與計算方式 |
| `flexsim_get_throughput(name?)` | 依 Sink Input 與觀察期計算件／小時 |
| `flexsim_get_utilization(name?)` | 以 Processor 累積加工時間除以統計年齡，回傳比例 |
| `flexsim_get_wip()` | 計算 Queue 和 Processor 合計的即時與時間加權平均 WIP |
| `flexsim_get_average_staytime(name?)` | 已離站樣本的平均停留時間及樣本數 |
| `flexsim_get_state_statistics(name?)` | 加工、閒置、阻塞、設置、等待操作員與等待運輸的累計時間 |
| `flexsim_analyze_bottleneck()` | 按相同期間的加工比例找瓶頸候選，應再用受控重跑確認 |
| `flexsim_export_statistics()` | 匯出新 JSON 至 logs/exports |

## Global Tables 和 CSV

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_list_tables()` | 列出全域表名稱 |
| `flexsim_create_table(name, rows, cols)` | 建立不重名的小型全域表 |
| `flexsim_get_table(name)` | 讀取整張表、標頭與資料 |
| `flexsim_get_table_cell(name, row, col)` | 依列欄索引讀取單格與標頭 |
| `flexsim_set_table_cell(name, row, col, value)` | 修改單格後回讀整張表 |
| `flexsim_write_table(name, values, row_headers?, column_headers?)` | 寫入同尺寸二維陣列，未指定的標頭保留 |
| `flexsim_import_csv(name, filename)` | 從 logs/exchange 匯入同尺寸 UTF-8 CSV |
| `flexsim_export_csv(name, filename?)` | 在 logs/exchange 建立新 CSV |

## 另存及診斷

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_save_model_as_copy(confirm_change_active_path)` | 另存完整模型至新檔，須明確傳 true，會切換路徑且後續寫入需重新連線 |
| `flexsim_get_script(name, property_name)` | 原樣讀取支援屬性的程式文字，不能執行 |
| `flexsim_get_errors(limit?)` | 列出本機 MCP 和 Bridge 近期操作錯誤，未讀取 FlexSim 主控台 |
| `flexsim_check_model_flexscript()` | 將目前模型送交 FlexSim fscheckall，結果由編譯器主控台顯示 |

## Bridge 3 新增工具

| 工具和參數 | 用途與限制 |
|---|---|
| `flexsim_list_library(offset?, limit?, group?)` | 從執行個體列出資源庫項目，以完整類別路徑判斷是否可建立 |
| `flexsim_preview_removal(name?)` | 預覽指定物件。省略 name 代表整個模型的頂層物件，須明確連線 |
| `flexsim_delete_object(name, confirmation_token, confirm)` | 只刪除指定且已確認的單一預覽目標 |
| `flexsim_clear_model(confirmation_token, confirm)` | 只適用於全部頂層物件均符合移除條件的情況。保留地板、Tools 與全域表 |
| `flexsim_get_arrival_schedule(name)` | 讀取 Source 的模式、重複旗標及排程列 |
| `flexsim_set_arrival_schedule(name, rows)` | 以 time、product、quantity 寫入三欄排程並停用重複 |
| `flexsim_set_arrival_mode(name, mode)` | 切換 inter_arrival 或 schedule，核對原排程仍在 |
| `flexsim_create_job_shop(products?)` | 在空白秒制模型建立多工序派工。預設使用 A／B／C 案例 |
| `flexsim_get_cycle_times()` | 交叉檢查完工批次的實際事件、站點計數和狀態時間 |
| `flexsim_create_agv_grid()` | 建立 5 × 4 雙向路網、20 個站點、單車與循環取卸貨任務 |
| `flexsim_get_agv_grid()` | 查詢連通性、各站裝卸與到站時間、速度。完整驗收看 complete |

兩個建立工具都會安裝已封裝的固定事件邏輯，不接受外部腳本。詳細限制、確認和執行方式見[案例與安全操作](../skills/flexsim/references/scenarios.md)。
