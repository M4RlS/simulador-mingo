"""Sincroniza datos/ e informes/ con GitHub (rama main). Nunca fuerza ni borra nada."""
import os
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETAS = ["datos", "informes"]

OK, SIN_CONEXION, CONFLICTO, DESACTIVADO = "ok", "sin_conexion", "conflicto", "desactivado"


def _git(raiz, *args, identidad=()):
    entorno = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    try:
        return subprocess.run(["git", *identidad, *args], cwd=raiz, env=entorno, timeout=60,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(args, 1, "", str(error))


def _activa(raiz):
    # Con AGENTE_DATOS (pruebas) los datos están en otra carpeta: no se sincroniza.
    if raiz == RAIZ:
        return False      # publicada en internet: no se sincroniza con GitHub
    return (raiz / ".git").exists() and _git(raiz, "remote", "get-url", "origin").returncode == 0


def _identidad(raiz):
    """Firma siempre con la dirección privada de GitHub, nunca con tu correo."""
    anterior = _git(raiz, "log", "-1", "--author=users.noreply.github.com",
                    "--format=%an%n%ae").stdout.split("\n")
    if len(anterior) < 2 or not anterior[1]:
        return None
    return ["-c", f"user.name={anterior[0]}", "-c", f"user.email={anterior[1]}"]


def _rutas(raiz):
    return [c for c in CARPETAS if (raiz / c).exists()]


def _contar(raiz, rango):
    salida = _git(raiz, "rev-list", "--count", rango).stdout.strip()
    return int(salida) if salida.isdigit() else 0


def hay_cambios(raiz=RAIZ):
    """¿Queda algo de este equipo sin subir?"""
    if not _activa(raiz):
        return False
    rutas = _rutas(raiz)
    sucio = rutas and _git(raiz, "status", "--porcelain", "--", *rutas).stdout.strip()
    return bool(sucio) or _contar(raiz, "origin/main..HEAD") > 0


def sincronizar(raiz=RAIZ):
    """Devuelve (estado, mensaje). Primero guarda, después descarga y al final sube."""
    if not _activa(raiz):
        return DESACTIVADO, "Sin sincronización."
    if _git(raiz, "branch", "--show-current").stdout.strip() != "main":
        return CONFLICTO, "La carpeta no está en la rama principal. Pide ayuda a Claude."
    identidad = _identidad(raiz)
    if identidad is None:
        return CONFLICTO, "No sé con qué firma guardar sin usar tu correo. Pide ayuda a Claude."

    rutas = _rutas(raiz)
    if rutas:
        _git(raiz, "add", "--", *rutas)
        if _git(raiz, "diff", "--cached", "--quiet", "--", *rutas).returncode == 1:
            r = _git(raiz, "commit", "-q", "-m", "Actualizar datos", "--", *rutas,
                     identidad=identidad)
            if r.returncode:
                return CONFLICTO, f"No se pudieron guardar los cambios: {r.stderr.strip()}"

    if _git(raiz, "fetch", "-q", "origin", "main").returncode:
        return SIN_CONEXION, ("No he podido conectar con GitHub. Tus cambios están guardados "
                              "en este equipo y se subirán más tarde.")

    if _contar(raiz, "HEAD..origin/main"):
        if _contar(raiz, "origin/main..HEAD") == 0:
            r = _git(raiz, "merge", "-q", "--ff-only", "origin/main")
        else:
            r = _git(raiz, "rebase", "-q", "origin/main", identidad=identidad)
            if r.returncode:
                _git(raiz, "rebase", "--abort")
        if r.returncode:
            return CONFLICTO, ("Este equipo y GitHub tienen cambios que chocan. No se ha borrado "
                               "nada. Antes de seguir, pídele a Claude que lo revise contigo.")

    if _contar(raiz, "origin/main..HEAD") and _git(raiz, "push", "-q", "origin", "main").returncode:
        return SIN_CONEXION, ("No he podido subir los cambios a GitHub. Están guardados en este "
                              "equipo y se volverá a intentar.")
    return OK, "Sincronizado con GitHub."
