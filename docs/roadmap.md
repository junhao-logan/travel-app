# 路线图与进度

> 每次会话开始先读"当前位置"。每完成一项就勾选，同时更新"当前位置"和"完成记录"（由 `/wrap-up` 负责）。

## 当前位置
- 阶段：v1
- 里程碑：M0 基建（进行中：ADR 已全部确定；目录结构、`.env.example`、README 启动说明、Docker Compose 基础服务、后端骨架、`GET /health` 已完成）
- 下一步：Alembic 初始化，跑通第一个空迁移（异步 SQLAlchemy，ADR-0013：迁移环境要用异步 engine 或单独的同步连接，在该项方案中定）

---

## v1：照片分享

### M0 基建（不写任何业务功能）
- [x] 确定所有"待定"的 ADR（0003–0009）
- [x] 目录结构、`.env.example`、README 中的启动说明（含内部代号 `travelapp` 与品牌名的区别，ADR-0009）
- [x] Docker Compose：postgres、redis、s3（SeaweedFS，ADR-0010），一条命令启动（backend / worker / beat 随后端骨架、frontend 随前端骨架加入 compose，Logan 于 2026-12-13 确认）
- [x] 后端骨架：分层目录、pydantic-settings、结构化日志、统一错误处理、request_id；backend、worker、beat 加入 `compose.yaml`（uv ADR-0011、structlog ADR-0012；ruff、mypy strict、pytest 已在此项配好）
- [x] `GET /health`：检查数据库、Redis、对象存储的连通性；决定同步 / 异步数据库访问（ADR-0003 遗留；ADR-0013 异步）
  - 同时补（后端骨架扩展性检查，Logan 于 2026-12-13 同意记录）：settings / 数据库 session 的依赖注入入口（`create_app` 传入的 settings 要能被接口拿到，测试可替换）；lifespan 中创建和关闭连接池；`DATABASE_URL` 也接受 `postgres://`，并由代码换成 SQLAlchemy 驱动格式
- [ ] Alembic 初始化，跑通第一个空迁移
- [ ] pre-commit 生效（ruff、mypy strict、pytest 已在后端骨架中配好，Logan 于 2026-12-13 同意）
- [ ] 测试基建：独立测试数据库，每个测试自动回滚
- [ ] GitHub Actions CI：lint、类型检查、测试、依赖扫描
- [ ] GitHub 上 `main` 分支开启保护：必须走 PR，CI 通过才能合并
- [ ] 前端骨架：Next.js + React + TS strict + ESLint/Prettier（ADR-0006），能调用 `/health`，移动端布局基础；frontend 加入 `compose.yaml`
- [ ] 根据 OpenAPI 生成 TS client 的脚本（FastAPI 默认的 operationId 很长，生成前先定命名规则，如 `generate_unique_id_function`）
- [ ] 补全 `CLAUDE.md` 的"常用命令"

**验收**：新机器 clone 后一条命令启动全部服务；CI 是绿的；`/health` 显示所有依赖正常。

### M1 账户（样板模块，写到最工整）
- [ ] users 表 + 迁移
- [ ] 注册、登录、登出、获取当前用户（方案中要定：接口是否统一 `/api/` 前缀、前后端域名拓扑和 CORS，见 ADR-0004）
- [ ] 邮箱验证、找回密码
- [ ] 密码哈希、会话、限流
- [ ] 删除账号（先软删除，再异步清理数据）
- [ ] 前端：注册、登录页面（移动端优先）
- [ ] 完整测试：正常路径 + 错误路径 + 权限

**验收**：之后所有模块都以此为样板，结构、测试风格、错误处理与它一致。

### M2 照片上传
- [ ] photos 表（状态机：pending → processing → ready / failed）
- [ ] presigned URL 上传流程（验证 R2 上 presigned URL 能限制大小和 content-type，ADR-0005）
- [ ] worker：magic bytes 校验、HEIC 转码、清除 EXIF、缩略图和 WebP
- [ ] 失败处理与重试；清理长期 pending 的记录和残留文件（Celery 任务带上 request_id，日志能和上传请求串起来；设置重试次数、超时、`acks_late`）
- [ ] 单用户存储配额、上传频率限制
- [ ] 前端：手机上多选上传，显示进度，失败可以重试

**验收**：带 GPS 的照片处理后没有 EXIF；非图片文件被拒绝；手机上可以一次上传多张。

### M3 相册与浏览
- [ ] albums 表；相册增删改查
- [ ] 公开 / 私有可见性
- [ ] 公开浏览页（时间倒序，cursor 分页，图片懒加载）
- [ ] 照片详情页、用户公开相册页

**验收**：私有相册无论通过什么接口都访问不到（有测试覆盖）。

### M4 部署上线
- [ ] 按 ADR-0007 部署（Beta 期单台 VPS）；确定品牌名（Claude 建议在此之前定）、注册并配置域名（ADR-0009）
- [ ] 线上数据库、对象存储、CDN；图片自定义域名，按 ADR-0005 访问控制约定区分公开 / 私有路径
- [ ] VPS 加固（ADR-0007）：自动安全更新、云防火墙、只开 80/443 和 SSH 密钥登录、postgres/redis 不暴露端口、外部端口扫描验证
- [ ] 线上发信配置（ADR-0008）：Resend 账号、发件域名的 SPF / DKIM / DMARC
- [ ] 运维手册：启动、部署、备份、恢复、换服务器步骤（ADR-0007）；写明 Celery beat 只能运行 1 个实例（多开会让定时任务重复执行），API 和 worker 可以多开
- [ ] CI 通过后自动部署
- [ ] 错误追踪、可用性监控
- [ ] 数据库每日自动备份到 R2 + 演练一次恢复（ADR-0007）；确定 R2 删除保护方案（ADR-0005）
- [ ] 云服务费用告警
- [ ] `/health` 防刷：几秒内的重复请求直接返回上次的检查结果（单飞缓存），避免匿名请求反复访问数据库和按次收费的 R2（安全审查建议，Logan 于 2026-12-13 同意加入 M4）

**验收**：有公开域名可访问；完成一次从备份恢复的演练。

### M5 公开发布准备（完成后才对陌生人开放注册）
- [ ] 举报功能 + 管理员后台（下架内容、封禁账号）
- [ ] 服务条款、隐私政策（列出第三方数据处理方：Cloudflare、Resend、VPS 服务商、错误追踪服务等；写明删除和备份的保留期）、版权投诉页面
- [ ] 数据导出
- [ ] 分享链接预览（Open Graph 标签）
- [ ] 找 5–10 个朋友真实使用一周，收集反馈并修复问题

**验收**：朋友能独立完成"注册 → 上传 → 分享链接"，不需要 Logan 帮忙。

---

## v2：帖子与攻略（v1 全部验收后再细化）
多图帖子、标签、点赞、评论、旅游攻略、按地点搜索（PostGIS）

## v3：社交（v2 完成后再细化）
关注、Feed 流（推模式还是拉模式，写 ADR）、个人主页、通知

---

## 完成记录
| 日期 | 完成内容 | PR | 备注 |
|---|---|---|---|
| 2026-11-22 | 确定 ADR-0003～0009 | [#1](https://github.com/junhao-logan/travel-app/pull/1) | Celery、服务端 session、R2、Next.js、分阶段托管、Resend→SES、代码名 travelapp；品牌名待定（建议 M4 前） |
| 2026-11-22 | 目录结构、`.env.example`、README 启动说明 | [#2](https://github.com/junhao-logan/travel-app/pull/2) | src 布局（`backend/src/travelapp`）；`.env.example` 只列代码读取的变量、标准变量名不加前缀；目标目录树见 architecture.md 第 8 节 |
| 2026-12-13 | Docker Compose：postgres、redis、s3（SeaweedFS） | [#3](https://github.com/junhao-logan/travel-app/pull/3) | MinIO 镜像已下架，ADR-0010 改用 SeaweedFS；backend / worker / beat / frontend 随各自骨架加入 compose；端口只绑 127.0.0.1 |
| 2026-12-13 | 后端骨架：分层目录、配置、JSON 日志、统一错误、request_id；backend / worker / beat 加入 compose | [#4](https://github.com/junhao-logan/travel-app/pull/4) | ADR-0011 uv、ADR-0012 structlog；生产环境用示例密码会拒绝启动；422 错误带 `details`；同步/异步数据库挪到 `/health` |
| 2026-12-13 | `GET /health`：并行检查数据库、Redis、对象存储；lifespan 连接池；依赖注入入口；`DATABASE_URL` 接受 `postgres://` | [#5](https://github.com/junhao-logan/travel-app/pull/5) | ADR-0013：Logan 选异步 SQLAlchemy（Claude 原建议同步），驱动 psycopg 3；worker 的数据库写法留到 M2；503 响应保持状态报告结构 |
