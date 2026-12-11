"""Run Northwind standalone: python -m ghosted_lab"""

from __future__ import annotations

import uvicorn
from ghosted_engine.config import get_settings

from ghosted_lab.app import create_app


def main() -> None:
    s = get_settings()
    uvicorn.run(create_app(s), host=s.lab_host, port=s.lab_port, log_level="info")


if __name__ == "__main__":
    main()
