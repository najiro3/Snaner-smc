# Passer du Scanner v1 au Scanner v2 (depuis ton téléphone)

Ton bot Telegram, tes secrets et le fichier `.github/workflows/scanner.yml` NE CHANGENT PAS.
On remplace seulement les fichiers du programme.

## Étape 1 – Supprimer l'ancien fichier inutile
1. Ouvre github.com/najiro3/Snaner-smc
2. Appuie sur le fichier **setups.py**
3. Appuie sur **⋯** (en haut à droite du fichier) → **Delete file** (Supprimer le fichier)
4. **Commit changes** (Valider les modifications)

## Étape 2 – Envoyer les nouveaux fichiers
1. Décompresse **scanner-smc-v2.zip** dans l'app Fichiers.
2. Va sur github.com/najiro3/Snaner-smc/upload/main
3. Sélectionne ces **9 fichiers** :
   main.py, config.py, engine.py, patterns.py, confirm.py, chart.py,
   requirements.txt, state.json, GUIDE_MISE_A_JOUR_V2.md
4. **Commit changes**. Les fichiers qui portent le même nom sont remplacés automatiquement.

## Étape 3 – Tester
1. github.com/najiro3/Snaner-smc/actions/workflows/scanner.yml
2. **Run workflow** → coche la case du test → **Run workflow**
3. Telegram doit afficher : « ✅ Scanner SMC v2 connecté ».
4. Relance **Run workflow** sans cocher la case. Ouvre la ligne → **scan** → **Lancer le scanner** :
   tu dois voir des lignes comme « XAUUSD : 27 setups dans l'historique ».

## Ce qui a changé
- Une seule alerte par trade, envoyée quand TOUT est prêt : 3 images (H4, setup, confirmation M5) + message.
- Setups : ETE / ETE inversée, double sommet / creux, canal (rebond ou cassure), triangle de continuation,
  OB + Liquidité + BOS, Double Structure (Benjamin, forex seulement, sur une seule UT).
- Figures cherchées en M15, M30, H1 – jamais contre la direction H4.
- Confirmations M5 : englobante, étoile du matin/soir, 3 bougies, pinces, marteau/étoile filante, et AMD.
- Backtest dans chaque alerte (même setup, même marché, même UT).
- Marchés : XAUUSD, BTCUSD, EURUSD, GBPUSD, USDJPY, GBPJPY, EURJPY.
- Pour couper un setup : dans config.py, mets "on": False à côté de son nom.
