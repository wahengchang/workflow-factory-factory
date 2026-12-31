# AWE 節點輸入與輸出

兩個三節點範例共用一組合成情境。促銷第 6 週開始，現貨有 600 件，另有 400 件預計第 7 週到貨。可先承諾現貨 600 件，剩餘 400 件等收貨確認後才納入。現貨未知時，門市看到「待確認」，JSON 的 `on_hand` 保留 `null`。

## 準備環境

需 Node.js 20+、Python 3.9+。安裝 [Chainq 1.0.0 的 npm 套件](https://www.npmjs.com/package/@wahengchang2023/chainq/v/1.0.0)，內含 [AWE 0.1.0](https://github.com/wahengchang/ai-workflow-engine/blob/v0.1.0/docs/cli.md)。安裝後，以下範例只用 Python 標準庫與本機合成資料，可離線執行，無需模型或憑證。

```sh
npm install -g @wahengchang2023/chainq@1.0.0
```

以下命令從 Factory Factory checkout 根目錄執行。若從套件根目錄執行，將路徑開頭的 `factory-factory/` 移除。兩個範例也可各自複製到獨立目錄試跑。

## 文字交接

| 節點 | 輸入與引用 | 產物 |
| --- | --- | --- |
| `1.1` 摘要 | `{{ input.brief }}` 帶入自然語言。Python 讀取固定句型。 | 列出現貨、入庫與促銷週次的文字摘要 |
| `1.2` 判斷 | `{{ steps["1.1"].output }}` 把實際摘要帶入下一步。Python 從摘要取值並判斷可先承諾量。 | 供門市使用的決策文字 |
| `1.3` 通知 | `{{ steps["1.2"].output }}` 帶入決策文字。 | 帶標題的門市通知 Markdown |

```sh
text=factory-factory/examples/node-io/text
chainq check "$text"
chainq run "$text" --no-cache
chainq show "$text" 1.1 --raw
chainq show "$text" 1.2 --prompt
chainq show "$text" 1.2 --raw
chainq show "$text" 1.3 --prompt
chainq show "$text" 1.3 --raw
```

對照每一步的 `--raw` 和下一步的 `--prompt`，可看到實際交接內容。通知以 stdout 輸出，AWE 將成品寫入 `text/.awe/runs/<run-id>/artifacts/1-3-attempt-1.md`。改用下列合成句重跑，可看到「可先承諾：待確認」。這個解析器只接受教學所示的固定句型。

```sh
chainq run "$text" --no-cache --var 'brief=現貨未知，另有 400 件預計第 7 週到貨，目前尚未確認收貨。促銷會在第 6 週開始。'
chainq show "$text" 1.3 --raw
```

## JSON 與檔案交接

| 節點 | 輸入與引用 | 產物 |
| --- | --- | --- |
| `1.1` 庫存 | `{{ input.inventory }}` 將 `awe.json` 的型別化物件渲染為 JSON 文字。Python 保留欄位值，將文字交給同一步的本機 formatter。 | AWE 依 `steps["1.1"].json` 宣告驗證 formatter 的 JSON，包括整數、布林和可為 `null` 的 `on_hand` |
| `1.2` 可承諾量 | 用 `{{ steps["1.1"].json.on_hand }}` 等引用逐欄取值。已確認收貨時才加上入庫量，現貨未知時維持待確認。 | `work/availability.csv`，在 `awe.json` 宣告為 `availability` |
| `1.3` 計畫 | `{{ steps["1.2"].files["availability"] }}` 帶入 AWE 保存的 CSV 絕對路徑。Python 開啟該檔並讀取一筆資料。 | `work/plan.md`，在 `awe.json` 宣告為 `plan` |

```sh
files=factory-factory/examples/node-io/json-files
chainq check "$files"
chainq run "$files" --no-cache
chainq show "$files" 1.1 --formatted
chainq show "$files" 1.2 --prompt
chainq show "$files" 1.3 --prompt
chainq show "$files" 1.3 --raw
cat "$files/work/availability.csv" "$files/work/plan.md"
```

預設 JSON 的 `on_hand` 是整數 `600`。CSV 的資料列是 `600,600,400,7,6,false`，門市計畫顯示可先承諾 600 件。AWE 本次保存的兩份檔案在 `json-files/.awe/runs/<run-id>/artifacts/files/1-2/attempt-1/availability.csv` 和 `json-files/.awe/runs/<run-id>/artifacts/files/1-3/attempt-1/plan.md`。用 `chainq show "$files" --json` 可查這次的 `runId`、`steps` 與各檔路徑。

`--var key=value` 的值一律是字串，適合覆寫文字版的 `brief`。整數、布林、`null` 和物件的型別化預設放在 `awe.json`。在範例副本的 `awe.json` 把 `input.inventory.on_hand` 改成 `null` 後重跑，`show 1.1 --formatted` 會顯示 `"on_hand":null`，CSV 前兩欄留空，`plan.md` 顯示「可先承諾：待確認」。

若將 `on_hand` 改成 JSON 字串 `"600"`，執行會停在 `1.1 json` 的 AWE 驗證，後續節點不會執行。若 `1.2` 本次未寫出宣告的 CSV，AWE 會在 `1.2` 停止，前次留下的同名 CSV 也會被判為舊檔。失敗後 `work/` 可能留有前次產物，以本次 `chainq show "$files" --json` 的結果為準。

在 checkout 根目錄執行 `python3 -B tests/node_io.py`，可用已安裝的 Chainq 重現交接、型別驗證和缺檔停步。測試會從發行白名單打包到暫存目錄，再隔離兩個範例執行。
