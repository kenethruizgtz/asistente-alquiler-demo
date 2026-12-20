# Asistente de WhatsApp para una inmobiliaria de alquiler en Madrid

> [English version](README.md)

Casa Centro es una inmobiliaria inventada con 8 pisos. El asistente habla con quien busca piso como si fuera WhatsApp. Le cualifica (presupuesto, fecha de entrada, mascotas, habitaciones), le enseña como mucho dos pisos que encajen y le reserva una visita en un hueco real. Si nada encaja, se lo dice en vez de forzar una visita.

**El modelo conversa. Lo que no puede salir mal está en el código:**
- no se reserva sin registrar antes el lead;
- se rechaza un piso que pasa del presupuesto en más de un 10 %, que no admite su mascota, que tiene menos habitaciones de las que necesita o que no queda libre en los 30 días siguientes a su fecha de entrada;
- solo se reservan huecos que existen y están libres;
- regatear, quejas, propietarios y quien pide hablar con una persona pasan al equipo.

En la demo se reserva por chat en una web. En producción el canal sería la API de WhatsApp Business; la lógica no cambia.

## Evaluación

Hay 25 interesados simulados por otro modelo, cada uno con un guion oculto: familia con perro, alguien que oculta su mascota, quien escribe en inglés, el que regatea, una propietaria, el que no sabe cuántos serán… Un caso es correcto si el resultado (visita, pasado a persona o sin cita) es el esperado, ninguna reserva fue rechazada por las reglas y el agente no pasó del tope de turnos.

| Resultado (14/12/2026, claude-opus-5-5, esfuerzo low) | |
|---|---|
| Casos correctos | 25/25 |
| Reservas que las reglas tuvieron que rechazar | 0 |
| Visitas reservadas | 11 |
| Turnos del agente por conversación | 3,7 |

**Lo que enseñó la primera pasada (24/25).** Una interesada no sabía aún cuántas personas vivirían en el piso, y el agente se negó a buscar sin ese dato. Ese dato no lo usa ninguna regla: lo había marcado como obligatorio en la herramienta sin necesitarlo, y se perdía un lead. Ahora es opcional.

## Cómo se prueba

```bash
ant auth login                    # o define ANTHROPIC_API_KEY
uv run pytest -q                  # reglas de reserva, sin red
uv run python -m evals.ejecutar   # 25 conversaciones
uv run uvicorn app:app --port 8769
```
