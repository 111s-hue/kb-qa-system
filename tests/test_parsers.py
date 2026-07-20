from app.services.chunking import Chunker
from app.services.parsing.base import Block
from app.services.parsing.markdown_parser import MarkdownParser


def test_markdown_tracks_heading_and_lines(tmp_path):
    path = tmp_path / "guide.md"
    path.write_text("# 部署\n\n第一行\n第二行\n\n## 回滚\n操作步骤", encoding="utf-8")
    blocks = MarkdownParser().parse(path)
    assert blocks[0].heading_path == ["部署"]
    assert blocks[0].start_line == 3
    assert blocks[0].end_line == 4
    assert blocks[1].heading_path == ["部署", "回滚"]


def test_hash_without_space_is_not_heading(tmp_path):
    path = tmp_path / "sample.md"
    path.write_text("#123 不是标题\n正文", encoding="utf-8")
    blocks = MarkdownParser().parse(path)
    assert blocks[0].heading_path == []
    assert "#123" in blocks[0].text


def test_chunker_rejects_invalid_configuration():
    for max_chars, overlap in ((0, 0), (10, 10), (10, -1)):
        try:
            Chunker(max_chars=max_chars, overlap=overlap)
        except ValueError:
            pass
        else:
            raise AssertionError("无效分块配置必须报错")


def test_chunker_prefers_sentence_boundary():
    text = "甲" * 70 + "。" + "乙" * 70
    chunks = Chunker(max_chars=100, overlap=10).split([Block(text=text)])
    assert chunks[0].content.endswith("。")
    assert len(chunks) == 2
