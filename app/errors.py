from flask import jsonify
from werkzeug.exceptions import HTTPException


class APIError(Exception):
    def __init__(self, status, code, message, details=None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


def _body(code, message, details=None):
    err = {"code": code, "message": message}
    if details:
        err["details"] = details
    return {"error": err}


def register_error_handlers(app):
    @app.errorhandler(APIError)
    def _api_error(e):
        return jsonify(_body(e.code, e.message, e.details)), e.status

    @app.errorhandler(HTTPException)
    def _http_error(e):
        code = (e.name or "error").lower().replace(" ", "_")
        return jsonify(_body(code, e.description)), e.code

    @app.errorhandler(Exception)
    def _unhandled(e):
        app.logger.exception("Unhandled error")
        return jsonify(_body("internal_error", "Internal server error.")), 500
