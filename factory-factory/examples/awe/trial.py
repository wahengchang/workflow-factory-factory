"""Start an isolated Chainq/AWE trial or resume its approved visual phase."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from image_api import ImageError
from local import (
    DEFAULT_IMAGE_MODEL, SIZES, TrialError, composition, digest, existing_image,
    lock, read_json, request_binding, require_png_decoder, save, save_json, verify_png,
)

HERE = Path(__file__).resolve().parent
REPO = "wahengchang/workflow-factory-factory"
DELIVERY_BRANCH = "wahengchang/factory-139-pr-approval"
FINAL_STEPS = {"parallel": ("1.3", "review.md"), "linear": ("1.3", "final.md")}
RUN_ID = re.compile(r"[a-f0-9]{32}")


def github(endpoint, pages=False):
    command = ["gh", "api", "--hostname", "github.com", "--method", "GET"]
    if pages:
        command += ["--paginate", "--slurp"]
    result = subprocess.run(command + [endpoint], capture_output=True, text=True, check=False)
    if result.returncode:
        raise TrialError("GitHub 唯讀查詢失敗，請核對本機 gh 登入、網路及 PR 存取權")
    return json.loads(result.stdout)


def pr_binding(number):
    pr = github(f"repos/{REPO}/pulls/{number}")
    base = pr.get("base", {})
    head = pr.get("head", {})
    repo = base.get("repo") or {}
    owner = repo.get("owner") or {}
    if (pr.get("number") != number or pr.get("state") != "open"
            or repo.get("full_name") != REPO or repo.get("private") is not False
            or base.get("ref") != "main" or head.get("ref") != DELIVERY_BRANCH
            or (head.get("repo") or {}).get("id") != repo.get("id")
            or owner.get("type") != "User" or not owner.get("id") or not owner.get("login")
            or not repo.get("id") or not pr.get("id")):
        raise TrialError("指定 PR 與交付分支、公開 Repo 或擁有者不符")
    return {
        "repo": REPO, "repo_id": repo["id"], "pr": number, "pr_id": pr["id"],
        "approver": owner["login"], "approver_id": owner["id"],
    }


def pr_comments(number):
    return [
        comment for page in github(f"repos/{REPO}/issues/{number}/comments?per_page=100", pages=True)
        for comment in page
    ]


def approval_for(state):
    target = state["github"]
    number = target["pr"]
    if pr_binding(number) != target:
        raise TrialError("GitHub PR 或登記的核准帳號已變更")
    command = f"/approve-visual {state['run_id']}"
    for comment in pr_comments(number):
        author = comment.get("user") or {}
        if (comment.get("body") == command
                and comment.get("issue_url") == f"https://api.github.com/repos/{REPO}/issues/{number}"
                and comment.get("created_at", "") >= state["registered_at"]
                and author.get("type") == "User" and author.get("id") == target["approver_id"]
                and author.get("login") == target["approver"] and comment.get("id")):
            return {"comment_id": comment["id"], "composition_sha256": state["composition_sha256"]}
    raise TrialError(f"仍在等待 @{target['approver']} 在 {REPO}#{number} 留言 {command}")


def chainq(command, directory, *args):
    # AWE's python3 steps should use the environment that ran the launcher preflight.
    child_path = os.pathsep.join((str(Path(sys.executable).parent), os.environ.get("PATH", os.defpath)))
    env = {**os.environ, "PATH": child_path}
    return subprocess.run(
        ["chainq", command, str(directory), *args], env=env, capture_output=True, check=False,
    )


def run_phase(root, phase, variables):
    directory = root / phase
    if not directory.exists():
        shutil.copytree(HERE / phase, directory)
    settings = [argument for key, value in variables.items() for argument in ("--var", f"{key}={value}")]
    result = chainq("run", directory, *settings)
    save(root / f"{phase}.log", result.stdout + b"\n" + result.stderr)
    if result.returncode:
        raise TrialError(f"Chainq／AWE 失敗，請查看 {root / (phase + '.log')}")
    return directory


def artifact(directory, step):
    result = chainq("show", directory, step, "--raw")
    if result.returncode or not result.stdout.strip():
        raise TrialError(f"無法讀取 AWE 步驟 {step} 的產物")
    return result.stdout


def allocate(parent):
    run_id = uuid.uuid4().hex
    root = parent / run_id
    root.mkdir(parents=True)
    for filename in ("step.py", "local.py", "image_api.py", "comparison.py"):
        shutil.copyfile(HERE / filename, root / filename)
    shutil.copytree(HERE / "fixtures", root / "fixtures")
    return root


def display(root, state, *outputs):
    print(f"run-id {state['run_id']}\n狀態 {state['status']}\n目錄 {root}")
    for filename in outputs:
        print(root / filename)
    if state["status"] == "awaiting":
        target = state["github"]
        print(f"構圖尺寸 {state['size']}\n構圖 SHA-256 {state['composition_sha256']}")
        print(f"核准帳號 @{target['approver']}\nhttps://github.com/{REPO}/pull/{target['pr']}")
        print(f"/approve-visual {state['run_id']}")


def register(root, state, data):
    shutil.copytree(HERE / "hybrid-render", root / "hybrid-render")
    save(root / "composition.md", data)
    state.update(
        run_id=root.name, status="awaiting", composition_sha256=digest(data),
        registered_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    save_json(root / "trial.json", state)
    display(root, state, "composition.md")


def start(args):
    samples = read_json(HERE / "samples.json")
    variables = {"topic": next(iter(samples))}
    for pair in args.var:
        key, separator, value = pair.partition("=")
        if key not in {"topic", "material"} or not separator or not value.strip():
            raise TrialError("--var 接受 topic=題目 或 material=素材")
        variables[key] = value
    if "material" not in variables:
        variables["material"] = samples.get(variables["topic"], "")
    if not variables["material"]:
        raise TrialError("新題目請同時傳入 --var material=素材")
    if args.flow == "hybrid" and (not args.pr or not args.size):
        raise TrialError("混合流程須提供交付 PR 編號與 --size")
    if args.flow != "hybrid" and (args.pr is not None or args.size is not None):
        raise TrialError("--pr 和 --size 只用於混合流程")
    mock_image = args.mock or args.mock_image
    if args.flow == "parallel":
        if not mock_image and not os.environ.get("OPENAI_API_KEY"):
            raise TrialError("本機沒有 OPENAI_API_KEY，可使用 --mock 或 --mock-image")
        require_png_decoder()
    state = {
        **variables, "flow": args.flow, "status": "running",
        "mock_text": args.mock, "mock_image": mock_image,
        "size": SIZES[args.size or "square"],
        "model": os.environ.get("OPENAI_IMAGE_MODEL") or DEFAULT_IMAGE_MODEL,
    }
    if args.flow == "hybrid":
        state["selection"] = args.size
        state["github"] = pr_binding(args.pr)
    root = allocate(args.run_root)
    state["run_id"] = root.name
    save_json(root / "trial.json", state)
    if args.flow == "hybrid":
        phase = run_phase(root, "hybrid-plan", {**variables, "size": state["size"]})
        register(root, state, artifact(phase, "1.1"))
    else:
        phase = run_phase(root, args.flow, variables)
        step, filename = FINAL_STEPS[args.flow]
        save(root / filename, artifact(phase, step))
        state["status"] = "done"
        save_json(root / "trial.json", state)
        outputs = ("scene.png", filename) if args.flow == "parallel" else (filename,)
        display(root, state, *outputs)


def complete(root, state, sha):
    state.update(status="done", visual_sha256=sha)
    save_json(root / "trial.json", state)
    display(root, state, "composition.md", "visual.png")


def resume(root, state):
    if state["status"] not in {"awaiting", "approved", "done"}:
        raise TrialError("此試跑無法續跑")
    composition(root, state)
    with lock(root / "image.lock"):
        sha = existing_image(root, state, "visual.png")
    if state["status"] == "done":
        if not sha or sha != state["visual_sha256"]:
            raise TrialError("原圖已遺失或異動")
        display(root, state, "composition.md", "visual.png")
        return
    if sha:
        if state["status"] != "approved":
            raise TrialError("出圖缺少已核准的本機登記")
        complete(root, state, sha)
        return
    approval = approval_for(state)
    if not state["mock_image"] and not os.environ.get("OPENAI_API_KEY"):
        raise TrialError("已找到核准留言。本機沒有 OPENAI_API_KEY，仍停在出圖前")
    require_png_decoder()
    state.update(status="approved", approval=approval)
    save_json(root / "trial.json", state)
    run_phase(root, "hybrid-render", {
        "topic": state["topic"], "selection": state["selection"],
    })
    sha = existing_image(root, state, "visual.png")
    if not sha:
        raise TrialError("AWE 未交付核准尺寸的 PNG")
    complete(root, state, sha)


def revise(parent, root, state, source):
    if state["status"] not in {"awaiting", "approved", "done"}:
        raise TrialError("此試跑無法改稿")
    data = source.read_bytes()
    if not data.decode().strip() or digest(data) == state["composition_sha256"]:
        raise TrialError("請提供有修訂的 Markdown 構圖")
    if pr_binding(state["github"]["pr"]) != state["github"]:
        raise TrialError("GitHub PR 或登記的核准帳號已變更")
    with lock(root / "image.lock"):
        if state["status"] == "approved" and (root / "image-request.json").exists():
            raise TrialError("上一個出圖請求仍待復原")
        new_root = allocate(parent)
        revised = {key: value for key, value in state.items() if key not in {
            "approval", "visual_sha256",
        }}
        if state["status"] != "done":
            state.update(status="superseded", superseded_by=new_root.name)
            save_json(root / "trial.json", state)
        register(new_root, revised, data)


def recover(root, state, source):
    if state["status"] != "approved":
        raise TrialError("只有已核准而等待原圖的試跑可以復原")
    composition(root, state)
    with lock(root / "image.lock"):
        marker = root / "image-request.json"
        if not marker.exists() or read_json(marker) != request_binding(state):
            raise TrialError("找不到可復原的出圖請求登記")
        destination = root / "visual.png"
        if destination.exists():
            raise TrialError("原圖已寫入，可直接 resume")
        data = source.read_bytes()
        sha = verify_png(data, state["size"])
        save(destination, data)
        complete(root, state, sha)


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run-root", type=Path, default=HERE.parents[1] / "work" / "awe-runs")
    subs = cli.add_subparsers(dest="action", required=True)
    begin = subs.add_parser("start")
    begin.add_argument("flow", choices=["parallel", "linear", "hybrid"])
    begin.add_argument("--var", action="append", default=[])
    mocks = begin.add_mutually_exclusive_group()
    mocks.add_argument("--mock", action="store_true", help="使用合成 PNG 與固定範例文案")
    mocks.add_argument("--mock-image", action="store_true", help="只替換 Image API，文字仍用 Codex")
    begin.add_argument("--pr", type=int)
    begin.add_argument("--size", choices=SIZES)
    for action in ("resume", "revise", "recover"):
        sub = subs.add_parser(action)
        sub.add_argument("run_id")
        if action != "resume":
            sub.add_argument("source", type=Path)
    subs.add_parser("check-pr").add_argument("pr", type=int)
    return cli


def main():
    os.umask(0o077)
    args = parser().parse_args()
    if args.action == "check-pr":
        info = pr_binding(args.pr)
        count = len(pr_comments(args.pr))
        print(f"{info['repo']}#{info['pr']} · @{info['approver']} · {count} 則 PR 留言（唯讀）")
        return
    args.run_root = args.run_root.resolve()
    if args.action == "start":
        start(args)
        return
    if not RUN_ID.fullmatch(args.run_id):
        raise TrialError("試跑編號格式錯誤")
    root = args.run_root / args.run_id
    if not (root / "trial.json").is_file():
        raise TrialError("找不到本機試跑登記")
    with lock(root / "trial.lock"):
        state = read_json(root / "trial.json")
        if state["run_id"] != root.name or state["flow"] != "hybrid":
            raise TrialError("此指令需要已登記的混合試跑")
        if args.action == "resume":
            resume(root, state)
        elif args.action == "revise":
            revise(args.run_root, root, state, args.source)
        else:
            recover(root, state, args.source)


if __name__ == "__main__":
    try:
        main()
    except (TrialError, ImageError, OSError, ValueError) as error:
        sys.exit(str(error))
