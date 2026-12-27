# MCP 能力缺口與複驗

## v0.3.7 貨架規格

舊的空倉重建固定每跨每層一格，無法指定深度。新增 Rack 專用深度及分格設定後，以原生格位確認每跨分格沿 X 軸等分，重設後容量與中心位置保持一致。既有模型的訂單、庫存表與控制邏輯需另行同步，工具本身只處理原生配置。

## v0.3.6 倉儲

| 遇到的缺口 | 更新與複驗 |
|---|---|
| 貨架、平台、暫存區有座標無尺寸，空連線頁無法指出下一頁 | 補齊量測與分頁。核對單位、角點、底面中心及來源物件分頁 |
| 修改 Rack 外框後原生儲格未變 | 改用原生倉儲屬性調整跨、層、間距。禁止以一般尺寸欄位更改網格。空倉才可確認重建 |
| 既有物件建立工具不能指定雙向軌道終點 | 新增批次設定直軌及獨立端點查詢。另存重開後逐一核對 |
| 重設後表格暫時顯示舊結果 | 支援 TaskExecuter 的 OnReset 預覽、寫入和回讀。已驗證重設當下清除前輪結果 |
| 僅有占用數無法追溯板號 | 新增儲位明細，可區分實物、預約與虛擬紀錄。控制點為無體積點位，獨立呈現 |

未涵蓋任意異質格位編輯、實體網格的連續碰撞判定或跨區自動改道。詳見[操作限制](../skills/flexsim/references/storage.md)與[複驗結果](TEST_REPORT.md)。

# Process Flow 原生活動能力驗證

## v0.3.5 複驗

- 已補上原生 `AssignLabels` 的單一 Token 數值指派，可讀回、接線及由 `Decide` 比對分流。透過 MCP stdio 及已安裝的 Codex 在兩份獨立副本建立測試圖，另存重開後，命中、不相等、數字 0、缺值與文字「0」的計數全數符合預期。見[實機驗收](TEST_REPORT.md)。
- 仍未開放新建原生 `PushToList`、`PullFromList`。現有的清單查詢與編輯工具無法建立這兩種流程活動。多列指派、動態運算式、字串與物件型標籤也不在本版範圍內。
- 下列紀錄保留 v0.3.4 的實測條件。新版只核對由工具建立且結構相符的指派，保留既有自訂活動。

## v0.3.4 基準

Codex 當時可見 104 個 `flexsim_*` 工具。本次直接透過其中的模型、流程與模擬工具，操作 FlexSim 27.0.4.456 的獨立無視窗副本。連線回報伺服器與 Bridge 組建均為 0.3.4，Bridge 協定版本 8。以下是這個版本的實機紀錄，後續版本須另行驗證。

**結論**　既有流程可讀到三種原生活動的名稱、型別與接線。新建 `AssignLabels`、`PushToList`、`PullFromList` 都在 MCP 輸入驗證階段被拒絕。獨立的時間分流圖可建立、接線及執行，兩個觀測點的 Token 數量皆相符。

### Codex 實測

1. 以 `flexsim_list_instances` 核對專用副本，使用 `flexsim_connect` 綁定，再查 `flexsim_ping`、`flexsim_get_capabilities`、`flexsim_get_status` 及 `flexsim_get_model_info`。初始停止於 0 秒，暖機 0 秒。分頁讀取 `flexsim_list_objects` 和 `flexsim_get_connections`。
2. 用 `flexsim_list_process_flows`、`flexsim_get_process_flow` 讀齊原有 3 張圖。用 `flexsim_list_lists` 列舉 7 個全域清單，逐一用 `flexsim_get_list` 核對預設分區 0 及其他分區筆數。圖中標為 `global` 的 List 均能以 `list_name` 對到全域清單，另有 `local` 宣告。這只能確認 List 節點的範圍，不能推斷每個 Push 或 Pull 活動所用的清單。
3. 用 `flexsim_create_process_flow` 新建唯一命名的 General 圖 `MCPGapProbe`。讀回初始顯示區塊後，分別呼叫 `flexsim_create_process_flow_activity`，設定 `name="MCPGapProbe"`、`activity_name="Probe"` 加上型別名、`x=10`、`y=10`，並逐項代入下表的 `activity_type`。每次另讀整張測試圖，節點及連線皆未改變。

| 活動 | 原圖的 `get_process_flow` 讀回 | 建立回應 | 原圖的 `list_scripts(scope="flow")` 欄位 |
|---|---|---|---|
| `AssignLabels` | 僅基本節點資訊 | `isError=true`，`literal_error` | 這次未列出欄位 |
| `PushToList` | 僅基本節點資訊 | 同上 | `onWaitTimerFired` |
| `PullFromList` | 僅基本節點資訊 | 同上 | `startIdle`、`onIdleTimerFired`、`onWaitTimerFired` |

基本節點資訊包含 `id`、`name`、`type`、`x`、`y`、`height`、`edges`。既有的 Decide 也只讀到這些資訊，但欄位清單有 `Decision`。只列舉欄位，未用工具讀取或寫入腳本原始碼。重設與模擬可能觸發副本原有的事件。上述驗證錯誤發生在工具的型別檢查，無法據此判定 FlexSim 引擎是否支援建立這些活動。

### 可重現的分流對照

- 在同一張隔離圖建立 `InterArrivalSource`，設定 `inter_arrival_time=10`、`arrival_at_time_zero=true`。新建 `Decide`，設定 `decision_port=1`、`decision_time=20`。兩個 `Delay` 分別設為 3 秒、17 秒，各接一個 `Sink`。
- 每次建立後讀回實際 ID、名稱及設定。以 `flexsim_connect_process_flow_activities` 連線，帶入剛讀取的兩端 ID 與原名。同支的 Delay 與 Sink 同 x，Sink 的 y 等於 Delay 的 y 加上高度，產生 `next`。來源連到 Decide，再依序將 Decide 連至 3 秒、17 秒 Delay。三條連線均為 `port`，Decide 的出口依序為 1、2。五次連線均回傳 `verified=true` 並逐次讀回目的端。
- 新建後部分統計未出現。執行 `flexsim_reset` 後讀回來源、Delay 及 Sink 計數為 0。以 `flexsim_run_until(time=35, speed=1000)`、`flexsim_wait_until_finished` 及 `flexsim_get_status` 確認停止，再讀 `flexsim_get_process_flow`。接續跑到絕對時間 45 秒，中間不重設。

| 實際停止秒數 | 來源累計 | 3 秒 Delay 累計／在內 | 17 秒 Delay 累計／在內 | 第一 Sink 累計 | 第二 Sink 累計 |
|---:|---:|---:|---:|---:|---:|
| 35 | 4 | 2／0 | 2／2 | 2 | 0 |
| 45 | 5 | 2／0 | 3／2 | 2 | 1 |

累計取自 `tokens_in`，在內取自 `token_count`。35 秒時 4 = 2 + 0 + 2，45 秒時 5 = 2 + 1 + 2。這次新建的 Decide 可讀回門檻與指定埠，但沒有 `tokens_in`，也沒有逐枚 Token 軌跡。以上只驗證時間規則及各支合計。

### 工具結構限制與未驗證項目

- `flow_activity_types` 與建立工具的型別列舉均只有 `InterArrivalSource`、`Delay`、`Sink`、`Decide`、`CustomCode`。接線工具宣告的端點也未涵蓋表列三種原生活動。本次沒有改接原圖，未實測以這三種活動作端點的拒絕行為。
- `flexsim_create_label` 操作固定資源上的 Label。`flexsim_push_list_entry` 與 `flexsim_remove_list_entry` 操作已停止模型中符合條件的全域 General List 分區。這些介面沒有提供 Token 標籤指派、流程內 Push/Pull 活動的目標清單、查詢、等待及取回設定。本次未修改原有清單。
- 佈置測試圖期間，移除一個自建且尚未接線的 Decide 成功。另一個自建 Delay 的移除請求未取得結構化結果，重讀確認該點仍在，未重送，沿用該點完成分流。此項不作為刪除能力的通過或失敗證據。
- 本紀錄屬於 Codex 經 MCP 連線至實機的結果，未另行執行單元或獨立 MCP 用戶端測試。模擬會運行整份副本，測試圖沒有接至原流程。建圖後重設前，原三圖的完整節點陣列與初始相同。試跑後原圖結構及接線仍一致。未存檔，僅關閉已核對身分的測試程序，原檔與副本的磁碟 SHA-256 均和初始原檔相同。
