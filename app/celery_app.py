from celery import Celery, Task

from app import create_app


flask_app = create_app()


class FlaskTask(Task):
    def __call__(self, *args, **kwargs):
        with flask_app.app_context():
            return self.run(*args, **kwargs)


celery = Celery(flask_app.import_name, task_cls=FlaskTask)
eager = flask_app.config["CELERY_TASK_ALWAYS_EAGER"]
celery.conf.update(
    broker_url=flask_app.config["CELERY_BROKER_URL"],
    result_backend="cache+memory://" if eager else flask_app.config["CELERY_RESULT_BACKEND"],
    task_always_eager=eager,
    task_eager_propagates=True,
    task_track_started=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    imports=("app.processing.tasks", "app.filter.tasks"),
)
