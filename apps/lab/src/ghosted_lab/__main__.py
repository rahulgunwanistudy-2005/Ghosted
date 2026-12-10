"""Run Northwind standalone: python -m ghosted_lab"""

from __future__ import annotations

import uvicorn

from ghosted_lab.app import create_app


def main() -> None:
    uvicorn.run(create_app(), host="0.0.0.0", port=8100, log_level="info")  # noqa: S104


if __name__ == "__main__":
    main()
