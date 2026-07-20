# 企业知识库 RAG 启停操作手册

> 适用范围：使用 Docker Compose 在 Windows 主机上运行 `kb-qa-system`
>
> 主要用途：第一次启动、日常再次启动、更新后重建、停止服务和常见故障排查

## 1. 先区分三种操作

| 场景 | 使用命令 | 是否重新构建镜像 | 数据是否保留 |
|---|---|---:|---:|
| 第一次启动 | `docker compose up --build -d` | 是 | 是 |
| 日常再次启动 | `docker compose up -d` | 否 | 是 |
| 代码或依赖更新后启动 | `docker compose up --build -d` | 是 | 是 |

本项目的 FastAPI、Taskiq worker、React/Nginx、PostgreSQL、Redis 和 Qdrant 都在 Docker 容器中运行。浏览器仍通过本机地址访问系统。

## 2. 运行目录和访问地址

所有命令都应在项目根目录执行：

```powershell
Set-Location D:\Pythonspace\pythonProject\kb-qa-system
```

启动成功后的地址：

- 系统页面：<http://localhost:8080>
- API 文档：<http://localhost:8080/docs>
- 存活检查：<http://localhost:8080/api/health/live>
- 就绪检查：<http://localhost:8080/api/health/ready>

## 3. 第一次启动

### 3.1 启动 Docker Desktop

先打开 Docker Desktop，等待 Docker Engine 完全启动。然后检查：

```powershell
docker version
docker compose version
docker info
```

如果出现 `Cannot connect to the Docker daemon`、named pipe 或 Engine 未运行错误，应先处理 Docker Desktop，不能继续启动项目。

### 3.2 创建并填写 `.env`

检查 `.env` 是否已经存在：

```powershell
Test-Path .env
```

只有返回 `False` 时才复制模板：

```powershell
Copy-Item .env.example .env
```

如果已经返回 `True`，直接编辑现有 `.env`，不要用模板覆盖，避免丢失已经配置的密钥。

第一次启动前至少填写以下内容：

```dotenv
ENVIRONMENT=development
DEBUG=false

DEEPSEEK_API_KEY=填写真实DeepSeek密钥
SILICONFLOW_API_KEY=填写真实SiliconFlow密钥
JWT_SECRET_KEY=填写至少32字符的随机密钥
POSTGRES_PASSWORD=填写数据库强密码

COOKIE_SECURE=false
```

可以使用项目 Python 环境生成 JWT Secret：

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

将输出完整复制到 `JWT_SECRET_KEY`。

本地 Docker 开发建议保留：

```dotenv
LLM_MODEL=deepseek-v4-flash
EMBEDDING_MODEL=BAAI/bge-m3
QDRANT_COLLECTION=kb_chunks
RETRIEVAL_TOP_K=5
RETRIEVAL_MIN_SCORE=0.45
```

注意事项：

1. `.env` 不得提交到 Git；
2. 曾经暴露或提交过的 API Key 必须在供应商控制台轮换；
3. 第一次创建 PostgreSQL 数据卷前就应确定 `POSTGRES_PASSWORD`；
4. Docker Compose 会把容器内部的数据库、Redis 和 Qdrant 地址覆盖成服务名，因此 `.env` 中面向本地开发的 `localhost` 地址不影响容器互联；
5. 本机 HTTP 访问必须使用 `COOKIE_SECURE=false`，否则浏览器不会通过 HTTP 发送登录 Cookie。

### 3.3 检查 Compose 配置

```powershell
docker compose config --quiet
```

命令没有报错才继续。该命令只能验证 Compose 配置结构，不能证明容器和外部 API 已经可用。

### 3.4 构建并启动全部服务

```powershell
docker compose up --build -d
```

第一次执行会下载基础镜像、安装 Python/npm 依赖并构建前后端，通常比日常启动慢。

查看服务状态：

```powershell
docker compose ps
```

期望看到以下服务：

```text
postgres
redis
qdrant
api
worker
web
```

`postgres`、`redis`、`qdrant` 和 `api` 应最终显示 healthy。刚启动时短暂显示 starting 属于正常现象。

### 3.5 查看启动日志

```powershell
docker compose logs --tail 100 api
docker compose logs --tail 100 worker
```

持续跟踪日志：

```powershell
docker compose logs -f api worker
```

按 `Ctrl+C` 只会退出日志查看，不会停止容器。

API 容器启动时会自动执行：

```text
alembic upgrade head
```

因此第一次启动和代码升级后都会自动应用尚未执行的数据库迁移。

### 3.6 检查系统是否就绪

```powershell
Invoke-RestMethod http://localhost:8080/api/health/live
Invoke-RestMethod http://localhost:8080/api/health/ready
```

- `/live` 成功：API 进程已经运行；
- `/ready` 成功：API 能连接 PostgreSQL、Redis 和 Qdrant；
- `/live` 成功但 `/ready` 失败：优先检查三个基础服务及连接配置。

### 3.7 创建第一个管理员

仅第一次初始化时执行：

```powershell
docker compose exec api python -m app.cli create-admin --username admin
```

根据提示输入密码。输入密码时终端不显示字符属于正常现象。

创建完成后打开 <http://localhost:8080>，使用管理员账号登录。

### 3.8 第一次业务验证

建议按以下顺序完成 smoke：

1. 管理员登录；
2. 打开“文档管理”；
3. 上传一个内容已知的 Markdown、PDF 或 DOCX；
4. 等待状态从“等待处理”变为“解析中”，最终变为“已发布”；
5. 打开聊天页，提出一个文档中可以回答的问题；
6. 确认答案逐步流式显示；
7. 确认回答带 `[S1]` 等引用并能打开来源；
8. 再问一个文档中不存在的问题，确认系统明确拒识；
9. 点击“有帮助/有误”，确认反馈请求成功。

如果文档变为“失败”，展开失败原因，并检查 worker 日志：

```powershell
docker compose logs --tail 200 worker
```

## 4. 日常再次启动

日常启动不需要重新复制 `.env`、创建管理员或重新构建镜像。

### 4.1 标准启动方式

1. 打开 Docker Desktop；
2. 等待 Docker Engine 启动；
3. 进入项目目录；
4. 启动现有服务。

```powershell
Set-Location D:\Pythonspace\pythonProject\kb-qa-system
docker compose up -d
docker compose ps
Invoke-RestMethod http://localhost:8080/api/health/ready
```

推荐日常使用 `docker compose up -d`，因为它会补建缺失容器，并保持已有持久卷。

如果之前只执行过 `docker compose stop`，也可以运行：

```powershell
docker compose start
```

但 `start` 只能启动仍然存在的旧容器；容器已被 `down` 删除时必须使用 `up -d`。

## 5. 代码更新后重新启动

如果修改了以下内容，需要重新构建：

- Python 源码；
- React/TypeScript 源码；
- `requirements.txt`、`pyproject.toml` 或前端 `package.json`；
- Dockerfile、Nginx 或 Compose 配置。

执行：

```powershell
docker compose up --build -d
docker compose ps
docker compose logs --tail 100 api worker web
```

Compose 会替换需要更新的容器，但不会删除命名卷中的数据库、向量和上传文件。

如果怀疑旧镜像缓存导致代码未更新，可以执行：

```powershell
docker compose build --no-cache api worker web
docker compose up -d
```

`--no-cache` 构建耗时更长，只应在确认缓存异常时使用。

## 6. 修改 `.env` 后让配置生效

仅执行 `docker compose restart` 不一定重新读取 `env_file`。修改 API Key、模型、阈值、JWT 或其他后端环境变量后，应重新创建后端容器：

```powershell
docker compose up -d --force-recreate api worker
```

然后检查：

```powershell
docker compose logs --tail 100 api worker
Invoke-RestMethod http://localhost:8080/api/health/ready
```

特别注意：PostgreSQL 初始化完成后，单独修改 `.env` 中的 `POSTGRES_PASSWORD` 不会自动修改数据库卷里已经存在的用户密码，反而可能导致 API 无法连接数据库。

如果已有数据库需要修改密码，应在数据库内部执行密码变更，再同步更新 `.env`；不能只改文件。第一次部署时设置好强密码是最安全、最简单的做法。

## 7. 停止服务

### 7.1 暂时停止，保留容器和数据

```powershell
docker compose stop
```

再次启动：

```powershell
docker compose start
```

### 7.2 删除容器和网络，但保留业务数据

```powershell
docker compose down
```
再次启动：

```powershell
docker compose up -d
```

`docker compose down` 默认不会删除命名卷，因此用户、文档、向量和上传文件仍然保留。

### 7.3 禁止误用的数据清空命令

```powershell
docker compose down -v
```

`-v` 会删除 PostgreSQL、Redis、Qdrant、上传文件和日志等命名卷。除非明确要重置全部环境并已完成备份，否则不要执行。

## 8. 数据保存在哪里

Compose 使用以下命名卷：

| 卷 | 内容 | 丢失后的影响 |
|---|---|---|
| `pgdata` | 用户、文档、片段、会话、消息和反馈 | 业务数据丢失 |
| `qdrantdata` | 文档向量 | 无法进行知识检索 |
| `redisdata` | Redis Stream 和持久化数据 | 未处理任务可能丢失 |
| `uploads` | 上传的原始文件 | 引用无法打开原文 |
| `applogs` | 应用日志 | 故障追踪信息丢失 |

查看项目相关卷：

```powershell
docker volume ls
```

生产环境必须同时备份 PostgreSQL、Qdrant 和 uploads。只备份数据库而不备份向量或原始文件，无法完整恢复系统。

## 9. 常用状态和日志命令

查看全部服务：

```powershell
docker compose ps
```

查看最近日志：

```powershell
docker compose logs --tail 100
```

按服务查看：

```powershell
docker compose logs --tail 200 api
docker compose logs --tail 200 worker
docker compose logs --tail 200 postgres
docker compose logs --tail 200 redis
docker compose logs --tail 200 qdrant
docker compose logs --tail 200 web
```

重启单个服务：

```powershell
docker compose restart api
docker compose restart worker
```

进入 API 容器：

```powershell
docker compose exec api sh
```

查看当前数据库迁移版本：

```powershell
docker compose exec api alembic current
```

## 10. 常见故障处理

### 10.1 页面无法打开

执行：

```powershell
docker compose ps
docker compose logs --tail 100 web api
```

检查 8080 端口是否被其他程序占用：

```powershell
Get-NetTCPConnection -LocalPort 8080 -ErrorAction SilentlyContinue
```

如果端口被占用，可以停止占用程序，或修改 `docker-compose.yml` 中 Web 的端口映射，例如从 `8080:80` 改为 `8081:80`，之后访问 `http://localhost:8081`。

### 10.2 API 一直 unhealthy

```powershell
docker compose logs --tail 200 api
docker compose logs --tail 100 postgres redis qdrant
```

重点检查：

- 数据库密码是否在第一次启动后被单独修改；
- PostgreSQL、Redis、Qdrant 是否 healthy；
- `.env` 是否缺少 JWT 或外部服务密钥；
- Alembic 是否迁移失败。

### 10.3 登录失败

检查 API 日志：

```powershell
docker compose logs --tail 100 api
```

确认：

- 管理员已经创建；
- 用户未被停用；
- 本地 HTTP 环境使用 `COOKIE_SECURE=false`；
- 浏览器访问的是同一个 `localhost:8080` 地址，而不是在多个域名间切换。

如需创建另一个管理员：

```powershell
docker compose exec api python -m app.cli create-admin --username another-admin
```

### 10.4 文档长期停留在等待处理

```powershell
docker compose ps worker redis
docker compose logs --tail 200 worker redis
```

通常表示 worker 没有运行、Redis 不可用或任务消费失败。

### 10.5 文档解析失败

检查管理页失败原因和 worker 日志：

```powershell
docker compose logs --tail 200 worker
```

常见原因：

- 扫描型 PDF 没有文字层；
- 文件扩展名与真实内容不一致；
- Markdown 不是 UTF-8；
- DOCX 已损坏；
- 文件超出大小限制；
- SiliconFlow Key、限流或网络异常。

### 10.6 问答返回错误或一直没有 Token

```powershell
docker compose logs --tail 200 api
```

检查 DeepSeek API Key、模型名、网络、账户余额和限流状态。没有达到检索阈值时返回固定拒识属于正常业务结果，不是模型故障。

### 10.7 修改代码后页面还是旧版本

```powershell
docker compose up --build -d
```

然后在浏览器强制刷新。如果仍未更新：

```powershell
docker compose build --no-cache web
docker compose up -d web
```

## 11. 生产环境启动差异

生产环境至少修改：

```dotenv
ENVIRONMENT=production
DEBUG=false
COOKIE_SECURE=true
EMBEDDING_MODEL=Pro/BAAI/bge-m3
CORS_ORIGINS=https://你的正式域名
JWT_SECRET_KEY=全新随机强密钥
POSTGRES_PASSWORD=生产数据库强密码
```

生产环境还必须：

1. 使用 HTTPS 反向代理；
2. 不直接把 PostgreSQL、Redis 和 Qdrant 暴露到公网；
3. 限制服务器和 Docker 管理权限；
4. 定期备份并实际演练恢复；
5. 配置日志轮换、磁盘和成本告警；
6. 先用正式语料校准 `RETRIEVAL_MIN_SCORE`；
7. 验证供应商实际可用的模型 ID 和价格。

不能在普通 HTTP 下设置 `COOKIE_SECURE=true` 后再判断登录功能异常；Secure Cookie 只会通过 HTTPS 发送。

## 12. 最短操作清单

### 第一次启动

```powershell
Set-Location D:\Pythonspace\pythonProject\kb-qa-system
docker info
Test-Path .env
docker compose config --quiet
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:8080/api/health/ready
docker compose exec api python -m app.cli create-admin --username admin
```

### 日常再次启动

```powershell
Set-Location D:\Pythonspace\pythonProject\kb-qa-system
docker compose up -d
docker compose ps
Invoke-RestMethod http://localhost:8080/api/health/ready
```

### 代码更新后启动

```powershell
Set-Location D:\Pythonspace\pythonProject\kb-qa-system
docker compose up --build -d
docker compose ps
docker compose logs --tail 100 api worker web
```

### 安全停止并保留数据

```powershell
docker compose down
```
