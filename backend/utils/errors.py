"""One error type, one JSON shape: {status:'error', code, message}."""
from flask import jsonify
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge


class ApiError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def invalid_file(msg="Only PDF files are accepted."):
    return ApiError("INVALID_FILE", msg, 400)


def missing_field(name):
    return ApiError("MISSING_FIELD", f"'{name}' is required.", 400)


def unauthenticated(msg="Sign in to continue."):
    return ApiError("UNAUTHENTICATED", msg, 401)


def forbidden(msg="This wallet is not authorised to issue certificates."):
    return ApiError("FORBIDDEN", msg, 403)


def not_found(msg="Not found."):
    return ApiError("NOT_FOUND", msg, 404)


def already_issued(msg="A certificate for this exact file already exists on the registry."):
    return ApiError("ALREADY_ISSUED", msg, 409)


def ipfs_failure(msg="Could not store the file on IPFS. Try again in a moment."):
    return ApiError("IPFS_FAILURE", msg, 502)


def chain_failure(msg="The blockchain transaction failed. Nothing was recorded."):
    return ApiError("CHAIN_FAILURE", msg, 502)


def _body(code, message):
    return {"status": "error", "code": code, "message": message}


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def _api(e):
        return jsonify(_body(e.code, e.message)), e.http_status

    @app.errorhandler(RequestEntityTooLarge)
    def _too_large(_):
        mb = app.config["CERTICHAIN"].max_upload_mb
        return jsonify(_body("FILE_TOO_LARGE", f"File is larger than {mb} MB.")), 413

    @app.errorhandler(429)
    def _limited(_):
        return jsonify(_body("RATE_LIMITED", "Too many requests. Wait a minute and try again.")), 429

    @app.errorhandler(HTTPException)
    def _http(e):
        code = "NOT_FOUND" if e.code == 404 else "BAD_REQUEST"
        return jsonify(_body(code, e.description or e.name)), e.code

    @app.errorhandler(Exception)
    def _unexpected(e):
        app.logger.exception("Unhandled error")
        return jsonify(_body("SERVER_ERROR", "Something went wrong on our side.")), 500
