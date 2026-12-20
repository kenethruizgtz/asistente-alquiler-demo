# WhatsApp assistant for a Madrid rental agency: qualify, match, book viewings

[![tests](https://github.com/kenethruizgtz/asistente-alquiler-demo/actions/workflows/tests.yml/badge.svg)](https://github.com/kenethruizgtz/asistente-alquiler-demo/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.12-blue)
![license](https://img.shields.io/badge/license-MIT-green)

> [Versión en español](README.es.md)

Casa Centro is a made-up rental agency with 8 flats. The assistant chats with people looking for a flat, WhatsApp-style. It qualifies them (budget, move-in date, pets, bedrooms), shows at most two flats that fit and books a viewing in a real free slot. If nothing fits, it says so instead of forcing a viewing.

**The model talks. What must not go wrong lives in code:**
- no booking without registering the lead first;
- a flat is rejected if it is more than 10 % over budget, doesn't allow their pet, has fewer bedrooms than needed, or isn't free within 30 days of their move-in date;
- only slots that exist and are free can be booked;
- haggling, complaints, landlords and requests for a person go to the team.

The demo books through a web chat. In production the channel would be the WhatsApp Business API; the logic doesn't change.

## Evaluation

25 prospects simulated by another model, each with a hidden script: family with a dog, someone hiding their pet, someone writing in English, the haggler, a landlord, the one who doesn't know how many people will live there… A case passes if the outcome (viewing, handed to a person, or no booking) is the expected one, no booking was rejected by the rules, and the agent stayed within the turn limit.

| Result (14 Dec 2026, claude-opus-5-5, effort low) | |
|---|---|
| Cases passed | 25 / 25 |
| Bookings the rules had to reject | 0 |
| Viewings booked | 11 |
| Agent turns per conversation | 3.7 |

**What the first run taught (24/25).** A prospect didn't yet know how many people would live in the flat, and the agent refused to search without it. No rule uses that field: I had marked it required in the tool without needing it, and a lead was lost. It's optional now.

## Run it

```bash
ant auth login                    # or export ANTHROPIC_API_KEY
uv run pytest -q                  # booking rules, offline
uv run python -m evals.ejecutar   # 25 conversations
uv run uvicorn app:app --port 8769
```
