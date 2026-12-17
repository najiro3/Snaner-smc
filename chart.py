# -*- coding: utf-8 -*-
"""Les 3 images de chaque alerte : ① direction H4, ② setup, ③ confirmation et position."""
import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Ellipse, Arc, Polygon
import numpy as np
import pandas as pd

from engine import ema, fmt, pivots

G, R, BL, OR, PU, GR = "#26a69a", "#ef5350", "#2962ff", "#ff9800", "#7e57c2", "#9e9e9e"


def _fig():
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=110)
    return fig, ax


def _png(fig):
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def _candles(ax, df):
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    for i in range(len(df)):
        col = G if c[i] >= o[i] else R
        ax.vlines(i, l[i], h[i], color=col, lw=0.8)
        ax.add_patch(Rectangle((i - 0.33, min(o[i], c[i])), 0.66, max(abs(c[i] - o[i]), 1e-12), color=col, lw=0))


def _xmap(df):
    idx = df.index
    step = idx[-1] - idx[-2]

    def x(t):
        t = pd.Timestamp(t)
        if t <= idx[0]:
            return 0.0
        if t > idx[-1]:
            return len(idx) - 1 + (t - idx[-1]) / step
        return float(idx.searchsorted(t))
    return x


def _xticks(ax, df):
    ticks = list(range(0, len(df), max(len(df) // 6, 1)))
    ax.set_xticks(ticks)
    ax.set_xticklabels([df.index[i].tz_convert("Africa/Douala").strftime("%d/%m %H:%M") for i in ticks], fontsize=7)
    ax.tick_params(axis="y", labelsize=7)
    ax.grid(alpha=0.15)


def _ylim(ax, ys):
    ys = [y for y in ys if y is not None and np.isfinite(y)]
    lo, hi = min(ys), max(ys)
    pad = (hi - lo) * 0.08 + 1e-9
    ax.set_ylim(lo - pad, hi + pad)


# ============================================================ ① H4
def render_h4(h4, ctx, t, sym, d_lab):
    i = ctx.index_at(t)
    df = h4.iloc[max(0, i - 119):i + 1]
    fig, ax = _fig()
    _candles(ax, df)
    e = ema(h4["close"].values[:i + 1], 50)[-len(df):]
    ax.plot(range(len(df)), e, color=BL, lw=1.1, label="EMA 50 H4")
    right = len(df) + 6
    d, label, kind = ctx.at(t)
    h, l = df["high"].values, df["low"].values
    ph, pl = pivots(h, l, 3)
    if kind == "trend" and d != 0:
        piv = np.where(pl if d == 1 else ph)[0]
        piv = piv[piv >= len(df) - 90]
        y_all = l if d == 1 else h
        if len(piv) >= 2:
            pa = piv[np.argmin(y_all[piv])] if d == 1 else piv[np.argmax(y_all[piv])]
            later = [k for k in piv if k > pa and (y_all[k] > y_all[pa] if d == 1 else y_all[k] < y_all[pa])]
            if later:
                pb = later[-1]
                s = (y_all[pb] - y_all[pa]) / (pb - pa)
                col = G if d == 1 else R
                ax.plot([pa, right], [y_all[pa], y_all[pa] + s * (right - pa)], color=col, lw=1.8)
                ax.text(pa, y_all[pa], " ligne de tendance H4", fontsize=8, color=col, va="top" if d == 1 else "bottom")
    else:
        lo, hi = l[-60:].min(), h[-60:].max()
        x0 = len(df) - 60
        ax.add_patch(Rectangle((x0, lo), right - x0, hi - lo, fill=False, ec=PU, lw=1.4, ls="--"))
        ax.text(x0 + 1, lo, " RANGE H4", fontsize=8, color=PU, va="bottom", fontweight="bold")
    sup, res = ctx.zones(t)
    for zlo, zhi, k in res:
        ax.add_patch(Rectangle((0, zlo), right, zhi - zlo, color=R, alpha=0.2, lw=0))
        ax.text(right - 0.5, zhi, f"ZONE DE VENTE H4 ({k} touches)", ha="right", va="bottom", fontsize=7, color=R, fontweight="bold")
    for zlo, zhi, k in sup:
        ax.add_patch(Rectangle((0, zlo), right, zhi - zlo, color=G, alpha=0.2, lw=0))
        ax.text(right - 0.5, zlo, f"ZONE D'ACHAT H4 ({k} touches)", ha="right", va="top", fontsize=7, color=G, fontweight="bold")
    ax.set_xlim(-1, right + 1)
    _ylim(ax, [l.min(), h.max()] + [z[0] for z in sup + res] + [z[1] for z in sup + res])
    _xticks(ax, df)
    ax.legend(loc="upper left", fontsize=7, frameon=False)
    ax.set_title(f"① {sym} H4 – DIRECTION : {label} → {d_lab}", fontsize=10, loc="left", fontweight="bold")
    return _png(fig)


# ============================================================ ② SETUP
def render_setup(df_tf, ev, ema_len, title):
    t_end = pd.Timestamp(ev["t"])
    j = int(df_tf.index.searchsorted(t_end))
    first = min([pd.Timestamp(p[1]) for p in ev["draw"] if isinstance(p[1], str)] + [t_end])
    k0 = int(df_tf.index.searchsorted(first))
    a0 = max(0, min(k0 - 15, j - 110))
    df = df_tf.iloc[a0:j + 1]
    e = ema(df_tf["close"].values[:j + 1], ema_len)[-len(df):]
    fig, ax = _fig()
    _candles(ax, df)
    ax.plot(range(len(df)), e, color=BL, lw=1.0, alpha=0.8, label=f"EMA {ema_len}")
    x = _xmap(df)
    right = len(df) + 12
    ys = [df["low"].min(), df["high"].max()]
    span = df["high"].max() - df["low"].min()
    for p in ev["draw"]:
        k = p[0]
        if k == "arrow":
            _, t, y, side, lab = p
            dy = span * 0.07
            ax.annotate("", (x(t), y - side * dy * 0.15), (x(t), y - side * dy),
                        arrowprops=dict(arrowstyle="-|>", color=G if side == 1 else R, lw=2.2, mutation_scale=16))
            ax.text(x(t), y - side * dy * 1.25, lab, ha="center", va="top" if side == 1 else "bottom",
                    fontsize=8, color=G if side == 1 else R, fontweight="bold")
            ys.append(y - side * dy * 1.6)
        elif k == "arc":
            _, t, y, w, side = p
            hgt = span * 0.12
            ax.add_patch(Arc((x(t), y - side * span * 0.01), w, hgt, theta1=180 if side == 1 else 0,
                             theta2=360 if side == 1 else 180, color=BL, lw=1.2))
        elif k == "zone":
            _, t0, lo, hi, col, lab = p
            ax.add_patch(Rectangle((x(t0), lo), right - x(t0), hi - lo, color=col, alpha=0.28, lw=0))
            if lab:
                ax.text(right - 0.5, hi, lab, ha="right", va="bottom", fontsize=7.5, color=col, fontweight="bold")
            ys += [lo, hi]
        elif k == "band":
            _, t0, y0, t1, y1, half, col, lab = p
            xa, xb = x(t0), x(t1)
            s = (y1 - y0) / max(xb - xa, 1)
            yr = y0 + s * (right - xa)
            ax.add_patch(Polygon([[xa, y0 - half], [right, yr - half], [right, yr + half], [xa, y0 + half]], color=col, alpha=0.28, lw=0))
            ax.text(right - 0.5, yr + half, lab, ha="right", va="bottom", fontsize=7.5, color=col, fontweight="bold")
        elif k == "line":
            _, t0, y0, t1, y1, col, lab, ext = p
            xa, xb = x(t0), x(t1)
            if ext:
                s = (y1 - y0) / max(xb - xa, 1)
                xb, y1 = right, y0 + s * (right - xa)
            ax.plot([xa, xb], [y0, y1], color=col, lw=1.5)
            if lab:
                ax.text((xa + xb) / 2, (y0 + y1) / 2, " " + lab, fontsize=8, color=col, va="bottom", fontweight="bold")
        elif k == "hline":
            _, t0, t1, y, col, lab, dashed = p
            ax.hlines(y, x(t0), x(t1) if lab != "TAKE PROFIT (début structure 1)" else right, color=col, lw=1.3, ls="--" if dashed else "-")
            if lab:
                ax.text(x(t0), y, lab, fontsize=7.5, color=col, va="bottom", fontweight="bold")
            ys.append(y)
        elif k == "poly":
            ax.add_patch(Polygon([[x(t), y] for t, y in p[1]], color=p[2], alpha=0.18, lw=0))
        elif k == "target":
            _, t0, y0, y1, lab = p
            ax.annotate("", (right - 2, y1), (x(t0), y0), arrowprops=dict(arrowstyle="-|>", color=BL, lw=1.4, ls="--"))
            ax.text(right - 2, y1, " " + lab, fontsize=7.5, color=BL, va="center")
            ys.append(y1)
        elif k == "bracket":
            _, t0, t1, y, lab = p
            ax.plot([x(t0), x(t0), x(t1)], [y - span * 0.02, y, y], color="black", lw=1)
            ax.text((x(t0) + x(t1)) / 2, y, lab, ha="center", va="bottom", fontsize=8, fontweight="bold")
        elif k == "marker":
            _, t, y, side = p
            ax.plot(x(t), y - side * span * 0.015, marker="^" if side == 1 else "v", color=OR, ms=6)
    ax.set_xlim(-1, right + 10)
    _ylim(ax, ys)
    _xticks(ax, df)
    ax.legend(loc="upper left", fontsize=7, frameon=False)
    ax.set_title(title, fontsize=10, loc="left", fontweight="bold")
    return _png(fig)


# ============================================================ ③ CONFIRMATION + POSITION
def render_entry(df, ev, conf, lv, title, sym, n_show=60):
    jc = int(df.index.searchsorted(pd.Timestamp(conf["t"])))
    a0 = max(0, jc - n_show + 1)
    view = df.iloc[a0:jc + 1]
    fig, ax = _fig()
    _candles(ax, view)
    x = _xmap(view)
    right = len(view) + 14
    lo, hi = ev["zone"]
    ax.add_patch(Rectangle((0, lo), right, hi - lo, color=PU, alpha=0.2, lw=0))
    ax.text(1, hi, " ZONE DU SETUP", fontsize=7.5, color=PU, va="bottom", fontweight="bold")
    # bougie(s) de confirmation entourée(s)
    nc = conf.get("n_candles", 1)
    k1 = len(view) - 1
    k0 = k1 - nc + 1
    ylo, yhi = view["low"].values[k0:].min(), view["high"].values[k0:].max()
    ax.add_patch(Ellipse(((k0 + k1) / 2, (ylo + yhi) / 2), nc + 1.6, (yhi - ylo) * 1.6, fill=False, ec=OR, lw=2))
    lab = conf["pattern"] or "AMD – distribution"
    ax.text((k0 + k1) / 2, yhi + (yhi - ylo) * 0.9, lab, ha="center", fontsize=8.5, color=OR, fontweight="bold")
    am = conf.get("amd")
    if am:
        ta0, ta1, alo, ahi = am["asia"]
        xa0, xa1 = x(ta0), x(ta1)
        ax.add_patch(Rectangle((xa0, alo), max(xa1 - xa0, 2), ahi - alo, fill=False, ec=PU, lw=1.4, ls="--"))
        ax.text(xa0, ahi, " A – Accumulation (Asie)", fontsize=7.5, color=PU, va="bottom")
        tm, pm = am["manip"]
        ax.annotate("M – Manipulation", (x(tm), pm), (x(tm) - 10, pm), fontsize=7.5, color=R,
                    arrowprops=dict(arrowstyle="->", color=R))
        ax.text(k1 - 1, yhi, "D – Distribution  ", ha="right", fontsize=7.5, color=G, fontweight="bold")
    # position
    xe = len(view)
    en, sl = lv["entry"], lv["sl"]
    tops = [lv[k] for k in ("tp1", "tp2", "tp3") if lv.get(k) is not None]
    far = max(tops, key=lambda p: abs(p - en))
    ax.add_patch(Rectangle((xe, min(en, far)), right - xe, abs(far - en), color=G, alpha=0.16, lw=0))
    ax.add_patch(Rectangle((xe, min(en, sl)), right - xe, abs(sl - en), color=R, alpha=0.18, lw=0))
    lines = [("entry", "ENTRÉE", "black", "-"), ("sl", "STOP", R, "-"), ("tp1", "TP1 ½ + BE", G, "--"),
             ("tp2", "TP2", G, "--"), ("tp3", "TP3", G, "--")]
    for key, txt, col, ls in lines:
        p = lv.get(key)
        if p is None:
            continue
        ax.hlines(p, xe, right, color=col, lw=1, ls=ls)
        ax.text(right + 0.3, p, f"{txt} {fmt(p, sym)}", fontsize=7.5, color=col, va="center")
    ax.set_xlim(-1, right + 12)
    _ylim(ax, [view["low"].min(), view["high"].max(), lo, hi, en, sl] + tops)
    _xticks(ax, view)
    ax.set_title(title, fontsize=10, loc="left", fontweight="bold")
    return _png(fig)
