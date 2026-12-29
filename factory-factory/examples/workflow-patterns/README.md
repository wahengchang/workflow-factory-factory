# 建立自己的流程

從下面挑一個近似的範例，**複製整個 `workflow-patterns/`**，再改該流程的 `awe.json`、編號 Markdown 和 `samples.json`。先寫每步需要的輸入與應交付的產物，再用明確的引用串起步驟。用 Chainq 檢查和操作，AWE 依編號與 `FLOW.json` 執行。

| 範本 | 步驟和交接 | 停點及成品 |
| --- | --- | --- |
| `parallel/` | `1.1` 產場景，`2.1.1` 選視覺設計師或攝影師，`2.1.2` 選活動企劃或場地營運者。兩支線各自附上 `1.1` 同一張 PNG，`2.2` 明確引用兩份結論。 | 兩路都完成才匯整。產物是同一張方形 PNG 與 Markdown。 |
| `linear/` | `1.1` 用題目與樣本寫初稿，`1.2` 引用初稿寫具體評語，`1.3` 引用初稿和評語來定稿。 | 任一步失敗時停住。產物是 Markdown 定稿，AWE 留下兩次交接的提示詞和輸出。 |
| `mixed/` | `draft/1.1` 產主標和構圖。Agent 展示並等原對話核准。續跑先核對試跑與版本，`render/1.1` 讀核准尺寸，`FLOW.json` 只選對應出圖支線。 | 構圖完成即停。核准後只產一張指定尺寸 PNG。 |

改步驟順序時，一起更新下游的 `{{ steps["…"].output }}` 和 `awe.json` 的執行器對應。平行分支只取共同上游。出圖支線用已封存的構圖，不調用模型重寫。混合流程的 Agent 入口在 [ENTRY.md](ENTRY.md)。

## 準備本機

需 macOS 或 Linux、Python 3.9+，以及支援 AWE 資料夾的 Chainq。使用既有的 `chainq check`。若本機 Chainq 說明只有 `flow.yaml`，可用以下固定版本從源碼啟動，需 Bun 和 Git。這兩份工具放在獨立目錄。

```sh
tool_dir=$(mktemp -d)
git clone https://github.com/wahengchang/chainq.git "$tool_dir/chainq"
git -C "$tool_dir/chainq" checkout --detach 6b8179fc31e43e80474d1fcef4904a53e97df193
git clone --depth 1 --branch v0.1.0 https://github.com/wahengchang/ai-workflow-engine.git "$tool_dir/awe"
mkdir -p "$tool_dir/bin" "$tool_dir/chainq/node_modules/@wahengchang"
ln -s "$tool_dir/awe" "$tool_dir/chainq/node_modules/@wahengchang/ai-workflow-engine"
cat > "$tool_dir/bin/chainq" <<'SH'
#!/bin/sh
exec bun "$(dirname "$0")/../chainq/src/cli/index.ts" "$@"
SH
chmod +x "$tool_dir/bin/chainq"
export PATH="$tool_dir/bin:$PATH"
```

從 Factory Factory checkout 根目錄開始，以下指令皆以範例資料夾為工作目錄。

```sh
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

三個範本用 `{{ input.topic }}`。文字執行器為需要素材的撰稿與構圖步驟，從 [samples.json](samples.json) 讀取與題目相符的資料。新增自己的題目時，可補同名素材。所有範本預設題目為「陶藝工作室開放日」。

## 1–N–1 並行匯整

```sh
FACTORY_WORKFLOW_MODE=mock chainq run parallel --var 'topic=陶藝工作室開放日'
FACTORY_WORKFLOW_MODE=mock chainq run parallel --var 'topic=社區二手書市集'
```

每次試跑用 `parallel/.awe/runs/<AWE-run-id>/` 保存原圖 `demo/scene.png` 及 AWE 紀錄。場景為 1024×1024。在輸出列出的 `2.2` Markdown 看匯整結果。兩個分支的 AWE stderr 各記錄實際附件路徑及 SHA-256，並且各自只收到 `1.1` 的圖。在 live 模式，各呼叫一次 Codex CLI `--image <同一PNG>`。

```sh
chainq show parallel 2.1.1 --err
chainq show parallel 2.1.2 --err
chainq show parallel 2.2 --raw
```

## 線性串接

```sh
FACTORY_WORKFLOW_MODE=mock chainq run linear --var 'topic=陶藝工作室開放日'
FACTORY_WORKFLOW_MODE=mock chainq run linear --var 'topic=社區二手書市集'
chainq show linear 1.2 --prompt
chainq show linear 1.3 --prompt
chainq show linear 1.3 --raw
```

每次試跑用 `linear/.awe/runs/<AWE-run-id>/`。成稿是 `1.3` 的 Markdown。查舊次試跑請在 `show` 加 `--run <AWE-run-id>`。

## 混合流程

請在原對話讓 Agent 讀 [ENTRY.md](ENTRY.md)。使用 `--size portrait` 或 `--size square` 分別準備兩個試跑。以下指令只產生構圖和待核准編號，可離線看停點。

```sh
python3 -B demo.py prepare --mode mock --size portrait --var 'topic=陶藝工作室開放日'
python3 -B demo.py prepare --mode mock --size square --var 'topic=陶藝工作室開放日'
python3 -B demo.py prepare --mode mock --size square --var 'topic=社區二手書市集'
```

`work/mixed/<試跑編號>/` 會有 `composition.md` 和試跑設定。有核准時另存 `approval.json`，有送件時另存 `main-visual.json`，收到並核對尺寸後交付 `main-visual.png`。直式為 1024×1536，方形為 1024×1024。初段及後段 AWE 紀錄分別是 `draft-awe.json`、`render-awe.json`；兩段的原始 AWE 紀錄在各自的 `.awe/` 內。

## 真實模型與檢查

已獲准執行真實模型時，文字用已登入的本機 Codex CLI。並行模式出圖、混合模式續跑讀取現有環境變數 `OPENAI_API_KEY`。一次請求一張 PNG，預設 `gpt-image-2.6-sunburst`。可在並行試跑或準備混合構圖前設定 `OPENAI_IMAGE_MODEL` 覆寫，並確認該模型支援指定尺寸與 PNG。混合流程在準備時固定模型。並行、線性把 `FACTORY_WORKFLOW_MODE=mock` 改成 `FACTORY_WORKFLOW_MODE=live`，混合把 `--mode mock` 改成 `--mode live`。保護本機 `.awe/`、`work/` 和金鑰。

- 並行交付一張 1024×1024 PNG 與匯整。兩份支線的附件路徑與雜湊一致，提示詞各自沒有另一支線的輸出。
- 線性審稿的提示詞含初稿，定稿的提示詞含初稿與審稿兩份，成稿只保留對應題目素材。
- 混合核准前沒有圖片或請求紀錄。核准後的 AWE 紀錄只執行一種尺寸。確認圖片尺寸、核准版本與重跑原圖雜湊。兩種尺寸各跑一次。
- 換題時查提示詞與成品的題目，並核對新題材的樣本素材。
- mock 執行器產固定色塊 PNG 與合成文字，可驗流程、參照、核准及尺寸。live 用於驗證模型、視覺判讀和 API 回傳品質。

舊版 Chainq 的狀態橋接請見 [adapters/chainq](../../adapters/chainq/README.md)。
