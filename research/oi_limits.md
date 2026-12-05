# Limites d'interprétation de l'Open Interest — résultats

Étude du 05/12/2026. Script rejouable : `python research/oi_study.py`.
Mémo de lecture (le livrable) : `memos/memo_oi.html` / `memos/memo_oi.pdf`.

**Échantillon** — BTC/USDT perp, 2 008 barres H1, 12/09/2026 18:00 → 05/12/2026 08:00
(heure de Paris). OI de 90 653 à 124 223 BTC, prix de 43 370 à 87 167. Prix : Binance spot
(miroir `data-api.binance.vision`). OI coin, delta perp, liquidations, funding, ratio L/S :
Binance perp via Coinalyze. Delta spot : klines Binance col 9. Décomposition fine : série
d'OI 5 min, 166 barres H1 complètes seulement (28/11 → 05/12).

**Méthode** — écarts exprimés **par rapport à la dérive de la période** (−0,10 % / 4 h,
−0,30 % / 12 h, −0,54 % / 24 h) ; IC 95 % par **bootstrap par blocs** (blocs de 2× l'horizon,
72 h pour les quintiles), obligatoire parce que les fenêtres futures se chevauchent et que les
barres sont autocorrélées.

---

## 1 · Le net ne montre presque rien du brut (identité, puis mesure)

| Mesure | Valeur |
|---|---|
| Σ\|ΔOI\| ÷ volume perp échangé | **4,11 %** (624 699 BTC contre 15 211 635) |
| Barres H1 à OI net plat (\|ΔOI\| ≤ 0,10 %) | 30,7 % |
| Part du volume perp porté par ces barres | 18,5 % |
| Barres à volume ≥ 1,5× **et** OI plat | 2,59 % (n = 52) |
| \|ΔOI\| par barre H1 : q25 / médiane / q75 | 0,079 % / 0,182 % / 0,398 % |

Décomposition d'une barre H1 en segments de 5 min (n = 166) :

- \|net\| ÷ brut interne : **45,2 %** en médiane ;
- **99 %** des barres à OI net en hausse contiennent ≥ 1 segment en baisse (médiane 4/12) ;
- **100 %** des barres à OI net en baisse contiennent ≥ 1 segment en hausse (médiane 5/12) ;
- exemple 03/12 01:00 : net **+13 BTC** pour **590 BTC** de mouvement brut
  (segments : −29 +45 +27 +16 −94 −56 −8 +19 −49 +44 −52 +150).

**Conclusion** — un ΔOI de barre n'est pas « le flux de la barre » mais le solde de flux
opposés largement neutralisés. Le masquage est la norme, pas l'exception.

### Seuil « plat » par timeframe (1ᵉʳ tercile de \|ΔOI\|)

| TF | plat ≤ | médiane | engagement franc ≥ |
|---|---|---|---|
| 15 m | 0,049 % | 0,083 % | 0,142 % |
| 30 m | 0,072 % | 0,130 % | 0,218 % |
| 1 h | 0,113 % | 0,189 % | 0,323 % |
| 2 h | 0,166 % | 0,278 % | 0,445 % |
| 4 h | 0,300 % | 0,493 % | 0,756 % |

Un seuil fixe entre TF inverse la lecture : 0,10 % est plat en H1, franc en 15 m.

## 2 · Aucun état de l'OI ne prédit la direction

27 tests (états × horizons 4 h / 12 h / 24 h). **Quatre** cellules ont un IC 95 % qui exclut
zéro, toutes de justesse et sans cohérence d'un horizon à l'autre :

| État | Horizon | Écart à la dérive | IC 95 % |
|---|---|---|---|
| OI en hausse | 4 h | +0,059 % | [+0,004 ; +0,099] |
| OI en baisse | 4 h | −0,059 % | [−0,100 ; −0,004] |
| OI plat | 24 h | +0,221 % | [+0,022 ; +0,386] |
| prix en hausse & OI en hausse | 24 h | +0,186 % | [+0,002 ; +0,406] |

Avec 27 tests à 5 %, ~1,4 faux positif est attendu. Ordre de grandeur : +0,06 % contre un
écart-type horaire de 0,54 %, soit un neuvième du bruit d'une barre — et sous les frais.
Les 23 autres cellules sont nulles (dont tous les croisements prix × OI à 12 h, et l'intensité
top 10 % des hausses comme des baisses).

**Conclusion** — pas d'effet directionnel exploitable dans l'état de l'OI. Résultat négatif,
donc utile : il ferme une porte.

## 3 · Le NIVEAU d'OI, pas sa variation

| | Liquidations 24 h | Amplitude 24 h | Direction 24 h |
|---|---|---|---|
| Niveau d'OI, quintile haut | 1 882 BTC | 5,67 % | −1,80 % |
| Niveau d'OI, quintile bas | 548 BTC | 3,21 % | −0,06 % |
| ρ de rang avec le niveau | **+0,205** | **+0,207** | −0,121 |
| Variation 24 h, quintile haut | 1 492 BTC | 4,61 % | −1,43 % |
| Variation 24 h, quintile bas | 833 BTC | 3,61 % | −1,18 % |
| ρ de rang avec la variation | +0,043 | +0,076 | +0,053 |

Significativité (bootstrap par blocs de 72 h, quintile haut contre toutes) :

- **amplitude : significatif** — +2,05 points, IC 95 % [+0,21 ; +2,65]. Seul effet de toute
  l'étude à passer le seuil. **Mais instable** : nul sur la 1ʳᵉ moitié (2,66 % contre 2,60 %),
  fort sur la 2ᵉ (6,71 % contre 4,55 %) → porté par un régime.
- **liquidations : non significatif** — IC 95 % [−109 ; +1 238] BTC. Signe identique sur les
  deux moitiés (526 contre 327, puis 2 358 contre 905) et mécanisme comptable (plus de contrats
  ouverts = plus de collatéral appelable) → indication solide, loi non démontrée.
- **direction : non significatif, et à jeter** — l'écart apparent (−1,80 % contre −0,06 %) tient
  au régime : sur 84 jours de dérive baissière l'OI a culminé près des sommets locaux.

**Conclusion** — l'OI ne dit pas où ça va, il dit combien ça peut faire mal ; et c'est le stock
(niveau) qui le dit, pas le flux (variation).

## 4 · Le delta attribue, il ne prédit pas

Corrélations au rendement des 4 h / 12 h / 24 h suivantes (n ≈ 1 920) :

- delta spot : +0,010 / +0,013 / +0,030
- delta perp : +0,053 / +0,015 / +0,025
- corrélation delta spot ↔ delta perp : **+0,536**

Hausses de prix, continuation à 12 h selon qui mène (écart à la dérive) : spot mené −0,01 %
(n = 110), perp mené +0,10 % (n = 126), perp mené + OI en baisse +0,08 % (n = 84), perp mené +
OI en hausse +0,18 % (n = 72). **Aucune séparation**, IC largement recouvrants.

> **Conflit avec la doctrine, à signaler.** `CLAUDE.md` pose « hausse menée par le **spot**
> (vrais acheteurs) = plus durable ; hausse menée par le **perp** avec OI↓ = squeeze, qui
> s'épuise ». Cette étude **ne confirme pas** l'avantage de durée sur 84 jours en H1 : les deux
> ne se séparent pas. Le mécanisme (une position spot n'est pas liquidable, donc elle ne se
> rétracte pas pour une raison mécanique) reste valable comme **qualification** ; l'avantage
> prédictif, lui, n'est pas mesuré. La règle de doctrine est conservée mais rétrogradée de
> « signal de durée » à « qualité de l'engagement ».

## 5 · Décidabilité : quel état d'OI se conclut le plus sûrement ?

| État | Part des barres | Côté agresseur identifiable | Flush forcé caractérisé | Volume bas | Rotation masquée |
|---|---|---|---|---|---|
| OI en hausse (> +0,10 %) | 34,6 % | 22 % | 24 % | 43 % | 24 % |
| OI en baisse (< −0,10 %) | 34,7 % | 23 % | 26 % | 46 % | 23 % |
| OI plat (\|Δ\| ≤ 0,10 %) | 30,7 % | 8 % | 9 % | **68 %** | **8 %** |

- **OI en hausse** : longs agressifs 10 %, shorts agressifs 12 %, **indécidable 75 %**.
- **OI en baisse** : forcé (liq. top 20 %) 26 %, volontaire (liq. < médiane) 41 % → ~2/3
  tranchés avec une seule tierce.
- **OI plat** : 68 % de vrai calme, 8 % de rotation masquée → erreur rare **et** détectable
  avec une seule donnée (le volume).

**Classement du plus sûr au plus trompeur : plat → baisse → hausse.** L'inverse de l'ordre dans
lequel on a envie de les commenter. L'OI plat conclut négativement (rien à attribuer) ; l'OI en
baisse laisse une seule binaire ; l'OI en hausse exige une attribution qui échoue 3 fois sur 4.

## 6 · « OI plat sur un test »

Barres à volume sec (≤ 0,8×) dont l'extrême touche le plus-bas / plus-haut des 20 barres
précédentes :

| Borne | État OI | n | fwd 12 h médian | part > 0 | liq. sur la barre | vol. perp |
|---|---|---|---|---|---|---|
| Support | plat | 26 | −0,443 % | 42,3 % | 8,0 BTC | ×0,62 |
| Support | hausse | 34 | −0,218 % | 47,1 % | 26,3 BTC | ×0,68 |
| Support | baisse | 13 | −0,584 % | 30,8 % | 21,4 BTC | ×0,72 |
| Résistance | plat | 38 | +0,109 % | 57,9 % | 4,5 BTC | ×0,62 |
| Résistance | hausse | 28 | −0,042 % | 50,0 % | 3,9 BTC | ×0,66 |
| Résistance | baisse | 35 | +0,083 % | 62,9 % | 9,2 BTC | ×0,60 |

- **Cohérence interne vérifiée** : les tests à OI plat ont bien le volume perp le plus bas
  (×0,62 des deux côtés) et les liquidations les plus faibles.
- **Avantage directionnel non démontré** : signes contradictoires entre support et résistance,
  effectifs de 13 à 38 barres.

**Conclusion** — « OI plat sur un test » est un critère de **qualification** de l'étiquette
(il sert à refuser le mot « test »), pas une prévision.

---

## Limites

- **Un seul régime** : 84 jours de dérive baissière, OI de 90 k à 124 k BTC. Tout résultat
  dépendant du régime (effet directionnel apparent du niveau d'OI) ne se généralise pas.
- **Un seul actif, une seule TF** pour les tests directionnels (BTC, H1).
- **Un seul lieu** : OI Binance, pas l'OI agrégé toutes venues — un déplacement d'OI entre
  plateformes apparaît ici comme une variation.
- Le ratio long/short compte des **comptes**, pas des montants ; le delta spot ne couvre que
  ~20 % du volume BTC.
- Décomposition 5 min sur **166 barres** seulement (profondeur de la série limitée).
- **« Non significatif » ≠ « prouvé nul »** : absence de preuve d'effet. Conséquence pratique
  identique (ne pas s'appuyer dessus), mais la nuance compte si l'échantillon s'allonge.

## Ce qui ne dépend d'aucune de ces limites

Les §1 (identité comptable) du mémo et les lignes « certain / faux » de son tableau §3 sont des
conséquences de la **définition** de l'OI : un contrat a un long et un short, ΔOI est un net,
deux transactions sur quatre sont invisibles. Vrai sur tout actif, toute période, tout régime.

## Pistes non traitées

- Rejouer sur un régime haussier et sur un second actif (ETH) pour trancher l'effet du niveau
  d'OI sur l'amplitude, instable ici entre les deux moitiés.
- OI agrégé multi-venues au lieu du seul Binance (séparer déplacement inter-plateformes et
  variation réelle).
- Delta spot multi-plateformes (notre proxy ne voit que ~20 % du volume).
