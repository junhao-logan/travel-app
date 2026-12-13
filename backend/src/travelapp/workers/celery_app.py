"""Celery application (ADR-0003), shared by the worker and beat containers.

celery -A travelapp.workers.celery_app worker
celery -A travelapp.workers.celery_app beat
"""

from typing import Any

from celery import Celery
from celery.signals import setup_logging

from travelapp.core.config import Settings, get_settings
from travelapp.core.logging import configure_logging


def create_celery(settings: Settings) -> Celery:
    app = Celery("travelapp", broker=settings.redis_url.get_secret_value())
    app.conf.update(
        # JSON only: pickle would let anyone who can write to Redis run code here.
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        enable_utc=True,
        timezone="UTC",
        # Keep retrying Redis at startup instead of exiting (e.g. while it boots).
        broker_connection_retry_on_startup=True,
    )
    return app


def _use_app_logging(**_: Any) -> None:
    # Connecting this signal stops Celery from installing its own log handlers,
    # so worker and beat logs use the same JSON format as the API.
    configure_logging(get_settings())


setup_logging.connect(_use_app_logging)


celery_app = create_celery(get_settings())
