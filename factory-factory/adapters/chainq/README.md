# 選配 chainq

此處 flow.yaml 是只讀狀態橋接範例。將副本置於套件根目錄，換掉 PROJECT_ID 後由該目錄執行 chainq validate flow.yaml，再 run，驗證實際安裝版本的行為。套件本身不依賴 chainq。

若專案已使用 chainq，MP3b 同時將各 Stage 轉成專案專屬 flow.yaml。用 input 載入新題材，ai 讀取已展開的專案指令，cmd 連接另行驗證過的生產命令，write 保存檔案。將完整規格和巢狀 Schema 交給外部 validator。依安裝版本比對 flow 語法，保存 validate 和實跑證據，不可只靠靜態通過宣稱能跑。人工確認由外部 Agent 處理，不把 approve 寫進 flow。

局部實驗可使用 --pin、--to、--from；外部副作用另用獨立工作區。始終記錄模型、提示版本、哪些上游是沿用或重新執行。
