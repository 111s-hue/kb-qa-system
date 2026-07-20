# 企业知识库问答系统

面向小型团队的全栈 RAG（Retrieval-Augmented Generation）系统。管理员上传 Markdown、PDF 或 Word，系统异步解析并写入向量库；员工通过聊天界面获得严格基于内部知识、带来源引用且支持强拒识的流式答案。

## 功能

- 文档上传、状态轮询、元数据编辑、正文替换、下载和一致性删除
- Markdown 标题/行号、PDF 页码、Word 标题与表格顺序保留
- SiliconFlow `bge-m3` Embedding、Qdrant Top-K 检索和可校准拒识阈值
- DeepSeek V4 Flash 非思考模式、SSE 流式答案和 `[S1]` 引用
- 用户名密码、Argon2id、HttpOnly JWT Cookie、CSRF、管理员/员工 RBAC
- 会话历史、反馈、引用点击、首 Token 延迟与 Token 用量留痕
- React + TypeScript + Ant Design 管理端和聊天端
- PostgreSQL、Redis Streams + Taskiq、Qdrant Server、Docker Compose

## 架构

```text
Browser / React
      │ HTTP + Cookie + SSE
      ▼
Nginx ──► FastAPI ──► PostgreSQL
              │           └─ 用户、文档、片段、会话、反馈
              ├──────► Qdrant Server
              │           └─ 1024 维向量与可检索 payload
              ├──────► DeepSeek Chat API
              └──────► Redis Streams ──► Taskiq Worker ──► SiliconFlow Embedding
```

原始文件、PostgreSQL、Redis 和 Qdrant 留在本机/内网；问答上下文会发送到 DeepSeek，入库文本会发送到 SiliconFlow。涉密文档不应上传。

第一次部署、日常再次启动、更新重建、停止服务和故障排查请查看 [`docs/operations_startup.md`](docs/operations_startup.md)。

## 快速启动（Docker Compose）

要求 Docker Desktop/Engine 和 Compose v2；若 Docker daemon 未启动，只能执行 Compose 静态配置检查，不能完成真实容器验收。

```powershell
Copy-Item .env.example .env
# 编辑 .env：至少填写 DEEPSEEK_API_KEY、SILICONFLOW_API_KEY、JWT_SECRET_KEY
docker compose up --build -d
docker compose exec api python -m app.cli create-admin --username admin
```

访问：

- Web：<http://localhost:8080>
- API 文档：<http://localhost:8080/docs>
- Readiness：<http://localhost:8080/api/health/ready>

生产环境必须放在 HTTPS 反向代理后，设置 `ENVIRONMENT=production`、`COOKIE_SECURE=true`，使用强数据库密码并备份 `pgdata`、`qdrantdata` 和 `uploads` 卷。

## 本地开发

Python 3.11+、Node.js 24+、PostgreSQL 16、Redis 8、Qdrant 1.15。

```powershell
Copy-Item .env.example .env
uv --cache-dir .uv-cache sync
docker compose up -d postgres redis qdrant
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli create-admin --username admin
```

分别启动：

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
.\.venv\Scripts\taskiq.exe worker app.tasks.broker:broker app.tasks.ingestion --workers 1 --max-async-tasks 2 --ack-type when_executed
Set-Location frontend
npm.cmd install --cache .npm-cache --registry=https://registry.npmjs.org
npm.cmd run dev
```

开发地址为 <http://localhost:5173>，Vite 会把 `/api` 代理到 8000。

## 数据库和状态机

```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe downgrade -1
```

文档状态只允许 `pending → parsing → published/failed`。入库写入顺序保证检索不到半成品；删除严格执行向量、PG、原文件的顺序。处于 pending/parsing 的文档拒绝替换或删除。

## 测试与检查

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\alembic.exe upgrade head --sql
Set-Location frontend
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

真实服务 smoke（会产生 API 费用）：

```powershell
.\.venv\Scripts\python.exe scripts\smoke_embedding.py
.\.venv\Scripts\python.exe scripts\smoke_pipeline.py docs\PRD.md "拒识策略是什么"
.\.venv\Scripts\python.exe scripts\evaluate_retrieval.py
```

评估脚本读取 30 条可回答和 20 条不可回答 query，选择不可回答误接收率不超过 5% 时 F1 最高的阈值，并要求 Top-5 召回不低于 90%。把输出值写入 `RETRIEVAL_MIN_SCORE`。

开发环境显式清空 Qdrant collection：

```powershell
.\.venv\Scripts\python.exe scripts\clear_dev_vectors.py --yes
```

脚本会拒绝在 `ENVIRONMENT=production` 下执行。旧的本地 `qdrant_data/` 不会被自动删除，也不会自动迁移到 Qdrant Server。

## API 摘要

- `/api/auth/*`：登录、退出、当前用户、CSRF、修改密码
- `/api/users/*`：管理员创建、列出、修改角色/状态、重置密码
- `/api/documents/*`：文档全生命周期；`/api/chunks/{id}` 查看命中上下文
- `/api/conversations/*`：会话和 SSE 问答
- `/api/messages/{id}/feedback`：幂等反馈
- `/api/messages/{id}/citation-clicks`：引用点击埋点
- `/api/health`、`/live`、`/ready`：健康检查

SSE 顺序固定为 `meta → token* → done`，失败时发送 `error`。浏览器 POST 请求必须携带 `X-CSRF-Token`，前端已自动处理。

## 安全与运维注意事项

1. `.env` 已从 Git 索引移除并由 `.gitignore` 排除，但仍须在 DeepSeek、SiliconFlow 等控制台轮换所有曾出现过的真实密钥。项目不会自动重写 Git 历史。
2. 日志不记录密码、Cookie、API Key、完整 Prompt 或员工身份元数据。
3. 本 MVP 不支持 OCR、联网搜索、SSO、细粒度文档权限、reranker、工单和统计看板。
4. API 固定单 worker；解析与外部 Embedding 由 Taskiq worker 承担。需要扩容时先验证 Redis 锁、Qdrant 和成本预算。
5. 每月预算默认 500 元；消息保存 Token 用量和估算成本，达到配置比例（默认 80%）时写结构化告警。输入/输出单价由环境变量维护，实际价格以上线时服务商账单为准。
