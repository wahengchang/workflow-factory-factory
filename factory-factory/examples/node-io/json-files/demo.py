"""Run the JSON and file nodes without an external formatter or model."""

import csv
import json
import sys
from pathlib import Path


def inventory(prompt):
    # Parse the rendered object and pass its values through to the AWE formatter.
    return json.dumps(json.loads(prompt), ensure_ascii=False)


def format_inventory(prompt):
    # AWE 0.1.0 puts the first executor's stdout between these markers.
    _, start, text = prompt.partition("\n--- TEXT START ---\n")
    payload, end, _ = text.rpartition("\n--- TEXT END ---")
    if not start or not end:
        raise SystemExit("找不到 AWE formatter prompt 的輸出區段。")
    return payload.strip()


def availability(prompt):
    facts = json.loads(prompt)
    on_hand = facts["on_hand"]
    incoming = facts["incoming"]
    received = facts["receipt_confirmed"]
    commit = None if on_hand is None else on_hand + (incoming if received else 0)
    row = {
        "on_hand": on_hand,
        "commit_now": commit,
        "incoming": incoming,
        "arrival_week": facts["arrival_week"],
        "promo_week": facts["promo_week"],
        "receipt_confirmed": "true" if received else "false",
    }
    path = Path("work/availability.csv")
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row), lineterminator="\n")
        writer.writeheader()
        writer.writerow(row)
    return f"已寫入 {path}"


def plan(saved_csv_path):
    # The prompt holds AWE's saved copy for this run.
    with Path(saved_csv_path).open(encoding="utf-8", newline="") as stream:
        row, = csv.DictReader(stream)
    commit = f'{row["commit_now"]} 件' if row["commit_now"] else "待確認"
    incoming_note = "已確認收貨" if row["receipt_confirmed"] == "true" else "待收貨確認後才納入"
    markdown = (
        "# 門市促銷計畫\n\n"
        f'- 促銷開始：第 {row["promo_week"]} 週\n'
        f"- 可先承諾：{commit}\n"
        f'- 入庫批次：{row["incoming"]} 件，預計第 {row["arrival_week"]} 週到貨，{incoming_note}。\n'
    )
    Path("work/plan.md").write_text(markdown, encoding="utf-8")
    return markdown.rstrip()


if __name__ == "__main__":
    step = {
        "inventory": inventory,
        "format": format_inventory,
        "availability": availability,
        "plan": plan,
    }[sys.argv[1]]
    print(step(sys.stdin.read().strip()))
