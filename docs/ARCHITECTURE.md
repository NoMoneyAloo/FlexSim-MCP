# 程式架構與安全界線

Codex 使用官方 MCP Python SDK 的 stdio 協定。run.py 建立匯入路徑，server.py 掛載各工具模組，工具交由 Client 和 protocol.exchange 跨程序傳送 JSON。FlexSim 端由 bootstrap.fs 將 worker.fs 編譯到 VIEW 的暫存節點。Skill 僅負責操作規則與知識，不具備裝置控制權。

## 一次操作如何完成

1. launcher.py 透過登錄找到可執行檔，啟動時傳入官方 /maintenance runscript /scriptpath。保留 GUI，不使用滑鼠或模擬鍵盤進行日常控制。Bridge 使用 FlexSim 的 setticker 每秒至多 12 次檢查要求，有其他 ticker 時拒絕接管。
2. 實例以隨機工作階段識別碼、程序 ID、程序建立時間和可執行檔路徑辨識。檔案 IPC 目錄 Windows DACL 限目前帳號，不設 TCP、HTTP、Shell 或 Python 執行端點。同一帳號內的程式和已開啟模型必須可信。
3. 一個 stdio 程序維持一條目標綁定。單一可用實例才可自動讀取，任何寫入都要先明確連線。選錯目標或斷線會撤銷寫入資格。Worker 比較模型 Tools 節點參照與 currentfile，變更就遞增 generation，舊版本的命令被拒絕。
4. Python 以執行緒鎖串行化一組修改及回讀，用 Windows 位元組範圍鎖協調不同程序的單次交換。以替換檔案方式發布完整要求，記錄序號、到期時間、session、隨機要求 ID。Worker 在行動前消費序號，忽略舊序號。Python 只接收匹配的回應，等待上限通常為每次交換 6 秒，未重試修改。跨程序間的多步編輯並非交易，請避免同時修改同一物件。
5. 修改用 Object.create、getProperty、setProperty、setLocation、contextdragconnection 及 labels。工具在另一要求再讀狀態，核對物件類別、位置、屬性及雙向埠。例外或部分成功列入 error，有疑義先重讀。等待模擬用非同步輪詢，可取消等待，不會取消模擬。
6. 每項工具操作的識別碼、耗時、結果代碼與程序記錄於 logs/operations.jsonl。可還原的原值保存在實例目錄 history。未將標籤與程式內容寫入通用操作紀錄，驗收原始回覆另受 logs 目錄管理。Active model 的另存會改變目前路徑，需重新綁定。

## 擴充工具

先查本機 Help 與 Autodesk 版本文件，在專用模型驗證。新增 tools 下的模組，實作 register(tool, client)，定義英文工具名稱、docstring 和型別驗證。在 server.py 註冊，更新能力清單、worker.fs 的固定操作分支、單元與真正 stdio 測試。讀寫操作先限定物件與值域，再設計回讀方式。修改 Bridge 協定時遞增版本。不要把任意模型文字作為可執行程式碼。新領域知識放在 skills/flexsim/references，於 SKILL.md 加入選讀條件。

## Bridge 11 的貨架規格

舊版 Bridge 拒絕帶有深度或分格數的新請求，避免忽略欄位後寫入不同規格。Bridge 11 只對空 Rack 開放這兩個參數。先以 setSize 修改 Y 向深度，再調整 SlotsPerBay、跨數、層數及間距，最後還原指定底面中心並回讀。深度不改變 X 向格數，分格則會縮小每格寬度。

## Bridge 10 的幾何與配置

`geometry.fs` 讀回實際轉換的角點與原生 slotItems，Python 端驗證型別、完整性及頁序。先檢查 isVirtual，避免讀取虛擬紀錄時將它實體化。`layout.fs` 會先核對整批名稱、類別與空倉條件，再執行變更。網格寫入只使用固定原生屬性，不接受任意屬性路徑。程序在歷程保留初始狀態，另一次查詢核對變更。批次失敗不自動重播或回滾。

## Bridge 9 的 Token 數值規則

建圖工具先驗證活動類型、參數配對、標籤名稱及數值，再讀取模型快照。Bridge 在建立前核對 AssignLabels 原型，以原生 Entering 目標及一列名稱、數值寫入。另存一份型別明確的指派記錄。讀回、改名、接線、刪除共用 `bridge/flow_labels.fs` 核對原生欄位、程式旗標和記錄的一致性。沒有記錄或內容不同就保留活動。這個記錄用來辨識工具可處理的結構，不能驗證模型來源。

Decide 的判斷程式是固定字串。標籤名、數字、命中出口各自存放在子節點，不拼接到程式碼。執行時只查進入 Token 上已存在的數值標籤，缺少時不建立標籤。檢視只辨識相符的規則，無須執行模型程式。改動後由 Python 重新取得整張圖，核對新節點與其他節點是否符合預期。

## Bridge 8 的 FlexScript 編輯

scripts.py 以名稱、欄位和流程活動編號定位。scripts.fs 只比對原生類別、直接變數和列舉的事件。讀取使用 getEvent，確認新增事件才呼叫 assertEventWithCode。還原未設定的事件時，先檢查有無監聽者，移除後以 rebindobjectattributes 更新快取，再確認事件參照已清除。拒絕多義、複合或受保護的節點。沒有通用的執行指令。

預檢在 VIEW 暫存節點的第一行加入固定回傳值。FlexSim 解析整段程式後，檢查該節點能否立即回傳指定常數，隨即移除節點。這個步驟不執行候選程式本體。實測 buildnodeflexscript 的回傳碼無法區分語法正誤。預檢也無法驗證實際事件的參數與模型引用，完整錯誤訊息仍需查閱編譯器主控台。只應編輯可信任的程式。

伺服器與 Bridge 各保留一筆預覽，綁定目標、工作階段、模型代次、原值與程式開關。Bridge 額外比對物件與欄位的節點參照。確認時只提交識別碼與目標，變更內容取自先前預覽。寫入前建立本機 history，另發一次讀取核對全文或數值。還原會重新檢查現值與歷程並再次預檢。模型事件可能自行產生其他變更，復原欄位無法撤銷這些效果。

## Bridge 7 的流程建構和修改

flow_build.py 先讀取流程目錄或完整圖形。flow_graph.py 驗證端點、出口順序、前驅和可達路徑，預測斷線、換線與刪除後的整張圖。刪除後按原順序重新計算節點及邊的目標編號。成功必須經獨立請求比對，遇到錯誤保留原狀紀錄並要求先重新檢查。

flow_build.fs 建立 General 後透過原生 attachObject 綁定圖本身並驗證執行個體。Decide 可使用固定出口或單次時間切換，時間值經型別與範圍檢查後填入固定判斷式。inspection.fs 只辨認完全相符的受管規則，不執行模型文字。

flow_links.fs 在同一次 Bridge 呼叫中重查連線數、可達性、雙向端點和連線資料。next 使用 nodebreak 解除兩端指標。port 直接改接另一個 port 時將現有輸入端移至新目的地並更新原連線的目的參照，保留原出口順位。斷線時只移除通過檢查的普通連線與其耦合。連線樣板限制沿用 Bridge 6。

## Bridge 6 的流程活動

flow_build.py 在明確連線且停止於時間 0 時，逐頁讀取同一流程。建立活動前檢查名稱、座標和固定時間。連線前按節點序號、名稱和類別核對兩端，檢查輸入、輸出及可達路徑，拒絕循環。每次寫入都記錄操作前的流程和請求，另發讀取比對原有節點與預期差異。多步操作失敗時不自動重送或回滾。

flow_build.fs 將三種活動對應到 FlexSim 2027 的固定活動庫節點，以 createinstance 指定既有流程為父節點。只在剛新增的活動設定數值型間隔或延遲。垂直堆疊使用 next 與 prev。間隔配置會複製同一模型內的普通連線資料，重新指定來源、目的及兩端的耦合。單獨建立一般 3D 埠連線會在流程重設時消失。

上述結構依賴 FlexSim 2027.0.4。遇到不同版本應先用副本驗證另存重開、重設、Token 流向及其他流程結構。工具不接受任意程式、活動庫路徑或樣板路徑。

## Bridge 5 的資源修改

Client 只允許已明確綁定的 Bridge 5 發出資源編輯。worker.fs 以 editResource 分流，所有寫入都受執行狀態檢查。操作前記錄原值，Bridge 再核對呼叫端讀到的狀態。每次修改後用另一個查詢核對。出錯時先查 history 和目前狀態，沒有自動重送或跨操作交易。

- inspection.fs 的參數寫入分支共用參數表讀取邏輯，以模型內唯一的參數名設定儲存值。保留動態公式和代理值。
- resource_names.fs 和 group_edit.fs 只處理指定種類的全域資源和直接成員。清單和群組改名不會改寫腳本裡的文字。
- list_edit.fs 只操作無欄位、沒有等待請求的全域 General List，逐筆檢查分區數量、時間和內容。增減項目可能改變原生事件或統計。
- flow_edit.fs 驗證節點序號、名稱、類型與相關原值。分支修改限於交換同一個 Decide 的兩個既有輸出埠。固定延遲以數值更新，公式保留原樣。

## Bridge 4 的唯讀操作

inspection.fs 提供四種固定查詢，分別從模型 Tools 節點下的 ParameterTables、GlobalLists、Groups、ProcessFlow 讀取。由 Python 的 8 個工具組合列舉及明細要求，Bridge 在回傳前完成分頁。工具輸入只作字面名稱比較或分區鍵，不接受可執行程式或樹路徑。已連線的舊 Bridge 會在送出新操作之前收到 needs_new_bridge 錯誤。一般 3D 物件查詢仍僅涵蓋頂層。

全域 List 透過實際節點讀取，與流程內清單分開。群組使用直接成員。流程邊取自 next 耦合及輸出埠，保留同名節點與跨頁參照。這些邊只表達結構，不能完整推導 Token、子流程或事件的動態行為。模型切換沿用既有 session 與 generation 核對。

## Bridge 3 的封裝方式

啟動器從安裝目錄讀取 worker.fs，嵌入 library、schedule、job_shop、removal、agv 的固定分支，依 validation.CLASS_PATHS 產生建立及移動的白名單。啟動時只展開隨程式發行的片段。MCP 參數一律以 JSON 資料送至已編譯的 Worker。執行階段不接受腳本或資源庫路徑作為可執行內容。受管事件監聽器保存在對應示例的模型內。開啟舊模型不會安裝這些監聽器。

移除操作額外核對短效票券、模型識別、目標節點參照、名稱、座標、連線及表格清單。同名物件已被替換或預覽後變更時會拒絕。無法檢查任意外部程式或使用者腳本內的文字引用。無交易式復原。
