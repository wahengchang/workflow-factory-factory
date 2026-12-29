"""Files shared by the trial runner and the AWE step executor."""

import hashlib
import json
import os
import struct
import tempfile
import zlib
from contextlib import contextmanager
from pathlib import Path

import fcntl


class TrialError(Exception):
    pass


SIZES = {"square": "1024x1024", "portrait": "1024x1536"}
DEFAULT_IMAGE_MODEL = "gpt-image-2.6-sunburst"


def digest(data):
    return hashlib.sha256(data).hexdigest()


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


def png_dimensions(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise TrialError("產物必須是完整的 PNG")
    offset = 8
    dimensions = None
    has_pixels = False
    while offset + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + length
        if end + 4 > len(data):
            break
        payload = data[offset + 8:end]
        checksum = struct.unpack_from(">I", data, end)[0]
        if checksum != zlib.crc32(kind + payload):
            raise TrialError("PNG 校驗失敗")
        if offset == 8 and kind == b"IHDR" and length == 13:
            width, height = struct.unpack_from(">II", payload)
            dimensions = f"{width}x{height}"
        if kind == b"IDAT" and payload:
            has_pixels = True
        offset = end + 4
        if kind == b"IEND" and length == 0 and dimensions and has_pixels and offset == len(data):
            return dimensions
    raise TrialError("PNG 檔案不完整")


def verify_png(data, size):
    actual = png_dimensions(data)
    if actual != size:
        raise TrialError(f"PNG 尺寸為 {actual}，需要 {size}")
    return digest(data)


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
