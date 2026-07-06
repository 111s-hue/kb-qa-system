from pathlib import Path
from app.services.parsing.base import Block


class DocxParser:
    """解析 .docx 文件，按标题层级切分为 Block 列表。"""

    @staticmethod
    def _heading_level(style_name: str) -> int | None:
        for prefix in ("Heading ", "标题 "):
            if style_name.startswith(prefix):
                try:
                    return int(style_name.removeprefix(prefix).strip())
                except ValueError:
                    return None
        return None

    def parse(self, file_path: Path) -> list[Block]:
        try:
            from docx import Document as DocxDocument
        except ImportError:
            raise ImportError(
                "解析 .docx 需要 python-docx 库。请运行: pip install python-docx"
            )

        doc = DocxDocument(str(file_path))
        blocks: list[Block] = []
        heading_stack: list[str] = []
        buffer: list[str] = []

        def flush() -> None:
            content = "\n".join(buffer).strip()
            if content:
                blocks.append(Block(text=content, heading_path=list(heading_stack)))
            buffer.clear()

        # 遍历段落和表格（按文档中的出现顺序）
        from docx.oxml.ns import qn
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        # 获取文档 body 的所有子元素，保持段落和表格的顺序
        body = doc.element.body
        for child in body:
            if child.tag == qn("w:p"):
                para = Paragraph(child, doc)
                # 找到对应的 paragraph 对象
                for p in doc.paragraphs:
                    if p._element is child:
                        para = p
                        break
                if para is None:
                    continue

                text = para.text.strip()
                if not text:
                    continue

                style_name = para.style.name if para.style else ""
                level = self._heading_level(style_name)
                if level:
                    flush()
                    del heading_stack[level - 1 :]
                    heading_stack.append(text)
                else:
                    buffer.append(text)
            elif child.tag == qn("w:tbl"):
                flush()  # 表格前先落块
                table = Table(child, doc)
                for t in doc.tables:
                    if t._element is child:
                        table = t
                        break
                if table is None:
                    continue

                table_lines = []
                for row in table.rows:
                    row_text = "\t".join(
                        cell.text.strip() for cell in row.cells if cell.text.strip()
                    )
                    if row_text:
                        table_lines.append(row_text)
                if table_lines:
                    blocks.append(
                        Block(
                            text="\n".join(table_lines),
                            heading_path=list(heading_stack),
                        )
                    )

        flush()
        return blocks
