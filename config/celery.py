from celery import Celery

app = Celery("worker", include=[])

app.config_from_object("config.celery_settings")
