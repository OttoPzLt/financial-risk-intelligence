"""Banco de Guatemala - Tipo de cambio de referencia USD/GTQ (servicio SOAP publico).

Metodo ``TipoCambioRango(fechainit, fechafin)`` con fechas ``dd/mm/aaaa``. Respuesta XML con
nodos ``<Var><fecha/><venta/><compra/></Var>``. El parseo usa ``xml.etree`` sobre una
respuesta de un emisor oficial; no se resuelven entidades externas.
"""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd
from defusedxml import ElementTree as ET  # parser endurecido contra XXE y "billion laughs"

from app.etl.http import SourceClient, SourceError

URL = "https://www.banguat.gob.gt/variables/ws/TipoCambio.asmx"
NS = "http://www.banguat.gob.gt/variables/ws/"


def _envelope(start: date, end: date) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
        f'<TipoCambioRango xmlns="{NS}"><fechainit>{start:%d/%m/%Y}</fechainit>'
        f"<fechafin>{end:%d/%m/%Y}</fechafin></TipoCambioRango></soap:Body></soap:Envelope>"
    )


def parse_response(xml_text: str) -> pd.DataFrame:
    if "<!DOCTYPE" in xml_text or "<!ENTITY" in xml_text:
        raise SourceError("banguat: respuesta con DTD rechazada")
    root = ET.fromstring(xml_text)
    rows = []
    for var in root.iter(f"{{{NS}}}Var"):
        fecha = var.findtext(f"{{{NS}}}fecha")
        venta = var.findtext(f"{{{NS}}}venta")
        moneda = var.findtext(f"{{{NS}}}moneda")
        if fecha and venta and (moneda in (None, "2")):  # 2 = dolar de EE. UU.
            rows.append({"date": datetime.strptime(fecha, "%d/%m/%Y").date(), "rate": float(venta)})
    return pd.DataFrame(rows, columns=["date", "rate"])


def fetch_range(client: SourceClient, start: date, end: date) -> pd.DataFrame:
    resp = client.post(
        URL,
        content=_envelope(start, end).encode(),
        headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{NS}TipoCambioRango"'},
    )
    return parse_response(resp.text)


def fetch_erapi_latest(client: SourceClient) -> tuple[date, float]:
    """Respaldo: ExchangeRate-API (open access, atribucion requerida)."""
    d = client.get("https://open.er-api.com/v6/latest/USD").json()
    if d.get("result") != "success":
        raise SourceError("erapi: respuesta no exitosa")
    ts = datetime.fromtimestamp(int(d["time_last_update_unix"]))
    return ts.date(), float(d["rates"]["GTQ"])
