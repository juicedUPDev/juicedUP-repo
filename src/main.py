"""Main application module delegating to FastAPI backend app."""

import os
import sys
from pathlib import Path

# Ensure repository root and backend package are importable in all runtimes (Vercel, Docker, local)
root_dir = Path(__file__).resolve().parent.parent
backend_dir = root_dir / "backend"
for path in (str(root_dir), str(backend_dir)):
    if path not in sys.path:
        sys.path.insert(0, path)

from backend.app import app  # noqa: E402


def hello_world():
    """Return a hello world message."""
    return "Hello, Maypo!"


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host=host, port=port)
