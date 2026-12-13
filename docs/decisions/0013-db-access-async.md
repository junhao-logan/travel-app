# ADR-0013：数据库访问方式：同步还是异步（及 PostgreSQL 驱动）
- 状态：已采纳
- 日期：2026-12-13
- 背景：ADR-0003 遗留问题。架构已定用 SQLAlchemy 2.0 访问 PostgreSQL，但没定 API 和 worker 是用同步（`Session`，一个请求在等数据库时，所在线程就停在那里）还是异步（`AsyncSession` + `async def`，等数据库时同一个线程先去处理别的请求）。这决定了所有 repository、service、接口函数的写法，越晚改越贵，所以在第一个碰数据库的接口（`GET /health`）定下来。还要选对应的 PostgreSQL 驱动（Python 和数据库之间负责"说协议"的库）。
- 选项：
  - A：同步 SQLAlchemy + psycopg 3：接口写成普通 `def`，FastAPI 把它放进线程池运行（默认最多约 40 个线程同时处理）。Celery worker 本来就是同步的，可以直接复用同一套 repository。boto3（对象存储，ADR-0005）也是同步库。FastAPI 官方全栈模板就是这种写法 / 同时处理的请求数受线程数限制；每个线程占一些内存
  - B：异步 SQLAlchemy + asyncpg 或 psycopg 3 异步模式：接口写成 `async def`，一个线程可以同时"挂着"成百上千个在等数据库的请求 / 所有代码都要 `await`，一处忘写或误用同步库会卡住整个进程；Celery 不支持 async，worker 要么另写一套同步代码，要么每个任务里 `asyncio.run()`；boto3 要放线程池或换非主流的 aioboto3；测试和调试更复杂
- 决定：B（异步 SQLAlchemy），驱动用 psycopg 3 的异步模式。Logan 于 2026-12-13 确定（Claude 原建议为 A 同步）。
- 理由：
  1. Logan："永远为以后做打算，万一规模大了呢"。异步让单个进程能同时挂住更多在等数据库、Redis 的请求，以后流量变大或加实时功能（v3 通知）时不用重写数据访问层。
  2. 异步 SQLAlchemy + FastAPI `async def` 也是广泛使用的写法，文档充足（选型原则 1）。
  3. 驱动选 psycopg 3（而不是 asyncpg）：同一个驱动同时支持异步（API）和同步（以后 worker 需要时），连接串都是 `postgresql+psycopg://`，只装一个驱动。这一项是 Claude 的建议，属于实现细节。
- 代价：
  1. 所有 repository、service、接口函数都写成 `async def`，每次数据库调用都要 `await`；在异步函数里误用同步库会卡住整个进程，审查时要专门检查。
  2. Celery worker 不支持异步：worker 访问数据库的写法（任务里 `asyncio.run()` 复用异步代码，或单独的同步 session）在 M2 第一个需要数据库的任务里定。
  3. boto3（ADR-0005）是同步库：在异步代码里统一经 `core/storage.py` 放进线程池调用（FastAPI 的 `run_in_threadpool`），业务代码不直接调 boto3。
  4. 接口测试仍可用同步的 TestClient；以后直接测试异步 repository / service 时，用 FastAPI 已带的 anyio pytest 插件（`@pytest.mark.anyio`），不另加依赖。
  5. 注意：规模变大主要靠多开进程 / 服务器解决，异步提高的是单进程能同时等待的请求数，两者配合使用。
- 以后什么情况下重新评估：异步带来的 bug（漏写 await、阻塞事件循环）频繁出现，或 worker 与 API 两套写法维护成本明显过高时。
- 要换的话需要改哪些地方：改回同步需要改 `core/db.py`（engine / session 工厂）、`core/deps.py`（session 依赖）、所有 repository、service、接口函数去掉 `async` / `await`、测试 fixture；驱动不用换。
- 核实记录（2026-12-13）：SQLAlchemy 2.1.10（https://pypi.org/project/SQLAlchemy/）；psycopg 3.3.10（https://pypi.org/project/psycopg/）；asyncpg 0.32.0（https://pypi.org/project/asyncpg/）；FastAPI 官方全栈模板使用同步 `Session` + `psycopg[binary]`（https://github.com/fastapi/full-stack-fastapi-template/blob/master/backend/app/core/db.py）。
