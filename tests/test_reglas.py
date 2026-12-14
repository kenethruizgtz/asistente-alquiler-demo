"""Reglas de reserva, sin red."""
from agente.inmobiliaria import PISOS, Conversacion, ejecutar

LEAD = {"nombre": "Ana", "presupuesto_max": 1200, "fecha_entrada": "2027-01-01", "personas": None, "mascotas": True, "habitaciones_min": 2}


def conv_con_lead(**cambios):
    c = Conversacion()
    ejecutar(c, "registrar_lead", {**LEAD, **cambios})
    return c


def test_sin_lead_no_hay_reserva():
    c = Conversacion()
    assert "error" in ejecutar(c, "reservar_visita", {"piso_id": "LAV-01", "hueco": "2026-12-16 18:00", "interesado_confirmo": True})
    assert c.rechazos == 1


def test_busqueda_respeta_mascota_y_presupuesto():
    ids = {p["id"] for p in ejecutar(conv_con_lead(), "buscar_pisos", {"barrio": "cualquiera"})["pisos"]}
    assert "LAV-01" in ids and "CHA-02" not in ids and "SAL-05" not in ids


def test_reserva_de_piso_que_no_admite_mascota_se_rechaza():
    c = conv_con_lead(presupuesto_max=1700)
    assert "error" in ejecutar(c, "reservar_visita", {"piso_id": "CHA-02", "hueco": "2026-12-16 19:00", "interesado_confirmo": True})
    assert c.rechazos == 1 and c.final is None


def test_hueco_inventado_se_rechaza_y_el_real_se_reserva():
    c = conv_con_lead()
    assert "error" in ejecutar(c, "reservar_visita", {"piso_id": "LAV-01", "hueco": "2026-12-20 10:00", "interesado_confirmo": True})
    assert ejecutar(c, "reservar_visita", {"piso_id": "LAV-01", "hueco": "2026-12-16 18:00", "interesado_confirmo": True})["ok"]
    assert c.final == "visita"


def test_fecha_lejana_no_encaja():
    ids = {p["id"] for p in ejecutar(conv_con_lead(mascotas=False, presupuesto_max=1100, habitaciones_min=3), "buscar_pisos", {"barrio": "cualquiera"})["pisos"]}
    assert "CAR-06" not in ids  # libre en marzo, entrada en enero
