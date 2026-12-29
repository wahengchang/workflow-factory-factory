"""AWE sends a rendered Markdown prompt on stdin and sets AWE_STEP."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from comparison import mock_text, visual_prompt
from image_api import ImageError, mock_image, openai_image, verify_png
from local import (
    SIZES, TrialError, composition, digest, existing_image, lock, read_json,
    request_binding, require_png_decoder, save, save_json,
)


def render(root, step, prompt):
    with lock(root / "image.lock"):
        state = read_json(root / "trial.json")
        if state["flow"] == "hybrid":
            if (state["status"] != "approved"
                    or (state.get("approval") or {}).get("composition_sha256") != state["composition_sha256"]):
                raise TrialError("混合流程須先核准")
            if SIZES.get(step) != state["size"]:
                raise TrialError("出圖分支尺寸與本機核准登記不符")
            approved = composition(root, state).decode()
            prompt = visual_prompt(prompt, approved)
            name = "visual.png"
        else:
            name = "scene.png"
        if existing_image(root, state, name) is None:
            key = os.environ.get("OPENAI_API_KEY")
            if not state["mock_image"] and not key:
                raise TrialError("本機沒有 OPENAI_API_KEY")
            require_png_decoder()
            save(root / "image-input.md", prompt.encode())
            save_json(root / "image-request.json", request_binding(state))
            data = (mock_image(prompt, state["size"]) if state["mock_image"]
                    else openai_image(prompt, state["model"], state["size"], key))
            save(root / name, data)
    return f"{name} · {state['size']}"


def text_step(root, step, prompt):
    state = read_json(root / "trial.json")
    image = root / "scene.png" if step in {"visual", "use"} else None
    command = [
        "codex", "--ask-for-approval", "never", "exec", "--ephemeral",
        "--ignore-user-config", "--disable", "shell_tool",
        "--no-subagents", "--no-read-memories", "--web-search", "disabled",
        "--sandbox", "read-only", "--skip-git-repo-check",
    ]
    if image:
        sha = verify_png(image.read_bytes(), state["size"])
        save_json(root / f"{step}-attachment.json", {
            "path": image.name, "sha256": sha, "awe_run_id": os.environ["AWE_RUN_ID"],
            "awe_step": os.environ["AWE_STEP"],
            "codex_image_arg": str(image) if not state["mock_text"] else None,
        })
        command += ["--image", str(image)]
    if state["mock_text"]:
        output = mock_text(step, state["topic"], state["material"], prompt)
    else:
        env = {name: value for name, value in os.environ.items()
               if name not in {"OPENAI_API_KEY", "GH_TOKEN", "GITHUB_TOKEN"}}
        with tempfile.TemporaryDirectory(prefix="factory-codex-") as workspace:
            result = subprocess.run(
                command + ["-"], cwd=workspace, input=prompt, text=True, env=env,
                capture_output=True, check=False,
            )
        if result.returncode:
            raise TrialError(f"Codex CLI 執行失敗（結束碼 {result.returncode}），請核對本機登入與 CLI 設定")
        output = result.stdout.strip()
    if not output.strip():
        raise TrialError("本步的文字產物為空")
    return output


def main():
    os.umask(0o077)
    root = Path.cwd().parent
    prompt = sys.stdin.read()
    step = sys.argv[1]
    if step in {"image", *SIZES}:
        print(render(root, step, prompt))
    else:
        print(text_step(root, step, prompt))


if __name__ == "__main__":
    try:
        main()
    except (TrialError, ImageError, OSError) as error:
        sys.exit(str(error))
