# -*- coding: utf-8 -*-
"""Réglages du Scanner SMC v2. Tout se change ici."""

# Marchés (code Yahoo Finance gratuit). L'or vient du contrat à terme GC=F :
# son prix diffère un peu du XAUUSD Exness -> utilise les ÉCARTS de l'alerte.
SYMBOLS = {
    "XAUUSD": "GC=F",
    "BTCUSD": "BTC-USD",
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X",
    "GBPJPY": "GBPJPY=X",
    "EURJPY": "EURJPY=X",
}
FOREX = ["EURUSD", "GBPUSD", "USDJPY", "GBPJPY", "EURJPY"]

# Setups actifs et unités de temps (minutes) où on les cherche
SETUPS = {
    "ETE":      {"on": True, "tfs": [15, 30, 60]},   # Épaule-Tête-Épaule (+ inversée)
    "DOUBLE":   {"on": True, "tfs": [15, 30, 60]},   # Double sommet / double creux
    "CANAL":    {"on": True, "tfs": [30, 60]},       # Canal (rebond ou cassure)
    "TRIANGLE": {"on": True, "tfs": [15, 30, 60]},   # Triangle de continuation
    "OB":       {"on": True, "tfs": [15, 30, 60]},   # OB + Liquidité + BOS (Kasper)
    "DS":       {"on": True, "tfs": [30, 60]},       # Double Structure (Benjamin), forex seulement
}

# Détection
PIVOT_N = 5                 # un sommet = plus haut que 5 bougies de chaque côté
ATR_LEN = 14
MIN_FIG_ATR = 3.0           # une figure doit mesurer au moins 3 ATR
EMA_BIAS = 50               # EMA 50 H4 (direction)
EMA_SETUP = 50              # EMA affichée sur l'image du setup
EMA_DS = 100                # EMA 100 (Benjamin)
SL_MARGE_ATR = 0.1          # marge de sécurité du stop
OB_MIN_STARS = 3

# Confirmation M5
CONFIRM_WINDOW_MIN = 60     # la confirmation doit venir dans l'heure qui suit le setup
MAX_ALERT_DELAY_MIN = 20    # au-delà, l'alerte est jugée trop tardive
TOO_LATE_R = 0.5            # si le prix a déjà fait 0,5R vers le TP : pas d'alerte

# Horaires (heure de Bertoua)
LOCAL_TZ = "Africa/Douala"
SESSIONS = [(9, 12), (14, 17)]      # setups 1 à 5 (confirmation M5)
ASIA = (2, 7)                       # range asiatique pour l'AMD
LONDON = (7, 12)                    # manipulation AMD
DS_TZ = "Europe/Paris"
DS_HOURS = (8, 21)                  # Benjamin
NEWS_MINUTES = 15

RISK_TEXT = "Risque 3 % · 1 position · max 4 trades / 2 pertes par jour"
