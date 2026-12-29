# 發行、升級與回復

首次發行的共同版本是 1.1.0。兩個 VERSION 分別服務 Repo S 和下游。下次改動時同步修改兩者、提供簡短發行摘要，對每個候選保留回歸結果。原有的 v1.0 ZIP 可繼續獨立使用。

## 1.2.0 更新

發行清單新增 AWE／Chainq 範本、合成樣本與本機試跑程式。可用 [流程範本](../factory-factory/examples/awe/README.md) 的驗收清單重跑。本機試跑目錄留在發行包之外。執行檢查前，在所用 Python 環境安裝 `python3 -m pip install -r factory-factory/examples/awe/requirements.txt`。發行檢查包含離線的 PNG 解碼、HTTP 回傳、人工復原與 B 核准邊界測例。若變更 AWE 範例，依[快速開始](../factory-factory/examples/awe/README.md#快速開始)預先準備 Chainq 1.0.0，再執行 `sh operations/check-awe-examples.sh`。這個入口先跑發行檢查，再跑完整的本機 Chainq 離線矩陣，並回傳任一段的失敗。

## 1.1.1 更新

封存 confirmation 前會比對草稿與安裝版本。上游 move released 同時檢查兩份 VERSION。若 learning/notes 存在但不是目錄，scan 將該來源列入 errors。plan 拒絕非標準相對路徑、連結、隱藏資料、work 和 background，僅允許白名單中的 .gitignore 與背景說明檔作為例外。若舊版 manifest 有這類項目，請人工比對。manifest 是比對基準，沒有數位簽章，使用前仍需核對來源。

## 只把乾淨的建置工具帶到新專案

在 S 執行 `sh operations/release-test.sh`、`mkdir -p dist`、`python3 operations/release.py pack dist/factory-kit-1.2.0.zip`。pack 僅包含白名單檔案並新增 .factory-manifest.json，內容記錄每份檔案的初始指紋。既有同名 ZIP 不覆蓋。使用者樣本、工作、收件匣不進發行。

## 已有專案

從 S 執行 `python3 operations/release.py plan /absolute/path/to/A/factory-factory`。只產生報告，不改下游。版本一致也要檢查差異。
- keep-local 表示只有下游變了，保留。
- review-upstream 表示上游變了，下游仍是原版，可先在副本套用。
- conflict 表示兩邊都變了，需逐檔處理。

手動套用或合併時，保留完整原版、work/ 和背景資料，先在獨立分支或複本重跑適用驗收。核准後才能替換工具檔及新的基準 manifest，記下仍保留的本地差異。出現退步時恢復原工具版本和同版 manifest，保留已完成的工作。既有工廠、資料格式或引擎若有不相容變更，先做遷移及回復測試。舊的 L0 不必每次重建。

## 從 v1.0 開始

既有原始版本沒有 manifest，plan 會停下，不能假設沒有本地修改。可先把舊版 work/ID 以 1.0.0 登記，讀到過去的階段轉換，但不會憑空生成質性回饋。需要 note 功能時優先在另一個全新目錄啟用新版。需遷移的專案另比對舊基準 ZIP 與本地版本，備份後選擇性導入。不可將新版 manifest 直接蓋在舊版目錄當作完成升級。
