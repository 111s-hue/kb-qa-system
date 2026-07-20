import hashlib
import json
import os
from pathlib import Path
import uuid
import zipfile

import aiofiles
from fastapi import UploadFile

from app.config import get_settings
from app.core.errors import AppError


ALLOWED_SUFFIXES = {".md", ".pdf", ".docx"}


def _validate_content(path: Path, suffix: str, head: bytes) -> None:
    if suffix == ".pdf" and not head.startswith(b"%PDF-"):
        raise AppError(400, "文件扩展名为 PDF，但内容不是有效 PDF")
    if suffix == ".docx":
        if not head.startswith(b"PK\x03\x04"):
            raise AppError(400, "文件扩展名为 DOCX，但内容不是有效 Word 文档")
        try:
            with zipfile.ZipFile(path) as archive:
                if "[Content_Types].xml" not in archive.namelist() or not any(
                    name.startswith("word/") for name in archive.namelist()
                ):
                    raise AppError(400, "DOCX 文件结构不完整")
        except zipfile.BadZipFile as exc:
            raise AppError(400, "DOCX 文件已损坏") from exc
    if suffix == ".md":
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise AppError(400, "Markdown 文件必须使用 UTF-8 编码") from exc
        if "\x00" in text:
            raise AppError(400, "Markdown 文件包含二进制内容")


async def save_upload(upload: UploadFile) -> tuple[Path, str, int, str, str]:
    settings = get_settings()
    original_name = Path(upload.filename or "").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise AppError(400, "仅支持 .md、.pdf、.docx 文件")
    max_size = (
        settings.pdf_max_bytes if suffix == ".pdf" else settings.markdown_docx_max_bytes
    )
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = settings.upload_dir / ".tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / f"{uuid.uuid4().hex}{suffix}"
    final_path = settings.upload_dir / f"{uuid.uuid4().hex}{suffix}"
    digest = hashlib.sha256()
    total = 0
    head = b""
    try:
        async with aiofiles.open(temp_path, "wb") as target:
            while chunk := await upload.read(1024 * 1024):
                if not head:
                    head = chunk[:16]
                total += len(chunk)
                if total > max_size:
                    raise AppError(
                        413, f"文件过大，当前类型上限为 {max_size // 1024 // 1024} MiB"
                    )
                digest.update(chunk)
                await target.write(chunk)
        if total == 0:
            raise AppError(400, "不能上传空文件")
        _validate_content(temp_path, suffix, head)
        os.replace(temp_path, final_path)
        return final_path, original_name, total, digest.hexdigest(), suffix.lstrip(".")
    except Exception:
        temp_path.unlink(missing_ok=True)
        final_path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()


def parse_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        value = json.loads(raw)
        if not isinstance(value, list):
            raise ValueError
        tags = [str(item).strip() for item in value if str(item).strip()]
    except (json.JSONDecodeError, ValueError):
        tags = [item.strip() for item in raw.split(",") if item.strip()]
    if len(tags) > 20 or any(len(tag) > 64 for tag in tags):
        raise AppError(422, "标签最多 20 个，每个不超过 64 字符")
    return tags
