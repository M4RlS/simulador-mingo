"""Precios gratuitos de Yahoo Finance (yfinance). Si falta un dato se avisa; nunca se inventa."""
import math
from datetime import datetime
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")


class SinPrecio(Exception):
    pass


def _consultar(simbolo, **kwargs):
    try:
        import yfinance as yf
        activo = yf.Ticker(simbolo)
        tabla = activo.history(auto_adjust=False, **kwargs)
        return tabla, activo.history_metadata
    except Exception as error:
        raise SinPrecio(f"{simbolo}: no se pudo descargar el precio ({error}).")


def cotizacion(simbolo):
    """Último precio con su fecha y hora."""
    _, meta = _consultar(simbolo, period="5d")
    precio, hora = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    if not precio or not hora:
        raise SinPrecio(f"{simbolo}: la fuente gratuita no da precio ahora mismo.")
    if isinstance(hora, (int, float)):
        hora = datetime.fromtimestamp(hora, MADRID)
    return {
        "precio": float(precio),
        "moneda": meta.get("currency"),
        "hora": hora.astimezone(MADRID),
        "tipo": meta.get("instrumentType"),
    }


def cambio_a_euros(moneda):
    """Euros que vale 1 unidad de la moneda."""
    if moneda == "EUR":
        return 1.0
    if not moneda or moneda != moneda.upper():
        raise SinPrecio(f"Moneda no admitida: {moneda}.")
    return 1.0 / cotizacion(f"EUR{moneda}=X")["precio"]


def cierres(simbolo, desde):
    """{fecha: precio de cierre} desde una fecha (date) hasta hoy."""
    tabla, _ = _consultar(simbolo, start=desde.isoformat())
    datos = {i.date(): float(v) for i, v in tabla.get("Close", {}).items()
             if not math.isnan(v)}
    return datos


def aviso_antiguedad(c, ahora):
    minutos = (ahora - c["hora"]).total_seconds() / 60
    texto = f"precio del {c['hora']:%d/%m/%Y a las %H:%M} (hora de Madrid)"
    if c["tipo"] == "MUTUALFUND":
        return texto + " · los fondos publican su valor con 1 o 2 días de retraso"
    if minutos > 60:
        return texto + " · ⚠ NO es de ahora: mercado cerrado o dato retrasado"
    if minutos > 2:
        return texto + f" · ⚠ lleva {minutos:.0f} min de retraso"
    return texto + " · la fuente gratuita puede ir con retraso"
