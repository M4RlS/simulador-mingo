"""Aspecto de la app: colores, tarjetas y gráficos."""
import html
import re

import altair as alt
import pandas as pd
import streamlit as st

# Colores comprobados para el fondo oscuro (también se distinguen con daltonismo).
TURQUESA, VIOLETA, NARANJA = "#00a893", "#9b6dff", "#e07b00"
PALETA = [TURQUESA, VIOLETA, NARANJA, "#e83e9c", "#338ced", "#0aac23", "#c28a00", "#eb6263"]
GRIS = "#66648c"
FONDO = "#0b0a1f"

CSS = """
<style>
/* Nunito: fuente redondeada y fácil de leer.
   Sin internet se usa Verdana, de Windows. */
@import url("https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800&display=swap");
.stApp, .stApp p, .stApp label, .stApp input, .stApp button, .stApp table,
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp .portada div, .stApp .tarjetas div {
  font-family: "Nunito", Verdana, sans-serif !important;}

/* Fondo: luces de colores que se mueven despacio. */
.stApp {background:
  radial-gradient(700px 500px at 15% 10%, #00e5c03d, transparent 70%),
  radial-gradient(700px 500px at 85% 25%, #8b3dff4d, transparent 70%),
  radial-gradient(700px 500px at 50% 95%, #ff8a0033, transparent 70%), #0b0a1f;
  background-size: 160% 160%; animation: luces 14s ease-in-out infinite alternate;}
@keyframes luces {
  0% {background-position: 0% 0%, 100% 0%, 50% 100%, 0 0;}
  50% {background-position: 100% 40%, 20% 60%, 0% 60%, 0 0;}
  100% {background-position: 40% 100%, 60% 0%, 100% 20%, 0 0;}}

/* Portada: borde de colores que gira. */
@property --giro {syntax: "<angle>"; initial-value: 0deg; inherits: false;}
.portada {border: 3px solid transparent; border-radius: 22px; padding: 26px 28px;
  margin-bottom: 22px; background:
  linear-gradient(#13112e, #13112e) padding-box,
  conic-gradient(from var(--giro), #00ffd0, #9b5cff, #ff9d00, #00ffd0) border-box;
  animation: girar 4s linear infinite, latido 3s ease-in-out infinite;}
@keyframes girar {to {--giro: 360deg;}}
@keyframes latido {
  0%, 100% {box-shadow: 0 0 18px #00ffd055;}
  50% {box-shadow: 0 0 42px #9b5cffaa;}}
.portada .titulo {font-size: 1.35rem; font-weight: 700; color: #fff;}
.portada .sub {color: #c3c0ee; margin-bottom: 16px;}
.portada .etiqueta {color: #ffc266; font-size: .95rem;}
.portada .grande {font-size: 4rem; font-weight: 700; line-height: 1.15;
  background: linear-gradient(90deg, #00ffd0, #b794ff, #ffb547, #00ffd0);
  background-size: 250% 100%; -webkit-background-clip: text; background-clip: text;
  color: transparent; animation: brillo 5s linear infinite;}
@keyframes brillo {to {background-position: -250% 0;}}

/* Tarjetas: entran desde abajo y se levantan al pasar el ratón. */
.tarjetas {display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 16px;}
.tarjeta {flex: 1 1 180px; background: #15132f; border: 2px solid #00ffd0;
  border-radius: 16px; padding: 14px 16px; box-shadow: 0 0 14px #00ffd040;
  animation: entrar .7s cubic-bezier(.2, 1.4, .4, 1) both;
  transition: transform .2s, box-shadow .2s;}
.tarjeta:nth-child(2) {border-color: #9b5cff; box-shadow: 0 0 14px #9b5cff50;
  animation-delay: .15s;}
.tarjeta:nth-child(3) {border-color: #ff9d00; box-shadow: 0 0 14px #ff9d0050;
  animation-delay: .3s;}
.tarjeta:hover {transform: translateY(-7px) scale(1.04); box-shadow: 0 10px 30px #9b5cff99;}
@keyframes entrar {from {opacity: 0; transform: translateY(30px) scale(.9);}}
.tarjeta .etiqueta {color: #c3c0ee; font-size: .9rem;}
.tarjeta .valor {font-size: 1.65rem; font-weight: 700;}
.sube {color: #3dff8f; text-shadow: 0 0 10px #3dff8f66;}
.baja {color: #ff6b81; text-shadow: 0 0 10px #ff6b8166;} .igual {color: #f3f2ff;}

/* Botones */
div[data-testid="stRadioGroup"] {gap: 10px; flex-wrap: wrap;}
label[data-testid="stRadioOption"] {background: #15132f; border: 2px solid #3d3874;
  border-radius: 999px; padding: 7px 15px; margin: 0;
  transition: transform .15s, border-color .15s, box-shadow .15s;}
label[data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) {
  display: none;}
label[data-testid="stRadioOption"]:hover {border-color: #00ffd0; transform: translateY(-3px);
  box-shadow: 0 0 16px #00ffd077;}
label[data-testid="stRadioOption"]:has(input:checked) {border-color: transparent;
  background: linear-gradient(90deg, #00c2a0, #7c3aed, #d96c00, #00c2a0);
  background-size: 300% 100%; animation: brillo 4s linear infinite;
  box-shadow: 0 0 18px #9b5cffaa;}
label[data-testid="stRadioOption"]:has(input:checked) p {color: #fff; font-weight: 700;
  text-shadow: 0 1px 3px #000a;}
.stButton button {border-radius: 999px; border: 2px solid #00ffd0; font-weight: 700;
  background: #15132f; box-shadow: 0 0 12px #00ffd055; transition: transform .15s, box-shadow .15s;}
.stButton button:hover {transform: translateY(-3px) scale(1.04); box-shadow: 0 0 26px #00ffd0bb;}
.stButton button:active {transform: scale(.96);}
.stButton button[data-testid="stBaseButton-primary"] {border: 0; color: #fff;
  background: linear-gradient(90deg, #00a88c, #7c3aed, #c76200, #00a88c);
  background-size: 300% 100%; animation: brillo 3s linear infinite;
  text-shadow: 0 1px 3px #000a; box-shadow: 0 0 20px #9b5cff99;}

/* Ordenador: toda la pantalla. */
[data-testid="stMainBlockContainer"] {max-width: 100%; padding: 2.5rem 3rem 4rem;}
/* Bocadillo de los códigos: al pasar el ratón o al tocar. */
.codigo {position: relative; color: #3dffd0; border-bottom: 1px dotted #3dffd0; cursor: help;}
.bocadillo {visibility: hidden; position: absolute; left: 0; bottom: calc(100% + 10px);
  z-index: 100; width: max-content; max-width: min(320px, 70vw); white-space: normal;
  text-align: left; background: #24204a; color: #f3f2ff; border: 2px solid #00ffd0;
  border-radius: 14px; padding: 10px 14px; font-size: .9rem; line-height: 1.4;
  box-shadow: 0 8px 24px #000a;}
.bocadillo::after {content: ""; position: absolute; top: 100%; left: 14px;
  border: 8px solid transparent; border-top-color: #00ffd0;}
.codigo:hover .bocadillo, .codigo:focus .bocadillo {visibility: visible;}

/* Móvil: menos márgenes, letras más pequeñas y una cosa debajo de otra. */
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] {padding: 3rem .8rem 3rem;}
  .portada {padding: 16px; border-radius: 18px;}
  .portada .grande {font-size: 2.7rem;}
  .tarjeta {flex-basis: 100%; padding: 10px 14px;}
  .tarjeta .valor {font-size: 1.4rem;}
  div[data-testid="stRadioGroup"] {gap: 7px;}
  label[data-testid="stRadioOption"] {padding: 5px 11px;}
  .stApp h1 {font-size: 1.6rem;} .stApp h2 {font-size: 1.35rem;} .stApp h3 {font-size: 1.15rem;}
  /* En el móvil el bocadillo sale abajo, para que no se corte. */
  .bocadillo {position: fixed; left: 12px; right: 12px; bottom: 12px; width: auto; max-width: none;}
  .bocadillo::after {display: none;}
  /* Las tablas anchas se deslizan de lado en vez de salirse. */
  .stMarkdown table {display: block; overflow-x: auto; max-width: 100%; font-size: .8rem;}
  .stMarkdown table td:not(:first-child), .stMarkdown table th:not(:first-child) {
    white-space: nowrap; padding: 6px 8px;}}

/* Si Windows tiene desactivadas las animaciones, se respetan. */
@media (prefers-reduced-motion: reduce) {
  .stApp, .portada, .portada .grande, .tarjeta, .stButton button,
  label[data-testid="stRadioOption"] {animation: none !important; transition: none !important;}}
</style>
"""


def estilo():
    st.markdown(CSS, unsafe_allow_html=True)


def con_bocadillos(texto, activos):
    """Pone un bocadillo a cada código de producto de un texto en Markdown."""
    fichas = {}
    for ticker, a in activos.items():
        isin = len(ticker) == 12 and "." not in ticker
        clase = ("ISIN: código de 12 caracteres, como un DNI del producto." if isin
                 else "Ticker: nombre corto con el que aparece en la bolsa.")
        ficha = (a["producto"], a["descripcion"], a["nombre"], clase)
        fichas[ticker] = fichas[ticker.split(".")[0]] = ficha
        if a["producto"] == "Acción":     # las empresas también por su nombre
            fichas[a["nombre"].split(" (")[0].removeprefix("Banco ")] = (*ficha[:3], f"Ticker: {ticker.split('.')[0]}")
    codigos = "|".join(re.escape(c) for c in sorted(fichas, key=len, reverse=True))
    # Las direcciones de los enlaces se dejan como están.
    patron = re.compile(rf"(\]\([^)]*\))|`({codigos})`|(?<![\w./-])({codigos})(?![\w/-]|\.\w)")

    def cambiar(m):
        if m[1]:
            return m[1]
        codigo = m[2] or m[3]
        tipo, que, nombre, clase = (html.escape(x) for x in fichas[codigo])
        return (f'<span class="codigo" tabindex="0">{codigo}<span class="bocadillo">'
                f'<b>{tipo} · {que}</b><br>{nombre}<br><i>{clase}</i></span></span>')

    # El texto puede traer cosas de webs: su HTML no se interpreta.
    return patron.sub(cambiar, texto.replace("<", "&lt;"))


def adaptar_recomendacion(texto, tienes, falta, comprado):
    """Ajusta el texto fijo de una recomendación a lo que ya se ha hecho.
    tienes y falta son códigos cortos; comprado indica si ya hay alguna operación."""
    hechos = [c for c in tienes if c not in falta]
    lineas = []
    for linea in texto.split("\n"):
        if linea.startswith("| **Comprar** |"):
            continue                       # lo sustituye la tabla calculada
        if linea.endswith("| Comprar |") and any(f"`{c}`" in linea for c in hechos):
            linea = linea.removesuffix("Comprar |") + "Ya lo tienes ✅ |"
        lineas.append(linea)
    partes = re.split(r"(?m)^(?=## )", "\n".join(lineas))
    plan = [p for p in partes if comprado and p.startswith("## Los 6 puntos")]
    return "".join(p for p in partes if p not in plan), "".join(plan)


def signo(x):
    """Clase de color y flecha: el color nunca va solo."""
    if x >= 0.005:
        return "sube", "▲ "
    if x <= -0.005:
        return "baja", "▼ "
    return "igual", ""


def tarjetas(lista):
    """lista de (etiqueta, valor, clase de color)."""
    html = "".join(f'<div class="tarjeta"><div class="etiqueta">{e}</div>'
                   f'<div class="valor {c}">{v}</div></div>' for e, v, c in lista)
    st.markdown(f'<div class="tarjetas">{html}</div>', unsafe_allow_html=True)


def portada(valor=None):
    cifra = (f'<div class="etiqueta">Tu dinero vale ahora</div>'
             f'<div class="grande">{valor}</div>') if valor else ""
    st.markdown(f'<div class="portada"><div class="titulo">📈 Mi simulador de inversión</div>'
                f'<div class="sub">Dinero ficticio, precios reales. Para aprender.</div>{cifra}'
                '</div>', unsafe_allow_html=True)


def _fecha():
    return alt.X("Fecha:T", title=None, axis=alt.Axis(format="%d/%m/%y", grid=False,
                                                      tickCount=6, labelOverlap=True))


def grafico_precio(tabla, moneda):
    """tabla con columnas Fecha y Precio."""
    cerca = alt.selection_point(nearest=True, on="pointerover", fields=["Fecha"], empty=False)
    base = alt.Chart(tabla).encode(x=_fecha())
    eje_y = alt.Y("Precio:Q", title=moneda, scale=alt.Scale(zero=False))
    ayuda = [alt.Tooltip("Fecha:T", format="%d/%m/%Y"), alt.Tooltip("texto:N", title="Precio")]
    linea = base.mark_line(color=TURQUESA, strokeWidth=2).encode(y=eje_y)
    puntos = base.mark_point(size=90, filled=True, color=TURQUESA).encode(
        y=eje_y, opacity=alt.condition(cerca, alt.value(1), alt.value(0)))
    regla = base.mark_rule(color=GRIS).encode(
        opacity=alt.condition(cerca, alt.value(0.7), alt.value(0)), tooltip=ayuda
    ).add_params(cerca)
    st.altair_chart((linea + regla + puntos).properties(height=300), width="stretch")


def grafico_evolucion(tabla):
    """tabla con Fecha y una columna por serie."""
    nombres = ["Tu cartera", "Solo VWCE", "Dinero aportado"]
    largo = tabla.melt("Fecha", nombres, var_name="Serie", value_name="Euros")
    base = alt.Chart(largo).encode(
        x=_fecha(),
        y=alt.Y("Euros:Q", title="euros", scale=alt.Scale(zero=False)),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=nombres,
                                                   range=[TURQUESA, VIOLETA, NARANJA]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=[alt.Tooltip("Fecha:T", format="%d/%m/%Y"), "Serie:N",
                 alt.Tooltip("Euros:Q", format=".2f")])
    st.altair_chart((base.mark_line(strokeWidth=2) + base.mark_point(size=60, filled=True))
                    .properties(height=320), width="stretch")


def grafico_proyeccion(tabla):
    """tabla con Cuándo y una columna por escenario."""
    nombres = ["Bueno", "Intermedio", "Malo"]
    largo = tabla.melt("Cuándo", nombres, var_name="Escenario", value_name="Euros")
    base = alt.Chart(largo).encode(
        x=alt.X("Cuándo:O", sort=None, title=None, axis=alt.Axis(labelOverlap=True)),
        y=alt.Y("Euros:Q", title="euros", scale=alt.Scale(zero=False)),
        color=alt.Color("Escenario:N", scale=alt.Scale(domain=nombres,
                                                       range=[TURQUESA, VIOLETA, NARANJA]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["Cuándo:O", "Escenario:N", alt.Tooltip("Euros:Q", format=".2f")])
    st.altair_chart((base.mark_line(strokeWidth=2) + base.mark_point(size=60, filled=True))
                    .properties(height=320), width="stretch")


def grafico_reparto(partes, orden):
    """partes: lista de (nombre, euros). El color depende del producto, no de su tamaño."""
    tabla = pd.DataFrame(partes, columns=["Dónde", "Euros"])
    tabla = tabla[tabla["Euros"] > 0.005]
    if tabla.empty:
        return
    total = tabla["Euros"].sum()
    tabla["Peso"] = [f"{v / total:.0%}" for v in tabla["Euros"]]
    tabla["Leyenda"] = tabla["Dónde"] + " · " + tabla["Peso"]
    colores = [GRIS if d == "Sin invertir" else PALETA[orden.index(d) % len(PALETA)]
               for d in tabla["Dónde"]]
    anillo = alt.Chart(tabla).mark_arc(innerRadius=70, cornerRadius=4, stroke=FONDO,
                                       strokeWidth=2).encode(
        theta="Euros:Q",
        color=alt.Color("Leyenda:N",
                        scale=alt.Scale(domain=list(tabla["Leyenda"]), range=colores),
                        legend=alt.Legend(title=None, labelLimit=320)),
        tooltip=["Dónde:N", alt.Tooltip("Euros:Q", format=".2f"), "Peso:N"])
    st.altair_chart(anillo.properties(height=260), width="stretch")
