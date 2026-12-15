"""
PREDICTOR EN VIVO (informativo: NO envia ordenes).

    python predictor.py --activo BTC --fuente mt5 --vivo          # se actualiza en cada vela M5 cerrada
    python predictor.py --activo BTC --fuente mt5                 # una sola lectura
    python predictor.py --activo BTC --fuente csv --datos .       # prueba sin MT5 (usa los CSV)
    python predictor.py --activo BTC --fuente csv --hasta "2026-06-01 12:00"   # como estaba el panel en esa vela
    python predictor.py --activo BTC --fuente mt5 --verificar     # compara predicciones guardadas con lo que paso

Que muestra: rangos probables (p10/p50/p90 + maximo/minimo probable) a 1-2-4-6h, probabilidad de tocar +-1 ATR,
alerta de volatilidad y un veredicto direccional que SOLO dice "señal" si la validacion de entrenar.py lo respaldo.
Las predicciones se recalculan al cierre de cada vela H1 (con la que se entreno); en cada M5 se actualiza el
precio y su posicion dentro de las bandas.
"""
import argparse, json, time
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
import config as C
import common as K


# ------------------------------------------------------------------ datos
def obtener(fuente, activo, datos, hasta=None):
    if fuente == "mt5":
        h1, h4 = K.cargar_mt5(activo, "H1", 2500), K.cargar_mt5(activo, "H4", 1500)
        m5 = K.cargar_mt5(activo, "M5", 3)
    else:
        h1, h4 = K.cargar_csv(activo, "H1", datos), K.cargar_csv(activo, "H4", datos)
        try: m5 = K.cargar_csv(activo, "M5", datos)
        except FileNotFoundError: m5 = h1
    if hasta is not None:
        t = pd.Timestamp(hasta, tz="UTC")
        h1, m5 = h1[h1.index <= t], m5[m5.index <= t + pd.Timedelta(hours=1)]
        if len(m5) == 0: m5 = h1          # no hay M5 tan atras: se usa el cierre H1
    return h1, h4, m5


# ------------------------------------------------------------- prediccion
def predecir(paq, h1, h4):
    X = K.build(h1, h4)
    fila = X.iloc[[-1]]
    if fila[paq["feats"]].isna().any(axis=None):
        raise SystemExit("Faltan velas para calcular las variables (pedi mas historial).")
    c0, a = float(h1.c.iloc[-1]), float(K.atr(h1).iloc[-1])
    atrp = float(fila["h1_atr_pct"].iloc[0])
    r = dict(ts=fila.index[0], precio=c0, atr=a, atr_pct=atrp,
             pct_vol=float(np.searchsorted(paq["atr_pct_hist"], atrp) / len(paq["atr_pct_hist"])), rangos={}, barreras={})
    for H, m in paq["rangos"].items():
        P = m.predict(fila)
        b = P["gb"][0]
        r["rangos"][H] = dict(lo=c0 * np.exp(b[0]), med=c0 * np.exp(b[1]), hi=c0 * np.exp(b[2]),
                              minimo=c0 * (1 + P["mae10"][0]), maximo=c0 * (1 + P["mfe90"][0]))
    V = paq["validacion"]
    for W, m in paq["barreras"].items():
        pa, pu, _ = m.predict(fila)
        thr = m.umbral[0]
        pasa = thr is not None and abs(pu[0] - 0.5) >= thr
        r["barreras"][W] = dict(pa=float(pa[0]), pu=float(pu[0]), pasa_umbral=bool(pasa))
    r["direccion_validada"] = bool(V.get("valida") and V.get("direccion_con_ventaja"))
    r["rangos_validados"] = bool(V.get("valida") and V.get("rangos_confiables"))
    return r


def panel(r, paq, activo):
    V = paq["validacion"]
    L = []
    L.append("=" * 78)
    L.append(f"PREDICTOR {activo}  |  vela H1 cerrada: {r['ts']:%Y-%m-%d %H:%M}  |  precio {r['precio']:,.2f}  |  ATR {r['atr_pct']*100:.2f}%")
    L.append("=" * 78)
    if V.get("valida"):
        cov = [x["cobertura"] * 100 for x in V["rangos"].values()]
        L.append(f"Validacion (examen {V['test_desde'][:10]} a {V['test_hasta'][:10]}): cobertura de rangos {min(cov):.0f}-{max(cov):.0f}% (objetivo 80%)")
    else:
        L.append(f"Validacion: NO DISPONIBLE ({V.get('motivo')})")
    alertas = []
    if not r["rangos_validados"]: alertas.append("Los rangos NO pasaron la validacion: no confiar en ellos.")
    if activo != "BTC" and r["ts"].dayofweek == 4 and r["ts"].hour >= 16:
        alertas.append("CIERRE SEMANAL CERCA: los horizontes de 4-6h pueden cruzar el cierre del mercado; rangos poco fiables.")
    if r["pct_vol"] >= 0.99:
        alertas.append(f"VOLATILIDAD MUY ALTA (percentil {r['pct_vol']*100:.2f} de la historia): el modelo casi no tiene casos parecidos; rangos orientativos.")
    for x in alertas: L.append("ALERTA: " + x)
    L.append("")
    L.append("RANGO PROBABLE (banda 10-90 calibrada = ~80% de probabilidad de caer dentro)")
    L.append(f"{'Horizonte':>10s}{'Minimo prob.':>15s}{'p10':>12s}{'p50':>12s}{'p90':>12s}{'Maximo prob.':>15s}")
    for H, x in r["rangos"].items():
        L.append(f"{str(H)+'h':>10s}{x['minimo']:>15,.2f}{x['lo']:>12,.2f}{x['med']:>12,.2f}{x['hi']:>12,.2f}{x['maximo']:>15,.2f}")
    L.append("  (minimo/maximo prob. = extremos que el precio NO deberia superar el 90% de las veces dentro de la ventana)")
    L.append("")
    paso = r["atr"]
    L.append(f"BARRERAS +-1 ATR  (+-{paso:,.2f} = +-{r['atr_pct']*100:.2f}% desde {r['precio']:,.2f})")
    L.append(f"{'Ventana':>8s}{'Toca alguno':>13s}{'Sube 1ro':>10s}{'Baja 1ro':>10s}{'Ninguno':>10s}")
    for W, b in r["barreras"].items():
        L.append(f"{str(W)+'h':>8s}{b['pa']*100:>12.0f}%{b['pa']*b['pu']*100:>9.0f}%{b['pa']*(1-b['pu'])*100:>9.0f}%{(1-b['pa'])*100:>9.0f}%")
    L.append("  ('Toca alguno' es la parte fiable. 'Sube 1ro / Baja 1ro' es informativo salvo que haya ventaja validada.)")
    L.append("")
    if r["direccion_validada"]:
        sesgos = [f"{W}h: {'ALCISTA' if b['pu']>0.5 else 'BAJISTA'}" for W, b in r["barreras"].items() if b["pasa_umbral"]]
        L.append("VEREDICTO: " + (("SESGO " + " | ".join(sesgos)) if sesgos else "SIN VENTAJA HOY (ninguna ventana supera el umbral de confianza)"))
    else:
        L.append("VEREDICTO DIRECCIONAL: SIN VENTAJA ESTADISTICA VALIDADA. No hay señal de direccion; usar solo rangos y volatilidad.")
    L.append(f"(modelo entrenado {paq['entrenado_en']} con datos hasta {paq['datos_hasta'][:16]})")
    return "\n".join(L)


# --------------------------------------------------------------------- log
def log_path(activo): return Path(f"predicciones_{activo}.csv")


def guardar_log(r, activo):
    row = dict(ts=r["ts"].isoformat(), precio=r["precio"], atr=r["atr"], atr_pct=r["atr_pct"])
    for H, x in r["rangos"].items(): row.update({f"lo{H}": x["lo"], f"med{H}": x["med"], f"hi{H}": x["hi"]})
    for W, b in r["barreras"].items(): row.update({f"pa{W}": b["pa"], f"pu{W}": b["pu"]})
    f = log_path(activo)
    if f.exists():
        d = pd.read_csv(f)
        if row["ts"] in set(d["ts"]): return
        d = pd.concat([d, pd.DataFrame([row])])
    else:
        d = pd.DataFrame([row])
    d.to_csv(f, index=False)
    Path(f"ultima_prediccion_{activo}.json").write_text(json.dumps(row, indent=1))


def verificar(activo, fuente, datos):
    """Compara predicciones guardadas con lo ocurrido. Busca cada vela FUTURA por su hora (no por posicion),
    asi los cierres de mercado (XAU) no falsean el resultado: si falta alguna vela de la ventana, se descarta."""
    f = log_path(activo)
    if not f.exists():
        print("No hay predicciones guardadas todavia. Deja corriendo --vivo y vuelve en unos dias."); return
    L = pd.read_csv(f, parse_dates=["ts"])
    h1, _, _ = obtener(fuente, activo, datos)
    idx = {t: i for i, t in enumerate(h1.index)}
    c, hi_, lo_ = h1.c.values, h1.h.values, h1.l.values
    hora = pd.Timedelta(hours=1)
    print(f"Predicciones guardadas: {len(L)} ({L.ts.min():%Y-%m-%d} -> {L.ts.max():%Y-%m-%d})\n")
    print(f"{'Horizonte':>10s}{'n':>7s}{'cobertura real banda 10-90':>30s}   (objetivo ~80%)")
    for H in C.HORIZONTES:
        ok, n = 0, 0
        for _, r in L.iterrows():
            j = idx.get(r.ts + H * hora)
            if j is None: continue
            n += 1; ok += r[f"lo{H}"] <= c[j] <= r[f"hi{H}"]
        print(f"{str(H)+'h':>10s}{n:>7d}{(ok/n*100 if n else float('nan')):>29.1f}%" + ("   <- muestra chica (<30), no concluyente" if n < 30 else ""))
    print(f"\n{'Ventana':>10s}{'n':>7s}{'toca real':>11s}{'toca pred':>11s}{'sube 1ro real':>15s}{'sube 1ro pred':>15s}")
    for W in C.VENTANAS:
        toca, pa, up, pu, n, nr = 0, [], 0, [], 0, 0
        for _, r in L.iterrows():
            js = [idx.get(r.ts + j * hora) for j in range(1, W + 1)]
            if any(j is None for j in js): continue          # hueco en la ventana: se descarta
            n += 1; pa.append(r[f"pa{W}"])
            up_lvl, dn_lvl = r.precio + r.atr, r.precio - r.atr
            first = 0
            for j in js:
                u, d = hi_[j] >= up_lvl, lo_[j] <= dn_lvl
                if u or d: first = 3 if (u and d) else (1 if u else 2); break
            toca += first > 0
            if first in (1, 2): nr += 1; up += first == 1; pu.append(r[f"pu{W}"])
        if n:
            print(f"{str(W)+'h':>10s}{n:>7d}{toca/n*100:>10.0f}%{np.mean(pa)*100:>10.0f}%"
                  f"{(up/nr*100 if nr else float('nan')):>14.0f}%{(np.mean(pu)*100 if pu else float('nan')):>14.0f}%"
                  + ("   <- muestra chica" if n < 30 else ""))
    print("\nRegla: si la cobertura real se aleja de ~80% de forma sostenida (con n grande), hay que reentrenar o desconfiar.")


# --------------------------------------------------------------------- main
def cargar_modelo(activo, carpeta):
    f = Path(carpeta) / f"{activo}.joblib"
    if not f.exists():
        raise SystemExit(f"No existe {f}. Primero corre:  python entrenar.py --activo {activo} --datos <carpeta_csv>")
    return joblib.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--activo", default="BTC", choices=list(C.ACTIVOS))
    ap.add_argument("--fuente", default="csv", choices=["csv", "mt5"])
    ap.add_argument("--datos", default=".")
    ap.add_argument("--modelos", default="modelos")
    ap.add_argument("--hasta", default=None, help="solo con csv: simular el panel en esa vela, ej. '2026-06-01 12:00'")
    ap.add_argument("--vivo", action="store_true")
    ap.add_argument("--log", action="store_true", help="guardar la prediccion en el registro")
    ap.add_argument("--verificar", action="store_true")
    a = ap.parse_args()
    if a.verificar:
        verificar(a.activo, a.fuente, a.datos); return
    paq = cargar_modelo(a.activo, a.modelos)

    if not a.vivo:
        h1, h4, m5 = obtener(a.fuente, a.activo, a.datos, a.hasta)
        r = predecir(paq, h1, h4)
        print(panel(r, paq, a.activo))
        px = float(m5.c.iloc[-1])
        print(f"\nPrecio actual (ultimo M5 cerrado, {m5.index[-1]:%H:%M}): {px:,.2f}")
        if a.log: guardar_log(r, a.activo)
        return

    # ---- modo vivo: una linea por cada M5 cerrada, panel completo al cerrar cada H1
    if a.fuente != "mt5": raise SystemExit("--vivo necesita --fuente mt5")
    ult_m5, ult_h1, r = None, None, None
    print("Esperando velas... (Ctrl+C para salir)")
    while True:
        try:
            m5 = K.cargar_mt5(a.activo, "M5", 2)
            if m5.index[-1] != ult_m5:
                ult_m5 = m5.index[-1]
                if K.cargar_mt5(a.activo, "H1", 1).index[-1] != ult_h1:
                    h1, h4, _ = obtener("mt5", a.activo, a.datos)
                    ult_h1 = h1.index[-1]
                    r = predecir(paq, h1, h4)
                    print("\n" + panel(r, paq, a.activo)); guardar_log(r, a.activo)
                px = float(m5.c.iloc[-1])
                x = r["rangos"][4]
                pos = "DENTRO" if x["lo"] <= px <= x["hi"] else ("POR ENCIMA" if px > x["hi"] else "POR DEBAJO")
                print(f"[{ult_m5:%H:%M} M5] precio {px:,.2f} | {pos} de la banda 4h [{x['lo']:,.0f} - {x['hi']:,.0f}] (calculada al cierre H1 {r['ts']:%H:%M})")
            time.sleep(5)
        except KeyboardInterrupt:
            print("\nFin."); break


if __name__ == "__main__":
    main()
