# -*- coding: utf-8 -*-
"""Scanner SMC -> alertes Telegram avec image.
Lancé toutes les 5 minutes par GitHub Actions. Ne passe AUCUN ordre."""
import json
import os
import sys
import traceback

import pandas as pd
import requests

import config as C
from chart import render
from engine import fetch_5m, resample, h4_bias, in_sessions, news_block, fmt
import setups as S

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
DRY = os.environ.get("DRY_RUN") == "1"          # test : images enregistrées au lieu d'envoyées
OUT_DIR = os.environ.get("OUT_DIR", "alertes_test")

NAMES = {"S1": "Setup 1 · Order Block (Kasper)", "S2": "Setup 2 · Figure", "S3": "Setup 3 · Double Structure (Benjamin)"}


# ------------------------------------------------------------ Telegram
def send(text, png=None):
    if DRY or not TOKEN:
        os.makedirs(OUT_DIR, exist_ok=True)
        k = len(os.listdir(OUT_DIR))
        with open(os.path.join(OUT_DIR, f"{k:03d}.txt"), "w", encoding="utf-8") as f:
            f.write(text)
        if png:
            with open(os.path.join(OUT_DIR, f"{k:03d}.png"), "wb") as f:
                f.write(png)
        print("---- ALERTE ----\n" + text)
        return
    base = f"https://api.telegram.org/bot{TOKEN}"
    if png:
        r = requests.post(f"{base}/sendPhoto", data={"chat_id": CHAT, "caption": text[:1024], "parse_mode": "HTML"},
                          files={"photo": ("alerte.png", png)}, timeout=30)
    else:
        r = requests.post(f"{base}/sendMessage", data={"chat_id": CHAT, "text": text, "parse_mode": "HTML"}, timeout=30)
    if not r.ok:
        print("Erreur Telegram :", r.text)


# ------------------------------------------------------------ messages
def side(d):
    return "🟢 ACHAT" if d == 1 else "🔴 VENTE"


def side_plain(d):
    return "ACHAT" if d == 1 else "VENTE"


def ecart(p, cur, sym):
    diff = p - cur
    return f"{fmt(p, sym)} ({'+' if diff >= 0 else '−'}{fmt(abs(diff), sym)})"


def stars_txt(sig):
    return "⭐" * int(sig.get("stars") or 0)


def msg_zone(sig, cur):
    sym = sig["symbol"]
    lo, hi = sig["zone"]
    head = "⚠️ ZONE TOUCHÉE" if sig["setup"] == "S1" else ("⚠️ CASSURE" if sig.get("phase") == "armed" else "⚠️ ZONE TOUCHÉE")
    lines = [f"<b>{head} – {sym} M{sig['tf']}</b>  {stars_txt(sig)}",
             f"{NAMES[sig['setup']]}" + (f" · {sig['kind']}" if sig.get("kind") else ""),
             f"Sens prévu : {side(sig['dir'])}",
             f"Zone : {fmt(lo, sym)} – {fmt(hi, sym)}",
             f"Prix actuel (source) : {fmt(cur, sym)}"]
    if sig.get("why"):
        lines.append("Atouts : " + ", ".join(sig["why"]))
    if sig["setup"] == "S2" and sig.get("phase") == "armed":
        lines.append("👉 Attends le RETOUR sur la ligne cassée, puis la confirmation M5.")
    else:
        lines.append("👉 N'entre PAS encore. Attends la confirmation M5.")
    return "\n".join(lines)


def levels_for(sig, entry):
    d = sig["dir"]
    sl = sig["stop_ref"]
    R = abs(entry - sl)
    return dict(entry=entry, sl=sl, tp1=entry + d * R, tp2=entry + d * 2 * R, tp3=sig["target"]), R


def msg_entry(sig, lv, R, cur, conf_t):
    sym = sig["symbol"]
    rr3 = abs(lv["tp3"] - lv["entry"]) / R
    t = pd.Timestamp(conf_t).tz_convert(C.LOCAL_TZ)
    return "\n".join([
        f"<b>{side(sig['dir'])} – CONFIRMATION M5 – ENTRER</b>",
        f"<b>{sym}</b> · zone M{sig['tf']} · {NAMES[sig['setup']]}" + (f" · {sig['kind']}" if sig.get("kind") else ""),
        f"{stars_txt(sig)}  Confirmé à {t:%H:%M}",
        "",
        f"Entrée : {ecart(lv['entry'], cur, sym)}",
        f"Stop : {ecart(lv['sl'], cur, sym)}",
        f"TP1 (1R) : {ecart(lv['tp1'], cur, sym)} → ferme ½ + BE",
        f"TP2 (2R) : {ecart(lv['tp2'], cur, sym)}",
        f"TP3 ({rr3:.1f}R) : {ecart(lv['tp3'], cur, sym)}",
        "",
        "(entre parenthèses : écart avec le prix actuel – reporte l'écart sur ton prix Exness)",
        C.RISK_TEXT,
    ])


def msg_ds(sig, cur):
    sym = sig["symbol"]
    lo, hi = sig["zone"]
    valid = sig["phase"] == "valid"
    head = f"{side(sig['dir'])} – DOUBLE STRUCTURE – VALIDÉ" if valid else "⏳ DOUBLE STRUCTURE – À ATTENDRE"
    lines = [f"<b>{head}</b>",
             f"<b>{sym} M{sig['tf']}</b> · Structure 2 : {sig['kind']} ({sig['archi']})",
             f"Zone psychologique : {fmt(lo, sym)} – {fmt(hi, sym)}",
             f"EMA 100 : {'OK' if sig['ema_ok'] else 'NON'}",
             ""]
    if valid:
        lines += [f"Entrée (clôture) : {ecart(sig['entry'], cur, sym)}"]
    else:
        lines += [f"Entrée si clôture franche hors zone vers : {ecart(sig['entry'], cur, sym)}"]
    lines += [f"Stop (Dow) : {ecart(sig['stop_ref'], cur, sym)}",
              f"Take profit (début structure 1) : {ecart(sig['target'], cur, sym)}",
              f"Ratio initial : {sig['rr']:.2f} (minimum 2,5)", ""]
    lines.append("👉 Entre sur cette clôture." if valid else "👉 Mets une alerte de prix, attends la CLÔTURE de la bougie hors zone.")
    lines.append(C.RISK_TEXT)
    return "\n".join(lines)


# ------------------------------------------------------------ état
def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(st):
    cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=4)
    st = {k: v for k, v in st.items() if pd.Timestamp(v.get("seen", "2000-01-01T00:00:00+00:00")) > cutoff}
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1, default=str)


# ------------------------------------------------------------ boucle
def process_symbol(sym, df5, st, now):
    if len(df5) < 500:
        return
    m5 = resample(df5, 5)
    cur = float(m5["close"].iloc[-1])
    tfs = {tf: resample(df5, tf) for tf in set(C.S1_TFS + C.S2_TFS + C.S3_TFS)}
    bias = h4_bias(df5, C.EMA_BIAS, C.SWING_N)
    last_t = m5.index[-1]
    sess_ok = in_sessions(last_t, C.LOCAL_TZ, C.SESSIONS)
    news = news_block(sym, now, C.NEWS_MINUTES)

    # 1) faire avancer les zones déjà annoncées
    for key, sig in list(st.items()):
        if sig.get("symbol") != sym or sig.get("phase") in ("done", "invalid", "expired", "valid", "wait"):
            continue
        df = tfs[sig["tf"]]
        if sig["phase"] == "armed":                   # figure cassée : attendre le retest
            res, t = S.s2_retest(df, sig)
            if res == "touched":
                sig["phase"], sig["touch_t"] = "touched", str(t)
            elif res in ("invalid", "expired"):
                sig["phase"] = res
                continue
            else:
                continue
        res, info = S.m5_confirm(m5, sig["touch_t"], sig["dir"], *sig["zone"])
        if res != "confirmed":
            if res in ("invalid", "expired"):
                sig["phase"] = res
            continue
        conf_t, entry = info
        lv, R = levels_for(sig, entry)
        sig["phase"] = "done"
        if R <= 0 or abs(lv["tp3"] - entry) < C.MIN_RR_TP3 * R:
            print(f"{key} : TP3 < 2R, pas de trade")
            continue
        if sig["dir"] * (cur - entry) > 0.5 * R:
            print(f"{key} : trop tard, le prix est déjà parti")
            continue
        if news or not sess_ok:
            continue
        png = render(df, sig, f"{sym} M{sig['tf']} – {side_plain(sig['dir'])} – confirmation M5",
                     C.EMA_ZONE, levels=lv)
        send(msg_entry(sig, lv, R, cur, conf_t), png)

    # 2) nouvelles zones
    if not (sess_ok and not news):
        return
    new = []
    if C.USE_SETUP1_OB:
        for tf in C.S1_TFS:
            new += S.setup1(tfs[tf], sym, tf, bias)
    if C.USE_SETUP2_FIGURES:
        for tf in C.S2_TFS:
            new += S.setup2(tfs[tf], sym, tf, bias)
    for sig in new:
        if sig["key"] in st:
            continue
        sig.setdefault("phase", "touched")
        sig["seen"] = str(now)
        st[sig["key"]] = sig
        png = render(tfs[sig["tf"]], sig, f"{sym} M{sig['tf']} – {side_plain(sig['dir'])} – {sig.get('kind') or 'order block'} – zone touchée",
                     C.EMA_ZONE)
        send(msg_zone(sig, cur), png)


def process_ds(sym, df5, st, now):
    if sym not in C.DS_SYMBOLS or not C.USE_SETUP3_DS or len(df5) < 500:
        return
    t = resample(df5, 5).index[-1]
    if not in_sessions(t, C.DS_TZ, [C.DS_HOURS]):
        return
    if news_block(sym, now, 30):
        return
    cur = float(df5["close"].iloc[-1])
    for tf in C.S3_TFS:
        df = resample(df5, tf)
        for sig in S.setup3(df, sym, tf):
            if sig["key"] in st:
                continue
            sig["seen"] = str(now)
            st[sig["key"]] = sig
            lv = dict(entry=sig["entry"], sl=sig["stop_ref"], tp=sig["target"])
            png = render(df, sig, f"{sym} M{tf} – Double Structure – {'VALIDÉ' if sig['phase'] == 'valid' else 'À ATTENDRE'}",
                         C.EMA_DS, levels=lv)
            send(msg_ds(sig, cur), png)


def main():
    if "--test" in sys.argv:
        send("✅ <b>Scanner SMC connecté.</b>\nTu recevras ici les alertes des 3 setups.")
        return
    now = pd.Timestamp.now(tz="UTC")
    st = load_state()
    for sym, ticker in C.SYMBOLS.items():
        try:
            if now.weekday() >= 5 and not sym.startswith("BTC"):
                continue
            df5 = fetch_5m(ticker)
            if df5.empty:
                print(sym, ": pas de données")
                continue
            process_symbol(sym, df5, st, now)
            process_ds(sym, df5, st, now)
        except Exception:
            print("Erreur sur", sym)
            traceback.print_exc()
    save_state(st)


if __name__ == "__main__":
    main()
