# 從給定來源產出 Markdown 文章

這個可執行範例將一份 Markdown 轉為 `article.md` 和按內容需要產生的 `artifact-1.md`、`artifact-2.md` 等靜態配件。模型步驟只能讀輸入及程式取得的直接連結文字。執行完成後，文章開頭會標出 `ready`、`limited` 或 `blocked`。

## 執行

需要 Python 3.9+、Chainq 1.0.0（內附 AWE）和已登入的 Claude CLI。在 Factory Factory 套件內執行：

```sh
python3 -B examples/source-grounded-article/run.py \
  examples/source-grounded-article/example.md work/article-demo
```

可把合成範例換成自己的 Markdown，再傳入新的輸出路徑。需要固定模型時可加 `--model`，預設用 Claude CLI 的 `sonnet`。本機要從其他位置啟動 Chainq 時可傳 `--chainq /path/to/chainq`。

成品放在輸出目錄。來源快照、每次模型請求的用量、AWE 各步輸入與輸出，以及查核結果放在同層的 `<輸出目錄>.run/`。這些紀錄含輸入與引用原文，請保存在本機。

## 來源到成稿

```text
Markdown → 直接連結快照 → 核對引句 → 提出候選題 → 選題
         → 大綱 → 草稿與配件 → 事實查核 → 編輯查核 → 修訂
         → 程式驗證 → 模型評分 → Markdown 交付
```

八個編號 Markdown 步驟由 AWE 執行。Chainq 檢查流程，並讓執行器保留每一步的交接。選題提示詞沿用清理過的 GEPA 候選，以來源、問題範圍和讀者的用途提出候選題。選題程式在固定的候選順序中取第一個核心有依據的題目。撰稿時依素材採用決策指南、資料整理或公告等結構。

Python 確認引句確實位於指定來源與段落。支援 `P2` 和來源相符的 `S1:P2`。寫檔前再次核對引用、來源範圍、配件連號和相對連結。另一次同模型評分檢查文章的聚焦、結構、可用性和配件用途。模型查核可能漏判語意，需依試跑成品判斷品質。

| 狀態 | 交付 |
| --- | --- |
| `ready` | 核心問題有依據，程式檢查與品質判定通過 |
| `limited` | 有可回答的部分，並附來源不完整、縮題、品質或執行限制 |
| `blocked` | 沒有可回答的核心問題，`article.md` 交代缺少的素材 |

抓取範圍是輸入直接給定的公開 HTTP(S) 文字頁。讀取失敗或截斷會記錄在快照和成稿。跑到執行器故障時會交付 `limited` 報告並回傳非零結束碼。每次使用新的輸出路徑，可保留原先的試跑紀錄。

這個範例供下游複製和試跑。要把它放入 Factory Factory 專案的正式 L0，按 [START](../../START.md) 完成需求確認和試跑驗收。GEPA 搜尋與資料集保留在開發階段。
