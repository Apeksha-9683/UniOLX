"""Single-origin server for the compiled UI and real API."""
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from backend.app.main import app as api
from backend.app.config import get_settings

DIST = Path(__file__).resolve().parents[2] / "dist"
if not (DIST / "index.html").is_file():
    raise RuntimeError("Frontend build missing. Run npm run build first.")
settings = get_settings()
if settings.dev_mode:
    raise RuntimeError("Production requires DEV_MODE=false")
if len(settings.jwt_secret) < 32 or settings.jwt_secret.startswith(("change-this", "replace-with")):
    raise RuntimeError("Set UNIOLX_JWT_SECRET to a random secret of at least 32 characters")
# API routes retain priority; the hash-based router requires only one HTML entry.
app = api
@app.get("/app", include_in_schema=False)
def frontend():
    return FileResponse(DIST / "index.html")
# Replace the API root handler for this entrypoint only.
for route in app.routes:
    if getattr(route, "path", None) == "/":
        app.routes.remove(route)
        break
app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
