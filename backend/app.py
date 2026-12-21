"""Flask app factory. Also serves the frontend so one command runs the whole project."""
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, send_from_directory
from flask_cors import CORS

from config import load_config
from extensions import limiter
from routes import auth, issue, verify, portal
from services.chain import ChainService
from services.db import Database
from services.ipfs import IPFSService
from utils.errors import register_error_handlers

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

CSP = (
    "default-src 'self'; "
    "style-src 'self' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; "
    "img-src 'self' data:; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def create_app(cfg=None, chain=None, ipfs=None, db=None):
    cfg = cfg or load_config()
    app = Flask(__name__, static_folder=str(FRONTEND), static_url_path="")
    app.config["CERTICHAIN"] = cfg
    app.config["MAX_CONTENT_LENGTH"] = cfg.max_upload_bytes

    CORS(app, resources={r"/api/*": {"origins": cfg.frontend_origin}})
    app.config["RATELIMIT_ENABLED"] = cfg.rate_limit_enabled
    limiter.init_app(app)

    app.extensions["svc"] = SimpleNamespace(
        cfg=cfg,
        chain=chain or ChainService(cfg),
        ipfs=ipfs or IPFSService(cfg),
        db=db or Database(cfg.db_path, cfg.key_encryption_secret),
    )

    register_error_handlers(app)

    for bp in (auth.bp, issue.bp, verify.bp, portal.bp):
        app.register_blueprint(bp, url_prefix="/api/v1")

    @app.get("/")
    def index():
        return send_from_directory(FRONTEND, "index.html")

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = CSP
        return resp

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="0.0.0.0", port=5000, debug=False)
