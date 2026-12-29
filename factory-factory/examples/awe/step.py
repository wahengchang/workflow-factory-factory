"""AWE sends a rendered Markdown prompt on stdin and sets AWE_STEP."""

import base64
import json
import os
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zlib
from pathlib import Path

from local import (
    SIZES, TrialError, composition, digest, existing_image, lock, read_json,
    request_binding, save, save_json, verify_png,
)


# Python can follow a redirect by changing a POST to a GET. The executor uses a
# fixed HTTPS endpoint and treats every response without a PNG as unresolved.
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def openai_image(prompt, state, key):
    request = urllib.request.Request(
        "https://api.openai.com/v1/images/generations",
        data=json.dumps({
            "model": state["model"], "prompt": prompt, "size": state["size"],
            "output_format": "png", "n": 1,
        }).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=480) as response:
            images = json.load(response)["data"]
            if len(images) != 1:
                raise ValueError("expected one image")
            return base64.b64decode(images[0]["b64_json"], validate=True)
    except urllib.error.HTTPError as error:
        raise TrialError(f"Image API 回傳 HTTP {error.code}。停在原請求，等待人工查證") from None
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise TrialError("Image API 未交付可驗證的回應。停在原請求，等待人工查證") from None


def mock_image(prompt, size):
    """Create a synthetic PNG with three colored shapes, without a model."""
    width, height = map(int, size.split("x"))
    palette = bytes.fromhex("e8dfcd 9b5e47 547c81 edc464".replace(" ", ""))
    accent = 1 + int(digest(prompt.encode())[:2], 16) % 3
    rows = []
    for y in range(height):
        color = 2 if y > height * 2 // 3 else 0
        row = bytes([color]) * width
        if height // 3 <= y < height * 3 // 4:
            row = row[:width // 4] + bytes([accent]) * (width // 2) + row[width * 3 // 4:]
        if height // 5 <= y < height // 2:
            row = row[:width * 5 // 8] + bytes([3]) * (width // 8) + row[width * 3 // 4:]
        rows.append(b"\0" + row)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"PLTE", palette)
            + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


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
            prompt += "\n\n按以下已核准內容出圖。\n\n" + approved
            name = "visual.png"
        else:
            name = "scene.png"
        if existing_image(root, state, name) is None:
            key = os.environ.get("OPENAI_API_KEY")
            if not state["mock_image"] and not key:
                raise TrialError("本機沒有 OPENAI_API_KEY")
            save_json(root / "image-request.json", request_binding(state))
            data = (mock_image(prompt, state["size"]) if state["mock_image"]
                    else openai_image(prompt, state, key))
            verify_png(data, state["size"])
            save(root / name, data)
    return f"{name} · {state['size']}"


def mock_text(step, state, prompt):
    topic = state["topic"]
    sample = state["material"]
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
        output = mock_text(step, state, prompt)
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
    except (TrialError, OSError) as error:
        sys.exit(str(error))
