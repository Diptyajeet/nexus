from fastapi import FastAPI

from app.api import auth, conversations, documents, health
from app.core.logging import setup_logging

setup_logging()
app = FastAPI(title="NEXUS API", docs_url="/api/docs", openapi_url="/api/openapi.json")
for module in (health, auth, documents, conversations):
    app.include_router(module.router, prefix="/api")
