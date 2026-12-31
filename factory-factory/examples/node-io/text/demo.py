"""Run the three text nodes on the tutorial's synthetic sentence pattern."""

import re
import sys


def summarize(brief):
    match = re.fullmatch(
        r"現貨(?:有 ([0-9]+) 件|(未知))，另有 ([0-9]+) 件預計第 ([0-9]+) 週到貨，"
        r"目前(尚未確認收貨|已確認收貨)。促銷會在第 ([0-9]+) 週開始。",
        brief,
    )
    if match is None:
        raise SystemExit("請沿用教學句型，替換現貨、件數、週次或收貨狀態。")

    on_hand, unknown, incoming, arrival_week, receipt, promo_week = match.groups()
    stock = unknown or f"{on_hand} 件"
    return (
        f"現貨：{stock}\n"
        f"入庫：{incoming} 件，預計第 {arrival_week} 週到貨，{receipt}\n"
        f"促銷：第 {promo_week} 週"
    )


def decide(summary):
    match = re.fullmatch(
        r"現貨：(未知|[0-9]+ 件)\n"
        r"入庫：([0-9]+) 件，預計第 ([0-9]+) 週到貨，(尚未確認收貨|已確認收貨)\n"
        r"促銷：第 ([0-9]+) 週",
        summary,
    )
    if match is None:
        raise SystemExit("無法讀取上一步的庫存摘要。")

    stock, incoming, arrival_week, receipt, promo_week = match.groups()
    received = receipt == "已確認收貨"
    if stock == "未知":
        commit = "待確認"
    else:
        on_hand = int(stock.removesuffix(" 件"))
        commit = f"{on_hand + (int(incoming) if received else 0)} 件"
    incoming_note = "已確認收貨" if received else "待收貨確認後才納入"
    return (
        f"- 促銷開始：第 {promo_week} 週\n"
        f"- 可先承諾：{commit}\n"
        f"- 入庫批次：{incoming} 件，預計第 {arrival_week} 週到貨，{incoming_note}。"
    )


def notice(decision):
    return f"# 門市促銷通知\n\n{decision}"


if __name__ == "__main__":
    step = {"summarize": summarize, "decide": decide, "notice": notice}[sys.argv[1]]
    print(step(sys.stdin.read().strip()))
