# -*- coding: utf-8 -*-
"""Les 3 setups. Chaque détecteur travaille en version ACHAT ; la VENTE est
obtenue en inversant le graphique (miroir), puis en remettant les prix à l'endroit."""
import numpy as np
import pandas as pd

import config as C
from engine import atr, ema, pivots, in_sessions


# ------------------------------------------------------------ outils miroir
def flip(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"open": -df["open"], "high": -df["low"], "low": -df["high"],
                         "close": -df["close"]}, index=df.index)


def zone(d, a, b):
    """Remet une zone (a,b) à l'endroit et renvoie (bas, haut)."""
    x, y = d * a, d * b
    return (min(x, y), max(x, y))


def round_step(symbol: str) -> float:
    if symbol.startswith("XAU"):
        return 10.0
    if symbol.startswith("BTC"):
        return 1000.0
    if "JPY" in symbol:
        return 0.5
    return 0.005


def has_round(lo, hi, step):
    k = np.ceil(lo / step) * step
    return k <= hi


def last_pivot_before(flags, j, n):
    """Dernier pivot confirmé au moment de la bougie j."""
    for k in range(j - n, -1, -1):
        if flags[k]:
            return k
    return None


# ============================================================ SETUP 1 : OB
def _s1_core(df, a, e_zone, symbol, tf, d):
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    a = a.values
    ez = e_zone.values
    n = C.SWING_N
    ph, pl = pivots(df, n)
    m = len(df)
    out = []
    for i in range(max(40, m - 150), m - 2):
        if c[i] - o[i] < C.DISPLACEMENT_ATR * a[i]:
            continue
        if not (l[i + 1] > h[i - 1]):           # FVG non comblé par la bougie suivante
            continue
        sh = last_pivot_before(ph, i, n)          # BOS : clôture au-dessus du dernier sommet
        if sh is None or max(c[i], c[i + 1]) <= h[sh]:
            continue
        ob = next((k for k in range(i - 1, max(i - 6, 0), -1) if c[k] < o[k]), None)
        if ob is None:
            continue
        # Sweep : une mèche passe sous un creux de swing puis la bougie clôture au-dessus
        sweep = None
        for s in range(ob, max(ob - C.SWEEP_LOOKBACK, n), -1):
            k = last_pivot_before(pl, s, n)
            if k is not None and l[s] < l[k] and c[s] > l[k]:
                sweep = (s, l[k])
                break
        if sweep is None:
            continue
        L = l[sweep[0]:i + 1].min()
        # Premier retour du prix dans l'OB (OB vierge jusque-là)
        j = next((k for k in range(i + 2, m) if l[k] <= h[ob]), None)
        if j is None or j < m - 3:               # seulement les contacts récents
            continue
        if c[j] < l[ob]:                          # bougie qui casse l'OB : annulé
            continue
        H = h[i:j].max()
        if H <= L:
            continue
        lvl = lambda f: H - f * (H - L)
        if not (h[ob] >= lvl(C.FIB_MAX) and l[ob] <= lvl(C.FIB_MIN)):
            continue
        stars, why = 0, []
        if h[ob] >= lvl(0.786) and l[ob] <= lvl(0.618):
            stars += 1; why.append("OTE 0,618-0,786")
        if l[i + 1] - h[i - 1] > a[i]:
            stars += 1; why.append("gros FVG")
        if in_sessions(df.index[ob], C.LOCAL_TZ, C.SESSIONS):
            stars += 1; why.append("OB formé en session")
        lo_, hi_ = zone(d, l[ob], h[ob])
        if has_round(lo_, hi_, round_step(symbol)):
            stars += 1; why.append("chiffre rond")
        if l[ob] - 0.2 * a[j] <= ez[j] <= h[ob] + 0.2 * a[j]:
            stars += 1; why.append(f"EMA {C.EMA_ZONE} dans l'OB")
        out.append(dict(
            setup="S1", dir=d, tf=tf, symbol=symbol,
            key=f"S1|{symbol}|{tf}|{df.index[ob].isoformat()}|{d}",
            zone=zone(d, l[ob], h[ob]), ob_t=str(df.index[ob]), disp_t=str(df.index[i]),
            touch_t=str(df.index[j]), H=d * H, L=d * L, atr=float(a[j]),
            fib=[d * lvl(f) for f in (0.5, 0.618, 0.786)],
            fvg=zone(d, h[i - 1], l[i + 1]), fvg_t=str(df.index[i - 1]),
            sweep_t=str(df.index[sweep[0]]), sweep_p=d * sweep[1],
            bos_t=str(df.index[sh]), bos_p=d * h[sh],
            stars=stars, why=why, target=d * H,
            stop_ref=(d * l[ob]) - d * C.SL_BUFFER_ATR * a[j],
        ))
    return out


def setup1(df, symbol, tf, bias):
    if bias == 0 or len(df) < 80:
        return []
    a = atr(df, C.ATR_LEN)
    e = ema(df["close"], C.EMA_ZONE)
    if bias == 1:
        res = _s1_core(df, a, e, symbol, tf, 1)
    else:
        res = _s1_core(flip(df), a, -e, symbol, tf, -1)
    return [r for r in res if r["stars"] >= C.MIN_STARS]


# ============================================================ SETUP 2 : figures
def _s2_core(df, a, symbol, tf, d):
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    a = a.values
    n = C.SWING_N
    ph, pl = pivots(df, n)
    m = len(df)
    lows = [k for k in range(max(0, m - 160), m - n) if pl[k]]
    highs = [k for k in range(max(0, m - 160), m - n) if ph[k]]
    figs = []

    def first_break(after, neck_fn, floor):
        for j in range(after + 1, m):
            if c[j] < floor:
                return None
            if c[j] > neck_fn(j):
                return j
        return None

    # --- double creux
    for p1, p2 in zip(lows, lows[1:]):
        if p2 - p1 < 8 or abs(l[p1] - l[p2]) > 0.3 * a[p2]:
            continue
        mid = p1 + int(np.argmax(h[p1:p2 + 1]))
        neck = h[mid]
        low_pt = min(l[p1], l[p2])
        if neck - max(l[p1], l[p2]) < 1.5 * a[p2]:
            continue
        b = first_break(p2, lambda j: neck, low_pt)
        if b is None:
            continue
        figs.append(dict(kind="Double creux" if d == 1 else "Double sommet",
                         pts=[(p1, l[p1]), (mid, neck), (p2, l[p2])], neck=(mid, neck, b, neck),
                         brk=b, stop=low_pt, target=neck + (neck - low_pt),
                         bonus=l[p2] < l[p1]))
    # --- ETE inversée
    for A, B, Cc in zip(lows, lows[1:], lows[2:]):
        if A < 20:
            continue
        i1 = A + int(np.argmax(h[A:B + 1])); n1 = h[i1]
        i2 = B + int(np.argmax(h[B:Cc + 1])); n2 = h[i2]
        neck_avg = (n1 + n2) / 2
        height = neck_avg - l[B]
        if height <= 0:
            continue
        if min(l[A], l[Cc]) - l[B] < 0.3 * height:
            continue
        if abs(l[A] - l[Cc]) > 0.25 * height:
            continue
        if neck_avg - max(l[A], l[Cc]) < 0.4 * height:
            continue
        ratio = (B - A) / max(Cc - B, 1)
        if not 0.5 <= ratio <= 2:
            continue
        if abs(n2 - n1) > 0.4 * height:
            continue
        if h[A - 20:A].max() <= neck_avg:          # tendance baissière avant la figure
            continue
        slope = (n2 - n1) / max(i2 - i1, 1)
        nf = lambda j, i1=i1, n1=n1, slope=slope: n1 + slope * (j - i1)
        b = first_break(Cc, nf, l[Cc])
        if b is None:
            continue
        figs.append(dict(kind="ETE inversée" if d == 1 else "ETE",
                         pts=[(A, l[A]), (i1, n1), (B, l[B]), (i2, n2), (Cc, l[Cc])],
                         neck=(i1, n1, b, nf(b)), brk=b, stop=l[Cc],
                         target=nf(b) + height, bonus=False))

    out = []
    for f in figs:
        b = f["brk"]
        if b < m - 3:                                  # cassure récente seulement
            continue
        neck_at = f["neck"][3]
        sl = f["stop"] - C.SL_BUFFER_ATR * a[b]
        out.append(dict(
            setup="S2", dir=d, tf=tf, symbol=symbol, kind=f["kind"],
            key=f"S2|{symbol}|{tf}|{f['kind']}|{df.index[f['pts'][0][0]].isoformat()}",
            phase="armed", brk_t=str(df.index[b]),
            zone=zone(d, neck_at - 0.3 * a[b], neck_at + 0.2 * a[b]),
            pts=[(str(df.index[k]), d * p) for k, p in f["pts"]],
            neck=[(str(df.index[f["neck"][0]]), d * f["neck"][1]), (str(df.index[b]), d * neck_at)],
            stop_ref=d * sl, target=d * f["target"], atr=float(a[b]),
            stars=3 + int(f["bonus"]), why=["sweep sur 2e point"] if f["bonus"] else [],
            invalid_close=d * f["stop"],
        ))
    return out


def _channel_core(df, a, symbol, tf, d):
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    a = a.values
    ph, pl = pivots(df, C.SWING_N)
    m = len(df)
    lows = [k for k in range(max(0, m - 120), m - C.SWING_N) if pl[k]]
    highs = [k for k in range(max(0, m - 120), m - C.SWING_N) if ph[k]]
    if len(lows) < 2 or len(highs) < 2:
        return []
    q1, q2 = lows[-2], lows[-1]
    r1, r2 = highs[-2], highs[-1]
    if l[q2] <= l[q1] or h[r2] <= h[r1]:
        return []
    s_lo = (l[q2] - l[q1]) / (q2 - q1)
    s_hi = (h[r2] - h[r1]) / (r2 - r1)
    if s_lo <= 0 or s_hi <= 0 or abs(s_lo - s_hi) > 0.3 * max(s_lo, s_hi):
        return []
    lo_f = lambda j: l[q1] + s_lo * (j - q1)
    hi_f = lambda j: h[r1] + s_hi * (j - r1)
    j = m - 1
    if j <= max(q2, r2):
        return []
    width = hi_f(j) - lo_f(j)
    if width < 2 * a[j]:
        return []
    if not (l[j] <= lo_f(j) + 0.15 * a[j] and c[j] >= lo_f(j) - 0.3 * a[j]):
        return []
    sl = min(l[j], lo_f(j)) - C.SL_BUFFER_ATR * a[j]
    day = df.index[j].strftime("%Y%m%d")
    return [dict(
        setup="S2", dir=d, tf=tf, symbol=symbol,
        kind="Canal haussier (rebond bas)" if d == 1 else "Canal baissier (rebond haut)",
        key=f"S2|{symbol}|{tf}|canal|{df.index[q1].isoformat()}|{day}",
        phase="touched", touch_t=str(df.index[j]),
        zone=zone(d, lo_f(j) - 0.3 * a[j], lo_f(j) + 0.15 * a[j]),
        chan=[[(str(df.index[q1]), d * l[q1]), (str(df.index[j]), d * lo_f(j))],
              [(str(df.index[r1]), d * h[r1]), (str(df.index[j]), d * hi_f(j))]],
        stop_ref=d * sl, target=d * hi_f(j), atr=float(a[j]), stars=3, why=[],
        invalid_close=d * (lo_f(j) - 0.5 * a[j]),
    )]


def setup2(df, symbol, tf, bias):
    if bias == 0 or len(df) < 80:
        return []
    a = atr(df, C.ATR_LEN)
    src = df if bias == 1 else flip(df)
    return _s2_core(src, a, symbol, tf, bias) + _channel_core(src, a, symbol, tf, bias)


def s2_retest(df, sig):
    """Pour une figure cassée : le prix revient-il tester la ligne de cou ?"""
    d = sig["dir"]
    sub = df[df.index > pd.Timestamp(sig["brk_t"])]
    lo, hi = sig["zone"]
    for t, row in sub.iterrows():
        if (d == 1 and row["close"] < sig["invalid_close"]) or (d == -1 and row["close"] > sig["invalid_close"]):
            return "invalid", None
        if (d == 1 and row["low"] <= hi) or (d == -1 and row["high"] >= lo):
            return "touched", t
    if len(sub) > 20:
        return "expired", None
    return "waiting", None


# ============================================================ confirmation M5
def m5_confirm(m5, touch_t, d, zone_lo, zone_hi):
    """CHoCH M5 dans le sens du trade + clôture du bon côté de l'EMA 20 M5."""
    t0 = pd.Timestamp(touch_t)
    hist = m5[m5.index >= t0 - pd.Timedelta(hours=3)]
    if len(hist) < 10:
        return "waiting", None
    src = hist if d == 1 else flip(hist)
    e = ema(m5["close"], C.EMA_M5).reindex(hist.index).values * d
    ph, _ = pivots(src, 2)
    h, l, c = src["high"].values, src["low"].values, src["close"].values
    far = zone_lo if d == 1 else -zone_hi           # bord opposé de la zone (miroir)
    start = int(np.searchsorted(hist.index.values, t0.to_datetime64()))
    count = 0
    for j in range(start, len(src)):
        count += 1
        if c[j] < far:
            return "invalid", None
        k = last_pivot_before(ph, j, 2)
        if k is not None and c[j] > h[k] and c[j] > e[j]:
            return "confirmed", (hist.index[j], float(hist["close"].values[j]))
        if count >= C.CONFIRM_MAX_M5:
            return "expired", None
    return "waiting", None


# ============================================================ SETUP 3 : Double Structure
def _ds_core(df, a, e100, symbol, tf, d):
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    a = a.values
    e = e100.values
    n = 3
    ph, pl = pivots(df, n)
    m = len(df)
    j = m - 1
    w0 = max(n, m - C.DS_LOOKBACK)
    highs = [k for k in range(w0, m - n) if ph[k]]
    if len(highs) < 3:
        return []
    # --- Structure 1 : ligne baissière qui colle au plus grand nombre de sommets
    best = None
    for ai, s in enumerate(highs):
        for e2 in highs[ai + 1:]:
            slope = (h[e2] - h[s]) / (e2 - s)
            if slope >= 0:
                continue
            line = lambda k, s=s, slope=slope: h[s] + slope * (k - s)
            seg = [k for k in highs if s <= k <= e2 + 40]
            above = [k for k in seg if h[k] - line(k) > 0.35 * a[k]]
            if len(above) > 1:
                continue
            touches = sum(1 for k in seg if abs(h[k] - line(k)) <= 0.35 * a[k])
            if touches < 3:
                continue
            score = (touches, e2)
            if best is None or score > best[0]:
                best = (score, s, e2, slope)
    if best is None:
        return []
    _, s, e2, slope = best
    line = lambda k: h[s] + slope * (k - s)
    T = s + int(np.argmin(l[s:j + 1]))                 # creux de fin de tendance
    if T >= j - 10 or h[s] - l[T] < 6 * a[T]:
        return []
    # la ligne doit coller au prix en fin de tendance (contrôle Benjamin)
    if h[max(T - 3, 0):T + 4].max() < line(T) - 2.5 * a[T]:
        return []
    # la ligne doit être cassée en clôture dans la structure 2
    brk = next((k for k in range(e2 + 1, j + 1) if c[k] > line(k)), None)
    if brk is None:
        return []
    # --- Structure 2 et zone psychologique (borne haute = résistance à casser)
    s2_highs = [k for k in range(T, j - n + 1) if ph[k]]
    if not s2_highs:
        return []
    last = s2_highs[-1]                                 # impact le plus récent
    lvl = h[last]
    impacts = [k for k in range(w0, j - n + 1) if (ph[k] or pl[k]) and
               (abs(h[k] - lvl) <= 0.6 * a[k] or abs(l[k] - lvl) <= 0.6 * a[k])]
    if len(impacts) < 2:
        return []
    s2_imp = [k for k in s2_highs if abs(h[k] - lvl) <= 0.6 * a[k]]
    z_lo = min(max(o[k], c[k]) for k in s2_imp)
    tap = [k for k in range(T, j) if h[k] >= z_lo]
    z_hi = max([c[k] for k in tap] + [z_lo]) + 0.02 * a[j]   # aucune clôture au-dessus
    width = z_hi - z_lo
    if width < 0.15 * a[j]:
        z_lo = z_hi - 0.15 * a[j]
    elif width > 1.2 * a[j]:
        z_lo = z_hi - 1.2 * a[j]
    # forme de la structure 2 (descriptif)
    s2_lows = [k for k in range(T, j - n + 1) if pl[k]]
    if len(s2_lows) >= 3 and l[s2_lows[-2]] < min(l[s2_lows[-1]], l[s2_lows[-3]]):
        kind = "ETE inversée" if d == 1 else "ETE"
    elif len(s2_lows) >= 2 and abs(l[s2_lows[-1]] - l[s2_lows[-2]]) <= 0.4 * a[j]:
        kind = "Double creux" if d == 1 else "Double sommet"
    else:
        kind = "Consolidation"
    archi = "Détachée" if brk <= T + 3 or T >= e2 else "2-en-1"
    # --- Stop (Dow), TP (clôture au début de la ligne), entrée
    lows_before = [k for k in range(T, j) if pl[k] and k + n <= j]
    sl_pt = l[lows_before[-1]] if lows_before else l[T:j].min()
    sl = sl_pt - 0.2 * a[j]
    tp = max(c[max(s - 1, 0):s + 2])
    ema_ok = c[j] > e[j]
    common = dict(start_idx_t=str(df.index[s]), setup="S3", dir=d, tf=tf, symbol=symbol, kind=kind, archi=archi,
                  line=[(str(df.index[s]), d * h[s]), (str(df.index[min(brk + 4, j)]), d * line(min(brk + 4, j)))],
                  zone=zone(d, z_lo, z_hi), zone_t0=str(df.index[impacts[0]]),
                  target=d * tp, tp_t=str(df.index[s]), atr=float(a[j]),
                  stop_ref=d * sl, ema_ok=bool(ema_ok))
    base_key = f"S3|{symbol}|{tf}|{df.index[s].isoformat()}|{d}"
    # déclencheur : 1re clôture franche au-dessus de la zone
    buf = 0.15 * a[j]
    prev_above = any(c[k] > z_hi for k in range(last + 1, j))
    if c[j] > z_hi + buf and not prev_above and ema_ok:
        entry = c[j]
        rr = (tp - entry) / max(entry - sl, 1e-9)
        if rr >= C.DS_MIN_RR:
            return [dict(common, key=base_key + "|VALID", phase="valid", entry=d * entry,
                         rr=float(rr), t=str(df.index[j]))]
        return []
    # pré-alerte : le prix est dans la zone, tout est prêt sauf la clôture
    if z_lo - 0.3 * a[j] <= c[j] <= z_hi and ema_ok:
        hyp = z_hi + buf
        rr = (tp - hyp) / max(hyp - sl, 1e-9)
        if rr >= C.DS_MIN_RR:
            return [dict(common, key=base_key + "|WAIT", phase="wait", entry=d * hyp,
                         rr=float(rr), t=str(df.index[j]))]
    return []


def setup3(df, symbol, tf):
    if len(df) < C.EMA_DS + 50:
        return []
    a = atr(df, C.ATR_LEN)
    e = ema(df["close"], C.EMA_DS)
    # achat = retournement d'une structure 1 baissière ; vente = l'inverse
    return _ds_core(df, a, e, symbol, tf, 1) + _ds_core(flip(df), a, -e, symbol, tf, -1)
