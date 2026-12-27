# 實機驗收紀錄

## v0.4.0 發行驗證

Windows、FlexSim 27.0.4.456、Bridge 11。這次整合自 v0.3.1 起的 Process Flow、FlexScript 和倉儲功能，保留原有的安裝與連線方式。

| 層級 | 結果 |
|---|---|
| 單元 | 484 項通過，Ruff check 通過 |
| MCP 用戶端 | Python SDK stdio 整合測試 1 項通過。核對工具清單、結構與唯讀標記 |
| FlexSim 實機 | 以 stdio 重建兩座空架與一個暫存網格，重設後分別有 12、28、250 格及兩段雙向直軌。另在含普通連線樣板的副本完成五組標籤分流，另存重開後保留 8 個既有指派 |
| 已安裝的 Codex | 透過 app-server 驗證 MCP 與 Bridge 建置版號均為 0.4.0，重設後的三組容量和兩條軌道與 stdio 結果相同。各次來源與測試輸入雜湊未改變 |

流程測試在缺少普通連線樣板的模型回報 `connector_template_missing`。以含樣板的獨立測試副本複驗通過。此版仍需要既有普通連線樣板才能新增分開排列活動間的輸出埠。未驗證其他 FlexSim 版本。

## v0.3.7 空貨架尺寸與分格

Windows、FlexSim 27.0.4.456、Bridge 11。沿用 109 個 MCP 工具。

| 層級 | 結果 |
|---|---|
| 單元 | 484 項通過。涵蓋欄位型別、非有限數字、容量上限、版本檢查與深度回讀不符。Ruff check 通過 |
| MCP 用戶端 | SDK stdio 整合測試 1 項通過 |
| FlexSim 實機 | 單座、接續批次及全倉變體均另存重開。核對尺寸、格位及容量表，試跑後逐筆驗證交接目標與庫存守恆 |
| 已安裝的 Codex | 使用 `tests/e2e/storage.py` 的 `--check-codex` 模式經 app-server 呼叫已註冊的 MCP。重設後為 12、28、250 格及兩條雙向軌道。28 格的架體首格為 0.8 × 1.7 × (7.2 ÷ 7)，來源與測試檔雜湊均未改變 |

自訂倉庫試跑每跨每層一格。每跨多格另以空架驗證，實際板貨尺寸與路徑淨空仍需個案確認。

## v0.3.6 倉儲幾何與搬運

測試環境為 Windows、FlexSim 27.0.4.456、Bridge 10。每輪以獨立模型副本測試。正式診斷回報 109 個工具，MCP 與技能皆已註冊。輸入檔和交付檔的雜湊分別在測試前後核對，模型及工作階段均不隨程式發布。

| 層級 | 結果 |
|---|---|
| 單元 | 477 項通過。涵蓋點與外框、庫存分頁、虛擬貨物、過期工作階段、輸入拒絕、回讀不符與中斷不重送。Ruff check 通過 |
| MCP 用戶端 | 1 項 SDK stdio 整合測試通過。核對工具數、結構和唯讀標記 |
| FlexSim 與 stdio | 逐件核對定位點。專用副本驗證單件旋轉、空架重新分格、批次定位與重設。另存重開後核對雙向軌道、零尺寸控制點及可用格位 |
| 庫存與運行 | 逐格核對交接前後的實體庫存。重設後實物歸零，重啟後重新建庫。另驗證虛擬與已預約紀錄不會誤作實物。舊版 5 組標籤分流回歸通過 |
| 已安裝的 Codex | 透過 app-server 實際呼叫已註冊的 MCP，新增兩種架體與平面網格，重設後分別 12、14、250 格及兩條雙向軌。另用已存運轉模型重開、運轉兩次，逐筆核對交接的實體板號、目標格位及相同的訂單與車隊統計 |

以 `tests/e2e/storage.py` 傳入可信模型路徑，可另加 `--check-codex`。測試會建立專用副本，建立儲存物件與軌道並重設。倉庫案例使用 Process Flow 定步長控制，未驗證由原生 AGV 導航器自動尋路。外框僅代表模型幾何，無法由離散快照證明現場安全間隔。

## v0.3.5 原生 AssignLabels 與 Decide 數值比對

驗收環境為 Windows、FlexSim 2027.0.4（27.0.4.456）與 Bridge 9。每輪另開副本，核對程序、模型、時間、活動、接線和能力。建圖後另存，在新的 FlexSim 工作階段重新開啟。來源檔和初始副本的 SHA-256 均未改變。舊版三種原生活動的限制與複驗見[能力缺口](MCP_GAPS.md)。

| 測試層級 | 結果 |
|---|---|
| 單元測試 | 412 項通過，涵蓋參數配對、保留字、數值範圍、舊版 Bridge、未受管指派、回讀不符及中斷後不重送 |
| MCP 用戶端 | 1 項真實 stdio 整合測試通過，核對 104 個工具、新參數的型別、無連線限制和錯誤輸入 |
| 實機 FlexSim 與 MCP stdio | 新增 5 張獨立測試圖。核對欄位、堆疊、埠序、改名、改接、斷線和刪除。已接線的指派不可刪除，既有自訂指派不可改名。另存重開、重設及執行後的結果如下表 |
| 已安裝的 Codex | 由 app-server 呼叫已註冊的 MCP，在另一份副本重做建圖與重開驗證。兩個觀測時間的五組計數均與 stdio 相同，原有 3 張圖的可讀結構與其中 8 個 AssignLabels 均保留 |
| 舊功能回歸 | 另以 stdio 驗證既有分支、合流和時間門檻，13 項模型資源編輯，7 段 CustomCode 與 23 個 3D 物件欄位的還原，以及新寫入的 6 個程式欄位在另存重開後的行為 |

每張測試圖從時間 0 開始，每 5 個模型時間單位建立一枚 Token。下表數字為埠 1、埠 2 下游兩個獨立 Sink 的累計 `tokens_in`。

| 進入 Decide 時的值 | 比對值 | 命中埠 | 時間 1 | 時間 11 |
|---|---:|---:|---|---|
| −2.125 | −2.125 | 2 | 0、1 | 0、3 |
| 7 | 8 | 2 | 1、0 | 3、0 |
| 數字 0 | 0 | 1 | 1、0 | 3、0 |
| 沒有該標籤 | 0 | 1 | 0、1 | 0、3 |
| 文字「0」 | 0 | 1 | 0、1 | 0、3 |

文字組先由原生指派寫入數字 0，再以既有 CustomCode 工具預覽、寫入及回讀測試用轉換。新指派工具只支援固定數值。此輪未驗證其他 FlexSim 版本、原生清單活動建立或多列自訂指派。

可在含普通連線樣板的可信測試模型重做。下列測試只在副本內建圖，執行模擬時也會觸發該副本原來的流程與程式。

```powershell
$model = Read-Host "輸入可信測試模型的完整路徑（.fsm）"
.venv/Scripts/python.exe -B -X utf8 tests/e2e/flow_labels.py $model
.venv/Scripts/python.exe -B -X utf8 tests/e2e/flow_labels.py $model --check-codex
```

## v0.3.4 FlexScript 編輯與還原

在 Windows、FlexSim 2027.0.4 與 Bridge 8 驗證。每輪實機測試使用獨立副本，結束後檢查來源檔與輸入副本的 SHA-256 均未改變。沿用 v0.3.1 安裝器與啟動批次檔。診斷工具列出 104 個工具，操作指引與本機 MCP 均已註冊。

| 測試層級 | 結果 |
|---|---|
| 單元測試 | 381 項通過，涵蓋欄位定位、模型切換、錯誤參數、逾時不重送、過期預覽、歷程損壞、原值被改動、活動編輯與舊版 Bridge。Ruff 檢查通過 |
| MCP 用戶端 | 1 項真實 stdio 整合測試通過，檢查工具數量、輸入輸出規格和讀寫標示 |
| FlexSim 與 MCP stdio | 在副本逐一修改、還原原有的 7 段 CustomCode，比對原文。新增 6 個程式欄位後另存重開並實跑。另一份副本的 Source、Queue、Processor、Sink 共 23 個欄位均完成寫入、回讀、還原，含 17 個事件與 6 個時間或選埠欄位 |
| 已安裝的 Codex | 透過 app-server 呼叫註冊的 MCP，在副本驗證上述腳本編輯與還原。拒絕錯誤語法、重複使用預覽及刪除非空的 CustomCode，成功還原空白程式、原始程式、固定值與原本未設定的事件。另開工作階段重讀另存檔，實際模擬符合下表 |
| 舊功能回歸 | 透過 stdio 在另外兩份副本驗證 52 次建圖、接線、合流、斷線、改接與刪除操作，以及 13 項模型參數、Groups、Lists、Process Flow 編輯。重開後的三組分流結果與 v0.3.3 相同 |

逐一還原事件後，再建立其他物件、連線與到達排程。已重現並修正事件快取保留舊參照的問題，回讀核對全部 17 個事件仍為未設定。

新增流程用 CustomCode 設定 Lane 標籤，Delay 回傳 2，Decide 讀取 Lane 選第二出口。3D 產線的 Source 於 OnCreation 寫標籤，Processor 的 ProcessTime 回傳 2，Sink 於 OnEntry 記錄抵達時間。以下使用模型時間單位。

| 模型時間 | Delay 內 Token | 左線累計 | 右線累計 | Source 已建立標記 | Sink 抵達時間 |
|---|---|---|---|---|---|
| 1 | 1 | 0 | 0 | 1 | 尚未抵達 |
| 3 | 0 | 0 | 1 | 1 | 2 |

可用專案 Python 執行 `tests\e2e\scripts.py <可信測試模型> --check-codex`，省略最後的旗標可直接測 stdio。測試預設驗證 7 段有內容的既有 CustomCode，數量可用 `--expected-original-scripts` 指定。模型需具備普通流程連線樣板，並適合在副本上重設與試跑。腳本語法預檢無法保證執行期正確。23 項欄位測試驗證讀寫及還原，沒有逐一觸發所有事件。未測試 GUI 外觀、自然語言選用工具的準確度或其他 FlexSim 版本。

## v0.3.3 建圖、分支、刪除與改接

在 Windows、FlexSim 2027.0.4、Bridge 7 上驗收。以雜湊相符的獨立副本分別執行下列測試。安裝器、啟動器、診斷與相依套件版本沿用 v0.3.1。doctor.bat 確認 100 個工具，Skill 與註冊均正確。

| 測試層級 | 結果 |
|---|---|
| 自動測試 | 282 項單元測試及 1 項真實 stdio 整合測試通過。涵蓋工具宣告、舊 Bridge、重名、連線占用、循環、序號重排、逾時不重播與完整回讀。Ruff 檢查通過 |
| FlexSim 與 MCP stdio | 新建與移除空圖，另建三張 General 流程，分別測試出口 1、出口 2 和時間切換。測試 next 與 port 互轉、斷線補位、兩個分支的改接、合流及刪除孤立活動。另存重開、重設後檢查三個時間點 |
| 已安裝的 Codex | 由 app-server 透過本機正式 MCP 在新副本完成 52 次已回讀的修改，含 4 次建圖、19 次新增活動、20 次接線、2 次斷線、5 次重接及各 1 次刪除活動與空圖。以另一個 FlexSim 行程及 stdio 開啟另存檔驗證模擬結果。原有三張流程的可讀結構未變 |
| 回歸 | 另以獨立副本測試原有 13 項資源編輯工具及 10 個執行個體的舊版間距連線案例。時間 1、3、5 的兩個 Delay 分別持有 (10,0)、(0,10)、(0,0)，Sink 收到 10 個 Token |

三張圖均先延遲 1 個模型時間單位才到達 Decide。固定出口圖每 10 單位到達一件，分支延遲 3。時間切換圖每 3 單位到達一件，分支延遲 2。出口預設為 2，模型時間達 4 時切換至 1。下表每格依序為左線停留數、右線停留數、合流 Sink 累計抵達數。兩次獨立測試符合相同預期。

| 模型時間 | 固定出口 1 | 固定出口 2 | 時間切換 |
|---|---|---|---|
| 2 | 1、0、0 | 0、1、0 | 0、1、0 |
| 5 | 0、0、1 | 0、0、1 | 1、0、1 |
| 6.5 | 0、0、1 | 0、0、1 | 0、0、2 |

可用專案 Python 執行 `tests\e2e\flow_graph.py <可信測試模型>`，加 `--check-codex` 可檢查已註冊的 Codex 工具。模型須有普通流程連線樣板。測試包含副本另存、重開、重設與模擬。未以 GUI 目測繪圖效果，未評測自然語言選用工具的準確度。

## v0.3.2 Process Flow 活動與連線

在 Windows、FlexSim 2027.0.4、Bridge 6 驗收。安裝與啟動腳本、設定程式及相依套件清單保持與 v0.3.1 相同。

| 層級 | 結果 |
|---|---|
| 單元測試 | 217 項通過，包含重名、無效時間、舊版 Bridge、跨頁節點、佔用中的連線、循環、逾時及回讀失敗。Ruff 通過 |
| MCP 用戶端 | 1 項 stdio 整合測試通過。確認 95 個工具以及兩個新增工具的寫入註記 |
| FlexSim 實機 | 透過 stdio 對三張既有流程圖分別用全新副本測試。堆疊 next 與有間距的 port 連線均通過另存、重開及 Reset。其他流程圖的節點和連線保持一致 |
| Codex | 從已安裝的 app-server 在三份測試副本各建立四個活動和三條連線，再經獨立 stdio 程序開啟測試用另存檔驗證。原先的編輯和讀取案例另以獨立副本回歸 |

測試用每 10 個時間單位到達一次、從時間 0 開始的來源，接兩段各 2 的固定延遲及一個 Sink。於時間 1 和 3 分別觀察第一段和第二段持有 Token，時間 5 兩段皆清空，Sink 每個執行個體各收到一個 Token。過程中比對來源檔與輸入副本的 SHA-256。測試只涵蓋工具呼叫和模擬行為，未以 GUI 判讀繪圖效果或評測自然語言選擇工具的準確度。

以專案 Python 執行 `tests\e2e\flow_build.py <可信測試模型> --flow <既有流程名稱>`。選項 `--check-codex` 透過已註冊的 Codex 建立流程活動。加上 `--spaced` 驗證間隔連線，模型須已有相容樣板。多個執行個體用 `--instances` 指定預期數量。此測試會另存測試副本、重開、重設及執行模擬，只能用於可信的專用測試檔。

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

| 測試 | 檢查與實際結果 | 查核依據（原始日誌僅存本機） |
|---|---|---|
| Phase 0 | 12/14 20:45，時間 0 的 Queue 建立、類別、名稱、XYZ 移動、回讀及 3D 畫面均確認 | [技術紀錄](FEASIBILITY.md) |
| 1 連線 | 12/15 01:12 和 01:23，讀到版本、實例、模型完整路徑、second、停止狀態，兩輪起始 t=0 | 第二次啟動 |
| 2 建立 | 依序建立 Source1、Queue1、Processor1、Processor2、Processor3、Sink1。X 為 −10、−6、−2、2、6、10，Y=1、Z=0。Queue1 改成「待加工 區」再改回。 | 完整呼叫 |
| 3 連線 | 前述順序形成 5 條單向物流連線，來源與目的埠均為 1，雙向讀取一致。另測單獨連線、斷開及第二輸入埠。 | 再次啟動 |
| 4 屬性 | 到達間隔 10、TimeZeroArrival=1、Queue 容量 5000。每台機器容量 1、SetupTime=0、未啟用額外運輸。Operation 從數字 1 改為「加工 甲」後刪除，逐步回讀。 | 第一次呼叫 |
| 5、6 模擬和修改 | 01:12:05–01:12:29 以及重啟後 01:23:24–01:23:48。兩次各 135 次 stdio 呼叫，兩組模擬均停於 28,800 秒，改完第三站後產量增加 480 件。 | 第一次 · 重啟後 |
| 7 例外 | 不存在物件、重名、重複連線、不存在屬性、負時間、等待逾時均被拒絕。特製測試 Worker 暫停收件，使建立要求逾時，恢復後仍為空模型。接著切換模型，舊寫入被拒，關閉後驗證拒絕連線。 | 中斷與切換 |
| 8 重啟 | PID 12596 的專用測試程序正常退出後，start.bat 啟動 PID 50368。另以 PID 13472 驗證無檔案啟動，載入保存副本，讀到 6 個物件與 5 條連線，新增中文 Queue、移動、連接、斷開、設定停止時間。重啟 Codex app-server 讀到 user skill 與 61 個工具。沒有重啟使用者的桌面程式或 Windows。 | 重啟驗證 |
| 9 自然語言 | 01:15–01:18，Codex app-server 新對話實際載入 Skill。17 次 MCP 呼叫共 13 種工具，先檢視 6 物件、5 連線及站點秒數，再把 Processor2 從 15 改為 18，查回時間後 Reset、Run、Wait。Sink1 實收 1,598，平均 199.75 件／小時，未存檔。 | 對話與實際工具回覆 |
| P1 | 中文 Global Table 及列欄標頭寫入，鑽孔 15.5、裝配 20，將 15.5 改成 18，透過 CSV 還原。另存新檔後重新連線和讀表。統計 JSON 可匯出。 | 實際輸出 |
| 最終查核 | 01:29 獨立 .venv 執行 pytest 41 項通過，包含真實 stdio 初始化、輸入格式、權限與讀取安裝版本。Ruff 靜態檢查通過。01:31 另以全新 Codex app-server 執行 14 項查詢，模型無缺埠，Sink1 為 1918。 | Codex 讀回 |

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
