# -*- coding: utf-8 -*-
"""Confirmations M5 (bougies + AMD) et backtest."""
import numpy as np
import pandas as pd

import config as C
from engine import pivots, local_hour

NAMES_BUY = {"engulf": "Englobante haussière", "morning": "Étoile du matin", "morning_doji": "Étoile du matin (doji)",
             "three": "3 bougies haussières", "tweezer": "Pinces du bas", "hammer": "Marteau + bougie verte",
             "dragon": "Doji dragon + bougie verte"}
NAMES_SELL = {"engulf": "Englobante baissière", "morning": "Étoile du soir", "morning_doji": "Étoile du soir (doji)",
              "three": "3 bougies baissières", "tweezer": "Pinces du haut", "hammer": "Étoile filante + bougie rouge",
              "dragon": "Pierre tombale + bougie rouge"}


def candle_pattern(o, h, l, c, j):
    """Bougie(s) de confirmation HAUSSIÈRE se terminant à j (version vente = graphique inversé).
    Renvoie (code, nb de bougies) ou None."""
    if j < 21:
        return None
    body = np.abs(c - o)
    avg = body[j - 20:j].mean() + 1e-12
    rng = h - l + 1e-12
    b0, b1, b2 = body[j], body[j - 1], body[j - 2]
    green = c[j] > o[j]
    lowest = lambda k, w=6: l[k] <= l[max(0, k - w):k + 1].min() + 1e-12
    # englobante
    if green and c[j - 1] < o[j - 1] and c[j] >= o[j - 1] and o[j] <= c[j - 1] and b0 > b1 and b0 >= 0.8 * avg:
        return "engulf", 2
    # étoile du matin
    if c[j - 2] < o[j - 2] and b2 >= avg and b1 <= 0.5 * b2 and green and c[j] > (o[j - 2] + c[j - 2]) / 2 and b0 >= 0.8 * avg:
        return ("morning_doji" if b1 <= 0.1 * rng[j - 1] else "morning"), 3
    # variante 3 bougies : petite rouge, petite verte, grande verte
    if (c[j - 2] < o[j - 2] and b2 <= 0.8 * avg and c[j - 1] > o[j - 1] and b1 <= 0.8 * avg and green
            and b0 >= 1.5 * avg and c[j] > max(h[j - 2], h[j - 1])):
        return "three", 3
    # pinces du bas
    if green and abs(l[j] - l[j - 1]) <= 0.15 * avg and lowest(j - 1) and lowest(j):
        return "tweezer", 2
    # marteau / doji dragon suivi d'une verte
    k = j - 1
    lw = min(o[k], c[k]) - l[k]
    uw = h[k] - max(o[k], c[k])
    if lw >= 2 * body[k] and lw >= 0.55 * rng[k] and uw <= 0.25 * rng[k] and lowest(k) and green and c[j] > h[k]:
        return ("dragon" if body[k] <= 0.1 * rng[k] else "hammer"), 2
    return None


def amd(m5, j, src_flip):
    """AMD haussier à la bougie j (version vente = graphique inversé).
    src_flip : DataFrame dans l'espace miroir. Renvoie un dict ou None."""
    t = m5.index[j]
    hh = local_hour(t, C.LOCAL_TZ)
    if not (C.LONDON[0] <= hh < C.LONDON[1] + 0.5):
        return None
    tl = t.tz_convert(C.LOCAL_TZ)
    day0 = tl.normalize()
    asia = src_flip[(src_flip.index.tz_convert(C.LOCAL_TZ) >= day0 + pd.Timedelta(hours=C.ASIA[0])) &
                    (src_flip.index.tz_convert(C.LOCAL_TZ) < day0 + pd.Timedelta(hours=C.ASIA[1]))]
    if len(asia) < 30:
        return None
    a_lo, a_hi = asia["low"].min(), asia["high"].max()
    lon = src_flip[(src_flip.index.tz_convert(C.LOCAL_TZ) >= day0 + pd.Timedelta(hours=C.LONDON[0])) & (src_flip.index <= t)]
    if len(lon) < 3:
        return None
    o, h, l, c = (src_flip[x].values for x in ("open", "high", "low", "close"))
    body = np.abs(c - o)
    avg = body[max(0, j - 20):j].mean() + 1e-12
    if (a_hi - a_lo) > 25 * avg:                       # range asiatique trop large
        return None
    i0 = src_flip.index.get_loc(lon.index[0])
    man = None
    for k in range(i0, j):
        if l[k] < a_lo:
            if man is None or l[k] < l[man]:
                man = k
    if man is None or not any(c[k] > a_lo for k in range(man, j + 1)):
        return None
    ph, _ = pivots(h[max(0, man - 30):j + 1], l[max(0, man - 30):j + 1], 2)
    off = max(0, man - 30)
    piv = [off + k for k in np.where(ph)[0] if off + k + 2 <= j and off + k >= man - 6]
    if not piv:
        return None
    lvl = h[piv[-1]]
    if not (c[j] > o[j] and c[j] > lvl and body[j] >= 1.2 * avg and c[j - 1] <= lvl):
        return None
    return dict(asia=(str(asia.index[0]), str(asia.index[-1]), a_lo, a_hi),
                manip=(str(src_flip.index[man]), l[man]), dist=str(t))


def m5_confirm(m5, ev):
    """Cherche la confirmation M5 dans l'heure qui suit le setup.
    Renvoie dict(j, t, entry, pattern, n_candles, amd) ou None."""
    d = ev["dir"]
    t0 = pd.Timestamp(ev["tclose"])
    t1 = t0 + pd.Timedelta(minutes=C.CONFIRM_WINDOW_MIN)
    src = m5 if d == 1 else pd.DataFrame({"open": -m5["open"], "high": -m5["low"], "low": -m5["high"],
                                          "close": -m5["close"]}, index=m5.index)
    o, h, l, c = (src[x].values for x in ("open", "high", "low", "close"))
    idx = m5.index
    j0 = int(idx.searchsorted(t0))
    j1 = int(idx.searchsorted(t1))
    zlo, zhi = (ev["zone"] if d == 1 else (-ev["zone"][1], -ev["zone"][0]))
    stop = d * ev["stop"]
    for j in range(max(j0, 25), min(j1, len(m5))):
        if c[j] <= stop or l[j] <= stop:
            return None
        pat = candle_pattern(o, h, l, c, j)
        if pat:
            k0 = j - pat[1] + 1
            if not (l[k0:j + 1].min() <= zhi + (zhi - zlo) * 1.5 and l[k0:j + 1].min() >= stop):
                pat = None
        am = amd(m5, j, src)
        # bougie de confirmation assez forte : au moins 15 % d'une bougie normale du setup
        min_body = getattr(C, "CONFIRM_MIN_BODY_ATR", 0.15) * ev.get("atr", 0.0)
        if abs(c[j] - o[j]) < min_body:
            pat, am = None, None
        if pat or am:
            names = NAMES_BUY if d == 1 else NAMES_SELL
            if am and am.get("asia"):
                t_a0, t_a1, alo, ahi = am["asia"]
                am["asia"] = (t_a0, t_a1, d * alo if d == 1 else -ahi, d * ahi if d == 1 else -alo)
                am["manip"] = (am["manip"][0], d * am["manip"][1])
            return dict(j=j, t=str(idx[j]), entry=float(m5["close"].values[j]),
                        pattern=names[pat[0]] if pat else None, n_candles=pat[1] if pat else 1, amd=am)
    return None


# ------------------------------------------------------------ backtest
def simulate(df, ev, horizon=300):
    """Rejoue un setup passé sur son unité de temps : entrée à la clôture du setup.
    Renvoie None si le trade n'est pas terminé, sinon dict(win, tp2, tp3, r)."""
    d = ev["dir"]
    j = ev["j"]
    h, l = df["high"].values, df["low"].values
    entry, sl = ev["entry_hint"], ev["stop"]
    R = d * (entry - sl)
    if R <= 0:
        return None
    tp1, tp2, tp3 = entry + d * R, entry + 2 * d * R, ev["target"]
    win = False
    end = min(len(df), j + 1 + horizon)
    k = j + 1
    while k < end:
        hit_sl = (l[k] <= sl) if d == 1 else (h[k] >= sl)
        hit_tp = (h[k] >= tp1) if d == 1 else (l[k] <= tp1)
        if hit_sl:
            return dict(win=False, tp2=False, tp3=False, r=-1.0)
        if hit_tp:
            win = True
            break
        k += 1
    if not win:
        return None
    got2 = got3 = False
    for k2 in range(k, end):
        be = (l[k2] <= entry) if d == 1 else (h[k2] >= entry)
        if not got2 and ((h[k2] >= tp2) if d == 1 else (l[k2] <= tp2)):
            got2 = True
        if not got3 and d * (tp3 - entry) > 0 and ((h[k2] >= tp3) if d == 1 else (l[k2] <= tp3)):
            got3 = True
        if be and k2 > k:
            break
    return dict(win=True, tp2=got2, tp3=got3, r=0.5 + (1.0 if got2 else 0.0))


def stats(results):
    res = [r for r in results if r is not None]
    n = len(res)
    if n == 0:
        return dict(n=0, win=0, tp2=0, tp3=0, avg=0.0)
    return dict(n=n, win=sum(r["win"] for r in res), tp2=sum(r["tp2"] for r in res),
                tp3=sum(r["tp3"] for r in res), avg=float(np.mean([r["r"] for r in res])))
