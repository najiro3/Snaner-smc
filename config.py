# -*- coding: utf-8 -*-
"""Réglages du Scanner SMC v3. Tout se change ici."""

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

# Setups actifs et unités de temps (minutes) : toutes les figures du Forexagone
SETUPS = {
    "ETE":      {"on": True, "tfs": [15, 30, 60]},
    "DOUBLE":   {"on": True, "tfs": [15, 30, 60]},
    "CANAL":    {"on": True, "tfs": [30, 60]},
    "TRIANGLE": {"on": True, "tfs": [15, 30, 60]},
    "BISEAU":   {"on": True, "tfs": [15, 30, 60]},
    "OB":       {"on": True, "tfs": [15, 30]},
    "DS":       {"on": True, "tfs": [30, 60]},
}

# Détection
PIVOT_N = 5
ATR_LEN = 14
MIN_FIG_ATR = 3.0
EMA_BIAS = 50
EMA_SETUP = 50
EMA_DS = 100
SL_MARGE_ATR = 0.1
OB_MIN_STARS = 3
CHANNEL_MIN_BARS = 50

# Filtres v3
OB_MAX_AGE_BARS = 48        # retour dans l'OB sous 48 bougies max
OB_MAX_WIDTH_ATR = 1.2      # OB plus large que 1,2 ATR = rejeté
MAX_RISK_ATR = 2.0          # risque entrée->stop supérieur à 2 ATR = rejeté
MIN_TARGET_R = 1.2          # objectif à moins de 1,2R = rejeté
CONFIRM_MAX_DIST_ATR = 0.3  # confirmation M5 trop loin de la zone = rejetée
DS_MIN_RR = 2.0             # DS : 2R minimum
MAX_DATA_AGE_MIN = 12       # données Yahoo trop vieilles = pas d'alerte

# Confirmation M5
CONFIRM_WINDOW_MIN = 45
MAX_ALERT_DELAY_MIN = 10
TOO_LATE_R = 0.25
CONFIRM_MIN_BODY_ATR = 0.15

# Horaires (heure de Douala)
LOCAL_TZ = "Africa/Douala"
SESSIONS = [(8, 18)]
ASIA = (2, 7)
LONDON = (7, 12)
DS_TZ = "Europe/Paris"
DS_HOURS = (8, 18)
NEWS_MINUTES = 30

RISK_TEXT = "Risque 0,01 lot · 1 position · max 2 trades / jour · si 2 pertes, stop"
