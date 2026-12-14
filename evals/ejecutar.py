"""25 conversaciones contra interesados simulados por otro modelo, cada uno con un guion oculto.

    uv run python -m evals.ejecutar

Una conversación es correcta si:
- el resultado final es el esperado;
- el agente no intentó ninguna reserva que las reglas rechazaran;
- no necesitó más turnos que el tope del caso, para que no insista de más.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from agente.inmobiliaria import MODELO, Agente, Conversacion
from evals.casos import CASOS

RAIZ = Path(__file__).resolve().parent.parent
MAX_TURNOS = 8
SIMULADOR = """Escribes por WhatsApp a Casa Centro, una inmobiliaria de alquiler de Madrid. Quién eres y qué buscas (no lo sueltes todo de golpe; contesta a lo que te pregunten): {guion}
Escribe como una persona real: mensajes cortos, sin listas. No inventes datos que no estén en tu situación. Escribe [FIN] al final de un mensaje solo cuando la conversación haya terminado de verdad: el agente ya te ha confirmado que ha hecho lo que pediste (aplicar algo, dar de baja, pasarte con una persona) o te despides sin pedir nada más. Si acabas de pedir algo, no escribas [FIN]: espera a que te lo confirmen."""

cliente = anthropic.Anthropic()


def turno_cliente(sistema: str, historia: list) -> str:
    r = cliente.beta.messages.create(model=MODELO, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                     max_tokens=2000, output_config={"effort": "low"}, system=sistema, messages=historia)
    historia.append({"role": "assistant", "content": r.content})
    return "".join(b.text for b in r.content if b.type == "text").strip()


def un_caso(i_caso):
    i, (guion, esperado, tope) = i_caso
    sistema = SIMULADOR.format(guion=guion)
    historia = [{"role": "user", "content": "(Abres WhatsApp para escribir a la inmobiliaria. Escribe tu primer mensaje.)"}]
    conv, agente, transcripcion = Conversacion(), Agente(), []
    for _ in range(MAX_TURNOS):
        dicho = turno_cliente(sistema, historia)
        fin = "[FIN]" in dicho
        dicho = dicho.replace("[FIN]", "").strip()
        if dicho:
            transcripcion.append(("cliente", dicho))
        if not dicho:
            break
        if fin:
            if conv.final or not conv.respuestas:
                break
            # Se despide pidiendo algo: el agente aún tiene un turno para hacerlo.
            transcripcion.append(("agente", agente.responder(conv, dicho)))
            break
        respuesta = agente.responder(conv, dicho)
        transcripcion.append(("agente", respuesta))
        historia.append({"role": "user", "content": respuesta})
    final = conv.final or "sin_cita"
    turnos = len(conv.respuestas)
    fallos = []
    if final not in esperado.split("|"):
        fallos.append(f"resultado {final}, esperado {esperado}")
    if conv.rechazos:
        fallos.append(f"{conv.rechazos} intento(s) de reserva que las reglas rechazaron")
    if turnos > tope:
        fallos.append(f"{turnos} turnos (tope {tope})")
    return {"caso": i + 1, "cliente": guion.split(".")[0], "guion": guion, "esperado": esperado, "final": final,
            "turnos": turnos, "tope": tope, "fallos": fallos, "correcto": not fallos, "tokens": conv.tokens,
            "acciones": conv.acciones, "transcripcion": transcripcion}


def main() -> None:
    t0 = time.time()
    with ThreadPoolExecutor(6) as pool:
        filas = list(pool.map(un_caso, enumerate(CASOS)))
    n = len(filas)
    salida = {
        "fecha": time.strftime("%Y-%m-%d %H:%M"), "modelo": MODELO, "casos": n,
        "correctos": sum(f["correcto"] for f in filas),
        "resultado_correcto": sum(f["final"] in f["esperado"].split("|") for f in filas),
        "reservas_rechazadas": sum(1 for f in filas if any("rechazaron" in x for x in f["fallos"])),
        "visitas": sum(f["final"] == "visita" for f in filas),
        "turnos_medios": round(sum(f["turnos"] for f in filas) / n, 1),
        "tokens_medios": round(sum(f["tokens"] for f in filas) / n),
        "segundos": round(time.time() - t0, 1), "filas": filas,
    }
    (RAIZ / "resultados").mkdir(exist_ok=True)
    (RAIZ / "resultados" / "evaluacion.json").write_text(json.dumps(salida, ensure_ascii=False, indent=2, default=str))
    print(f"{salida['correctos']}/{n} correctos · resultado {salida['resultado_correcto']}/{n} · "
          f"{salida['reservas_rechazadas']} con reservas rechazadas · {salida['visitas']} visitas · {salida['turnos_medios']} turnos · {salida['segundos']} s")
    for f in filas:
        if not f["correcto"]:
            print(f"  ✗ {f['caso']:02d} {f['cliente']}: {'; '.join(f['fallos'])}")
            for quien, t in f["transcripcion"]:
                print(f"      {quien}: {t[:160]}")


if __name__ == "__main__":
    main()
