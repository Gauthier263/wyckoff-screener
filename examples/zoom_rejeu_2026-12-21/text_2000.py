import json
SP = "/tmp/claude-0/s/267260271212/scratchpad/zoom20/"
MASTER = "https://claude.ai/artifact/S5CRLQvn6DuYDN8nmnH2CU"
t = {
 "tf": "1h", "shift": 15,
 "page_title": "BTC 1h zoom short",
 "title": "BTCUSDT 1h — zoom d'entrée short sous le plan 4h (suivi de 16h30), rejeu à 20h CET le 21/12",
 "subtitle": ("Rejeu : données coupées au 21/12 20h CET (dernière bougie 1h close : 19h) ; les bougies suivantes sont dessinées par-dessus. "
              "Plan maître : BTC 4h du 21/12 7h30, suivi de 16h30. Unité de structure : 8h (ATR 1 336 ; plage 40 833–51 460 = 8,0 ATR, 50 bougies). "
              "Structure locale 1h : 44 673–45 983 = 3,5 ATR 1h, 1,0 ATR 8h ; elle porte le timing, entrées et stops restent calibrés sur l'ATR 8h. "
              "Prix + CVD spot : Binance 1h. OI coin, delta perp, ratio L/S, liquidations, funding : Binance via Coinalyze. Heures CET. "
              "Version précédente (rejeu de 7h30) : historique de cette page et analyses/btc_1h_zoom/2026-12-21_0730.json."),
 "bias": "distribution", "label_family": "D",
 "view": {"from": "20/12 20:00", "to": "22/12 08:00", "min_bars": 60},
 "keep_levels": ["N4"],
 "levels": [
  {"id": "N50", "tag": "Creux 15h", "price": 44673, "label": "creux de la purge de 15h", "kind": "demand", "rank": "major", "from": "21/12 15:00",
   "reason": "Mèche de 15h (×2,89, 146 BTC de longs liquidés), rachetée (CLV 0,58) : plancher de la structure 1h, dans la zone du LPS profond d'A2 (44 482–44 856)."},
  {"id": "N51", "tag": "LPSY 17h", "price": 45480, "label": "sommet de 17h", "kind": "supply", "rank": "major", "from": "21/12 17:00",
   "reason": "Rebond de 17h porté par des longs neufs (OI +0,53 %), rejeté à 18h (CLV 0,09) ; sommet égal à celui de 10h (45 476) : poche de stops."},
  {"id": "N52", "tag": "Retest 10h", "price": 45476, "label": "retest du creux cassé", "kind": "supply", "rank": "minor", "from": "21/12 10:00",
   "reason": "Premier retour par en dessous sur le creux cassé (45 391), ×0,86."}
 ],
 "events": [
  {"id": "SOW", "name": "SOW", "time": "21/12 09:00", "where": "low", "kind": "supply", "verdict": "validé", "theory_of": "SOW",
   "sense": "Cassure du creux 45 391, clôture 45 298 (CLV 0,05). Delta perp −1 637 BTC, spot −185 BTC, OI +0,03 %, 69,5 BTC de longs liquidés : des longs sortent ou sont liquidés et autant de shorts entrent."},
  {"id": "LPSYa", "name": "LPSY", "time": "21/12 10:00", "where": "high", "kind": "supply", "verdict": "validé, volume limite", "theory_of": "LPSY",
   "sense": "Retour par en dessous à 45 476, ×0,86, CLV 0,24 ; OI stable (+0,01 %), perp −241 : le creux cassé tient comme résistance."},
  {"id": "PG", "name": "PG", "full": "PG : purge de longs", "time": "21/12 15:00", "where": "low", "kind": "trap", "verdict": "ambigu",
   "sense": "Mèche à 44 673, ×2,89, spread 1,80 ATR, 146 BTC de longs liquidés, puis clôture à 45 075 (CLV 0,58). OI +0,87 %, perp +1 272, spot −346 : des longs neufs rachètent la mèche au perp pendant que le comptant vend.",
   "naming": "Pas un SC : la tendance de la structure n'est pas épuisée (pas de climax de capitulation après un markdown long ; ×2,89 sur une purge de longs, pas une vente panique de détenteurs). Pas un spring : il n'y a pas de plage 1h dont il casserait le bas. Dans A, c'est le LPS profond d'A2 touché, mais à volume fort, pas le test sec attendu.",
   "theory": "Dans D, une purge qui rachète sa mèche avec des longs neufs (OI en hausse) recharge le carburant baissier ; dans A, il faudrait un retour sec (≤ ×0,85) sur la zone, puis une reprise de 45 391 avec un spot acheteur."},
  {"id": "LPSYb", "name": "LPSY", "time": "21/12 17:00", "where": "high", "kind": "supply", "verdict": "ambigu, pas sec", "theory_of": "LPSY",
   "sense": "Sommet 45 480, ×1,32 (pas sec), OI +0,53 %, perp +550, spot +266 : des longs neufs et un peu de comptant. Rejeté à 18h : clôture 44 870 (CLV 0,09), perp −424."},
  {"id": "R19", "name": "R19", "full": "R19 : repos sous 45 000", "time": "21/12 19:00", "where": "low", "kind": "pivot", "verdict": "en cours",
   "sense": "Range 44 743–44 925, ×0,50, OI +0,23 %, perp +30 : ni offre ni demande ; la foule passe à 73,9 % longue.",
   "naming": "Bougie de repos, pas un test : elle ne revient pas sur un niveau de structure.",
   "theory": "Après un LPSY rejeté, D attend une reprise de l'offre (volume ≥ ×1,3 sous 44 673) ; un repos qui dure sous volume sec laisse la place à un rebond."}
 ],
 "families": {"D": "D 58 % redistrib."},
 "forecast": {"bars": 48, "fut": 60, "range": [43400, 47200],
              "levels": ["N51", "N50", "N32", "N11", "N4", "N29", "N23"],
              "bands": [{"lo": 45443, "hi": 45511, "label": "Cœur 45,5k, score 4", "core": "C4"}, {"lo": 45701, "hi": 45851, "label": "Cœur 45,8k, score 4", "core": "C5"},
                        {"lo": 46371, "hi": 46505, "label": "Cœur 46,4k, score 4", "core": "C3"}],
              "marks": [], "caption": ""},
 "entries": {"bars": 48, "fut": 40, "levels": ["N51", "N50", "N32", "N11", "N29", "N23"], "atr": 1336, "range": [43400, 47200], "bands": [], "caption": ""},
 "alerts": {
   "levels": [],
   "rules": [{"name": "D3a / D3b caducs : T3 repris", "price": 45649, "dir": "above"},
             {"name": "D invalidé (au-dessus du haut de la zone cassée)", "price": 46880, "dir": "above"},
             {"name": "Rattrapage armé (clôture sous le creux de 15h)", "price": 44673, "dir": "below"}],
   "signals": [
     {"name": "D3b LPSY court sec sous T3", "lo": 45443, "hi": 45511, "checks": {"vol_max": 0.85, "clv_max": 0.4}, "window": [2, 10], "note": "puis MSS baissier 15m"},
     {"name": "D3c sorties de shorts vers K4", "price": 45649, "dir": "above", "checks": {"oi": "down"}, "note": "viser le cœur 45 701–45 851"},
     {"name": "D3a cassure du creux de 15h", "price": 44673, "dir": "below", "checks": {"vol_min": 1.3, "clv_max": 0.3, "oi": "up"}, "note": "puis retest 44 580–44 673"}],
   "paths": ["D3a", "D3b", "D3c", "D1"]},
 "footer": "Le mémo théorie est joint : il sert ici à vérifier qu'un LPSY cale sur volume ≤ ×0,85 (celui de 17h ne l'était pas) et qu'une cassure du creux de 15h atteint ×1,3.",
 "text": f"""### 1. Plan 4h hérité
- **Plan maître** : BTC 4h du 21/12 7h30, état du suivi de 16h30 ({MASTER}). Famille D à 58 % : D3 (cassure directe) 42 %, {{D1}} 10 %, {{D2}} 6 % ; B 22 % ; {{A2}} 20 % ; A1 invalidé. Le zoom repart de ces probabilités et ne touche ni à B ni à A.
- **Repris sans changement** : les bandes K1 à K6, les cœurs {{C1}}, {{C2}}, {{C3}}, les entrées S2 et S1b et les invalidations (D invalidé au-dessus de 46 880, le creek ; confirmé sous 43 818, le test du spring).
- **Entrée S1 du plan** (short 45 350, stop 46 100) : déclenchée au retest de 10h, ouverte à 20h ; cours 44 827, environ +0,7 R ; son point mort (+1 R) est à 44 600, pas encore atteint (creux 44 673).
- **Ce que le zoom décide** : quel LPSY vient avant la suite de la baisse, et où remettre un short.

### 2. Structure 1h
[[events]]
- **Séquence depuis 9h** : {{SOW}} (cassure de 45 391), {{LPSYa}} sec au retest, descente à 44 900, {{PG}} à 44 673, rebond jusqu'au {{LPSYb}} (45 480, sommet égal à celui de 10h), rejeté à 18h. Une petite structure de redistribution 1h, 44 673–45 480, sous le creux cassé.
- **Rebond de 15h à 17h, en volume, puis OI, puis deltas** : volume ×1,49 en moyenne mais en chute (×2,89 → ×0,50) ; OI coin +1,93 % ; delta perp +1 673 BTC, spot −426 BTC. Des longs neufs achètent au perp pendant que le comptant vend : une demande fragile, rejetée à 17h.
- **Tierces, en sens commun** : la foule passe de 71,1 % longue à 9h à 73,9 % à 19h, le funding reste nul, et les longs se font liquider à chaque creux (69 BTC à 9h, 48 à 12h, 146 à 15h), les shorts à peine (24 BTC au plus par bougie). Une foule longue qui grossit et se fait purger nourrit la baisse.
- **Lecture froide, ce qui contredit** : l'OI coin a pris +3,6 % depuis 9h (114 062 → 118 118 BTC) pendant que le prix baissait. Une partie de ces positions sont des shorts d'initiative (9h, 11h). Aucun n'a été liquidé : si 44 673 tient, ils sont le carburant d'un rebond plus haut que 45 480.
- **Note fractale** : sur le 4h, cette structure 1h est le LPSY de D3 (bougie de 17h en cours). Le plan l'attendait vers 45 500 : le sommet de 45 480 y est.

### 3. Arbitrage des sous-scénarios
[[block: arbitrage]]
- **Maillon LPSY d'abord** (règle du 22/12) : le rebond de 17h (45 480) n'était pas un LPSY sec (×1,32 pour un seuil de ×0,85, CLV 0,53). Le schéma attend encore son LPSY au retour sous la glace, la bande de structure cassée K4 (45 649–46 067). Les parts de départ viennent donc du schéma : glace 50 %, autres LPSY (court sous T3, cœurs plus hauts) 30 %, cassure directe 20 %, plafonnée à 25 % de D. Ces poids sont provisoires. Le total de D reste 58 %.
- Critères de flux ensuite : un critère rempli pèse × 1,3, un critère contredit ÷ 1,3. Critère ajouté le 22/12 : le stock de shorts d'initiative non liquidés depuis le sommet de 46 085 (1,4 % de l'OI, au-dessus du seuil de 1 %) donne du carburant aux LPSY plus hauts (D3c, D1, D2) et contredit la cassure directe (D3a). Appréciations, non mesurées.
- **Résultat à 20h** : {{D3c}} (LPSY sous la glace) 36 % de D, {{D3b}} (LPSY court) 28 %, {{D3a}} (cassure directe) 24 %, plafonnée, {{D1}} 7 %, {{D2}} 5 %. Le flux tempère la glace : le rebond de 17h n'a pas eu de shorts qui sortent ni de comptant acheteur. Mais le stock de shorts non liquidés lui laisse du carburant. Sans la règle, D3a restait en tête (43 %).
- **Ce qui départagera** : une clôture 1h sous 44 673 à ≥ ×1,3 avec un OI en hausse donne {{D3a}} ; un retour sec (≤ ×0,85) qui cale dans 45 443–45 511 donne {{D3b}} ; une montée au-dessus de T3 (45 649) avec un OI en baisse (des shorts sortent ou sont liquidés) confirme {{D3c}}.

### 4. Scénarios 1h
[[fold: Graphe des scénarios]]
[[forecast]]
[[/fold]]
- {{#D3a}}**D3a — cassure directe** : 44 780 à 20h, 44 700 à 21h, cassure de 44 673 vers 22h (SOW 1h), retest par en dessous à 23h, 44 400 à 1h, 44 200 à 4h, 44 000 à 8h, test du spring (43 818) vers 12h le 22/12. **Signe attendu** : une clôture 1h sous 44 673 à ≥ ×1,3 avec un OI en hausse dans les 4 prochaines bougies.
[[fold.plain: D3a — pour / contre]]
**Pour** : c'est le trajet du plan 4h ; le LPSY de 17h a calé sous T3 et a été rejeté ; le comptant vend ; la foule longue grossit.
**Contre** : le creux de 15h a été racheté ; des shorts ouverts depuis 9h n'ont pas été inquiétés ; la bougie de 19h ne montre aucune offre (×0,50).
[[/fold]]
- {{#D3b}}**D3b — LPSY court, sous T3** : remontée lente, 45 050 à 21h, 45 250 à 23h, LPSY à 45 480 vers 2h le 22/12, sous T3, sur volume sec ; reprise de la baisse à 3h, cassure de 44 673 vers 9h. **Signe attendu** : un sommet 1h dans 45 443–45 511 à ≤ ×0,85, puis une bougie de rejet (CLV ≤ 0,3).
[[fold.plain: D3b — pour / contre]]
**Pour** : le creux de 15h tient et les creux sont rachetés au perp ; les sommets égaux de 10h et 17h (45 476 / 45 480) attirent le prix (des stops de shorts au-dessus).
**Contre** : le rebond de 17h a déjà servi ; le comptant vend.
[[/fold]]
- {{#D3c}}**D3c — LPSY sous la glace, dans K4** : l'étape du schéma que le LPSY non sec de 17h laisse en attente. Montée par sorties de shorts au-dessus de T3 vers 2h, LPSY à 45 780 vers 4h le 22/12, puis retour sous 45 000 à 12h et cassure de 44 673 vers 15h. **Signe attendu** : une montée au-dessus de 45 649 avec un OI coin en baisse et des shorts liquidés, puis un sommet sec dans K4.
- {{#D1}}**D1 / D2 — LPSY aux cœurs 46,4k / 46,9k** : demandent une reprise du LPS (46 148) ; rien dans le rebond de 17h ne les annonce.

### 5. Cœurs de confluence
Le schéma trace la zone, la confluence la resserre : {{C5}} dans K4, la glace (D3c), {{C4}} dans le creux cassé, sous T3 (D3b). Les cœurs du plan 4h restent ceux de {{D1}} ({{C3}}) et de {{D2}} ({{C2}}).
[[cores]]

### 6. Entrées, classées par probabilité
[[entries]]
- **Aucune entrée verte à 20h.** Avec le stop 8h, le gain jusqu'au test du spring (43 818) reste sous 2 R : {{EB}} 1,98 R, {{EK4}} 1,89 R (et son stop est à moins de 0,25 ATR du plus-haut 24 h, 46 959), {{EA}} 1,10 R. Avec le stop 1h, le R passe à 3,3–4,6, mais le garde-fou est rouge sur le point stop (règle A8).
- **Entrées de zone** : {{EB}} (LPSY court) passe devant {{EK4}} (LPSY sous la glace) en probabilité. Le trajet de la glace traverse 45 480 en montant et redescend sans toucher le stop 8h de EB : EB réussit dans D3b **et** dans D3c. Une échelle EB + EK4 couvre les deux.
- **Rattrapage (plan B, hors classement)** : {{EA}}, le retest de 44 673 après une clôture 1h dessous, si D3a casse sans rebond ; 1,1 R.
- **Décision** : c'est à Gauthier de trancher (rouge = alerte, pas refus). Le zoom ne voit pas d'entrée à 2 R avant que la cible suivante (bande SC – ST, 42 000) devienne la cible du plan.
[[space]]
[[fold.cell: Alertes TradingView]]
Code 1h : zones EB et EK4, signaux de l'arbitrage (LPSY court sec sous T3, sorties de shorts au-dessus de T3 vers la glace, cassure du creux de 15h) et règles d'invalidation. Indicateur à poser sur le graphe 1h.
[[alerts]]
[[/fold]]

### 7. Rejeu : ce qui s'est passé
[[suivi]]
- **21h** : mèche à 44 468 sous le creux de 15h, ×1,60, OI −0,37 %, perp −1 519, 65 BTC de longs liquidés : des longs sortent ou sont liquidés. Clôture 44 717, au-dessus de 44 673 : pas de cassure en clôture, {{EA}} n'est pas armée.
- **22h–2h** : retour vers 45 000–45 245 sur volume ×0,56 à ×1,00, OI en baisse (−0,52 %, −0,27 %).
- **3h–4h le 22/12** : poussée à 45 893, ×1,40 puis ×1,67, OI −0,22 % puis −0,37 %, perp +1 701 et +714, 69 puis 54 BTC de shorts liquidés : des shorts sont liquidés. C'est le carburant qui manquait à {{D3c}} à 20h. {{EB}} (45 480) est servie à 3h, {{EK4}} (45 780) à 4h ; le stop 1h de EB (45 840) est touché à 4h.
- **5h** : sommet 45 917 dans K4, CLV 0,12, perp −1 394, OI −0,66 % : des longs sortent. **6h** : 45 623 → 44 809 (creux 44 717), ×1,74, spread 2,38 ATR, CLV 0,10, perp −1 608, spot −493, 113 BTC de longs liquidés. Creux 44 640 à 7h.
- **Bilan à 8h (provisoire, 44 758)** : EB +722 points (+0,9 R sur le stop 8h), EK4 +1 022 (+1,0 R) ; aucun stop 8h touché ; S1 du plan toujours ouverte (stop 46 100 non touché). La cible (43 818) n'est pas atteinte.
- **Lecture honnête** : avec la règle « maillon LPSY d'abord » et la glace prise sur la bande de structure K4, le zoom de 20h met {{D3c}} en tête (36 % de D) ; c'est lui qui s'est joué. Sans la règle, il était à 9 %. La règle et le choix de la glace ont été posés le 22/12, après avoir vu l'issue : ils restent à éprouver sur d'autres cas. L'échelle EB + EK4 avec stop 8h a tenu ; la variante 1h de EB a été sortie.

###+ 8. Bandes
[[bands]]

###+ 9. Niveaux
[[levels]]
"""
}
json.dump(t, open(SP + "text20.json", "w"), ensure_ascii=False, indent=1)
