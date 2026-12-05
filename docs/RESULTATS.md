# Résultats

Fenêtre jamais vue : le dernier jour de l'historique, du 2026-12-04 12:00 au 2026-12-05 11:55. Contexte : les 3 jours d'avant. Modèle : Timestral-209M, CPU, zéro-shot. Scripts : `sql/backtest.py` (backtest, écrit dans `backtest_results`) et `sql/chiffres.py` (chiffres 1 et 4, lecture seule). Les données sont dans [DONNEES.md](DONNEES.md).

## Les 4 chiffres

| # | Chiffre | Valeur |
|---|---|---|
| 1 | Avance sur la panne, contre un seuil fixe | **0 min** sur une panne en échelon : les 3 méthodes détectent à 5 min (11 pannes sur 11). Timestral fait **1** fausse alerte sur le jour sans panne, le seuil fixe **2**, la même heure la veille **6**. |
| 2 | Cause trouvée, score « cause juste » | À remplir par Python (Langfuse). |
| 3 | Coût et durée d'une enquête | À remplir par Python (Langfuse). |
| 4 | Paiements sauvés, avec fourchette | **~3 145** paiements `/charge` sauvés dans l'heure (réel, médiane de 11 pannes). Prévu sans action : q50 2 278, fourchette q10–q90 de 78 à 3 817. |

## Backtest : Timestral contre 2 baselines

Erreur absolue moyenne du q50 (plus bas = mieux), prévision à 1 h, 27 séries, une origine par heure :

| Mesure | Timestral | Même heure la veille | Seuil fixe |
|---|---|---|---|
| rps | **0,43** | 0,60 (−29 %) | 7,57 (−94 %) |
| p95_ms | **2,93** | 4,12 (−29 %) | 9,51 (−69 %) |
| error_rate | **0,0011** | 0,0014 (−21 %) | 0,0012 (−8 %) |

Les pourcentages sont l'écart de Timestral à chaque baseline, calculé sur des valeurs arrondies. Couverture de la bande q10–q90 : 0,80 à 0,82 pour les trois méthodes (cible 0,80). Timestral gagne sur les trois mesures.

Définition des baselines : seuil fixe = moyenne du contexte ± 1,28 écart-type, constante ; même heure la veille = valeur d'il y a 24 h, bande tirée de l'écart jour sur jour.

## Chiffre 1 en détail

Panne `payment_v23`, injectée (`sql/pannes.sql`) à 11 heures de départ différentes. Règle de détection identique pour tous : 2 points de suite hors bande avec un score > 0,5, bande rafraîchie à l'heure de la panne.

| Méthode | Détectée | Délai après T0 | Fausses alertes (27 séries × 24 h sans panne) |
|---|---|---|---|
| Timestral-209M | 11/11 | 5 min | 1 |
| Seuil fixe | 11/11 | 5 min | 2 |
| Même heure la veille | 11/11 | 5 min | 6 |

## Chiffre 4 en détail

À la détection, Timestral prévoit les paiements `/charge` en échec dans l'heure suivante, si on ne fait rien. Médiane sur 11 pannes :

| | Paiements en échec dans l'heure |
|---|---|
| Prévu, q10 | 78 |
| Prévu, q50 | 2 278 |
| Prévu, q90 | 3 817 |
| Réel avec la panne | 3 227 |
| Réel sans panne | 64 |

Sauvés si retour arrière dès la détection : 3 227 − 64 ≈ **3 145**. Le réel est dans la fourchette q10–q90 dans 11 cas sur 11.

## Les ratés, expliqués

- **Pas d'avance sur la panne.** Les 3 pannes du contrat sont des échelons : le taux d'erreur saute d'un coup à T0. Aucune méthode ne peut détecter avant T0, et deux points suffisent à toutes. Un seuil fixe aussi sensible détecte aussi vite. L'avantage de Timestral est le moins de fausses alertes (1 contre 2 et 6), pas la vitesse. Une avance ne se mesurerait que sur une panne qui monte progressivement, que nous n'avons pas testée.
- **Fourchette du chiffre 4 très large.** Le q50 prévu (2 278) est inférieur au réel (3 227), et q10 (78) est presque nul. Le contexte contient seulement 5 à 10 minutes de panne : Timestral ne sait pas encore si elle va durer. De plus, les q10, q50 et q90 sont des sommes de quantiles pas à pas, pas le vrai quantile de la somme. Le réel est dans la fourchette parce qu'elle est large.
- **Retour arrière supposé immédiat.** Le chiffre 4 compte un retour arrière dès la détection. Avec un « oui » humain, chaque tranche de 5 minutes d'attente retire environ 1/12 des paiements sauvés.
- **error_rate : peu d'écart avec le seuil fixe (−8 %).** Le taux d'erreur est presque constant dans cet historique (autour de 0,5 %), donc une moyenne fixe suffit.
- **Données peut-être générées.** L'historique est peut-être la version du mode dev, pas la télémétrie réelle de la track 2 (voir [DONNEES.md](DONNEES.md)). Les chiffres ne valent que pour cet historique, et une seule panne (`payment_v23`) a été injectée : `cart_slow` et `spike_after_deploy` ne sont pas évaluées.
- **Un seul jour de test.** Un jour, une origine par heure : peu de points pour la couverture et les fausses alertes (1, 2 et 6 sur 648 séries-heures).
