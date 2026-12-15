"""
ENTRENAMIENTO + VALIDACION (se corre de vez en cuando, ej. 1 vez por semana o por mes).

    python entrenar.py --activo BTC --datos .

Hace dos cosas:
  1) VALIDA con el ultimo año como examen: entrena antes del año previo, calibra con el año previo y mide en el
     ultimo año (datos que no intervinieron en ninguna decision). Guarda el resultado dentro del modelo.
  2) ENTRENA el modelo final (entrena hasta hace 12 meses, calibra con los ultimos 12) y lo guarda en modelos/.
El predictor en vivo lee esa validacion y avisa si algo no es confiable (ej. un activo nuevo como XAU).
"""
import argparse, datetime as dt
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.metrics import roc_auc_score, brier_score_loss
import config as C
import common as K
from motor import ModeloRangos, ModeloBarreras, simular

EMB = pd.Timedelta(hours=C.EMBARGO_HORAS)


def cortar(D, t_test0):
    cal0 = t_test0 - pd.Timedelta(days=C.CALIBRACION_DIAS)
    return D[D.index < cal0 - EMB], D[(D.index >= cal0) & (D.index < t_test0 - EMB)], D[D.index >= t_test0]


def validar(D, feats, labs, costo):
    T = D.index[-1]
    tr, ca, te = cortar(D, T - pd.Timedelta(days=C.CALIBRACION_DIAS))
    if len(tr) < 5000 or len(ca) < 2000 or len(te) < 1000:
        return dict(valida=False, motivo=f"datos insuficientes (train {len(tr)}, calib {len(ca)}, test {len(te)})")
    V = dict(valida=True, test_desde=str(te.index[0]), test_hasta=str(te.index[-1]), n_test=len(te), rangos={}, barreras={})
    cuts = np.quantile(tr["h1_atr_rel"], [1 / 3, 2 / 3])
    reg = np.digitize(te["h1_atr_rel"].values, cuts)
    for H in C.HORIZONTES:
        m = ModeloRangos(H, feats).fit(tr, ca)
        P = m.predict(te)
        y = te[f"ret{H}"].values
        k = ~np.isnan(y)
        dentro = (y >= P["gb"][:, 0]) & (y <= P["gb"][:, 2])
        mm = ~np.isnan(te[f"mfe{H}"].values)
        V["rangos"][H] = dict(
            cobertura=float(dentro[k].mean()),
            cob_por_volatilidad=[float(dentro[k & (reg == r)].mean()) for r in range(3)],
            maximo_p90=float((te[f"mfe{H}"].values[mm] <= P["mfe90"][mm]).mean()),
            minimo_p10=float((te[f"mae{H}"].values[mm] >= P["mae10"][mm]).mean()))
    for W in C.VENTANAS:
        m = ModeloBarreras(W, feats, costo).fit(tr, ca, labs[W])
        pa, pu, pu_raw = m.predict(te)
        lt = labs[W].reindex(te.index).values
        v, vb = ~np.isnan(lt), np.isin(lt, (1, 2))
        auc = float(roc_auc_score(lt[vb] == 1, pu_raw[vb])) if vb.sum() > 50 and len(set(lt[vb])) > 1 else float("nan")
        thr = m.umbral[0]
        ops, neto = 0, float("nan")
        if thr is not None:
            sel = v & (np.abs(pu - 0.5) >= thr)
            pnl = simular(lt, np.where(pu > 0.5, 1, -1), te["h1_atr_pct"].values, te[f"ret{W}"].values, costo)[sel]
            ops, neto = int(sel.sum()), float(pnl.mean()) if sel.sum() else float("nan")
        V["barreras"][W] = dict(p_toca_real=float((lt[v] > 0).mean()), p_toca_pred=float(pa[v].mean()), auc_direccion=auc,
                                brier_cal=float(brier_score_loss(lt[vb] == 1, pu[vb])), brier_5050=float(brier_score_loss(lt[vb] == 1, np.full(vb.sum(), .5))),
                                umbral=thr, ops=ops, neto_por_op=neto)
    V["rangos_confiables"] = all(0.74 <= r["cobertura"] <= 0.86 for r in V["rangos"].values())
    V["direccion_con_ventaja"] = any(b["umbral"] is not None and b["ops"] >= 100 and b["neto_por_op"] > 0 and b["auc_direccion"] > 0.52
                                     for b in V["barreras"].values())
    return V


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--activo", default="BTC", choices=list(C.ACTIVOS))
    ap.add_argument("--datos", default=".")
    ap.add_argument("--salida", default="modelos")
    a = ap.parse_args()

    h1, h4 = K.cargar_csv(a.activo, "H1", a.datos), K.cargar_csv(a.activo, "H4", a.datos)
    costo = K.costo_pct(a.activo, h1)
    print(f"[{a.activo}] H1: {len(h1)} velas ({h1.index[0].date()} -> {h1.index[-1].date()}) | costo ida y vuelta: {costo*100:.3f}%")
    D, feats, labs = K.preparar(h1, h4)
    print(f"Muestras: {len(D)} | variables: {len(feats)}\n")

    print("1) Validacion en el ultimo año (examen limpio)...")
    V = validar(D, feats, labs, costo)
    if not V["valida"]:
        print("   ", V["motivo"])
    else:
        print(f"   Examen: {V['test_desde'][:10]} -> {V['test_hasta'][:10]}  ({V['n_test']} velas)")
        for H, r in V["rangos"].items():
            print(f"   Rango {H}h: cobertura banda 10-90 = {r['cobertura']*100:.1f}% (objetivo 80) | por volatilidad (baja/media/alta): "
                  + " / ".join(f"{x*100:.0f}%" for x in r["cob_por_volatilidad"]))
        for W, b in V["barreras"].items():
            print(f"   Barrera {W}h: P(toca) real {b['p_toca_real']*100:.0f}% vs pred {b['p_toca_pred']*100:.0f}% | AUC dir {b['auc_direccion']:.3f} | "
                  f"ops {b['ops']} | neto/op {b['neto_por_op']*100 if b['ops'] else float('nan'):.4f}%")
        print(f"   >>> Rangos confiables: {'SI' if V['rangos_confiables'] else 'NO'} | Direccion con ventaja validada: "
              f"{'SI' if V['direccion_con_ventaja'] else 'NO'}\n")

    print("2) Entrenamiento final...")
    T = D.index[-1]
    tr, ca, _ = cortar(D, T + pd.Timedelta(hours=1))        # calibra con los ultimos 12 meses
    rangos = {H: ModeloRangos(H, feats).fit(tr, ca) for H in C.HORIZONTES}
    barreras = {W: ModeloBarreras(W, feats, costo).fit(tr, ca, labs[W]) for W in C.VENTANAS}
    paq = dict(activo=a.activo, feats=feats, rangos=rangos, barreras=barreras, validacion=V, costo=costo,
               vol_hist=[float(x) for x in np.quantile(D["h1_atr_pct"], [0.5, 0.9, 0.99, 0.999])],
               atr_pct_hist=np.sort(D["h1_atr_pct"].values),
               entrenado_en=dt.datetime.now().isoformat(timespec="minutes"), datos_hasta=str(T))
    Path(a.salida).mkdir(exist_ok=True)
    f = Path(a.salida) / f"{a.activo}.joblib"
    joblib.dump(paq, f)
    print(f"   Guardado: {f}")
    for W, b in barreras.items():
        print(f"   Barrera {W}h: umbral de abstencion = {b.umbral[0] if b.umbral[0] is not None else 'ninguno (sin señal)'}")


if __name__ == "__main__":
    main()
