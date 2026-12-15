"""Datos + indicadores + variables + objetivos. Es el UNICO lugar donde se calculan las variables:
entrenamiento y predictor en vivo usan exactamente este codigo (asi no pueden diferir)."""
from pathlib import Path
import numpy as np
import pandas as pd
import config as C


# ------------------------------------------------------------------ datos
def _norm(d):
    d = d.rename(columns={"apertura": "o", "maximo": "h", "minimo": "l", "cierre": "c",
                          "volumen_ticks": "v"})
    return d.sort_index()[["o", "h", "l", "c", "v", "spread"]]


def cargar_csv(activo, tf, carpeta="."):
    f = Path(carpeta) / f"{C.ACTIVOS[activo]['simbolo_csv']}_{tf}.csv"
    d = pd.read_csv(f, sep=";", decimal=",", parse_dates=["fecha"])
    return _norm(d.set_index("fecha"))


def cargar_mt5(activo, tf, n):
    """Ultimas n velas CERRADAS (se descarta la vela en formacion)."""
    try:
        import MetaTrader5 as mt5
    except ImportError:
        raise SystemExit("Falta la libreria MetaTrader5:  pip install MetaTrader5   (solo Windows, con MT5 abierto)")
    if not mt5.initialize():
        raise SystemExit(f"No se pudo conectar con MT5: {mt5.last_error()}")
    tfs = {"M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4}
    sim = C.ACTIVOS[activo]["simbolo_mt5"]
    mt5.symbol_select(sim, True)
    r = mt5.copy_rates_from_pos(sim, tfs[tf], 1, n)      # posicion 1 = ultima vela cerrada (0 = en formacion)
    if r is None or len(r) == 0:
        raise SystemExit(f"MT5 no devolvio velas de {sim} {tf}: {mt5.last_error()}")
    d = pd.DataFrame(r)
    d["fecha"] = pd.to_datetime(d["time"], unit="s", utc=True)
    d = d.rename(columns={"open": "apertura", "high": "maximo", "low": "minimo", "close": "cierre",
                          "tick_volume": "volumen_ticks"})
    return _norm(d.set_index("fecha"))


def costo_pct(activo, h1):
    c = C.ACTIVOS[activo]["costo_pct"]
    if c is not None:
        return c
    rec = h1.iloc[-24 * 90:]
    return float(2 * rec["spread"].median() * C.ACTIVOS[activo]["punto"] / rec["c"].mean())


# ------------------------------------------------------------ indicadores
def ema(s, n): return s.ewm(span=n, adjust=False).mean()


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def atr(d, n=14):
    pc = d.c.shift()
    tr = pd.concat([d.h - d.l, (d.h - pc).abs(), (d.l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def adx(d, n=14):
    up, dn = d.h.diff(), -d.l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(d, n)
    pdi = 100 * pd.Series(pdm, index=d.index).ewm(alpha=1 / n, adjust=False).mean() / a
    mdi = 100 * pd.Series(mdm, index=d.index).ewm(alpha=1 / n, adjust=False).mean() / a
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False).mean()


def features_tf(d, prefix):
    f = pd.DataFrame(index=d.index)
    a = atr(d)
    e9, e20, e50 = ema(d.c, 9), ema(d.c, 20), ema(d.c, 50)
    f["atr_pct"] = a / d.c
    f["d_e9"] = (d.c - e9) / a
    f["d_e20"] = (d.c - e20) / a
    f["d_e50"] = (d.c - e50) / a
    f["e9_e20"] = (e9 - e20) / a
    f["e20_e50"] = (e20 - e50) / a
    f["slope_e20"] = (e20 - e20.shift(5)) / a
    f["rsi"] = rsi(d.c)
    f["adx"] = adx(d)
    for n in (3, 6, 12, 24):
        f[f"ret{n}"] = (d.c - d.c.shift(n)) / a
    for n in (24, 72):
        hi, lo = d.h.rolling(n).max(), d.l.rolling(n).min()
        f[f"dist_hi{n}"] = (hi - d.c) / a
        f[f"dist_lo{n}"] = (d.c - lo) / a
    f["retr"] = (d.h.rolling(24).max() - d.c) / (d.h.rolling(24).max() - d.l.rolling(24).min()).replace(0, np.nan)
    f["vol_rel"] = d.v / d.v.rolling(48).mean()
    f["atr_rel"] = a / a.rolling(100).mean()
    return f.add_prefix(prefix)


def build(h1, h4):
    """Variables de decision al CIERRE de cada vela H1. H4 solo se ve una vez CERRADA (sin mirar el futuro)."""
    f1, f4 = features_tf(h1, "h1_"), features_tf(h4, "h4_")
    f4.index = f4.index + pd.Timedelta(hours=4)
    f4 = f4.reindex(f4.index.union(f1.index)).ffill().reindex(f1.index)
    X = pd.concat([f1, f4[["h4_d_e20", "h4_d_e50", "h4_e20_e50", "h4_slope_e20", "h4_rsi",
                           "h4_adx", "h4_atr_rel", "h4_ret6"]]], axis=1)
    hr = h1.index.hour
    X["hora_sin"], X["hora_cos"] = np.sin(2 * np.pi * hr / 24), np.cos(2 * np.pi * hr / 24)
    X["dow"] = h1.index.dayofweek
    return X


# --------------------------------------------------------------- objetivos
def targets(h1):
    """Objetivos a H horas. Si hay un hueco (cierre de fin de semana, falta de velas) dentro de la ventana,
    el objetivo queda NaN: asi nunca se mezcla un salto de apertura con 'H horas'."""
    T = pd.DataFrame(index=h1.index)
    t = h1.index.to_series()
    for H in C.HORIZONTES:
        ok = ((t.shift(-H) - t) == pd.Timedelta(hours=H)).values
        fut = h1.c.shift(-H)
        T[f"ret{H}"] = np.log(fut / h1.c).where(ok)
        T[f"mfe{H}"] = (h1.h[::-1].rolling(H, min_periods=H).max()[::-1].shift(-1) / h1.c - 1).where(ok)
        T[f"mae{H}"] = (h1.l[::-1].rolling(H, min_periods=H).min()[::-1].shift(-1) / h1.c - 1).where(ok)
    return T


def touch_labels(h1, a):
    """Primer toque de +1 ATR / -1 ATR. 0=ninguno 1=sube primero 2=baja primero 3=ambiguo (misma vela)."""
    c, hi, lo, av = h1.c.values, h1.h.values, h1.l.values, a.values
    N, Wm = len(c), max(C.VENTANAS)
    HU, HD = np.zeros((N, Wm), bool), np.zeros((N, Wm), bool)
    for j in range(1, Wm + 1):
        HU[:N - j, j - 1] = hi[j:] >= c[:N - j] + av[:N - j]
        HD[:N - j, j - 1] = lo[j:] <= c[:N - j] - av[:N - j]
    labs = {}
    for W in C.VENTANAS:
        u, d = HU[:, :W], HD[:, :W]
        anyhit = u | d
        first = anyhit.argmax(1)
        lab = np.zeros(N)
        r = np.where(anyhit.any(1))[0]
        fu, fd = u[r, first[r]], d[r, first[r]]
        lab[r] = np.where(fu & fd, 3, np.where(fu, 1, 2))
        lab[N - W:] = np.nan
        okW = ((h1.index.to_series().shift(-W) - h1.index.to_series()) == pd.Timedelta(hours=W)).values
        lab[~okW] = np.nan                      # ventana con hueco (fin de semana): sin etiqueta
        labs[W] = pd.Series(lab, index=h1.index)
    return labs


def preparar(h1, h4):
    """Devuelve (D, feats, labs): tabla con variables + objetivos, nombres de variables y etiquetas de barrera."""
    X, T = build(h1, h4), targets(h1)
    labs = touch_labels(h1, atr(h1))
    ok = X.notna().all(axis=1) & X.index.isin(X.index[100:])
    return X.join(T)[ok], list(X.columns), labs
