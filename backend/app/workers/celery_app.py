from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery("doit", broker=settings.redis_url)
celery_app.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    task_time_limit=120,
    timezone="UTC",
    broker_connection_retry_on_startup=True,
)
