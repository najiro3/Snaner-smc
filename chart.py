# -*- coding: utf-8 -*-
"""Dessine l'image jointe à chaque alerte : bougies + zones + niveaux."""
import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import pandas as pd

from engine import ema, fmt

GREEN, RED, BLUE, ORANGE, GREY, PURPLE = "#26a69a", "#ef5350", "#2962ff", "#ff9800", "#9e9e9e", "#7e57c2"


def _x(df, t):
    """Horodatage -> position x (au-delà de la fin = futur)."""
    t = pd.Timestamp(t)
    if t <= df.index[0]:
        return 0
    if t > df.index[-1]:
        step = df.index[-1] - df.index[-2]
        return len(df) - 1 + (t - df.index[-1]) / step
    return int(df.index.searchsorted(t))


def render(df, sig, title, ema_len, levels=None, bars=110, future=22):
    """df : bougies de l'UT de la zone. levels : dict entrée/SL/TP1/TP2/TP3."""
    if sig.get("start_idx_t"):
        k = int(df.index.searchsorted(pd.Timestamp(sig["start_idx_t"])))
        bars = max(bars, len(df) - k + 8)
    e_full = ema(df["close"], ema_len)
    df = df.iloc[-bars:]
    sym, d = sig["symbol"], sig["dir"]
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=110)
    fig.patch.set_facecolor("white")
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    for i in range(len(df)):
        col = GREEN if c[i] >= o[i] else RED
        ax.vlines(i, l[i], h[i], color=col, lw=0.8)
        ax.add_patch(Rectangle((i - 0.33, min(o[i], c[i])), 0.66, max(abs(c[i] - o[i]), 1e-9),
                               color=col, lw=0))
    e = e_full.iloc[-len(df):]
    ax.plot(range(len(df)), e.values, color=BLUE, lw=1.2, label=f"EMA {ema_len}")
    right = len(df) - 1 + future

    # --- zone principale
    lo, hi = sig["zone"]
    t0 = sig.get("ob_t") or sig.get("zone_t0") or sig.get("brk_t") or sig.get("touch_t")
    x0 = max(_x(df, t0), 0)
    zcol = {"S1": "#b0bec5", "S2": "#ffe082", "S3": "#c5cae9"}[sig["setup"]]
    lab = {"S1": "ORDER BLOCK", "S2": "ZONE DE RETEST", "S3": "ZONE PSYCHOLOGIQUE"}[sig["setup"]]
    ax.add_patch(Rectangle((x0, lo), right - x0, hi - lo, color=zcol, alpha=0.55, lw=0))
    ax.text(max(x0, len(df) - 45) + 1, hi, lab, ha="left", va="bottom", fontsize=8, color="#37474f",
            fontweight="bold")

    # --- éléments propres à chaque setup
    if sig["setup"] == "S1":
        H, L = sig["H"], sig["L"]
        xs = _x(df, sig["sweep_t"])
        for f, p in zip((0.5, 0.618, 0.786), sig["fib"]):
            ax.hlines(p, xs, right, color=PURPLE, lw=0.7, ls=":")
            ax.text(right, p, f" {f}", color=PURPLE, fontsize=7, va="center")
        ax.hlines([H, L], xs, right, color=PURPLE, lw=0.7)
        ax.text(right, H, " 0 ($$$)", color=PURPLE, fontsize=7, va="center")
        ax.text(right, L, " 1", color=PURPLE, fontsize=7, va="center")
        fl, fh = sig["fvg"]
        fx = _x(df, sig["fvg_t"])
        ax.add_patch(Rectangle((fx, fl), 6, fh - fl, color=ORANGE, alpha=0.35, lw=0))
        ax.text(fx + 6, fh, "FVG", fontsize=7, color=ORANGE)
        bx = _x(df, sig["bos_t"])
        ax.hlines(sig["bos_p"], bx, _x(df, sig["disp_t"]) + 2, color="black", lw=0.9)
        ax.text(bx, sig["bos_p"], "BOS", fontsize=7, va="bottom")
        ax.annotate("sweep", (xs, sig["sweep_p"]), xytext=(xs - 6, sig["sweep_p"]),
                    fontsize=7, color=RED, arrowprops=dict(arrowstyle="->", color=RED, lw=0.7))
    elif sig["setup"] == "S2":
        if "pts" in sig:
            xs = [_x(df, t) for t, _ in sig["pts"]]
            ps = [p for _, p in sig["pts"]]
            ax.plot(xs, ps, color=ORANGE, lw=1.4, marker="o", ms=4)
            (ta, pa), (tb, pb) = sig["neck"]
            ax.plot([_x(df, ta), right], [pa, pb + (pb - pa) / max(_x(df, tb) - _x(df, ta), 1) * (right - _x(df, tb))],
                    color=ORANGE, ls="--", lw=1)
            ax.text(_x(df, ta), pa, "ligne de cou", fontsize=7, color=ORANGE, va="bottom")
        for seg in sig.get("chan", []):
            (ta, pa), (tb, pb) = seg
            xa, xb = _x(df, ta), _x(df, tb)
            k = (pb - pa) / max(xb - xa, 1)
            ax.plot([xa, right], [pa, pa + k * (right - xa)], color=ORANGE, lw=1.2)
    elif sig["setup"] == "S3":
        (ta, pa), (tb, pb) = sig["line"]
        xa, xb = _x(df, ta), _x(df, tb)
        ax.plot([xa, xb], [pa, pb], color=RED if d == 1 else GREEN, lw=1.6)
        ax.text((xa + xb) / 2, (pa + pb) / 2, "  Structure 1", fontsize=8, va="bottom", rotation=0)
        xt = _x(df, sig["tp_t"])
        ax.hlines(sig["target"], xt, right, color=GREEN, lw=1.4)
        ax.text(xt, sig["target"], "TAKE PROFIT", fontsize=8, color=GREEN, va="bottom", fontweight="bold")

    # --- outil position longue/courte
    if levels:
        xe = len(df) - 1
        en, sl = levels["entry"], levels["sl"]
        top = levels.get("tp3") or levels.get("tp")
        ax.add_patch(Rectangle((xe, min(en, top)), right - xe, abs(top - en), color=GREEN, alpha=0.18, lw=0))
        ax.add_patch(Rectangle((xe, min(en, sl)), right - xe, abs(sl - en), color=RED, alpha=0.18, lw=0))
        for name, col in (("entry", "black"), ("sl", RED), ("tp1", GREEN), ("tp2", GREEN), ("tp3", GREEN), ("tp", GREEN)):
            if name in levels:
                p = levels[name]
                ax.hlines(p, xe, right, color=col, lw=0.9, ls="-" if name in ("entry", "sl") else "--")
                txt = {"entry": "ENTRÉE", "sl": "STOP", "tp1": "TP1 ½ + BE", "tp2": "TP2", "tp3": "TP3", "tp": "TP"}[name]
                ax.text(right + 0.3, p, f"{txt} {fmt(p, sym)}", fontsize=7.5, color=col, va="center")

    ax.set_xlim(-1, right + 9)
    ys = [l.min(), h.max(), lo, hi] + (list(levels.values()) if levels else [])
    pad = (max(ys) - min(ys)) * 0.06
    ax.set_ylim(min(ys) - pad, max(ys) + pad)
    ticks = list(range(0, len(df), max(len(df) // 6, 1)))
    ax.set_xticks(ticks)
    ax.set_xticklabels([df.index[i].tz_convert("Africa/Douala").strftime("%d/%m %H:%M") for i in ticks], fontsize=7)
    ax.tick_params(axis="y", labelsize=7)
    ax.grid(alpha=0.15)
    ax.legend(loc="upper left", fontsize=7, frameon=False)
    ax.set_title(title, fontsize=10, loc="left", fontweight="bold")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()
