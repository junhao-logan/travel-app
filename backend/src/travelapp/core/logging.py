"""Structured logging (ADR-0012: structlog).

- production / test: one JSON object per line, for log search tools.
- development: the same fields, rendered as readable coloured text.
- Our own logs (structlog) and third-party logs (stdlib `logging`, e.g.
  uvicorn and Celery) go through the same processors, so every line has the
  same shape and carries the current request_id.
- Application code gets loggers only from `get_logger()` here and never imports
  structlog directly, so changing the library touches this file only.
"""

import logging
import sys
from typing import IO

import structlog
from structlog.typing import Processor

from travelapp.core.config import Settings


def configure_logging(settings: Settings, stream: IO[str] | None = None) -> None:
    """Route all logging to `stream` (default stdout) in the configured format.

    Safe to call more than once; each call replaces the previous setup.
    """
    # Applied to every record, ours and third-party: request_id and other
    # context bound with structlog.contextvars, level, logger name, UTC time.
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
    ]

    renderer: Processor
    if settings.app_env == "development":
        # plain_traceback: if `rich` is ever installed, structlog would switch to
        # rich tracebacks, which print local variables (passwords, tokens).
        renderer = structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)
    else:
        renderer = structlog.processors.JSONRenderer()
        # Exceptions become structured data inside the JSON line. show_locals
        # must stay False: the default writes every frame's local variables
        # (passwords, tokens, emails) into the log.
        shared.append(
            structlog.processors.ExceptionRenderer(
                structlog.tracebacks.ExceptionDictTransformer(show_locals=False)
            )
        )

    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )

    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, renderer],
        )
    )

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level)

    # uvicorn installs its own handlers; hand its logs to the root handler.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
    # uvicorn's access log records client IPs; our middleware logs requests instead.
    access = logging.getLogger("uvicorn.access")
    access.handlers = []
    access.propagate = False
    access.disabled = True


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """A logger that takes an event name plus key/value fields:

    log = get_logger(__name__)
    log.info("upload_started", photo_id=photo.id)
    """
    logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(name)
    return logger


def bind_request_context(**values: str) -> None:
    """Attach fields (e.g. request_id) to every log line of the current request/task."""
    structlog.contextvars.bind_contextvars(**values)


def clear_request_context() -> None:
    structlog.contextvars.clear_contextvars()
