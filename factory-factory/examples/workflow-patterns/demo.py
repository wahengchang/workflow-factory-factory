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

from comparison import mock_text, visual_prompt
from delivery import Stopped, image_result, locked, write_bytes, write_json
from image_api import DEFAULT_IMAGE_MODEL, ImageError, SIZES, digest as sha256, verify_png

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "work" / "mixed"
TOPIC = "陶藝工作室開放日"
ID = re.compile(r"[a-f0-9]{32}")
AWE_ID = re.compile(r"[\w-]+", re.ASCII)


def sample_material(topic, override=None):
    samples = json.loads((ROOT / "samples.json").read_text())
    material = override if override is not None else samples.get(topic)
    if not material or not material.strip():
        raise Stopped("新題目請同時傳入 --var material=素材")
    return material


def workflow_inputs(pairs):
    inputs = {"topic": TOPIC}
    for pair in pairs:
        key, separator, value = pair.partition("=")
        if key not in {"topic", "material"} or not separator or not value.strip():
            raise Stopped("--var 接受 topic=題目 或 material=素材")
        inputs[key] = value
    topic = inputs["topic"].strip()
    if len(topic.splitlines()) != 1:
        raise Stopped("請給單行題目")
    return topic, sample_material(topic, inputs.get("material"))


def execution_mode():
    mode = os.environ.get("FACTORY_WORKFLOW_MODE")
    if mode not in ("mock", "live"):
        raise Stopped("請明確設定 FACTORY_WORKFLOW_MODE 為 mock 或 live")
    return mode


def selected_model():
    return os.environ.get("OPENAI_IMAGE_MODEL") or DEFAULT_IMAGE_MODEL


def awe_dir(workflow):
    run_id = os.environ.get("AWE_RUN_ID", "")
    if Path.cwd() != ROOT / workflow or not AWE_ID.fullmatch(run_id):
        raise Stopped("請透過 Chainq 執行此步驟")
    return Path.cwd() / ".awe" / "runs" / run_id


def codex_environment():
    return {key: value for key, value in os.environ.items()
            if key not in {"OPENAI_API_KEY", "GH_TOKEN", "GITHUB_TOKEN"}}


def codex_command(answer, image=None):
    command = [
        "codex", "--ask-for-approval", "never", "exec",
        "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral",
        "--ignore-user-config", "--ignore-rules",
        "-c", 'web_search="disabled"',
        "-c", "memories.use_memories=false",
        "-c", "features.memories=false",
        "-c", "features.multi_agent=false",
        "-c", "features.multi_agent_v2=false",
        "-c", "features.shell_tool=false",
        "-c", "features.shell_snapshot=false",
        "-c", "features.apps=false",
        "-c", "features.hooks=false",
        "-c", "features.plugins=false",
        "--output-last-message", str(answer),
    ]
    if image is not None:
        command.extend(("--image", str(image)))
    return [*command, "-"]


def codex_preflight():
    """Check the actual exec syntax, including the attachment flag, before pay."""
    with tempfile.TemporaryDirectory(prefix="factory-codex-check-") as workspace:
        scratch = Path(workspace)
        options = dict(cwd=scratch, env=codex_environment(), capture_output=True,
                       text=True, timeout=30)
        command = codex_command(scratch / "answer.md", scratch / "probe.png")
        result = subprocess.run([*command, "--help"], **options)
        if result.returncode:
            raise Stopped("Codex CLI 不支援本例的隔離或附件參數，請核對 codex exec --help")
        result = subprocess.run(["codex", "login", "status"], **options)
        if result.returncode:
            raise Stopped("Codex CLI 尚未登入，出圖前請確認本機登入狀態")


def codex_text(prompt, image=None):
    with tempfile.TemporaryDirectory(prefix="factory-codex-") as workspace:
        answer = Path(workspace) / "answer.md"
        result = subprocess.run(
            codex_command(answer, image), input=prompt, text=True,
            cwd=workspace, env=codex_environment(),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if result.returncode or not answer.is_file():
            raise Stopped(f"Codex CLI 沒有交付回覆（退出碼 {result.returncode}）")
        return answer.read_text().strip()


def awe_input(directory):
    return json.loads((directory / "state.json").read_text())["input"]


def text_step(kind, prompt):
    workflow = "parallel" if kind in ("visual", "use", "join") else "linear"
    if kind == "draft-visual":
        workflow = "mixed/draft"
    directory = awe_dir(workflow)
    inputs = awe_input(directory)
    image = None
    if kind in ("visual", "use"):
        image = directory / "demo" / "scene.png"
        data = image.read_bytes()
        verify_png(data, SIZES["square"])
        print(f"attachment={image} sha256={sha256(data)}", file=sys.stderr, flush=True)
    if not inputs["material"].strip():
        raise Stopped("請用 demo.py 帶入題目素材，或在 Chainq 明確傳入 --var material=素材")
    if execution_mode() == "mock":
        answer = mock_text("plan" if kind == "draft-visual" else kind, inputs["topic"], inputs["material"], prompt)
    else:
        answer = codex_text(prompt, image)
    if not answer:
        raise Stopped("文字步驟回覆空白")
    if kind in ("join", "final"):
        filename = "review.md" if kind == "join" else "final.md"
        write_bytes(directory / "demo" / filename, (answer + "\n").encode())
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


def require_approval(path, record):
    receipt = path / "approval.json"
    if not receipt.exists():
        raise Stopped("等待當事人在原對話核准")
    approval = json.loads(receipt.read_text())
    if "run_id" in approval or "version" in approval:
        matches = approval.get("run_id") == path.name and approval.get("version") == record["version"]
    else:
        # Receipts saved before the conversation stopped requiring a printed token.
        matches = approval.get("reply") == f'核准 {path.name} {record["version"]}'
    if not matches:
        raise Stopped("原對話核准與本試跑構圖版本不符")


def image_binding(record):
    settings = record["settings"]
    if "material" in settings:
        return {"run_id": settings["run_id"], "version": record["version"]}
    return None


def run_chainq(workflow, topic, mode, *variables, mock_image=False):
    env = dict(os.environ, FACTORY_WORKFLOW_MODE=mode)
    if workflow not in ("parallel", "mixed/render") or mode == "mock" or mock_image:
        env.pop("OPENAI_API_KEY", None)
    env["FACTORY_MOCK_IMAGE"] = "1" if mock_image else "0"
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


def new_run(topic, size, mode, model, draft=None, *, material=None):
    run_id = uuid.uuid4().hex
    if not topic.strip() or len(topic.splitlines()) != 1 or "\n" in topic or "\r" in topic:
        raise Stopped("請給單行題目")
    topic = topic.strip()
    material = sample_material(topic, material)
    runs = RUNS
    runs.mkdir(parents=True, exist_ok=True)
    path = runs / run_id
    path.mkdir()
    settings = {
        "run_id": run_id, "topic": topic, "size": size, "mode": mode,
        "model": model, "material": material,
    }
    if draft is None:
        state, succeeded = run_chainq(
            "mixed/draft", topic, mode,
            "--var", f"size={SIZES[size]}", "--var", f"material={material}",
        )
        write_json(path / "draft-awe.json", state)
        if not succeeded:
            raise Stopped(f"構圖階段失敗，請核對 {path / 'draft-awe.json'}")
        draft = Path(state["steps"]["1.1"]["artifact"]).read_bytes() + b"\n"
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
        if journal.get("binding") != image_binding(record):
            raise Stopped("圖片請求與核准構圖不符")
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
        answer["composition"] = body.decode()
    if image is not None:
        answer["image"] = str(image)
    print(json.dumps(answer, ensure_ascii=False, indent=2))


def approve(path, version, reply):
    record, _ = read_run(path)
    if version != record["version"]:
        raise Stopped("核准時的構圖版本已變更")
    if not reply.strip():
        raise Stopped("請傳入原對話的核准回覆")
    if not (path / "approval.json").exists():
        source = "conversation_fixture" if record["settings"]["mode"] == "mock" else "owner_conversation"
        write_json(path / "approval.json", {
            "run_id": path.name, "version": version, "reply": reply, "source": source,
        })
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
        binding=image_binding(record),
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
    inputs = awe_input(awe_dir("mixed/render"))
    path = run_directory(inputs["run_id"])
    record, body = read_run(path)
    require_approval(path, record)
    settings = record["settings"]
    if settings["topic"] != inputs["topic"] or settings["mode"] != execution_mode():
        raise Stopped("續跑的題目或模式與核准設定不符")
    if kind == "select":
        print(settings["size"])
        return
    if settings["size"] != kind:
        raise Stopped("此尺寸不在核准範圍內")
    image_prompt = visual_prompt(prompt, body.decode())
    print(image_result(
        path / "main-visual.png", SIZES[kind], settings["mode"], settings["model"], prompt=image_prompt,
        binding=image_binding(record),
    ))


def step(kind):
    prompt = sys.stdin.read()
    if kind == "scene":
        directory = awe_dir("parallel")
        if not awe_input(directory)["material"].strip():
            raise Stopped("請用 demo.py 帶入題目素材，或在 Chainq 明確傳入 --var material=素材")
        mode = execution_mode()
        mock_image = os.environ.get("FACTORY_MOCK_IMAGE") == "1"
        if mode == "live":
            codex_preflight()
        out = directory / "demo" / "scene.png"
        print(image_result(
            out, SIZES["square"], "mock" if mock_image else mode, selected_model(), prompt=prompt,
        ))
    elif kind in ("select", *SIZES):
        render_step(kind, prompt)
    else:
        text_step(kind, prompt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("start")
    start.add_argument("flow", choices=("parallel", "linear"))
    start.add_argument("--var", action="append", default=[], metavar="topic=題目 或 material=素材")
    start.add_argument("--mode", choices=("mock", "live"), required=True)
    start.add_argument("--mock-image", action="store_true")
    run = sub.add_parser("prepare")
    run.add_argument("--var", action="append", default=[], metavar="topic=題目 或 material=素材")
    run.add_argument("--size", choices=SIZES, required=True)
    run.add_argument("--mode", choices=("mock", "live"), required=True)
    sub.add_parser("step").add_argument("kind", choices=(
        "scene", "visual", "use", "join", "draft", "review", "final", "draft-visual", "select", *SIZES,
    ))
    for command in ("show", "approve", "resume", "revise", "recover"):
        action = sub.add_parser(command)
        action.add_argument("run_id")
        if command == "approve":
            action.add_argument("--version", required=True, help="Agent 展示構圖時讀取的本機版本")
            action.add_argument("--reply-stdin", action="store_true", required=True)
        if command in ("revise", "recover"):
            action.add_argument("--file", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "step":
        step(args.kind)
        return
    if args.command == "start":
        if args.mock_image and args.flow != "parallel":
            raise Stopped("--mock-image 用於並行流程")
        topic, material = workflow_inputs(args.var)
        state, succeeded = run_chainq(
            args.flow, topic, args.mode, "--var", f"material={material}", mock_image=args.mock_image,
        )
        print(json.dumps(state, ensure_ascii=False, indent=2))
        if not succeeded:
            raise Stopped("Chainq 工作流未完成，請核對 AWE 紀錄")
        return
    if args.command == "prepare":
        topic, material = workflow_inputs(args.var)
        path = new_run(topic, args.size, args.mode, selected_model(), material=material)
        public_status(path, detailed=True)
        return
    path = run_directory(args.run_id)
    with locked(path / "run.lock"):
        if args.command == "show":
            public_status(path, detailed=True)
        elif args.command == "approve":
            approve(path, args.version, sys.stdin.read().removesuffix("\n"))
        elif args.command == "resume":
            resume(path)
        elif args.command == "recover":
            resume(path, args.file)
        elif args.command == "revise":
            record, _ = read_run(path)
            if (path / "main-visual.json").exists():
                raise Stopped("這次圖片請求已開始，請以 prepare 建立另一個獨立試跑")
            old = record["settings"]
            revised = new_run(
                old["topic"], old["size"], old["mode"], old["model"], args.file.read_bytes(),
                material=old.get("material"),
            )
            write_json(path / "superseded.json", {"run_id": revised.name})
            public_status(revised, detailed=True)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except subprocess.TimeoutExpired:
        sys.exit("停止：Codex CLI 能力確認逾時")
    except (Stopped, ImageError, OSError, ValueError, KeyError) as error:
        print(f"停止：{error}", file=sys.stderr)
        sys.exit(1)
