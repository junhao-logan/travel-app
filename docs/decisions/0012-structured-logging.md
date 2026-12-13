# ADR-0012：结构化日志库
- 状态：已采纳
- 日期：2026-12-13
- 背景：`docs/architecture.md` 第 7 节已定"日志：结构化 JSON，每个请求带 request_id"。M0 后端骨架要实现它。API（FastAPI / uvicorn）和 worker（Celery）都要输出同一种格式；第三方库（uvicorn、Celery、以后的 SQLAlchemy）用 Python 自带的 `logging` 打日志，也要变成同样的 JSON。
- 选项：
  - A：structlog：专门做结构化日志的库。日志以"事件 + 键值对"写出（`log.info("upload_started", photo_id=...)`）；自带 contextvars 支持，request_id 绑定一次，之后这个请求里的所有日志自动带上；可以接管标准库 logging，让第三方库的日志也输出同样的 JSON；开发环境可换成易读的彩色输出 / 多一个依赖，有一些自己的概念（processor 链）要学
  - B：标准库 logging + python-json-logger：继续用 Python 自带的 logging，只把输出格式换成 JSON / request_id 要自己写 Filter 从 contextvars 读出来塞进每条日志；附加字段要用 `extra={...}` 传，写法啰嗦；开发环境的易读格式要另写
  - C：只用标准库 logging，自己写一个 JSON Formatter：零依赖 / 所有功能（contextvars、异常格式化、易读模式）都要自己写和维护
- 决定：A（structlog），Logan 于 2026-12-13 确认（Claude 建议的选项）
- 理由：
  1. 架构要求的两件事（JSON、每条日志带 request_id）是它的内建功能，自己要写的代码最少。
  2. Python 结构化日志最常用的专门库之一，文档完善，持续维护。
  3. 能接管标准库 logging，uvicorn、Celery 的日志和我们自己的日志格式一致。
- 代价：多一个依赖；新人要了解 processor 链（集中在 `core/logging.py` 一个文件里并写注释）。
- 以后什么情况下重新评估：structlog 停止维护，或改用 OpenTelemetry 日志管道时。
- 要换的话需要改哪些地方：只改 `core/logging.py`；业务代码只通过 `travelapp.core.logging.get_logger()` 拿 logger，不直接 import structlog。
- 核实记录（2026-12-13，PyPI）：structlog 26.1.0（2026-06-06，https://pypi.org/project/structlog/）；python-json-logger 4.2.0（2026-08-15，https://pypi.org/project/python-json-logger/）。
