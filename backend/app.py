"""Compatibility entrypoint for the AR-IMMS Flask application."""

import os
import pathlib
import sys

if __package__ is None:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.core.application import (
    create_app,
    db,
    event_hub,
    auth_bp,
    api_bp,
)  # noqa: E402

__all__ = ["create_app", "db", "event_hub", "auth_bp", "api_bp"]


def main():
    create_app().run(
        host=os.environ.get("FLASK_HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )


if __name__ == "__main__":
    main()

