# 故障排除

先看工具回應的 ok、error.code、operation_id 及模型路徑。診斷只需執行 doctor.bat。不要把整份設定、原始碼、資料表或模型對外公開。

| 狀況 | 處理 |
|---|---|
| 有 FlexSim 程序但沒有 instances | 該視窗可能由原生捷徑開啟。先保留未存工作，再用桌面 FlexSim MCP 2027 重新開啟目標。沒有自動附掛能力。 |
| no_bridge、select_instance | 重新列出實例，確認路徑。多個模型同名時使用完整檔案路徑與實例 ID。 |
| connect_required | 用 flexsim_connect 明確指定目標。只讀狀態不會授予後續寫入資格。 |
| ticker_busy 或啟動失敗 | 既有 ticker 不會被取代。檢查授權、路徑、版本與是否有其他外掛使用 ticker。不要直接停用其他外掛。 |
| model_changed | 開啟新模型或另存會改變識別。拋棄舊物件參照，重新列舉與綁定，確認相關物件後才能寫入。 |
| timeout、expired、instance_closed | 未確定命令是否已執行。先檢查程序或阻塞中的對話框，重連後回讀實際狀態。不要直接重播建立、連線或修改。 |
| wait_timeout | 只有等待到期。查目前時間和執行旗標，決定繼續等待或暫停。若時鐘不前進，查速度、停止時間、剩餘事件和暖機。 |
| unsupported_object、not_found | 核對頂層物件名稱、容器層級、版本、大小寫與空白。工具不接受任意 Tree Path。 |
| duplicate_name、duplicate_connection | 查已存在的物件、方向及兩端埠。批次可能只完成部分，查明後僅補缺項。 |
| invalid_input、verification_failed | 核對類別、屬性名、值域、模型時間單位和 history。不要用直接寫 Tree Node 的方式強行修改。 |
| unsupported_table_data、table_changed | 遇到複合格、程式格或表格已變動時停止。重新讀表核對型別、尺寸和標頭。 |
| 統計缺漏或為零 | 核對物件類型、最後統計重設與實際停止時間。查 Source 到達模式、下游埠和 UseTransport。沒有已離站件時平均停留時間為 null。 |
| AssignLabels 被拒或缺少標籤參數 | 以實際連線的能力清單為準。重開 Codex 更新輸入規格，以 start.bat 另開副本，查 Bridge 9、flow_assign_labels 及 flow_label_decision。既有活動若 label_managed=0，保留原狀。 |
| 零值分流不符 | 核對兩端使用完全相同的標籤名稱，值須為數字。缺值與字串「0」都不等於數字 0。重讀兩個出口的編號、目標及 tokens_in。 |
| 找不到腳本工具 | 確認 doctor 顯示 109 個工具，完整重開 Codex，用 start.bat 另開副本，連線後核對 Bridge 8 以上與 script_edit。 |
| invalid_preview 或 script_changed | 先回讀現值和活動編號。預覽只保留最新一筆，10 分鐘後失效，須重新預覽並核對。若剛才逾時，請先確認實際變更。 |
| original_too_large 或 request_too_large | 原程式或新內容超過可安全往返的上限。保留原值，不分段覆寫。 |
| FlexScript 問題 | 先呼叫 flexsim_check_model_flexscript，再查看 FlexSim Compiler Console。只會送出檢查，無法由 valid=null 判定編譯成功。詳見 Skill 的 debugging.md。 |
| Codex 沒有工具 | 開新對話後再查，核對 doctor.bat 和 codex mcp get flexsim。若使用非互動 codex exec，可能回報 interactive approval is unavailable in exec mode。請用可確認工具請求的互動對話。 |

日誌位於專案 logs。history 下的舊值可供手動比對。若以新檔保存，請使用工具回傳的完整路徑，重開後先核對模型再進行其他編輯。
