# Global Tables 的能力範圍

先查已註冊的工具及 `flexsim_get_capabilities`。如果未開放資料表操作，明確說明目前無法直接讀寫或匯入匯出。統計 JSON 匯出只涵蓋模擬統計，不能當作任意 Global Table 的 CSV 匯出。

## FlexSim 2027 文件已確認的介面

- `Tools.get("GlobalTable", name)` 取得工具節點，`Tools.create("GlobalTable")` 建立新表工具，兩者回傳 treenode。先確認同名表不存在及具備建立權限。
- `Table(name)` 可搜尋多種表，包含統計收集器與計算表。寫入前核對實際類型。`numRows`、`numCols` 回傳整數。以 `t[row][col]` 存取，列在前、欄在後，兩者都從 1 起算。
- `setSize(rows,cols)` 可變更大小。縮小會影響原資料，不能當成讀取前置作業。以 `getRowHeader`、`getColHeader` 讀標頭，以 `setRowHeader`、`setColHeader` 修改。
- CSV 相關的 `importtable`、`exporttable` 在 Commands.xml 有記載，兩者的引數順序和標頭旗標須分別確認。匯入前檢查編碼、分隔符號、欄位數、前導零、數值及字串。匯入後回讀列數、標頭和抽樣儲存格，避免直接覆寫既有表格或檔案。

## Bridge 2 實機流程

1. 連線後確認 `global_tables` 為真。先查 `flexsim_list_tables`，精確比對名稱。新表用 `flexsim_create_table(name, rows, cols)`。最多 100 列、50 欄且總計 400 格，僅適用標準純量 Global Table。
2. 用 `flexsim_get_table` 先讀標頭與內容。個別儲存格用 `flexsim_get_table_cell` 和 `flexsim_set_table_cell`。使用 1 起算的 row 與 col。整表寫入用 `flexsim_write_table`，傳 values 二維陣列，選填 row_headers、column_headers。保持形狀不變。表內容在讀寫間被改動會中止。
3. `flexsim_export_csv` 只建立新檔。匯入時先確認覆寫範圍，再將同尺寸資料交給 `flexsim_import_csv`。僅允許專案 logs/exchange 內的 UTF-8 CSV 純檔名，檔案上限 128 KiB，單次 IPC 另限 30,000 ASCII 字元。左上格留空，首列是欄標，首欄是列標。數字型文字、可被試算表誤判為公式的文字與前置單引號會以額外的單引號保護。匯入後再次查詢比對。
4. 2026-12-15 實測「工單」中文表名、工序與秒數。寫入「鑽孔」及 15.5，暫改 18，再匯入原 CSV 還原，回讀一致。無法辨識的複合或程式格不要強制覆寫。

依據本機 `help/FlexScriptAPIReference/Data/Tools.xml`、`Data/Table.xml`、`help/CommandReference/Commands.xml` 及 logs/extras-verified.txt。
