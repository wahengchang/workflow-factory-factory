"""Chainq/AWE integration using fixture comments and local model doubles.

Run with: python3 -B tests/runnable_examples.py [new-evidence-directory]
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
KIT = REPO / "factory-factory/examples/awe"
sys.path.insert(0, str(KIT))

from comparison import visual_prompt
from image_api import digest, mock_image, png_dimensions
from local import read_json, request_binding, save_json
from trial import DELIVERY_BRANCH, REPO as GH_REPO

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

directory = Path(os.environ["FIXTURE_DIRECTORY"])
fixture = json.loads((directory / "github.json").read_text())
assert sys.argv[1:6] == ["api", "--hostname", "github.com", "--method", "GET"]
endpoint = sys.argv[-1]
with (directory / "github-get.log").open("a") as handle:
    print(endpoint, file=handle)
if endpoint == fixture["pull_endpoint"]:
    print(json.dumps(fixture["pull"]))
elif endpoint == fixture["comments_endpoint"]:
    assert sys.argv[6:8] == ["--paginate", "--slurp"]
    print(json.dumps([[], fixture["comments"]]))
else:
    sys.exit(90)
"""

FAKE_CODEX = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

arguments = sys.argv[1:]
prompt = sys.stdin.read()
if "最適合畫面問題" in prompt:
    image = Path(arguments[arguments.index("--image") + 1])
    assert image.read_bytes().startswith(bytes.fromhex("89504e470d0a1a0a"))
    mode = "visual" if "攝影師" in prompt else "use"
    output = "角色：視覺設計師" if mode == "visual" else "角色：活動企劃"
    evidence = Path(os.environ["FIXTURE_DIRECTORY"]) / f"codex-{mode}.json"
    evidence.write_text(json.dumps({"args": arguments, "prompt": prompt}, ensure_ascii=False))
    print(output + "\\n\\n中央色塊清楚，保留上方空間。")
else:
    assert "--image" not in arguments
    print("# 雙支線匯整\\n\\n" + prompt.split("<!-- handoff -->")[1].strip())
"""


def main(evidence):
    evidence = evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    bin_dir = evidence / "bin"
    bin_dir.mkdir()
    for name, contents in (("gh", FAKE_GH), ("codex", FAKE_CODEX)):
        path = bin_dir / name
        path.write_text(contents, encoding="utf-8")
        path.chmod(0o700)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
           "FIXTURE_DIRECTORY": str(evidence)}
    env.pop("OPENAI_API_KEY", None)
    env.pop("OPENAI_IMAGE_MODEL", None)
    run_root = evidence / "runs"
    prefix = [sys.executable, "-B", str(KIT / "trial.py"), "--run-root", str(run_root)]
    number = 47
    owner = {"id": 29, "login": "fixture-owner", "type": "User"}
    repo = {"id": 53, "full_name": GH_REPO, "private": False, "owner": owner}
    pull = {
        "number": number, "id": 50, "state": "open",
        "base": {"ref": "main", "repo": repo},
        "head": {"ref": DELIVERY_BRANCH, "repo": repo},
    }
    fixture = {
        "pull_endpoint": f"repos/{GH_REPO}/pulls/{number}",
        "comments_endpoint": f"repos/{GH_REPO}/issues/{number}/comments?per_page=100",
        "pull": pull, "comments": [],
    }

    def set_comments(*comments):
        fixture["comments"] = comments
        save_json(evidence / "github.json", fixture)

    def invoke(*args, fail=None):
        result = subprocess.run(prefix + list(args), env=env, capture_output=True, text=True)
        with (evidence / "matrix.log").open("a", encoding="utf-8") as log:
            print(" ".join(args), result.returncode, result.stdout, result.stderr, file=log)
        if fail:
            assert result.returncode and fail in result.stderr, result
        else:
            assert not result.returncode, result
        match = re.search(r"^run-id ([0-9a-f]+)$", result.stdout, re.M)
        return run_root / match[1] if match else None

    def show(root, step, flag):
        return subprocess.run(
            ["chainq", "show", str(root / "linear"), step, flag],
            env=env, check=True, capture_output=True, text=True,
        ).stdout.strip()

    def comment(root, **changes):
        return {
            "body": f"/approve-visual {root.name}", "id": 134,
            "issue_url": f"https://api.github.com/repos/{GH_REPO}/issues/{number}",
            "created_at": read_json(root / "trial.json")["registered_at"],
            "user": owner, **changes,
        }

    samples = read_json(KIT / "samples.json")
    pottery, books = samples.keys()
    paired = {}

    def prompt_file(root, phase, step):
        runs = root / phase / ".awe" / "runs"
        filename = "prompt-" + step.replace(".", "-") + "-attempt-1.md"
        (artifact,) = runs.glob(f"*/artifacts/{filename}")
        return artifact

    def snapshot(root, phase, steps):
        case = paired.setdefault(read_json(root / "trial.json")["topic"], {})
        for label, step in steps.items():
            path = prompt_file(root, phase, step)
            case[label] = {"rendered_prompt": path.read_text(), "sha256": digest(path.read_bytes())}
        return case

    set_comments()
    invoke("check-pr", str(number))
    for topic in samples:
        parallel = invoke("start", "parallel", "--mock", "--var", f"topic={topic}")
        scene = (parallel / "scene.png").read_bytes()
        assert png_dimensions(scene) == "1024x1024"
        visuals = read_json(parallel / "visual-attachment.json")
        uses = read_json(parallel / "use-attachment.json")
        assert visuals["path"] == uses["path"] == "scene.png"
        assert visuals["sha256"] == uses["sha256"] == digest(scene)
        assert visuals["awe_run_id"] == uses["awe_run_id"]
        assert {visuals["awe_step"], uses["awe_step"]} == {"1.2.1", "1.2.2"}
        report = (parallel / "review.md").read_text()
        assert all(item in report for item in ("視覺設計師", "活動企劃", "(scene.png)"))
        case = snapshot(parallel, "parallel", {
            "scene": "1.1", "visual": "1.2.1", "use": "1.2.2", "join": "1.3",
        })
        case["scene"].update(size="1024x1024", png_sha256=digest(scene))
        for branch in ("visual", "use"):
            case[branch]["attachment_sha256"] = digest(scene)
        assert (parallel / "image-input.md").read_text() == case["scene"]["rendered_prompt"]
        assert scene == mock_image(case["scene"]["rendered_prompt"], "1024x1024")

        attached = invoke("start", "parallel", "--mock-image", "--var", f"topic={topic}")
        for mode in ("visual", "use"):
            trace = read_json(evidence / f"codex-{mode}.json")
            args = trace["args"]
            assert args[args.index("--image") + 1] == str(attached / "scene.png")
            assert trace["prompt"] == case[mode]["rendered_prompt"]
            save_json(evidence / f"codex-{topic}-{mode}.json", trace)

        linear = invoke("start", "linear", "--mock", "--var", f"topic={topic}")
        draft = show(linear, "1.1", "--raw")
        review = show(linear, "1.2", "--raw")
        assert draft in show(linear, "1.2", "--prompt")
        final_prompt = show(linear, "1.3", "--prompt")
        assert draft in final_prompt and review in final_prompt
        output = (linear / "final.md").read_text()
        assert topic in output and samples[topic] in output
        snapshot(linear, "linear", {"draft": "1.1", "review": "1.2", "final": "1.3"})

    def no_image(root):
        assert not (root / "visual.png").exists() and not (root / "image-request.json").exists()
        assert not (root / "image-input.md").exists() and not (root / "hybrid-render.log").exists()

    def start(size, topic=pottery):
        root = invoke("start", "hybrid", "--mock", "--pr", str(number), "--size", size,
                      "--var", f"topic={topic}")
        assert (root / "composition.md").is_file()
        assert read_json(root / "trial.json")["status"] == "awaiting"
        no_image(root)
        return root

    portrait = start("portrait")
    square = start("square")
    invoke("resume", "0" * 32, fail="找不到本機試跑")
    invoke("resume", portrait.name, fail="仍在等待")
    for rejected in (
        comment(square), comment(portrait, user={**owner, "id": 999}),
        comment(portrait, user={**owner, "type": "Bot"}),
        comment(portrait, body=f"/approve-visual {portrait.name}\nmore"),
        comment(portrait, issue_url=f"https://api.github.com/repos/{GH_REPO}/issues/99"),
        comment(portrait, created_at="2000-01-01T00:00:00Z"),
    ):
        set_comments(rejected)
        invoke("resume", portrait.name, fail="仍在等待")
        no_image(portrait)
    pull["head"]["ref"] = "other-branch"
    set_comments(comment(portrait))
    invoke("resume", portrait.name, fail="指定 PR")
    no_image(portrait)
    pull["head"]["ref"] = DELIVERY_BRANCH
    set_comments()

    old = start("portrait")
    original = (old / "composition.md").read_bytes()
    (old / "composition.md").write_bytes(original + "\n改稿".encode())
    set_comments(comment(old))
    invoke("resume", old.name, fail="構圖版本已變更")
    no_image(old)
    revised = invoke("revise", old.name, str(old / "composition.md"))
    assert revised != old
    invoke("resume", old.name, fail="此試跑無法續跑")
    invoke("resume", revised.name, fail="仍在等待")
    no_image(revised)

    for choice, root in (
        ("portrait", portrait), ("square", square),
        ("portrait", start("portrait", books)), ("square", start("square", books)),
    ):
        size, selected, unused = (
            ("1024x1536", "1.1.1", "1.1.2") if choice == "portrait" else ("1024x1024", "1.1.2", "1.1.1")
        )
        plan_label, render_label = f"plan_{choice}", f"render_{choice}"
        case = snapshot(root, "hybrid-plan", {plan_label: "1.1"})
        composition = (root / "composition.md").read_text()
        case[plan_label].update(size=size, awaiting_approval=True, png_before_approval=False,
                                composition_sha256=digest(composition.encode()))
        set_comments(comment(root))
        invoke("resume", root.name)
        png = root / "visual.png"
        previous = (digest(png.read_bytes()), png.stat().st_mtime_ns)
        assert png_dimensions(png.read_bytes()) == size
        render_log = (root / "hybrid-render.log").read_text()
        assert re.search(rf"{re.escape(selected)}\s+ran", render_log)
        assert not re.search(rf"{re.escape(unused)}\s+ran", render_log)
        saved = read_json(root / "trial.json")
        assert saved["approval"]["composition_sha256"] == digest((root / "composition.md").read_bytes())
        assert saved["visual_sha256"] == previous[0]
        assert saved["status"] == "done"
        case = snapshot(root, "hybrid-render", {render_label: selected})
        actual = (root / "image-input.md").read_text()
        assert actual == visual_prompt(case[render_label]["rendered_prompt"], composition)
        assert png.read_bytes() == mock_image(actual, size)
        case[render_label].update(size=size, complete=True, png_sha256=previous[0],
                                  image_input=actual, image_input_sha256=digest(actual.encode()))
        set_comments()
        calls = (evidence / "github-get.log").read_bytes()
        invoke("resume", root.name)
        assert (digest(png.read_bytes()), png.stat().st_mtime_ns) == previous
        assert (evidence / "github-get.log").read_bytes() == calls

    # Simulate an interruption after persisting an intent but before receiving the image.
    unknown = start("square")
    pending = read_json(unknown / "trial.json")
    pending.update(status="approved", approval={
        "comment_id": 134, "composition_sha256": pending["composition_sha256"],
    })
    save_json(unknown / "trial.json", pending)
    journal = unknown / "image-request.json"
    save_json(journal, request_binding(pending))
    calls = (evidence / "github-get.log").read_bytes()
    invoke("resume", unknown.name, fail="結果不明")
    assert not (unknown / "visual.png").exists() and not (unknown / "hybrid-render.log").exists()
    assert (evidence / "github-get.log").read_bytes() == calls
    invoke("recover", unknown.name, str(portrait / "visual.png"), fail="需要 1024x1024")
    recovered = unknown / "local-recovered-visual.png"
    shutil.copyfile(square / "visual.png", recovered)
    invoke("recover", unknown.name, str(recovered))
    invoke("resume", unknown.name)
    assert (unknown / "visual.png").read_bytes() == recovered.read_bytes()

    save_json(evidence / "comparison.json", paired)
    print("PASS: three Chainq/AWE examples, two sizes, attachment argv, two handoffs, GitHub gate and recovery fixtures")


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) == 2:
        main(Path(sys.argv[1]))
    else:
        with tempfile.TemporaryDirectory() as directory:
            main(Path(directory))
