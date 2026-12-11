from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import config
from .db import migrate
from .routers import auth, datasource, pipeline, tenant


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs are executed by the worker process (python -m app.worker); the API only queues them.
    migrate()
    yield


app = FastAPI(title="ONE Data Platform API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException):
    # Same error envelope as Elton: {"message": ..., "success": false}
    return JSONResponse({"message": exc.detail, "success": False}, status_code=exc.status_code)


for r in (auth.router, tenant.router, datasource.router, datasource.oauth_router, pipeline.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/health")
def health():
    return {"status": "ok"}
