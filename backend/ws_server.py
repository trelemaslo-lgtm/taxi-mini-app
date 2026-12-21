"""Legacy entry point. Run the same authenticated ASGI chat server."""
import os
import runpy
from pathlib import Path

if __name__ == "__main__":
    import uvicorn
    server=Path(__file__).resolve().parents[1]/"ws-server"/"app.py"
    if not server.is_file():
        raise SystemExit("Deploy ws-server/app.py as the authenticated WebSocket service.")
    uvicorn.run(runpy.run_path(str(server))["app"],host="0.0.0.0",port=int(os.environ.get("PORT","10000")),ws_max_size=16384)
