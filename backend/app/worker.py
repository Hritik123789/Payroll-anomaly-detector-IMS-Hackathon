from celery import Celery

from .config import BROKER
from .runs import run_job

celery = Celery("payguard", broker=BROKER or "redis://127.0.0.1:6379/0")
celery.conf.update(
    task_ignore_result=True,
    task_time_limit=480,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)


@celery.task(name="payguard.analyze")
def analyze(run_id: str):
    run_job(run_id)
