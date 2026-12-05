# Tâches · Sentinelle

Plan du samedi 5 décembre 2026. Rendu à **16h00**, sans retard possible.

- **Suivi en direct :** chaque rôle a son issue, assignée à son responsable. Cochez dans l'issue.
- **Décisions :** [SPECS.md](SPECS.md). Si une décision change, modifiez SPECS.md et prévenez l'équipe.
- Les tâches **preuve minimum** ne tombent jamais, même en retard.
- Les tâches **bonus** tombent les premières.

## Équipe

| Rôle | Qui | Fait quoi | Issue |
|---|---|---|---|
| Capitaine | @aekzer | Inscription, mentors, jalons, rendu | [#1](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/1) |
| SQL | @nataliamedranosow | Télémétrie, Timestral, backtest | [#2](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/2) |
| Python | @Judebkn-star | Agents et Langfuse | [#3](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/3) |
| Front | @Judebkn-star | App React, 2 vues et page mobile | [#4](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/4) |
| FastAPI | @aekzer | Back, rejeu, temps réel, « oui » mobile | [#5](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/5) |
| Design | @Assokev | Pitch, vidéo, README du jury | [#6](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/6) |

- Équipe de 4. @aekzer a Capitaine et FastAPI. @Judebkn-star a Front et Python.
- Pendant la démo : @Assokev parle. @Judebkn-star pilote l'app, puis répond aux questions.

## Jalons

| Heure | Jalon | Si c'est raté |
|---|---|---|
| 12h30 | Équipe inscrite. | — |
| 12h45 | Schéma de la télémétrie connu. Timestral testé en SQL. | Plan B : Timestral en Python, qui écrit dans ClickHouse. On le dit au jury. |
| 13h00 | Backtest lancé. Accès du jury à Langfuse vérifié. | — |
| 13h45 | **La chaîne marche de bout en bout sur 1 panne.** | On coupe le Juge et LibreChat. Le backtest s'allège, jamais sous la preuve minimum. |
| 14h45 | Débat, Juge et page mobile. | Débat à 1 tour s'il dépasse 30 secondes. |
| 15h15 | **Gel des fonctions.** | Plus aucune nouvelle fonction. |
| 15h45 | Vidéo de démo finie. Règles du jury cochées. | La vidéo de secours part. |
| 16h00 | **Rendu** : dépôt, vidéo, lien Langfuse. | Aucun retard possible. |
| 17h00 | Démo de 5 minutes. | Si la démo plante, la vidéo prend le relais. |
| 19h30 | Annonce des finalistes. Finale à 20h00. | — |

## Ce que le jury note (100 points)

« Evidence beats polish » : les preuves comptent plus que le vernis.

| Points | Critère | Chez nous |
|---|---|---|
| 25 | Qualité de la prévision et de la prescription | Backtest contre 2 baselines. Les 4 chiffres. |
| 25 | Design multi-agent : des agents qui s'arrêtent et demandent avant un risque | Orchestrateur, Critique, Juge. Le « oui » humain. |
| 20 | Observabilité et évaluation : au moins 1 évaluation notée, le coût par run | Langfuse : 1 trace par enquête, dataset, score « cause juste », coût. |
| 15 | ClickHouse à l'échelle : beaucoup de séries, prévisions stockées | Tous les services, toutes les 5 minutes. Chaque prévision stockée. |
| 15 | Décision et impact : l'incertitude à côté de l'action | La décision avec sa fourchette. Les paiements sauvés (q90). |

## Tâches par rôle

### Capitaine : inscription, mentors, jalons, rendu

Qui : @aekzer. Issue : [#1](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/1). Va avec le rôle FastAPI.

- [ ] `12h30` Inscrire l'équipe.
- [ ] `12h30` Demander à un mentor ClickHouse si le jury injecte sa propre panne, et sous quelle forme. Écrire la réponse dans `docs/SPECS.md`, section « Hypothèses ».
- [ ] `12h45` Vérifier que chacun a son compte ClickHouse Cloud (clickhou.se/mistral-hack-2026, 400 $ de crédits par personne) et sa clé Mistral.
- [ ] `12h45` Vérifier que chacun garde ses clés dans `.env`, jamais dans Git. Modèle : `.env.example`.
- [ ] `13h45` Contrôler le jalon : la chaîne marche de bout en bout sur 1 panne. Sinon, annoncer la coupe du Juge et de LibreChat.
- [ ] `14h45` Contrôler le jalon : débat, Juge et page mobile.
- [ ] `15h00` Trouver où et comment on rend : formulaire, Discord ou Luma.
- [ ] `15h15` Annoncer le gel des fonctions.
- [ ] `15h45` Cocher les règles du jury (plus bas). Vérifier qu'aucune clé n'est dans le dépôt.
- [ ] `15h50` Rendre : lien du dépôt, vidéo, lien du projet Langfuse. Ne pas attendre 16h00.

### SQL : télémétrie, Timestral, backtest

Qui : @nataliamedranosow. Issue : [#2](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/2).

Cases cochées quand le fichier existe et que le script a tourné (chargement de la télémétrie, backtest et chiffres relancés). Test de Timestral depuis SQL : `sql/timestral_udf.py` lancé, prévision de 3 pas en 3,4 s sur CPU (chargement du modèle compris, via chDB). Restent décochées : la prévision toutes les 5 minutes et les 3 pannes en SQL, dont le code existe mais n'a pas été exécuté.

- [x] `12h30` Lancer le téléchargement de Timestral (poids de 837 Mo) : github.com/mistralai/timestral.
- [x] `12h45` Récupérer le resource pack sur le Discord Mistral. Charger la télémétrie de la track 2 dans ClickHouse.
- [x] `12h45` Écrire le schéma et la durée de la télémétrie dans `docs/DONNEES.md`.
- [x] `12h45` Tester l'appel de Timestral depuis SQL. Mesurer sa vitesse sur CPU (office hours). S'il échoue : plan B, Timestral en Python qui écrit dans ClickHouse.
- [x] `13h00` Créer la table des prévisions : série, heure de la prévision, horizon, fourchette (q10, q50, q90), taille du modèle.
- [ ] `13h00` Prévoir le débit, la latence p95 et les erreurs de chaque service, toutes les 5 minutes.
- [x] `13h00` Lancer le backtest sur une fenêtre jamais vue : Timestral contre 2 baselines (seuil fixe, même heure la veille). **(preuve minimum)**
- [x] `13h45` Écrire la requête de détection : elle donne un score d'anomalie quand la valeur réelle sort de la fourchette.
- [x] `13h45` Créer l'utilisateur ClickHouse en lecture seule des agents, avec une limite de temps et de lignes.
- [ ] `13h45` Écrire en SQL les 3 pannes à injecter : paiement cassé après le déploiement v2.3, panier qui ralentit, pic de trafic juste après un déploiement.
- [x] `14h45` Calculer le chiffre 1 : l'avance sur la panne, contre le seuil fixe.
- [x] `14h45` Calculer le chiffre 4 : les paiements sauvés, avec leur fourchette (q90).
- [x] `15h15` Écrire les résultats dans `docs/RESULTATS.md` : les 4 chiffres, l'écart avec les 2 baselines, les ratés expliqués. **(preuve minimum)**

### Python : agents et Langfuse

Qui : @Judebkn-star. Issue : [#3](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/3). Va avec le rôle Front.

- [ ] `13h00` Créer le projet Langfuse. Vérifier que le jury peut lire les traces.
- [ ] `13h00` Noter le prix de Mistral Large 4 et de Mistral Small, pour le coût par run.
- [ ] `13h45` Orchestrateur (Mistral Large 4) : les 5 étapes de l'enquête générique, avec 2 outils : SQL en lecture seule et Timestral.
- [ ] `13h45` Sortie de l'Orchestrateur en JSON fixe : action, fourchette, preuves, qui prévenir.
- [ ] `13h45` Masquer les IP, les e-mails et les identifiants avant le LLM.
- [ ] `13h45` Une trace Langfuse par enquête, avec la latence et le coût de chaque appel. **(preuve minimum)**
- [ ] `14h45` Critique (Mistral Small) : il répond avec le résultat SQL et la fourchette. 2 tours au plus. 3 résultats possibles : accord, compromis, désaccord.
- [ ] `14h45` Mesurer la durée du débat. Au-dessus de 30 secondes : passer à 1 tour.
- [ ] `14h45` Juge (Mistral Large 4) : il tourne seulement si le désaccord reste après 2 tours.
- [ ] `14h45` Écrire chaque sortie d'agent dans ClickHouse.
- [ ] `14h45` Dataset d'incidents dans Langfuse et score « cause juste » calculé par règle : chiffre 2 (X cas sur Y). **(preuve minimum)**
- [ ] `15h15` Sortir le chiffre 3 : le coût et la durée d'une enquête. **(preuve minimum)**
- [ ] `15h15` LibreChat branché sur les agents, pour les questions du jury. Seulement si le jalon de 14h45 est tenu. **(bonus)**

### Front : app React, 2 vues et page mobile

Qui : @Judebkn-star. Issue : [#4](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/4). Va avec le rôle Python.

- [ ] `13h00` Créer l'app React avec 2 vues : le tableau de bord et la salle de contrôle.
- [ ] `13h00` Poser le look clair inspiré d'incident.io (accent unique, rouge pour les pannes), avec un mode sombre.
- [ ] `13h45` Salle de contrôle : la courbe en direct, dans la fourchette de Timestral.
- [ ] `13h45` Salle de contrôle : le plan de l'Orchestrateur (chaque étape et son acteur) et les messages des agents en direct.
- [ ] `13h45` Le bouton de démo à 3 pannes.
- [ ] `14h45` Un clic sur un agent ouvre son SQL, sa prévision, sa latence et son coût.
- [ ] `14h45` La page mobile : une ligne et un bouton « oui ».
- [ ] `15h15` Le tableau de bord : le backtest (Timestral contre 2 baselines), les 4 chiffres, le lien vers la trace Langfuse.
- [ ] `16h30` Répéter la démo : tu pilotes l'app.

### FastAPI : back, rejeu, temps réel, « oui » mobile

Qui : @aekzer. Issue : [#5](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/5). Va avec le rôle Capitaine.

- [ ] `13h00` Créer le back FastAPI. Il lit les clés dans `.env`.
- [ ] `13h45` Rejouer la télémétrie dans ClickHouse comme du direct, à ×60 (1 seconde = 1 minute).
- [ ] `13h45` Endpoint qui injecte une des 3 pannes. Le bouton de démo l'appelle.
- [ ] `13h45` Envoyer les messages des agents au front en direct (WebSocket ou SSE).
- [ ] `14h45` Endpoint du « oui » humain. L'action part dans le bac à sable, jamais dans le monde réel.
- [ ] `14h45` Tunnel HTTPS (cloudflared) et QR code vers la page mobile.
- [ ] `15h15` Lancer toute l'app en une commande. L'écrire dans le README.

### Design : pitch, vidéo, README du jury

Qui : @Assokev. Issue : [#6](https://github.com/Judebkn-star/Mistral_AI_Hackaton/issues/6).

- [ ] `13h45` Écrire le pitch de 5 minutes, au format du jury : la panne, le plan de l'Orchestrateur, le SQL et l'appel à Timestral, la décision avec sa fourchette, la trace Langfuse avec latence et coût.
- [ ] `13h45` Finir sur la phrase : « Timestral voit venir. Les agents débattent. L'humain décide. »
- [ ] `13h45` Préparer la réponse à « Et Datadog Bits AI SRE ? » : « prévoir » (ce qui arrive si on ne fait rien, avec une fourchette) et « une ligne et un bouton ».
- [ ] `dès 13h45` Enregistrer une vidéo de secours dès que la chaîne marche.
- [ ] `15h15` README pour le jury : ce qui est nouveau, l'architecture, comment lancer, les 4 chiffres, le lien Langfuse.
- [ ] `15h45` Vidéo de démo finale, courte.
- [ ] `16h30` Répéter la démo à 3 : Design parle, Front pilote, Python répond.

## Règles du jury : à cocher avant 15h45

- [ ] Les prévisions viennent de Timestral. Les autres modèles servent seulement de baseline.
- [ ] Chaque run d'agent est tracé dans Langfuse.
- [ ] 1 backtest sur une fenêtre jamais vue. Le jury teste aussi un holdout.
- [ ] ClickHouse stocke chaque prévision (avec son heure et la taille du modèle) et chaque sortie d'agent.
- [ ] Au moins 1 évaluation notée, et le coût par run.
- [ ] Rien ne touche le monde réel sans le « oui » d'un humain.
- [ ] Le README dit ce qui est nouveau.
- [ ] Aucune clé API dans le dépôt.

## Rendu avant 16h00

- [ ] Lien du dépôt Git.
- [ ] Vidéo de démo courte.
- [ ] Lien du projet Langfuse.
