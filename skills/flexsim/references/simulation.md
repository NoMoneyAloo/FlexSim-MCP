# 模擬控制及結果解讀

## 設定與等待

1. 查 `flexsim_get_status` 及模型資訊。核對工作階段、現有時間、暖機結束時間、停止時間和每模型時間單位的秒數。若一單位為 60 秒，目標 28,800 秒即 480 單位。
2. 先讀取使用者要保留的結果。需要全新實驗時，獲授權後用 `flexsim_reset`，確認時間歸零。若只需續跑，`flexsim_run` 從現有事件序列繼續。Stop 或 Pause 保留進度，Reset 會重建初始狀態並可執行 OnReset。
3. `flexsim_run_until(time, speed)` 啟動到指定絕對時間的模擬。若要再跑 1 小時，目標為目前時間加上 3600 ÷ 每單位秒數。speed 決定執行速率，與製程時間無關。若指定暖機設定無法由工具修改，報告實際值及差異。
4. 用 `flexsim_wait_until_finished(timeout)` 等待，timeout 按真實秒數計。逾時或取消等待後再查狀態，不假定模擬已停。需要暫停時用 `flexsim_pause` 或 `flexsim_stop`，再查時間和狀態。提早耗盡事件、手動停止及抵達目標應分開回報。

## 取數及計算

優先用 `flexsim_get_statistics` 在同一時點擷取資料，或 `flexsim_get_object_statistics` 查指定物件。穩定比較須使用同一停機時間與相同統計區間。取得各頁時若模擬仍前進，避免將各頁相加。暖機前的暫時計數與暖機後重算的數值不可合併。個別統計若另行重設，按對應的 `last_reset` 與 `age` 說明。

| MCP 工具 | 指標解讀 |
|---|---|
| `flexsim_get_throughput` | Sink 的 Input 是累積完工數。每小時件數 = Input × 3600 ÷（觀察期間 × 每單位秒數）。有廢品出口時先界定良品 Sink。 |
| `flexsim_get_utilization` | 加工稼動率 = Processing 累積時間 ÷ 該狀態統計的 age。回傳比率乘 100 才是百分比。排除 Setup、Blocked 及等待。 |
| `flexsim_get_state_statistics` | Processor 的 Idle、Processing、Blocked 等各為累積時間。只取部分狀態時不要強求合計為 100%。 |
| `flexsim_get_wip` | Queue 與 Processor 的即時 Content 合計為目前在製品。相同區間的時間加權平均 Content 合計為平均在製品。此範圍不含搬運途中的貨物。 |
| `flexsim_get_average_staytime` | 已離開者的平均停留時間，同列樣本數。Queue 停留包含出站前所有延誤，大量未出站產品會造成樣本偏差。 |
| `flexsim_export_statistics` | 請求匯出時記錄檔案位置、模型與實驗條件。再次模擬前保留基準資料。 |

無樣本、分母不為正或資料缺漏時明確標註無法計算，與實測為零區分。原始計數、公式、時間單位與統計視窗均需列入結果。

## 比較瓶頸

用 `flexsim_analyze_bottleneck` 篩選加工時間占比最高的站點。以該站上游堆積、上游加工完成卻受阻及下游缺料交叉檢查。平行資源、換線、故障及搬運限制都可能使單靠稼動率的排序失準。

公平比較需控制到達序列、初始存量、暖機、停止時間、容量、班表和亂數流，僅改一個待測因素。有隨機性時用配對重複試驗並報告變異。產能提升百分比為（新產能 − 舊產能）÷ 舊產能 × 100%，基準為 0 時只報絕對差。

### 驗收算例，僅供理論交叉檢查

首件在 0 秒到達，後續固定間隔 10 秒。空系統、單機容量 1、足量暫存、無搬運或設定延誤，固定加工 10、15、20 秒時，首件於 45 秒完成，之後每 20 秒一件。至 28,800 秒預期為 1 + floor((28800 − 45) ÷ 20) = 1,438 件。末站改為 12 秒，首件 37 秒，之後每 15 秒一件，預期 1,918 件。若起始到達時間、事件邊界或停止時間不同，依實際設定重算。結果欄一律採實測 Sink Input。

依據為本機 2027 Help 的 `Data/Model.xml`、`Data/TrackedVariable.xml`、`Tree/Object.xml`，以及 [Autodesk 固定資源統計](https://docs.flexsim.com/en/27.0/Reference/3DObjects/FixedResources/FixedResourcesConcepts/FixedResourcesConcepts.html)。
