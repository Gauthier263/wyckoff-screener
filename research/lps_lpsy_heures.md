# Heure des LPSY et des LPS (30/12)

Question : à quelle heure de la journée se forment les LPSY avant un markdown et les LPS avant un markup, sur BTC ?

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
