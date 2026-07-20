from dataclasses import dataclass

from app.services.parsing.base import Block


@dataclass
class Chunk:
    """入库前的最终片段，字段与 PG chunks 表一一对应。"""

    content: str
    heading_path: str  # 序列化成 "部署手册 > 环境配置" 的字符串
    chunk_index: int
    page_number: int | None = None
    start_line: int | None = None
    end_line: int | None = None


class Chunker:
    """两条规则的分块策略：
    1. 标题边界优先：不同 heading_path 的内容绝不混进同一个 chunk
       （语义边界比字数边界更重要——这是你面试时要讲的第一句话）；
    2. 超长切分 + 重叠：同一节内容超过 max_chars 则按字数切，
       相邻块之间保留 overlap 个字符的重叠，防止关键句子被拦腰斩断后
       两边都检索不到。
    中文场景用字符数而非 token 数做度量：偏差可接受，且省一次分词开销。
    """

    def __init__(self, max_chars: int = 800, overlap: int = 100):
        if max_chars <= 0:
            raise ValueError("块大小必须大于 0")
        if overlap < 0 or overlap >= max_chars:
            raise ValueError("重叠必须大于等于 0 且小于块大小")
        self.max_chars = max_chars
        self.overlap = overlap

    def split(self, blocks: list[Block]) -> list[Chunk]:
        chunks: list[Chunk] = []
        for block in blocks:
            if not block.text.strip():
                continue
            path_str = " > ".join(block.heading_path)
            for piece in self._split_text(block.text):
                chunks.append(
                    Chunk(
                        content=piece,
                        heading_path=path_str,
                        chunk_index=len(chunks),  # 全文档内的连续序号
                        page_number=block.page_number,
                        start_line=block.start_line,
                        end_line=block.end_line,
                    )
                )
        return chunks

    def _split_text(self, text: str) -> list[str]:
        if len(text) <= self.max_chars:
            return [text]
        pieces, start = [], 0
        while start < len(text):
            hard_end = min(start + self.max_chars, len(text))
            end = hard_end
            if hard_end < len(text):
                # 在块后 40% 中优先寻找段落/句子边界，减少硬切句子。
                search_from = start + int(self.max_chars * 0.6)
                candidates = [
                    text.rfind(mark, search_from, hard_end)
                    for mark in ("\n\n", "\n", "。", "！", "？", ". ", "; ", "；")
                ]
                boundary = max(candidates)
                if boundary >= search_from:
                    end = boundary + (
                        2 if text[boundary : boundary + 2] == "\n\n" else 1
                    )
            piece = text[start:end].strip()
            if piece:
                pieces.append(piece)
            if end >= len(text):
                break
            next_start = max(0, end - self.overlap)
            if next_start <= start:
                next_start = end
            start = next_start
        return pieces
