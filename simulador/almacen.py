"""Lectura y escritura de la carpeta datos/."""
import csv
import json
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

CAMPOS = ["fecha_hora", "tipo", "ticker", "unidades", "precio_mercado", "moneda", "cambio",
          "precio_ejecucion", "comision", "coste_deslizamiento", "coste_divisa",
          "importe_eur", "precio_hora", "version_reglas"]


def carpeta():
    return Path(os.environ.get("AGENTE_DATOS") or RAIZ / "datos")


def leer_json(nombre, defecto=None):
    ruta = carpeta() / nombre
    if not ruta.exists():
        return defecto
    return json.loads(ruta.read_text(encoding="utf-8"))


def guardar_json(nombre, datos):
    carpeta().mkdir(parents=True, exist_ok=True)
    (carpeta() / nombre).write_text(
        json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def borrar(nombre):
    (carpeta() / nombre).unlink(missing_ok=True)


def leer_movimientos():
    ruta = carpeta() / "movimientos.csv"
    if not ruta.exists():
        return []
    with ruta.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def anadir_movimiento(mov):
    """Solo añade líneas: el historial nunca se reescribe."""
    carpeta().mkdir(parents=True, exist_ok=True)
    ruta = carpeta() / "movimientos.csv"
    nuevo = not ruta.exists()
    with ruta.open("a", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=CAMPOS, restval="")
        if nuevo:
            escritor.writeheader()
        escritor.writerow(mov)


def activos():
    ruta = RAIZ / "activos.csv"
    with ruta.open(encoding="utf-8", newline="") as f:
        return {a["ticker"]: a for a in csv.DictReader(f)}
