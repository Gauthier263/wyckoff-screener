# Un MSS en clôture est-il suivi d'un vrai shift ? Mesure du 25/12/2026

Questions de Gauthier : quand il y a MSS 4h, le niveau est-il repris ? Faut-il attendre deux
clôtures ? La clôture de 1h du matin (0h UTC ; 2h l'été) compte-t-elle plus ? Idem en 1D et en 1h.

Code : `screener/htf/mss_study.py`. Rejouer : `python -m screener.htf.mss_study --cache <dossier>`.

## Protocole

Bougies 1h Binance spot, août 2017 → 25/12/2026 (BTC, ETH ; XRP depuis 2018, SOL depuis 2020) ; 4h et 1D
reconstruits depuis le 1h. **Pivot** = extrême de 3 bougies de chaque côté, connu 3 bougies plus tard.
**MSS** = première clôture au-delà du dernier pivot opposé à la tendance. **Vrai shift** = la cassure
suivante va dans le même sens (BOS) au lieu d'un MSS inverse. **Repris** = une clôture revient de
l'autre côté du niveau. Trades : entrée à la clôture, stop à l'extrême de la jambe, cible 2 R, sans frais.

Témoins : un trait quelconque **à la même distance en ATR**, la même année ; les mêmes bougies
**mélangées** ; des **fausses journées** qui se ferment à une autre heure. Intervalles à 95 %, par mois
rééchantillonnés pour les écarts et les R.

## Résultats BTC (entre parenthèses : trait quelconque ou marché mélangé)

| | 1h (n=2 826) | 4h (n=687) | 1D (n=115) |
|---|---|---|---|
| Vrai shift | 50 % (52) | 50 % (53) | 48 % (53) |
| Repris dès la bougie suivante | 27 % (23) | 22 % (21) | 21 % (23) |
| Repris sous 6 bougies | 59 % (53) | 54 % (52) | 55 % (54) |
| Repris sous 30 bougies | 78 % (76) | 77 % (76) | 77 % (77) |
| Entrée après 1 clôture, 2 R | +0,02 [−0,02 ; +0,07] | +0,01 [−0,07 ; +0,09] | −0,09 [−0,33 ; +0,16] |
| Entrée après 2 clôtures, 2 R | +0,03 [−0,02 ; +0,08] | −0,03 [−0,13 ; +0,07] | −0,05 [−0,32 ; +0,29] |
| Attendre 2 clôtures − 1 | +0,01 [−0,03 ; +0,05] | −0,03 [−0,11 ; +0,05] | +0,04 [−0,10 ; +0,24] |

**Deuxième clôture.** En 4h, vrai shift 53 % si elle tient, 41 % si elle est perdue : +12 pts [+2 ; +22].
Le marché mélangé en donne +6, et les 4 actifs +6 contre +8 : l'écart vient surtout de la distance.

**Clôture du jour** (MSS 4h, entrée si la clôture de 0h UTC tient, moins la même règle aux autres heures) :
2 R −0,04 [−0,10 ; +0,03], vrai shift −1 pt [−3 ; +1]. Pour un MSS 1h : −0,03 R [−0,07 ; +0,02]. Un MSS
4h dont la bougie clôt à 0h UTC : vrai shift −2 pts [−13 ; +8]. Bougies 1D fermées à chacune des
24 heures : vrai shift de 42 à 51 %, 48 % à 0h UTC. MSS 1h et clôture 4h : 0,00 R [−0,03 ; +0,04].

**Week-end** (bougie de MSS dans le samedi ou le dimanche UTC), MSS 4h : vrai shift 40 % contre 53 % en
semaine (−14 pts [−23 ; −6]) ; repris sous 6 bougies 64 % contre 52 %. Sur les 4 actifs : −9 pts
[−14 ; −4] ; même sens pour les 4 actifs et pour des pivots de 2, 3 et 5 bougies. En 1h, l'écart est
faible (−2 pts, non concluant).

## Verdict

1. Un MSS mécanique en clôture n'annonce pas de shift : une fois sur deux, comme au hasard, dans les trois TF.
2. La 2e clôture réduit les reprises, mais pas plus que la distance parcourue ; aucun gain en R.
3. La clôture de 0h UTC n'a pas d'avantage mesurable sur une autre.
4. Seule exception : le **MSS 4h du week-end**, nettement moins fiable. Le gain en R d'un filtre n'est pas
   établi (−0,19 R [−0,42 ; +0,04] sur BTC).

## Ce que cela corrige

`structure_rules.md` §3 : l'acceptance n'avait pas de témoin de distance. Avec lui, bornes de range 4h,
2 clôtures : au-delà 30 bougies plus tard 83 % sur BTC, contre 80 % pour un trait à même distance (+3 pts
[−2 ; +8]) ; 4 actifs : 82 % contre 81 %. Le taux est élevé parce que le prix est déjà à ~3 ATR de la borne.

## Limites

- MSS **mécanique** : ni volume, ni OI, ni lieu, ni phase Wyckoff. La lecture complète n'est pas testée.
- 1D : 115 cas sur BTC ; un effet de moins de ~10 points y passerait inaperçu.
- Les 4 actifs sont très corrélés : ce ne sont pas quatre preuves indépendantes.
- Pas de correction pour tests multiples (volume, taille de cassure, structure 1D aussi regardés : rien de
  concluant sur BTC). Le week-end était une hypothèse posée d'avance (liquidité mince), et il est stable.
- En 1h, le niveau est repris un peu plus que le trait quelconque (+5 pts), probablement parce que la
  volatilité monte autour d'un MSS ; aucun gain exploitable en face.
