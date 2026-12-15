"""
TODO EN UNO: descarga los CSV de MT5, entrena y muestra la prediccion, desde un solo programa.

    python todo.py                       -> abre un menu (lo mas facil)
    python todo.py --activo XAU --modo rapido
    python todo.py --activo AMBOS --modo completo

Modos:
    completo   = descargar CSV + entrenar + prediccion        (1 vez por semana / mes)
    rapido     = descargar CSV + prediccion                   (uso diario)
    ver        = solo prediccion                              (sin descargar)
    vivo       = prediccion en vivo (se actualiza sola; Ctrl+C para salir)
    verificar  = compara predicciones guardadas con lo que paso

Si todavia no existe el modelo de un activo, lo entrena solo.
Requiere MT5 abierto y conectado (excepto con --fuente csv).
"""
import argparse, subprocess, sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ACTIVOS = ["XAU", "BTC"]
MODOS = {
    "1": ("completo",  "Descargar CSV + entrenar + ver prediccion  (1 vez por semana)"),
    "2": ("rapido",    "Descargar CSV + ver prediccion             (uso diario)"),
    "3": ("ver",       "Solo ver prediccion                        (sin descargar)"),
    "4": ("vivo",      "Prediccion en vivo                         (Ctrl+C para salir)"),
    "5": ("verificar", "Verificar predicciones guardadas"),
}


def correr(args, titulo):
    print(f"\n>>> {titulo}")
    r = subprocess.run([sys.executable, *args], cwd=AQUI)
    if r.returncode != 0:
        print(f"\n[!] Fallo: {titulo} (codigo {r.returncode}). Se detiene este activo.")
        return False
    return True


def ejecutar(activo, modo, fuente):
    modelo = AQUI / "modelos" / f"{activo}.joblib"
    if modo in ("completo", "rapido") and fuente == "mt5":
        if not correr(["exportar_mt5.py", "--activo", activo], f"[{activo}] Descargando CSV desde MT5"):
            return
    if modo == "completo" or not modelo.exists():
        if not modelo.exists() and modo != "completo":
            print(f"\n[{activo}] No existe el modelo: se entrena primero.")
        if not correr(["entrenar.py", "--activo", activo, "--datos", "."], f"[{activo}] Entrenando"):
            return
    if modo == "verificar":
        correr(["predictor.py", "--activo", activo, "--fuente", fuente, "--datos", ".", "--verificar"],
               f"[{activo}] Verificando predicciones")
    elif modo == "vivo":
        try:
            correr(["predictor.py", "--activo", activo, "--fuente", "mt5", "--vivo"], f"[{activo}] Prediccion en vivo")
        except KeyboardInterrupt:
            print("\nFin.")
    else:
        correr(["predictor.py", "--activo", activo, "--fuente", fuente, "--datos", ".", "--log"],
               f"[{activo}] Prediccion")


def menu():
    print("=" * 62)
    print("   PREDICTOR  -  todo en uno")
    print("=" * 62)
    print("Activo:\n  1) XAU (oro)\n  2) BTC\n  3) Ambos")
    a = input("Elegi (1-3): ").strip()
    activos = {"1": ["XAU"], "2": ["BTC"], "3": ACTIVOS}.get(a)
    if not activos:
        raise SystemExit("Opcion no valida.")
    print("\nQue queres hacer:")
    for k, (_, d) in MODOS.items():
        print(f"  {k}) {d}")
    m = input("Elegi (1-5): ").strip()
    if m not in MODOS:
        raise SystemExit("Opcion no valida.")
    return activos, MODOS[m][0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--activo", choices=ACTIVOS + ["AMBOS"])
    ap.add_argument("--modo", choices=[v[0] for v in MODOS.values()])
    ap.add_argument("--fuente", default="mt5", choices=["mt5", "csv"], help="csv = prueba sin MT5")
    a = ap.parse_args()
    if a.activo and a.modo:
        activos, modo = (ACTIVOS if a.activo == "AMBOS" else [a.activo]), a.modo
    else:
        activos, modo = menu()
    if modo == "vivo" and len(activos) > 1:
        raise SystemExit("El modo vivo se usa con un activo a la vez (abri una consola por activo).")
    for act in activos:
        ejecutar(act, modo, a.fuente)
    print("\nListo.")


if __name__ == "__main__":
    main()
