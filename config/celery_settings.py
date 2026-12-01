from .settings import settings

broker_url = settings.celery.broker_url.get_secret_value()
result_backend = settings.celery.result_backend.get_secret_value()

task_serializer = "json"
result_serializer = "json"
accept_content = ["json"]

timezone = settings.timezone
enable_utc = True

broker_connection_retry_on_startup = True

task_routes = {
    "services.tasks.solve_captcha": {"queue": "captcha"},
    "services.tasks.solve_captcha_image": {"queue": "captcha"},
}

task_track_started = True
result_expires = 3600
