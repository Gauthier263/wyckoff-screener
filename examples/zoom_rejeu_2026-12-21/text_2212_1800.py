import json
SP = "/tmp/claude-0/s/267260271212/scratchpad/zoom22/"
MASTER = "https://claude.ai/artifact/S5CRLQvn6DuYDN8nmnH2CU"
t = {
 "tf": "1h", "shift": 37,
 "page_title": "BTC 1h zoom short",
 "title": "BTCUSDT 1h — zoom d'entrée short sous le plan 4h (suivi du 21/12 16h30), rejeu au 22/12 18h CET",
 "subtitle": ("Rejeu : données coupées au 22/12 18h CET (dernière bougie 1h close : 17h) ; les bougies suivantes sont dessinées par-dessus. "
              "Plan maître : BTC 4h du 21/12 7h30, suivi de 16h30. Unité de structure : 8h (ATR 1 336 ; plage 40 833–51 460 = 8,0 ATR, 50 bougies). "
              "Structure locale 1h : 44 468–45 917 = 3,3 ATR 1h, 1,1 ATR 8h ; elle porte le timing, entrées et stops restent calibrés sur l'ATR 8h. "
              "Prix + CVD spot : Binance 1h. OI coin, delta perp, ratio L/S, liquidations, funding : Binance via Coinalyze. Heures CET. "
              "Versions précédentes (7h30 et 20h le 21/12) : historique de cette page et analyses/btc_1h_zoom/."),
 "bias": "distribution", "label_family": "D", "local_scan": {"frame": "distribution"},
 "view": {"from": "21/12 12:00", "to": "23/12 08:00", "min_bars": 60},
 "keep_levels": ["N4"],
 "levels": [
  {"id": "N60", "tag": "Creux 21h", "price": 44468, "label": "creux du 21/12 21h", "kind": "demand", "rank": "major", "from": "21/12 21:00",
   "reason": "Mèche sous le creux de 15h (44 673), rachetée (CLV 0,67) : plancher de la structure 1h ; spring dans la lecture en accumulation."},
  {"id": "N61", "tag": "Sommet 5h", "price": 45917, "label": "sommet du 22/12 5h", "kind": "supply", "rank": "major", "from": "22/12 05:00",
   "reason": "Sommet de la poussée de sorties de shorts dans K4 ; LPSY non validé (×0,87, juste au-dessus du seuil ×0,85)."},
  {"id": "N62", "tag": "Creux 14h", "price": 45073, "label": "creux du 22/12 14h", "kind": "demand", "rank": "major", "from": "22/12 14:00",
   "reason": "Troisième creux montant (44 468 → 44 640 → 45 073) : sa cassure en clôture serait le SOW de D."},
  {"id": "N63", "tag": "LPSY 17h", "price": 45666, "label": "LPSY de 17h", "kind": "supply", "rank": "major", "from": "22/12 17:00",
   "reason": "Sommet du rebond de 14h–17h, au contact de T3 (la glace), ×0,73, CLV 0,29 : LPSY validé."}
 ],
 "events": [
  {"id": "CR21", "name": "CR", "full": "CR : creux de 21h, racheté", "time": "21/12 21:00", "where": "low", "kind": "trap", "verdict": "ambigu",
   "alt": {"D": "CR", "A": "SPRING"}, "alt_why": "Dans A, cassure du creux de 15h rachetée dans la bougie : spring.",
   "sense": "Mèche à 44 468 sous le creux de 15h, ×1,60, clôture 44 717 (CLV 0,67). OI −0,37 %, perp −1 519, 65 BTC de longs liquidés : des longs sortent ou sont liquidés, puis le creux est racheté.",
   "naming": "Pas un SOW dans D : la clôture revient au-dessus du creux cassé. Dans A, c'est un spring (cassure rachetée dans la bougie, à volume).",
   "theory": "D : un SOW doit clôturer sous le creux cassé, volume ≥ ×1,3. A : spring = pénétration brève puis clôture revenue dans la plage (CLV ≥ 0,5)."},
  {"id": "RS3", "name": "RS", "full": "RS : rebond de sorties de shorts", "time": "22/12 03:00", "where": "high", "kind": "trap", "verdict": "ambigu",
   "alt": {"D": "RS", "A": "SOS"}, "alt_why": "Dans A, poussée large et volumique hors de la plage : SOS.",
   "sense": "45 612, ×1,40, spread 1,62 ATR, CLV 0,77. OI −0,22 %, perp +1 701, spot +311, 69 BTC de shorts liquidés : des shorts sont liquidés, avec un comptant acheteur.",
   "naming": "Pas un LPSY : volume fort et clôture haute. Dans A, il remplit les critères d'un SOS (volume ≥ ×1,3, spread ≥ 1,3 ATR, clôture haute).",
   "theory": "D : rebond de couverture, carburant qui s'épuise. A : SOS = volume ≥ ×1,3, spread ≥ 1,3 ATR, CLV ≥ 0,6."},
  {"id": "LPSY5", "name": "LPSY", "time": "22/12 05:00", "where": "high", "kind": "supply", "verdict": "non validé, pas sec de peu", "theory_of": "LPSY",
   "sense": "Sommet 45 917 dans K4, ×0,87 (seuil ×0,85), CLV 0,12. OI −0,66 %, perp −1 394 : des longs sortent."},
  {"id": "SOW6", "name": "SOW", "time": "22/12 06:00", "where": "low", "kind": "supply", "verdict": "validé en effort, sans résultat", "theory_of": "SOW",
   "sense": "45 623 → 44 809, ×1,74, spread 2,38 ATR, CLV 0,10. Perp −1 608, spot −493, 113 BTC de longs liquidés. Mais le creux (44 717) reste au-dessus de celui de 21h (44 468) : l'effort vendeur ne produit pas de nouveau creux."},
  {"id": "T8", "name": "T8", "full": "T8 : creux plus haut à volume sec", "time": "22/12 08:00", "where": "low", "kind": "demand", "verdict": "validé (A)",
   "alt": {"D": "T8", "A": "LPS"}, "alt_why": "Dans A, back-up sec sur un creux plus haut après le SOS : LPS.",
   "sense": "Creux 44 730, ×0,43, CLV 0,87 ; à 7h, creux 44 640 (×0,86) au-dessus de celui de 21h.",
   "naming": "Dans D, simple repos après le SOW de 6h. Dans A, LPS : volume sec, creux plus haut, clôture haute.",
   "theory": "A : LPS = réaction à volume ≤ ×0,85, creux plus haut tenant le support."},
  {"id": "CR14", "name": "CR14", "full": "CR14 : troisième creux montant", "time": "22/12 14:00", "where": "low", "kind": "demand", "verdict": "en cours",
   "sense": "45 073, ×0,89, CLV 0,39. OI −0,05 %, perp −606, spot −257 : vente sans nouvelles positions, et le creux reste plus haut.",
   "naming": "Ni ST ni LPS ferme : un creux de plus dans une suite de creux montants sous la glace.",
   "theory": "Des creux qui montent sous une résistance = une demande qui monte au contact de l'offre ; en D, il faut qu'ils cèdent (SOW)."},
  {"id": "LPSY17", "name": "LPSY", "time": "22/12 17:00", "where": "high", "kind": "supply", "verdict": "validé", "theory_of": "LPSY",
   "sense": "Sommet 45 666, au contact de T3, ×0,73, CLV 0,29. OI −0,33 %, perp −295, 22 BTC de longs liquidés : des longs sortent."}
 ],
 "families": {"D": "D 58 % redistrib."},
 "forecast": {"bars": 48, "fut": 60, "range": [43400, 47800],
              "levels": ["N63", "N62", "N60", "N61", "N11", "N4", "N29", "N23"],
              "bands": [{"lo": 45606, "hi": 45668, "label": "Cœur 45,6k, score 3", "core": "C4"}, {"lo": 46030, "hi": 46074, "label": "Cœur 46,1k, score 4", "core": "C5"}],
              "marks": [], "caption": ""},
 "entries": {"bars": 48, "fut": 40, "levels": ["N63", "N62", "N11", "N29", "N23"], "atr": 1336, "range": [43400, 47800], "bands": [], "caption": ""},
 "alerts": {
   "levels": [],
   "rules": [{"name": "SOS de l'accumulation locale (couper tout short)", "price": 46148, "dir": "above"},
             {"name": "SOW de D (rattrapage armé)", "price": 45073, "dir": "below"}],
   "signals": [
     {"name": "A : SOS au-dessus du creek", "price": 46148, "dir": "above", "checks": {"vol_min": 1.3, "clv_min": 0.6}, "note": "spot acheteur à vérifier : mise à niveau 4h"},
     {"name": "D : SOW sous le creux de 14h", "price": 45073, "dir": "below", "checks": {"vol_min": 1.3, "clv_max": 0.3, "oi": "up"}, "note": "puis retest par en dessous"}],
   "paths": ["D3a", "D3b", "A2"]},
 "footer": "Le mémo théorie est joint : il sert ici à vérifier qu'un LPSY est sec (×0,85) et qu'un SOW produit un nouveau creux ; un effort sans résultat (×1,74 sans nouveau creux à 6h) est une absorption.",
 "text": f"""### 1. Plan 4h hérité
- **Plan maître** : BTC 4h du 21/12 7h30, état du suivi de 16h30 ({MASTER}). D 58 % (D3 cassure directe 42 %, {{D1}} 10 %, {{D2}} 6 %) ; B 22 % ; {{A2}} (LPS profond) 20 % ; A1 invalidé.
- **État des trajets du plan à 18h** (bougie 4h de 17h en cours, 45 371) : D3 en retard de 5 bougies (+1 371 points, +1,03 ATR 8h) ; D1 en retard de 2 ; B en retard d'une ; {{D2}} conforme (−29) ; {{A2}} conforme (−429, −0,32 ATR). Le scénario principal du plan est sorti de son trajet ; A2 suit le sien.
- **Clôtures 4h depuis le plan** : 45 855 à 5h (au-dessus de T3, dans K4), 44 956 à 9h, 45 278 à 13h, 45 562 à 17h (CLV 0,84).
- **Unité de structure** : 8h (ATR 1 336). Structure 1h 44 468–45 917 (1,1 ATR 8h) pour le timing.

### 2. Structure 1h
[[events]]
- **Creux montants, sommets qui calent sous la glace** : creux 44 468 ({{N60}}), 44 640, 45 073 ({{N62}}) ; sommets 45 917 ({{N61}}), 45 738, 45 666 ({{N63}}). Le prix se comprime sous T3.
- **Grammaire de D** : le LPSY de 17h est validé (×0,73, CLV 0,29). Mais le SOW de 6h, validé en effort (×1,74, spread 2,38 ATR), n'a pas fait de nouveau creux : effort sans résultat.
- **Flux depuis 7h, en volume puis OI puis deltas** : volume moyen ×0,89 ; OI coin −0,86 % ; delta perp −1 130 BTC, spot −470 BTC : des longs sortent. Sur le rebond de 14h à 17h : OI −0,07 %, perp +409, spot −379 : des shorts sortent au marché contre un comptant vendeur.
- **Tierces, en sens commun** : la foule passe de 73,8 à 70,4 % longue ; depuis 9h, 127 BTC de shorts liquidés contre 66 de longs ; stock de shorts d'initiative non liquidés : 1,6 % de l'OI. La foule longue se vide et les shorts paient : ce n'est pas le terrain d'un markdown qui purge des longs.
- **Lecture froide** : D a son LPSY. Mais la vente de 6h a été absorbée et les creux montent : c'est la signature d'une demande, pas d'une offre.

### 3. Relecture à rebours et arbitrage
[[local]]
- **L'autre grammaire, à l'échelle 1h** (règle du 19/12) : SC 21/12 15h (44 673, ×2,89), ST 19h (×0,50, sec), spring 21h (44 468, racheté), SOS 22/12 3h ({{RS3}}, ×1,40, spread 1,62 ATR, CLV 0,77), test 7h et LPS 8h ({{T8}}, ×0,43). Structure locale opposée **confirmée** (fenêtres 25 et 30 à cette clôture et à la précédente, 40 aussi), avec six maillons : trois suffisent pour qu'elle reçoive son propre scénario.
- **Prochain maillon de chaque grammaire** : dans D, le SOW (clôture 1h sous 45 073 à ≥ ×1,3, OI en hausse) ; dans A, le SOS (clôture 1h au-dessus du creek, 46 067–46 148, à ≥ ×1,3, spot acheteur). Les deux sont attendus ; aucun n'est fait.
- **Conséquence** : le zoom contredit le plan 4h. **Mise à niveau 4h proposée** : l'accumulation locale doit recevoir son scénario. En attendant, **les entrées short sont suspendues** ; le zoom ne propose jamais le sens inverse.
[[block: arbitrage]]
- **Dans D**, le flux ne départage pas (tous les sous-scénarios × 1,3) : les parts restent celles du plan, {{D3a}} 43 % de D, {{D3b}} 29 %, {{D1}} 17 %, {{D2}} 10 %.

### 4. Scénarios 1h
[[fold: Graphe des scénarios]]
[[forecast]]
[[/fold]]
- {{#D3a}}**D3a — SOW après le LPSY de 17h** : 45 150 à 18h, cassure de 45 073 à 19h (SOW), retest à 20h, 44 700 à 22h, cassure de 44 468 vers 0h, test du spring 4h (43 818) vers 10h le 23/12. **Signe attendu** : une clôture 1h sous 45 073 à ≥ ×1,3 avec un OI en hausse, puis un retour sec par en dessous.
- {{#D3b}}**D3b — LPSY plus haut, dans K4** : remontée à 46 050 vers 0h, rejet, SOW vers 11h. **Signe attendu** : un sommet sec dans 46 030–46 074.
- {{#D1}}**D1 / D2 — LPSY aux cœurs 46,4k / 46,9k** : demandent une reprise du LPS (46 148).
- **Hors D, à surveiller** : {{A2}} du plan (LPS profond puis SOS) est le seul trajet 4h conforme avec D2. Son SOS serait la clôture au-dessus du creek.

### 5. Cœurs de confluence
Le schéma trace la zone, la confluence la resserre : {{C4}} dans le LPSY de 17h, {{C5}} en haut de K4.
[[cores]]

### 6. Entrées, classées par probabilité
[[entries]]
- **Entrées suspendues** : la structure locale opposée est confirmée et le plan 4h est à mettre à niveau. Les fiches restent pour mémoire.
- Sans cette suspension, le zoom aurait proposé {{EZ}} (45 640, LPSY de 17h, ORANGE, 2,6 R) et {{EK4}} (46 050, ORANGE, 2,9 R) ; rattrapage {{EA}} (45 050, ROUGE : stop collé au plus-haut 24 h, 1,76 R).
[[space]]
[[fold.cell: Alertes TradingView]]
Code 1h : le SOS de l'accumulation locale (couper tout short) et le SOW de D (rattrapage).
[[alerts]]
[[/fold]]

### 7. Rejeu : ce qui s'est passé
[[suivi]]
- **18h** : 45 371 → 45 066 (creux 44 953), ×1,56, CLV 0,27, OI +0,05 %, perp −844, spot −461, 143,5 BTC de longs liquidés : des longs sortent ou sont liquidés. La clôture passe 7 points sous 45 073 : {{EA}} est armée, et servie au retour de 19h (45 337).
- **19h–20h** : 45 313 (CLV 0,93), puis 45 443 sur volume ×0,45.
- **21h** : 45 443 → 47 054, ×3,41, spread 3,40 ATR, CLV 0,98, OI +2,15 %, perp +5 793, spot +1 430, 500 BTC de shorts liquidés : longs neufs agressifs, comptant acheteur, shorts liquidés. C'est le SOS de l'accumulation locale. {{EZ}}, {{EK4}} et {{EA}} sont servies ou touchées puis stoppées dans la bougie ; S2 et S1b à 22h.
- **22h–23h** : 48 042, puis un sommet à 49 588 (1 142 BTC de shorts liquidés en deux bougies). Le 23/12 à 12h : 47 238.
- **Lecture honnête** : les règles du zoom, seules, donnaient deux shorts ORANGE ; ils auraient perdu 1 R chacun. C'est la relecture à rebours, déjà dans la doctrine depuis le 19/12 mais absente du zoom, qui donnait la bonne réponse : accumulation locale confirmée, pas de short. Le plan 4h du 22/12 22h30 (fait après coup, dans une autre session) lit lui aussi un LPS profond puis un SOS.

###+ 8. Bandes
[[bands]]

###+ 9. Niveaux
[[levels]]
"""
}
json.dump(t, open(SP + "text22.json", "w"), ensure_ascii=False, indent=1)
