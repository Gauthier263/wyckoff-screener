# Heure des LPSY et des LPS (30/12)

Question : à quelle heure de la journée se forment les LPSY avant un markdown et les LPS avant un markup, sur BTC ?
Deux études : **structure lue en 1h et en 4h** (partie A, demande de Gauthier), puis structure 4h datée à 15 min près (partie B).

# A. Tout lu sur les bougies 1h, puis 4h

`python -m screener.htf.lps_hours_study --dir <données> --tf 1h` (ou `4h`). Plage de 30 bougies de l'unité, haute de 2,5 à 10
ATR, borne d'au moins 6 bougies ; cassure en clôture ; pivots de 1 ATR ; LPSY validé si le cours perd 2 ATR avant de redépasser
son sommet (60 bougies au plus). LPS en miroir. BTC, 01/2018 → 29/12/2026, ETH en contrôle. Témoin entre parenthèses : tous les
pivots de même taille. La plage se mesure sans les 3 dernières bougies (comme `buffer` dans le screener) : sinon une mèche qui
perce la borne juste avant la clôture faisait écarter la cassure (`gap=0`, première version : 40 % de cas en moins, mêmes conclusions).

| Bougies 1h (séance, Paris) | LPSY, 1 232 cas | LPS, 1 310 cas | Bougie 4h (ouverture CET) | LPSY, 298 cas | LPS, 345 cas |
|---|---|---|---|---|---|
| Asie, 1h–9h | 29 % (29) | 28 % (28) | 1h | 18 % (18) | 16 % (16) |
| Europe, 9h–15h | 27 % (25) | 26 % (25) | 5h | 11 % (12) | 14 % (12) |
| US, 15h–22h | 32 % (34) | 34 % (35) | 9h | **18 % (12)** | **18 % (13)** |
| Creux, 22h–1h | 12 % (12) | 11 % (12) | 13h | 21 % (20) | 20 % (21) |
| | | | 17h | 14 % (18) | 18 % (20) |
| | | | 21h | 17 % (20) | 13 % (17) |

Écart au témoin par séance : 1h p = 0,45 (LPSY) et 0,58 (LPS) ; 4h p = 0,02 et 0,04 (surplus sur la bougie de 9h). ETH : 0,55 et 0,31
en 1h, 0,15 et 0,75 en 4h.

## Un petit surplus de 11h à 17h, pic à 15h

- **15h est l'heure la plus fréquente** des LPSY et des LPS, sur BTC (6,5 % et 8,0 %, témoin 5,1 et 5,3 %) comme sur ETH (7,2 % et 6,9 %,
  témoin 5,2 et 5,1 %).
- **11h–17h, BTC** : 31 % des cas pour 27 % des pivots (p corrigé du choix de la fenêtre < 0,001). Même signe en 2018–20 (+2 points),
  2021–23 (+4), 2024–26 (+5), et avec tous les réglages essayés (plage 20 et 50, pivots 1,5 et 2 ATR, objectif 3 ATR : +2 à +6).
- **ETH**, même fenêtre fixée d'avance : 30 % pour 28 % (z = 2,2), rien en 2018–20, rien de net avec des pivots de 1,5 et 2 ATR.
- **Réussite** des rebonds d'après cassure : BTC 21 % dans la fenêtre, 18 % ailleurs ; ETH 20 % et 20 %. Toujours sous le hasard
  (25 à 26 % : distance au sommet ÷ distance totale). Par séance : p = 0,85 et 0,33 (1h), 0,51 et 0,97 (4h).

Effet réel sans doute, mais petit : il dit où *regarder*, pas quel rebond prendre. 69 % des LPSY et LPS se forment hors de la fenêtre.

## Volume sec : pas d'avantage, plutôt l'inverse

Réussite des rebonds après cassure selon le volume de la bougie de l'extrême (seuil ×0,85 ; hasard 25 à 28 % partout) :

| | Rvol(20) sec | pas sec | même heure sec | pas sec |
|---|---|---|---|---|
| BTC 1h LPSY | 16 % [14–18] | 20 % [18–22] | 17 % | 19 % |
| BTC 1h LPS | **14 %** [12–17] | 21 % [19–22] | 16 % | 20 % |
| ETH 1h LPSY | 17 % [15–19] | 21 % [19–23] | 19 % | 20 % |
| ETH 1h LPS | **16 %** [14–18] | 22 % [20–23] | 17 % | 21 % |
| BTC 4h LPSY | 16 % [12–21] | 21 % [18–25] | 14 % | 23 % |
| BTC 4h LPS | 19 % [14–26] | 22 % [19–26] | 17 % | 23 % |
| ETH 4h LPSY | 20 % [15–25] | 20 % [16–24] | 20 % | 20 % |
| ETH 4h LPS | **12 %** [9–17] | 22 % [19–26] | 15 % | 21 % |

Un extrême sec est **plus souvent redépassé** qu'un extrême à volume, ou autant ; jamais moins. Avec des pivots de 2 ATR (BTC 1h),
l'écart disparaît sur les LPSY (32 % contre 31 %) et se réduit sur les LPS (28 % contre 32 %). Le volume de la même heure corrige le biais
d'horloge (partie B), il ne rend pas le « sec » prédictif. Portée : volume de la **seule bougie de l'extrême**, sans la séquence (UTAD,
SOW franc), ni l'OI, ni le CVD ; ne dit rien du volume de tout le rebond. Cohérent avec `local_distribution.md` (« un volume sec au
sommet du LPSY n'améliore rien de net »).

## Détecteur du screener (`detect_window_structure`, 60 bougies, BTC)

Mesure ponctuelle (script non versionné). En 4h, 344 LPSY et 383 LPS : 44 % et 43 % sur les bougies de 21h et 1h CET, 9 % et 7 % sur
celle de 13h, comme l'ensemble des bougies assez sèches pour son seuil (37 % et 10 % ; p = 0,25 et 0,07). Son heure préférée est
celle du Rvol(20) bas, pas celle du marché.

## Limites

Environ un test sur vingt sort sous 5 % par hasard, et plusieurs dizaines ont été faits. Rebonds d'une même cassure non
indépendants. Aucun frais. Les cas 4h sont trop peu nombreux pour exclure un écart de quelques points.

# B. Structure 4h datée à 15 min près

**Méthode.** BTC spot (Binance), 15m, 01/2018 → 29/12/2026, heure de Paris ; ETH en contrôle. Script
`screener/htf/lps_hours_study.py`. Définitions sur le **prix seul** :
- plage de 5 jours, haute de 2,5 à 10 ATR 4h, borne posée depuis 24 h au moins ; cassure = clôture 1h au-delà ;
- LPSY **avant la cassure** = dernier sommet (pivot de 1 ATR 4h) sous le haut de la plage ; **après la cassure** = rebond parti
  d'un creux sous la borne cassée et resté sous le haut de la plage ;
- validé si le cours perd 2 ATR (sous la borne, ou sous le creux d'avant le rebond) **avant** de redépasser ce sommet. LPS en miroir.

Le « volume sec » n'est pas un critère ici : voir plus bas pourquoi. Deux témoins : tous les pivots de même taille (ils
portent déjà le rythme de volatilité de la journée) et les rebonds ratés du même contexte (l'heure prédit-elle le succès ?).

## Quand ? (BTC, 201 LPSY et 223 LPS validés)

| Séance (Paris) | Part de la journée | LPSY | Témoin | LPS | Témoin |
|---|---|---|---|---|---|
| Asie, 1h–9h | 33 % | 25 % | 27 % | 25 % | 27 % |
| Europe, 9h–15h | 25 % | 29 % | 21 % | 25 % | 21 % |
| **US, 15h–22h** | 29 % | **33 %** | 37 % | **41 %** | 40 % |
| Creux, 22h–1h | 12 % | 12 % | 14 % | 9 % | 13 % |

Écart au témoin : p = 0,08 (LPSY), 0,36 (LPS) ; ETH : 0,91 et 0,61. LPSY d'après cassure seuls : p = 0,04 (plus d'Europe), non
retrouvé sur ETH. **La répartition est celle de n'importe quel pivot** : les
extrêmes se forment quand le cours bouge. Heure par heure, maximum LPSY à 16h (23 cas sur 201), LPS à 15h (21 sur 223).

**Depuis 2024** (72 LPSY, 77 LPS), l'après-midi pèse plus : **13h–19h = 50 % des cas**, pour 37 % des pivots témoins et 25 % de la
journée. Fenêtre choisie après coup : p corrigé de ce choix = 0,046, et ETH ne le confirme pas (meilleure fenêtre 13h–17h,
33 % contre 24 %, p corrigé 0,36). Indice, pas règle.

## L'heure prédit-elle la réussite ?

Non. Rebonds **après** la cassure (BTC) :

| Séance | LPSY validés / tranchés | LPS validés / tranchés |
|---|---|---|
| Asie | 18 % [13–26] | 18 % [13–25] |
| Europe | 26 % [19–34] | 19 % [14–26] |
| US | 16 % [12–22] | 21 % [16–27] |
| Creux | 18 % [11–28] | 15 % [9–25] |
| Ensemble | 19 % (103 / 529) | 19 % (113 / 592) |

Les LPSY d'Europe semblent meilleurs (26 %), mais ETH donne l'inverse (13 %, la plus faible des séances) : bruit.
Un rebond après cassure n'est le dernier qu'**une fois sur cinq**, moins qu'une marche aléatoire de même géométrie (25 %) : le
retour dans la plage domine. Candidats d'une même cassure non indépendants, écart à prendre avec prudence.

## Piège : le « volume sec » fabrique une heure

Le Rvol(20) compare une bougie aux 20 précédentes, donc la nuit à l'après-midi US. Bougies de semaine sous ×0,85, BTC :

| Bougie 4h (UTC ; heure CET) | 0h (1h) | 4h (5h) | 8h (9h) | 12h (13h) | 16h (17h) | 20h (21h) |
|---|---|---|---|---|---|---|
| Rvol(20) ≤ 0,85 | 45 % | 52 % | 36 % | **8 %** | 28 % | **62 %** |
| Volume ÷ même heure ≤ 0,85 | 35 % | 36 % | 35 % | 34 % | 37 % | 37 % |

La bougie 21h CET est « sèche » presque deux fois sur trois, celle de 13h CET presque jamais, quel que soit le contexte.
Filtrer les LPS au Rvol(20) 1h ≤ 0,85 en met 55 % en Asie et 10 % aux US (31 cas) ; au volume de la même heure, 28 % et 47 %
(43 cas). Une étude des heures qui exige un volume sec au Rvol(20) trouve la nuit **par construction**.

## Divers

- Délai médian entre l'extrême et le départ (cassure de la borne, ou nouveau creux / sommet) : LPSY 11 h avant cassure, 6 h
  après ; LPS 10 h dans les deux cas. La moitié des cas : 2 à 22 h.
- Week-end : 18 % des LPSY et des LPS, témoin 19–20 %, pour 29 % de la semaine.

## Limites

- Définition mécanique : ni CVD, ni OI, ni lecture de la séquence. Les LPS / LPSY étiquetés à la main dans `analyses/` sont
  une quinzaine, sur deux semaines : trop peu pour un test.
- L'heure est celle de l'extrême, connue après coup. Sept réglages essayés (plage 80 et 240 h, pivot 0,7 et 1,5 ATR, objectif
  1 et 3 ATR) sur deux actifs : 2 tests sur 28 sous 5 %, dans des séances différentes et sans confirmation par l'autre actif.
- Effectifs qui permettent d'exclure un effet fort (part doublée), pas un écart de quelques points. ETH n'est pas indépendant de BTC.
