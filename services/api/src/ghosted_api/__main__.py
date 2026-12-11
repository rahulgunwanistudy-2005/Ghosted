"""Run the API (and, by default, the embedded worker): python -m ghosted_api."""

from __future__ import annotations

import uvicorn
from ghosted_engine.config import get_settings


def main() -> None:
    s = get_settings()
    uvicorn.run(
        "ghosted_api.app:create_app", factory=True, host=s.host, port=s.port, proxy_headers=True
    )


if __name__ == "__main__":
    main()
