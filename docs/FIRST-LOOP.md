# 第一次從建置拿到回饋

以下 Video 是例子，Article 依相同步驟。Repo S 是目前這座共用庫，A 是日後的獨立專案。它們不必共用 Git 歷史。

## 1. 建立 A

解壓 Repo S 發出的日常套件到一個新專案，AI 讀 A/factory-factory/START.md，執行初次 init。以下所有 factory.py 指令都在 A/factory-factory 執行。確認 work/video/state.json 已存在。若 AI 已經初始化就用 status video，不重複 init。

## 2. 即刻留下經驗

假設訪談階段你發現 AI 又問了背景中已經說明的受眾。正常說出你的修正即可。當前 AI 先修正本案，再執行下列步驟，無需等工作流完成。

```bash
python3 factory.py note video n001
# AI 按 LEARN.md 填好 work/video/learning/drafts/n001.json
python3 factory.py record video n001
```

看 examples/lesson.json 的示意內容。保持當前值 stage 和 version，勿抄案例假造證據。即使訪談尚未通過都能記。失敗或中斷時草稿可續填。更正另建 ID。回饋不會解除驗收關卡。

## 3. 讓 S 看見

在 Repo S 根目錄執行，將範例路徑換為實際已授權絕對路徑。版本要填該專案目前使用的套件版本。每個 work/<ID> 登記一個匿名別名，路徑和別名須一對一。

```bash
python3 operations/ops.py register video /absolute/path/to/A/factory-factory/work/video 1.1.0
python3 operations/ops.py scan
python3 operations/ops.py list
```

下一個合作專案用另一個別名。停用讀取用 disable video。掃描只讀本機指定目錄。每次重讀並去重，無新增就不必再請模型看舊紀錄。失聯或無效來源會顯示 errors 且退出 2，其他健康專案仍可匯入。查到錯誤先查該路徑及 JSON 語法，不要把缺報判為成功。停用不會清掉既有本機歷史。

## 4. 下次怎麼接手

Repo S 的 Agent 讀 MAINTAIN.md，用 show 查看線索，按授權讀下游單筆 notes 文件再分析。無直接檔案權限可由下游人員提供去識別化摘要，不要提交整份 .local 或原始素材。使用者可在專案中途或完成後要求整理，不依賴每日排程。
