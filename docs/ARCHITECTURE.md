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
