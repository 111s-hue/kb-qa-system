"""用法: uv run python scripts/try_parse.py 某个文件.md 或 .pdf"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.chunking import Chunker
from app.services.parsing.markdown_parser import MarkdownParser
from app.services.parsing.pdf_parser import PdfParser
from app.services.parsing.docx_parser import DocxParser

path = Path(sys.argv[1])
parser = {".md": MarkdownParser(), ".pdf": PdfParser(), ".docx": DocxParser()}[
    path.suffix
]
chunks = Chunker().split(parser.parse(path))

for c in chunks[:10]:
    print(f"--- chunk {c.chunk_index} | [{c.heading_path}] | {len(c.content)}字 ---")
    print(c.content[:120], "…\n")
print(f"共 {len(chunks)} 个片段")
