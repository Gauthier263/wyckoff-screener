# Mémos Wyckoff

Documents de référence (HTML autonomes, cliquables hors-ligne) produits pour le screener.

## Contenu

| Fichier | Sujet | Source |
|---|---|---|
| `memo_theorie.html` | Théorie Wyckoff : fondations (3 lois, opérateur composite, phases A→E), tables événements accu/distrib avec seuils vol×/spread/CLV + OI + CVD + absorption, narratifs, fiches par indice. | Généré par `../screener/theory_table.py` (`build_theory_html`). |
| `memo_comportement_resistance.html` | Comportement du prix à une résistance : 11 cas MECE (6 retournements + 5 franchissements), schéma 3 panneaux, empreinte chiffrée, « qui agit » (retail/composite), contexte de marché + phase + signaux avant-coureurs, exemple réel BTC vérifié + graphe annoté. Arbre de décision + table récap. | Généré par `build_memo_resistance.py`. |
| `memo_tests_co.html` | Les tests du Composite Operator : pourquoi il teste, anatomie d'un test, LPS vs BUEC, les 3 springs, règle Tom Williams, matrice de réaction, fiches auteurs (Wyckoff/Evans/Pruden/Williams). | Statique (édité à la main). |
| `memo_oi.html` / `memo_oi.pdf` | **L'Open Interest : ce qu'il dit, ce qu'il ne dit pas.** Identité comptable (4 transactions, 2 invisibles) puis mesure : masquage du net, absence d'effet directionnel (27 tests), niveau d'OI vs variation face aux liquidations, rôle du prix et du delta, spot vs perp, « OI plat sur un test », classement de décidabilité (plat > baisse > hausse), formulations fautives, protocole en 6 questions, 4 cas réels. | Généré par `build_memo_oi.py` ; mesures par `../research/oi_study.py` (résultats et limites : `../research/oi_limits.md`). |
| `memo_analyse_interactive.md` | **Forme** d'une analyse Wyckoff interactive (page claude.ai) : quand produire la page, prérequis, données, `notes.json` (règles des événements, libellés maison, schémas macro et de phase), plan du texte, publication, rendu et interactions, pièges. Modèle : `examples/notes_btc_15m_reference.json`. Le fond reste dans `CLAUDE.md`, le mémo théorie et `doctrine_nuances.md`. | Édité à la main (conventions validées par Gauthier). |
| `weekend_btc.md` | Étude week-end BTC (2019→2026) : volume et range par jour et par séance, blocs week-end vs semaine, suite des gros week-ends, fiabilité des cassures, Rvol séance, règle d'usage « quand utile uniquement ». | Calculs `screener/session.py` + étude du 16/11/2026. |
| `charts/*.png` | Graphes annotés réels (3 panneaux prix+résistance / volume+moyenne / CVD) pour chaque cas du mémo résistance. `*_embed.png` = versions réduites intégrées en base64 dans le HTML. | Généré par `gen_case_charts.py`. |

## Régénérer

Depuis la racine du repo (dépendances : `requirements.txt`, clé Coinalyze pour l'OI cf. `CLAUDE.md`) :

```bash
# mémo théorie
python -m screener.theory_table memos/memo_theorie.html

# graphes des cas réels (fetch BTC ccxt + CVD/OI) puis mémo résistance
python memos/gen_case_charts.py            # -> memos/charts/*.png (+ *_embed.png)
python memos/build_memo_resistance.py      # -> memos/memo_comportement_resistance.html

# mémo OI (dossier rappel) + sa version PDF
python memos/build_memo_oi.py                  # -> memos/memo_oi.html
node -e "const{chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage();await p.goto('file://'+process.cwd()+'/memos/memo_oi.html',{waitUntil:'load'});await p.pdf({path:'memos/memo_oi.pdf',format:'A4',printBackground:true,margin:{top:'14mm',bottom:'16mm',left:'13mm',right:'13mm'}});await b.close();})()"
python research/oi_study.py                    # rejoue toutes les mesures du mémo
```

Les données réelles des exemples proviennent de `screener.data` (BTC/USDT via le miroir
`data-api.binance.vision`, delta taker pour le CVD, OI via Coinalyze) ; toutes les métriques
citées dans les mémos sont vérifiées sur ces données, jamais inventées.

## Note

`memo_comportement_resistance.html` embarque ses 11 graphes en base64 (fichier ~2,8 Mo, autonome,
aucun lien externe) — il s'ouvre tel quel dans un navigateur.
