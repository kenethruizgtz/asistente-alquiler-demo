"""Chat de WhatsApp simulado y resultados de la evaluación.

    uv run uvicorn app:app --port 8769
"""

import json
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from agente.inmobiliaria import PISOS, Agente, Conversacion

RAIZ = Path(__file__).resolve().parent
app = FastAPI(title="Asistente de alquiler")
agente = Agente()
CONVERSACIONES: dict[str, Conversacion] = {}


class Mensaje(BaseModel):
    texto: str


@app.get("/api/pisos")
def pisos() -> list[dict]:
    return [{"id": k, **v} for k, v in PISOS.items()]


@app.post("/api/conversacion")
def nueva() -> dict:
    cid = uuid.uuid4().hex[:8]
    CONVERSACIONES[cid] = Conversacion()
    return {"id": cid}


@app.post("/api/conversacion/{cid}/mensaje")
def mensaje(cid: str, m: Mensaje) -> dict:
    conv = CONVERSACIONES.get(cid)
    if conv is None:
        raise HTTPException(404, "Conversación no encontrada")
    try:
        respuesta = agente.responder(conv, m.texto)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"No pude hablar con el modelo: {type(e).__name__}") from e
    return {"respuesta": respuesta, "acciones": conv.acciones, "final": conv.final, "lead": conv.lead}


@app.get("/api/evaluacion")
def evaluacion() -> dict:
    p = RAIZ / "resultados" / "evaluacion.json"
    return json.loads(p.read_text()) if p.exists() else {"pendiente": True}


@app.get("/")
def inicio() -> FileResponse:
    return FileResponse(RAIZ / "static" / "index.html")
