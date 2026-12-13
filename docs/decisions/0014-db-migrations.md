# ADR-0014：数据库迁移工具与执行方式：Alembic，部署前单独执行
- 状态：待定
- 日期：2026-12-13
- 背景：数据库表结构会一直变（M1 加 users 表，M2 加 photos 表，以后加字段、加索引）。线上数据库里有真实数据，不能删了重建，所以每次改表结构都要写成一个"迁移"（一段按顺序执行、可追溯的升级脚本），并记录数据库当前升到了哪一步。要定两件事：用什么工具写迁移；迁移在什么时候、由谁执行。`docs/architecture.md` 技术栈里已写 Alembic，但还没有 ADR，也没定执行方式。
- 选项（工具）：
  - A：Alembic：SQLAlchemy 作者写的官方迁移工具，Python 写迁移脚本，能对比 ORM 模型和数据库自动生成迁移草稿（autogenerate），支持异步 engine / 和我们的 ORM 天然配合，FastAPI 官方全栈模板在用；自动生成的草稿要人工检查（比如改名会被识别成"删列 + 加列"）
  - B：语言无关的 SQL 文件工具（dbmate、Atlas、Flyway）：迁移是纯 SQL，换语言也能用 / 要另装一个非 Python 工具；不认识 SQLAlchemy 模型，模型和迁移是否一致要自己保证；Python 生态里用得少
  - C：不用迁移工具，启动时 `create_all` 建表：最简单 / 只能建新表，不能改已有表，上线后无法使用
- 选项（执行方式）：
  - 甲：部署前单独执行一步 `alembic upgrade head`，成功后才启动新版本的 API / worker（本地 compose 用一个跑完就退出的 `migrate` 服务；Render 的 pre-deploy command、AWS ECS 一次性任务都是同一做法）/ 多一个服务或步骤
  - 乙：API 每次启动时自动执行迁移 / 简单；但多开 API 实例时会同时抢着执行迁移，可能冲突；迁移失败会让 API 起不来；API 进程需要改表权限
- 建议（这是 Claude 的建议）：工具选 A（Alembic），执行方式选甲（部署前单独执行）。
- 理由：
  1. 选型原则 1：Alembic 是 SQLAlchemy 项目事实上的标准，我们已经用 SQLAlchemy（ADR-0013），不需要第二套"表结构真相"。
  2. Alembic 支持异步：`env.py` 用官方 async 模板，复用 `core/db.py` 的连接地址和 psycopg 驱动，不额外加同步驱动。
  3. 执行方式甲为规模做准备：API 和 worker 以后会多开（ADR-0007、roadmap M4），只有"一次部署只执行一次迁移"才不会互相冲突；三个托管阶段（VPS、Render、AWS）都直接支持这种做法。
- 决定：（待 Logan 确定）
- 代价：（待定）
- 以后什么情况下重新评估：需要零停机的大表变更（几百万行以上加列 / 建索引）时，评估"扩展-收缩"写法或专门的在线变更工具；不更换 Alembic 本身。
- 要换的话需要改哪些地方：`backend/alembic.ini`、`backend/migrations/`、`compose.yaml` 的 `migrate` 服务、`backend/Dockerfile`（复制迁移文件）、部署步骤。
- 核实记录（2026-12-13）：Alembic 最新版 1.20.1，依赖 SQLAlchemy>=2.0、Mako（https://pypi.org/project/alembic/）。
