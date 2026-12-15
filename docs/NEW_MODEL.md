# 0.1.1 修正首頁 New 無法建檔

以下記錄 0.1.1 的修正與當時驗收。0.2.0 保留此修正，對應版本為 Bridge 3。

2026-12-15，FlexSim 2027.0.4 Build 27.0.4.456。

## 如何套用

請用專案 start.bat 或桌面「FlexSim MCP 2027」開啟新視窗。不必重新安裝，也不用關閉其他正在工作的模型。先前開啟的實例仍保留當時載入的 Bridge。用 doctor.bat 檢查新實例的 bridge_build 是否為 0.1.1。協定版本 bridge_version 維持 2。

## 問題與修正

正式版舊程式啟動後按首頁 New，模型識別會變，但首頁未消失，也沒有出現「模型單位」。同機原廠啟動的對照組能顯示設定視窗並建立 3D 空白模型。

FlexSim 的 views() 是虛擬根節點。在此根節點直接新增子節點，會讓原有的 standardviews、active、environment 無法從 views().find() 找到。舊版啟動檔和 Worker 都會各新增一個。即使只留一個，三個原生路徑仍會失效。

0.1.1 將工作節點及狀態放在既有 standardviews 子樹內，以獨立工作階段識別碼區隔。若沒有該子樹就停止安裝，不再嘗試寫入 VIEW 根節點。未更動使用者的 FlexSim 安裝目錄、偏好設定或既有模型。

## 驗收

以專案目錄為工作目錄，執行 `.venv\Scripts\python.exe -X utf8 tests\e2e\test_native_views.py`。測試會獨立啟動無介面的 FlexSim，使用實際啟動腳本與 Worker，只在新建的空白程序測試 cmdnew()。每個欄位依序記錄 standardviews、active 與 environment 是否可解析。

| 階段 | 舊版 | 0.1.1 |
|---|---|---|
| 載入前 | 1、1、1 | 1、1、1 |
| 安裝 Bridge | 0、0、0 | 1、1、1 |
| 首次握手後 | 0、0、0 | 1、1、1 |
| 呼叫 cmdnew() 後 | 0、0、0 | 1、1、1 |

[修正前記錄](../logs/new-before.txt) · [修正後記錄](../logs/new-after.txt) · [無介面 MCP 回歸測試](../logs/new-mcp-headless.txt)

另已用獨立程序驗證不帶檔啟動、切換至驗收模型副本、重讀六個物件與五條連線、新增中文 Queue、移動、連接、斷開及停止時間設定。無介面測試不涵蓋實際點擊與設定視窗。2026-12-15 08:52（台北時間）已完成正式版畫面複驗。由 start.bat 啟動的 Bridge 0.1.1 測試實例 PID 46200，按首頁 New 後出現「模型單位」，保留秒、公尺、升並按「確定」，成功進入空白 3D 建模畫面。MCP 讀回模型代次由 1 變成 2、時間 0 秒、未執行、尚未存檔且頂層物件數為 0。[MCP 驗收記錄](../logs/new-gui-46200.txt)

如需複驗，從正式的 start.bat 開啟新視窗，點首頁 New，確認「模型單位」可見，接受預設單位並檢查空白 3D 畫面。在專案目錄執行 `.venv\Scripts\python.exe -X utf8 tests\e2e\check_new.py 實例識別碼`，確認新模型識別碼已更新、時間單位有效、模擬時間為 0 且頂層物件為空。
