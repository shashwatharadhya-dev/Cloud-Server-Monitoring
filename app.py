import os

from flask import Flask

from config import Config
from routes.api import api_bp
from routes.pages import pages_bp
from services.monitor import ServerMonitor


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.config.from_prefixed_env()
    app.extensions["server_monitor"] = ServerMonitor(
        thresholds={
            "cpu": app.config["CPU_ALERT_THRESHOLD"],
            "memory": app.config["MEMORY_ALERT_THRESHOLD"],
            "disk": app.config["DISK_ALERT_THRESHOLD"],
        },
        history_limit=app.config["HISTORY_LIMIT"],
    )
    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)
    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
        threaded=True,
    )
