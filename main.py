"""
FranchisIA Geo — Python AI Service
FastAPI application that calls Anthropic Claude to generate:
  - ELM  : Étude de Marché Local        (30 min)
  - EGM  : Étude Géo-Marketing nationale (3–4 h)
  - Diagnostic : Quick location check   (2–3 min)
"""

import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Security, status
from fastapi.security.api_key import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from routers import elm, egm, diagnostic

INTERNAL_KEY = os.getenv("INTERNAL_KEY", "")
api_key_header = APIKeyHeader(name="X-Internal-Key", auto_error=False)

app = FastAPI(
    title="FranchisIA Geo — AI Service",
    version="1.0.0",
    docs_url="/docs" if os.getenv("LOG_LEVEL") == "debug" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5000"],
    allow_methods=["POST"],
    allow_headers=["*"],
)


async def verify_internal_key(key: str = Security(api_key_header)):
    if INTERNAL_KEY and key != INTERNAL_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal service key",
        )
    return key


app.include_router(elm.router, prefix="/generate", dependencies=[Security(verify_internal_key)])
app.include_router(egm.router, prefix="/generate", dependencies=[Security(verify_internal_key)])
app.include_router(diagnostic.router, prefix="/generate", dependencies=[Security(verify_internal_key)])


@app.get("/health")
async def health():
    return {"status": "ok", "service": "franchisia-ai"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", 8000)),
        log_level=os.getenv("LOG_LEVEL", "info"),
        reload=os.getenv("LOG_LEVEL") == "debug",
    )