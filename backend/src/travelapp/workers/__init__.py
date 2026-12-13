"""Celery tasks (ADR-0003). Business code enqueues work through thin functions
here and never imports the Celery API directly."""
