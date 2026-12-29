"""Files shared by the trial runner and the AWE step executor."""

import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

import fcntl

from image_api import DEFAULT_IMAGE_MODEL, SIZES, digest, verify_png


class TrialError(Exception):
    pass


def require_png_decoder():
    """Check Pillow's PNG support before recording or sending a new request."""
    try:
        from PIL import Image, PngImagePlugin

        if not callable(getattr(Image.core, "zip_decoder", None)) or PngImagePlugin.PngImageFile.format != "PNG":
            raise ImportError("Pillow PNG support unavailable")
    except (ImportError, OSError, RuntimeError):
        raise TrialError(
            "Pillow PNG 解碼器無法載入。請在目前的 Python 環境依範本的 requirements.txt 安裝或重裝 Pillow，再重試"
        ) from None


def save(path, data):
    """Publish a complete file, including when a process stops between writes."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        scratch = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
            os.replace(scratch, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            scratch.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, value):
    save(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


@contextmanager
def lock(path):
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def composition(root, state):
    data = (root / "composition.md").read_bytes()
    if digest(data) != state["composition_sha256"]:
        raise TrialError("構圖版本已變更，請用 revise 登記新編號並重新核准")
    return data


def request_binding(state):
    return {
        "run_id": state["run_id"],
        "composition_sha256": state.get("composition_sha256"),
        "size": state["size"],
        "model": state["model"],
        "mock": state["mock_image"],
    }


def existing_image(root, state, name):
    marker = root / "image-request.json"
    target = root / name
    if not marker.exists():
        if target.exists():
            raise TrialError("產物缺少請求登記，停止覆寫")
        return None
    if read_json(marker) != request_binding(state):
        raise TrialError("出圖請求與試跑登記不符")
    if not target.exists():
        raise TrialError("出圖請求結果不明。保留停點，可用 recover 匯入原請求的 PNG")
    return verify_png(target.read_bytes(), state["size"])
