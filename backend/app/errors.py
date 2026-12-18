from flask import jsonify
from marshmallow import ValidationError
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    def __init__(self, status, code, message, fields=None):
        super().__init__(message)
        self.status, self.code, self.message, self.fields = status, code, message, fields


def NotFound(what="Record"):
    return ApiError(404, "not_found", f"{what} not found")


def Conflict(message):
    return ApiError(409, "conflict", message)


def _payload(code, message, fields=None):
    body = {"error": {"code": code, "message": message}}
    if fields:
        body["error"]["fields"] = fields
    return body


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def _api(e):
        return jsonify(_payload(e.code, e.message, e.fields)), e.status

    @app.errorhandler(ValidationError)
    def _validation(e):
        return jsonify(_payload("validation_error", "Please correct the highlighted fields.", e.messages)), 422

    @app.errorhandler(IntegrityError)
    def _integrity(e):
        from .extensions import db
        db.session.rollback()
        app.logger.warning("Integrity error: %s", e.orig)
        return jsonify(_payload("conflict", "This change conflicts with existing data.")), 409

    @app.errorhandler(HTTPException)
    def _http(e):
        return jsonify(_payload(e.name.lower().replace(" ", "_"), e.description)), e.code

    @app.errorhandler(Exception)
    def _unhandled(e):
        from .extensions import db
        db.session.rollback()
        app.logger.exception("Unhandled error")
        # never leak internals to the client
        return jsonify(_payload("server_error", "Something went wrong on our side. Please try again.")), 500
