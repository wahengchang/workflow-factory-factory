"""Conversation workflow filesystem and image request journal."""

import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

import fcntl

from image_api import mock_image, openai_image, verify_png


class Stopped(Exception):
    """A local stop that is safe to show without exposing provider data."""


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


def image_result(path, size, mode, model, *, prompt=None, recovered=None, binding=None):
    """Return a durable original, or make at most one request for this path."""
    journal_path = path.with_suffix(".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    with locked(path.with_suffix(".lock")):
        journal = (json.loads(journal_path.read_text()) if journal_path.exists() else None)
        if journal and (journal["size"], journal["mode"], journal["model"], journal.get("binding")) != (
            size, mode, model, binding,
        ):
            raise Stopped("圖片設定與既有請求不符")
        if journal and journal["status"] == "complete":
            if not path.is_file() or verify_png(path.read_bytes(), size) != journal["sha256"]:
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
            # Check the local decoder before entering a possibly billable request.
            fixture = mock_image(prompt, size)
            journal = {"status": "submitted", "size": size, "mode": mode, "model": model}
            if binding is not None:
                journal["binding"] = binding
            write_json(journal_path, journal)
            png = fixture if mode == "mock" else openai_image(prompt, model, size, key)
            source = mode

        checksum = verify_png(png, size)
        if not path.exists():
            write_bytes(path, png)
        write_json(journal_path, dict(journal, status="complete", sha256=checksum, source=source))
        return path
