from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path
import os
from mangum import Mangum

app = FastAPI(
    title="ejesse.com — AI Consulting & Master Prompt Library",
    description="Enterprise AI consulting platform merged with the canonical Master Prompt Library (382 verified prompts, live rendering, and Tri-Surface sync).",
    version="2.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# Setup static files and templates
backend_path = Path(__file__).parent
static_path = backend_path / "static"
templates_path = backend_path / "templates"

# Create directories if they don't exist
static_path.mkdir(exist_ok=True)
templates_path.mkdir(exist_ok=True)

# Mount static files
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# Setup templates
templates = Jinja2Templates(directory=str(templates_path))


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Serve the ejesse.com Master Prompt Library & AI Consulting platform."""
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "message": "ejesse.com AI Consulting & Master Prompt Library is running",
        "version": "2.0.0",
        "analytics": "Vercel Web Analytics enabled",
        "speed_insights": "Vercel Speed Insights enabled"
    }


@app.get("/ads.txt")
async def ads_txt():
    """Serve Google AdSense ads.txt snippet if needed"""
    return HTMLResponse("google.com, pub-7390267678780075, DIRECT, f08c47fec0942fa0", media_type="text/plain")


# Include routes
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


# Export handler for Vercel serverless functions
handler = Mangum(app)


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
