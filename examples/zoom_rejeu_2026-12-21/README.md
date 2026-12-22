# Zoom d'entrée — rejeux du 21/12 7h30 et 20h CET (modèles)

Zoom 1h short sous le plan BTC 4h du 21/12 7h30 (`analyses/btc_4h/2026-12-21_0730.json`).
Notes assemblées : `analyses/btc_1h_zoom/2026-12-21_0730.json`.

Ordre (chaque script lit et écrit dans `SP`, le dossier de travail, à adapter en tête de fichier) :

1. Télécharger les données dans `SP` : bougies `ohlcv_1h.parquet`, `ohlcv_4h.parquet`, `ohlcv_15m.parquet`
   (`data.fetch_ohlcv`), et en pickle `oi_1h.pkl` (`fetch_open_interest_ohlc`), `pdelta_1h.pkl`
   (`fetch_perp_taker_delta`), `sdelta_1h.pkl` (`fetch_taker_delta`), `liq_1h.pkl`, `fr_1h.pkl`, `ls_1h.pkl`.
2. `replay_calc.py` : coupe les bougies à l'heure du zoom, lit le rebond, liste les confluences.
3. `spec_text.py` : texte, événements, niveaux, alertes du zoom → `spec_text.json`.
4. `build_spec.py` : zones du schéma, cœur dans la zone, arbitrage, entrées à deux stops → `spec.json`.
5. `PYTHONPATH=. python -m screener.zoom --master analyses/btc_4h/2026-12-21_0730.json --spec $SP/spec.json
   --ohlcv $SP/ohlcv_1h.parquet --out $SP/page.html --notes-out $SP/notes.json`.

Pour un zoom en direct, même chaîne sans coupure : l'heure du zoom est la dernière bougie.

## Mise à niveau de 20h

Même chaîne, sous le suivi 4h de 16h30 (`analyses/btc_4h/2026-12-21_1630.json`) : `calc_2000.py` (coupe à
la bougie 1h de 19h, confluences), `text_2000.py`, `build_2000.py` (D3 décliné en D3a / D3b / D3c), puis
`python -m screener.zoom --master analyses/btc_4h/2026-12-21_1630.json --spec $SP/spec20.json …`.
Notes : `analyses/btc_1h_zoom/2026-12-21_2000.json`.
