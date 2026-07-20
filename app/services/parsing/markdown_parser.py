from pathlib import Path

from app.services.parsing.base import Block


class MarkdownParser:
    """按标题层级切 Markdown：遇到 #/##/### 就更新当前标题路径，
    正文行累积到当前路径下的 Block 里。"""

    def parse(self, file_path: Path) -> list[Block]:
        text = file_path.read_text(encoding="utf-8")
        return self.parse_text(text)

    def parse_text(
        self,
        text: str,
        *,
        page_number: int | None = None,
        heading_stack: list[str] | None = None,
    ) -> list[Block]:
        blocks: list[Block] = []
        headings = heading_stack if heading_stack is not None else []
        buffer: list[str] = []  # 当前正文累积
        buffer_start: int | None = None
        buffer_end: int | None = None

        def flush() -> None:
            """把 buffer 里累积的正文落成一个 Block。"""
            nonlocal buffer_start, buffer_end
            content = "\n".join(buffer).strip()
            if content:
                blocks.append(
                    Block(
                        text=content,
                        heading_path=list(headings),
                        page_number=page_number,
                        start_line=buffer_start,
                        end_line=buffer_end,
                    )
                )
            buffer.clear()
            buffer_start = None
            buffer_end = None

        for line_number, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            # CommonMark 风格标题必须在 # 后有空格，避免把 #123 当标题。
            hashes = len(stripped) - len(stripped.lstrip("#"))
            is_heading = (
                1 <= hashes <= 6 and len(stripped) > hashes and stripped[hashes] == " "
            )
            if is_heading:
                flush()  # 新标题出现，先把上一节正文落块
                level = hashes
                title = stripped[hashes:].strip().rstrip("#").strip()
                if not title:
                    continue
                # 标题栈收缩到父层级，再压入当前标题：
                # 例如当前在 [A, B, C]（###层），来了一个 ## 标题 D → 栈变为 [A, D]
                del headings[level - 1 :]
                headings.append(title)
            else:
                buffer.append(line)
                if stripped:
                    buffer_start = buffer_start or line_number
                    buffer_end = line_number
        flush()  # 文件结尾的最后一节
        return blocks
