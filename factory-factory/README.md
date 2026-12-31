# AI Workflow Factory Factory · v1.3.0

依套件根目錄 LEARN.md 處理建置回饋。每次重要修正、繞路或有效的新方法由當前 Agent 隨手記錄，完成本階段前整理，不增加使用者問卷。

繁體中文版・可攜資料夾・首次共建，驗收後直接出片或交付其他約定成品。

## 兩分鐘啟動

想從可執行的範本建立自己的流程時，從[三條 AWE 範本](examples/workflow-patterns/README.md)挑選並行、線性或混合流程。

想練習 AWE 節點之間如何傳值，從[節點輸入與輸出範例](examples/node-io/README.md)試跑文字、JSON 與檔案交接。

1. 在各個專案分別解壓一份。把參考作品、品牌規則、舊工作流、好與不好的案例放到 background/，或直接告訴 Agent 哪些現有目錄可讀。可只有一份背景簡報。新專案請用乾淨 ZIP，勿把其他專案的 work/ 複製過去。
2. 在有檔案及終端能力的 Agent（例如 Codex CLI 或 OpenCode）開啟該專案。送出以下內容。

> 讀取 factory-factory/START.md 並開始執行。背景在 factory-factory/background/。先讀，缺少必要決策才一次問一題。和我確認需求與品質標準後，自行建好領域工廠及第一套工作流，試跑給我驗收。保留現有專案原檔。

3. 看完試作品，可說「採用這版」或「我喜歡開頭，但中間有一段讀不懂」。不必解釋技術原因。驗收後，在新對話只要說「讀 factory-factory/START.md，沿用已驗收版本。這次的題材是……」。若 Agent 可持續記住入口，可直接給新題材。

**依賴與界線**　需 Python 3.9+ 和一位能讀寫檔案、執行本機命令的 AI Agent。控制器只用標準庫，沒有綁定模型或要求 API Key。Agent 及各專案引擎仍可能需要自己的工具、登入、授權、模型費用與網路。解壓不會自行啟動 AI，亦不會發布到外部服務。單一專案由一個 Agent 寫入，避免同時操作同一目錄。使用具備敏感素材的模型前請確認資料處理範圍。

## 三層的分工

| 層 | 包含 | 何時用 |
|---|---|---|
| L2 | START.md、00–04、控制器、契約及模板 | 從背景建立新領域 |
| L1 | work/ID/l1/DOMAIN.md、GENERATE.md、framework/ 及同專案規格 | 用樣本建立不同種類的 L0 |
| L0 | work/ID/l0/workflow.json、各階段指令與鎖定的 L1 | 依新題材交付成品 |

Lab 橫跨三層。試跑區分第一套 L0 成功、L1 能再建立另一份定義、第二份定義已實際運行三種證據。驗收第一套不代表其他領域也成功。所有例子都是本地測試素材，不是已校準的創作評審。

## 檔案與接手

| 路徑（均相對 work/ID/） | 用途 |
|---|---|
| state.json、events.jsonl | 目前階段、內容指紋及確認原文。中斷用 status 繼續，勿自行跳階。 |
| brief.json、research.md、spec.json | 需求、證據、禁止事項、試跑題與驗收標準 |
| l1/framework/ | 引擎程式、操作範圍、計畫格式、測試 |
| l0/、transfer.json | 第一套工作流及第二組樣本的驗證狀態 |
| runs/RUN/ | 每次輸入、步驟結果、計畫、各次嘗試和正式輸出 |
| runs/RUN/render.json | artifact 相對該 RUN 的主檔位置 |
| runs/RUN/review.json、finish.json | 有證據的主觀評審、門檻與結果 |
| lab/、feedback.jsonl、history/ | 實驗協議、偏好紀錄和版本備份 |

## 操作速查

由 Agent 操作。從套件根目錄執行。ID 與 RUN 用英數字、-、_，開頭英數。

| 指令（前綴為 python3 factory.py） | 行為 |
|---|---|
| init ID / status ID | 建立或查詢下一步，不覆寫同名目錄 |
| check ID / advance ID | 檢查當前階段；後者通過後記錄版本、前進 |
| validate ID brief brief.json | 單獨檢查一份 JSON，路徑相對 work/ID/ |
| approve ID agree '使用者回覆' | 首次同意需求及標準後，進入自動建置 |
| new ID RUN / render ID RUN / finish ID RUN | 配合 PRODUCE.md，分步建立、輸出、核對評分 |
| approve ID accept '使用者回覆' | 確認試作品後切換日常模式 |
| derive ID NEW_ID | 沿用同一已確認範圍，為新一批樣本複製已驗收 L1。保留原 L0 |
| reopen ID workflow | 備份當前定義、重新開啟相應步驟，該步驟及下游需重驗 |

### 同一座工廠換一批新樣本

告訴 Agent「沿用 ID 的工廠，用這批樣本另建 NEW_ID 工作流，保留原版」。先確認領域、輸入輸出與硬規則相容。執行 derive，將新資料來源、不同需求及觀察寫入 work/NEW_ID/samples.md，再用 status NEW_ID 回到 MP3b。新題材沿用現有 L0 時不要 derive。要改驗收標準或新增工具權限，請創建另一個專案重新確認。

### 失敗、修改及恢復

在已封存的定義發生變動以前，先用 reopen 開啟最早需要修改的階段。配置會複製到 history/；既有 runs/ 保留。復原時先另備份目前定義，把對應快照中的配置、目錄和 state.json 一起還原，核對 status，再檢查舊成品。不要覆蓋原始素材。reopen 只能保存操作當刻內容，已被外部修改時需從原備份還原。對引擎做實驗時，先在隔離工作區執行。控制器不強制實作 OS 隔離或權限邊界。

### 驗證範圍

contracts/ 提供標準 JSON Schema。內建檢查器只支援隨附契約採用的關鍵字，另檢查空白、樣板佔位符、規則 ID、版本和兩題分數。templates/ 中的 <<填入內容>> 需替換，整數、選項請按實際決策修改。experiment.json 是可選 Lab 規劃示例。引擎實際能力、語意、偏好及有無真正獲准，仍由操作者與驗收者負責。Python 指令並非認證機制。

## 離線自測

`python3 selftest.py` 在暫存目錄模擬兩個專案，跑完刪除。無需連網。包含 SVG 海報與 Markdown 步驟文章。測試中固定給分、同意與素材都是模擬資料，不會進正式工作區。範例引擎示範介面，不能直接代表完整的影片、3D 或審美能力。chainq 為選配，見 adapters/chainq/README.md。
