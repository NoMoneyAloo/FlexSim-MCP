# 倉儲幾何、儲格與雙向軌道

先讀取使用者指定的實例與模型，確認版本、時間、單位、物件清單與埠。需要 Bridge 10 以上，依連線的 capabilities 檢查 geometry、storage_contents、layout、storage_grid 和 guideways。只在已授權的副本調整配置。

## 讀取

- `flexsim_get_geometry(name?,offset=0,limit=100)` 逐頁列出 size、position、rotation、center、bottom_center 及 world_bounds。以八角點轉換取世界軸向外框。尺寸依 length_unit，換算公尺乘 meters_per_unit，旋轉單位度。定位點可能偏心。零尺寸 AGV 控制點用 shape=point 及 position 表達，沒有體積外框。未知尺寸查 status、reason，不能補零。提升機外框只代表平台，移動行程要另核。
- Rack / FloorStorage 身上的 storage 會回報跨、層、格、可用格、首格尺寸、slot_items、children、empty。異質網格會省略一致的層數或每層格數。以 storable_slots 核算容量。slot_items 包含預約，不能直接代表實際板數。scan_limit 時縮小分頁。
- `flexsim_get_storage_contents(name,offset=0,limit=100)` 依 bay、level、slot、rank 從 1 排列。以 stored 和 item_name 核對實物位置，assigned 尚未入格。virtual 和 unresolved 不提供板號，讀取不實體化虛擬貨物。同時查交接兩端與重設結果。
- `flexsim_get_layout(names)` 每次 1 至 32 個不重複全名。回傳底面中心、尺寸、RGB、重設旗標。grid 依序為跨數、層數、每跨儲格設定、跨寬和層距。直線軌道回傳 start、end、two_way。
- 物件與物流連線都按來源物件分頁。即使 connections 為空，仍按 next_offset 繼續讀取。盤點期間核對 model_id 及模型時間一致。

## 寫入

`flexsim_configure_layout(items)` 在停止且時間為零時，依名稱與類別確認頂層物件，更新底面中心與重設位置。可選 rgb，三色通道皆介於 0 和 1。Elevator、TaskExecuter、BasicFR、VisualTool、BasicTE 可帶 size。Rack、FloorStorage 調網格必須提供 storage 並顯式確認，僅限空的儲存物件，會重建均勻網格，預設每層每跨一格，可能取代既有自訂設定。先檢查既有儲位定義與備份。

僅限 Rack 且 Bridge 11 以上、`rack_dimensions=true` 時，可加 `depth` 指定 Y 向深度，`slots_per_bay` 指定沿 X 均分跨寬的格數（1 至 20）。省略深度會保留原深度，省略格數會重建為每跨每層一格。每座最多 1,000 格。以下範例建立 28 格。重設後用 get_geometry 核對首格約 0.8 × 1.7 × 1.0 模型單位，並檢查板貨是否適用。

```json
{"items":[{"name":"架台甲","object_type":"Rack","bottom_center":[0,0,0.7],"storage":{"bays":2,"levels":7,"bay_size":1.6,"level_size":1.0,"depth":1.7,"slots_per_bay":2,"confirm_empty_regrid":true}}]}
```

`flexsim_create_guideways(segments)` 每批新增 1 至 32 個同高、平行 X 或 Y 軸的雙向直線軌段。最短 0.1 模型單位。核對接點及端點，另驗控制點、車輛派遣與通行條件，不能由軌道建立結果判定導航成功。

```json
{"segments":[{"name":"東道","start":[0,0,9],"end":[0,12,9]}]}
```

批次可能部分成功。核對 history 與 verified，失敗時重讀全部目標，切勿重送結果未定的修改。另存重開及 Reset 後複驗外框、儲格和路段。若需在 Reset 同步控制表，先列出 TaskExecuter 的 OnReset，依[腳本指引](flexscript.md)預覽、確認及讀回。
