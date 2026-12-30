"""Cálculos puros: comisiones, saldo, orden FIFO e impuestos. No accede a internet."""

from bisect import bisect_left
from datetime import timedelta

DESLIZAMIENTO = 0.001   # 0,10 %
COSTE_DIVISA = 0.0015   # 0,15 % si el activo no cotiza en euros
MARGEN = 1e-6
# Dinero que metes (o sacas, en negativo) de tu cuenta.
ENTRADAS_Y_SALIDAS = ("inicial", "aportacion", "ingreso", "retirada")


def _e(x):
    return f"{x:.2f}".replace(".", ",") + " €"

# Escala del ahorro del IRPF (arts. 66 y 76 Ley 35/2006), comprobada en el BOE
# el 30/12/2026, versión consolidada de 25/11/2026. (límite superior, tipo)
TRAMOS = [(6000, 0.19), (50000, 0.21), (200000, 0.23), (300000, 0.27), (float("inf"), 0.30)]


class ErrorOperacion(Exception):
    pass


def impuesto_ahorro(base):
    cuota, anterior = 0.0, 0.0
    for limite, tipo in TRAMOS:
        if base > anterior:
            cuota += (min(base, limite) - anterior) * tipo
        anterior = limite
    return cuota


def variacion_y_caida(precios):
    """(cambio del primero al último, mayor caída desde un máximo), en tanto por uno."""
    maximo, caida = precios[0], 0.0
    for precio in precios:
        maximo = max(maximo, precio)
        caida = max(caida, 1 - precio / maximo)
    return precios[-1] / precios[0] - 1, caida


def tramos_historicos(serie, anios):
    """serie: {fecha: precio en euros}. Por cuánto se multiplicó el dinero en cada periodo
    pasado de `anios` años: (malo, intermedio, bueno, nº de periodos) o None si no hay datos.
    Malo y bueno son los percentiles 10 y 90: 1 de cada 10 periodos fue aún peor o mejor."""
    fechas = sorted(serie)
    dias = timedelta(days=round(anios * 365.25))
    multiplos = []
    for d in fechas:
        fin = bisect_left(fechas, d + dias)
        if fin == len(fechas):
            break
        multiplos.append(serie[fechas[fin]] / serie[d])
    if len(multiplos) < 250:    # menos de un año de comienzos distintos: no dice nada
        return None
    multiplos.sort()
    ultimo = len(multiplos) - 1
    return (*(multiplos[round(ultimo * p)] for p in (0.1, 0.5, 0.9)), len(multiplos))


def efectivo(movimientos):
    return round(sum(float(m["importe_eur"]) for m in movimientos), 2)


def aportado(movimientos):
    return round(sum(float(m["importe_eur"]) for m in movimientos
                     if m["tipo"] in ENTRADAS_Y_SALIDAS), 2)


def costes_pagados(movimientos):
    return sum(float(m[c] or 0) for m in movimientos
               for c in ("comision", "coste_deslizamiento", "coste_divisa"))


def fifo(movimientos):
    """Devuelve (lotes abiertos por activo, ganancia realizada por año).
    Cada lote es [unidades, coste total en euros con comisiones]."""
    lotes, realizado = {}, {}
    for m in movimientos:
        if m["tipo"] == "compra":
            lotes.setdefault(m["ticker"], []).append(
                [float(m["unidades"]), -float(m["importe_eur"])])
        elif m["tipo"] == "venta":
            quedan = float(m["unidades"])
            cola = lotes.get(m["ticker"], [])
            coste = 0.0
            while quedan > MARGEN:
                if not cola:
                    raise ErrorOperacion(f"El registro vende más {m['ticker']} del que hay.")
                unidades, coste_lote = cola[0]
                usadas = min(unidades, quedan)
                parte = coste_lote * usadas / unidades
                coste += parte
                quedan -= usadas
                if unidades - usadas <= MARGEN:
                    cola.pop(0)
                else:
                    cola[0] = [unidades - usadas, coste_lote - parte]
            anio = int(m["fecha_hora"][:4])
            realizado[anio] = realizado.get(anio, 0.0) + float(m["importe_eur"]) - coste
    return lotes, realizado


def unidades_en_cartera(movimientos):
    lotes, _ = fifo(movimientos)
    return {t: round(sum(l[0] for l in cola), 6) for t, cola in lotes.items() if cola}


def pendiente(valores, saldo, reparto, minimo=5):
    """Cuánto del efectivo va a cada producto del reparto: se da al que va por detrás.
    valores = {ticker: euros que ya vale lo que tienes}. Los importes bajo el mínimo se
    juntan con el que más falta."""
    ceros = {t: 0.0 for t in reparto}
    if saldo < minimo:
        return ceros
    total = saldo + sum(valores.get(t, 0) for t in reparto)
    faltan = {t: max(0.0, total * peso - valores.get(t, 0)) for t, peso in reparto.items()}
    faltan = {t: v for t, v in faltan.items() if v * saldo / sum(faltan.values()) >= minimo}
    if not faltan:
        faltan = {max(reparto, key=reparto.get): 1.0}
    suma = sum(faltan.values())
    return {**ceros, **{t: round(saldo * v / suma, 2) for t, v in faltan.items()}}


def calcular_compra(precio, cambio, en_euros, comision, saldo, importe=None, unidades=None,
                    impuesto=0.0):
    """precio en la moneda del activo; cambio = euros por 1 unidad de esa moneda.
    impuesto: tanto por uno sobre la compra (acciones españolas); se apunta junto a la comisión."""
    ejecucion = precio * (1 + DESLIZAMIENTO)
    recargo = 0.0 if en_euros else COSTE_DIVISA
    unidad_eur = ejecucion * cambio * (1 + recargo + impuesto)
    if unidades is None:
        if importe is None or importe <= comision:
            raise ErrorOperacion(f"El importe debe ser mayor que la comisión ({_e(comision)}).")
        unidades = int((importe - comision) / unidad_eur * 1e6) / 1e6
    if unidades <= 0:
        raise ErrorOperacion("La cantidad a comprar debe ser mayor que cero.")
    total = round(unidades * unidad_eur + comision, 2)
    if total > saldo + 0.001:
        raise ErrorOperacion(
            f"Saldo insuficiente: la compra cuesta {_e(total)} y tienes {_e(saldo)}.")
    return {
        "unidades": unidades,
        "precio_ejecucion": ejecucion,
        "comision": comision + unidades * ejecucion * cambio * impuesto,
        "coste_deslizamiento": unidades * (ejecucion - precio) * cambio,
        "coste_divisa": unidades * ejecucion * cambio * recargo,
        "importe_eur": -total,
    }


def calcular_venta(precio, cambio, en_euros, comision, disponibles,
                   importe=None, unidades=None, todo=False):
    ejecucion = precio * (1 - DESLIZAMIENTO)
    recargo = 0.0 if en_euros else COSTE_DIVISA
    if todo:
        unidades = disponibles
    elif unidades is None:
        if importe is None or importe <= 0:
            raise ErrorOperacion("Indica cuánto quieres vender.")
        unidades = round(importe / (precio * cambio), 6)
    if unidades <= 0:
        raise ErrorOperacion("No tienes nada que vender de ese activo.")
    if unidades > disponibles + MARGEN:
        raise ErrorOperacion(
            f"No puedes vender {unidades:g} participaciones: solo tienes {disponibles:g}.")
    bruto = unidades * ejecucion * cambio
    neto = round(bruto * (1 - recargo) - comision, 2)
    if neto <= 0:
        raise ErrorOperacion("La venta no cubre ni la comisión.")
    return {
        "unidades": unidades,
        "precio_ejecucion": ejecucion,
        "comision": comision,
        "coste_deslizamiento": unidades * (precio - ejecucion) * cambio,
        "coste_divisa": bruto * recargo,
        "importe_eur": neto,
    }


def impuestos_estimados(realizado, latente, anio_actual):
    """Las pérdidas de años anteriores compensan ganancias posteriores (hasta 4 años)."""
    bases = dict(realizado)
    bases[anio_actual] = bases.get(anio_actual, 0.0) + latente
    perdidas, total = [], 0.0
    for anio in sorted(bases):
        base = bases[anio]
        perdidas = [p for p in perdidas if anio - p[0] <= 4]
        for p in perdidas:
            usada = min(p[1], max(base, 0))
            base -= usada
            p[1] -= usada
        if base < 0:
            perdidas.append([anio, -base])
        else:
            total += impuesto_ahorro(base)
    return total


def si_fuera_real(movimientos, cotizaciones, comision, anio_actual):
    """cotizaciones: {ticker: (precio, cambio, en_euros)} de todo lo que hay en cartera."""
    lotes, realizado = fifo(movimientos)
    mercado = costes_venta = latente = 0.0
    for ticker, cola in lotes.items():
        unidades = sum(l[0] for l in cola)
        if unidades <= MARGEN:
            continue
        precio, cambio, en_euros = cotizaciones[ticker]
        valor = unidades * precio * cambio
        vendido = unidades * precio * (1 - DESLIZAMIENTO) * cambio
        if not en_euros:
            vendido *= 1 - COSTE_DIVISA
        vendido -= comision
        mercado += valor
        costes_venta += valor - vendido
        latente += vendido - sum(l[1] for l in cola)
    puesto = aportado(movimientos)
    valor_actual = efectivo(movimientos) + mercado
    pagados = costes_pagados(movimientos)
    impuestos = impuestos_estimados(realizado, latente, anio_actual)
    bruta = valor_actual + pagados - puesto
    costes = pagados + costes_venta
    return {
        "aportado": puesto,
        "valor_actual": valor_actual,
        "bruta": bruta,
        "costes": costes,
        "impuestos": impuestos,
        "neto": bruta - costes - impuestos,
    }
