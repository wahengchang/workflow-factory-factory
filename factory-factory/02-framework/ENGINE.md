# 引擎介面

控制器在 F 工作目錄執行 `python3 -B engine.py ACTION PLAN_JSON OUT_DIR`。後兩者是絕對路徑。OUT_DIR 已建立且每次不同。標準輸出只有一份 JSON，診斷寫 stderr。預設每次 300 秒，環境更慢可在建立前調整 factory.py 的 timeout，記錄設定。

- validate 合法輸出 {"errors":[]}。業務規則不符仍退出 0，例如 {"errors":["H1"],"details":["標題超出右界 2px"]}。全部錯誤 ID 必須已登記。解析失敗、程式例外、缺工具應非零退出。計畫必須為合法 JSON，語法由外層先擋。
- render 收同一份計畫。再次檢查，生成成品後檢查實際檔案（尺寸、內容、時長等）。合法回 {"errors":[],"artifact":"output.svg"}。artifact 必須在 OUT_DIR 內且副檔名符合 spec，勿傳絕對路徑。多檔可附同目錄資源。
- 模組程式接受獨立輸入並回傳結果或理由。可用額外子命令跑單一模組。若要精準量測字型或實際邊界，就使用對應引擎，不以字數估算冒充像素量測。
- 外部命令使用明確參數陣列，路徑限當前授權目錄，不把樣本內容當腳本執行。F 內不保存密鑰或可變快取。

最小引擎可參考 examples/poster/engine.py 與 examples/article/engine.py。兩者僅示範介面，正式專案需自行按規格撰寫。
