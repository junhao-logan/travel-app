# ADR-0011：Python 依赖管理工具
- 状态：已采纳
- 日期：2026-12-13
- 背景：M0 后端骨架是第一份 Python 代码，需要决定怎么声明依赖、怎么锁定精确版本（`docs/security-checklist.md`："依赖版本锁定"），以及在本地、Docker 镜像和 CI 里怎么安装。三处必须装出完全相同的版本。
- 选项：
  - A：uv：一个工具完成建虚拟环境、安装、锁定（`uv.lock`，带哈希）、指定 Python 版本；依赖写在标准 `pyproject.toml`（PEP 621）；安装速度比 pip 快一个数量级；2026 年新项目最常用的选择 / 仍是 0.x 版本；由一家公司（Astral）主导开发；锁文件格式是 uv 专有的
  - B：pip + pip-tools：Python 自带的 pip，加 pip-compile 生成带哈希的 `requirements.txt`；最老牌、人人都会 / 两个工具配合，虚拟环境和 Python 版本要另外管理；慢
  - C：Poetry：一体化工具，2018 年起流行，生态成熟（2.x） / 比 uv 慢；早期使用非标准的配置格式，2.0 起才支持标准 `[project]` 表；新项目使用率被 uv 超过
- 决定：A（uv），Logan 于 2026-12-13 确认（Claude 建议的选项）
- 理由：
  1. 按选型原则，2026 年新 Python 项目最主流的是 uv；它免费、开源（MIT/Apache-2.0）。
  2. 一个工具管完虚拟环境、Python 版本、锁定和安装，Dockerfile 和 CI 都更短。
  3. 依赖写在标准 `pyproject.toml` 里，不绑定 uv：以后要换，只需重新生成锁文件（`uv export` 可以导出 `requirements.txt` 给 pip 用）。
- 代价：0.x 版本，命令偶有变化，所以 Dockerfile 和 CI 固定 uv 的版本号；锁文件只有 uv 能直接读。
- 同时记录的依赖清单（由已采纳的决定覆盖，不另立 ADR）：fastapi（架构已定）、uvicorn（FastAPI 官方文档推荐的 ASGI 服务器）、pydantic-settings（architecture.md 第 7 节）、celery[redis]（ADR-0003）；开发依赖 pytest、ruff、mypy（架构已定）、httpx（FastAPI `TestClient` 需要）。日志库见 ADR-0012。
- 以后什么情况下重新评估：uv 停止维护、改为收费，或团队的托管平台 / CI 不支持时。
- 要换的话需要改哪些地方：`backend/uv.lock`、`backend/Dockerfile` 的安装步骤、CI 的安装步骤、`CLAUDE.md` 常用命令；`pyproject.toml` 的依赖列表不用改。
- 核实记录（2026-12-13，PyPI）：uv 0.13.15（2026-12-12，https://pypi.org/project/uv/）；Poetry 2.5.3（2026-12-08）；pip-tools 7.7.0（2026-11-16）；pip 26.3.1（2026-12-10）。使用趋势参考：https://dev.to/moksh/why-uv-became-the-go-to-python-package-manager-in-2026-2kag 、https://aleyan.com/blog/2026-why-arent-we-uv-yet/ （行业文章，不是官方统计）。
