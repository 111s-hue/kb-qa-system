from pathlib import Path

import pytest

from app.core.errors import AppError
from app.services.file_storage import _validate_content, parse_tags


def test_parse_tags_accepts_json_and_csv():
    assert parse_tags('["后端", "部署"]') == ["后端", "部署"]
    assert parse_tags("后端, 部署") == ["后端", "部署"]


def test_fake_pdf_is_rejected(tmp_path):
    path = tmp_path / "fake.pdf"
    path.write_bytes(b"not a pdf")
    with pytest.raises(AppError, match="有效 PDF"):
        _validate_content(path, ".pdf", b"not a pdf")


def test_fake_docx_is_rejected(tmp_path):
    path = Path(tmp_path) / "fake.docx"
    path.write_bytes(b"plain text")
    with pytest.raises(AppError, match="有效 Word"):
        _validate_content(path, ".docx", b"plain text")
