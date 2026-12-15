# 診斷及復原

保留第一個錯誤、物件路徑、行號、事件、模擬時間和操作識別碼。區分 MCP 參數驗證、Bridge 失聯、FlexScript 編譯與模型執行錯誤。先查 `flexsim_get_capabilities`。若無編譯器或主控台讀取能力，僅根據可取得的診斷及使用者提供的訊息分析。沒有 Bridge 錯誤不等於模型沒有 FlexScript 錯誤。

定位物件後，讀取相關輸入、連線、屬性與可取得的程式碼。保留原值或使用可還原的模型副本。每次只修正一個原因，以相同輸入重新驗證。若原錯誤未能重現，回報已排除項目及仍待確認的條件。

| 現象 | 最先查證的事 |
|---|---|
| Undefined variable | 變數拼字、宣告順序、範圍及事件是否真的提供 item 或 port。 |
| Could not finish parsing | 往前找首條編譯錯誤，再查缺漏的括號、引號及語句結尾。 |
| Data type void does not support property | 找到點號左邊的運算式，確認是否把無回傳值的方法當成 Object。 |
| Too many parameters passed | 核對當前版本方法簽章及適用類別，別混用事件參數和 API 參數。 |
| Invalid Object Reference | 檢查重設或切換模型、物件離站或被銷毀。捨棄舊參照，重新查物件。 |
| Object not found | 按頁列出名稱與路徑，確認中文、空白、改名、容器層級和目前執行個體。 |
| Label not found | 先列出標籤，分辨是在固定設備、FlowItem 還是 Token。讀取時不要自行新增。 |
| LINK PARITY ERROR | 暫停相依修改。檢查失效節點、銷毀後存取或接收與移動的先後次序。若在儲存或重設時重現，保留原檔與最後正常副本，僅在副本縮小範圍。 |
| Table Index Error | 核對表格是否存在，欄列從 1 開始，索引不可超過實際大小。檢查標頭與排序是否變動。 |
| Connection Error | 先判斷是裝置連線或通訊失敗。設備面檢查端點、方向、已佔用的埠與重複邊。 |
| 時間不前進 | 比對兩次狀態、停機時間、是否待確認對話框、是否有新到達及後續事件。不要直接重設。 |
| FlowItem 無法移動 | 查上下游 WIP、加工及阻擋時間、容量、等待人員或搬運、SendToPort 和批次規則。 |
| 統計全零 | 確認模擬有前進、統計重設時點、是否已離站、量測對象及分母。無樣本用未知表示。 |
| Bridge disconnected 或 timeout | 檢查 GUI 是否仍開啟、有無阻塞對話框、Bridge 是否已載入。重新列出執行個體，再核對模型與 session。先讀取變更結果，避免重複建立。 |

Bridge 使用 Windows 事件迴圈的 ticker。若已被其他功能占用，不強行覆蓋。FlexSim 的 fileopen 介面同時只能開啟一個檔案。模型長期保持該介面開啟時避免並用。一般 FlexSim 視窗若未載入 Bridge，先保護未儲存變更，勿為恢復連線擅自關閉原視窗或改動其他模型。需要另開受支援的視窗時用已安裝的「FlexSim MCP 2027」捷徑。重新核對新視窗中的目標路徑與工作階段。

以上為排查順序。舊版本的 [Autodesk 社群無效節點案例](https://forums.autodesk.com/t5/flexsim-forum/what-is-link-parity-error-size/td-p/13529092) 和[剖析失敗案例](https://forums.autodesk.com/t5/flexsim-forum/process-flow-freeze/td-p/13594424)僅供定位線索，仍需以目前模型實際錯誤驗證。
