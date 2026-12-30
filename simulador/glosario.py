"""Glosario: datos/glosario.json guarda la información y datos/glosario.md es lo que lees."""
from datetime import date

from simulador import almacen


def anotar(termino, frase, explicacion, ejemplo, hoy):
    datos = almacen.leer_json("glosario.json", {})
    clave = next((k for k in datos if k.casefold() == termino.casefold()), None)
    if clave is None:
        if not explicacion or not ejemplo:
            raise ValueError("Un concepto nuevo necesita --explicacion y --ejemplo.")
        clave = termino
        datos[clave] = {"explicacion": explicacion, "ejemplo": ejemplo, "usos": {}}
    # Una sola frase por día; las anteriores se conservan.
    datos[clave]["usos"].setdefault(hoy.isoformat(), frase)
    almacen.guardar_json("glosario.json", datos)
    escribir(hoy)


def escribir(hoy):
    datos = almacen.leer_json("glosario.json")
    if datos is None:
        return
    nuevos = [k for k, v in datos.items() if min(v["usos"]) == hoy.isoformat()]
    usados = [k for k in datos if k not in nuevos]
    lineas = ["# Glosario", ""]
    for titulo, claves in [("Conceptos nuevos", nuevos), ("Conceptos ya usados", usados)]:
        lineas += [f"## {titulo}", ""]
        for k in sorted(claves, key=_orden):
            v = datos[k]
            lineas += [f"### {k}", v["explicacion"], f"Ejemplo: {v['ejemplo']}"]
            lineas += [f"- {date.fromisoformat(d):%d/%m/%Y}: \"{v['usos'][d]}\""
                       for d in sorted(v["usos"])]
            lineas.append("")
    (almacen.carpeta() / "glosario.md").write_text("\n".join(lineas), encoding="utf-8")


def _orden(texto):
    return texto.casefold().translate(str.maketrans("áéíóúüñ", "aeiouun"))
