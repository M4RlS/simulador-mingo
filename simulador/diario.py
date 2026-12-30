"""Diario de predicciones: se anota antes, se revisa después y nunca se reescribe."""
import csv
from datetime import date, timedelta

from simulador import almacen

UMBRALES = {1: 0.5, 7: 1.5, 30: 3.0}      # % a 1, 7 y 30 días (reglas, versión 1.3)
EFECTOS = ["sube", "baja", "sin cambio"]
TIPOS = ["tipos", "inflacion", "empleo-pib", "resultados", "empresa", "geopolitica"]
MINIMO_CASOS = 30

CAMPOS = ["id", "fecha_hora", "tipo", "activo", "noticia", "fuente", "efecto", "probabilidad",
          "precio_inicial", "moneda", "precio_hora", "vwce_inicial", "version_reglas"]
CAMPOS_REVISION = ["id", "plazo", "fecha_precio", "precio_final", "cambio_pct", "vwce_pct",
                   "resultado", "acierto"]


def _leer(nombre):
    ruta = almacen.carpeta() / nombre
    if not ruta.exists():
        return []
    with ruta.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _anadir(nombre, campos, fila):
    """Solo añade líneas."""
    almacen.carpeta().mkdir(parents=True, exist_ok=True)
    ruta = almacen.carpeta() / nombre
    nuevo = not ruta.exists()
    with ruta.open("a", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        if nuevo:
            escritor.writeheader()
        escritor.writerow(fila)


def predicciones():
    return _leer("diario.csv")


def revisiones():
    return _leer("revisiones.csv")


def clasificar(cambio_pct, plazo):
    umbral = UMBRALES[plazo]
    if cambio_pct > umbral:
        return "sube"
    if cambio_pct < -umbral:
        return "baja"
    return "sin cambio"


def anotar(dato):
    """dato: todos los CAMPOS menos el id. Devuelve el id."""
    if dato["efecto"] not in EFECTOS:
        raise ValueError("El efecto debe ser: " + ", ".join(EFECTOS))
    if dato["tipo"] not in TIPOS:
        raise ValueError("El tipo debe ser: " + ", ".join(TIPOS))
    if not 1 <= int(dato["probabilidad"]) <= 99:
        raise ValueError("La probabilidad va de 1 a 99: nada es seguro.")
    if not dato["noticia"].strip() or not dato["fuente"].strip():
        raise ValueError("Hacen falta la noticia y su fuente.")
    antes = predicciones()
    for p in antes:
        if (p["activo"] == dato["activo"] and p["fecha_hora"][:10] == dato["fecha_hora"][:10]
                and p["noticia"].casefold() == dato["noticia"].casefold()):
            raise ValueError("Esa predicción ya está anotada hoy; no se reescribe.")
    numero = len(antes) + 1
    _anadir("diario.csv", CAMPOS, {**dato, "id": numero})
    return numero


def revisar(cierres, hoy, benchmark="VWCE.DE"):
    """cierres(ticker, desde) -> {fecha: precio}. Anota las revisiones que ya se pueden hacer."""
    hechas = {(r["id"], r["plazo"]) for r in revisiones()}
    series, nuevas, todas = {}, [], predicciones()
    if todas:
        desde = date.fromisoformat(todas[0]["fecha_hora"][:10]) - timedelta(days=10)
    for p in todas:
        inicio = date.fromisoformat(p["fecha_hora"][:10])
        for plazo in UMBRALES:
            objetivo = inicio + timedelta(days=plazo)
            if (p["id"], str(plazo)) in hechas or objetivo >= hoy:
                continue
            for t in (p["activo"], benchmark):
                if t not in series:
                    series[t] = cierres(t, desde)
            # Primer cierre ya terminado desde el día objetivo (fines de semana incluidos).
            dias = sorted(d for d in series[p["activo"]]
                          if objetivo <= d < hoy and d <= objetivo + timedelta(days=7))
            if not dias:
                continue
            dia = dias[0]
            final = series[p["activo"]][dia]
            cambio = (final / float(p["precio_inicial"]) - 1) * 100
            vara = [d for d in series[benchmark] if d <= dia]
            vwce = ((series[benchmark][max(vara)] / float(p["vwce_inicial"]) - 1) * 100
                    if vara else None)
            resultado = clasificar(cambio, plazo)
            fila = {"id": p["id"], "plazo": plazo, "fecha_precio": dia.isoformat(),
                    "precio_final": f"{final:.4f}", "cambio_pct": f"{cambio:.2f}",
                    "vwce_pct": "" if vwce is None else f"{vwce:.2f}",
                    "resultado": resultado, "acierto": "si" if resultado == p["efecto"] else "no"}
            _anadir("revisiones.csv", CAMPOS_REVISION, fila)
            nuevas.append(fila)
    return nuevas


def recuento(filas):
    """(revisadas, aciertos, aciertos que habría tenido decir siempre «sin cambio»)."""
    return (len(filas), sum(r["acierto"] == "si" for r in filas),
            sum(r["resultado"] == "sin cambio" for r in filas))


def casos_parecidos(activo, tipo):
    """Revisiones de predicciones del mismo tipo de noticia y producto, por plazo."""
    ids = {p["id"] for p in predicciones() if p["activo"] == activo and p["tipo"] == tipo}
    hechas = [r for r in revisiones() if r["id"] in ids]
    return {plazo: recuento([r for r in hechas if r["plazo"] == str(plazo)]) for plazo in UMBRALES}


def decimal(x):
    return f"{x:g}".replace(".", ",")


def frase_recuento(n, aciertos, sin_cambio):
    if n < MINIMO_CASOS:
        return f"{n} caso{'' if n == 1 else 's'}: muestra insuficiente (hacen falta {MINIMO_CASOS})"
    return (f"{n} casos: acerté {aciertos} ({aciertos / n * 100:.0f} %); diciendo siempre "
            f"«sin cambio» habrían sido {sin_cambio} ({sin_cambio / n * 100:.0f} %)")


def informe(mes, cartera_neto=None, vwce_neto=None, euros=str):
    """Texto del informe del mes 'AAAA-MM': revisiones cuyo precio final cae en ese mes."""
    preds = {p["id"]: p for p in predicciones()}
    del_mes = [r for r in revisiones() if r["fecha_precio"].startswith(mes)]
    lineas = [f"# Informe mensual {mes}", "",
              "Dinero ficticio. Orientativo. Acertar una vez no demuestra que la noticia fuera la "
              "causa: coincidir no es causar.", "", "## Aciertos por plazo", ""]
    for plazo in UMBRALES:
        filas = [r for r in del_mes if r["plazo"] == str(plazo)]
        lineas.append(f"- **A {plazo} día{'s' if plazo > 1 else ''}** (se mueve más de "
                      f"{decimal(UMBRALES[plazo])} %): {frase_recuento(*recuento(filas))}.")
    for titulo, marca in [("Aciertos", "si"), ("Fallos", "no")]:
        lineas += ["", f"## {titulo}", ""]
        suyas = [r for r in del_mes if r["acierto"] == marca]
        lineas += [f"- {preds[r['id']]['activo']} a {r['plazo']} d: esperaba "
                   f"«{preds[r['id']]['efecto']}» ({preds[r['id']]['probabilidad']} %) y fue "
                   f"«{r['resultado']}» ({r['cambio_pct'].replace('.', ',')} %; VWCE "
                   f"{r['vwce_pct'].replace('.', ',') or 'sin dato'} %). "
                   f"{preds[r['id']]['noticia']}" for r in suyas] or ["- Ninguno."]
    lineas += ["", "## Frente a comprar solo VWCE", ""]
    if cartera_neto is None or vwce_neto is None:
        lineas.append("Sin datos suficientes para comparar.")
    else:
        lineas.append(f"Resultado neto de tu cartera: {euros(cartera_neto)}. Solo VWCE: "
                      f"{euros(vwce_neto)}. Diferencia: {euros(cartera_neto - vwce_neto)}.")
    lineas += ["", "## Cambios propuestos (máximo 3)", "",
               "Ninguno todavía. Ninguna regla cambia sin tu aprobación."]
    return "\n".join(lineas) + "\n"
