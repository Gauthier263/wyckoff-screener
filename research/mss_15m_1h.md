# MSS en 15m ou en 1h pour déclencher une entrée ?

Question de Gauthier (25/12/2026). Rejouer : `python -m screener.htf.mss_study --years 4`.

**Réponse : ni l'un ni l'autre n'a d'avantage seul (espérance ≈ 0 R).** Le 15m prévient plus tôt et à un
meilleur prix, mais un signal sur trois n'est jamais confirmé en 1h et perd. D'où deux étages : 15m =
« prépare-toi », 1h = confirmation.

## Protocole

BTC et ETH, 4 ans, 1 942 zones de confluence 4h touchées sur 265 dates, dans les 5 jours. Même stop (côté
lointain + 0,5 ATR 4h) et même cible (2 ATR 4h) pour les deux ; entrée à la clôture du MSS (dernier pivot
opposé, 2 bougies de part et d'autre) ; frais non comptés. IC 95 % par bootstrap sur les dates.

## Résultats (BTC + ETH)

| | MSS 15m | MSS 1h | ordre limite, sans MSS |
|---|---|---|---|
| Zones touchées qui donnent un signal | 46 % | 34 % | 100 % |
| Attente médiane après le contact | 6 h 30 | 15 h 15 | 0 |
| Écart zone → entrée (ATR 4h) | 0,74 | 1,31 | 0 |
| Stop touché | 46 % | 31 % | 74 % |
| Espérance | −0,04 R [−0,12 ; +0,04] | +0,01 R [−0,06 ; +0,09] | −0,04 R [−0,13 ; +0,03] |

- Les deux se déclenchent (2 MSS 15m sur 3) : entrer sur le 15m rapporte **+0,21 R** de plus [+0,15 ; +0,28].
- Le 1h ne suit jamais (1 sur 3) : le 15m perd **−0,66 R** [−0,75 ; −0,55].
- On ne sait qu'après coup dans quel cas on est : les deux effets se compensent.

## Limites

- Zones automatiques, sans lecture Wyckoff ; le tri par volume sec, OI, CVD et scénario n'est pas mesuré.
- Un seul réglage de pivot ; un seul MSS par zone (le suivi du script se réarme sur un nouvel extrême).

## Le script d'alertes

Règles dans `screener/mss.py`, identiques dans `tradingview/wyckoff_alertes.pine`. Vérifié le 26/12 : script
compilé sans erreur ; exécuté avec PineTS sur BTC du 14 au 25/12, 67 MSS sur 67 identiques à Python, en
historique comme en temps réel simulé (4 096 mises à jour, aucun doublon). Sur les 30 plans archivés :
2,4 alertes 15m et 1,1 alerte 1h par jour.
