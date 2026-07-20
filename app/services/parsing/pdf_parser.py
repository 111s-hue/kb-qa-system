from pathlib import Path

import pymupdf4llm
from loguru import logger

from app.services.parsing.base import Block
from app.services.parsing.markdown_parser import MarkdownParser


class PdfParser:
    """PDF 策略：pymupdf4llm 把 PDF 转成带标题结构的 Markdown，
    然后直接复用 MarkdownParser —— 一份分块逻辑吃两种格式，
    这就是架构文档里"输出统一中间表示"的现金价值。"""

    MIN_TEXT_LENGTH = 50  # 全文提取文本少于此值，判定为扫描件/图片型 PDF

    def parse(self, file_path: Path) -> list[Block]:
        pages = pymupdf4llm.to_markdown(
            str(file_path), page_chunks=True, show_progress=False
        )
        md_text = "\n".join(page["text"] for page in pages)

        if len(md_text.strip()) < self.MIN_TEXT_LENGTH:
            # 对应架构文档的处理边界：扫描件 MVP 阶段拒绝入库
            logger.warning("PDF appears to be scanned/image-based: {}", file_path.name)
            raise ValueError(
                "该 PDF 无文字层（疑似扫描件），当前版本不支持，请上传文字版 PDF"
            )

        parser = MarkdownParser()
        blocks: list[Block] = []
        heading_stack: list[str] = []
        for page in pages:
            blocks.extend(
                parser.parse_text(
                    page["text"],
                    page_number=int(page["metadata"]["page"]),
                    heading_stack=heading_stack,
                )
            )
        return blocks
