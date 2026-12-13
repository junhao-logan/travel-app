from travelapp.core.config import Settings
from travelapp.workers.celery_app import celery_app, create_celery


def test_only_json_is_accepted(settings: Settings) -> None:
    conf = create_celery(settings).conf
    # pickle would let anyone who can write to Redis run code on the worker (ADR-0003).
    assert conf.task_serializer == "json"
    assert conf.result_serializer == "json"
    assert list(conf.accept_content) == ["json"]


def test_uses_utc_and_redis_url(settings: Settings) -> None:
    conf = create_celery(settings).conf
    assert conf.enable_utc is True
    assert conf.timezone == "UTC"
    assert conf.broker_url == settings.redis_url.get_secret_value()


def test_module_exposes_app_for_the_celery_command() -> None:
    assert celery_app.main == "travelapp"
