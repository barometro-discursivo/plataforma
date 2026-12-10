"""Carga la matriz de codificación del semillero (Excel) en la base de datos.

Uso (desde la carpeta plataforma):

    python scripts/importar_matriz_semillero.py --archivo "<ruta al Excel>" --eleccion "Presidenciales 2026"

Con --variable, en lugar de cargar, imprime los textos para las variables secretas
BAROMETRO_PRUEBA_EJEMPLOS de Posit, con la que la versión publicada carga los
ejemplos sin que pasen por el repositorio público.

Se puede correr varias veces: los discursos ya cargados se omiten.
Las reglas de lectura están en nucleo/semillero.py.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nucleo import base_datos as bd  # noqa: E402
from nucleo import semillero  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archivo", required=True)
    ap.add_argument("--eleccion", required=True)
    ap.add_argument("--variable", action="store_true", help="imprime el texto para la variable secreta de Posit")
    a = ap.parse_args()

    bd.crear_tablas()
    eleccion = next((e for e in bd.elecciones_activas() if e["nombre"] == a.eleccion), None)
    if eleccion is None:
        sys.exit(f"No existe la elección {a.eleccion!r}. Cargue primero las candidaturas.")
    registros, omitidos = semillero.leer_matriz(a.archivo, bd.candidaturas_de(eleccion["id"]))
    for o in omitidos:
        print(f"  Omitido: {o}", file=sys.stderr)
    if a.variable:
        for nombre, valor in semillero.a_variables(registros).items():
            print(f"{nombre}\n{valor}\n")
        return
    for id_matriz, codigo, estado in semillero.cargar(registros, eleccion["id"]):
        print(f"  {id_matriz:<26} -> {codigo or '-'}  {estado}")


if __name__ == "__main__":
    main()
