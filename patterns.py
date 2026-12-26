# -*- coding: utf-8 -*-
"""Détecteurs de setups v3 (règles Forexagone). Version ACHAT ; VENTE = miroir.
Option B : événement CASSURE + événement PULL BACK pour chaque figure."""
import numpy as np
import pandas as pd

import config as C
from engine import atr, ema, pivots, flip

GREEN, RED, BLUE, ORANGE, PURPLE, GREY = "#26a69a", "#ef5350", "#2962ff", "#ff9800", "#7e57c2", "#78909c"

def unflip(prims, d):
    if d == 1:
        return prims
    out = []
    for p in prims:
        k = p[0]
        if k == "arrow":
            out.append((k, p[1], -p[2], -p[3], p[4]))
        elif k == "arc":
            out.append((k, p[1], -p[2], p[3], -p[4]))
        elif k == "zone":
            out.append((k, p[1], -p[3], -p[2], p[4], p[5]))
        elif k == "band":
            out.append((k, p[1], -p[2], p[3], -p[4], p[5], p[6], p[7]))
        elif k == "line":
            out.append((k, p[1], -p[2], p[3], -p[4], p[5], p[6], p[7]))
        elif k == "hline":
            out.append((k, p[1], p[2], -p[3], p[4], p[5], p[6]))
        elif k == "poly":
            out.append((k, [(t, -y) for t, y in p[1]], p[2]))
        elif k == "target":
            out.append((k, p[1], -p[2], -p[3], p[4]))
        elif k == "bracket":
            out.append((k, p[1], p[2], -p[3], p[4]))
        elif k == "marker":
            out.append((k, p[1], -p[2], -p[3]))
        else:
            out.append(p)
    return out

def _ev(code, name, tf, sym, d, df, j, zone_raw, stop_raw, target_raw, prims, info=None, tlabel="objectif", ps=None):
    ps = d if ps is None else ps
    lo, hi = sorted([ps * zone_raw[0], ps * zone_raw[1]])
    t = df.index[j]
    return dict(code=code, name=name, tf=tf, symbol=sym, dir=d, j=j, t=str(t),
                tclose=str(t + pd.Timedelta(minutes=tf)), zone=(lo, hi), stop=ps * stop_raw,
                target=ps * target_raw, target_label=tlabel, entry_hint=ps * df["close"].values[j],
                draw=unflip(prims, ps), info=info or [],
                key=f"{code}|{sym}|{tf}|{t.isoformat()}|{d}")

def _T(df, k):
    return str(df.index[min(max(k, 0), len(df) - 1)])

# ------------------------------------------------------------ outils option B
def _pullback(h, l, c, brk, line, A, target, m):
    """Retour sur la ligne cassée après s'en être éloigné d'au moins 0,5 ATR."""
    moved = False
    for k in range(brk + 1, min(brk + 31, m)):
        if c[k] >= target:
            return None
        if c[k] < line(k) - 0.6 * A:
            return None
        if h[k] >= line(k) + 0.5 * A:
            moved = True
        if moved and l[k] <= line(k) + 0.25 * A:
            return k
    return None

def _pair(code, name, tf, sym, d, df, brk, trig, zone_at, stop_brk, stop_trig,
          target, prims, info, tlabel, A):
    """Émet l'événement CASSURE et, si il existe, l'événement PULL BACK."""
    c = df["close"].values
    out = []
    for j, phase, stop in [(brk, "CASSURE", stop_brk), (trig, "PULL BACK", stop_trig)]:
        if j is None:
            continue
        risk = c[j] - stop
        if risk <= 0 or risk > getattr(C, "MAX_RISK_ATR", 2.0) * A:
            continue
        if target - c[j] < getattr(C, "MIN_TARGET_R", 1.2) * risk:
            continue
        out.append(_ev(code, f"{name} · {phase}", tf, sym, d, df, j, zone_at(j),
                       stop, target, prims, info + [f"phase : {phase.lower()}"], tlabel))
    return out

# ============================================================ DOUBLE CREUX / SOMMET
def _double_core(df, a, sym, tf, d):
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    ph, pl = pivots(h, l, C.PIVOT_N)
    lows = np.where(pl)[0]
    m, out, seen = len(df), [], set()
    for p1, p2 in zip(lows[:-1], lows[1:]):
        if not (10 <= p2 - p1 <= 120) or (p1, p2) in seen:
            continue
        A = a[p2]
        if abs(l[p1] - l[p2]) > 0.35 * A:
            continue
        mid = p1 + int(np.argmax(h[p1:p2 + 1]))
        neck, low = h[mid], min(l[p1], l[p2])
        height = neck - low
        if height < 2.5 * A:
            continue
        if p1 < 5 or h[max(0, p1 - 40):p1].max() < neck + 0.3 * height:
            continue
        brk = None
        for j in range(p2 + 1, min(p2 + 41, m)):
            if c[j] < low - 0.1 * A:
                break
            if c[j] > neck + 0.1 * A:
                brk = j
                break
        if brk is None:
            continue
        seen.add((p1, p2))
        line = lambda k: neck
        trig = _pullback(h, l, c, brk, line, A, neck + height, m)
        sweep = l[p2] < l[p1]
        name = "Double creux" if d == 1 else "Double sommet"
        lab2 = ("Creux 2" if d == 1 else "Sommet 2") + (" (sweep)" if sweep else "")
        prims = [("arrow", _T(df, p1), l[p1], 1, "Creux 1" if d == 1 else "Sommet 1"),
                 ("arrow", _T(df, p2), l[p2], 1, lab2),
                 ("arc", _T(df, p1), l[p1], 10, 1), ("arc", _T(df, p2), l[p2], 10, 1),
                 ("hline", _T(df, p1), _T(df, p2), low, GREY, "", False),
                 ("zone", _T(df, p1), neck - 0.3 * A, neck + 0.25 * A, PURPLE, "LIGNE DE COU (zone)"),
                 ("target", _T(df, brk), neck, neck + height, "Objectif de la figure")]
        info = ["2e point = sweep de liquidité"] if sweep else []
        stop_trig = (min(l[trig], neck - 0.35 * A) - C.SL_MARGE_ATR * A) if trig else None
        out += _pair("DOUBLE", name, tf, sym, d, df, brk, trig,
                     lambda k: (neck - 0.3 * A, neck + 0.25 * A),
                     neck - 0.75 * A, stop_trig, neck + height, prims, info,
                     "objectif de la figure", A)
    return out

# ============================================================ ÉPAULE-TÊTE-ÉPAULE
def _hs_core(df, a, sym, tf, d):
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    ph, pl = pivots(h, l, C.PIVOT_N)
    lows = np.where(pl)[0]
    m, out = len(df), []
    for A_, B_, C_ in zip(lows[:-2], lows[1:-1], lows[2:]):
        if C_ - A_ > 150 or B_ - A_ < 5 or C_ - B_ < 5 or A_ < 10:
            continue
        A = a[C_]
        i1 = A_ + int(np.argmax(h[A_:B_ + 1]))
        i2 = B_ + int(np.argmax(h[B_:C_ + 1]))
        n1, n2 = h[i1], h[i2]
        navg = (n1 + n2) / 2
        height = navg - l[B_]
        if height < 2.5 * A:
            continue
        if min(l[A_], l[C_]) - l[B_] < 0.5 * A:
            continue
        if abs(l[A_] - l[C_]) > 0.5 * A:
            continue
        if abs(n2 - n1) > 0.4 * A:
            continue
        if not 0.4 <= (B_ - A_) / max(C_ - B_, 1) <= 2.5:
            continue
        if h[max(0, A_ - 40):A_].max() < navg + 0.3 * height:
            continue
        line = lambda k: navg
        brk = None
        for j in range(C_ + 1, min(C_ + 41, m)):
            if c[j] < l[C_] - 0.1 * A:
                break
            if c[j] > navg + 0.1 * A:
                brk = j
                break
        if brk is None:
            continue
        trig = _pullback(h, l, c, brk, line, A, navg + height, m)
        name = "ETE inversée" if d == 1 else "Épaule-Tête-Épaule"
        prims = [("arrow", _T(df, A_), l[A_], 1, "Épaule"), ("arrow", _T(df, B_), l[B_], 1, "Tête"),
                 ("arrow", _T(df, C_), l[C_], 1, "Épaule"),
                 ("arc", _T(df, A_), l[A_], 10, 1), ("arc", _T(df, B_), l[B_], 14, 1),
                 ("arc", _T(df, C_), l[C_], 10, 1),
                 ("zone", _T(df, i1), navg - 0.3 * A, navg + 0.25 * A, PURPLE, "LIGNE DE COU (zone)"),
                 ("target", _T(df, brk), navg, navg + height, "Objectif (hauteur de la tête)")]
        stop_trig = (min(l[trig], navg - 0.35 * A) - C.SL_MARGE_ATR * A) if trig else None
        out += _pair("ETE", name, tf, sym, d, df, brk, trig,
                     lambda k: (navg - 0.3 * A, navg + 0.25 * A),
                     navg - 0.75 * A, stop_trig, navg + height, prims, [],
                     "objectif de la figure", A)
    return out

# ============================================================ CANAL
def _fit(xs, ys, s):
    b = np.mean([y - s * x for x, y in zip(xs, ys)])
    return b, max(abs(y - (s * x + b)) for x, y in zip(xs, ys))

def _channel_core(df, a, sym, tf, d):
    """Canal montant (miroir = canal descendant). Rebond sur la droite basse,
    plus cassure de la droite basse avec pull back (sens opposé)."""
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    n = 4
    ph, pl = pivots(h, l, n)
    PH, PL = np.where(ph)[0], np.where(pl)[0]
    m, out = len(df), []
    last_ch = None
    name = "Canal montant" if d == 1 else "Canal descendant"
    for j in range(60, m):
        lows = PL[(PL <= j - n) & (PL >= j - 200)][-3:]
        highs = PH[(PH <= j - n) & (PH >= j - 200)][-3:]
        if len(lows) < 3 or len(highs) < 3:
            continue
        s_lo = np.polyfit(lows, l[lows], 1)[0]
        s_hi = np.polyfit(highs, h[highs], 1)[0]
        if s_lo <= 0 or s_hi <= 0 or abs(s_lo - s_hi) > 0.3 * max(s_lo, s_hi):
            continue
        s = (s_lo + s_hi) / 2
        A = a[j]
        if s < 0.005 * A:
            continue
        b_lo, r_lo = _fit(lows, l[lows], s)
        b_hi, r_hi = _fit(highs, h[highs], s)
        if max(r_lo, r_hi) > 0.4 * A:
            continue
        lo = lambda k: s * k + b_lo
        hi = lambda k: s * k + b_hi
        width = hi(j) - lo(j)
        start = min(lows[0], highs[0])
        if width < C.MIN_FIG_ATR * A or j - start < getattr(C, "CHANNEL_MIN_BARS", 50):
            continue
        prims_base = [("line", _T(df, start), lo(start), _T(df, j), lo(j), BLUE, "CANAL", True),
                      ("line", _T(df, start), hi(start), _T(df, j), hi(j), BLUE, "", True)]
        prims_base += [("marker", _T(df, k), l[k], 1) for k in lows]
        prims_base += [("marker", _T(df, k), h[k], -1) for k in highs]
        if l[j] <= lo(j) + 0.2 * A and c[j] >= lo(j) - 0.2 * A and l[j - 1] > lo(j - 1) + 0.2 * A:
            stop, target = lo(j) - 0.6 * A, hi(j)
            risk = c[j] - stop
            if 0 < risk <= getattr(C, "MAX_RISK_ATR", 2.0) * A and \
               target - c[j] >= getattr(C, "MIN_TARGET_R", 1.2) * risk:
                prims = prims_base + [("zone", _T(df, j - 3), lo(j) - 0.3 * A, lo(j) + 0.3 * A, BLUE, "BORD DU CANAL"),
                                      ("target", _T(df, j), lo(j), hi(j), "Bord opposé")]
                out.append(_ev("CANAL", f"{name} · REBOND", tf, sym, d, df, j,
                               (lo(j) - 0.3 * A, lo(j) + 0.3 * A), stop, target, prims,
                               ["phase : rebond"], "bord opposé du canal"))
        ch_id = (int(lows[0]), int(highs[0]))
        if c[j] < lo(j) - 0.2 * A and c[j - 1] >= lo(j - 1) - 0.2 * A and last_ch != ch_id:
            last_ch = ch_id
            target = lo(j) - width
            top = h[max(0, j - 10):j + 1].max()
            stop_brk = min(top, lo(j) + 0.75 * A) + C.SL_MARGE_ATR * A
            trig, moved = None, False
            for k in range(j + 1, min(j + 31, m)):
                if c[k] <= target:
                    break
                if c[k] > lo(k) + 0.6 * A:
                    break
                if l[k] <= lo(k) - 0.5 * A:
                    moved = True
                if moved and h[k] >= lo(k) - 0.25 * A:
                    trig = k
                    break
            for jj, phase, stop in [(j, "CASSURE", stop_brk),
                                    (trig, "PULL BACK",
                                     (max(h[trig], lo(trig) + 0.35 * A) + C.SL_MARGE_ATR * A) if trig else None)]:
                if jj is None:
                    continue
                risk = stop - c[jj]
                if risk <= 0 or risk > getattr(C, "MAX_RISK_ATR", 2.0) * A:
                    continue
                if c[jj] - target < getattr(C, "MIN_TARGET_R", 1.2) * risk:
                    continue
                prims = prims_base + [("zone", _T(df, jj - 3), lo(jj) - 0.3 * A, lo(jj) + 0.3 * A, RED, "DROITE CASSÉE"),
                                      ("target", _T(df, jj), c[jj], target, "Largeur du canal")]
                out.append(_ev("CANAL", f"{name} · {phase}", tf, sym, -d, df, jj,
                               (lo(jj) - 0.3 * A, lo(jj) + 0.3 * A), stop, target, prims,
                               [f"phase : {phase.lower()}"], "largeur du canal", ps=d))
    return out

# ============================================================ TRIANGLE ASCENDANT / DESCENDANT
def _triangle_core(df, a, sym, tf, d):
    """Achat = triangle ascendant. Miroir = triangle descendant.
    Cassure avant 75% de la longueur (livre)."""
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    n = 4
    ph, pl = pivots(h, l, n)
    PH, PL = np.where(ph)[0], np.where(pl)[0]
    m, out, done = len(df), [], set()
    for j in range(60, m):
        hs = PH[(PH <= j - n) & (PH >= j - 120)][-2:]
        ls = PL[(PL <= j - n) & (PL >= j - 120)][-2:]
        if len(hs) < 2 or len(ls) < 2:
            continue
        start = min(hs[0], ls[0])
        if j - start < 20:
            continue
        A = a[j]
        res = (h[hs[0]] + h[hs[1]]) / 2
        if abs(h[hs[0]] - h[hs[1]]) > 0.35 * A:
            continue
        sl = (l[ls[1]] - l[ls[0]]) / (ls[1] - ls[0])
        if sl < 0.02 * A:
            continue
        lf = lambda k: l[ls[0]] + sl * (k - ls[0])
        w0 = res - lf(start)
        if w0 < 2.5 * A:
            continue
        apex = start + w0 / sl
        if apex <= j or (j - start) / (apex - start) > 0.75:
            continue
        if not (c[j] > res + 0.15 * A and c[j - 1] <= res + 0.15 * A):
            continue
        key = (int(hs[0]), int(ls[0]))
        if key in done:
            continue
        done.add(key)
        line = lambda k: res
        trig = _pullback(h, l, c, j, line, A, res + w0, m)
        name = "Triangle ascendant" if d == 1 else "Triangle descendant"
        prims = [("poly", [(_T(df, start), res), (_T(df, j), res),
                           (_T(df, j), lf(j)), (_T(df, start), lf(start))], GREY),
                 ("line", _T(df, start), res, _T(df, j), res, GREY, name.upper(), False),
                 ("line", _T(df, start), lf(start), _T(df, j), lf(j), GREY, "", False),
                 ("marker", _T(df, hs[0]), h[hs[0]], -1), ("marker", _T(df, hs[1]), h[hs[1]], -1),
                 ("marker", _T(df, ls[0]), l[ls[0]], 1), ("marker", _T(df, ls[1]), l[ls[1]], 1),
                 ("zone", _T(df, j - 2), res - 0.3 * A, res + 0.3 * A, ORANGE, "CASSURE"),
                 ("target", _T(df, j), res, res + w0, "Hauteur du triangle")]
        stop_trig = (min(l[trig], res - 0.35 * A) - C.SL_MARGE_ATR * A) if trig else None
        out += _pair("TRIANGLE", name, tf, sym, d, df, j, trig,
                     lambda k: (res - 0.3 * A, res + 0.3 * A),
                     res - 0.75 * A, stop_trig, res + w0, prims, [],
                     "hauteur du triangle", A)
    return out

# ============================================================ BISEAU DESCENDANT / ASCENDANT
def _wedge_core(df, a, sym, tf, d):
    """Achat = biseau descendant. Miroir = biseau ascendant.
    Objectif = retour au point de départ (livre)."""
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    n = 4
    ph, pl = pivots(h, l, n)
    PH, PL = np.where(ph)[0], np.where(pl)[0]
    m, out, done = len(df), [], set()
    for j in range(60, m):
        hs = PH[(PH <= j - n) & (PH >= j - 150)][-3:]
        ls = PL[(PL <= j - n) & (PL >= j - 150)][-3:]
        if len(hs) < 3 or len(ls) < 3:
            continue
        start = min(hs[0], ls[0])
        if j - start < 30:
            continue
        A = a[j]
        sh = (h[hs[-1]] - h[hs[0]]) / (hs[-1] - hs[0])
        sl = (l[ls[-1]] - l[ls[0]]) / (ls[-1] - ls[0])
        if not (sh < sl < 0) or sl - sh < 0.01 * A:
            continue
        hf = lambda k: h[hs[0]] + sh * (k - hs[0])
        lf = lambda k: l[ls[0]] + sl * (k - ls[0])
        if max(abs(h[k] - hf(k)) for k in hs) > 0.4 * A:
            continue
        if max(abs(l[k] - lf(k)) for k in ls) > 0.4 * A:
            continue
        w0, wj = hf(start) - lf(start), hf(j) - lf(j)
        if w0 < 3 * A or not (0.2 * w0 < wj < 0.6 * w0):
            continue
        if not (c[j] > hf(j) + 0.15 * A and c[j - 1] <= hf(j - 1) + 0.15 * A):
            continue
        key = (int(hs[0]), int(ls[0]))
        if key in done:
            continue
        done.add(key)
        target = h[start:start + 5].max()
        trig = _pullback(h, l, c, j, hf, A, target, m)
        name = "Biseau descendant" if d == 1 else "Biseau ascendant"
        prims = [("line", _T(df, start), hf(start), _T(df, j), hf(j), ORANGE, name.upper(), False),
                 ("line", _T(df, start), lf(start), _T(df, j), lf(j), ORANGE, "", False)]
        prims += [("marker", _T(df, k), h[k], -1) for k in hs]
        prims += [("marker", _T(df, k), l[k], 1) for k in ls]
        prims += [("zone", _T(df, j - 2), hf(j) - 0.3 * A, hf(j) + 0.3 * A, ORANGE, "CASSURE"),
                  ("target", _T(df, j), hf(j), target, "Départ de la figure")]
        stop_trig = (min(l[trig], hf(trig) - 0.35 * A) - C.SL_MARGE_ATR * A) if trig else None
        out += _pair("BISEAU", name, tf, sym, d, df, j, trig,
                     lambda k: (hf(k) - 0.3 * A, hf(k) + 0.3 * A),
                     hf(j) - 0.75 * A, stop_trig, target, prims,
                     ["figure faible selon le livre : prudence"],
                     "retour au départ de la figure", A)
    return out

# ============================================================ OB + LIQUIDITÉ + BOS
def _ob_core(df, a, e50, sym, tf, d):
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    n = 3
    ph, pl = pivots(h, l, n)
    m = len(df)
    out = []

    def last_piv(flags, j):
        for k in range(j - n, max(j - 80, -1), -1):
            if flags[k]:
                return k
        return None

    for i in range(40, m - 2):
        if c[i] - o[i] < 1.5 * a[i] or not (l[i + 1] > h[i - 1]):
            continue
        sh = last_piv(ph, i)
        if sh is None or max(c[i], c[i + 1]) <= h[sh]:
            continue
        ob = next((k for k in range(i - 1, max(i - 6, 0), -1) if c[k] < o[k]), None)
        if ob is None:
            continue
        if h[ob] - l[ob] > getattr(C, "OB_MAX_WIDTH_ATR", 1.2) * a[ob]:
            continue
        sweep = None
        for s in range(ob, max(ob - 20, n), -1):
            k = last_piv(pl, s)
            if k is not None and l[s] < l[k] and c[s] > l[k]:
                sweep = (s, k)
                break
        if sweep is None:
            continue
        L = l[sweep[0]:i + 1].min()
        age = getattr(C, "OB_MAX_AGE_BARS", 48)
        j = next((k for k in range(i + 2, min(i + age, m)) if l[k] <= h[ob]), None)
        if j is None or c[j] < l[ob]:
            continue
        H = h[i:j].max()
        f = lambda x: H - x * (H - L)
        if not (h[ob] >= f(0.786) and l[ob] <= f(0.5)):
            continue
        stars, why = 0, []
        if h[ob] >= f(0.786) and l[ob] <= f(0.618):
            stars += 1; why.append("OTE 0,618-0,786")
        if l[i + 1] - h[i - 1] > a[i]:
            stars += 1; why.append("gros FVG")
        if l[ob] - 0.2 * a[j] <= e50[j] <= h[ob] + 0.2 * a[j]:
            stars += 1; why.append("EMA 50 dans l'OB")
        if (sweep[0] - sweep[1]) >= 5:
            stars += 1; why.append("liquidité nette")
        if c[i] - o[i] >= 2.5 * a[i]:
            stars += 1; why.append("displacement très fort")
        if stars < C.OB_MIN_STARS:
            continue
        A = a[j]
        stop = l[ob] - C.SL_MARGE_ATR * A
        prims = [("hline", _T(df, sweep[1]), _T(df, sweep[0] + 2), l[sweep[1]], "black", "x  liquidité", True),
                 ("arrow", _T(df, sweep[0]), l[sweep[0]], 1, "sweep"),
                 ("bracket", _T(df, sh), _T(df, i + 1), h[sh], "BOS"),
                 ("zone", _T(df, ob), l[ob], h[ob], BLUE, "ORDER BLOCK"),
                 ("target", _T(df, j), h[ob], H, "Liquidité (sommet)")]
        out.append(_ev("OB", "OB + Liquidité + BOS", tf, sym, d, df, j, (l[ob], h[ob]), stop, H, prims,
                       [f"{'★' * stars} " + ", ".join(why)], "liquidité au sommet du mouvement"))
    return out

# ============================================================ DOUBLE STRUCTURE (Benjamin)
def _ds_core_at(o, h, l, c, a, e, ph, pl, j):
    n = 3
    w0 = max(n, j - 160)
    highs = [k for k in range(w0, j - n + 1) if ph[k]]
    if len(highs) < 3:
        return None
    best = None
    for ai, s in enumerate(highs):
        for e2 in highs[ai + 1:]:
            slope = (h[e2] - h[s]) / (e2 - s)
            if slope >= 0:
                continue
            seg = [k for k in highs if s <= k <= e2 + 40]
            if sum(1 for k in seg if h[k] - (h[s] + slope * (k - s)) > 0.35 * a[k]) > 1:
                continue
            touches = sum(1 for k in seg if abs(h[k] - (h[s] + slope * (k - s))) <= 0.35 * a[k])
            if touches >= 3 and (best is None or (touches, e2) > best[0]):
                best = ((touches, e2), s, e2, slope)
    if best is None:
        return None
    _, s, e2, slope = best
    line = lambda k: h[s] + slope * (k - s)
    T = s + int(np.argmin(l[s:j + 1]))
    if T >= j - 10 or h[s] - l[T] < 6 * a[T] or h[max(T - 3, 0):T + 4].max() < line(T) - 2.5 * a[T]:
        return None
    brk = next((k for k in range(e2 + 1, j + 1) if c[k] > line(k)), None)
    if brk is None:
        return None
    s2h = [k for k in range(T, j - n + 1) if ph[k]]
    if not s2h:
        return None
    last = s2h[-1]
    lvl = h[last]
    impacts = [k for k in range(w0, j - n + 1) if (ph[k] or pl[k]) and (abs(h[k] - lvl) <= 0.6 * a[k] or abs(l[k] - lvl) <= 0.6 * a[k])]
    if len(impacts) < 2:
        return None
    s2i = [k for k in s2h if abs(h[k] - lvl) <= 0.6 * a[k]]
    z_lo = min(max(o[k], c[k]) for k in s2i)
    z_hi = max([c[k] for k in range(T, j) if h[k] >= z_lo] + [z_lo]) + 0.02 * a[j]
    z_lo = min(max(z_lo, z_hi - 1.2 * a[j]), z_hi - 0.15 * a[j])
    if not (c[j] > z_hi + 0.15 * a[j] and not any(c[k] > z_hi for k in range(last + 1, j)) and c[j] > e[j]):
        return None
    lows_b = [k for k in range(T, j) if pl[k] and k + n <= j]
    sl = (l[lows_b[-1]] if lows_b else l[T:j].min()) - 0.2 * a[j]
    tp = max(c[max(s - 1, 0):s + 2])
    rr = (tp - c[j]) / max(c[j] - sl, 1e-12)
    if rr < getattr(C, "DS_MIN_RR", 2.0):
        return None
    s2l = [k for k in range(T, j - n + 1) if pl[k]]
    if len(s2l) >= 3 and l[s2l[-2]] < min(l[s2l[-1]], l[s2l[-3]]):
        kind = "ETE inversée"
    elif len(s2l) >= 2 and abs(l[s2l[-1]] - l[s2l[-2]]) <= 0.4 * a[j]:
        kind = "Double creux"
    else:
        kind = "Consolidation"
    return dict(s=s, brk=brk, T=T, line_j=line(min(brk + 4, j)), jline=min(brk + 4, j), z=(z_lo, z_hi),
                sl=sl, tp=tp, rr=rr, kind=kind, imp0=impacts[0],
                touches=[k for k in highs if abs(h[k] - line(k)) <= 0.35 * a[k] and s <= k <= e2 + 40])

def _ds_core(df, a, e100, sym, tf, d, start=None):
    o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
    ph, pl = pivots(h, l, 3)
    m = len(df)
    out = []
    j0 = max(C.EMA_DS + 50, start if start is not None else 0)
    last_s = None
    for j in range(j0, m):
        r = _ds_core_at(o, h, l, c, a, e100, ph, pl, j)
        if r is None or r["s"] == last_s:
            continue
        last_s = r["s"]
        kind = r["kind"] if d == 1 else {"ETE inversée": "ETE", "Double creux": "Double sommet"}.get(r["kind"], r["kind"])
        prims = [("line", _T(df, r["s"]), h[r["s"]], _T(df, r["jline"]), r["line_j"], RED, "Structure 1", False)]
        prims += [("marker", _T(df, k), h[k], -1) for k in r["touches"]]
        prims += [("zone", _T(df, r["imp0"]), r["z"][0], r["z"][1], PURPLE, "ZONE PSYCHOLOGIQUE"),
                  ("hline", _T(df, r["s"]), _T(df, m - 1), r["tp"], GREEN, "TAKE PROFIT (début structure 1)", False)]
        out.append(_ev("DS", f"Double Structure – {kind}", tf, sym, d, df, j, r["z"], r["sl"], r["tp"], prims,
                       [f"ratio initial {r['rr']:.2f}"], "début de la structure 1"))
    return out

# ============================================================ point d'entrée
def _detect(code, df, sym, tf, ds_start=None):
    if len(df) < 120:
        return []
    a = atr(df, C.ATR_LEN)
    fl = flip(df)
    if code == "DOUBLE":
        return _double_core(df, a, sym, tf, 1) + _double_core(fl, a, sym, tf, -1)
    if code == "ETE":
        return _hs_core(df, a, sym, tf, 1) + _hs_core(fl, a, sym, tf, -1)
    if code == "CANAL":
        return _channel_core(df, a, sym, tf, 1) + _channel_core(fl, a, sym, tf, -1)
    if code == "TRIANGLE":
        return _triangle_core(df, a, sym, tf, 1) + _triangle_core(fl, a, sym, tf, -1)
    if code == "BISEAU":
        return _wedge_core(df, a, sym, tf, 1) + _wedge_core(fl, a, sym, tf, -1)
    if code == "OB":
        e = ema(df["close"].values, 50)
        return _ob_core(df, a, e, sym, tf, 1) + _ob_core(fl, a, -e, sym, tf, -1)
    if code == "DS":
        e = ema(df["close"].values, C.EMA_DS)
        return _ds_core(df, a, e, sym, tf, 1, ds_start) + _ds_core(fl, a, -e, sym, tf, -1, ds_start)
    return []

def detect(code, df, sym, tf, ds_start=None):
    evs = _detect(code, df, sym, tf, ds_start)
    if evs:
        a = atr(df, C.ATR_LEN)
        for ev in evs:
            ev["atr"] = float(a[ev["j"]])
    return evs
