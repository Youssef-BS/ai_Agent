"""
Shared Ollama client for all AI routers.
Wraps httpx async calls to the Ollama /api/chat endpoint.
"""

import os
import httpx
from fastapi import HTTPException

OLLAMA_HOST  = os.getenv("OLLAMA_HOST",  "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma3:4b")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "600"))  # 10 min default


async def chat(system: str, user: str, max_tokens: int = 4096) -> str:
    """
    Call Ollama /api/chat and return the assistant reply as a plain string.
    Raises HTTP 503 if Ollama is unreachable, 500 on any other error.
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})

    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": {
            "num_predict": max_tokens,
            "temperature": 0.7,
            "top_p": 0.9,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT) as client:
            resp = await client.post(f"{OLLAMA_HOST}/api/chat", json=payload)
            resp.raise_for_status()
            return resp.json()["message"]["content"]
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail=f"Ollama est inaccessible sur {OLLAMA_HOST}. Vérifiez que le service est démarré."
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Le modèle Ollama a dépassé le délai d'attente. Réessayez ou augmentez OLLAMA_TIMEOUT."
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur Ollama : {exc}")