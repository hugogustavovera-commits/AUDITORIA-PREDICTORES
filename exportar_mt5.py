"""
Exporta velas desde MT5 al MISMO formato de CSV que usa el sistema (separador ';', decimal ',').

    python exportar_mt5.py --activo XAU                 # H1 y H4 (5 años) + M5
    python exportar_mt5.py --activo BTC --carpeta datos

Requiere MT5 abierto y con el historial descargado (en MT5: Herramientas > Opciones > Graficos >
'Max. de barras en el grafico' alto, y desplazarse en un grafico H1 hacia atras para que descargue historia).
"""
import argparse
from pathlib import Path
import pandas as pd
import config as C

N = {"H1": 50000, "H4": 12500, "M5": 50000, "M15": 50000}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--activo", required=True, choices=list(C.ACTIVOS))
    ap.add_argument("--carpeta", default=".")
    ap.add_argument("--tfs", default="H1,H4,M5")
    a = ap.parse_args()
    import MetaTrader5 as mt5
    if not mt5.initialize():
        raise SystemExit(f"No se pudo conectar con MT5: {mt5.last_error()}")
    cfg = C.ACTIVOS[a.activo]
    mt5.symbol_select(cfg["simbolo_mt5"], True)
    si = mt5.symbol_info(cfg["simbolo_mt5"])
    if si: print(f"Simbolo {cfg['simbolo_mt5']}: point = {si.point}  (en config.py 'punto' debe ser igual) | digits = {si.digits}")
    tfs = {"M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4}
    for tf in a.tfs.split(","):
        r = mt5.copy_rates_from_pos(cfg["simbolo_mt5"], tfs[tf], 1, N[tf])      # solo velas cerradas
        if r is None or len(r) == 0:
            print(f"{tf}: sin datos ({mt5.last_error()})"); continue
        d = pd.DataFrame(r)
        out = pd.DataFrame({
            "fecha": pd.to_datetime(d["time"], unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S+00:00"),
            "apertura": d["open"], "maximo": d["high"], "minimo": d["low"], "cierre": d["close"],
            "volumen_ticks": d["tick_volume"], "spread": d["spread"], "volumen_real": d["real_volume"]})
        f = Path(a.carpeta) / f"{cfg['simbolo_csv']}_{tf}.csv"
        out.to_csv(f, sep=";", decimal=",", index=False)
        print(f"{tf}: {len(out)} velas  {out.fecha.iloc[0][:10]} -> {out.fecha.iloc[-1][:10]}  ->  {f}")


if __name__ == "__main__":
    main()
