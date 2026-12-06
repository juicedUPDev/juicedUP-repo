import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from mangum import Mangum

_DEFAULT_CORS_ORIGINS = [
    "https://ejesse.com",
    "https://www.ejesse.com",
    "https://prompts.ejesse.com",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]


def _get_allowed_origins() -> list[str]:
    raw = os.getenv("CORS_ALLOW_ORIGINS", "").strip()
    if not raw:
        return _DEFAULT_CORS_ORIGINS
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#0f6b56"/>'
    '<text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
    'fill="#faf9f6" font-family="system-ui,sans-serif" font-size="34" font-weight="700">e</text>'
    "</svg>"
)

app = FastAPI(
    title="ejesse.com — AI Consulting & Master Prompt Library",
    description="Production AI consulting platform and canonical Master Prompt Library powered by FastAPI",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

backend_path = Path(__file__).parent
static_path = backend_path / "static"
templates_path = backend_path / "templates"

static_path.mkdir(exist_ok=True)
templates_path.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
templates = Jinja2Templates(directory=str(templates_path))


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Serve the main dashboard."""
    return templates.TemplateResponse(request, "index.html")


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Serve an inline SVG favicon to avoid browser 404 errors."""
    return Response(
        content=_FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "message": "ejesse.com AI Consulting & Master Prompt Library is running",
        "version": "2.0.0",
        "analytics": "Vercel Web Analytics enabled",
    }


@app.get("/ads.txt")
async def ads_txt():
    """Serve Google AdSense ads.txt snippet if needed."""
    return HTMLResponse(
        "google.com, pub-7390267678780075, DIRECT, f08c47fec0942fa0",
        media_type="text/plain",
    )


try:
    try:
        from routes.prompts import router as prompts_router
    except ImportError:
        from backend.routes.prompts import router as prompts_router
    app.include_router(prompts_router)
except ImportError as e:
    print(f"Warning: Could not import prompts router: {e}")

try:
    try:
        from routes.consulting import router as consulting_router
    except ImportError:
        from backend.routes.consulting import router as consulting_router
    app.include_router(consulting_router)
except ImportError as e:
    print(f"Warning: Could not import consulting router: {e}")

try:
    try:
        from routes.analytics import router as analytics_router
    except ImportError:
        from backend.routes.analytics import router as analytics_router
    app.include_router(analytics_router)
except ImportError as e:
    print(f"Warning: Could not import analytics router: {e}")

try:
    try:
        from routes.v1 import v1_router
    except ImportError:
        from backend.routes.v1 import v1_router
    app.include_router(v1_router)
except ImportError as e:
    print(f"Warning: Could not import v1 router: {e}")

try:
    try:
        from routes.chat import router as chat_router
    except ImportError:
        from backend.routes.chat import router as chat_router
    app.include_router(chat_router)
except ImportError as e:
    print(f"Warning: Could not import chat router: {e}")


handler = Mangum(app)

if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host=host, port=port)
