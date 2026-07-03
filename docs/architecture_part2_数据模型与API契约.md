# 系统架构设计文档 —— 第二部分：数据模型与 API 契约

> 版本：v1.0
> 关联文档：PRD v1.1、架构文档第一部分（技术选型）
> 说明:本部分由评审方代写，学习者需通读并完成文末"回读自测题"后方可进入开发阶段。

## 1. 数据模型（PostgreSQL）

### 1.1 实体关系总览

```
users ──< documents ──< chunks          （一个用户上传多个文档，一个文档切出多个片段）
users ──< conversations ──< messages    （一个用户有多个会话，一个会话有多条消息）
messages ──< feedback                   （反馈挂在具体某条回答上）
chunks ←──(citations JSON)── messages   （消息通过 JSON 引用片段，非外键，见 1.5 设计说明）
```

`──<` 表示一对多。向量本体存 ChromaDB，PG 的 chunks 表存文本副本与关联关系，两边通过 `vector_id` 对齐。

### 1.2 users —— 用户与角色

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGSERIAL | 主键 | |
| username | VARCHAR(64) | UNIQUE, NOT NULL | 登录名 |
| password_hash | VARCHAR(255) | NOT NULL | bcrypt 哈希，永不存明文 |
| role | VARCHAR(16) | NOT NULL, DEFAULT 'member' | 'admin' / 'member' |
| is_active | BOOLEAN | NOT NULL, DEFAULT true | 软删除标记：停用不删行，保护历史数据的引用完整性 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

### 1.3 documents —— 文档元数据与状态机

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGSERIAL | 主键 | |
| title | VARCHAR(255) | NOT NULL | |
| filename | VARCHAR(255) | NOT NULL | 原始文件名 |
| file_type | VARCHAR(8) | NOT NULL | 'pdf' / 'docx' / 'md' |
| file_path | VARCHAR(512) | NOT NULL | 原始文件在服务器上的存储路径（引用溯源要能回看原文件） |
| file_size | BIGINT | NOT NULL | 字节数，用于上传边界校验的留痕 |
| tags | JSONB | NOT NULL, DEFAULT '[]' | 标签数组 |
| category | VARCHAR(64) | 可空 | 分类 |
| status | VARCHAR(16) | NOT NULL, DEFAULT 'pending' | 状态机：pending → parsing → published / failed |
| error_message | TEXT | 可空 | status='failed' 时的失败原因，给管理员看 |
| chunk_count | INTEGER | NOT NULL, DEFAULT 0 | 解析完成后回填，管理页展示用 |
| uploader_id | BIGINT | NOT NULL, 外键 → users(id) | |
| created_at / updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

**状态机规则**（代码中要用枚举硬约束，不允许任意跳转）：
- pending → parsing：后台任务开始处理时；
- parsing → published：全部片段写入 PG + ChromaDB 成功；
- parsing → failed：任一环节失败，必须写 error_message；
- published → parsing：管理员更新文档内容时（先删旧片段再重解析）。

### 1.4 chunks —— 知识片段（PG 与 ChromaDB 的桥）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGSERIAL | 主键 | |
| document_id | BIGINT | NOT NULL, 外键 → documents(id) **ON DELETE CASCADE** | 文档删除时片段行自动级联删除 |
| chunk_index | INTEGER | NOT NULL | 片段在原文中的顺序号，引用定位用 |
| content | TEXT | NOT NULL | 文本副本。为什么 PG 存一份：引用溯源展示原文时直接查 PG，不依赖向量库反查；也为将来 BM25 混合检索留数据基础 |
| heading_path | VARCHAR(512) | 可空 | 标题路径，如 "部署手册 > 环境配置 > GPU 驱动"，提升引用可读性 |
| token_count | INTEGER | 可空 | 分块时统计，成本核算与调试用 |
| vector_id | VARCHAR(64) | UNIQUE, NOT NULL | 对应 ChromaDB 中该向量的 id（建议用 uuid4） |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

**设计题 ①（文档删除）的完整答案：**
PG 侧用 `ON DELETE CASCADE`，删文档行时片段行自动清掉；**但 ChromaDB 不归 PG 管，级联删不到它**。所以删除必须是应用层的一个事务性流程：
1. 先按 document_id 查出所有 vector_id；
2. 调 ChromaDB 的 delete(ids=[...]) 删向量；
3. 再删 PG 的 documents 行（chunks 级联跟掉）。
顺序刻意设计为"先删向量后删记录"：若第 2 步成功第 3 步失败，最坏结果是 PG 里有孤儿记录但检索不到（无害）；反过来若先删 PG，向量库里会留下检索得到却无法溯源的"幽灵片段"，直接违反 PRD 的引用要求。**跨存储一致性没有免费的事务，只能靠操作顺序把失败后果设计成无害的一侧**——这句话值得写进面试话术。

### 1.5 conversations 与 messages —— 会话与消息

**conversations**

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGSERIAL | 主键 | |
| user_id | BIGINT | NOT NULL, 外键 → users(id) | |
| title | VARCHAR(255) | NOT NULL, DEFAULT '新对话' | 可用首个问题自动命名 |
| created_at / updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | updated_at 用于会话列表按最近活跃排序 |

**messages**

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGSERIAL | 主键 | |
| conversation_id | BIGINT | NOT NULL, 外键 → conversations(id) ON DELETE CASCADE | 删会话连带删消息，用户数据自主删除是合理的物理删除场景 |
| role | VARCHAR(16) | NOT NULL | 'user' / 'assistant' |
| content | TEXT | NOT NULL | |
| citations | JSONB | 可空 | 仅 assistant 消息有值，结构见下 |
| is_rejected | BOOLEAN | NOT NULL, DEFAULT false | 该回答是否走了强拒识兜底（拒识率指标的埋点来源） |
| latency_ms | INTEGER | 可空 | 首 token 延迟埋点，P50/P95 指标的数据来源 |
| token_usage | JSONB | 可空 | {prompt_tokens, completion_tokens}，成本监控的数据来源 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

**citations 的 JSON 结构**（设计题 ② 的答案——为什么用 JSON 列而不是关联表）：

```json
[
  {
    "chunk_id": 123,
    "document_id": 45,
    "document_title": "CI/CD 部署手册",
    "heading_path": "流水线配置 > 触发规则",
    "snippet": "片段前 200 字的快照…",
    "score": 0.83
  }
]
```

选 JSONB 而非 message_citations 关联表的理由：引用只在"展示这条消息"时整体读出，不存在"按片段反查所有引用它的消息"的查询需求（如果未来有，PG 的 JSONB 也支持 GIN 索引查询，留了后路）；存 document_title 和 snippet 快照而非只存 id，是为了**即使源文档后来被删，历史消息的引用展示也不会变成空指针**——快照换一致性，这是反范式设计的典型正当理由。

**设计题 ③（用户删除）的答案：** users 用 is_active 软删除，所以 conversations 的 user_id 永远指向有效行，历史数据完整保留；被停用用户无法登录，数据自然冻结。

### 1.6 feedback —— 答案反馈

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGSERIAL | 主键 | |
| message_id | BIGINT | NOT NULL, 外键 → messages(id) ON DELETE CASCADE | 挂在具体回答上，不是会话上：用户评价的是"这条答案" |
| user_id | BIGINT | NOT NULL, 外键 → users(id) | |
| rating | VARCHAR(16) | NOT NULL | 'helpful' / 'wrong' |
| comment | TEXT | 可空 | 可选的文字补充 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |
| | | UNIQUE(message_id, user_id) | 同一用户对同一条回答只能有一个反馈（重复点按更新处理） |

## 2. API 契约

约定：全部前缀 `/api`；除 login 外均需请求头 `Authorization: Bearer <JWT>`；权限列指最低要求角色；错误响应统一结构 `{"code": 40x, "message": "人话描述"}`。

### 2.1 auth 组

| 方法 | 路径 | 职责 | 权限 |
|---|---|---|---|
| POST | /api/auth/login | 用户名密码换 JWT | 公开 |
| GET | /api/auth/me | 当前登录者信息 | 已登录 |

### 2.2 users 组（管理员）

| 方法 | 路径 | 职责 | 权限 |
|---|---|---|---|
| POST | /api/users | 创建用户（MVP 不开放自注册，由管理员建号，符合内部系统惯例） | admin |
| GET | /api/users | 用户列表 | admin |
| PATCH | /api/users/{id} | 改角色 / 停用启用（is_active） | admin |

### 2.3 documents 组

| 方法 | 路径 | 职责 | 权限 |
|---|---|---|---|
| POST | /api/documents | 上传文件（multipart）+ 元数据；同步落盘建记录（status=pending），异步触发解析，**立即返回** document id | admin |
| GET | /api/documents | 文档列表，支持按 status / tag / 关键词过滤，分页 | 已登录 |
| GET | /api/documents/{id} | 文档详情（含 status、error_message、chunk_count）——**前端轮询此接口感知解析进度** | 已登录 |
| PATCH | /api/documents/{id} | 编辑元数据（标题/标签/分类） | admin |
| DELETE | /api/documents/{id} | 删除文档（执行 1.4 描述的先删向量后删记录流程） | admin |

**思考题（解析进度感知）的答案与权衡：** MVP 用轮询——前端上传后每 3 秒 GET 详情接口看 status。缺点：有最多一个轮询间隔的感知延迟，且大量文档同时解析时产生无效请求。为什么仍选它：实现成本几乎为零、无状态、天然兼容断线重连；WebSocket/SSE 推送方案的连接管理复杂度对 MVP 不划算，列入 P1。**"先用最笨但正确的方案，把聪明留给瓶颈"是工程判断力的体现。**

### 2.4 chat 组

| 方法 | 路径 | 职责 | 权限 |
|---|---|---|---|
| POST | /api/conversations | 新建会话 | 已登录 |
| GET | /api/conversations | 我的会话列表（按 updated_at 倒序，分页） | 已登录 |
| GET | /api/conversations/{id}/messages | 会话历史消息 | 已登录（仅本人的会话，代码里必须校验归属！） |
| POST | /api/conversations/{id}/messages | **发问并获取回答（SSE 流式）** | 已登录（仅本人会话） |
| DELETE | /api/conversations/{id} | 删除会话 | 已登录（仅本人会话） |

**SSE 接口与普通 JSON 接口的区别（思考题答案）：**
- 请求侧无区别（仍是 POST + JSON body：`{"question": "..."}`）；
- 响应侧：Content-Type 为 `text/event-stream`，连接保持打开，服务端分多次推送事件后关闭。事件设计：

```
event: meta        → data: {"message_id": 789, "citations": [...]}   ← 先推引用
event: token       → data: {"text": "CI/CD 流水线"}                   ← 逐段推正文
event: token       → data: {"text": "的配置步骤如下…"}
event: done        → data: {"latency_ms": 1240, "usage": {...}}       ← 收尾推统计
event: error       → data: {"message": "..."}                         ← 任何环节失败
```

先推 citations 再推正文是刻意的：检索完成即知引用，让前端先渲染来源卡片，正文流式填充——体感延迟进一步降低。

### 2.5 feedback 组

| 方法 | 路径 | 职责 | 权限 |
|---|---|---|---|
| PUT | /api/messages/{id}/feedback | 提交/更新对某条回答的反馈（PUT 幂等语义正好匹配"重复点按=更新"） | 已登录 |

## 3. 回读自测题（看完文档后自查，答不上来就回去重读对应小节）

1. 为什么删除文档必须"先删 ChromaDB 向量、后删 PG 记录"，反过来会发生什么？（1.4）
2. citations 里为什么要存 document_title 快照，而不是只存 document_id 用的时候再查？（1.5）
3. messages 表里的 latency_ms 和 is_rejected 分别服务于 PRD 第 6 节的哪个指标？（1.5 + PRD）
4. `GET /api/conversations/{id}/messages` 如果不校验会话归属，会产生什么安全漏洞？（这个漏洞有个名字：水平越权 / IDOR，去查一下）
5. 为什么反馈接口用 PUT 而不是 POST？
1，先删评估记录会导致chromadb的向量无法删掉成为幽灵向量，先删chromadb最多是剩一条PG记录检索不到无影响。
2，以防在修改或删除后成，找不到原本数据是什么。引用快照保证了历史消息的展示不依赖源数据还活着——源文档删了，历史回答里的引用卡片依然完整可读。这种"用冗余换一致性"的手法叫反范式设计
3，一个是用户体验一个是知识沉淀指标。latency_ms 服务的是非功能需求里的 P50 < 2s / P95 < 5s（上线后要真的用这个字段算分位数来验收），is_rejected 服务的是第 6 节"拒识率 < 20%"。指标必须能说出字段级的数据来源
4，会造成水平越权，每个用户都能通过遍历来取得其他用户的历史消息。
5，反馈会不断更新所以用put，而post一般用于创建操作