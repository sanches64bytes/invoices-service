from celery import Celery

app = Celery("worker", include=["services.tasks"])

app.config_from_object("config.celery_settings")
