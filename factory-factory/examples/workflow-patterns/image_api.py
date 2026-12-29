"""Single-image OpenAI Image API transport and a local delivery journal."""

import base64
import hashlib
import json
import os
import struct
import tempfile
import urllib.error
import urllib.request
import zlib
from contextlib import contextmanager
from pathlib import Path

import fcntl

DEFAULT_MODEL = "gpt-image-2.6-sunburst"
IMAGE_URL = "https://api.openai.com/v1/images/generations"
SIZES = {"portrait": "1024x1536", "square": "1024x1024"}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class Stopped(Exception):
    """A local stop that is safe to show without exposing provider data."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
            sync_directory(path.parent)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path, value):
    write_bytes(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


@contextmanager
def locked(path):
    with path.open("a+b") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def verify_png(data, size):
    expected = tuple(map(int, size.split("x")))
    if not data.startswith(PNG_SIGNATURE):
        raise Stopped("PNG 簽章不符")
    offset = len(PNG_SIGNATURE)
    has_data = False
    while offset + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 12 + length
        if end > len(data):
            break
        content = data[offset + 8:end - 4]
        if zlib.crc32(kind + content) != struct.unpack_from(">I", data, end - 4)[0]:
            raise Stopped("PNG 區塊校驗失敗")
        if offset == len(PNG_SIGNATURE):
            if kind != b"IHDR" or length != 13:
                raise Stopped("PNG 缺少有效的 IHDR")
            if struct.unpack_from(">II", content) != expected:
                raise Stopped(f"PNG 尺寸須為 {size}")
        has_data |= kind == b"IDAT"
        if kind == b"IEND" and has_data and length == 0 and end == len(data):
            return
        offset = end
    raise Stopped("PNG 資料不完整")


def fixture_png(size):
    """An offline PNG fixture with observable bands, independent of a model."""
    width, height = map(int, size.split("x"))

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    left = bytes((194, 112, 72)) * (width // 2)
    right = bytes((239, 223, 185)) * (width // 2)
    row = b"\x00" + left + right
    return (
        PNG_SIGNATURE
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(row * height))
        + chunk(b"IEND", b"")
    )


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_png(prompt, size, model, key):
    body = {
        "model": model, "prompt": prompt, "size": size, "n": 1, "output_format": "png",
    }
    request = urllib.request.Request(
        IMAGE_URL, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=240) as response:
            images = json.load(response)["data"]
            if len(images) != 1:
                raise ValueError
            return base64.b64decode(images[0]["b64_json"], validate=True)
    except urllib.error.HTTPError as error:
        raise Stopped(f"圖片 API 回傳 HTTP {error.code}，已保留停點") from None
    except (OSError, ValueError, KeyError, TypeError):
        raise Stopped("圖片 API 回應不明或無法讀取，已保留停點") from None


def image_result(path, size, mode, model, *, prompt=None, recovered=None):
    """Return a durable original, or make at most one request for this path."""
    journal_path = path.with_suffix(".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    with locked(path.with_suffix(".lock")):
        journal = (json.loads(journal_path.read_text()) if journal_path.exists() else None)
        if journal and (journal["size"], journal["mode"], journal["model"]) != (size, mode, model):
            raise Stopped("圖片設定與既有請求不符")
        if journal and journal["status"] == "complete":
            if not path.is_file() or sha256(path.read_bytes()) != journal["sha256"]:
                raise Stopped("原圖遺失或已修改，保留紀錄並停止")
            return path
        if path.exists():
            if not journal:
                raise Stopped("找到沒有請求紀錄的圖片")
            # A crash between atomic PNG write and journal completion is recoverable.
            png = path.read_bytes()
            source = "local"
        elif recovered is not None:
            if not journal:
                raise Stopped("目前沒有可復原的請求")
            png = recovered
            source = "operator"
        else:
            if journal:
                raise Stopped("前次圖片請求結果不明，請核對原請求後復原")
            if prompt is None:
                return None
            key = os.environ.get("OPENAI_API_KEY")
            if mode == "live" and not key:
                raise Stopped("缺少本機 OPENAI_API_KEY，未送出請求")
            journal = {"status": "submitted", "size": size, "mode": mode, "model": model}
            write_json(journal_path, journal)
            png = fixture_png(size) if mode == "mock" else request_png(prompt, size, model, key)
            source = mode

        verify_png(png, size)
        if not path.exists():
            write_bytes(path, png)
        write_json(journal_path, dict(journal, status="complete", sha256=sha256(png), source=source))
        return path
