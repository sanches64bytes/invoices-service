from .settings import settings

broker_url = settings.celery.broker_url
result_backend = settings.celery.result_backend

task_serializer = "json"
result_serializer = "json"
accept_content = ["json"]

timezone = settings.timezone
enable_utc = True

broker_connection_retry_on_startup = True

task_track_started = True
result_expires = 3600
