from app.services.chunking import Chunker
from app.services.parsing.base import Block


def test_long_text_is_split_with_overlap():
    """考题1：超长文本会被切成多块，且相邻块有重叠。"""
    # 1. 造输入：一段 2000 字符的文本（远超 max_chars=800）
    #    用可预测的内容，方便断言（str(i%10) 循环 0-9）
    long_text = "".join(str(i % 10) for i in range(2000))
    blocks = [Block(text=long_text, heading_path=["测试章节"])]

    # 2. 调用被测代码
    chunker = Chunker(max_chars=800, overlap=100)
    chunks = chunker.split(blocks)

    # 3. 断言
    assert len(chunks) > 1, "2000字的文本必须被切成多块"
    for i in range(len(chunks) - 1):
        prev, curr = chunks[i].content, chunks[i + 1].content
        # 前一块的最后100字符 == 后一块的前100字符，重叠才算真的存在
        assert prev[-100:] == curr[:100], f"第{i}块和第{i + 1}块之间没有重叠"


def test_different_headings_never_mix():
    """考题2：不同 heading_path 的内容绝不混进同一个 chunk。"""
    blocks = [
        Block(text="甲" * 100, heading_path=["第一章"]),
        Block(text="乙" * 100, heading_path=["第二章"]),
    ]
    chunks = Chunker(max_chars=800, overlap=100).split(blocks)

    # 提示1：两个 block 都不超长，所以应该恰好得到 2 个 chunk
    assert len(chunks) == 2, f"期望 2 个 chunk，实际得到 {len(chunks)} 个"

    # 提示2：遍历每个 chunk，断言"甲"和"乙"不同时出现在同一个 chunk.content 里
    for chunk in chunks:
        has_甲 = "甲" in chunk.content
        has_乙 = "乙" in chunk.content
        assert not (has_甲 and has_乙), (
            f"Chunk {chunk.chunk_index} 同时包含'甲'和'乙'，"
            f"heading_path={chunk.heading_path}"
        )

    # 提示3：顺便断言每个 chunk 的 heading_path 是正确的那一个
    heading_paths = [chunk.heading_path for chunk in chunks]
    assert "第一章" in heading_paths, (
        f"缺少 heading_path='第一章'，实际: {heading_paths}"
    )
    assert "第二章" in heading_paths, (
        f"缺少 heading_path='第二章'，实际: {heading_paths}"
    )
