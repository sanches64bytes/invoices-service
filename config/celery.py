from celery import Celery

app = Celery("project", include=[])

app.config_from_object("config.celery_settings")
