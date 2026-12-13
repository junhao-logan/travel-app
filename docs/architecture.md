# 架构与技术栈

> 【已定】= 已确认；【建议】= 需要对应 ADR 被采纳后才算数。

## 1. 技术栈
| 层 | 选择 | 状态 |
|---|---|---|
| 后端 | Python 3.12 + FastAPI | 【已定】 |
| 数据库 | PostgreSQL 16 + SQLAlchemy 2.x（异步：`AsyncSession` + psycopg 3 驱动，ADR-0013）+ Alembic | 【已定】 |
| 缓存 / 队列中间件 | Redis（本地开发镜像 Redis 8） | 【已定】 |
| 对象存储 | 本地 SeaweedFS（ADR-0010，替代已停止发布的 MinIO）；线上 Cloudflare R2；统一用 boto3（S3 标准 API）访问（ADR-0005） | 【已定】 |
| 异步任务 | Celery（ADR-0003） | 【已定】 |
| 认证 | 服务端 session（Redis）+ httpOnly cookie（ADR-0004） | 【已定】 |
| 前端 | Next.js + React + TypeScript (strict)，自托管，只负责渲染（ADR-0006） | 【已定】 |
| 前后端类型对齐 | 根据 FastAPI 的 OpenAPI 自动生成 TS client | 【已定】 |
| 开发环境 | WSL + Docker Compose | 【已定】 |
| 事务邮件 | Beta 期 Resend 免费档 → 量大后 AWS SES，统一经 `core/email.py` 发送（ADR-0008） | 【已定】 |
| 部署 | 分阶段：Beta 单台 VPS + Docker Compose + Caddy（反向代理、自动 HTTPS）→ 成长期 Render → 大规模 AWS（ADR-0007）；镜像仓库在 M4 方案中确定 | 【已定】 |
| 依赖管理 | uv：`pyproject.toml` 声明依赖，`uv.lock` 锁定带哈希的精确版本（ADR-0011） | 【已定】 |
| 代码质量 | ruff、mypy (strict)、pytest；ESLint、Prettier；pre-commit | 【已定】 |
| CI | GitHub Actions（lint + 类型检查 + 测试 + 依赖扫描） | 【已定】 |

## 2. 后端分层（必须遵守）
```
api/           → 只负责：解析请求、调用 service、返回响应。不写业务逻辑，不碰数据库。
services/      → 业务逻辑和权限判断。
repositories/  → 唯一可以执行数据库查询的地方。
models/        → SQLAlchemy ORM 模型。
schemas/       → Pydantic 请求/响应模型（不直接返回 ORM 对象）。
core/          → 配置、日志、安全、异常、依赖注入；对象存储封装（storage.py，ADR-0005）、邮件封装（email.py，ADR-0008）。
workers/       → 异步任务。
```

## 3. 核心流程：照片上传
1. 前端请求 `POST /uploads`，带上文件类型和大小。
2. 后端校验（类型白名单、大小上限、登录状态、用户配额），创建 `status=pending` 的照片记录，返回短时效的 **presigned PUT URL**。
3. 前端拿这个 URL 直接把文件传到对象存储（文件不经过后端）。
4. 前端调用 `POST /photos/{id}/complete`。
5. 后端把任务放进队列，worker 负责：
   - 用文件头（magic bytes）校验确实是图片
   - HEIC 转码
   - 清掉 EXIF（尤其是 GPS）
   - 原图尺寸超过上限的缩小；生成缩略图和 WebP
   - 把状态改成 `ready`；失败则改成 `failed`
6. 只有 `ready` 的照片会对外展示。定时任务清理长期处于 `pending` 的记录和残留文件。

## 4. 存储原则
- 数据库只存元数据：对象存储的 key、尺寸、状态、所属用户。不存图片本体。
- bucket 私有，对外访问走 CDN 或带签名的 URL。未处理的原图和私有照片只能用签名 URL 访问，只有公开且 ready 的衍生图可以走公开 CDN（见 ADR-0005 访问控制约定）。
- 数据库备份放在单独的私有 bucket（见 ADR-0007）。
- 对象 key 用随机 UUID，不用用户上传的文件名。

## 5. 安全
见 `docs/security-checklist.md`。

## 6. 上线运营要求
- **备份**：数据库每日自动备份，至少实际演练一次恢复；对象存储开启版本控制或设置删除保护期。
- **监控**：错误追踪（如 Sentry）、可用性监控、关键指标（上传成功率、处理耗时）。
- **成本控制**：单用户存储配额和上传频率限制；云服务费用告警；原图尺寸设上限。
- **内容治理**：举报、管理员下架内容、封禁违规账号。
- **法律页面**：服务条款、隐私政策、版权投诉（DMCA）联系方式。
- **用户数据权利**：删除账号时连带删除所有数据（包括对象存储中的文件）；可以导出自己的数据。
- **邮件**：邮箱验证、找回密码（见 ADR-0008）。

## 7. 统一约定
- 错误响应格式：`{"error": {"code": "PHOTO_NOT_FOUND", "message": "..."}}`
  - 【已定】参数校验失败（422，`VALIDATION_ERROR`）额外带 `details: [{"field": "email", "issue": "..."}]`，不回显用户提交的值（Logan 于 2026-12-13 同意）
  - service 抛 `AppError(code, message, status_code=...)`（`core/errors.py`），不自己构造 HTTP 响应；未预料的异常只返回 `INTERNAL_ERROR`，堆栈只写日志
  - 框架错误统一映射：404 `NOT_FOUND`、405 `METHOD_NOT_ALLOWED`、422 `VALIDATION_ERROR`、500 `INTERNAL_ERROR`
- 分页：cursor 分页（`?cursor=...&limit=20`，limit 上限 50）
- 时间：数据库统一存 UTC（`timestamptz`）
- ID：对外暴露 UUID，不暴露自增 ID
- 日志：结构化 JSON，每个请求带 request_id；用 structlog 实现（ADR-0012），业务代码只通过 `core/logging.py` 的 `get_logger()` 获取 logger
  - production / test 输出 JSON；development 输出同样字段的易读格式
  - request_id：响应头 `X-Request-ID`；请求自带且只含字母数字和 `-`、不超过 64 位时沿用，否则生成 UUID（`core/request_context.py`）
  - 每个请求一行访问日志（method、path、status、duration_ms），不记录查询参数、请求体和 IP；uvicorn 自带的访问日志关闭
- 配置在启动时一次性校验（`core/config.py`）：缺变量或格式错误直接启动失败；`APP_ENV=production` 时如果仍在使用 `.env.example` 的示例密码，拒绝启动
- 生产环境关闭 `/docs`、`/redoc`、`/openapi.json`
- 数据库访问（ADR-0013）：API 全部 `async def`，数据库调用都要 `await`；不在异步函数里调用同步阻塞的库（boto3 等经 `run_in_threadpool`，统一封装在 `core/`）。Celery worker 的数据库写法在 M2 第一个任务里定
- 连接和依赖注入：连接池、Redis 客户端、存储客户端在应用启动时创建（`main.py` 的 lifespan、`core/resources.py`），关闭时释放；接口通过 `core/deps.py` 拿 settings、数据库 session（每个请求一个）、Redis、存储，不用模块级全局变量；测试用 `app.dependency_overrides` 替换
- `GET /health`：无需登录；并行检查数据库、Redis、对象存储，每项超时 3 秒；全部正常 200，否则 503。响应固定为 `{"status": "ok|error", "checks": {"database": "ok|error", ...}}`，503 时也是这个结构（状态报告，不用 `{"error": ...}` 格式，是错误格式的唯一例外）；失败原因只写日志（`health_check_failed`，只记异常类型）；响应头 `Cache-Control: no-store`，防止 CDN 缓存掩盖故障
- 配置：pydantic-settings 从环境变量读取；`.env.example` 列出所有变量
  - 【已定】`DATABASE_URL` 接受 `postgresql://` 和 `postgres://`（很多托管平台给的是后者），由 `core/db.py` 换成 SQLAlchemy 的 `postgresql+psycopg://`
  - 【已定】只列代码实际读取的变量；新功能需要新变量时，在同一个 PR 里加进 `.env.example`，不提前列"以后可能用到"的变量
  - 【已定】变量名用行业标准名、不加前缀（如 `DATABASE_URL`、`REDIS_URL`），托管平台注入时不用改名（M0 目录结构方案中确定，为了满足 ADR-0007"同一镜像在任何平台运行"）
  - 【已定】`.env.example` 里只放本地开发用的占位密码；生产环境的密码和密钥另外生成，只存在服务器上
  - 【已定】配置里品牌名只出现在 `SITE_NAME`；代码其他地方不硬编码品牌名（ADR-0009）

## 8. 目录结构（【已定】，M0 目录结构方案，Logan 于 2026-11-22 确认）
单仓库（monorepo）：前后端在同一个仓库，一个 PR 可以同时改接口和页面。代码中统一使用内部代号 `travelapp`（ADR-0009）。

```
travel-app/
├── backend/               FastAPI + Celery worker / beat：同一份代码、同一个镜像、三种启动命令（API、worker、beat）
│   ├── src/travelapp/     Python 包（src 布局：测试 import 的是安装后的包，和镜像里的代码一致）
│   │   └── api/ services/ repositories/ models/ schemas/ core/ workers/   （分层见第 2 节）
│   ├── tests/
│   └── migrations/        Alembic
├── frontend/              Next.js（ADR-0006）
├── infra/                 生产部署配置：Caddyfile、生产 compose 等（ADR-0007）
├── scripts/               开发脚本，如根据 OpenAPI 生成 TS client
├── docs/
├── compose.yaml           本地开发：一条命令启动全部服务
├── .env.example
└── README.md
```

各部分由 roadmap 中哪一项创建：
| 路径 | 创建于 |
|---|---|
| `backend/`、`frontend/`（占位说明）、`.env.example`、README 启动说明 | M0 目录结构 |
| `compose.yaml`（本地开发：postgres、redis、s3；backend / worker / beat 在后端骨架加入，frontend 在前端骨架加入，Logan 于 2026-12-13 确认）、`scripts/check-compose.sh` | M0 Docker Compose |
| `backend/src/travelapp/` 分层目录、`backend/tests/`、`backend/Dockerfile`、`pyproject.toml` / `uv.lock`；compose 加入 backend、worker、beat | M0 后端骨架 |
| `backend/migrations/` | M0 Alembic 初始化 |
| `frontend/` 内的 Next.js 项目 | M0 前端骨架 |
| `scripts/` 中的生成 TS client 脚本 | M0 生成 TS client 的脚本 |
| `infra/` | M4 部署上线 |

目录在需要它的那一项里才创建，不提前建空目录。
