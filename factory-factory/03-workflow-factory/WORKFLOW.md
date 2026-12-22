# MP3b｜執行 L1，建立第一套 L0

依套件根目錄 LEARN.md 處理建置回饋。每次重要修正、繞路或有效的新方法由當前 Agent 隨手記錄，完成本階段前整理，不增加使用者問卷。

只使用 P/l1/GENERATE.md 定義的方法，第一組可用樣本或已標記的暫定案例，和 P/brief.json 的目標。真的寫 P/l0/workflow.json 與各階段文件。不要把本輪答案直接存成通用規則。

- stages 依序執行。instruction 填相對於 l0/ 的檔名，例如 stages/02-outline.md。id 使用可作為檔名的短英數與連字符，module_ids 和 rule_ids 引用已登記的 ID。每步都需列「單獨如何跑」，中間結果保存為各自的 JSON，最後一步能輸出 plan.json。用相同規格檢查每個案例。
- 在 P/lab/ 建立 domain-eval.md，對每一個 Q 說明評分需要查看的證據、何時棄權，及可比較的 A/B 方式。不讓評審讀到候選身份。另列局部測試 WF-2 或其他實際節點、模組測試和回歸案例。
- 用同一份 L1 換另一種需求或樣本做低成本遷移試驗。P/transfer.json 參考 templates/transfer.json。有第二組證據時，生成 P/transfer/workflow.json 和階段指令，實查步驟差異與原因。verified 僅代表曾產生第二個定義，需在報告註明有沒有渲染或評測。只改名字不算成功。缺樣本寫 pending 和待驗項目，不阻止第一套試跑。若只能用合成樣本，寫明 synthetic，不可視為真人偏好或外部驗證。
- 需要多套正式工作流同時運作時，使用新的 work/ID，複用已通過的 L1，保持各自版本獨立。參考 README.md。

完成後 advance，立即進入試跑。

若 state.json 有 parent，優先用 P/samples.md 和新來源生成 L0。原始 brief 只繼承已同意的範圍。若要改領域、標準或工具權限，不能沿用舊同意，改開新專案。若已裝 chainq 且適用，參照 adapters/chainq/README.md 補專案流程。
