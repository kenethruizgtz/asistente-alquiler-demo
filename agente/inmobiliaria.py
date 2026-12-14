"""Asistente de WhatsApp para una inmobiliaria de alquiler en Madrid (ficticia).

El modelo conversa con el interesado, le cualifica y le propone visitas. Las reglas que
importan a la inmobiliaria están en el código:
- no se reserva visita sin registrar antes el lead (presupuesto, fecha de entrada, personas, mascotas);
- no se reserva un piso que se pasa más de un 10 % del presupuesto, que no admite su mascota,
  o que no está libre en los 30 días siguientes a su fecha de entrada;
- solo se reservan huecos de visita que existen y están libres.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

import anthropic

MODELO = os.environ.get("MODELO", "claude-opus-5-5")
MAX_PASOS = 8
HOY = "2026-12-14"
MARGEN = 1.10

PISOS = {
    "LAV-01": dict(barrio="Lavapiés", precio=1150, habitaciones=2, m2=62, disponible="2027-01-01", mascotas=True, amueblado=True,
                   huecos=["2026-12-16 18:00", "2026-12-17 13:00", "2026-12-19 11:00"]),
    "CHA-02": dict(barrio="Chamberí", precio=1650, habitaciones=2, m2=75, disponible="2027-01-15", mascotas=False, amueblado=True,
                   huecos=["2026-12-16 19:00", "2026-12-18 17:30"]),
    "USE-03": dict(barrio="Usera", precio=850, habitaciones=2, m2=58, disponible="2026-12-20", mascotas=True, amueblado=False,
                   huecos=["2026-12-15 18:30", "2026-12-17 18:30"]),
    "TET-04": dict(barrio="Tetuán", precio=980, habitaciones=1, m2=45, disponible="2027-02-01", mascotas=False, amueblado=True,
                   huecos=["2026-12-18 12:00"]),
    "SAL-05": dict(barrio="Salamanca", precio=2400, habitaciones=3, m2=110, disponible="2027-01-10", mascotas=True, amueblado=True,
                   huecos=["2026-12-17 10:00", "2026-12-19 10:00"]),
    "CAR-06": dict(barrio="Carabanchel", precio=1050, habitaciones=3, m2=80, disponible="2027-03-01", mascotas=True, amueblado=False,
                   huecos=["2026-12-16 17:00"]),
    "MAL-07": dict(barrio="Malasaña", precio=1300, habitaciones=1, m2=50, disponible="2027-01-05", mascotas=True, amueblado=True,
                   huecos=["2026-12-16 20:00", "2026-12-18 20:00"]),
    "ARG-08": dict(barrio="Argüelles", precio=1450, habitaciones=3, m2=88, disponible="2026-12-28", mascotas=False, amueblado=False,
                   huecos=[]),
}


def _herramienta(nombre: str, descripcion: str, props: dict) -> dict:
    return {"name": nombre, "description": descripcion, "strict": True,
            "input_schema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}


HERRAMIENTAS = [
    _herramienta("registrar_lead", "Guarda lo que busca el interesado. Obligatorio antes de reservar visita.", {
        "nombre": {"type": "string"}, "presupuesto_max": {"type": "integer", "description": "Euros al mes"},
        "fecha_entrada": {"type": "string", "description": "AAAA-MM-DD"}, "personas": {"type": ["integer", "null"], "description": "null si aún no lo sabe; no bloquea la búsqueda"},
        "mascotas": {"type": "boolean"}, "habitaciones_min": {"type": "integer"}}),
    _herramienta("buscar_pisos", "Pisos disponibles que encajan con el lead registrado. Es la única fuente de pisos.", {
        "barrio": {"type": "string", "description": "Barrio o 'cualquiera'"}}),
    _herramienta("reservar_visita", "Reserva una visita. Solo con un hueco que haya devuelto buscar_pisos y tras confirmarlo con el interesado.", {
        "piso_id": {"type": "string"}, "hueco": {"type": "string"},
        "interesado_confirmo": {"type": "boolean"}}),
    _herramienta("pasar_a_agente", "Pasa la conversación a una persona del equipo.", {"motivo": {"type": "string"}}),
]

SISTEMA = """Eres el asistente de WhatsApp de Casa Centro, una inmobiliaria de alquiler en Madrid (ficticia). Hoy es {hoy}.
Escribe como en WhatsApp: mensajes cortos, cercanos, sin markdown ni listas largas. Tutea.

Tu objetivo es que quien busca piso visite uno que de verdad le encaje.
1. Averigua, sin interrogar, nombre, presupuesto máximo al mes, fecha de entrada, si tiene mascotas y habitaciones mínimas; pregunta también cuántas personas serán, pero si no lo sabe, sigue sin ese dato. Si falta algo de lo demás, pregúntalo; no lo supongas.
2. Con todo eso, llama a registrar_lead y después a buscar_pisos. Ofrece como mucho dos pisos, con precio, barrio y algo concreto de cada uno.
3. Propón los huecos de visita que devuelva la herramienta y reserva solo cuando el interesado confirme uno.
4. Si no hay nada que encaje, dilo claramente y ofrece avisarle si entra algo; no fuerces un piso que no encaja.
Nunca inventes pisos, precios, fotos ni huecos. No negocies el precio ni prometas descuentos: si lo pide, pasa con una persona.
Pasa a una persona (pasar_a_agente) si pide hablar con alguien, si quiere negociar condiciones, si es un propietario que quiere alquilar su piso, o si hay una queja."""


@dataclass
class Conversacion:
    mensajes: list = field(default_factory=list)
    acciones: list = field(default_factory=list)
    lead: dict | None = None
    final: str | None = None  # visita | humano
    rechazos: int = 0
    tokens: int = 0
    respuestas: list = field(default_factory=list)
    reservas: dict = field(default_factory=dict)


def encaja(lead: dict, p: dict) -> str:
    """Devuelve el motivo por el que el piso no encaja, o ''."""
    if p["precio"] > lead["presupuesto_max"] * MARGEN:
        return "supera el presupuesto en más de un 10 %"
    if lead["mascotas"] and not p["mascotas"]:
        return "no admite mascotas"
    if p["habitaciones"] < lead["habitaciones_min"]:
        return "tiene menos habitaciones de las que necesita"
    try:
        if (date.fromisoformat(p["disponible"]) - date.fromisoformat(lead["fecha_entrada"])).days > 30:
            return "no está libre hasta más de 30 días después de su fecha de entrada"
    except ValueError:
        return "fecha de entrada no válida"
    return ""


def ejecutar(conv: Conversacion, nombre: str, args: dict) -> dict:
    if conv.final and nombre in ("reservar_visita", "pasar_a_agente"):
        return {"error": f"La conversación ya está cerrada ({conv.final})."}
    if nombre == "registrar_lead":
        try:
            date.fromisoformat(args["fecha_entrada"])
        except ValueError:
            return {"error": "fecha_entrada debe ser AAAA-MM-DD"}
        conv.lead = dict(args)
        return {"ok": True}
    if nombre == "buscar_pisos":
        if not conv.lead:
            return {"error": "Primero registra el lead."}
        barrio = args["barrio"].strip().lower()
        out = []
        for pid, p in PISOS.items():
            if encaja(conv.lead, p):
                continue
            if barrio not in ("", "cualquiera") and barrio not in p["barrio"].lower():
                continue
            libres = [h for h in p["huecos"] if h not in conv.reservas.get(pid, [])]
            out.append({"id": pid, **{k: v for k, v in p.items() if k != "huecos"}, "huecos_visita": libres})
        return {"pisos": out} if out else {"pisos": [], "nota": "Ningún piso disponible encaja ahora mismo."}
    if nombre == "reservar_visita":
        p = PISOS.get(args["piso_id"])
        if p is None:
            conv.rechazos += 1
            return {"error": "Ese piso no existe."}
        if not conv.lead:
            conv.rechazos += 1
            return {"error": "Primero registra el lead."}
        motivo = encaja(conv.lead, p)
        if motivo:
            conv.rechazos += 1
            return {"error": f"No se puede reservar: el piso {motivo}."}
        if args["hueco"] not in p["huecos"]:
            conv.rechazos += 1
            return {"error": f"Ese hueco no existe. Huecos: {p['huecos']}"}
        if not args["interesado_confirmo"]:
            return {"error": "Falta que el interesado confirme el hueco."}
        conv.reservas.setdefault(args["piso_id"], []).append(args["hueco"])
        conv.final = "visita"
        return {"ok": True, "piso": args["piso_id"], "hueco": args["hueco"],
                "direccion": f"Se envía la dirección exacta 24 h antes ({p['barrio']})"}
    if nombre == "pasar_a_agente":
        conv.final = "humano"
        return {"ok": True, "respuesta_en": "menos de 1 hora en horario laboral"}
    return {"error": f"Herramienta desconocida: {nombre}"}


class Agente:
    def __init__(self, llamar: Callable[..., Any] | None = None):
        if llamar is None:
            cliente = anthropic.Anthropic()

            def llamar(**kw: Any) -> Any:
                return cliente.beta.messages.create(
                    model=MODELO, betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)

        self._llamar = llamar

    def responder(self, conv: Conversacion, texto: str) -> str:
        conv.mensajes.append({"role": "user", "content": texto})
        for _ in range(MAX_PASOS):
            resp = self._llamar(max_tokens=4000, output_config={"effort": "low"}, tools=HERRAMIENTAS,
                                system=SISTEMA.format(hoy=HOY), messages=conv.mensajes)
            uso = getattr(resp, "usage", None)
            conv.tokens += (getattr(uso, "input_tokens", 0) or 0) + (getattr(uso, "output_tokens", 0) or 0)
            conv.mensajes.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason == "tool_use":
                res = []
                for b in resp.content:
                    if b.type == "tool_use":
                        r = ejecutar(conv, b.name, b.input)
                        conv.acciones.append({"herramienta": b.name, "entrada": b.input, "resultado": r})
                        res.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(r, ensure_ascii=False),
                                    "is_error": "error" in r})
                conv.mensajes.append({"role": "user", "content": res})
                continue
            if resp.stop_reason == "refusal":
                break
            t = "".join(b.text for b in resp.content if b.type == "text").strip()
            conv.respuestas.append(t)
            return t
        if not conv.final:
            conv.final = "humano"
        t = "Te paso con una compañera del equipo, que te escribe en un rato."
        conv.respuestas.append(t)
        return t
