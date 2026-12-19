# La confluence fait-elle le retournement ? Mesure du 17/12/2026

Demande de Gauthier (17/12) : calibrer les entrées et les stops sur des **confluences** (order
blocks, FVG, Fibonacci / OTE, EMA, pools de liquidité, volume profile) en plus du schéma Wyckoff,
« ce sont ces confluences qui déterminent un retournement ». Choix validés par QCM : appliquer un
score transparent tout de suite **et** le mesurer ; déclencheur = balayage + MSS en 15m / 1h ;
stop au-delà de l'extrême de la confluence + 0,5 ATR de structure.

Code : `screener/confluence.py` (détecteurs, zones, stop, MSS), `screener/htf/confluence_study.py`
(étude). Rejouer : `python -m screener.htf.confluence_study --symbols BTC/USDT ETH/USDT --years 6`.

## Ce que disent les études publiques (recherche du 17/12)

- **Order blocks** (MarketTrace, 2 142 blocs BTC 1h / 4h / 1D, 2024–2026, témoin = rectangles au
  hasard de même hauteur et même distance) : aucun avantage. 4h : 57,0 % tenus contre 61,2 % pour le
  témoin ; 1D : 64,7 % contre 71,2 %. Un FVG dans le bloc : 62,4 % contre 56,5 % (1h). Balayage de
  liquidité et alignement HTF non testés.
- **FVG** (MarketTrace, 4 827 gaps BTC) : comblés très souvent (4h : 54 % comblés en entier sous
  24 h), mais à peine plus qu'un niveau quelconque à même distance (+1,5 à +3,2 points). En touche,
  un FVG baissier ne fait pas résistance.
- **Fibonacci** : aucune étude crypto sérieuse trouvée ; sur actions, les retracements 38 / 50 / 62 %
  ne sont pas plus souvent atteints qu'un autre niveau.
- **EMA** : pas de test rigoureux du rebond sur la 50 / 200 en 4h.
- Les sources ICT (OTE 0,62–0,79, consequent encroachment, balayage puis MSS) sont des conventions
  d'école, sans test publié.

## Protocole

BTC et ETH 4h, déc. 2020 → déc. 2026, une observation toutes les 30 bougies (horizon 30 :
observations indépendantes). À chaque date, avec les seules données passées : order blocks 4h,
FVG 4h, Fibonacci de la dernière jambe de 180 bougies, EMA 20/50 4h et 1D, sommets / creux égaux,
volume profile (POC, VAH, VAL), VWAP ancré sur l'extrême de la jambe. **La famille Wyckoff n'entre
pas** (niveaux d'analyste, non automatisables). Zones = cœurs de score ≥ 1 entre 0,3 et 4 ATR du
prix. **Témoin** : une bande de même largeur, même côté, distance comparable (± 0,5 ATR), score 0.

1. **Réaction** : après la première touche, le prix s'écarte d'1 ATR avant une clôture à plus de
   0,5 ATR au-delà de la zone (la barre de la touche ne compte que pour l'échec).
2. **Déclencheur** (1h) : touche → balayage sans clôture au-delà de zone + 0,5 ATR → MSS (clôture 1h
   au-delà du dernier pivot opposé) → entrée à la clôture, stop = côté lointain + 0,5 ATR 4h,
   cible 2 R.

## Résultats

Réaction (taux sur les cas tranchés, IC 95 % Wilson) :

| Groupe | BTC | ETH |
|---|---|---|
| témoin (score 0) | 0,53 [0,50–0,55] n=1145 | 0,55 [0,52–0,58] n=1073 |
| score 1 | 0,55 [0,51–0,59] n=600 | 0,53 [0,49–0,58] n=538 |
| score 2 | 0,50 [0,46–0,54] n=598 | 0,51 [0,47–0,55] n=586 |
| score 3 | 0,51 [0,45–0,58] n=220 | 0,50 [0,43–0,57] n=212 |
| score 4+ | 0,62 [0,48–0,74] n=52 | 0,52 [0,38–0,66] n=48 |

Déclencheur balayage + MSS, gain à 2 R avant le stop :

| Groupe | BTC | ETH |
|---|---|---|
| témoin (score 0) | 0,26 [0,21–0,32] n=242, −0,21 R | 0,33 [0,28–0,40] n=224, 0,00 R |
| score 1 | 0,33 [0,25–0,42] n=117, 0,00 R | 0,33 [0,25–0,43] n=105, 0,00 R |
| score 2 | 0,30 [0,22–0,38] n=125, −0,11 R | 0,26 [0,18–0,35] n=105, −0,23 R |
| score 3 | 0,33 [0,21–0,48] n=45, 0,00 R | 0,30 [0,18–0,45] n=40, −0,10 R |
| score 4+ | 0,45 [0,21–0,72] n=11, +0,36 R | 0,00 [0,00–0,32] n=8, −1,00 R |

## Verdict

- **Le score de confluence automatisable ne prédit pas la réaction** : de 1 à 3 familles, rien ne
  sépare les zones du témoin, sur les deux actifs et les deux moitiés de l'historique. Le score 4+
  de BTC (0,62) est le seul écart, sur 52 cas, intervalle qui recouvre le témoin, et il ne se
  retrouve pas sur ETH (0,52) : à traiter comme du bruit tant qu'il n'est pas reproduit.
- **Le déclencheur balayage + MSS n'est pas rentable à lui seul**, en zone comme hors zone
  (espérance ≈ 0 R à 2 R). Le petit avantage du score 4+ sur BTC (11 cas) s'inverse sur ETH (8 cas).
- Conséquence : la confluence reste utile pour **placer** un ordre et un stop de façon lisible (là où
  sont la liquidité et les niveaux que d'autres regardent), mais **elle ne fabrique pas la
  probabilité**. Celle-ci vient du scénario Wyckoff (cadre, volume, OI, tierces) ; dans les fiches,
  la confluence se cite avec la mention « non mesurée / sans avantage mesuré ».

## Limites et suite

- La famille Wyckoff manque : la thèse exacte de Gauthier (« scénario Wyckoff **et** confluence »)
  n'est pas testée. Piste : rejouer sur les entrées archivées (`analyses/btc_4h`), quand il y en aura
  assez, en comparant les entrées sur un cœur de score ≥ 3 aux autres.
- Une seule définition par détecteur (order block à 2 ATR en 3 bougies — la règle ICT ajoutée le 19/12,
  cassure du dernier pivot dès 1 ATR, n'est pas mesurée ici : `bos=False` dans l'étude ; FVG à 3 bougies, jambe =
  extrêmes de 180 bougies) ; d'autres réglages donneraient d'autres effectifs.
- Pas de correction pour tests multiples ; les groupes « 4+ » ont moins de 60 cas.
- Pas de 15m (1h seulement pour le MSS) ; pas de séance ni de catalyseur.
