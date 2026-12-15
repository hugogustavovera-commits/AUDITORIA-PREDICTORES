"""Modelos: rangos por cuantiles (2B) y barreras +-1 ATR con calibracion y abstencion (2C)."""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor as HGR, HistGradientBoostingClassifier as HGC
from sklearn.isotonic import IsotonicRegression

QS = (0.10, 0.50, 0.90)


def _gbr(q):
    return HGR(loss="quantile", quantile=q, max_depth=3, learning_rate=0.05, max_iter=100,
               min_samples_leaf=200, l2_regularization=5.0, random_state=0)


def _gbc():
    return HGC(max_depth=3, learning_rate=0.03, max_iter=120, min_samples_leaf=200,
               l2_regularization=5.0, random_state=0)


def _factor(g, ret):
    """Factor de ancho tal que la banda 10-90 cubra 80% en el periodo de calibracion."""
    lo, md, hi = g[:, 0], g[:, 1], g[:, 2]
    up = (ret - md) / np.maximum(hi - md, 1e-9)
    dn = (ret - md) / np.minimum(lo - md, -1e-9)
    return float(np.quantile(np.where(ret > md, up, dn), 0.80))


def simular(lab, side, atrp, retW, costo):
    """PnL neto por operacion (fraccion del precio). Objetivo y stop = 1 ATR; ambiguo = perdida."""
    pnl = np.where(lab == 1, side * atrp,
          np.where(lab == 2, -side * atrp,
          np.where(lab == 3, -atrp, side * (np.exp(retW) - 1))))
    return pnl - costo


class ModeloRangos:
    """Cuantiles 10/50/90 del retorno a H horas + maximo/minimo probable. Banda calibrada con el año previo."""

    def __init__(self, H, feats):
        self.H, self.feats = H, feats

    def _crudo(self, df):
        a = df["h1_atr_pct"].values
        g = np.sort(np.column_stack([self.m[q].predict(df[self.feats]) for q in QS]), axis=1) * a[:, None]
        b = np.column_stack([self.bq[q] * a * np.sqrt(self.H) for q in QS])
        return g, b

    def fit(self, tr, ca):
        H, F = self.H, self.feats
        ap = tr["h1_atr_pct"].values
        y = tr[f"ret{H}"].values / ap
        ok = ~np.isnan(y)
        self.m = {q: _gbr(q).fit(tr[F][ok], y[ok]) for q in QS}
        okf = ~np.isnan(tr[f"mfe{H}"].values)
        self.mfe = {q: _gbr(q).fit(tr[F][okf], (tr[f"mfe{H}"].values / ap)[okf]) for q in (0.5, 0.9)}
        self.mae = {q: _gbr(q).fit(tr[F][okf], (tr[f"mae{H}"].values / ap)[okf]) for q in (0.1, 0.5)}
        z = tr[f"ret{H}"].values[ok] / (ap[ok] * np.sqrt(H))
        self.bq = {q: float(np.quantile(z, q)) for q in QS}
        g, b = self._crudo(ca)
        mk = ~np.isnan(ca[f"ret{H}"].values)
        r = ca[f"ret{H}"].values[mk]
        self.sg, self.sb = _factor(g[mk], r), _factor(b[mk], r)
        return self

    @staticmethod
    def _banda(g, s):
        return np.column_stack([g[:, 1] + s * (g[:, 0] - g[:, 1]), g[:, 1], g[:, 1] + s * (g[:, 2] - g[:, 1])])

    def predict(self, df):
        g, b = self._crudo(df)
        a = df["h1_atr_pct"].values
        return dict(gb=self._banda(g, self.sg), bs=self._banda(b, self.sb), gb_raw=g, bs_raw=b,
                    mfe50=self.mfe[0.5].predict(df[self.feats]) * a, mfe90=self.mfe[0.9].predict(df[self.feats]) * a,
                    mae10=self.mae[0.1].predict(df[self.feats]) * a, mae50=self.mae[0.5].predict(df[self.feats]) * a)


class ModeloBarreras:
    """P(toca +1 ATR o -1 ATR en W horas) y P(sube primero | toca), calibradas (isotonica) y con umbral de abstencion.
    1a mitad del año de calibracion = isotonica; 2a mitad = umbral (para no calibrar y decidir con los mismos datos)."""

    def __init__(self, W, feats, costo):
        self.W, self.feats, self.costo = W, feats, costo

    def fit(self, tr, ca, lab):
        F, W = self.feats, self.W
        lt, lc = lab.reindex(tr.index).values, lab.reindex(ca.index).values
        v = ~np.isnan(lt)
        self.mA = _gbc().fit(tr[F][v], lt[v] > 0)
        vb = np.isin(lt, (1, 2))
        self.mB = _gbc().fit(tr[F][vb], lt[vb] == 1)
        cut = len(ca) // 2
        c1, c2, l1, l2 = ca.iloc[:cut], ca.iloc[cut:], lc[:cut], lc[cut:]
        pa1, pb1 = self.mA.predict_proba(c1[F])[:, 1], self.mB.predict_proba(c1[F])[:, 1]
        va, vb1 = ~np.isnan(l1), np.isin(l1, (1, 2))
        self.isoA = IsotonicRegression(out_of_bounds="clip", y_min=0.01, y_max=0.99).fit(pa1[va], l1[va] > 0)
        self.isoB = IsotonicRegression(out_of_bounds="clip", y_min=0.05, y_max=0.95).fit(pb1[vb1], l1[vb1] == 1)
        _, pu2, _ = self.predict(c2)
        score, side = np.abs(pu2 - 0.5), np.where(pu2 > 0.5, 1, -1)
        ev2 = simular(l2, side, c2["h1_atr_pct"].values, c2[f"ret{W}"].values, self.costo)
        ok2 = ~np.isnan(l2)
        mejor = (None, 0.0, 0)
        for q in (0.0, 0.5, 0.7, 0.85):
            thr = float(np.quantile(score[ok2], q))
            sel = ok2 & (score >= thr)
            if sel.sum() >= 150 and ev2[sel].mean() > mejor[1]:
                mejor = (thr, float(ev2[sel].mean()), int(sel.sum()))
        self.umbral = mejor        # (umbral, EV en calibracion, n); umbral None => "sin señal"
        return self

    def predict(self, df):
        pa = self.isoA.transform(self.mA.predict_proba(df[self.feats])[:, 1])
        pb_raw = self.mB.predict_proba(df[self.feats])[:, 1]
        return pa, self.isoB.transform(pb_raw), pb_raw
