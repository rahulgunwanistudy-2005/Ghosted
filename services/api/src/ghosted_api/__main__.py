"""Run the API (and, by default, the embedded worker): python -m ghosted_api."""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "ghosted_api.app:create_app",
        factory=True,
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        proxy_headers=True,
    )


if __name__ == "__main__":
    main()
