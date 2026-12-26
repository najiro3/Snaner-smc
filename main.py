# -*- coding: utf-8 -*-
"""Scanner SMC v3 : une alerte = 3 images (H4, setup, confirmation M5) + message + backtest.
Lancé toutes les 5 minutes par GitHub Actions. Ne passe AUCUN ordre."""
import json
import os
import sys
import traceback

import pandas as pd
import requests

import config as C
from engine import fetch, resample, H4Context, in_sessions, news_block, fmt
from patterns import detect
from confirm import m5_confirm, simulate, stats
from chart import render_h4, render_setup, render_entry

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "state.json")
TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
DRY = os.environ.get("DRY_RUN") == "1"
OUT_DIR = os.environ.get("OUT_DIR", "alertes_test")

# ------------------------------------------------------------ Telegram
def send_album(pngs, text):
    if DRY or not TOKEN:
        os.makedirs(OUT_DIR, exist_ok=True)
        k = len([f for f in os.listdir(OUT_DIR) if f.endswith(".txt")])
        for i, p in enumerate(pngs):
            with open(os.path.join(OUT_DIR, f"{k:03d}_{i + 1}.png"), "wb") as f:
                f.write(p)
        with open(os.path.join(OUT_DIR, f"{k:03d}.txt"), "w", encoding="utf-8") as f:
            f.write(text)
        print("---- ALERTE ----\n" + text)
        return
    base = f"https://api.telegram.org/bot{TOKEN}"
    files = {f"p{i}": (f"p{i}.png", p) for i, p in enumerate(pngs)}
    media = [{"type": "photo", "media": f"attach://p{i}"} for i in range(len(pngs))]
    short = len(text) <= 1000
    if short:
        media[0]["caption"] = text
        media[0]["parse_mode"] = "HTML"
    r = requests.post(f"{base}/sendMediaGroup", data={"chat_id": CHAT, "media": json.dumps(media)}, files=files, timeout=60)
    if not r.ok:
        print("Erreur Telegram :", r.text)
    if not short:
        requests.post(f"{base}/sendMessage", data={"chat_id": CHAT, "text": text, "parse_mode": "HTML"}, timeout=30)

def send_text(text):
    if DRY or not TOKEN:
        print(text)
        return
    requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                  data={"chat_id": CHAT, "text": text, "parse_mode": "HTML"}, timeout=30)

# ------------------------------------------------------------ état
def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) and st.get("v") == 2 else {"v": 2, "sent": {}}
    except Exception:
        return {"v": 2, "sent": {}}

def save_state(st):
    cut = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=5)
    st["sent"] = {k: v for k, v in st["sent"].items() if pd.Timestamp(v) > cut}
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)

# ------------------------------------------------------------ messages
def ecart(p, cur, sym):
    diff = p - cur
    return f"{fmt(p, sym)} ({'+' if diff >= 0 else '−'}{fmt(abs(diff), sym)})"

def tf_name(tf):
    return {15: "M15", 30: "M30", 60: "H1"}.get(tf, f"M{tf}")

def phase(ev):
    """CASSURE / PULL BACK / REBOND, pour un backtest séparé par phase."""
    return ev["name"].rsplit("·", 1)[-1].strip() if "·" in ev["name"] else ""

def bt_stats(A, ev, pooled):
    ph = phase(ev)
    st_sym = stats([e["bt"] for e in A["events"]
                    if e["code"] == ev["code"] and e["tf"] == ev["tf"] and phase(e) == ph and e is not ev])
    st_all = stats([r for r, k in pooled if k == (ev["code"], ev["tf"], ph) and r is not ev["bt"]])
    return st_sym, st_all

def bt_negative(st_sym, st_all):
    """Vrai si le backtest perd de l'argent avec assez de cas pour le croire."""
    return (st_all["n"] >= 10 and st_all["avg"] < 0) or (st_sym["n"] >= 5 and st_sym["avg"] < 0)

def bt_lines(ev, st_sym, st_all):
    per = "2 ans" if ev["tf"] == 60 else "60 jours"
    if ev["code"] == "DS" and ev["tf"] == 60:
        per = "6 mois"
    s, a = st_sym, st_all
    lines = []
    if s["n"]:
        lines.append(f"📊 Backtest {ev['name'].split(' –')[0]} – {ev['symbol']} {tf_name(ev['tf'])} ({per}) : "
                     f"{s['n']} trouvés → {s['win']} ont touché le TP1 ({100 * s['win'] / s['n']:.0f} %)")
        lines.append(f"     TP2 : {s['tp2']}/{s['n']} · résultat moyen {s['avg']:+.2f}R")
    else:
        lines.append(f"📊 Backtest {ev['symbol']} {tf_name(ev['tf'])} ({per}) : aucun cas passé trouvé")
    if s["n"] < 3:
        lines.append("     ⚠️ peu de cas sur ce marché")
    if a["n"]:
        lines.append(f"     Tous marchés : {a['n']} → {a['win']} gagnants ({100 * a['win'] / a['n']:.0f} %) · moyenne {a['avg']:+.2f}R")
    return lines

def build_message(ev, h4lab, conf, lv, cur, bt, zones_txt, observe=False):
    sym, d = ev["symbol"], ev["dir"]
    if observe:
        head = "👀 <b>À OBSERVER – NE PAS TRADER</b>"
    else:
        head = "🟢 <b>ACHÈTE MAINTENANT</b>" if d == 1 else "🔴 <b>VENDS MAINTENANT</b>"
    R = abs(lv["entry"] - lv["sl"])
    L = [f"{head} – <b>{sym}</b>",
         f"① H4{' (contexte seulement)' if ev['code'] == 'DS' else ''} : {h4lab}",
         f"② Setup {tf_name(ev['tf'])} : {ev['name']}" + (f" ({'; '.join(ev['info'])})" if ev["info"] else "")]
    if ev["code"] == "DS":
        L.append(f"③ Confirmation {tf_name(ev['tf'])} : clôture franche hors de la zone psychologique (règle Benjamin)")
    else:
        b = f"✅ {conf['pattern']}" if conf["pattern"] else "❌"
        L.append(f"③ Confirmations M5 : bougie {b} · AMD {'✅' if conf.get('amd') else '❌'}")
    L += ["",
          f"Entrée : {ecart(lv['entry'], cur, sym)}",
          f"Stop : {ecart(lv['sl'], cur, sym)}",
          f"TP1 (1R) : {ecart(lv['tp1'], cur, sym)} → ferme ½ + BE",
          f"TP2 (2R) : {ecart(lv['tp2'], cur, sym)}"]
    if lv.get("tp3") is not None:
        L.append(f"TP3 ({abs(lv['tp3'] - lv['entry']) / R:.1f}R) : {ecart(lv['tp3'], cur, sym)} = {ev['target_label']}")
    if zones_txt:
        L.append(zones_txt)
    L += [""] + bt + ["", "(entre parenthèses : écart avec le prix actuel – reporte-le sur ton prix Exness)", C.RISK_TEXT]
    return "\n".join(L)

# ------------------------------------------------------------ analyse d'un marché
def analyse(sym, ticker, now, check_fresh=False):
    df5 = fetch(ticker, "5m", "59d")
    if df5.empty:
        print(sym, ": pas de données 5m")
        return None
    if check_fresh:
        age = (now - (df5.index[-1] + pd.Timedelta(minutes=5))).total_seconds() / 60
        if age > getattr(C, "MAX_DATA_AGE_MIN", 12):
            print(sym, f": données Yahoo trop vieilles ({age:.0f} min), marché sauté")
            return None
    df60 = fetch(ticker, "60m", "730d")
    if df60.empty:
        df60 = df5
    fr = {5: resample(df5, 5, now), 15: resample(df5, 15, now), 30: resample(df5, 30, now), 60: resample(df60, 60, now)}
    h4 = resample(df60, 240, now)
    if len(h4) < 120:
        print(sym, ": historique H4 insuffisant")
        return None
    ctx = H4Context(h4)
    events = []
    for code, cfg in C.SETUPS.items():
        if not cfg["on"] or (code == "DS" and sym not in C.FOREX):
            continue
        for tf in cfg["tfs"]:
            df = fr[tf]
            start = max(0, len(df) - 3000) if code == "DS" else None
            try:
                evs = detect(code, df, sym, tf, start)
            except Exception:
                traceback.print_exc()
                continue
            for ev in evs:
                if code != "DS":
                    allowed, _, _ = ctx.at(ev["tclose"])
                    if allowed != ev["dir"]:
                        continue
                ev["bt"] = simulate(df, ev)
                events.append(ev)
    return dict(sym=sym, fr=fr, h4=h4, ctx=ctx, events=events)

def build_alert(A, ev, conf, entry, cur, st_sym, st_all, df3, observe=False):
    sym, ctx, fr = A["sym"], A["ctx"], A["fr"]
    d = ev["dir"]
    sl = ev["stop"]
    R = d * (entry - sl)
    tp3 = ev["target"] if d * (ev["target"] - entry) > 2 * R else None
    obj_note = None if tp3 is not None or d * (ev["target"] - entry) <= 0 else ev["target"]
    lv = dict(entry=entry, sl=sl, tp1=entry + d * R, tp2=entry + 2 * d * R, tp3=tp3)
    allowed, h4lab, _ = ctx.at(ev["tclose"])
    sup, res = ctx.zones(ev["tclose"])
    nz = (res[0] if d == 1 and res else sup[0] if d == -1 and sup else None)
    ztxt = f"Prochaine zone H4 : {fmt(nz[0], sym)} – {fmt(nz[1], sym)}" if nz else ""
    if nz:                                   # zone H4 entre l'entrée et le TP1 = obstacle
        zlo, zhi = nz[0], nz[1]
        obstacle = (zlo < entry + R and zhi > entry) if d == 1 else (zhi > entry - R and zlo < entry)
        if obstacle:
            observe = True
            ztxt += "\n⚠️ Zone H4 entre l'entrée et le TP1 : observation seulement"
    if bt_negative(st_sym, st_all):
        observe = True
        ztxt = (ztxt + "\n⚠️ Backtest négatif sur ce setup : observation seulement").strip()
    bt = bt_lines(ev, st_sym, st_all)
    side = "ACHAT" if d == 1 else "VENTE"
    p1 = render_h4(A["h4"], ctx, ev["tclose"], sym, "contexte" if ev["code"] == "DS" else f"on cherche des {side}S")
    p2 = render_setup(fr[ev["tf"]], ev, C.EMA_DS if ev["code"] == "DS" else C.EMA_SETUP,
                      f"② {sym} {tf_name(ev['tf'])} – SETUP : {ev['name']}")
    lab3 = "CONFIRMATION " + ("M5" if ev["code"] != "DS" else tf_name(ev["tf"]))
    titre3 = f"③ {sym} – {lab3} → " + ("À OBSERVER" if observe else f"{side} MAINTENANT")
    p3 = render_entry(df3, ev, conf, lv, titre3, sym)
    if obj_note is not None:
        ztxt = (f"Objectif {ev['target_label']} : {fmt(obj_note, sym)} ({d * (obj_note - entry) / R:.1f}R, avant le TP2)\n" + ztxt).strip()
    msg = build_message(ev, h4lab, conf, lv, cur, bt, ztxt, observe)
    return [p1, p2, p3], msg

def live_alerts(A, pooled, st, now):
    sym, fr, ctx = A["sym"], A["fr"], A["ctx"]
    m5 = fr[5]
    cur = float(m5["close"].iloc[-1])
    out = []
    for ev in A["events"]:
        tclose = pd.Timestamp(ev["tclose"])
        key = ev["key"]
        if key in st["sent"]:
            continue
        st_sym, st_all = bt_stats(A, ev, pooled)
        d = ev["dir"]
        if ev["code"] == "DS":
            if tclose < now - pd.Timedelta(minutes=20 + ev["tf"]):
                continue
            if not in_sessions(tclose, C.DS_TZ, [C.DS_HOURS]) or news_block(sym, now, C.NEWS_MINUTES):
                continue
            entry = ev["entry_hint"]
            conf = dict(t=ev["t"], pattern="Clôture franche hors zone", n_candles=1, amd=None)
            df3 = fr[ev["tf"]]
        else:
            if tclose < now - pd.Timedelta(minutes=C.CONFIRM_WINDOW_MIN + 20):
                continue
            conf = m5_confirm(m5, ev)
            if conf is None:
                continue
            tconf = pd.Timestamp(conf["t"]) + pd.Timedelta(minutes=5)
            if tconf < now - pd.Timedelta(minutes=C.MAX_ALERT_DELAY_MIN):
                st["sent"][key] = str(now)
                continue
            if not in_sessions(tconf, C.LOCAL_TZ, C.SESSIONS) or news_block(sym, now, C.NEWS_MINUTES):
                continue
            entry = conf["entry"]
            df3 = m5
        sl = ev["stop"]
        R = d * (entry - sl)
        if R <= 0 or d * (cur - sl) <= 0:
            continue
        if d * (cur - entry) > C.TOO_LATE_R * R:
            print(key, ": trop tard, le prix est déjà parti")
            st["sent"][key] = str(now)
            continue
        p_list, msg = build_alert(A, ev, conf, entry, cur, st_sym, st_all, df3)
        out.append((key, p_list, msg, (d, conf["t"]), ev["tf"]))
        st["sent"][key] = str(now)
    out.sort(key=lambda x: -x[4])
    seen, final = set(), []
    for key, pngs, msg, sig, tf in out:
        if sig in seen:
            continue
        seen.add(sig)
        final.append((key, pngs, msg))
    return final

def demo_alert(now):
    """TEST : renvoie le dernier setup confirmé trouvé dans l'historique, avec ses 3 images."""
    results = []
    for sym, tk in C.SYMBOLS.items():
        try:
            A = analyse(sym, tk, now)
            if A:
                results.append(A)
        except Exception:
            traceback.print_exc()
    pooled = [(e["bt"], (e["code"], e["tf"], phase(e))) for A in results for e in A["events"]]
    best = None
    for A in results:
        m5 = A["fr"][5]
        evs = sorted(A["events"], key=lambda e: e["tclose"], reverse=True)
        for ev in evs[:60]:
            if pd.Timestamp(ev["tclose"]) < m5.index[0] + pd.Timedelta(days=1):
                continue
            if ev["code"] == "DS":
                conf = dict(t=ev["t"], pattern="Clôture franche hors zone", n_candles=1, amd=None)
                entry, df3 = ev["entry_hint"], A["fr"][ev["tf"]]
            else:
                conf = m5_confirm(m5, ev)
                if conf is None:
                    continue
                entry, df3 = conf["entry"], m5
            if ev["dir"] * (entry - ev["stop"]) <= 0:
                continue
            tconf = pd.Timestamp(conf["t"])
            hours_ok = in_sessions(tconf, C.DS_TZ, [C.DS_HOURS]) if ev["code"] == "DS" else in_sessions(tconf, C.LOCAL_TZ, C.SESSIONS)
            if not hours_ok:
                continue
            if best is None or tconf > best[0]:
                best = (tconf, A, ev, conf, entry, df3)
            break
    if best is None:
        send_text("🧪 TEST : aucun setup confirmé trouvé dans l'historique récent.")
        return
    tconf, A, ev, conf, entry, df3 = best
    st_sym, st_all = bt_stats(A, ev, pooled)
    pngs, msg = build_alert(A, ev, conf, entry, entry, st_sym, st_all, df3)
    quand = tconf.tz_convert(C.LOCAL_TZ).strftime("%d/%m à %H:%M")
    msg = f"🧪 <b>TEST – ancien setup du {quand}</b> (exemple, NE PAS TRADER)\n\n" + msg
    send_album(pngs, msg)

def main():
    if "--test" in sys.argv:
        send_text("✅ <b>Scanner SMC v3 connecté.</b>\nChaque alerte arrivera avec 3 images : direction H4, setup, confirmation M5.\n"
                  "🧪 Un exemple d'alerte sur un ancien setup arrive dans 1 minute…")
        try:
            demo_alert(pd.Timestamp.now(tz="UTC"))
        except Exception:
            traceback.print_exc()
            send_text("🧪 TEST : l'exemple d'alerte n'a pas pu être construit (voir le journal GitHub).")
        return
    now = pd.Timestamp.now(tz="UTC")
    st = load_state()
    results = []
    for sym, tk in C.SYMBOLS.items():
        if now.weekday() >= 5 and not sym.startswith("BTC"):
            continue
        try:
            A = analyse(sym, tk, now, check_fresh=True)
            if A:
                results.append(A)
                print(f"{sym} : {len(A['events'])} setups dans l'historique")
        except Exception:
            print("Erreur sur", sym)
            traceback.print_exc()
    pooled = [(e["bt"], (e["code"], e["tf"], phase(e))) for A in results for e in A["events"]]
    for A in results:
        try:
            for key, pngs, msg in live_alerts(A, pooled, st, now):
                send_album(pngs, msg)
        except Exception:
            print("Erreur alerte", A["sym"])
            traceback.print_exc()
    save_state(st)

if __name__ == "__main__":
    main()
