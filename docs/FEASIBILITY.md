# FlexSim 2027 可行性驗證

2026-12-14 台北時間。Windows x64，D:\AutoDesk\FlexSim 2027\program\flexsim.exe，產品 27.0.4，安裝登錄 27.0.4.456，教育版視窗。既有 test.fsm 視窗 PID 15984 未用於測試。使用獨立副本 D:\flexsimMCP\dev\MCP_Probe.fsm，初始頂層僅 Tools、FlexsimModelFloor。原檔未寫回。

## 結果

|時間|操作|實際回應|
|---|---|---|
|20:38|由外部程式送出讀取要求|model、完整副本路徑、time=0、running=0、unit=second|
|20:45|PID 46732 透過 VIEW 工作節點，在尚未 Run 時建立 Queue 並命名|class=Queue、MaxContent=1000、MODEL:/MCP_Test_Queue、[2,3,0]|
|20:45|分開的要求移動後再查|[5,1,0]、time=0。兩次均實際看到 3D 畫面上有同名 Queue，位置有移動|
|20:46|Source → Processor → Sink 短測，間隔 10、首件時間 0、加工 15|resetmodel、stoptime(200)、go 後時間 200、Sink input 13、Processor processing 200。停止後仍可查詢|
|20:47|重設後以 Q 斷開加工站與出口|兩端埠數由 1 變 0|

最初直接在啟動檔等待 Delay.realTime，無後續回覆。MAIN 根節點實驗出現讀回空類別、容量 null、畫面空白及程序退出。PID 36432 的 Windows Application Error 為 coreclr.dll 0xc0000005。未能單獨證實崩潰原因。放棄該做法，不對壞參照取名稱。改用 VIEW 下暫存的腳本節點，透過 setticker 在 Windows 事件迴圈執行固定命令。輪詢不依賴模擬事件，保留既有 ticker，遇佔用拒裝。試驗用動態程式不隨正式版部署。

## 介面調查

- [Autodesk 2027 外部控制](https://help.autodesk.com/view/FLEXSIMIN/2027/ENU/?guid=FlexSim_User_Manual_reference_developeradvanceduser_controllingflexsimexternally_html) 支援 /maintenance runscript /scriptpath。保留 GUI。啟動時安裝一次，之後 MCP 可以獨立結束及重連。
- [Webserver](https://help.autodesk.com/view/FLEXSIMIN/2027/ENU/?guid=FlexSim_User_Manual_reference_developeradvanceduser_webserver_html) 面向伺服器工作階段。本機有 flexsimweb 前端資產、modules、program/python PyConnector，沒有發現可直接附掛任意既有 GUI 的公開端點。FlexSimPy 原始碼需額外建置和版本配合。模組、使用者程式庫涉及額外部署及啟動設定。未採用 DLL、程序記憶體或 GUI 點擊作控制。TCP 需額外監聽及驗證，改用限本機使用者的資料夾。沒有修改 Autodesk 執行檔或安裝目錄。
- 本機 help/CommandReference/Commands.xml 核對 setticker、daemonstate、fileopen、getrunstate、contextdragconnection、stoptime 等。help/FlexScriptAPIReference 的 Tree/Object.xml、Tree/treenode.xml、Data/Model.xml、Map.xml、JSON.xml、TrackedVariable.xml 核對方法與資料型別。物件屬性另參閱 [Source](https://docs.flexsim.com/en/27.0/Reference/3DObjects/FixedResources/Source/Source.html) 和 [Processor](https://docs.flexsim.com/en/27.0/Reference/3DObjects/FixedResources/Processor/Processor.html)。
- 僅能重新連接已載入 Bridge 的執行中視窗。FlexSim 的 fileopen 共用單一檔案控制代碼，模型若跨事件長期保持該介面開啟，請勿並用。選擇檔案對話框等阻塞 GUI 的情境可能逾時。
