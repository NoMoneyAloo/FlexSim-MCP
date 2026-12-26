# 實機驗收紀錄

## v0.3.1 模型資源編輯

使用 Windows、FlexSim 2027.0.4 與 Bridge 5。測試每次新建獨立副本，檢查程序和模型識別碼，結束後比對來源和副本 SHA-256，均一致。原始模型和逐筆回應不隨程式碼發布。

| 層級 | 通過項目 |
|---|---|
| 單元測試 | 191 項。含舊版 Bridge、重複成員、狀態變更、分支順序、輸入驗證、讀回不符及逾時不重送。Ruff 通過 |
| MCP 用戶端 | 1 項 stdio 整合測試，核對 93 個工具和寫入註記。另在實機經 stdio 測試 13 個新工具 |
| FlexSim 實機 | 參數修改與還原、群組成員順序、清單分區、原生引用、固定 Delay 及 Decide 分支回讀。額外獨立測試逐項改寫並還原所有可讀參數，8 種無效要求均遭拒絕且讀取快照未變。另以中文空白範本和原生排程案例回歸，排程送達 20 件 |
| Codex | 透過已安裝的 app-server 在副本上實際呼叫全部 13 個新工具。30 次寫入均通過回讀和原值紀錄檢查。另用不同副本於模擬時間 0 和 5 比對完整讀取快照，結果與直接 stdio 一致 |

測試指令為 `tests\e2e\inspection.py <可信專用模型> --exercise-edits --check-codex`，以專案虛擬環境的 Python 執行。移除 `--check-codex` 可直接經 stdio 測試編輯。此模式與 `--exercise-model` 互斥。兩者都省略時只讀取副本，模型開啟時仍可能執行既有邏輯。

編輯測試會改變副本記憶體中的資料，請只使用測試用模型。模型須含可寫的數值、整數與布林參數、具有至少一個頂層成員的群組、無欄位的空白全域 General List，並在同一個流程內有名稱唯一的固定 Delay、雙分支 Decide 及全域清單綁定。測試不評估自然語言決策、改名後自訂程式裡的文字引用，或另存重開後的模擬行為。

## v0.3.0 模型資源讀取

在 Windows、FlexSim 2027 和 Bridge 4 上分層驗收。測試器每次只啟動專用副本，核對程序、工作階段、模型路徑及版本，並於結束後比對來源檔與副本的 SHA-256。測試用的私人模型及逐筆回應均留在本機。

| 層級 | 驗收結果 |
|---|---|
| 單元測試 | 103 項通過，含分頁、輸入驗證、唯讀操作限制、舊版 Bridge 拒絕及連線中斷處理。Ruff 檢查通過 |
| MCP 用戶端 | 1 項 stdio 整合測試通過。實際啟動伺服器並確認 80 個工具及 8 個新工具的唯讀註記 |
| FlexSim 實機 | 在專用副本的時間 0 及 5 核對參數表、群組成員、全域清單、物件分區、流程節點及分支。逐頁讀取期間模擬時間不變，來源與副本檔案內容均未改變 |
| Codex | 透過已安裝的 Codex app-server 呼叫已註冊的 MCP，比對工具目錄及兩個時間點的完整分頁結果，均與直接使用 stdio 一致。此項測試驗證工具呼叫，未評測自然語言選用工具的準確度 |
| 回歸測試 | 中文空白範本的預設參數可讀，空群組、清單及流程目錄正確回傳空陣列。既有原生到達排程案例成功送達 20 件 |

### 在本機重跑

選用可信且已停止的模型。命令從安裝目錄執行，預設只讀取初始狀態。若省略 `--check-codex`，只經過 MCP stdio 驗證。測試資料含模型內容，請勿公開 `logs` 內的結果。

```powershell
.\.venv\Scripts\python.exe -I -X utf8 tests\e2e\inspection.py "C:\Models\Example.fsm" --check-codex
```

只有明確加上 `--exercise-model` 時，測試器才會重設副本並執行至模型時間 5，要求全域清單有資料。若清單按群組成員分區，可再加 `--partitions LIST GROUP`，以實際清單名及群組名驗證各分區合計。完整支援範圍見[工具索引](TOOLS.md)。

## 歷史版本

[0.2.0 案例、證據與限制](SCENARIOS.md)。以下保留 0.1 系列測試條件與結果。

測試時間為台北時間 2026-12-14 晚間至 2026-12-15 凌晨。FlexSim 2027.0.4 Build 27.0.4.456 教育版、Windows x64、Python 3.14.10、MCP SDK 1.30.0、Codex 0.177.4。使用獨立模型和檔案副本，既有使用者視窗 PID 15984 未寫入。使用者要求暫停 Computer Use 後，改以官方 API、命令列及 MCP 回讀驗收。後續生產線沒有再做畫面判讀。

## 驗收摘要

| 測試 | 檢查與實際結果 | 證據 |
|---|---|---|
| Phase 0 | 12/14 20:45，時間 0 的 Queue 建立、類別、名稱、XYZ 移動、回讀及 3D 畫面均確認 | [技術紀錄](FEASIBILITY.md) |
| 1 連線 | 12/15 01:12 和 01:23，讀到版本、實例、模型完整路徑、second、停止狀態，兩輪起始 t=0 | [第二次啟動](../logs/start2.json) |
| 2 建立 | 依序建立 Source1、Queue1、Processor1、Processor2、Processor3、Sink1。X 為 −10、−6、−2、2、6、10，Y=1、Z=0。Queue1 改成「待加工 區」再改回。 | [完整呼叫](../logs/e2e/20261215_012324_1a25b9af/calls.jsonl) |
| 3 連線 | 前述順序形成 5 條單向物流連線，來源與目的埠均為 1，雙向讀取一致。另測單獨連線、斷開及第二輸入埠。 | [再次啟動](../logs/daily.txt) |
| 4 屬性 | 到達間隔 10、TimeZeroArrival=1、Queue 容量 5000。每台機器容量 1、SetupTime=0、未啟用額外運輸。Operation 從數字 1 改為「加工 甲」後刪除，逐步回讀。 | [第一次呼叫](../logs/e2e/20261215_011205_4f4eba34/calls.jsonl) |
| 5、6 模擬和修改 | 01:12:05–01:12:29 以及重啟後 01:23:24–01:23:48。兩次各 135 次 stdio 呼叫，兩組模擬均停於 28,800 秒，改完第三站後產量增加 480 件。 | [第一次](../logs/e2e/20261215_011205_4f4eba34/summary.json) · [重啟後](../logs/e2e/20261215_012324_1a25b9af/summary.json) |
| 7 例外 | 不存在物件、重名、重複連線、不存在屬性、負時間、等待逾時均被拒絕。特製測試 Worker 暫停收件，使建立要求逾時，恢復後仍為空模型。接著切換模型，舊寫入被拒，關閉後驗證拒絕連線。 | [中斷與切換](../logs/switch-final.txt) |
| 8 重啟 | PID 12596 的專用測試程序正常退出後，start.bat 啟動 PID 50368。另以 PID 13472 驗證無檔案啟動，載入保存副本，讀到 6 個物件與 5 條連線，新增中文 Queue、移動、連接、斷開、設定停止時間。重啟 Codex app-server 讀到 user skill 與 61 個工具。沒有重啟使用者的桌面程式或 Windows。 | [重啟驗證](../logs/codex-restart.json) |
| 9 自然語言 | 01:15–01:18，Codex app-server 新對話實際載入 Skill。17 次 MCP 呼叫共 13 種工具，先檢視 6 物件、5 連線及站點秒數，再把 Processor2 從 15 改為 18，查回時間後 Reset、Run、Wait。Sink1 實收 1,598，平均 199.75 件／小時，未存檔。 | [對話與實際工具回覆](../logs/acceptance.jsonl) |
| P1 | 中文 Global Table 及列欄標頭寫入，鑽孔 15.5、裝配 20，將 15.5 改成 18，透過 CSV 還原。另存新檔後重新連線和讀表。統計 JSON 可匯出。 | [實際輸出](../logs/extras-verified.txt) |
| 最終查核 | 01:29 獨立 .venv 執行 pytest 41 項通過，包含真實 stdio 初始化、輸入格式、權限與讀取安裝版本。Ruff 靜態檢查通過。01:31 另以全新 Codex app-server 執行 14 項查詢，模型無缺埠，Sink1 為 1918。 | [Codex 讀回](../logs/codex-full.json) |

## 產線數據

以下均取自 FlexSim 已停止的統計快照。暖機時間 0，時間單位為秒。速度設定 100000 只調整執行速率。下表 WIP 僅加總 Queue 和 Processor。

| 指標 | A，第三站 20 秒 | B，第三站 12 秒 |
|---|---:|---:|
| Sink1 Input（件） | 1,438 | 1,918 |
| 平均每小時件數 | 179.75 | 239.75 |
| 停止時 WIP（件） | 1,442 | 962 |
| 時間加權平均 WIP（件） | 722.249 | 482.466 |
| Queue1 時間加權平均件數 | 719.250 | 479.667 |
| Queue1 已離站件平均停留（秒） | 7,185.014 | 4,795.003 |
| 主要瓶頸 | Processor3 | Processor2 |

|方案及站點|Input|Output|加工秒|阻塞秒|閒置秒|加工稼動率|
|---|---:|---:|---:|---:|---:|---:|
|A · Processor1|1441|1440|14410|14390|0|50.035%|
|A · Processor2|1440|1439|21600|7190|10|75.000%|
|A · Processor3|1439|1438|28775|0|25|99.913%|
|B · Processor1|1921|1920|19205|9595|0|66.684%|
|B · Processor2|1920|1919|28790|0|10|99.965%|
|B · Processor3|1919|1918|23021|0|5779|79.934%|

各站 Setup、等操作員及等運輸時間在記錄中皆為 0。加工稼動率按加工秒數 ÷ 狀態統計年齡 28,800 計算，不把阻塞算入。兩組到達數均為 2,880，完工數加停止時 WIP 皆為 2,880。

第一件到達於 0。第一件完成時間是加工秒數總和，接著每隔最大站時完成一件。空線有限時間預期為 1 + floor((28,800 − 首件完成秒) ÷ 週期秒)。A 首件 45 秒、週期 20 秒，預期 1,438。B 首件 37 秒、週期 15 秒，預期 1,918。實測差異均為 0。A 的 1,440 與 B 的 1,920 僅是滿載穩態乘八小時的參考值。改善幅度為 (1,918 − 1,438) ÷ 1,438 = 33.38%。B 的上游仍以每 10 秒到達，快於 15 秒的瓶頸週期，故排隊仍會累積。第三次 10、18、12 秒的首件為 40 秒，週期 18 秒，預期與實測均為 1,598。

## 發生過的問題與剩餘限制

- 首次外部腳本和 MAIN 節點方案曾無回覆、回傳 null 及異常退出，改為 VIEW ticker 後通過實測。詳細原因與限制記於 FEASIBILITY。
- `codex exec` 非互動驗收遇到 app runtime provisioning service is unavailable 及 interactive approval is unavailable in exec mode。改用官方 app-server 載入 Skill、進行真實自然語言對話，逐次核對授權，未修改全域核准設定。另有 14 次直接 RPC 查詢。兩者合計涵蓋 22 種不同工具。當前 Codex Desktop 舊對話是否能立即刷新未測。
- 第一次備份測試遇到 model_changed。實驗顯示 savebyname 與 cmdsavetree 儲存模型根節點都會改變 currentfile。正式工具改為明確確認另存、核對新路徑、撤銷原寫入資格。MCP_Validated.fsm 成功重新開啟，時間回到 0。備份不是事件續跑檢查點。
- **Unsupported**。沒有已驗證的任意原生視窗熱附掛、物件刪除、Center Port、FlowItem Label、Trigger 讀寫、任意 FlexScript 執行、自動暖機設定、進階 3D 類別及多層模型編輯。未驗證其他版本及時制。
- **Blocked**。本機文件的 exittrigger 舊寫法在測試中沒有完成，兩個無介面測試程序經核對命令列後結束。四個類別的實際 variables 清單未列出對應的 Trigger，故不開放寫入。fscheckall 已送出檢查，但沒有可靠取得編譯器及執行期主控台文字的方式，不聲稱模型零錯誤。

## 各工具狀態

Implemented 和 Integration Tested 以實際掛載與 stdio 呼叫為準。Unit Tested 僅標示具有直接工具測試的項目，其餘共用的驗證與傳輸測試不另外算入。Verified in Real FlexSim 標示與真實引擎交換的功能，僅讀取本機設定或日誌另註。Verified through Codex 區分實際自然語言對話與 Codex app-server 直接呼叫，未測不表示失敗。全表是本次涵蓋的操作，不推及所有輸入組合。

|工具|Implemented|Unit Tested|Integration Tested|Verified in Real FlexSim|Verified through Codex|
|---|---|---|---|---|---|
| `flexsim_list_instances` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_connect` | 是 | 未單列 | 是 | 是 | 對話及 RPC |
| `flexsim_reconnect` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_ping` | 是 | 未單列 | 是 | 是 | 對話 |
| `flexsim_get_version` | 是 | 未單列 | 是 | 安裝登錄 | RPC |
| `flexsim_get_status` | 是 | 未單列 | 是 | 是 | 對話 |
| `flexsim_get_capabilities` | 是 | 未單列 | 是 | 是 | 對話 |
| `flexsim_get_model_info` | 是 | 未單列 | 是 | 是 | 對話及 RPC |
| `flexsim_list_objects` | 是 | 未單列 | 是 | 是 | 對話及 RPC |
| `flexsim_find_object` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_object_info` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_model_tree` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_model_summary` | 是 | 未單列 | 是 | 是 | RPC |
| `flexsim_validate_model` | 是 | 未單列 | 是 | 是 | RPC |
| `flexsim_create_object` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_create_objects` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_move_object` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_rename_object` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_list_properties` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_property` | 是 | 未單列 | 是 | 是 | 對話 |
| `flexsim_set_property` | 是 | 未單列 | 是 | 是 | 對話 |
| `flexsim_connect_objects` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_disconnect_objects` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_connect_sequence` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_list_ports` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_connections` | 是 | 未單列 | 是 | 是 | 對話及 RPC |
| `flexsim_get_labels` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_label` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_create_label` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_set_label` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_delete_label` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_time` | 是 | 未單列 | 是 | 是 | RPC |
| `flexsim_get_simulation_status` | 是 | 未單列 | 是 | 是 | RPC |
| `flexsim_reset` | 是 | 未單列 | 是 | 是 | 對話 |
| `flexsim_set_stop_time` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_run` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_run_until` | 是 | 未單列 | 是 | 是 | 對話 |
| `flexsim_stop` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_pause` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_wait_until_finished` | 是 | 未單列 | 是 | 是 | 對話 |
| `flexsim_get_statistics` | 是 | 是 | 是 | 是 | RPC |
| `flexsim_get_object_statistics` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_get_throughput` | 是 | 是 | 是 | 是 | 對話及 RPC |
| `flexsim_get_utilization` | 是 | 是 | 是 | 是 | RPC |
| `flexsim_get_wip` | 是 | 是 | 是 | 是 | RPC |
| `flexsim_get_average_staytime` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_get_state_statistics` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_analyze_bottleneck` | 是 | 是 | 是 | 是 | RPC |
| `flexsim_export_statistics` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_list_tables` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_create_table` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_get_table` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_get_table_cell` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_set_table_cell` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_write_table` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_import_csv` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_export_csv` | 是 | 是 | 是 | 是 | 未測 |
| `flexsim_save_model_as_copy` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_script` | 是 | 未單列 | 是 | 是 | 未測 |
| `flexsim_get_errors` | 是 | 未單列 | 是 | 本機操作紀錄 | 未測 |
| `flexsim_check_model_flexscript` | 是 | 未單列 | 是 | 送出檢查 | 未測 |
