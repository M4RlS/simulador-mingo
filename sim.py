"""Simulador de inversión con dinero ficticio. Uso: python sim.py ayuda"""
import argparse
import calendar
import sys
from bisect import bisect_right
from datetime import date, datetime, timedelta

from simulador import almacen, diario, glosario, nucleo, precios, sync
from simulador.nucleo import ErrorOperacion
from simulador.precios import MADRID, SinPrecio

BENCHMARK = "VWCE.DE"
REPARTO = {"IE00B03HD191": 0.6, "XEON.DE": 0.4}   # el de datos/reglas.md
CADUCIDAD_MIN = 10      # minutos para confirmar una orden
DIAS_PRECIO_VIEJO = 7


def ahora():
    return datetime.now(MADRID)


def eur(x):
    if abs(x) < 0.005:
        x = 0.0      # evita mostrar "-0,00 €"
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def perfil():
    p = almacen.leer_json("perfil.json")
    if not p:
        raise ErrorOperacion("Falta datos/perfil.json.")
    return p


def buscar_activo(texto):
    lista = almacen.activos()
    t = texto.upper()
    if t in lista:
        return t
    parecidos = [k for k in lista if k.split(".")[0] == t]
    if len(parecidos) == 1:
        return parecidos[0]
    raise ErrorOperacion(
        f"'{texto}' no está en la lista permitida (mira la lista con: precios): "
        + ", ".join(lista))


def precio_actual(ticker):
    c = precios.cotizacion(ticker)
    if ahora() - c["hora"] > timedelta(days=DIAS_PRECIO_VIEJO):
        raise SinPrecio(f"{ticker}: el último precio es demasiado antiguo ({c['hora']:%d/%m/%Y}).")
    c["cambio"] = precios.cambio_a_euros(c["moneda"])
    c["en_euros"] = c["moneda"] == "EUR"
    return c


def cargar_movimientos():
    """Lee el registro y apunta las aportaciones mensuales que ya tocan."""
    movs = almacen.leer_movimientos()
    if not movs:
        raise ErrorOperacion("Todavía no has empezado. Escribe: empezar")
    p = perfil()
    if p["aportacion_mensual"] <= 0:
        return movs
    inicio = date.fromisoformat(movs[0]["fecha_hora"][:10])
    hechas = {m["fecha_hora"][:7] for m in movs if m["tipo"] == "aportacion"}
    hoy, k = ahora().date(), 1
    while True:
        anio, mes = divmod(inicio.year * 12 + inicio.month - 1 + k, 12)
        dia = date(anio, mes + 1, min(inicio.day, calendar.monthrange(anio, mes + 1)[1]))
        if dia > hoy:
            break
        if dia.isoformat()[:7] not in hechas:
            mov = {"fecha_hora": f"{dia}T00:00:00", "tipo": "aportacion",
                   "importe_eur": f"{p['aportacion_mensual']:.2f}",
                   "version_reglas": p["version_reglas"]}
            almacen.anadir_movimiento(mov)
            print(f"➕ Aportación mensual del {dia:%d/%m/%Y}: {eur(p['aportacion_mensual'])}")
        k += 1
    return almacen.leer_movimientos()


def cotizaciones_cartera(movs):
    cot = {}
    for t in nucleo.unidades_en_cartera(movs):
        cot[t] = precio_actual(t)
    return cot


def movimientos_benchmark(movs, p, historia):
    """Lo que habría pasado comprando VWCE con cada euro aportado, sin tocarlo."""
    ficticios = []
    for m in movs:
        if m["tipo"] not in nucleo.ENTRADAS_Y_SALIDAS:
            continue
        dia = date.fromisoformat(m["fecha_hora"][:10])
        if m["tipo"] == "retirada":
            _retirar_de_vwce(ficticios, m, p["comision"])
            continue
        ficticios.append(dict(m))
        if m.get("precio_mercado"):
            precio = float(m["precio_mercado"])
        else:
            posteriores = sorted(d for d in historia if d >= dia)
            if not posteriores:
                continue    # aún no ha habido sesión: se queda en efectivo
            precio = historia[posteriores[0]]
        cantidad = float(m["importe_eur"])
        compra = nucleo.calcular_compra(precio, 1.0, True, p["comision"], cantidad,
                                        importe=cantidad)
        ficticios.append({**compra, "tipo": "compra", "ticker": BENCHMARK,
                          "fecha_hora": m["fecha_hora"]})
    return ficticios


def _retirar_de_vwce(ficticios, m, comision):
    """Para sacar el mismo dinero hay que vender el VWCE justo (si no hay efectivo)."""
    falta = -float(m["importe_eur"]) - nucleo.efectivo(ficticios)
    tengo = nucleo.unidades_en_cartera(ficticios).get(BENCHMARK, 0)
    precio = float(m["precio_mercado"])
    if falta > 0 and tengo > 0:
        necesarias = (falta + comision) / (precio * (1 - nucleo.DESLIZAMIENTO))
        venta = nucleo.calcular_venta(precio, 1.0, True, comision, tengo,
                                      unidades=min(tengo, round(necesarias + 1e-6, 6)))
        ficticios.append({**venta, "tipo": "venta", "ticker": BENCHMARK,
                          "fecha_hora": m["fecha_hora"]})
    ficticios.append(dict(m))


def preparar_dinero(tipo, args):
    """tipo: 'ingreso' o 'retirada'. No registra nada hasta confirmar."""
    movs = cargar_movimientos()
    importe = round(args.importe or 0, 2)
    if not 0 < importe < 1e9:
        raise ErrorOperacion("Indica una cantidad mayor que cero.")
    if tipo == "retirada" and importe > nucleo.efectivo(movs) + 0.001:
        raise ErrorOperacion(
            f"Solo puedes retirar el efectivo sin invertir ({eur(nucleo.efectivo(movs))}). "
            "Para sacar más, vende primero.")
    vwce = precio_actual(BENCHMARK)     # para que la comparación haga lo mismo
    almacen.guardar_json("pendiente.json", {
        "fecha_hora": ahora().isoformat(timespec="seconds"), "tipo": tipo,
        "ticker": BENCHMARK, "precio_mercado": vwce["precio"],
        "precio_hora": vwce["hora"].isoformat(timespec="seconds"),
        "importe_eur": importe if tipo == "ingreso" else -importe,
        "version_reglas": perfil()["version_reglas"]})
    print(f"SIN REGISTRAR: {tipo} de {eur(importe)} ficticios.")
    print(f"¿Lo confirmas? Tienes {CADUCIDAD_MIN} minutos (comando: confirmar o cancelar).")


def benchmark(movs, p):
    hoy = precio_actual(BENCHMARK)
    inicio = date.fromisoformat(movs[0]["fecha_hora"][:10])
    ficticios = movimientos_benchmark(movs, p, precios.cierres(BENCHMARK, inicio))
    cot = {BENCHMARK: (hoy["precio"], 1.0, True)}
    return nucleo.si_fuera_real(ficticios, cot, p["comision"], ahora().year)


def resumen(movs):
    """(mi resultado, cotizaciones de mi cartera). Lanza SinPrecio si falta alguno."""
    cot = cotizaciones_cartera(movs)
    r = nucleo.si_fuera_real(
        movs, {t: (c["precio"], c["cambio"], c["en_euros"]) for t, c in cot.items()},
        perfil()["comision"], ahora().year)
    return r, cot


def informe_real(movs, con_benchmark=True):
    p = perfil()
    try:
        r, _ = resumen(movs)
    except SinPrecio as error:
        print(f"\nNo puedo calcular 'Si fuera dinero real' porque falta un precio. {error}")
        return
    print("\n--- Si fuera dinero real (orientativo, no es asesoramiento fiscal) ---")
    print(f"Dinero aportado:                    {eur(r['aportado'])}")
    print(f"Valor actual:                       {eur(r['valor_actual'])}")
    print(f"Ganancia o pérdida bruta:           {eur(r['bruta'])}")
    print(f"Costes (pagados + vender hoy):     {eur(-r['costes'])}")
    print(f"Impuestos estimados si vendiera:   {eur(-r['impuestos'])}")
    print(f"RESULTADO NETO:                     {eur(r['neto'])}")
    if con_benchmark:
        try:
            b = benchmark(movs, p)
            print(f"Comparación: comprando solo VWCE el resultado neto sería {eur(b['neto'])} "
                  f"(diferencia: {eur(r['neto'] - b['neto'])}).")
        except (SinPrecio, ErrorOperacion) as error:
            print(f"Comparación con VWCE no disponible: {error}")


def empezar(args):
    if almacen.leer_movimientos():
        raise ErrorOperacion("Ya habías empezado. No borro tu historial.")
    p = perfil()
    b = precio_actual(BENCHMARK)
    momento = ahora()
    almacen.anadir_movimiento({
        "fecha_hora": momento.isoformat(timespec="seconds"), "tipo": "inicial",
        "ticker": BENCHMARK, "precio_mercado": b["precio"], "moneda": "EUR",
        "importe_eur": f"{p['capital_inicial']:.2f}",
        "precio_hora": b["hora"].isoformat(timespec="seconds"),
        "version_reglas": p["version_reglas"]})
    print(f"Simulación iniciada con {eur(p['capital_inicial'])} ficticios.")
    print(f"Referencia VWCE: {eur(b['precio'])} · {precios.aviso_antiguedad(b, momento)}")


def preparar(tipo, args):
    movs = cargar_movimientos()
    p = perfil()
    ticker = buscar_activo(args.activo)
    c = precio_actual(ticker)
    almacen.borrar("pendiente.json")
    if tipo == "compra":
        r = nucleo.calcular_compra(c["precio"], c["cambio"], c["en_euros"], p["comision"],
                                   nucleo.efectivo(movs), args.importe, args.unidades,
                                   float(almacen.activos()[ticker]["impuesto_compra"] or 0))
    else:
        tengo = nucleo.unidades_en_cartera(movs).get(ticker, 0)
        r = nucleo.calcular_venta(c["precio"], c["cambio"], c["en_euros"], p["comision"],
                                  tengo, args.importe, args.unidades, args.todo)
    momento = ahora()
    almacen.guardar_json("pendiente.json", {
        "fecha_hora": momento.isoformat(timespec="seconds"), "tipo": tipo, "ticker": ticker,
        "precio_mercado": c["precio"], "moneda": c["moneda"], "cambio": c["cambio"],
        "precio_hora": c["hora"].isoformat(timespec="seconds"),
        "version_reglas": p["version_reglas"], **r})
    print(f"ORDEN SIN REGISTRAR: {tipo} de {ticker} ({almacen.activos()[ticker]['nombre']})")
    print(f"  Precio: {c['precio']:.4f} {c['moneda']} · {precios.aviso_antiguedad(c, momento)}")
    if not c["en_euros"]:
        print(f"  Cambio: 1 {c['moneda']} = {c['cambio']:.4f} €")
    print(f"  Participaciones: {r['unidades']:g}")
    impuesto = r["comision"] - p["comision"]
    if impuesto > 0:
        print(f"  Impuesto de compra de acciones españolas: {eur(impuesto)}")
    print(f"  Comisión: {eur(p['comision'])} · deslizamiento: {eur(r['coste_deslizamiento'])}"
          f" · cambio de divisa: {eur(r['coste_divisa'])}")
    total = abs(r["importe_eur"])
    print(f"  {'Pagarías' if tipo == 'compra' else 'Recibirías'}: {eur(total)}")
    informe_real(movs)
    print(f"\n¿Lo confirmas? Tienes {CADUCIDAD_MIN} minutos (comando: confirmar o cancelar).")


def confirmar(args):
    orden = almacen.leer_json("pendiente.json")
    if not orden:
        raise ErrorOperacion("No hay ninguna orden pendiente.")
    momento = ahora()
    if momento - datetime.fromisoformat(orden["fecha_hora"]) > timedelta(minutes=CADUCIDAD_MIN):
        almacen.borrar("pendiente.json")
        raise ErrorOperacion("La orden ha caducado porque el precio es viejo. Pídela de nuevo.")
    movs = cargar_movimientos()
    # Se vuelve a comprobar por si el saldo o la cartera han cambiado.
    if orden["tipo"] in ("compra", "retirada") and -orden["importe_eur"] > nucleo.efectivo(movs) + 0.001:
        raise ErrorOperacion("Saldo insuficiente.")
    if (orden["tipo"] == "venta" and orden["unidades"]
            > nucleo.unidades_en_cartera(movs).get(orden["ticker"], 0) + nucleo.MARGEN):
        raise ErrorOperacion("No tienes tantas participaciones.")
    orden["fecha_hora"] = momento.isoformat(timespec="seconds")
    almacen.anadir_movimiento(orden)
    almacen.borrar("pendiente.json")
    print(f"Registrado: {orden['tipo']} de {eur(abs(orden['importe_eur']))}.")
    informe_real(almacen.leer_movimientos())


def cancelar(args):
    almacen.borrar("pendiente.json")
    print("Orden cancelada. No se ha registrado nada.")


def cartera(args):
    movs = cargar_movimientos()
    momento = ahora()
    print(f"CARTERA a {momento:%d/%m/%Y %H:%M} (hora de Madrid)")
    print(f"Efectivo sin invertir: {eur(nucleo.efectivo(movs))}")
    lotes, _ = nucleo.fifo(movs)
    for ticker, unidades in nucleo.unidades_en_cartera(movs).items():
        coste = sum(l[1] for l in lotes[ticker])
        try:
            c = precio_actual(ticker)
        except SinPrecio as error:
            print(f"{ticker}: {unidades:g} participaciones · SIN PRECIO. {error}")
            continue
        valor = unidades * c["precio"] * c["cambio"]
        print(f"{ticker}: {unidades:g} participaciones · valen {eur(valor)} · te costaron "
              f"{eur(coste)} · {precios.aviso_antiguedad(c, momento)}")
    informe_real(movs)


def serie_evolucion(movs):
    """[(día, aportado, valor de mi cartera, valor de solo VWCE)] con precios de cierre."""
    inicio = date.fromisoformat(movs[0]["fecha_hora"][:10])
    tickers = {m["ticker"] for m in movs if m["tipo"] == "compra"}
    # Se piden unos días antes para tener el último cierre aunque se empiece en festivo.
    previo = inicio - timedelta(days=10)
    series = {t: precios.cierres(t, previo) for t in tickers | {BENCHMARK}}
    monedas = {t: precios.cotizacion(t)["moneda"] for t in tickers}
    cambios = {m: precios.cierres(f"EUR{m}=X", previo)
               for m in set(monedas.values()) - {"EUR"}}

    def ultimo(serie, dia):
        fechas = [d for d in serie if d <= dia]
        if not fechas:
            raise SinPrecio(f"Falta un precio anterior al {dia:%d/%m/%Y}.")
        return serie[max(fechas)]

    dias = sorted({d for s in series.values() for d in s if d >= inicio} | {inicio})
    ficticios = movimientos_benchmark(movs, perfil(), series[BENCHMARK])
    filas = []
    for dia in dias:
        hasta = [m for m in movs if m["fecha_hora"][:10] <= dia.isoformat()]
        valor = nucleo.efectivo(hasta)
        for t, u in nucleo.unidades_en_cartera(hasta).items():
            cambio = 1.0 if monedas[t] == "EUR" else 1 / ultimo(cambios[monedas[t]], dia)
            valor += u * ultimo(series[t], dia) * cambio
        vara = [m for m in ficticios if m["fecha_hora"][:10] <= dia.isoformat()]
        valor_vara = nucleo.efectivo(vara)
        for u in nucleo.unidades_en_cartera(vara).values():
            valor_vara += u * ultimo(series[BENCHMARK], dia)
        filas.append((dia, nucleo.aportado(hasta), valor, valor_vara))
    return filas


def evolucion(args):
    movs = cargar_movimientos()
    filas = serie_evolucion(movs)
    if len(filas) > 30:
        filas = list({f[0].isocalendar()[:2]: f for f in filas}.values())   # una por semana
    print("Fecha        Aportado      Tu cartera     Solo VWCE   (a cierre, antes de vender)")
    for dia, puesto, valor, vara in filas:
        print(f"{dia:%d/%m/%Y}   {eur(puesto):>10}   {eur(valor):>12}  {eur(vara):>12}")
    print("(El día de hoy es provisional. Los días sin sesión usan el último cierre.)")
    informe_real(movs)


def serie_en_euros(ticker, moneda):
    desde = date(1990, 1, 1)
    serie = precios.cierres(ticker, desde)
    if moneda == "EUR":
        return serie
    cambios = precios.cierres(f"EUR{moneda}=X", desde)
    dias = sorted(cambios)
    return {d: v / cambios[dias[bisect_right(dias, d) - 1]]
            for d, v in serie.items() if dias and d >= dias[0]}


def proyeccion(movs, plazos, prueba=None):
    """plazos: [(etiqueta, años)]. Devuelve (filas, propuesta): cada fila es
    (etiqueta, malo, intermedio, bueno) en euros, antes de costes de venta e impuestos, según
    lo que pasó en periodos pasados. Se detiene donde falta historial. Si no hay nada comprado,
    estima el reparto de las reglas con el efectivo (propuesta = True).
    prueba = (ticker, euros) estima solo ese producto, sin mirar la cartera."""
    unidades = nucleo.unidades_en_cartera(movs)
    resto = nucleo.efectivo(movs)
    propuesta = not unidades and not prueba
    if propuesta or prueba:
        comision = perfil()["comision"]
        if prueba:
            ticker, euros = prueba
            impuesto = float(almacen.activos()[ticker]["impuesto_compra"] or 0)
            hoy = {ticker: (euros - comision) / (1 + impuesto)} if euros > comision else {}
        else:
            hoy = {t: resto * peso - comision for t, peso in REPARTO.items()
                   if resto * peso > comision}
        if not hoy:
            return [], propuesta
        monedas = {t: precio_actual(t)["moneda"] for t in hoy}
        resto = 0.0
    else:
        cot = cotizaciones_cartera(movs)
        hoy = {t: u * cot[t]["precio"] * cot[t]["cambio"] for t, u in unidades.items()}
        monedas = {t: cot[t]["moneda"] for t in hoy}
    series = {t: serie_en_euros(t, monedas[t]) for t in hoy}
    filas = [("Hoy", *[resto + sum(hoy.values())] * 3)]
    for etiqueta, anios in plazos:
        tramos = {t: nucleo.tramos_historicos(series[t], anios) for t in hoy}
        if not all(tramos.values()):
            break
        filas.append((etiqueta, *(resto + sum(v * tramos[t][i] for t, v in hoy.items())
                                  for i in range(3))))
    return filas, propuesta


def cifras(args):
    """Las dos tablas con números de la ficha de una empresa, calculadas, no de memoria."""
    t = args.activo if args.activo in almacen.activos() else None
    if t is None:
        raise nucleo.ErrorOperacion(f"No conozco {args.activo}. Mira activos.csv.")
    c = precio_actual(t)
    serie = serie_en_euros(t, c["moneda"])
    ultimo = max(serie)
    cambios = []
    for dias in (30, 182, 365):
        antes = [d for d in serie if d <= ultimo - timedelta(days=dias)]
        cambios.append(f"{(serie[ultimo] / serie[max(antes)] - 1) * 100:+.1f} %".replace(".", ",")
                       if antes else "sin datos")
    print("### Cómo se ha movido (en euros)\n\n| 1 mes | 6 meses | 1 año |\n|---|---|---|")
    print("| " + " | ".join(cambios) + " |\n")
    precio = f"{c['precio']:.3f}".replace(".", ",")
    print(f"Precio usado: {precio} {c['moneda']} ({c['hora']:%d/%m/%Y %H:%M}, hora de Madrid; "
          "puede ir con retraso).")
    filas, _ = proyeccion(almacen.leer_movimientos(), [("En 1 año", 1)], (t, 100.0))
    if len(filas) > 1:
        print("\n### 100 € a 1 año, según su pasado\n\n| Malo | Intermedio | Bueno |\n|---|---|---|")
        print("| " + " | ".join(eur(x) for x in filas[1][1:]) + " |\n")
        print("Son periodos pasados, con costes de compra; puede ir peor que el caso malo. "
              "Las empresas de esta lista son grandes porque les fue bien, así que su pasado "
              "suele verse mejor de lo esperable.")


def escenarios(args):
    """Qué habría pasado en periodos pasados con este importe. No registra nada."""
    p = perfil()
    ticker = buscar_activo(args.activo)
    if not (0 < args.importe < 1e9 and 0 < args.anios <= 50):
        raise ErrorOperacion("Indica un importe y un plazo mayores que cero.")
    c = precio_actual(ticker)
    serie = serie_en_euros(ticker, c["moneda"])
    tramos = nucleo.tramos_historicos(serie, args.anios)
    print(f"ESCENARIOS de {eur(args.importe)} en {ticker} ({almacen.activos()[ticker]['nombre']}) "
          f"a {args.anios:g} años")
    print(f"  Precio de partida: {c['precio']:.4f} {c['moneda']} · "
          f"{precios.aviso_antiguedad(c, ahora())}")
    if not tramos:
        print("  No hay historial suficiente para este plazo. Prueba con menos años.")
        return
    primero, ultimo = min(serie), max(serie)
    historia = (ultimo - primero).days / 365.25
    print(f"  Datos: cierres de Yahoo del {primero:%d/%m/%Y} al {ultimo:%d/%m/%Y} "
          f"({historia:.0f} años; solo {historia / args.anios:.1f} periodos sin solaparse)")
    compra = nucleo.calcular_compra(
        c["precio"], c["cambio"], c["en_euros"], p["comision"], args.importe,
        importe=args.importe,
        impuesto=float(almacen.activos()[ticker]["impuesto_compra"] or 0))
    for nombre, multiplo in zip(("Malo", "Intermedio", "Bueno"), tramos):
        venta = nucleo.calcular_venta(c["precio"] * multiplo, c["cambio"], c["en_euros"],
                                      p["comision"], compra["unidades"], todo=True)
        impuestos = nucleo.impuesto_ahorro(max(venta["importe_eur"] + compra["importe_eur"], 0))
        final = venta["importe_eur"] - impuestos
        print(f"  {nombre + ':':12}{eur(final)} tras costes e impuestos "
              f"({eur(final - args.importe)}; el precio se multiplicó por {multiplo:.2f})")
    _, caida = nucleo.variacion_y_caida([serie[d] for d in sorted(serie)])
    print(f"  Mayor caída vista: {caida * 100:.0f} % "
          f"({eur(args.importe)} habrían llegado a ser {eur(args.importe * (1 - caida))})")
    print("  Malo y bueno: 1 de cada 10 periodos pasados fue aún peor o mejor.")
    print("  Es lo que ya pasó; no es una predicción. No incluye dividendos de acciones sueltas.")


def diario_anotar(args):
    ticker = buscar_activo(args.activo)
    c, vara = precio_actual(ticker), precio_actual(BENCHMARK)
    numero = diario.anotar({
        "fecha_hora": ahora().isoformat(timespec="seconds"), "tipo": args.tipo, "activo": ticker,
        "noticia": args.noticia, "fuente": args.fuente, "efecto": args.efecto,
        "probabilidad": args.probabilidad, "precio_inicial": f"{c['precio']:.4f}",
        "moneda": c["moneda"], "precio_hora": c["hora"].isoformat(timespec="seconds"),
        "vwce_inicial": f"{vara['precio']:.4f}", "version_reglas": perfil()["version_reglas"]})
    print(f"Anotada la predicción {numero}: {ticker} «{args.efecto}» ({args.probabilidad} %) "
          f"desde {c['precio']:.4f} {c['moneda']}. {precios.aviso_antiguedad(c, ahora())}")


def diario_revisar(args):
    nuevas = diario.revisar(precios.cierres, ahora().date(), BENCHMARK)
    preds = {p["id"]: p for p in diario.predicciones()}
    for r in nuevas:
        p = preds[r["id"]]
        print(f"{p['activo']} a {r['plazo']} d: esperaba «{p['efecto']}», fue «{r['resultado']}» "
              f"({r['cambio_pct']} %) · {'acierto' if r['acierto'] == 'si' else 'fallo'}")
    print(f"Revisiones nuevas: {len(nuevas)}.")


def diario_casos(args):
    ticker = buscar_activo(args.activo)
    print(f"Casos parecidos ({ticker}, noticias de {args.tipo}):")
    for plazo, datos in diario.casos_parecidos(ticker, args.tipo).items():
        print(f"  a {plazo} días: {diario.frase_recuento(*datos)}")


def diario_informe(args):
    mes = args.mes or (ahora().date().replace(day=1) - timedelta(days=1)).isoformat()[:7]
    datetime.strptime(mes, "%Y-%m")
    carpeta = almacen.carpeta().parent / "informes" / "mensuales"
    ruta = carpeta / f"{mes}.md"
    if ruta.exists():
        raise ErrorOperacion(f"El informe de {mes} ya existe; no se reescribe.")
    cartera_neto = vwce_neto = None
    try:
        movs = cargar_movimientos()
        cartera_neto = resumen(movs)[0]["neto"]
        vwce_neto = benchmark(movs, perfil())["neto"]
    except (ErrorOperacion, SinPrecio) as error:
        print(f"⚠ Sin comparación con VWCE: {error}")
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta.write_text(diario.informe(mes, cartera_neto, vwce_neto, eur), encoding="utf-8")
    print(f"Informe guardado en informes/mensuales/{mes}.md")


def lista_precios(args):
    momento = ahora()
    for ticker, a in almacen.activos().items():
        try:
            c = precio_actual(ticker)
            print(f"{ticker:13} {c['precio']:10.4f} {c['moneda']} · {a['producto']}: "
                  f"{a['descripcion']} · {precios.aviso_antiguedad(c, momento)}")
        except SinPrecio as error:
            print(f"{ticker:13} SIN PRECIO · {error}")
    if almacen.leer_movimientos():
        informe_real(cargar_movimientos())


def anotar(args):
    glosario.anotar(args.termino, args.frase, args.explicacion, args.ejemplo, ahora().date())
    print(f"Glosario actualizado: {args.termino}")


def main(argv=None):
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="sim.py", description=__doc__)
    sub = parser.add_subparsers(dest="orden", required=True)
    for nombre, funcion in [("empezar", empezar), ("confirmar", confirmar),
                            ("cancelar", cancelar), ("cartera", cartera),
                            ("evolucion", evolucion), ("precios", lista_precios)]:
        sub.add_parser(nombre).set_defaults(funcion=funcion)
    for nombre, tipo in [("comprar", "compra"), ("vender", "venta")]:
        s = sub.add_parser(nombre)
        s.add_argument("activo")
        cuanto = s.add_mutually_exclusive_group(required=True)
        cuanto.add_argument("--importe", type=float, help="euros")
        cuanto.add_argument("--unidades", type=float)
        if tipo == "venta":
            cuanto.add_argument("--todo", action="store_true")
        s.set_defaults(funcion=lambda a, t=tipo: preparar(t, a))
    for nombre, tipo in [("ingresar", "ingreso"), ("retirar", "retirada")]:
        s = sub.add_parser(nombre)
        s.add_argument("importe", type=float, help="euros")
        s.set_defaults(funcion=lambda a, t=tipo: preparar_dinero(t, a))
    s = sub.add_parser("diario-anotar")
    s.add_argument("activo")
    s.add_argument("--tipo", required=True, choices=diario.TIPOS)
    s.add_argument("--efecto", required=True, choices=diario.EFECTOS)
    s.add_argument("--probabilidad", type=int, required=True)
    s.add_argument("--noticia", required=True)
    s.add_argument("--fuente", required=True)
    s.set_defaults(funcion=diario_anotar)
    sub.add_parser("diario-revisar").set_defaults(funcion=diario_revisar)
    s = sub.add_parser("diario-casos")
    s.add_argument("activo")
    s.add_argument("--tipo", required=True, choices=diario.TIPOS)
    s.set_defaults(funcion=diario_casos)
    s = sub.add_parser("diario-informe")
    s.add_argument("--mes", help="AAAA-MM (por defecto, el mes pasado)")
    s.set_defaults(funcion=diario_informe)
    s = sub.add_parser("cifras")
    s.add_argument("activo")
    s.set_defaults(funcion=cifras)
    s = sub.add_parser("escenarios")
    s.add_argument("activo")
    s.add_argument("--importe", type=float, required=True, help="euros")
    s.add_argument("--anios", type=float, default=5)
    s.set_defaults(funcion=escenarios)
    s = sub.add_parser("glosario")
    s.add_argument("termino")
    s.add_argument("frase")
    s.add_argument("--explicacion")
    s.add_argument("--ejemplo")
    s.set_defaults(funcion=anotar)
    if argv is None:
        argv = sys.argv[1:]
    args = parser.parse_args(["--help"] if argv == ["ayuda"] else argv)
    # Antes de escribir se descarga la última versión; al terminar se sube.
    estado, mensaje = sync.sincronizar()
    if estado == sync.CONFLICTO and args.orden != "cancelar":
        print(f"No se ha hecho: {mensaje}")
        return 1
    if estado == sync.SIN_CONEXION:
        print(f"⚠ {mensaje}")
    try:
        glosario.escribir(ahora().date())
        args.funcion(args)
    except (ErrorOperacion, SinPrecio, ValueError) as error:
        print(f"No se ha hecho: {error}")
        return 1
    finally:
        if sync.hay_cambios():
            estado, mensaje = sync.sincronizar()
            if estado != sync.OK:
                print(f"⚠ {mensaje}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
