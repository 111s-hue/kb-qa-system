from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class Block:
    """解析产物的最小单元：一段正文 + 它所处的标题路径。

    heading_path 例: ["部署手册", "环境配置", "GPU 驱动"]
    它就是 chunks 表里 heading_path 字段的来源。
    """

    text: str
    heading_path: list[str] = field(default_factory=list)
    page_number: int | None = None
    start_line: int | None = None
    end_line: int | None = None


class DocumentParser(Protocol):
    """所有解析器的统一接口：文件进，Block 列表出。

    用 Protocol 而不是继承基类：解析器之间没有共享逻辑，
    只需要"长得一样"，鸭子类型即可，少一层继承。
    """

    def parse(self, file_path: Path) -> list[Block]: ...
