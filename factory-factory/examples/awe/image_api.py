"""Shared PNG validation and single-request OpenAI Image API for both examples."""

import base64
import hashlib
import io
import json
import struct
import urllib.error
import urllib.request
import zlib
from pathlib import Path


class ImageError(Exception):
    pass


SIZES = {"square": "1024x1024", "portrait": "1024x1536"}
DEFAULT_IMAGE_MODEL = "gpt-image-2.6-sunburst"
PNG_END = bytes.fromhex("0000000049454e44ae426082")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_idat_end(data, width, height):
    # Pillow may deliver a complete raster before checking the zlib trailer.
    # Verify that trailer too, with an output bound for a 16-bit RGBA raster.
    remaining = height * (width * 8 + 8)
    stream = zlib.decompressobj()
    offset = 8
    try:
        while offset + 12 <= len(data):
            length, kind = struct.unpack_from(">I4s", data, offset)
            end = offset + 8 + length
            if kind == b"IDAT":
                remaining -= len(stream.decompress(data[offset + 8:end], remaining + 1))
                if remaining < 0 or stream.unused_data:
                    raise ImageError("PNG 像素壓縮資料無效")
            offset = end + 4
    except zlib.error:
        raise ImageError("PNG 像素壓縮資料無效") from None
    if not stream.eof:
        raise ImageError("PNG 像素壓縮資料已截斷")


def png_dimensions(data, expected=None):
    """Use Pillow for both integrity checking and full pixel decoding."""
    try:
        from PIL import Image
    except ImportError:
        raise ImageError("PNG 驗證需要 Pillow。請依範本的 requirements.txt 安裝") from None

    if not data.endswith(PNG_END):
        raise ImageError("PNG 檔案不完整")
    try:
        with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
            width, height = image.size
            actual = f"{width}x{height}"
            if expected is not None and actual != expected:
                raise ImageError(f"PNG 尺寸為 {actual}，需要 {expected}")
            if actual not in SIZES.values() or getattr(image, "is_animated", False):
                raise ImageError("需要單張 1024x1024 或 1024x1536 PNG")
            image.verify()
        with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
            image.load()
        verify_idat_end(data, width, height)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ImageError("PNG 校驗或像素解碼失敗") from None
    return actual


def verify_png(data, size):
    png_dimensions(data, expected=size)
    return digest(data)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def openai_image(prompt, model, size, key):
    """Request one PNG and return its original bytes after validation."""
    if size not in SIZES.values() or not key:
        raise ImageError("出圖需要支援的尺寸與本機 OPENAI_API_KEY")
    request = urllib.request.Request(
        "https://api.openai.com/v1/images/generations",
        data=json.dumps({
            "model": model, "prompt": prompt, "size": size,
            "output_format": "png", "n": 1,
        }).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=480) as response:
            images = json.load(response)["data"]
            if not isinstance(images, list) or len(images) != 1:
                raise ValueError("expected one image")
            data = base64.b64decode(images[0]["b64_json"], validate=True)
    except urllib.error.HTTPError as error:
        raise ImageError(f"Image API 回傳 HTTP {error.code}。停在原請求，等待人工查證") from None
    except (OSError, ValueError, KeyError, TypeError):
        raise ImageError("Image API 未交付可驗證的回應。停在原請求，等待人工查證") from None
    verify_png(data, size)
    return data


def mock_image(prompt, size):
    """Select exact fixture bytes using B's original palette choice."""
    if size not in SIZES.values():
        raise ImageError("合成圖尺寸需為 1024x1024 或 1024x1536")
    accent = 1 + hashlib.sha256(prompt.encode()).digest()[0] % 3
    data = (Path(__file__).parent / "fixtures" / f"{size}-{accent}.png").read_bytes()
    verify_png(data, size)
    return data
