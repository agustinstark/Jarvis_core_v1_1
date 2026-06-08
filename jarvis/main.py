"""
main.py — Entry point de JARVIS Core.

Uso:
    python3 -m jarvis                    # bucle interactivo
    python3 -m jarvis --sin-voz          # solo texto
    python3 -m jarvis --selftest         # corre tests del Core
    python3 -m jarvis --db ruta.db       # BD alternativa
"""

from __future__ import annotations

import argparse
import logging
import sys

from jarvis.core.jarvis_core import JarvisCore
from jarvis.voice.voice_manager import hablar


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="jarvis", description="JARVIS Core v1.0")
    p.add_argument("--sin-voz", action="store_true", help="Arranca sin TTS.")
    p.add_argument("--selftest", action="store_true", help="Corre tests del Core.")
    p.add_argument("--db", default="jarvis.db", help="Ruta de la BD SQLite.")
    p.add_argument(
        "--demo",
        action="store_true",
        help="Ejecuta una secuencia de comandos de demostración y sale.",
    )
    return p.parse_args()


def _selftest() -> int:
    """
    Tests de integración. Usa BD en memoria para no contaminar jarvis.db.
    Cada test instancia un Core nuevo para evitar acoplamiento de estado.
    """
    import io
    from contextlib import redirect_stdout

    casos = [
        ("hola",                "Hola"),
        ("estado",              "JARVIS Core :: ONLINE"),
        ("ayuda",               "Comandos disponibles"),
        ("zonas",               "Zonas del búnker"),
        ("estado seguridad",    "Estado de seguridad"),
        ("alerta rojo",         "rojo"),
        ("alerta verde",        "verde"),
        ("lockdown",            "LOCKDOWN"),
        ("cámaras",             "Cámaras registradas"),
        ("simular",             "[SIMULADO]"),
        ("proyectos",           "No hay proyectos"),
        ("crear proyecto mark50 Mark 50 specifications", "creado"),
        ("drones",              "Drones"),
        ("armaduras",           "Catálogo de armaduras"),
        ("armadura mark 42",    "Mark 42"),
        ("diseñar armadura prototipo", "guardada"),
        ("plano MK-42",         "Plano generado"),
        ("listar planos",       "MK-42.svg"),
        ("voz",                 "desactivada"),
        ("salir",               "__EXIT__"),
    ]

    # Capturar prints de hablar() para que no inunden el test
    buffer = io.StringIO()
    fallos = 0

    for entrada, esperado in casos:
        try:
            with redirect_stdout(buffer):
                core = JarvisCore(db_path=":memory:", con_voz=False)
                resp = core.process_command(entrada)
                if entrada != "salir":
                    core.shutdown()
        except Exception as e:
            print(f"[FAIL] {entrada!r} lanzó excepción: {e}")
            fallos += 1
            continue

        ok = esperado.lower() in resp.lower()
        marca = "ok " if ok else "FAIL"
        if not ok:
            print(f"[{marca}] {entrada!r} -> {resp[:80]!r} (esperado: {esperado!r})")
        else:
            print(f"[{marca}] {entrada!r}")
        if not ok:
            fallos += 1

    if fallos:
        print(f"\n{fallos} tests fallaron.")
    else:
        print(f"\nTodos los {len(casos)} tests pasaron.")
    return fallos


def _demo(core: JarvisCore) -> None:
    """Secuencia guiada de comandos para enseñar el sistema."""
    secuencia = [
        "hola",
        "estado",
        "armaduras",
        "armadura mark 42",
        "diseñar armadoria prototipo-x",
        "plano MK-42",
        "listar planos",
        "cámaras",
        "simular",
        "alerta amarillo",
        "estado seguridad",
        "lockdown",
        "desbloquear 0000",
        "drones",
        "despegar DRONE-01",
        "estado drone DRONE-01",
        "aterrizar DRONE-01",
        "proyectos",
        "crear proyecto reactor-arc Mejoras del reactor",
        "tareas reactor-arc",
        "agregar tarea reactor-arc Calibrar paladio",
        "salir",
    ]
    for cmd in secuencia:
        print(f"\n>>> {cmd}")
        resp = core.process_command(cmd)
        print(resp)
        if resp == "__EXIT__":
            break


def main() -> int:
    args = _parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    if args.selftest:
        return _selftest()

    core = JarvisCore(db_path=args.db, con_voz=not args.sin_voz)

    if args.demo:
        _demo(core)
        core.shutdown()
        return 0

    hablar("JARVIS Core iniciado. Di 'ayuda' para ver comandos.")
    try:
        while True:
            try:
                cmd = input("Tu: ")
            except EOFError:
                print()
                hablar("Entrada finalizada. Apagando.")
                break
            except KeyboardInterrupt:
                print()
                raise
            resp = core.process_command(cmd)
            print(resp)
            if resp == "__EXIT__":
                break
    except KeyboardInterrupt:
        hablar("Apagando sistemas. Hasta luego.")
    finally:
        core.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
