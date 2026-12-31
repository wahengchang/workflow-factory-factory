# 建立自己的流程

從下面挑一個近似的範例，**複製整個 `workflow-patterns/`**，再改該流程的 `awe.json`、編號 Markdown 和 `samples.json`。先寫每步需要的輸入與應交付的產物，再用明確的引用串起步驟。用 Chainq 檢查和操作，AWE 依編號與 `FLOW.json` 執行。

| 範本 | 步驟和交接 | 停點及成品 |
| --- | --- | --- |
| `parallel/` | `1.1` 產場景，`2.1.1` 選視覺設計師或攝影師，`2.1.2` 選活動企劃或場地營運者。兩支線各自附上 `1.1` 同一張 PNG，`2.2` 明確引用兩份結論。 | 兩路都完成才匯整。產物是同一張方形 PNG 與 Markdown。 |
| `linear/` | `1.1` 用題目與樣本寫初稿，`1.2` 引用初稿寫具體評語，`1.3` 引用初稿和評語來定稿。 | 任一步失敗時停住。產物是 Markdown 定稿，AWE 留下兩次交接的提示詞和輸出。 |
| `mixed/` | `draft/1.1` 產主標和構圖。Agent 展示並等原對話核准。續跑先核對試跑與版本，`render/1.1` 讀核准尺寸，`FLOW.json` 只選對應出圖支線。 | 構圖完成即停。核准後只產一張指定尺寸 PNG。 |

改步驟順序時，一起更新下游的 `{{ steps["…"].output }}` 和 `awe.json` 的執行器對應。平行分支只取共同上游。出圖支線用已封存的構圖，不調用模型重寫。混合流程的 Agent 入口在 [ENTRY.md](ENTRY.md)。

## 準備本機

需要 macOS 或 Linux、Python 3.9+、Node.js 20+。本例與 PR 留言版都用 Chainq 1.0.0，套件內附 AWE 0.1.0。從 Factory Factory checkout 根目錄準備環境，再進入範本目錄。

```sh
npm install -g @wahengchang2023/chainq@1.0.0
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r factory-factory/examples/workflow-patterns/requirements.txt
sh operations/release-test.sh
cd factory-factory/examples/workflow-patterns
umask 077
chainq check parallel
chainq check linear
chainq check mixed/draft
chainq check mixed/render
```

| 題目 | 合成素材 |
| --- | --- |
| 陶藝工作室開放日 | 週六 14:00–17:00、親子可參加、現場示範拉坯、名額 20、無已公布費用 |
| 社區二手書市集 | 週日 10:00–15:00、可交換二手書、不收破損書、名額 20、無已公布費用 |

三個範本用 `{{ input.topic }}`。啟動器從 [samples.json](samples.json) 讀取與題目相符的資料，並傳進 AWE 的 `input.material`。新題目可以加上 `--var 'material=你的素材'`，也可以在樣本檔補同名素材。所有範本預設題目為「陶藝工作室開放日」。

## 1–N–1 並行匯整

```sh
python3 -B demo.py start parallel --mode mock --var 'topic=陶藝工作室開放日'
python3 -B demo.py start parallel --mode mock --var 'topic=社區二手書市集'
```

每次試跑用 `parallel/.awe/runs/<AWE-run-id>/` 保存原圖 `demo/scene.png` 及 AWE 紀錄。場景為 1024×1024。同目錄的 `demo/review.md` 為匯整報告，可點選其中的 `scene.png` 原圖連結。兩個分支的 AWE stderr 各記錄實際附件路徑及 SHA-256，並且各自只收到 `1.1` 的圖。在 live 模式，各呼叫一次 Codex CLI `--image <同一PNG>`。

```sh
chainq show parallel 2.1.1 --err
chainq show parallel 2.1.2 --err
chainq show parallel 2.2 --raw
```

## 線性串接

```sh
python3 -B demo.py start linear --mode mock --var 'topic=陶藝工作室開放日'
python3 -B demo.py start linear --mode mock --var 'topic=社區二手書市集'
chainq show linear 1.2 --prompt
chainq show linear 1.3 --prompt
chainq show linear 1.3 --raw
```

每次試跑用 `linear/.awe/runs/<AWE-run-id>/`。成稿為 `demo/final.md`，AWE `1.3` 保留同一份顯示內容。查舊次試跑請在 `show` 加 `--run <AWE-run-id>`。

## 混合流程

請在原對話讓 Agent 讀 [ENTRY.md](ENTRY.md)。使用 `--size portrait` 或 `--size square` 分別準備兩個試跑。以下指令只產生構圖和待核准編號，可離線看停點。

```sh
python3 -B demo.py prepare --mode mock --size portrait --var 'topic=陶藝工作室開放日'
python3 -B demo.py prepare --mode mock --size square --var 'topic=陶藝工作室開放日'
python3 -B demo.py prepare --mode mock --size square --var 'topic=社區二手書市集'
```

`work/mixed/<試跑編號>/` 會有 `composition.md` 和試跑設定。有核准時另存 `approval.json`，有送件時另存 `main-visual.json`，收到並核對尺寸後交付 `main-visual.png`。直式為 1024×1536，方形為 1024×1024。初段及後段 AWE 紀錄分別是 `draft-awe.json`、`render-awe.json`；兩段的原始 AWE 紀錄在各自的 `.awe/` 內。

## 真實模型與檢查

已獲准執行真實模型時，文字用已登入的本機 Codex CLI。並行模式出圖、混合模式續跑讀取現有環境變數 `OPENAI_API_KEY`。一次請求一張 PNG，預設 `gpt-image-2.6-sunburst`。可在並行試跑或準備混合構圖前設定 `OPENAI_IMAGE_MODEL` 覆寫，並確認該模型支援指定尺寸與 PNG。混合流程在準備時固定模型。把 `--mode mock` 改成 `--mode live` 可啟用真實模型。並行也可用 `--mode live --mock-image`，讓真實 Codex 讀取合成圖。並行先確認 Codex exec 支援附件與隔離參數，且本機已登入，再進入出圖。Codex 在空白工作目錄讀 stdin、使用唯讀沙箱，隔離個人設定並關閉網頁搜尋與工具。已驗證 Codex CLI 0.174.0。保護本機 `.awe/`、`work/` 和金鑰。

- 並行交付一張 1024×1024 PNG 與匯整。兩份支線的附件路徑與雜湊一致，提示詞各自沒有另一支線的輸出。
- 線性審稿的提示詞含初稿，定稿的提示詞含初稿與審稿兩份，成稿只保留對應題目素材。
- 混合核准前沒有圖片或請求紀錄。核准後的 AWE 紀錄只執行一種尺寸。確認圖片尺寸、核准版本與重跑原圖雜湊。兩種尺寸各跑一次。
- 換題時查提示詞與成品的題目，並核對新題材的樣本素材。
- mock 執行器產兩版共用的固定 PNG 與合成文字，可驗流程、參照、核准及尺寸。live 用於驗證模型、視覺判讀和 API 回傳品質。

舊版 Chainq 的狀態橋接請見 [adapters/chainq](../../adapters/chainq/README.md)。
