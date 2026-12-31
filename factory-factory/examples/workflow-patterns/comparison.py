"""Text fixtures and final image prompt shared by both comparisons."""


def visual_prompt(prompt, composition):
    return prompt + "\n\n按以下已核准內容出圖。\n\n" + composition


def mock_text(step, topic, sample, prompt):
    if step == "visual":
        return "角色：視覺設計師\n\n觀察：中央大矩形與右側小矩形在中段重疊，建議拉開距離。左上大面積留白，建議在此放主標。"
    if step == "use":
        return "角色：活動企劃\n\n觀察：底部色塊和中央矩形相接，建議在下方放報到指引。右側另有小色塊，建議將親子參加提醒安排在右側。"
    if step == "join":
        return f"# {topic}｜雙支線匯整\n\n原圖：[scene.png](scene.png)\n\n{prompt.split('<!-- handoff -->', 1)[1].strip()}"
    if step == "review":
        return "請把時間移到標題下方，保留名額，避免推論費用。"
    if step == "final":
        return f"# {topic}\n\n{sample}\n\n活動資訊以主辦方公告為準。"
    if step == "plan":
        return f"# {topic}\n\n主標：{topic}\n\n構圖：中央主體，左上保留主標區，底部保留活動資訊區。\n\n{sample}"
    return f"# {topic}｜初稿\n\n歡迎參與。{sample}"
