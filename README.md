# Factory Factory ｜共用來源 Repo S

**一份持續維護的工作流建造工具。** 你在建立影片、文章或其他專案時提出的修正，可以變成下次建立工作流時能直接用到的訪談策略、驗收案例、框架或程式改進。

| 資料夾 | 功能 |
|---|---|
| factory-factory/ | 可攜的建置套件，含 START、組建各階段、狀態控制、試跑、Lab 和 LEARN。這也是要發給下游的原始碼。 |
| operations/ | 下游登記、回饋彙整、本地待辦、發行與版本差異計畫 |
| docs/ | 第一次演示、舊版接入、迭代與復原方式 |
| tests/ | 跨專案回歸測試 |
| examples/ | 一筆具體回饋如何成為長期修正 |
| .local/ | 本機名冊、收件匣和證據。首次執行建立，禁止提交 |
| dist/ | 給新專案的發行包，不隨 Repo 提交 |

## 三種日常用法

**要建立新工作流**　讓 AI 讀 docs/FIRST-LOOP.md。從發行包在新專案啟動，不在共用來源裡放每一份私人素材。新專案第一次與人確認需求和品質，驗收後照常生產。使用者只要像平常一樣說「我已經給了受眾，怎麼又問我？」。當前 AI 處理眼前需要，再記錄值得保留的部分，無需另一個角色旁聽。

**要整理建置回饋**　對任何能讀取 Repo S 的 AI 說「讀 MAINTAIN.md，掃描已登記專案。只整理本輪值得改進的問題，指出可能的層級和證據缺口」。本機指令只產生分類候選，不幫你決定哪些一定要改。

**要改進下一版**　說「依 MAINTAIN.md 重現這個問題，先寫一個會失敗的案例，再做最小修正，對其他領域跑回歸，準備下游更新計畫」。修改完成後，等另一個真實建置提供證據。

## 快速驗證

```bash
python3 -m pip install -r factory-factory/examples/awe/requirements.txt
sh operations/release-test.sh
mkdir -p dist
python3 operations/release.py pack dist/factory-kit-1.2.0.zip
```

Python 3.9+。共用維護工具以 macOS / Linux 為目標，使用標準庫與本機鎖。無須另開 API 或安裝服務。AI 訪談、歸因與創作仍由能讀寫專案的 Agent 負責。測試使用暫存目錄。AWE 範例的 PNG 檢查需預先安裝 Pillow，發行檢查使用本機測例。

修改 AWE 範例時，依[快速開始](factory-factory/examples/awe/README.md#快速開始)備妥 Chainq 1.0.0，執行 `sh operations/check-awe-examples.sh` 依序驗證發行檢查與兩套樣本的完整離線流程。

## 版本 1.2.0

新增 [建立自己的流程](factory-factory/examples/awe/README.md) 三個 AWE／Chainq 範本。從合成樣本試跑並行匯整、線性串接，以及透過交付 PR 留言核准的主視覺。

## 版本 1.1.1

確認紀錄的版本必須符合目前套件。上游在兩份 VERSION 一致時才能標記發行。掃描會回報異常的筆記目錄，更新計畫也會拒絕指向工作資料、背景素材或連結的路徑。詳見 [發行與復原](docs/RELEASE.md)。

## 版本 1.1.0

保留先前 1.0 的建置與生產控制器，新增 note、record、版本檔、回饋手冊與下游發行工具。掃描僅讀取已登記的本機工作目錄，預設不採集對話、成品、評分內容、用戶原話或 Git 歷史。沒有自動更新部署、長駐背景程序或自動合併。保留已驗收 L0 的穩定性優先。
