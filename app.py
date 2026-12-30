"""App visual del simulador. Se abre con doble clic en 'Abrir app.bat'."""
import contextlib
import io
from argparse import Namespace
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

import sim
from simulador import almacen, glosario, nucleo, precios, sync, visual

ERRORES = (nucleo.ErrorOperacion, precios.SinPrecio, ValueError)

st.set_page_config(page_title="Mi simulador de inversión", page_icon="📈", layout="wide")


def ejecutar(funcion, *args):
    """Llama al simulador y devuelve lo que habría escrito en pantalla."""
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        funcion(*args)
    return salida.getvalue()


@st.cache_data(ttl=60, show_spinner="Pidiendo precios…")
def datos_cartera(_movimientos, huella):
    r, cot = sim.resumen(_movimientos)
    try:
        vara, error_vara = sim.benchmark(_movimientos, sim.perfil()), None
    except ERRORES as error:
        vara, error_vara = None, str(error)
    return r, cot, vara, error_vara, sim.ahora()


@st.cache_data(ttl=300, show_spinner="Preparando el gráfico…")
def datos_evolucion(_movimientos, huella):
    return sim.serie_evolucion(_movimientos)


@st.cache_data(ttl=600, show_spinner="Cargando el historial…")
def datos_historial(ticker):
    serie = precios.cierres(ticker, date(2000, 1, 1))
    return sorted(serie.items())


PERIODOS = {"1 semana": 7, "1 mes": 30, "6 meses": 182, "1 año": 365, "2 años": 730,
            "5 años": 1826, "Todo": None, "📅 Elegir fecha": "fecha"}


# (título, valor de la columna "producto" en activos.csv, explicación)
TIPOS = [
    ("📦 Fondos indexados", "Fondo indexado",
     "Cesta que copia un índice. Puedes pasar el dinero a otro fondo sin pagar impuestos en ese momento."),
    ("🧺 ETF", "ETF",
     "Cesta que copia un índice y se compra como una acción. Al venderlo pagas por la ganancia."),
    ("🏢 Acciones", "Acción",
     "Un trocito de una sola empresa. Puede subir o caer mucho más que una cesta."),
]


def de_tipo(tickers, producto):
    lista = almacen.activos()
    return [t for t in tickers if lista[t]["producto"] == producto]


def porcentaje(x):
    return f"{x * 100:+.1f} %".replace(".", ",")


def historial(ticker, moneda, importe=None):
    """Gráfico del precio desde la fecha que se elija."""
    st.markdown("#### 📊 Cómo se ha movido su precio")
    try:
        datos = datos_historial(ticker)
    except ERRORES as error:
        st.warning(f"No puedo mostrar el historial. {error}")
        return
    if len(datos) < 2:
        st.warning("La fuente gratuita no tiene historial suficiente de este producto.")
        return
    primero, ultimo = datos[0][0], datos[-1][0]
    eleccion = st.radio("Desde cuándo", list(PERIODOS), index=3, horizontal=True,
                        key="periodo")
    dias = PERIODOS[eleccion]
    if dias == "fecha":
        inicio = st.date_input("Fecha de inicio", value=max(primero, ultimo - timedelta(days=365)),
                               min_value=primero, max_value=ultimo, format="DD/MM/YYYY",
                               key=f"fecha_{ticker}")
    elif dias is None:
        inicio = primero
    else:
        inicio = ultimo - timedelta(days=dias)
    tramo = [(d, v) for d, v in datos if d >= inicio]
    if len(tramo) < 2:
        st.info("Elige una fecha anterior: hacen falta al menos dos días de precios.")
        return
    if inicio < primero:
        st.caption(f"Solo hay datos desde el {primero:%d/%m/%Y}.")
    tabla = pd.DataFrame(tramo, columns=["Fecha", "Precio"])
    tabla["texto"] = [f"{v:.2f} {moneda}".replace(".", ",") for v in tabla["Precio"]]
    cambio, caida = nucleo.variacion_y_caida([v for _, v in tramo])
    clase, flecha = visual.signo(cambio)
    visual.tarjetas([("Cambio en este periodo", flecha + porcentaje(cambio), clase),
                     ("Mayor caída por el camino", porcentaje(-caida), "baja" if caida else "igual"),
                     ("Último cierre", tabla["texto"].iloc[-1], "igual")])
    visual.grafico_precio(tabla, moneda)
    texto = (f"Del {tramo[0][0]:%d/%m/%Y} al {tramo[-1][0]:%d/%m/%Y}. ")
    if importe:
        texto += (f"{sim.eur(importe)} puestos al principio serían {sim.eur(importe * (1 + cambio))}, "
                  "sin contar comisiones ni impuestos. ")
    if moneda != "EUR":
        texto += f"El precio está en {moneda}: falta el efecto del cambio a euros. "
    st.caption(texto + "Es lo que ya pasó; no dice lo que pasará.")


def recargar(mensaje=None, fiesta=False):
    st.cache_data.clear()
    st.session_state["fiesta"] = fiesta
    st.session_state["mensaje"] = mensaje
    st.rerun()


def sincronizar():
    st.session_state["sync"] = (*sync.sincronizar(), sim.ahora())
    return st.session_state["sync"][0]


def al_dia():
    """Se llama antes de registrar algo: descarga lo último de GitHub."""
    if sincronizar() == sync.CONFLICTO:
        raise nucleo.ErrorOperacion(st.session_state["sync"][1])


def nombre(ticker):
    a = almacen.activos()[ticker]
    return f"{a['descripcion']} · {a['nombre']} ({ticker})"


def pantalla_inicio():
    p = sim.perfil()
    st.subheader("Todavía no has empezado")
    st.write(f"Arrancarás con **{sim.eur(p['capital_inicial'])}** ficticios y "
             f"**{sim.eur(p['aportacion_mensual'])}** más cada mes. "
             "Al empezar queda fijada la fecha de inicio de tu experimento.")
    if st.button("Empezar mi simulación", type="primary"):
        try:
            al_dia()
            recargar(ejecutar(sim.empezar, None))
        except ERRORES as error:
            st.error(str(error))


def tarjeta_producto(ticker, cantidad, c, lotes, momento):
    valor = cantidad * c["precio"] * c["cambio"]
    coste = sum(l[1] for l in lotes)
    with st.container(border=True):
        st.markdown(f"**{nombre(ticker)}**")
        st.metric("Vale ahora", sim.eur(valor), sim.eur(valor - coste))
        st.caption(f"{cantidad:g} participaciones · te costaron {sim.eur(coste)} · "
                   f"{precios.aviso_antiguedad(c, momento)}")


def elegir_producto(tickers):
    """Primero el tipo de inversión y después el producto. Solo ofrece tipos con algo."""
    tipos = {titulo: (producto, texto) for titulo, producto, texto in TIPOS
             if de_tipo(tickers, producto)}
    titulo = st.radio("Tipo de inversión", list(tipos), horizontal=True, key="tipo_inversion")
    producto, texto = tipos[titulo]
    st.caption(texto)
    return st.selectbox("Qué", de_tipo(tickers, producto), format_func=nombre,
                        key=f"que_{producto}")


def pestana_cartera(movs, cot, r):
    st.write(f"**Efectivo sin invertir:** {sim.eur(nucleo.efectivo(movs))}")
    lotes, _ = nucleo.fifo(movs)
    unidades = nucleo.unidades_en_cartera(movs)
    if nucleo.efectivo(movs) >= 5:
        st.warning(f"Tu regla es tenerlo todo invertido y hay {sim.eur(nucleo.efectivo(movs))} "
                   "parados. Mira «Recomendaciones».")
    if not unidades:
        st.info("Aún no has comprado nada. Ve al apartado «Comprar o vender».")
    momento = sim.ahora()
    # En ordenador van lado a lado; en el móvil Streamlit las apila solo.
    izquierda, derecha = st.columns(2, gap="large") if unidades else (st.container(),) * 2
    with izquierda:
        donde_esta(cot, movs, lotes, unidades, momento)
    with derecha:
        dinero_real(r)


def donde_esta(cot, movs, lotes, unidades, momento):
    if unidades:
        orden = list(almacen.activos())
        st.markdown("#### 🍩 Dónde está tu dinero")
        visual.grafico_reparto(
            [(t, u * cot[t]["precio"] * cot[t]["cambio"]) for t, u in unidades.items()]
            + [("Sin invertir", nucleo.efectivo(movs))], orden)
    for titulo, producto, _ in TIPOS:
        suyos = de_tipo(unidades, producto)
        if not suyos:
            continue
        total = sum(unidades[x] * cot[x]["precio"] * cot[x]["cambio"] for x in suyos)
        st.markdown(f"#### {titulo} · {sim.eur(total)}")
        for ticker in suyos:
            tarjeta_producto(ticker, unidades[ticker], cot[ticker], lotes[ticker], momento)


def dinero_real(r):
    st.subheader("Si fuera dinero real")
    filas = [("Dinero aportado (menos lo retirado)", r["aportado"]), ("Valor actual", r["valor_actual"]),
             ("Ganancia o pérdida bruta", r["bruta"]),
             ("Costes (pagados + vender hoy)", -r["costes"]),
             ("Impuestos estimados si vendieras hoy", -r["impuestos"]),
             ("Resultado neto", r["neto"])]
    st.table(pd.DataFrame([(a, sim.eur(b)) for a, b in filas], columns=["Concepto", "Importe"])
             .set_index("Concepto"))
    st.caption("Orientativo. No es asesoramiento financiero ni fiscal.")


def pestana_operar(movs):
    orden = almacen.leer_json("pendiente.json")
    if orden:
        caduca = (datetime.fromisoformat(orden["fecha_hora"])
                  + timedelta(minutes=sim.CADUCIDAD_MIN))
        if sim.ahora() > caduca:
            almacen.borrar("pendiente.json")
            st.warning("La orden anterior caducó sin confirmarse. Prepárala de nuevo.")
            orden = None
    if orden and orden["tipo"] in ("compra", "venta"):
        hora = datetime.fromisoformat(orden["precio_hora"]).astimezone(precios.MADRID)
        with st.container(border=True):
            st.subheader(f"¿Confirmas esta {orden['tipo']}?")
            st.markdown(f"**{nombre(orden['ticker'])}**")
            st.write(f"Precio: {orden['precio_mercado']:.4f} {orden['moneda']} "
                     f"(del {hora:%d/%m/%Y a las %H:%M}, hora de Madrid; puede ir con retraso)")
            st.write(f"Participaciones: {orden['unidades']:g}")
            comision = sim.perfil()["comision"]
            if orden["comision"] - comision > 0.005:
                st.write("Impuesto de compra de acciones españolas: "
                         f"{sim.eur(orden['comision'] - comision)}")
                comision_vista = comision
            else:
                comision_vista = orden["comision"]
            st.write(f"Comisión: {sim.eur(comision_vista)} · deslizamiento: "
                     f"{sim.eur(orden['coste_deslizamiento'])} · cambio de divisa: "
                     f"{sim.eur(orden['coste_divisa'])}")
            verbo = "Pagarías" if orden["tipo"] == "compra" else "Recibirías"
            st.metric(verbo, sim.eur(abs(orden["importe_eur"])))
            st.caption(f"Válida hasta las {caduca:%H:%M}. Todavía no se ha registrado nada.")
            si, no = st.columns(2)
            if si.button("Sí, confirmar", type="primary", width="stretch"):
                try:
                    al_dia()
                    ejecutar(sim.confirmar, None)
                    recargar(f"Registrada la {orden['tipo']}.", fiesta=True)
                except ERRORES as error:
                    st.error(str(error))
            if no.button("No, cancelar", width="stretch"):
                ejecutar(sim.cancelar, None)
                recargar("Orden cancelada. No se ha registrado nada.")
        historial(orden["ticker"], orden["moneda"], abs(orden["importe_eur"]))
        if orden["tipo"] == "compra":
            st.markdown("#### 🔮 Cómo podría verse en el futuro lo que inviertas")
            estimacion(movs, (orden["ticker"], abs(orden["importe_eur"])), "orden_", con_boton=False)
        return

    accion = st.radio("Qué quieres hacer", ["Comprar", "Vender"], horizontal=True)
    if accion == "Comprar":
        saldo = nucleo.efectivo(movs)
        st.write(f"Tienes **{sim.eur(saldo)}** para gastar.")
        ticker = elegir_producto(list(almacen.activos()))
        importe = st.number_input("Cuántos euros (comisión incluida)", min_value=0.0,
                                  step=10.0, value=0.0)
        argumentos = Namespace(activo=ticker, importe=importe, unidades=None, todo=False)
        tipo = "compra"
    else:
        tengo = nucleo.unidades_en_cartera(movs)
        if not tengo:
            st.info("No tienes nada que vender.")
            return
        ticker = elegir_producto(list(tengo))
        todo = st.checkbox("Venderlo todo")
        importe = st.number_input("Cuántos euros", min_value=0.0, step=10.0, value=0.0,
                                  disabled=todo)
        argumentos = Namespace(activo=ticker, importe=None if todo else importe,
                               unidades=None, todo=todo)
        tipo = "venta"
    if st.button("Ver resumen antes de decidir"):
        try:
            ejecutar(sim.preparar, tipo, argumentos)
            st.rerun()
        except ERRORES as error:
            st.error(str(error))


def panel_dinero(movs):
    orden = almacen.leer_json("pendiente.json")
    if orden and orden["tipo"] not in ("ingreso", "retirada"):
        orden = None
    if orden and sim.ahora() - datetime.fromisoformat(orden["fecha_hora"]) > timedelta(
            minutes=sim.CADUCIDAD_MIN):
        almacen.borrar("pendiente.json")
        orden = None
    with st.expander("💶 Añadir o retirar dinero", expanded=bool(orden)):
        saldo = nucleo.efectivo(movs)
        if orden:
            cantidad = abs(orden["importe_eur"])
            entra = orden["tipo"] == "ingreso"
            st.write(f"¿Confirmas {'añadir' if entra else 'retirar'} **{sim.eur(cantidad)}**? "
                     f"Tu efectivo pasará de {sim.eur(saldo)} a "
                     f"{sim.eur(saldo + orden['importe_eur'])}.")
            si, no = st.columns(2)
            if si.button("Sí, confirmar", type="primary", width="stretch", key="dinero_si"):
                try:
                    al_dia()
                    ejecutar(sim.confirmar, None)
                    recargar("Dinero añadido." if entra else "Dinero retirado.", fiesta=entra)
                except ERRORES as error:
                    st.error(str(error))
            if no.button("No, cancelar", width="stretch", key="dinero_no"):
                ejecutar(sim.cancelar, None)
                recargar("Cancelado. No se ha registrado nada.")
            return
        accion = st.radio("Movimiento", ["Añadir", "Retirar"], horizontal=True)
        st.caption(f"Puedes retirar como máximo tu efectivo sin invertir: {sim.eur(saldo)}. "
                   "Para sacar más, vende primero.")
        cantidad = st.number_input("Euros", min_value=0.0, step=10.0, value=0.0,
                                   key="dinero_importe")
        if st.button("Continuar", key="dinero_continuar"):
            tipo = "ingreso" if accion == "Añadir" else "retirada"
            try:
                ejecutar(sim.preparar_dinero, tipo, Namespace(importe=cantidad))
                st.rerun()
            except ERRORES as error:
                st.error(str(error))


def pestana_evolucion(movs):
    try:
        filas = datos_evolucion(movs, str(movs))
    except ERRORES as error:
        st.warning(f"No puedo dibujar la evolución porque falta un dato. {error}")
        return
    tabla = pd.DataFrame(filas, columns=["Fecha", "Dinero aportado", "Tu cartera", "Solo VWCE"])
    if len(tabla) < 2:
        st.info("El gráfico aparecerá cuando haya al menos dos días de datos.")
    else:
        visual.grafico_evolucion(tabla)
        with st.expander("Ver los números en tabla"):
            st.dataframe(tabla, hide_index=True, width="stretch", column_config={
                "Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})
    st.caption("Valor a precio de cierre, antes de costes de venta e impuestos. "
               "El día de hoy es provisional.")


# unidad: (nombre en singular, en plural, años que dura, máximo que se ofrece, valor inicial)
UNIDADES = {"Semanas": ("semana", "semanas", 7 / 365.25, 12, 8),
            "Meses": ("mes", "meses", 1 / 12, 24, 12),
            "Años": ("año", "años", 1, 10, 5)}


def estimacion(movs, prueba, clave="", con_boton=True):
    """Gráfico y tabla de lo que pasó en periodos pasados, llevado al futuro."""
    unidad = st.radio("Ver en", list(UNIDADES), index=2, horizontal=True, key=f"{clave}unidad")
    uno, varios, anios, maximo, inicial = UNIDADES[unidad]
    cuantos = st.slider(f"Cuántas filas ({varios})", 1, maximo, inicial,
                        key=f"{clave}cuantos_{unidad}")
    huella = f"{movs}{unidad}{cuantos}{prueba}"
    pulsado = not con_boton or st.button("Actualizar estimación", type="primary")
    guardada = st.session_state.get(f"{clave}proyeccion")
    # Se calcula al pedirlo y se repite solo si cambia algo.
    if (con_boton and pulsado) or (guardada[0] != huella if guardada else not con_boton):
        plazos = [(f"En {n} {uno if n == 1 else varios}", n * anios)
                  for n in range(1, cuantos + 1)]
        try:
            with st.spinner("Repasando el historial de precios…"):
                st.session_state[f"{clave}proyeccion"] = (
                    huella, sim.proyeccion(movs, plazos, prueba), sim.ahora())
        except ERRORES as error:
            st.error(str(error))
    anterior, resultado, cuando = st.session_state.get(f"{clave}proyeccion", (None, None, None))
    if anterior == huella:
        filas, propuesta = resultado
        if len(filas) < 2:
            st.warning("No hay historial o dinero suficiente para estimarlo.")
        else:
            if propuesta:
                st.info("Aún no has comprado nada: esto estima tu efectivo invertido según tu "
                        "regla (60 % fondo mundial, 40 % monetario), ya restadas las comisiones.")
            tabla = pd.DataFrame(filas, columns=["Cuándo", "Malo", "Intermedio", "Bueno"])
            if len(filas) - 1 < cuantos:
                st.info(f"El historial solo alcanza hasta «{filas[-1][0].lower()}».")
            if any(almacen.activos()[x]["producto"] == "Acción"
                   for x in ([prueba[0]] if prueba else nucleo.unidades_en_cartera(movs))):
                st.warning("Ojo con las acciones: son empresas que han llegado a ser grandes, "
                           "y su pasado suele verse mucho mejor de lo que cabe esperar.")
            grafico, numeros = st.columns([3, 2], gap="large")
            with grafico:
                visual.grafico_proyeccion(tabla)
            for columna in ["Malo", "Intermedio", "Bueno"]:
                tabla[columna] = tabla[columna].map(sim.eur)
            with numeros:
                st.table(tabla.set_index("Cuándo"))
            st.caption(f"Calculado el {cuando:%d/%m/%Y a las %H:%M}, antes de costes de venta "
                       "e impuestos y sin aportaciones futuras. Es lo que pasó en otros "
                       "periodos, no una predicción: puede ir peor que el caso malo. El "
                       "historial es corto y de años buenos, así que puede salir optimista.")


def pestana_recomendaciones(movs, cot):
    st.markdown("#### 🔮 Cómo podría ir tu dinero")
    prueba = None
    if st.radio("Qué estimar", ["Mi cartera", "Cualquier producto"], horizontal=True,
                key="que_estimar") == "Cualquier producto":
        ticker = elegir_producto(list(almacen.activos()))
        prueba = (ticker, st.number_input("Con cuántos euros", min_value=0.0, step=10.0,
                                          value=100.0, key="estimar_euros"))
    estimacion(movs, prueba)

    st.markdown("#### 💡 Recomendaciones")
    hechas = sorted((almacen.carpeta() / "recomendaciones").glob("*.md"), reverse=True)
    if not hechas:
        st.info("Todavía no hay ninguna. Pídesela a Claude: «qué me recomiendas».")
        return
    elegida = st.selectbox("Recomendación del día", hechas, format_func=lambda i: i.stem)
    if elegida != hechas[0] or cot is None:
        st.caption("Texto tal como se escribió ese día; no tiene en cuenta lo que has hecho después.")
        texto_con_codigos(elegida)
        return
    tienes, falta = que_queda(movs, cot)
    comprado = any(m["tipo"] in ("compra", "venta") for m in movs)
    texto, plan = visual.adaptar_recomendacion(elegida.read_text(encoding="utf-8"),
                                               tienes, falta, comprado)
    markdown_con_codigos(texto)
    if plan:
        with st.expander("Por qué se propuso este reparto (texto escrito antes de tus compras)"):
            markdown_con_codigos(plan)


def que_queda(movs, cot):
    """Tabla viva de lo que falta por invertir según las reglas. Devuelve (tienes, falta)."""
    unidades = nucleo.unidades_en_cartera(movs)
    valores = {t: u * cot[t]["precio"] * cot[t]["cambio"] for t, u in unidades.items()}
    saldo = nucleo.efectivo(movs)
    compras = nucleo.pendiente(valores, saldo, sim.REPARTO)
    lista = almacen.activos()
    st.markdown("#### ✅ Qué te queda por hacer")
    if not any(compras.values()):
        st.success("Todo tu dinero está invertido. Ahora no hay nada que comprar.")
    else:
        st.info(f"Tienes {sim.eur(saldo)} sin invertir. Esto es lo que falta para seguir tu regla.")
    filas = [(f"{lista[t]['nombre']} ({t.split('.')[0]})", sim.eur(valores.get(t, 0)),
              f"Comprar {sim.eur(v)}" if v else
              ("Ya hecho ✅" if t in valores else "Nada ahora"))
             for t, v in compras.items()]
    st.table(pd.DataFrame(filas, columns=["Producto", "Ya tienes", "Qué hacer"])
             .set_index("Producto"))
    otros = [lista[t]["nombre"] for t in unidades if t not in compras]
    if otros:
        st.caption("Además tienes, fuera del reparto: " + ", ".join(otros) + ".")
    st.caption("Calculado con lo que tienes ahora. La comisión va incluida en cada compra.")
    return ([t.split(".")[0] for t in unidades],
            [t.split(".")[0] for t, v in compras.items() if v])


def markdown_con_codigos(texto):
    st.markdown(visual.con_bocadillos(texto, almacen.activos()), unsafe_allow_html=True)


def texto_con_codigos(ruta):
    markdown_con_codigos(ruta.read_text(encoding="utf-8"))


def pestana_noticias():
    informes = sorted((almacen.RAIZ / "informes").glob("*.md"), reverse=True)
    if not informes:
        st.info("Las noticias todavía no están disponibles: llegarán con la tarea "
                "programada en la nube (fase 3).")
        return
    elegido = st.selectbox("Informe", informes, format_func=lambda i: i.stem)
    texto_con_codigos(elegido)


def pestana_empresas():
    """Desplegable de empresas; cada una abre su ficha. Las nuevas de activos.csv salen solas."""
    lista = almacen.activos()
    ticker = st.selectbox("Empresa", de_tipo(lista, "Acción"), index=None, key="empresa",
                          format_func=lambda t: lista[t]["nombre"],
                          placeholder="Elige una empresa")
    if not ticker:
        st.info("Elige una empresa para ver sus noticias del mes, un resumen y una perspectiva.")
        return
    ruta = almacen.carpeta() / "empresas" / f"{ticker}.md"
    if ruta.exists():
        st.markdown(ruta.read_text(encoding="utf-8"))
    else:
        st.info("Esta empresa todavía no tiene ficha. Pídesela a Claude.")


def pestana_texto(archivo):
    ruta = almacen.carpeta() / archivo
    if ruta.exists():
        st.markdown(ruta.read_text(encoding="utf-8"))
    else:
        st.info("Todavía no hay nada aquí.")


def resumen_dinero(r, vara, error_vara, hora):
    """La portada y las tarjetas con tu dinero. Solo salen en «Mi cartera»."""
    visual.portada(sim.eur(r["valor_actual"]))
    clase, flecha = visual.signo(r["neto"])
    lista = [("💰 Has puesto", sim.eur(r["aportado"]), "igual"),
             ("🏁 Resultado neto si vendieras", flecha + sim.eur(r["neto"]), clase)]
    if vara:
        dif = r["neto"] - vara["neto"]
        clase, flecha = visual.signo(dif)
        lista.append(("⚖️ Frente a comprar solo VWCE", flecha + sim.eur(dif), clase))
    visual.tarjetas(lista)
    if not vara:
        st.warning(f"Comparación con VWCE no disponible: {error_vara}")
    st.caption(f"Consultado a las {hora:%H:%M}. Los precios gratuitos llegan con unos "
               "15 minutos de retraso.")


def principal():
    visual.estilo()
    if "sync" not in st.session_state:      # al abrir: descarga lo último
        with st.spinner("Sincronizando con GitHub…"):
            sincronizar()
    glosario.escribir(sim.ahora().date())

    if not almacen.leer_movimientos():
        visual.portada()
        pantalla_inicio()
        return

    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        movs = sim.cargar_movimientos()    # apunta las aportaciones que ya toquen

    r = cot = vara = error_vara = hora = None
    fallo = None
    try:
        r, cot, vara, error_vara, hora = datos_cartera(movs, str(movs))
    except ERRORES as error:
        fallo = f"No puedo calcular tu resultado porque falta un precio. {error}"

    def mi_cartera():
        if r:
            resumen_dinero(r, vara, error_vara, hora)
            pestana_cartera(movs, cot, r)

    # Un selector con memoria: las pestañas de Streamlit volvían solas a la primera.
    secciones = {
        "💼 Mi cartera": mi_cartera,
        "🛒 Comprar o vender": lambda: pestana_operar(movs),
        "📈 Evolución": lambda: pestana_evolucion(movs),
        "💡 Recomendaciones": lambda: pestana_recomendaciones(movs, cot),
        "📰 Noticias": pestana_noticias,
        "🏢 Empresas": pestana_empresas,
        "📖 Glosario": lambda: pestana_texto("glosario.md"),
        "📋 Reglas": lambda: pestana_texto("reglas.md"),
    }
    seccion = st.radio("Sección", list(secciones), horizontal=True, key="seccion",
                       label_visibility="collapsed")
    panel_dinero(movs)
    if st.button("🔄 Actualizar precios"):
        st.session_state.pop("sync", None)
        recargar()

    if sync.hay_cambios() and st.session_state["sync"][0] == sync.OK:
        sincronizar()
    estado, aviso, cuando = st.session_state["sync"]
    if estado == sync.OK:
        st.caption(f"☁️ Sincronizado con GitHub a las {cuando:%H:%M}.")
    elif estado != sync.DESACTIVADO:
        st.warning(aviso)
    if st.session_state.get("mensaje"):
        st.success(st.session_state.pop("mensaje"))
    if st.session_state.pop("fiesta", False):
        st.balloons()      # celebración al confirmar
    if salida.getvalue():
        st.info(salida.getvalue())
    if fallo:
        st.warning(fallo)
    st.divider()
    secciones[seccion]()


try:
    principal()
except ERRORES as error:
    st.error(str(error))
