"""Structured JSON logging and secret-redaction helpers."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import re

_SECRET_PATTERNS = [
    (re.compile(r"(AIza[0-9A-Za-z_-]{20,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{10,}"), r"\1[REDACTED_TOKEN]"),
    (
        re.compile(r"(?i)(api[_-]?key|password|secret|token|authorization|cookie)\s*[:=]\s*['\"]?([^\s,;'\"]+)"),
        r"\1=[REDACTED]",
    ),
]


def redact_secrets(text: str) -> str:
    """Scrub potential credentials or bearer tokens from any log string."""
    result = text
    for pattern, repl in _SECRET_PATTERNS:
        result = pattern.sub(repl, result)
    return result


class SecretRedactionFilter(logging.Filter):
    """Ensure formatted log messages never expose raw secrets or tokens."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(arg) if isinstance(arg, str) else arg for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Emit structured JSON log entries compatible with production log collectors."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        for attr in ("request_id", "method", "path", "status_code", "latency_ms", "event"):
            value = getattr(record, attr, None)
            if value is not None:
                payload[attr] = value
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level_name: str = "INFO", structured: bool = True) -> None:
    """Configure root and application loggers once without duplicating handlers."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    app_logger = logging.getLogger("ai_learning_studio")
    app_logger.setLevel(level)
    app_logger.propagate = False

    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(SecretRedactionFilter())
        if structured:
            handler.setFormatter(StructuredJsonFormatter())
        else:
            handler.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
            )
        app_logger.addHandler(handler)
    else:
        for h in app_logger.handlers:
            if not any(isinstance(f, SecretRedactionFilter) for f in h.filters):
                h.addFilter(SecretRedactionFilter())
