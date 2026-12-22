# 第一次試跑

依套件根目錄 LEARN.md 處理建置回饋。每次重要修正、繞路或有效的新方法由當前 Agent 隨手記錄，完成本階段前整理，不增加使用者問卷。

讀 PRODUCE.md 與 04-lab/LAB.md。在完成前無需請使用者逐段確認。

1. 先用 spec.trial_topic 跑一件，題目原文放入 topic。若需要背景，優先用已提供的真實內容。為演示創造的虛構內容清楚標註。按照正式模式做 new → Agent 執行 stages → render → 讀作品 → review → finish。
2. 若未通過，記錄故障，依 LAB.md 區分修內容、改流程或修引擎。凍結候選後用 spec.holdout_topic 跑第二件，一樣保留完整紀錄。保留題不能當成改善提示的素材。兩個題目各要一個不同 RUN，串行執行。預算不足不能先冒用成功狀態。
3. 將兩個通過 run 的 ID 寫到 P/trials.json，例如 {"trial":"demo01","holdout":"blind01"}。檢查真實主檔可讀、成功 render 的證據、Q 的實際評語、可追溯性、不同結果間的退步。回看 P/transfer.json。將報告寫 P/acceptance.md，列兩個作品相對路徑、已驗證能力、未知、下一步。
4. advance 將檢查版本、題目、成品和評分後進入 accept。實際作品的主觀判斷無法由檔案存在性代替。未取得使用者驗收不進入日常模式。
