# -*- coding: utf-8 -*-
"""Données, indicateurs et structure de marché."""
import datetime as dt

import numpy as np
import pandas as pd


# ---------------------------------------------------------------- données
def fetch_5m(ticker: str, days: int = 30) -> pd.DataFrame:
    import yfinance as yf
    df = yf.download(ticker, interval="5m", period=f"{days}d", progress=False,
                     auto_adjust=False, threads=False)
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close"]].dropna()
    df.columns = ["open", "high", "low", "close"]
    df.index = pd.to_datetime(df.index, utc=True)
    return df[~df.index.duplicated()].sort_index()


def resample(df5: pd.DataFrame, minutes: int) -> pd.DataFrame:
    if minutes == 5:
        out = df5.copy()
    else:
        out = df5.resample(f"{minutes}min", label="left", closed="left", origin="epoch").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return closed_only(out, minutes)


def closed_only(df: pd.DataFrame, minutes: int, now=None) -> pd.DataFrame:
    """Retire la bougie en cours (non clôturée)."""
    if df.empty:
        return df
    now = now or pd.Timestamp.now(tz="UTC")
    if df.index[-1] + pd.Timedelta(minutes=minutes) > now:
        return df.iloc[:-1]
    return df


# ---------------------------------------------------------------- indicateurs
def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def pivots(df: pd.DataFrame, n: int):
    """Sommets / creux de swing (confirmés n bougies plus tard)."""
    h, l = df["high"].values, df["low"].values
    m = len(df)
    ph = np.zeros(m, bool)
    pl = np.zeros(m, bool)
    for i in range(n, m - n):
        if h[i] > h[i - n:i].max() and h[i] >= h[i + 1:i + n + 1].max():
            ph[i] = True
        if l[i] < l[i - n:i].min() and l[i] <= l[i + 1:i + n + 1].min():
            pl[i] = True
    return ph, pl


def structure(df: pd.DataFrame, n: int):
    """Direction du dernier BOS (+1 haussier / -1 baissier) validé sur clôture.
    Renvoie (direction, liste d'événements (index, niveau, sens))."""
    if len(df) < 3 * n + 5:
        return 0, []
    ph, pl = pivots(df, n)
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    sh = sl = None
    d = 0
    ev = []
    for j in range(len(df)):
        k = j - n
        if k >= n:
            if ph[k]:
                sh = (k, h[k])
            if pl[k]:
                sl = (k, l[k])
        if sh is not None and c[j] > sh[1]:
            d = 1
            ev.append((j, sh[1], 1, sh[0]))
            sh = None
        elif sl is not None and c[j] < sl[1]:
            d = -1
            ev.append((j, sl[1], -1, sl[0]))
            sl = None
    return d, ev


def h4_bias(df5: pd.DataFrame, ema_len: int, n: int) -> int:
    """Biais H4 : structure ET EMA doivent être d'accord, sinon 0 (pas de trade)."""
    h4 = resample(df5, 240)
    if len(h4) < ema_len + 10:
        return 0
    d, _ = structure(h4, 2)
    e = ema(h4["close"], ema_len)
    up = h4["close"].iloc[-1] > e.iloc[-1] and e.iloc[-1] > e.iloc[-6]
    dn = h4["close"].iloc[-1] < e.iloc[-1] and e.iloc[-1] < e.iloc[-6]
    if d == 1 and up:
        return 1
    if d == -1 and dn:
        return -1
    return 0


# ---------------------------------------------------------------- horaires
def in_sessions(ts: pd.Timestamp, tz: str, sessions) -> bool:
    t = ts.tz_convert(tz)
    hh = t.hour + t.minute / 60
    return any(a <= hh < b for a, b in sessions)


def is_weekday_market(ts: pd.Timestamp) -> bool:
    return ts.weekday() < 5


# ---------------------------------------------------------------- news
_NEWS_CACHE = None


def high_impact_news():
    """Calendrier ForexFactory (gratuit). Renvoie [(heure UTC, devise, titre)]."""
    global _NEWS_CACHE
    if _NEWS_CACHE is not None:
        return _NEWS_CACHE
    out = []
    try:
        import requests
        r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=10)
        for e in r.json():
            if e.get("impact") == "High":
                t = pd.Timestamp(e["date"]).tz_convert("UTC")
                out.append((t, e.get("country", ""), e.get("title", "")))
    except Exception:
        pass
    _NEWS_CACHE = out
    return out


def news_block(symbol: str, now: pd.Timestamp, minutes: int):
    cur = {symbol[:3], symbol[3:6]}
    if symbol.startswith("XAU") or symbol.startswith("BTC"):
        cur = {"USD"}
    for t, c, title in high_impact_news():
        if c in cur and abs((t - now).total_seconds()) <= minutes * 60:
            return f"{c} {title} à {t.tz_convert('Africa/Douala'):%H:%M}"
    return None


def fmt(price: float, symbol: str) -> str:
    if "JPY" in symbol:
        return f"{price:.3f}"
    if symbol.startswith(("XAU", "BTC")):
        return f"{price:.2f}"
    return f"{price:.5f}"
