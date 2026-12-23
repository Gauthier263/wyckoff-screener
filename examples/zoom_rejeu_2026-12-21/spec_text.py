import json
SP = "/tmp/claude-0/s/267260271212/scratchpad/zoom/"
MASTER = "https://claude.ai/artifact/S5CRLQvn6DuYDN8nmnH2CU"
spec = {
 "tf": "1h", "shift": 3,
 "page_title": "BTC 1h zoom short",
 "title": "BTCUSDT 1h — zoom d'entrée short sous le plan 4h du 21/12 7h30 (rejeu à 7h30 CET)",
 "subtitle": ("Rejeu : données coupées au 21/12 7h30 CET (bougie 1h de 7h en cours, provisoire) ; les bougies suivantes sont dessinées par-dessus. "
              "Plan maître : BTC 4h du 21/12 7h30. Unité de structure : 8h (ATR 1 336 ; plage 40 833–51 460 = 8,0 ATR, 50 bougies). "
              "Structure locale 1h : 45 391–46 999 = 3,9 ATR 1h, 1,2 ATR 8h ; elle porte le timing, entrées et stops restent calibrés sur l'ATR 8h. "
              "Prix + CVD spot : Binance 1h. OI coin, delta perp, ratio L/S, liquidations, funding : Binance via Coinalyze. Heures CET."),
 "bias": "distribution", "label_family": "D",
 "view": {"from": "20/12 06:00", "to": "21/12 20:00", "min_bars": 60},
 "keep_levels": ["N4"],
 "levels": [
  {"id": "N40", "tag": "LPSY 1h", "price": 46473, "label": "LPSY 1h de 1h", "kind": "supply", "rank": "major", "from": "21/12 01:00",
   "reason": "Sommet du premier rebond après le SOW 4h (21/12 1h), rejeté par des shorts d'initiative (OI +1,15 %, delta perp −1 158) : il a déjà servi de LPSY dans le cœur 46,4k."},
  {"id": "N41", "tag": "Sommet 19h", "price": 47000, "label": "sommet du 20/12 19h", "kind": "supply", "rank": "minor", "from": "20/12 19:00",
   "reason": "Départ de la jambe baissière 46 999 → 45 391 : sommet le plus haut de la structure 1h."},
  {"id": "N42", "tag": "SOW 1h", "price": 45511, "label": "creux du SOW 1h", "kind": "supply", "rank": "minor", "from": "21/12 03:00",
   "reason": "Creux de la bougie de 3h (×1,56, CLV 0,19, delta perp −1 185) : SOW 1h."}
 ],
 "events": [
  {"id": "LPSY1", "name": "LPSY", "time": "21/12 01:00", "where": "high", "kind": "supply", "verdict": "ambigu, rejet net", "theory_of": "LPSY",
   "sense": "Sommet 46 473 dans le cœur 46,4k, puis clôture à 45 994 (CLV 0,14). Le rebond de 0h n'était pas sec (×1,12), mais la bougie de 1h le rejette avec des shorts d'initiative : OI +1,15 %, delta perp −1 158 BTC."},
  {"id": "SOW1h", "name": "SOW", "time": "21/12 03:00", "where": "low", "kind": "supply", "verdict": "validé", "theory_of": "SOW",
   "sense": "Clôture à 45 645, sous T3 (45 649). Delta perp −1 185 BTC, spot −242 BTC : les deux vendent. OI +0,17 %, 54 BTC de longs liquidés : des longs sortent ou sont liquidés et des shorts entrent."},
  {"id": "CR", "name": "CR", "full": "CR : creux du SOW 1h, racheté", "time": "21/12 05:00", "where": "low", "kind": "pivot", "verdict": "ambigu",
   "sense": "Creux 45 391, 120 points sous celui du SOW, puis clôture haute (CLV 0,88) à ×1,07. OI +0,39 %, delta perp +88, spot −36 : le creux est racheté par des longs neufs, pas par une demande spot.",
   "naming": "Pas un SC : ×1,07, loin de ×2. Pas un spring : aucune plage 1h dont il casserait le bas ; c'est le prolongement du SOW de 0,3 ATR 1h. Pas un ST : il n'y a pas de climax à tester. Pas le LPS profond de A2, qui est attendu plus bas (44 482–44 856).",
   "theory": "Fin de jambe d'un SOW : clôture haute attendue si une demande absorbe (CLV ≥ 0,5). Dans D, le rachat doit venir de positions qui pourront être piégées (OI en hausse) et non d'acheteurs spot ; dans A, il faudrait un volume ≥ ×1,3 et un delta spot positif."},
  {"id": "R1", "name": "R1", "full": "R1 : rebond en cours", "time": "21/12 06:00", "where": "high", "kind": "trap", "verdict": "en cours",
   "sense": "Rebond à 45 847 (dans K4), ×0,79, CLV 0,76. OI +0,09 %, delta perp +537 BTC, spot +52 BTC : des longs neufs achètent sur le perp ; le volume baisse.",
   "naming": "Pas un AR : il n'y a pas de climax à l'origine. Pas encore un LPSY : il n'a pas calé. Libellé neutre tant que le sommet n'est pas fait.",
   "theory": "LPSY attendu dans D : rebond sur volume ≤ ×0,85, qui cale sous une borne cassée, OI en hausse (demande piégée) ou plat. Un rebond porté par des shorts qui sortent (OI en baisse) a le carburant pour aller plus haut."}
 ],
 "families": {"D": "D 50 % redistrib."},
 "forecast": {"bars": 48, "fut": 60, "range": [43400, 47700], "levels": ["N29", "N11", "N4", "N32", "N40", "N33", "N28", "N23"],
              "bands": [{"lo": 46026, "hi": 46067, "label": "Cœur 46,0k, score 3", "core": "C4"}, {"lo": 46371, "hi": 46505, "label": "Cœur 46,4k, score 4", "core": "C3"},
                        {"lo": 46825, "hi": 46959, "label": "Cœur 46,9k, score 5", "core": "C2"}],
              "marks": [], "caption": ""},
 "entries": {"bars": 48, "fut": 40, "levels": ["N29", "N11", "N4", "N32", "N23", "N33"], "atr": 1336, "range": [43400, 47700], "bands": [], "caption": ""},
 "alerts": {
   "levels": ["N29"],
   "rules": [{"name": "D3a invalidé (reprise du LPS)", "price": 46148, "dir": "above"},
             {"name": "D invalidé (au-dessus du haut de la zone cassée)", "price": 46880, "dir": "above"},
             {"name": "Rattrapage armé (clôture sous le creux)", "price": 45391, "dir": "below"}],
   "signals": [
     {"name": "D3a LPSY sec sous le CP", "lo": 46026, "hi": 46067, "checks": {"vol_max": 0.85, "clv_max": 0.4}, "window": [1, 4], "note": "puis MSS baissier 15m"},
     {"name": "D1 reprise du LPS", "price": 46148, "dir": "above", "checks": {"vol_min": 1.0, "oi": "down"}, "note": "rebond porté par des shorts qui sortent : viser le cœur 46,4k"},
     {"name": "D1 LPSY sec au cœur 46,4k", "lo": 46371, "hi": 46505, "checks": {"vol_max": 0.85, "clv_max": 0.4}, "window": [4, 12]},
     {"name": "D3 cassure du creux", "price": 45391, "dir": "below", "checks": {"vol_min": 1.0, "clv_max": 0.3, "oi": "up"}, "note": "puis retest 45 300–45 400 (rattrapage)"}],
   "paths": ["D1", "D3a", "D2", "D3b"]},
 "footer": "Le mémo théorie est joint : il sert ici à vérifier qu'un LPSY cale sur volume ≤ ×0,85 et que le SOW de la cassure atteint ×1,3.",
 "text": f"""### 1. Plan 4h hérité
- **Plan maître** : BTC 4h du 21/12 7h30 ({MASTER}). Famille D à 50 % : {{D1}} 24 %, {{D2}} 14 %, D3 12 % ; B 28 % ; A 22 % ({{A2}} 14 %, {{A1}} 8 %). Le zoom ne touche ni aux familles ni à B / A : il ne recalcule que les parts dans D.
- **Repris sans changement** : les bandes K1 à K6 (bleu clair), les cœurs {{C1}}, {{C2}}, {{C3}}, les entrées S1, S1b, S2 et les invalidations du plan (D invalidé au-dessus de 46 880, le creek ; confirmé sous 43 818, le test du spring).
- **Ce que le zoom décide** : quel sous-scénario de D démarre, où et quand entrer short.
- **Unité de structure** : 8h (ATR 1 336). La structure 1h (45 391–46 999, 1,2 ATR 8h) sert au timing ; entrées et stops restent calibrés sur l'ATR 8h, avec une variante de stop 1h à côté.

### 2. Structure 1h
[[events]]
- **Sommets décroissants** : 46 999 ({{N41}}, départ de la jambe), puis 46 473 ({{N40}}), LPSY 1h de 1h rejeté par des shorts d'initiative. Le cœur 46,4k a donc déjà servi : dans le schéma, le LPSY suivant se fait plus bas.
- **Rebond en cours depuis {{CR}}** (2 bougies closes) : volume ×1,07 puis ×0,79, en baisse. OI coin +0,48 %, delta perp +625 BTC, delta spot +16 BTC : des longs neufs achètent, sur le perp seulement. Retracement de 28 % de la jambe.
- **Tierces, en sens commun** : funding positif (+0,005 %), foule à 70,8 % longue et qui grossit (ratio 2,24 à 23h, 2,43 à 6h), liquidations faibles (6 BTC au plus par bougie depuis 4h). Des longs s'empilent sur un rebond sans demande spot : c'est le carburant du prochain markdown, pas une demande qui squeeze les shorts.
- **Lecture froide, ce qui contredit** : le creux {{CR}} a clôturé haut (CLV 0,88) : une demande a racheté 45 391. Si elle revient avec du spot, le rebond peut reprendre le LPS 46 148 ({{N29}}) et relancer {{A1}}.
- **Note fractale** : cette structure 1h est la jambe SOW → LPSY de D vue de près. Sur le 4h, le rebond en cours est le premier point des trajets D1, D2 et D3 ; seul le 1h dit lequel.

### 3. Arbitrage des sous-scénarios
[[block: arbitrage]]
- Les parts de D partent de celles du plan 4h ; D3 est coupé en deux (moitié chacun). Critère ajouté le 22/12 : le stock de shorts d'initiative non liquidés depuis le sommet de 46 999 (2,1 % de l'OI, au-dessus du seuil de 1 %) donne du carburant aux LPSY plus hauts (D1, D2) et contredit la cassure sans rebond (D3b). Un critère rempli pèse × 1,3, un critère contredit ÷ 1,3, l'horloge dépassée ÷ 2 ; le total de D reste 50 %. Appréciations, non mesurées.
- **Prochain maillon du schéma** (règle du 22/12) : après le SOW 4h, le schéma attend un LPSY. Le rebond de 0h–1h (46 473) n'en est pas un validé : ×1,21 pour un seuil de ×0,85. Le sous-scénario qui le suppose fait, {{D3b}} (cassure sans rebond), ne peut donc pas être en tête ; il ne l'est pas ici, la règle ne change rien aux parts.
- **Résultat à 7h30** : {{D1}} reste en tête (54 % de D), {{D3a}} monte à 24 % : rien dans le rebond ne fournit le carburant d'un LPSY plus haut (OI en hausse, pas de spot). {{D3b}} tombe (4 %) : le prix est déjà au-dessus de T3. {{D2}} recule (18 %).
- **Ce qui départagera, dans les 1 à 4 prochaines bougies** : un sommet 1h qui cale sous le CP (46 067) sur volume ≤ ×0,85 donne {{D3a}} ; une clôture 1h au-dessus du LPS (46 148) avec un OI en baisse donne {{D1}} ; un delta spot qui dépasse +300 BTC avec un OI en baisse ouvre {{D2}}.

### 4. Scénarios 1h
[[fold: Graphe des scénarios]]
[[forecast]]
[[/fold]]
- {{#D1}}**D1 — LPSY au cœur 46,4k** : 8h 46 050, 9h 46 150, retour à 46 000 à 10h, puis montée lente : 46 250 à 12h, 46 400 à 14h, LPSY à 46 450 vers 16h, sous le haut du cœur (46 505). Puis 45 900 à 21h, 45 500 à 1h le 22/12, SOW sous 45 391 vers 8h. **Signe attendu** : une clôture 1h au-dessus de 46 148 portée par des shorts qui sortent, puis un sommet sec (≤ ×0,85) dans 46 371–46 505.
[[fold.plain: D1 — pour / contre]]
**Pour** : plan 4h (24 %, la plus forte part de D) ; le cœur 46,4k est la confluence la plus forte au-dessus du prix.
**Contre** : ce cœur a déjà servi de LPSY à 1h ; le rebond actuel n'a pas le carburant d'un retour (OI en hausse, pas de sorties de shorts).
[[/fold]]
- {{#D3a}}**D3a — LPSY sous la glace, dans K4** : sommet à 46 000–46 050 dès 8h–9h, sous le CP (46 067), sur volume sec ; reprise de la baisse à 10h, SOW sous 45 391 vers 12h, puis LPSY 2 au retest de 45 300–45 400 vers 15h. **Signe attendu** : un sommet 1h sous 46 067 à ≤ ×0,85, puis une bougie 1h qui casse 45 391 à ≥ ×1,3.
[[fold.plain: D3a — pour / contre]]
**Pour** : sommets décroissants (le LPSY suivant se fait plus bas que 46 473) ; un rebond porté par des longs neufs sans spot ; une bande 8h cassée juste au-dessus du prix, avec un bearish order block 1h sous le CP.
**Contre** : le creux de 5h a été racheté (CLV 0,88) ; deux bougies seulement : l'horloge ne tranche pas encore.
[[/fold]]
- {{#D2}}**D2 — LPSY au cœur 46,9k** : reprise de 46 148, 46 550 vers 13h, repli, puis LPSY à 46 950 vers le 22/12 0h, sous le sommet du jump. **Signe attendu** : un delta spot qui accélère et un OI en baisse sur la reprise de 46 505.
- {{#D3b}}**D3b — cassure sans rebond** : repli à 45 750 à 8h, sous T3 à 9h (45 450), SOW sous 45 391 à 10h, retest de 45 300–45 400 à 11h. **Signe attendu** : une bougie 1h qui clôture sous T3 à ≥ ×1,0 dès la prochaine heure.

### 5. Cœurs de confluence
Le schéma trace la zone, la confluence la resserre : {{C4}} est le seul cœur trouvé dans la bande K4 au-dessus du prix. Les cœurs du plan 4h restent ceux de {{D1}} ({{C3}}) et de {{D2}} ({{C2}}).
[[cores]]

### 6. Entrées, classées par probabilité
[[entries]]
- **Rattrapage (plan B, hors classement)** : {{ES1}}, le retest de 45 300–45 400 après une clôture 1h sous 45 391. Il gagne dans toute la famille D mais attend la cassure ; son R est plus faible.
- **Entrées de zone** : {{EK4}} est la première ; elle entre avant, au meilleur prix. Son stop 8h (46 820) est au-dessus du cœur 46,4k : elle gagne dans {{D3a}} **et** dans {{D1}}, dont le LPSY à 46 450 ne la sort pas. Ensemble, les deux couvrent D1, D3a et D3b ; {{ES2}} et {{ES1b}} ne servent que si le rebond monte plus haut.
[[space]]
[[fold.cell: Alertes TradingView]]
Code 1h : zones des entrées, signaux de l'arbitrage (LPSY sec sous le CP, reprise du LPS, cassure du creux) et règles d'invalidation. Indicateur à poser sur le graphe 1h.
[[alerts]]
[[/fold]]

### 7. Rejeu : ce qui s'est passé
[[suivi]]
- **7h** : sommet 46 056, dans {{C4}} : {{EK4}} (46 050) est servie.
- **8h** : sommet 46 085, 18 points au-dessus du CP, sous le LPS (46 148). Volume ×0,59, OI +0,15 %, delta perp −47, spot −68 : LPSY sec sous la glace. C'était le signe attendu de {{D3a}}.
- **9h** : 45 978 → 45 298, ×1,69, spread 1,61 ATR, CLV 0,05. Delta perp −1 637 BTC, spot −185 BTC, OI +0,03 %, 69,5 BTC de longs liquidés : des longs sortent ou sont liquidés et autant de shorts entrent. Le creux de 45 391 casse : SOW 1h.
- **10h** : retour à 45 476 par en dessous : {{ES1}} (45 350) est servie à son tour.
- **Ensuite** : creux 44 900 à 12h, puis 44 673 à 15h (×2,89). Les deux entrées restent ouvertes : aucun stop touché (8h ni 1h). Meilleur point 44 673 : +1 377 points pour {{EK4}} (+1,8 R sur le stop 8h), +677 pour {{ES1}} (+1,0 R). La cible (43 818) n'est pas atteinte.
- **Lecture honnête** : à 7h30, le zoom ne désignait pas {{D3a}} comme le plus probable ({{D1}} restait en tête). Ce qui évitait de rater le short, c'est l'ordre posé dans le cœur de K4, dont le stop 8h couvrait aussi D1, puis le rattrapage écrit d'avance. À 9h (deux bougies de plus), l'horloge et le sommet sec de 8h auraient fait passer {{D3a}} devant.
- **Critère du stock de shorts (22/12)** : il pousse ici dans le mauvais sens (D1 de 50 à 54 % de D, D3a de 28 à 24 %). Les 2 400 BTC de shorts ouverts dans la nuit n'ont pas été purgés à la hausse : le rebond a calé sous le CP. Un stock de shorts est un carburant possible, pas une promesse.
- **Règle fixée pendant ce rejeu** : un cœur que le rebond a déjà dépassé ne compte pas (ici T3 + VWAP, 45 657–45 690, sous le cours) ; à score égal, le short prend le cœur le plus haut.

###+ 8. Bandes
[[bands]]

###+ 9. Niveaux
[[levels]]
"""
}
json.dump(spec, open(SP + "spec_text.json", "w"), ensure_ascii=False, indent=1)
