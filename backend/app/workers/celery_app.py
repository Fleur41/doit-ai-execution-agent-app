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
celery_app.conf.include = ["app.workers.jobs"]
celery_app.conf.beat_schedule = {
    # `expires` drops runs that queued up while the worker was down.
    "watch-schedules": {
        "task": "app.workers.jobs.watch_schedules", "schedule": 60, "options": {"expires": 55},
    },
    "minutes": {
        "task": "app.workers.jobs.write_minutes", "schedule": 10, "options": {"expires": 9},
    },
    "accountability": {
        "task": "app.workers.jobs.accountability", "schedule": 300, "options": {"expires": 290},
    },
}
