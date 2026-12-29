# 建立自己的流程

1. 確定題目、來源素材和要交付的檔案。複製整個 `examples/awe/` 做一份工作流範本。從 [建立流程](../../START.md) 確認受眾和驗收標準。
2. 依下面的交接表選一種流程。用 `awe.json` 定義輸入和執行器，用編號 Markdown 寫每步的輸入、工作與輸出。用 `FLOW.json` 標出並行與條件分支。
3. 先模擬試跑，再替換題目。看過每步的提示和產物後，才用真實模型。將素材放在試跑範圍內，讓範本只保留可共享的合成樣本。

本例使用 Chainq 1.0.0 及內附的 AWE 0.1.0，AWE 負責順序、分支、提示展開與交接紀錄。Python 啟動器將每次試跑放到獨立目錄，處理 GitHub 核准及本機產物。下文從來源 repo 根目錄執行。使用發行包時，把路徑前綴 `factory-factory/` 換成你的套件路徑。

## 快速開始

需要 macOS 或 Linux、Python 3.9+、Node.js 20+。將 Chainq 放入 PATH。

```sh
npm install -g @wahengchang2023/chainq@1.0.0
python3 -m pip install -r factory-factory/examples/awe/requirements.txt
TRIAL=factory-factory/examples/awe/trial.py
python3 -B "$TRIAL" start parallel --mock --var topic=陶藝工作室開放日
python3 -B "$TRIAL" start linear --mock --var topic=陶藝工作室開放日
python3 -B "$TRIAL" start linear --mock --var topic=社區二手書市集
```

兩組合成素材在 [samples.json](samples.json)。新題目使用 `--var 'topic=你的題目' --var 'material=你的素材'`。`--mock` 使用本機合成 PNG 與固定示範文字。移除 `--mock` 會用已登入的 Codex CLI。兩個看圖步驟都用 `codex exec --image` 附上場景 PNG。可用 `--mock-image` 保留 Codex，並將 Image API 換成合成 PNG。

真實出圖由同一個 OpenAI Image API 執行器負責。使用當前環境已配置的 `OPENAI_API_KEY`，預設模型為 `gpt-image-2.6-sunburst`。可用 `OPENAI_IMAGE_MODEL` 覆寫。每次請求一張 PNG，尺寸由流程選定。開始並行出圖或續跑混合出圖前會先載入 Pillow。若載入失敗，請在啟動試跑的 Python 環境依上方指令安裝或重裝 Pillow，再重試。確認這次有使用模型的授權再採真實模式。[Image API 文件](https://developers.openai.com/api/reference/resources/images/methods/generate)

每次試跑預設寫在套件內的 `work/awe-runs/<run-id>/`，終端會顯示本機路徑。可在子指令前加 `--run-root DIR` 改位置。所有命令使用同一位置來讀回該試跑。從列印的目錄可查看 `<phase>/.awe/runs/`、`<phase>.log` 和交付成果。可用 `chainq show <試跑目錄>/<phase> <step> --prompt` 查看完整交接提示。這些資料、憑證和輸出應留在本機。

## 1–N–1 並行匯整

| 步驟 | 輸入 | 產物與交接 |
| --- | --- | --- |
| [1.1 場景](parallel/1.1-scene.md) | 題目與素材 | 方形 `scene.png`，1024×1024 |
| [1.2.1 視覺](parallel/1.2-review/1.2.1-visual.md) | 同一張 PNG、題目 | 視覺設計師或攝影師的畫面觀察與建議 |
| [1.2.2 用途](parallel/1.2-review/1.2.2-use.md) | 同一張 PNG、題目 | 活動企劃或場地營運者的畫面觀察與建議 |
| [1.3 匯整](parallel/1.3-join.md) | 兩份評閱 | `review.md`，連結原始 `scene.png` |

兩支線各自看圖，由 AWE 在共同的上游快照並行，兩份評閱齊備才開始匯整。查 `visual-attachment.json` 和 `use-attachment.json` 的路徑、雜湊及 AWE 執行編號。PNG 或任一評閱失敗時停在失敗步驟。

## 線性串接

| 步驟 | 輸入 | 產物與交接 |
| --- | --- | --- |
| [1.1 撰稿](linear/1.1-draft.md) | 題目、合成素材 | 活動公告初稿 |
| [1.2 審稿](linear/1.2-review.md) | 初稿、素材 | 具體修訂意見 |
| [1.3 定稿](linear/1.3-final.md) | 初稿、審稿意見、素材 | `final.md` |

任一步失敗或文字為空即停止。用 `chainq show <試跑目錄>/linear 1.2 --prompt` 核對初稿交接，再查 `1.3 --prompt` 核對初稿和審稿意見。

## 混合流程與 PR 留言

| 階段 | 輸入 | 產物與交接 |
| --- | --- | --- |
| [1.1 構圖](hybrid-plan/1.1-composition.md) | 題目、素材、指定尺寸 | `composition.md` 與試跑編號 |
| 人工核准 | 核對本機構圖及版本 | 由試跑登記的 repo 擁有者在這張 PR 貼精確指令 |
| [尺寸分支](hybrid-render/1.1-size/FLOW.json) | 核准構圖、已登記尺寸 | 只跑直式 `1.1.1` 或方形 `1.1.2`，產出 `visual.png` |

使用已登入 github.com 的 GitHub CLI。以下找到本版的開放交付 PR，並用合成模式啟動直式試跑。AWE 在構圖後即停止。

```sh
TRIAL=factory-factory/examples/awe/trial.py
PR_NUMBER="$(gh pr list --repo wahengchang/workflow-factory-factory --base main \
  --head wahengchang/factory-139-pr-approval --state open --json number --jq '.[0].number')"
python3 -B "$TRIAL" check-pr "$PR_NUMBER"
python3 -B "$TRIAL" start hybrid --mock --pr "$PR_NUMBER" --size portrait --var topic=陶藝工作室開放日
```

檢視終端列出的 `composition.md`。由終端列出的帳號親自在交付 PR 貼上單行 `/approve-visual <run-id>`，只送出試跑編號。然後續跑。

```sh
printf 'run-id: '
read -r RUN_ID
python3 -B "$TRIAL" resume "$RUN_ID"
```

再用 `--size square` 啟動第二次試跑，即可驗證 1024×1024 的分支。每次有不同的編號。GitHub 查詢只使用 GET，核對指定公開 repo、同 repo 的交付分支、PR 編號和 PR ID、精確留言，以及登記擁有者的 GitHub 帳號與 ID。留言只用於比對，不會進入模型提示。將此範本接到自己的交付 PR 時，在 `trial.py` 換成該專案的 repo 與交付分支。此範本的核准帳號是個人 repo 的擁有者。

若需改構圖，把草稿另存成 Markdown，執行 `python3 -B "$TRIAL" revise "$RUN_ID" revised.md`。新版本有新的編號及獨立核准。直接改原構圖會使原編號的續跑失敗。成功後再次 `resume` 會核驗並回傳原圖路徑。

如果付費請求送出後結果不明，保留該試跑的請求登記並查證。再次 `resume` 會停在原請求，已安全寫入的原圖可直接完成登記。若另行找回該請求的原 PNG，執行 `python3 -B "$TRIAL" recover "$RUN_ID" /path/to/recovered.png`，會核對尺寸、完整壓縮串流及 Pillow 的像素解碼後完成。如果找不回原圖，保留原停點，只有經過明確決定才開新試跑並重新核准。

## 驗收

- [ ] 陶藝樣本各跑三條流程，書市集樣本驗證題目與素材一起替換。
- [ ] 並行兩個評閱各選一位合格候選角色，兩份附件紀錄對同一 PNG 路徑、雜湊和執行編號。匯整能追回具體畫面觀察。
- [ ] 線性跑完兩次交接，展示審稿收到初稿，定稿收到初稿與審稿。
- [ ] 兩種尺寸皆在核准前沒有 PNG。核准後查 AWE 執行紀錄與 PNG 實際尺寸。
- [ ] 錯誤編號、其他帳號、其他 PR、額外文字或構圖改版均不觸發出圖。
- [ ] 重複續跑回傳同一張 PNG。未知結果停住，人工復原後能讀回原圖。

### 維護者驗收

從來源 repo 根目錄執行。先依快速開始備妥 Pillow 與 Chainq 1.0.0。

```sh
sh operations/check-awe-examples.sh
```

依序執行 `sh operations/release-test.sh` 和 `python3 -B tests/runnable_examples.py`。任一段失敗時整組指令會以非零狀態結束。第二段使用本機 Chainq 和合成模型／GitHub 替身，涵蓋兩題的三條流程與混合流程的兩種尺寸。可在指令尾端加上新的本機輸出目錄保存矩陣證據。

歷史 [Chainq YAML 狀態橋接](../../adapters/chainq/README.md) 依原入口保留。
