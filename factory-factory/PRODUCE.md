# L0 日常執行 / 試跑共用手冊

每次用新題材跑一次。先 status。只在 trial 或 production 使用。開新會話可由 START.md 回到此處；production 不要啟動首次訪談。若使用者只給一句話，從 brief 和已批准的預設值補齊非關鍵內容，標記假設。缺題材只問題材。

1. 讀 P/l0/workflow.json、P/spec.json、P/l1/DOMAIN.md、P/l1/framework/PLAN.md、P/lab/domain-eval.md。新 RUN 使用日期加短 ID，限英數、底線和 -。執行 `python3 factory.py new ID RUN`。回傳目錄記為 R。中斷後直接沿用未完成的 R，不重建。
2. 填入 R/input.json，依 workflow 的 stages 順序讀 instruction、處理新資料，逐步寫 R/checkpoints/<id>.json。每筆含所用輸入、輸出、執行方式及必要的修正原因。產出 R/plan.json。不可讀取保留題作品來模仿。
3. 執行 `python3 factory.py render ID RUN`。這一步會執行專案的本地 engine.py。失敗查看 R/attempts/ 最新紀錄，限同一 RUN 修正計畫兩次或 spec 的更低上限。未成功不得跳到評分。成功回傳主檔絕對路徑。重渲染會重設 review，需重新評。
4. 打開作品本體。評審讀實際文字、視覺或音訊，按 spec 每一個 Q 提供分數與具體證據，填 R/review.json。看不到必要媒體就改用可用工具抽樣或請人驗證，禁止靠路徑、生成意圖打分。無獨立模型時用同一 Agent 自評，明寫限制。成本不可得填「未知」，不能猜成零。執行 `python3 factory.py finish ID RUN`，未過門檻保存該次失敗並使用新 RUN。避免無限重試，達預算就交付受阻原因。
5. production 時先交付成品和一句重要限制，可附一行如何回饋。無需逐次問是否同意。沒有對外發布授權就只在本地輸出。trial 時回 04-lab/TRIAL.md 繼續。
