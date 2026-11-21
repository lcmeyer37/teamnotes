"""Tiny request-body validator: explicit, dependency-free, and returns every error at once."""
import re

from flask import request

from .errors import APIError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Field:
    def __init__(self, type_, required=True, min_len=None, max_len=None, pattern=None, msg=None):
        self.type, self.required = type_, required
        self.min_len, self.max_len, self.pattern, self.msg = min_len, max_len, pattern, msg


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise APIError(400, "bad_request", "Request body must be a JSON object.")
    return data


def validate(data, schema, partial=False):
    """`partial=True` is PATCH semantics: absent fields are left alone.
    Otherwise (POST/PUT) every required field must be present."""
    errors, out = {}, {}
    unknown = set(data) - set(schema)
    for k in unknown:
        errors[k] = "unknown field"
    for name, f in schema.items():
        if name not in data:
            if f.required and not partial:
                errors[name] = "is required"
            continue
        v = data[name]
        if f.type is int and isinstance(v, bool) or not isinstance(v, f.type):
            errors[name] = f"must be of type {f.type.__name__}"
            continue
        if isinstance(v, str):
            v = v.strip() if name not in ("content", "password") else v
            if f.min_len is not None and len(v) < f.min_len:
                errors[name] = f"must be at least {f.min_len} characters"
                continue
            if f.max_len is not None and len(v) > f.max_len:
                errors[name] = f"must be at most {f.max_len} characters"
                continue
            if f.pattern is not None and not f.pattern.match(v):
                errors[name] = f.msg or "has an invalid format"
                continue
        out[name] = v
    if errors:
        raise APIError(422, "validation_error", "Request body failed validation.", errors)
    return out


def pagination(max_limit):
    def _int(name, default):
        raw = request.args.get(name, default)
        try:
            return int(raw)
        except (TypeError, ValueError):
            raise APIError(422, "validation_error", f"Query parameter '{name}' must be an integer.")

    limit, offset = _int("limit", 50), _int("offset", 0)
    if not 1 <= limit <= max_limit or offset < 0:
        raise APIError(422, "validation_error", f"limit must be 1..{max_limit} and offset >= 0.")
    return limit, offset
