"""Single-user, loopback-only AMIN application. No remote judge in this process."""
import os
os.environ.update(LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
                  LANGCHAIN_TRACING="false", LANGSMITH_TRACING_V2="false")
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from api_v8 import make_app

ROOT = Path(__file__).resolve().parent


def build(predict, db):
    app = make_app(predict, db, transport=None, preview_only=True)
    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = request.headers.get("host","")
        origin = request.headers.get("origin")
        if (not re.fullmatch(r"(?:localhost|127\.0\.0\.1)(?::[0-9]{1,5})?",host)
                or (origin and origin!="http://"+host)
                or request.headers.get("sec-fetch-site","") not in ("","same-origin","none")
                or (request.method not in ("GET","HEAD") and request.headers.get("x-amin")!="local")):
            return JSONResponse({"detail":"local_only"},403)
        response = await call_next(request)
        response.headers.update({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
            "Referrer-Policy":"no-referrer","Content-Security-Policy":
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"})
        return response

    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail":"invalid"},422)

    @app.get("/")
    def home():
        return FileResponse(ROOT / "site/index.html")

    app.mount("/site",StaticFiles(directory=ROOT / "site"),name="site")
    return app


def create_app():
    from mac_model import load_mac
    executor = ThreadPoolExecutor(max_workers=1)
    predict = executor.submit(load_mac).result()
    def local_predict(x):
        return executor.submit(predict, x).result()
    return build(local_predict, ROOT / "local_workflows.sqlite")
