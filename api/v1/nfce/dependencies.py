from celery import Celery

from config.celery import app as celery_app


def get_celery_app() -> Celery:
    return celery_app
