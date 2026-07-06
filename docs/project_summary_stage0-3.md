# 项目阶段性总结（阶段 0 ~ 阶段 3 前半程）

> 项目：企业知识库问答系统（kb-qa-system）
> 总结时间：2026-07-04
> 用途：进度存档 + 踩坑账本 + 面试素材库

## 一、进度总览

| 阶段 | 内容 | 状态 | 产出物 |
|---|---|---|---|
| 0 | 需求定义 | ✅ 完成 | docs/PRD.md（v1.1，两轮评审） |
| 1 | 技术选型与架构设计 | ✅ 完成 | architecture.md + part2 数据模型与 API 契约 |
| 2 | 工程初始化 | ✅ 完成 | uv + FastAPI 骨架 + pre-commit + health check + GitHub 双分支 |
| 3 | MVP 核心链路 | 🔄 进行中 | 解析/分块 ✅、Embedding ✅、向量库 ✅、IngestionService 开发中 |

当前已验证的端到端能力：`.md/.pdf/.docx 解析 → 结构化分块 → bge-m3 批量嵌入 → Qdrant 入库 → 语义检索返回 top-k 带相似度`。

## 二、关键设计决策及理由（面试高频）

1. **PRD 先行，"不做什么"比"做什么"更重要**：工单流、统计看板、SSO 等明确移出 MVP 并写明理由，防范围蔓延；功能列表、核心流程、成功指标三章对账（每个指标能指出数据来源字段）。
2. **技术栈**：FastAPI（IO 密集场景的原生异步）+ PostgreSQL（写并发、Alembic 迁移能力，而非"高并发"这种弱理由）+ Qdrant 本地模式（原为 ChromaDB，见踩坑第 5 条）+ DeepSeek V4-Flash + 硅基流动 bge-m3。
3. **成本红线量化**：单次问答 ≈0.005 元 < 0.016 元红线，月成本 ≈110 元 < 500 元预算，计算过程写入选型文档。
4. **数据安全边界如实声明**：不宣称"数据不出内网"，明确知识片段会经 HTTPS 送往 LLM 服务商，配套缓释措施（协议承诺不训练、Prompt 最小化、涉密不入库）+ P1 内网开源模型演进路径。
5. **分层与抽象**：解析器输出统一中间表示 Block（一份分块逻辑吃三种格式）；VectorStore 仓储抽象（业务代码不准直接 import 底层库）——该抽象在 chromadb→qdrant 迁移中兑现，上层零改动。
6. **跨存储一致性靠操作顺序**：删除文档必须"先删向量、后删 PG 记录"，把失败后果设计成无害的一侧（孤儿记录 vs 幽灵片段）。
7. **幂等入库**：重复入库 = 先按 document_id 删旧片段再写入，用确定性关联键而非相似度比对解决一致性问题。

## 三、踩坑账本（按时间序，含根因与解法）

### 1. 多 Python 环境漂移（贯穿全程的元问题）
**症状**：装了包却 import 报错；uv 时有时无；pip 误伤 conda base。
**根因**：本机共存 conda base（开机自动激活 + 写入系统 PATH）、各 conda env、项目 .venv 三类解释器，裸 `python`/`pip` 命令随终端状态漂移。
**解法与规矩**：
- 验身第一：`python -c "import sys; print(sys.executable)"` 是排查一切 import 错误的第一反应；
- 命令纪律：要么 `uv run` 前缀，要么显式路径 `.venv\Scripts\python.exe`，永不裸调；
- 关闭 conda 自动激活：`conda config --set auto_activate_base false`；
- uv 用官方独立安装，不寄生 conda。

### 2. pip 误伤 conda base
**症状**：`pip install onnxruntime` 后 conda base 报出大量依赖冲突（numpy 2.4.6 打坏 tensorflow/matplotlib/scipy 等）。
**根因**：uv 创建的 venv 默认不带 pip，裸 `pip` 沿 PATH 漂移到 conda base 执行。
**解法**：`ensurepip` 给 venv 补 pip；用兼容版本组合修复 conda base（numpy 1.26.4 等）；教训同上——跳过验证步骤（pip -V）的代价。

### 3. onnxruntime DLL 初始化失败（本机顽疾）
**症状**：`ImportError: DLL load failed while importing onnxruntime_pybind11_state`，重装、降版本、VC++ 运行库排查均无效（运行库已是更新版本，0x80070666）。
**定性**：该包的原生扩展与本机环境不兼容，无解可绕。
**影响面**：pymupdf4llm 新版（OCR 功能引入 onnx）、chromadb 0.5.x（默认嵌入函数硬依赖 onnx）两案的共同凶手。

### 4. pymupdf4llm 依赖传染
**症状**：import pymupdf4llm 即触发 onnxruntime 崩溃，而项目根本不用 OCR。
**解法**：锁定 `pymupdf4llm==0.0.17`（未引入 OCR 模块的版本）。
**教训**：依赖的依赖也是你的依赖；"我需要这个依赖的哪个功能"决定"该容忍它多少麻烦"；技术债要记账（锁定原因、解锁条件）。

### 5. chromadb 两代皆不可用 → 迁移 Qdrant
**症状 A（1.5.9）**：`collection.add` 无声卡死或静默崩溃，Ctrl+C 无效，exit code -1073741819（0xC0000005 访问违例）——Rust 原生扩展在本机段错误。
**症状 B（0.5.23）**：import 即报 onnxruntime 缺失。根因是 `CollectionCommon` 把 `DefaultEmbeddingFunction()` 写在类属性默认值位置，**类定义时（import 时）即执行**，任何参数手段都来不及绕开——"模块顶层/类体做重活"是坏设计的教科书案例。
**解法**：弃用 chromadb，切换 qdrant-client 本地 path 模式（纯 Python、无原生扩展、无需服务进程）。因仓储抽象在位，仅重写 VectorStore 内部实现，接口与上层零改动。
**注记**：Qdrant path 模式单进程独占（文件锁）；生产部署可一行参数切 server 模式。

### 6. 文件魔数 vs 扩展名
**症状**：`PackageNotFoundError: Package not found at 'docs\prd.docx'`，但文件确实存在。
**根因**：把 .md 改后缀冒充 .docx——docx 本质是 zip 包，python-docx 按 zip 魔数（PK\x03\x04）解析失败。
**教训**：判断文件类型看魔数不看扩展名；解析层必须对"扩展名撒谎"的上传文件优雅报错。

### 7. 中文 Word 标题样式漏检（静默失败）
**症状**：DocxParser 用 `startswith("Heading")` 判断标题，中文版 Word 样式名为"标题 1"，全部漏检——不报错但所有内容失去层级。
**教训**：静默失败比崩溃更危险；国际化差异（样式名本地化）要进测试用例。

### 8. pytest 首战：考题本身出错
**症状**：断言 `["第一章"] in heading_paths` 失败，实际值是字符串 '第一章'。
**根因**：同名字段在管道不同阶段形状不同——Block.heading_path 是 list[str]，Chunk.heading_path 已序列化为 str（对齐存储层 VARCHAR）。
**教训**：pytest 失败信息的"期望 vs 实际"用于判断"被测代码错了还是考题错了"；边界处变形要看类型注解。

## 四、调试兵器库（本项目实战获得）

| 兵器 | 用途 | 案例 |
|---|---|---|
| `sys.executable` | 验明当前解释器身份 | 环境漂移全系列 |
| 文件头魔数 `open(f,'rb').read(4)` | 识破扩展名伪装 | 假 docx 案 |
| Ctrl+C 看 KeyboardInterrupt 栈 | 定位 Python 层卡死点 | —— |
| py-spy dump | 外部透视进程（含 native 卡死、GIL 被占） | 抓到卡死进程跑在 conda python 上 |
| `$LASTEXITCODE` / exit code | 定性静默崩溃（-1073741819=访问违例） | chromadb Rust 崩溃 |
| 最小复现脚本 | 剥离业务变量，裸测嫌疑组件 | min_chroma.py |
| git diff | 审计一切外来代码改动 | DeepSeek 改动核查 |

## 五、流程与协作教训

1. **评审意见必须逐条回应**（修改或说明不改理由），静默忽略是协作大忌；
2. **任何来源的代码（AI/同事/网上）进入分支，你就是责任人**——必须过脑、必须告知协作者、git diff 可审计；
3. **验证步骤不是可选项**：环境操作前先验身（pip -V / sys.executable），跳过一次就出一次事故；
4. **技术债记账**：每次降级/锁版本/绕行都写明原因与解锁条件（troubleshooting.md）；
5. **代码能跑 ≠ 能进项目**：讲不出设计理由的代码是面试陷阱（DocxParser 的 lxml 层遍历必须能解释为什么不用 doc.paragraphs——因为段落表格交错顺序会丢）。

## 六、已获得的面试故事线（素材索引）

- **完整生产流程**：PRD 评审 → 选型辩论 → 数据模型/API 契约 → 工程化 → TDD → 环境攻坚（每一步有文档留痕）；
- **最难的 bug**：chromadb 无声卡死 → py-spy 透视 → exit code 定性 → import 时执行的类属性根因分析 → 借助预留抽象层零成本迁移 Qdrant（一个故事串起调试方法论 + 架构设计价值）；
- **成本工程**：从 PRD 红线到选型比价到单次成本核算的完整闭环；
- **一致性设计**：跨存储删除顺序、幂等入库、引用快照反范式，三个案例一个原则。

## 七、当前遗留与下一步

**进行中**：IngestionService 实现 + Fake 对象单测 + smoke_pipeline 薄壳化（作业进行中）。
**已知观察待处理**：PRD 第 5 节多主题混入同一 chunk，检索 score 被稀释（top1 0.4493 且排序不理想）——留待阶段 5 建立 RAGAS 评估集后系统调优，拒绝单 query 过拟合。
**技术债清单**：pymupdf4llm 锁 0.0.17（部署环境验证 onnx 后可解锁）；Qdrant path→server 模式（部署阶段决策）；PDF 解析降级路径的结构损失（如触发）。
**后续路线**：IngestionService 收官 → PostgreSQL + SQLAlchemy + Alembic（documents 状态机上线）→ 检索问答服务（改写/拒识/SSE）→ 用户体系 → 测试与 RAGAS → Docker/CI/部署 → 复盘包装。
