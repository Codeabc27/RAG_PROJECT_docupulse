import os

import uvicorn

from docupulse.main import app

__all__ = ["app"]


def main() -> None:
    """Run the DocuPulse API server."""
    is_dev = os.getenv("ENVIRONMENT", "development") == "development"
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("docupulse.main:app", host=host, port=port, reload=is_dev)


if __name__ == "__main__":
    main()
