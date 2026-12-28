# Distribution locale sous une résistance (27/12)

Question : quand le cours touche une ancienne résistance 4h, dans quelle unité lire la petite distribution qui s'y forme,
et ses signaux (UTAD, LPSY) valent-ils un ordre ?

**Méthode.** BTC et ETH spot (Binance), 2020 → 27/12/2026, 242 contacts d'un ancien sommet 4h (zone : le sommet et 0,5 ATR 4h
dessous). Machine `screener/local_dist.py`, bougies closes seulement, suivie 5 jours ou jusqu'à deux clôtures 4h au-dessus du
sommet. Entrée à la clôture du signal, stop = extrême + 0,5 ATR 4h, cible 2 R, stop d'abord si les deux sont touchés dans la
même bougie, sans frais. Équilibre : 33 % ; témoin au hasard : 31 à 33 %.

| Plage / signaux lus en | 1h | 30m | 15m | plage 1h, signaux 15m (retenu) |
|---|---|---|---|---|
| Contacts avec une plage | 158 | 186 | 226 | 165 |
| Hauteur médiane (ATR 4h) ; part < 1 ATR | 1,64 ; 3 % | 1,22 ; 32 % | 0,96 ; 53 % | 1,56 ; 8 % |
| UTAD : n, 2 R atteint, moyenne | 44, 39 %, +0,16 R | 52, 44 %, +0,33 R | 84, 37 %, +0,11 R | 51, 41 %, +0,24 R |
| LPSY après UTAD | 28, 46 %, +0,46 R | 35, 31 %, 0,00 R | 55, 35 %, +0,04 R | 33, 55 %, +0,64 R (IC 95 % +0,09 à +1,09) |
| LPSY sans UTAD | 54, 30 %, −0,11 R | 76, 30 %, −0,09 R | 82, 33 %, −0,01 R | 59, 31 %, −0,08 R |

**Lecture.**
- 15m seul : plus de plages, mais une sur deux fait moins d'un ATR 4h (niveau interne, règle A8), et le LPSY n'y a pas d'avantage.
- Retenu : hauteur de la plage en ATR **1h** (2,5), signaux en clôture **15m** (UTAD au moins 2 h après le haut). Sur les mêmes
  contacts, le LPSY vient environ 3 h plus tôt qu'en 1h.
- LPSY **sans UTAD** : pas mieux que le hasard, quelle que soit l'unité. Alerte gardée pour information, dite comme telle.
- Un volume sec au sommet du LPSY n'améliore rien de net.

**Limites.** Petits effectifs (33 LPSY après UTAD), cinq réglages essayés sur les mêmes données, donc un biais de sélection ;
aucun frais. Le stop des alertes est à 0,5 ATR **8h** (unité de structure), pas 4h : moyennes +0,35 R (UTAD), +0,64 R
(LPSY après UTAD), −0,14 R (sans UTAD). La cible des alertes est un niveau (AR, 48 767), pas 2 R : le R dépend du prix du jour.
Le message de l'UTAD donne la taille de l'excès, son volume et l'OI (v27/12-c) ; leur lien avec le résultat n'a pas été mesuré.
Un climax de volume au sommet manque parfois (25/12/2026) : la plage est annoncée quand même, « haut sans climax ».

## Retest d'un support cassé (28/12)

Question : la même machine vaut-elle quelque chose quand la zone est un **support 4h perdu**, retesté par le dessous (LPSY de D1,
48 201–48 767) ?

**Méthode.** Mêmes données. Première clôture 4h sous le dernier creux 4h (pivot 3/3), puis retour sur ce creux dans les deux jours :
770 retests. Zone : le creux et 0,77 ATR 4h au-dessus. Suivi 5 jours, ou jusqu'à une clôture 4h au-dessus de la zone. Stop = extrême
+ 0,5 ATR 8h, cible 2 R. Un ordre posé au milieu de la zone, sans signal : 28 % à 2 R, −0,16 R.

| Hauteur de la plage mesurée en | 1h | 15m (retenu ici) |
|---|---|---|
| Retests avec une plage ; délai médian | 62 % ; 8 h | 86 % ; 2 h |
| Hauteur médiane (ATR 4h) | 1,32 | 0,67 |
| UTAD : n, 2 R atteint, moyenne | 185, 35 %, +0,04 R | 258, 29 %, −0,13 R |
| LPSY après UTAD | 98, 28 %, −0,17 R | 136, 34 %, +0,01 R (IC 95 % −0,23 à +0,26) |
| LPSY sans UTAD | 212, 30 %, −0,07 R | 333, 30 %, −0,09 R |

Avec des pivots 6/6 (415 retests) : mêmes conclusions.

**Lecture.** Aucun signal n'a d'avantage : l'alerte sert à caler une entrée du plan, pas à la justifier. La plage 15m est retenue
pour une raison de taille seulement : en 1h, elle dépasse souvent tout le rebond. Le message d'alerte le dit.
