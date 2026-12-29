# -*- coding: utf-8 -*-
"""Données, indicateurs, structure, direction H4 et zones H4."""
import numpy as np
import pandas as pd

import config as C

# ------------------------------------------------------------ données
def fetch(ticker: str, interval: str, period: str) -> pd.DataFrame:
    import yfinance as yf
    df = yf.download(ticker, interval=interval, period=period, progress=False,
                     auto_adjust=False, threads=False)
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close"]].dropna()
    df.columns = ["open", "high", "low", "close"]
    df.index = pd.to_datetime(df.index, utc=True)
    return df[~df.index.duplicated()].sort_index()

def resample(df: pd.DataFrame, minutes: int, now=None) -> pd.DataFrame:
    out = df.resample(f"{minutes}min", label="left", closed="left", origin="epoch").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return closed_only(out, minutes, now)

def closed_only(df, minutes, now=None):
    if df.empty:
        return df
    now = now or pd.Timestamp.now(tz="UTC")
    if df.index[-1] + pd.Timedelta(minutes=minutes) > now:
        return df.iloc[:-1]
    return df

def flip(df):
    return pd.DataFrame({"open": -df["open"], "high": -df["low"], "low": -df["high"],
                         "close": -df["close"]}, index=df.index)

# ------------------------------------------------------------ indicateurs
def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().values

def atr(df, n=14):
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean().values

def pivots(h, l, n):
    m = len(h)
    ph = np.zeros(m, bool)
    pl = np.zeros(m, bool)
    for i in range(n, m - n):
        if h[i] > h[i - n:i].max() and h[i] >= h[i + 1:i + n + 1].max():
            ph[i] = True
        if l[i] < l[i - n:i].min() and l[i] <= l[i + 1:i + n + 1].min():
            pl[i] = True
    return ph, pl

def structure_series(h, l, c, n):
    """Direction du dernier BOS (clôture) à chaque bougie, sans regarder le futur."""
    ph, pl = pivots(h, l, n)
    out = np.zeros(len(c), int)
    sh = sl = None
    d = 0
    for j in range(len(c)):
        k = j - n
        if k >= n:
            if ph[k]:
                sh = h[k]
            if pl[k]:
                sl = l[k]
        if sh is not None and c[j] > sh:
            d, sh = 1, None
        elif sl is not None and c[j] < sl:
            d, sl = -1, None
        out[j] = d
    return out

# ------------------------------------------------------------ direction H4
class H4Context:
    """Direction H4 à n'importe quel moment : tendance (structure + EMA 50) ou range."""

    def __init__(self, h4: pd.DataFrame):
        self.df = h4
        h, l, c = (h4[k].values for k in ("high", "low", "close"))
        self.h, self.l, self.c = h, l, c
        self.e = ema(c, C.EMA_BIAS)
        self.s = structure_series(h, l, c, 2)
        self.a = atr(h4, C.ATR_LEN)
        self.close_times = h4.index + pd.Timedelta(hours=4)

    def index_at(self, t):
        """Dernière bougie H4 clôturée au moment t."""
        k = int(self.close_times.searchsorted(pd.Timestamp(t), side="right")) - 1
        return k

    def at(self, t):
        i = self.index_at(t)
        if i < max(C.EMA_BIAS + 5, 60):
            return 0, "données insuffisantes", "none"
        c, e = self.c[i], self.e
        if self.s[i] == 1 and c > e[i] and e[i] > e[i - 5]:
            return 1, "tendance HAUSSIÈRE (structure + EMA 50)", "trend"
        if self.s[i] == -1 and c < e[i] and e[i] < e[i - 5]:
            return -1, "tendance BAISSIÈRE (structure + EMA 50)", "trend"
        lo, hi = self.l[i - 59:i + 1].min(), self.h[i - 59:i + 1].max()
        pos = (c - lo) / max(hi - lo, 1e-12)
        if pos >= 0.65:
            return -1, "RANGE – prix en haut du range (zone de vente)", "range"
        if pos <= 0.35:
            return 1, "RANGE – prix en bas du range (zone d'achat)", "range"
        return 0, "RANGE – prix au milieu (pas de trade)", "range"

    def zones(self, t, k_each=2):
        """Grandes zones de support / résistance H4 (testées au moins 2 fois).

        Largeur limitée : chaque niveau est comparé au PREMIER niveau du
        groupe (cur[0]) et non au précédent, sinon les pivots rapprochés
        s'enchaînent et fusionnent en une zone géante.
        """
        i = self.index_at(t)
        j0 = max(0, i - 300)
        h, l, c = self.h[j0:i + 1], self.l[j0:i + 1], self.c[i]
        a = self.a[i]
        ph, pl = pivots(h, l, 3)
        lv = sorted([h[k] for k in np.where(ph)[0]] + [l[k] for k in np.where(pl)[0]])
        clusters, cur = [], []
        for p in lv:
            if cur and p - cur[0] > 0.5 * a:
                clusters.append(cur)
                cur = []
            cur.append(p)
        if cur:
            clusters.append(cur)
        zs = [(min(z) - 0.15 * a, max(z) + 0.15 * a, len(z)) for z in clusters if len(z) >= 2]
        res = sorted([z for z in zs if z[0] > c], key=lambda z: z[0])[:k_each]
        sup = sorted([z for z in zs if z[1] < c], key=lambda z: -z[1])[:k_each]
        return sup, res

# ------------------------------------------------------------ horaires / news
def local_hour(t, tz):
    t = pd.Timestamp(t).tz_convert(tz)
    return t.hour + t.minute / 60

def in_sessions(t, tz, sessions):
    hh = local_hour(t, tz)
    return any(a <= hh < b for a, b in sessions)

_NEWS = None

def news_block(symbol, now, minutes):
    global _NEWS
    if _NEWS is None:
        _NEWS = []
        try:
            import requests
            r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=10)
            for e in r.json():
                if e.get("impact") == "High":
                    _NEWS.append((pd.Timestamp(e["date"]).tz_convert("UTC"), e.get("country", ""), e.get("title", "")))
        except Exception:
            pass
    cur = {"USD"} if symbol.startswith(("XAU", "BTC")) else {symbol[:3], symbol[3:6]}
    for t, c, title in _NEWS:
        if c in cur and abs((t - now).total_seconds()) <= minutes * 60:
            return f"{c} {title}"
    return None

def fmt(p, symbol):
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return "-"
    if "JPY" in symbol:
        return f"{p:.3f}"
    if symbol.startswith("BTC"):
        return f"{p:,.0f}".replace(",", " ")
    if symbol.startswith("XAU"):
        return f"{p:,.2f}".replace(",", " ")
    return f"{p:.5f}"
