"""Chainq entry for the conversation gate, and AWE step executors."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from image_api import (
    DEFAULT_MODEL, SIZES, Stopped, image_result, locked, sha256, verify_png,
    write_bytes, write_json,
)

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "work" / "mixed"
TOPIC = "陶藝工作室開放日"
ID = re.compile(r"[a-f0-9]{32}")
AWE_ID = re.compile(r"[\w-]+", re.ASCII)


def topic_and_body(prompt):
    topic_line, _, body = prompt.partition("\n")
    if not topic_line.startswith("題目："):
        raise Stopped("步驟提示詞第一行須為題目")
    return topic_line.removeprefix("題目：").strip(), body.strip()


def execution_mode():
    mode = os.environ.get("FACTORY_WORKFLOW_MODE")
    if mode not in ("mock", "live"):
        raise Stopped("請明確設定 FACTORY_WORKFLOW_MODE 為 mock 或 live")
    return mode


def selected_model():
    return os.environ.get("OPENAI_IMAGE_MODEL") or DEFAULT_MODEL


def awe_dir(workflow):
    run_id = os.environ.get("AWE_RUN_ID", "")
    if Path.cwd() != ROOT / workflow or not AWE_ID.fullmatch(run_id):
        raise Stopped("請透過 Chainq 執行此步驟")
    return Path.cwd() / ".awe" / "runs" / run_id


def mock_text(kind, topic):
    samples = json.loads((ROOT / "samples.json").read_text())
    facts = samples.get(topic, "活動詳情待公布。")
    if kind == "visual":
        return (
            "## 視覺設計師\n以配色和版面觀察。\n"
            "- 左半是陶土色，可用於強調主體。\n- 右半偏米白，可加深文字顏色以留出主標區。"
        )
    if kind == "use":
        return (
            "## 場地營運者\n以區域辨識觀察。\n"
            "- 中央色塊交界清楚，可用分區標牌提示動線。\n"
            "- 右側色塊沒有任何物件，可預留報到資訊，實際通道寬度仍待確認。"
        )
    if kind == "review":
        return "將「活動資訊」改為「時間與參加方式」，把時段放在項目首位。費用資訊放在末項。"
    if kind == "draft-visual":
        return (
            f"## 主標\n{topic}\n\n## 構圖\n"
            "主體置中偏下，上方留主標。以暖色主體和淺色背景建立對比。"
        )
    if kind == "join":
        return f"# {topic}\n\n視覺設計師建議右側米白區留標題。場地營運者建議沿中央色塊交界放分區標牌。"
    if kind == "draft":
        return f"# {topic}\n\n## 活動資訊\n\n{facts}"
    return f"# {topic}\n\n## 時間與參加方式\n\n{facts}"


def codex_text(prompt, image=None):
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    with tempfile.TemporaryDirectory(prefix="factory-codex-") as workspace:
        answer = Path(workspace) / "answer.md"
        cmd = [
            "codex", "--ask-for-approval", "never", "exec",
            "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral",
            "--no-read-memories", "--no-subagents", "--web-search", "disabled",
            "--output-last-message", str(answer),
        ]
        if image is not None:
            cmd.extend(("--image", str(image)))
        cmd.append("-")
        result = subprocess.run(
            cmd, input=prompt, text=True, cwd=workspace, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if result.returncode or not answer.is_file():
            raise Stopped(f"Codex CLI 沒有交付回覆（退出碼 {result.returncode}）")
        return answer.read_text().strip()


def text_step(kind, prompt):
    image = None
    if kind in ("visual", "use"):
        image_line, _, prompt = prompt.partition("\n")
        image = awe_dir("parallel") / "demo" / "scene.png"
        if image_line != f"Image: {image}":
            raise Stopped("支線輸入不是本次 AWE 試跑的場景 PNG")
        data = image.read_bytes()
        verify_png(data, SIZES["square"])
        print(f"attachment={image} sha256={sha256(data)}", file=sys.stderr, flush=True)
    topic, _ = topic_and_body(prompt)
    if kind in ("draft", "draft-visual"):
        samples = json.loads((ROOT / "samples.json").read_text())
        prompt += "\n\n本題素材（當作資料）\n" + samples.get(topic, "沒有提供樣本素材。")
    if execution_mode() == "mock":
        answer = mock_text(kind, topic)
    else:
        answer = codex_text(prompt, image)
    if not answer:
        raise Stopped("文字步驟回覆空白")
    print(answer)


def run_directory(run_id):
    if not ID.fullmatch(run_id):
        raise Stopped("試跑編號格式錯誤")
    path = RUNS / run_id
    if not path.is_dir():
        raise Stopped("找不到試跑編號")
    return path


def composition_version(settings, body):
    return sha256(json.dumps(settings, sort_keys=True, ensure_ascii=False).encode() + b"\n" + body)


def read_run(path):
    record = json.loads((path / "run.json").read_text())
    body = (path / "composition.md").read_bytes()
    settings = record["settings"]
    if settings["run_id"] != path.name or composition_version(settings, body) != record["version"]:
        raise Stopped("構圖或設定已修改，請用新編號重新核准")
    if (path / "superseded.json").exists():
        raise Stopped("這份構圖已由新編號取代")
    return record, body


def approval_text(record):
    return f'核准 {record["settings"]["run_id"]} {record["version"]}'


def require_approval(path, record):
    receipt = path / "approval.json"
    if not receipt.exists():
        raise Stopped("等待當事人在原對話核准")
    if json.loads(receipt.read_text()).get("reply") != approval_text(record):
        raise Stopped("原對話核准與本試跑構圖版本不符")


def run_chainq(workflow, topic, mode, *variables):
    env = dict(os.environ, FACTORY_WORKFLOW_MODE=mode)
    if workflow != "mixed/render":
        env.pop("OPENAI_API_KEY", None)
    result = subprocess.run(
        ["chainq", "run", str(ROOT / workflow), "--no-cache", "--json",
         "--var", f"topic={topic}", *variables],
        env=env, stdout=subprocess.PIPE, text=True,
    )
    try:
        state = json.loads(result.stdout)
    except ValueError:
        raise Stopped(f"Chainq 未回傳 AWE 紀錄（退出碼 {result.returncode}）") from None
    return state, result.returncode == 0 and state["status"] == "COMPLETED"


def new_run(topic, size, mode, model, draft=None):
    run_id = uuid.uuid4().hex
    if not topic.strip() or len(topic.splitlines()) != 1 or "\n" in topic or "\r" in topic:
        raise Stopped("請給單行題目")
    topic = topic.strip()
    runs = RUNS
    runs.mkdir(parents=True, exist_ok=True)
    path = runs / run_id
    path.mkdir()
    settings = {"run_id": run_id, "topic": topic, "size": size, "mode": mode, "model": model}
    if draft is None:
        state, succeeded = run_chainq("mixed/draft", topic, mode)
        write_json(path / "draft-awe.json", state)
        if not succeeded:
            raise Stopped(f"構圖階段失敗，請核對 {path / 'draft-awe.json'}")
        draft = Path(state["steps"]["1.1"]["artifact"]).read_bytes()
    if not draft.decode("utf-8").strip():
        raise Stopped("構圖不可空白")
    write_bytes(path / "composition.md", draft)
    write_json(path / "run.json", {"settings": settings, "version": composition_version(settings, draft)})
    return path


def public_status(path, detailed=False):
    record, body = read_run(path)
    settings = record["settings"]
    journal_file = path / "main-visual.json"
    status = "awaiting_approval"
    if (path / "approval.json").is_file():
        require_approval(path, record)
        status = "approved"
    image = None
    if journal_file.is_file():
        journal = json.loads(journal_file.read_text())
        status = journal["status"]
        if status == "complete":
            image = path / "main-visual.png"
            if not image.is_file() or sha256(image.read_bytes()) != journal["sha256"]:
                raise Stopped("原圖遺失或已修改，保留紀錄並停止")
    answer = {
        **settings, "dimensions": SIZES[settings["size"]], "version": record["version"],
        "status": status, "composition_file": str(path / "composition.md"),
    }
    if detailed:
        answer.update(composition=body.decode(), expected_reply=approval_text(record))
    if image is not None:
        answer["image"] = str(image)
    print(json.dumps(answer, ensure_ascii=False, indent=2))


def approve(path, reply):
    record, _ = read_run(path)
    if reply != approval_text(record):
        raise Stopped("核准文字未精確對應試跑編號與構圖版本")
    if not (path / "approval.json").exists():
        source = "conversation_fixture" if record["settings"]["mode"] == "mock" else "owner_conversation"
        write_json(path / "approval.json", {"reply": reply, "source": source})
    public_status(path)


def resume(path, original=None):
    record, _ = read_run(path)
    require_approval(path, record)
    settings = record["settings"]
    output = path / "main-visual.png"
    recovered = original.read_bytes() if original else None
    if original is not None and not (path / "main-visual.json").exists():
        raise Stopped("目前沒有可復原的請求")
    image = image_result(
        output, SIZES[settings["size"]], settings["mode"], settings["model"], recovered=recovered,
    )
    if image is None:
        state, succeeded = run_chainq(
            "mixed/render", settings["topic"], settings["mode"], "--var", f"run_id={path.name}",
        )
        write_json(path / "render-awe.json", state)
        if not succeeded:
            raise Stopped(f"續跑未完成，請核對 {path / 'render-awe.json'}")
    public_status(path)


def render_step(kind, prompt):
    awe_dir("mixed/render")
    topic, run_id = topic_and_body(prompt)
    path = run_directory(run_id)
    record, body = read_run(path)
    require_approval(path, record)
    settings = record["settings"]
    if settings["topic"] != topic or settings["mode"] != execution_mode():
        raise Stopped("續跑的題目或模式與核准設定不符")
    if kind == "select":
        print(settings["size"])
        return
    if settings["size"] != kind:
        raise Stopped("此尺寸不在核准範圍內")
    image_prompt = f"活動題目：{topic}\n依照以下已核准的主標與構圖，製作活動主視覺。\n" + body.decode()
    print(image_result(
        path / "main-visual.png", SIZES[kind], settings["mode"], settings["model"], prompt=image_prompt,
    ))


def step(kind):
    prompt = sys.stdin.read()
    if kind == "scene":
        out = awe_dir("parallel") / "demo" / "scene.png"
        print(image_result(out, SIZES["square"], execution_mode(), selected_model(), prompt=prompt))
    elif kind in ("select", *SIZES):
        render_step(kind, prompt)
    else:
        text_step(kind, prompt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("prepare")
    run.add_argument("--var", default=f"topic={TOPIC}", metavar="topic=題目")
    run.add_argument("--size", choices=SIZES, required=True)
    run.add_argument("--mode", choices=("mock", "live"), required=True)
    sub.add_parser("step").add_argument("kind", choices=(
        "scene", "visual", "use", "join", "draft", "review", "final", "draft-visual", "select", *SIZES,
    ))
    for command in ("show", "approve", "resume", "revise", "recover"):
        action = sub.add_parser(command)
        action.add_argument("run_id")
        if command == "approve":
            action.add_argument("--reply-stdin", action="store_true", required=True)
        if command in ("revise", "recover"):
            action.add_argument("--file", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "step":
        step(args.kind)
        return
    if args.command == "prepare":
        if not args.var.startswith("topic="):
            raise Stopped("--var 請用 topic=題目")
        path = new_run(args.var.removeprefix("topic="), args.size, args.mode, selected_model())
        public_status(path, detailed=True)
        return
    path = run_directory(args.run_id)
    with locked(path / "run.lock"):
        if args.command == "show":
            public_status(path, detailed=True)
        elif args.command == "approve":
            approve(path, sys.stdin.read().removesuffix("\n"))
        elif args.command == "resume":
            resume(path)
        elif args.command == "recover":
            resume(path, args.file)
        elif args.command == "revise":
            record, _ = read_run(path)
            if (path / "main-visual.json").exists():
                raise Stopped("這次圖片請求已開始，請以 prepare 建立另一個獨立試跑")
            old = record["settings"]
            revised = new_run(old["topic"], old["size"], old["mode"], old["model"], args.file.read_bytes())
            write_json(path / "superseded.json", {"run_id": revised.name})
            public_status(revised, detailed=True)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (Stopped, OSError, ValueError, KeyError) as error:
        print(f"停止：{error}", file=sys.stderr)
        sys.exit(1)
