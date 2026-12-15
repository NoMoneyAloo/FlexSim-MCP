# FlexSim MCP 0.2.0 實機驗收

2026-12-15，Windows x64、FlexSim 2027.0.4、Bridge 3、Codex 0.177.4。沿用 start.bat 和桌面捷徑。已開啟的視窗仍沿用啟動時載入的 Bridge。使用新視窗和新的 Codex 對話，先確認目標、bridge_build 及模型狀態。

[工具與參數](TOOLS.md) · [操作流程及限制](../skills/flexsim/references/scenarios.md) · [實測資料與模型 SHA-256](../examples/results.json)

## 多產品工序與週期

[開啟前可先複製的模型](../examples/MCP_job_shop.fsm) · [逐件實測 CSV](../examples/CycleStats.csv)

模型使用原生 Source Arrival Schedule，第 0 秒投料。每道工序從 Flow Control 送往同編號 Buffer，再進入 Workstation，加工完成後回到 Flow Control。共 11 個物件、14 條 A 連線，Flow Control 實際進出各 90 次。產品別取自實際到達的貨件名稱。Cycle Time 取 Sink1 OnEntry 時間減 Source1 OnExit 時間，包含排隊。20 件的實測出發時間都為 0。

| 產品 | 依序造訪的站別及加工秒數 | 完工數 | 平均週期（秒） | 最短至最長（秒） |
|---|---|---:|---:|---:|
| A | 1（10）、2（10）、3（10） | 5 | 245 | 225 至 265 |
| B | 2（15）、3（20）、4（25）、1（20） | 10 | 272 | 120 至 440 |
| C | 4（15）、2（15）、1（25） | 5 | 310 | 220 至 400 |

全批平均 274.75 秒，最後一件於第 440 秒完工。四站實際加工總秒數為 375、275、250、325。重新開啟另存的模型並重跑後，逐件數據一致。另測中文名稱「零件甲」共 3 件，兩站分別加工 2.5 和 4 秒，實測平均週期 10.5 秒。

## 5 × 4 單車循環

[AGV 路網模型](../examples/MCP_agv_grid.fsm) · [每站卸貨時間、速度及存量 CSV](../examples/AGV_stops.csv)

31 條雙向路段、20 個控制點、20 個 Queue、1 個綁定 AGV 導航器的 TaskExecuter。間距為 4 個模型長度單位。實跑後確認 20 條 Location 關聯、62 個有向鄰接、380 個有向異點組合均有可用成本。初建未完成導航初始化時不以成本數字判定連通性。

單件貨品由 1 站出發，依序抵達 2、3、4、5、10、9、8、7、12、13、14、15、20、19、18、17、16、11、6、1。實測 20 次取貨、20 次卸貨。到達各站卸貨時均在正確點且速度為零，每站停留 3 秒。第 164.9978 秒回到 Grid1_1 卸貨，約第 167.9978 秒事件耗盡。重開重跑得到相同結果。僅驗證固定路線單車任務，未驗證自由派工、多車避碰或死鎖處理。

## 其他實機結果

- 資源庫分頁共列出 242 項，39 種可建立的類別逐一透過 MCP 放置並核對名稱、座標、類別及類別路徑。頂層回讀仍有全部 39 個目標。額外系統管理物件由 FlexSim 自動建立。
- 在獨立空白測試副本放置 Source、Queue、Processor、Sink。拒絕已接線的預覽，移動 Queue 後拒絕舊票券，重新預覽、確認後清空四個物件並保留表格。拒絕重放票券，另驗證只刪除一個獨立 Queue。時間零若有待執行事件也拒絕移除。
- 原生 Feed 到達表受測模式包含 inter_arrival、schedule，切換後重讀排程，實跑 Hold 共收到 20 件。拒絕時間倒序和非零時間寫入。
- 有限事件可能在要求的時間上限前耗盡，FlexSim 此時可能仍顯示執行中。本測試從 pending_events 回讀 0 後明確停止，核對實際時間、站點計數及事件，沒有把 2000 秒上限當作完工時間。
- 85 項 pytest 測試通過，含單元及 SDK stdio 測試，Ruff 檢查通過。另用全新無介面程序測試 Bridge 載入、hello、原生 cmdnew 前後，三條原生 VIEW 路徑均正常。0.2.0 未重新點擊圖形介面的 New。先前的 GUI 驗收見 [0.1.1 修正紀錄](NEW_MODEL.md)。
- Codex app-server 新工作階段發現 user scope 的 flexsim Skill 和 72 個工具。18 次直接 MCP 呼叫，含連線、資源庫、排程及週期讀取，讀回 440 秒及 274.75 秒。此輪為客戶端協定測試，未重新進行自然語言模型驗收。原始碼更新前後 Codex 設定檔 SHA-256 一致。

## 證據與重現

正式安裝目錄有 [Codex 回讀](../logs/v3_9473f2de72/codex.json)、[工序實跑](../logs/v3_9473f2de72/results.jsonl) 及 [AGV、排程、資源庫、清空和自訂工序](../logs/v3_bd3b302492/results.jsonl) 的完整紀錄。這些原始紀錄只存在本機，不包含在發行壓縮檔。壓縮檔附有 獨立模型範例、重開後實測 CSV 及 JSON。範例保存在模擬時間 0，讀取新結果前須重跑。兩個模型均包含封裝的 FlexScript 事件邏輯。

開發者可從已安裝的專案根目錄執行以下命令。只有雜湊符合的空白驗收檔會用作範本。測試建立新檔與獨立程序，僅對取得控制代碼的測試子程序做清理。一般使用直接從桌面捷徑開始。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
.\.venv\Scripts\python.exe -X utf8 tests/e2e/test_native_views.py
.\.venv\Scripts\python.exe -X utf8 tests/e2e/scenarios.py examples/MCP_Blank.fsm job_shop agv_grid schedule resources custom --check-codex
```

## 仍有限制

固定範本可以掛載事件監聽器。一般 Trigger 編輯、任意腳本執行與編譯器主控台回讀未開放。只靠送出編譯檢查不能聲稱通過。清空僅支援合資格的獨立物件，不會執行 New 或重設模型。無法排除外部腳本的所有引用，無自動復原。已開啟且未載入 Bridge 的視窗無法直接接管。
