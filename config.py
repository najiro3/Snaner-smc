# -*- coding: utf-8 -*-
"""Réglages du scanner. Modifie les valeurs ici, rien d'autre à toucher."""

# Marchés : nom affiché -> code Yahoo Finance (source gratuite)
# ATTENTION : l'or vient du contrat à terme GC=F. Son prix est un peu
# différent du XAUUSD d'Exness. Utilise les ÉCARTS donnés dans l'alerte.
SYMBOLS = {
    "XAUUSD": "GC=F",
    "BTCUSD": "BTC-USD",
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X",
    "GBPJPY": "GBPJPY=X",
    "EURJPY": "EURJPY=X",
    "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X",
}
# Paires Forex autorisées pour la Double Structure (Benjamin : Forex seulement)
DS_SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "GBPJPY", "EURJPY", "AUDUSD", "USDCAD"]

# Setups actifs
USE_SETUP1_OB = True        # Kasper : order blocks + confirmation M5
USE_SETUP2_FIGURES = True   # Figures chartistes + confirmation M5
USE_SETUP3_DS = True        # Benjamin : Double Structure (une seule UT)

# Unités de temps (minutes)
S1_TFS = [15, 30]           # zones OB
S2_TFS = [15, 30]           # figures
S3_TFS = [30, 60]           # Double Structure (M30 à H4, pas de multi-UT)

# Paramètres communs
SWING_N = 3                 # un sommet = plus haut que 3 bougies avant et après
ATR_LEN = 14
EMA_BIAS = 50               # EMA 50 H4 pour le biais (setups 1 et 2)
EMA_ZONE = 50               # EMA 50 de l'UT de la zone (étoile bonus)
EMA_M5 = 20                 # EMA 20 M5 pour la confirmation
EMA_DS = 100                # EMA 100 (Benjamin, ne pas changer)

# Setup 1 (order block)
DISPLACEMENT_ATR = 1.5      # corps de la bougie d'impulsion >= 1,5 ATR
SWEEP_LOOKBACK = 20
FIB_MIN, FIB_MAX = 0.5, 0.786
MIN_STARS = 3
SL_BUFFER_ATR = 0.1
CONFIRM_MAX_M5 = 12         # 12 bougies M5 = 1 heure pour confirmer
MIN_RR_TP3 = 2.0            # le TP3 doit être au moins à 2R

# Setup 3 (Double Structure)
DS_MIN_RR = 2.5
DS_LOOKBACK = 160

# Horaires (heure de Bertoua = Africa/Douala)
LOCAL_TZ = "Africa/Douala"
SESSIONS = [(9, 12), (14, 17)]      # Londres, New York (setups 1 et 2)
DS_TZ = "Europe/Paris"
DS_HOURS = (8, 21)                  # Benjamin : 8h-21h heure de Paris
NEWS_MINUTES = 15                   # pas d'alerte 15 min avant/après news 3 taureaux

# Rappel des règles de risque (affiché dans les alertes, le bot ne trade pas)
RISK_TEXT = "Risque 3 % · 1 position · max 4 trades / 2 pertes par jour · -20 %/semaine"
