from pathlib import Path

from app.services.parsing.base import Block


class MarkdownParser:
    """按标题层级切 Markdown：遇到 #/##/### 就更新当前标题路径，
    正文行累积到当前路径下的 Block 里。"""

    def parse(self, file_path: Path) -> list[Block]:
        text = file_path.read_text(encoding="utf-8")
        blocks: list[Block] = []
        heading_stack: list[str] = []  # 当前标题路径，如 ["部署手册", "环境配置"]
        buffer: list[str] = []  # 当前正文累积

        def flush() -> None:
            """把 buffer 里累积的正文落成一个 Block。"""
            content = "\n".join(buffer).strip()
            if content:
                blocks.append(Block(text=content, heading_path=list(heading_stack)))
            buffer.clear()

        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                flush()  # 新标题出现，先把上一节正文落块
                level = len(stripped) - len(stripped.lstrip("#"))  # '#'个数=层级
                title = stripped.lstrip("#").strip()
                # 标题栈收缩到父层级，再压入当前标题：
                # 例如当前在 [A, B, C]（###层），来了一个 ## 标题 D → 栈变为 [A, D]
                del heading_stack[level - 1 :]
                heading_stack.append(title)
            else:
                buffer.append(line)
        flush()  # 文件结尾的最后一节
        return blocks
