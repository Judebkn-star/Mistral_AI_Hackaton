# Sentinelle · Spécifications

Toutes les décisions de l'équipe, issues de l'interview du 5 décembre 2026. Si une décision change, modifiez ce fichier et prévenez l'équipe. Qui fait quoi : [TACHES.md](TACHES.md).

## Contexte et objectif
Hackathon « Ahead of Time » (Mistral × ClickHouse), track 2 : l'agent d'astreinte. Rendu le samedi 5 décembre 2026 à 16h00.

Problème : une panne se découvre trop tard, souvent par les clients. Et chaque minute de panne de paiement fait perdre des ventes.

Objectif de l'équipe : entrer dans le top 3 du jury, et faire un vrai waouh en finale.

## Solution retenue
Sentinelle est une app web d'astreinte. Timestral prévoit chaque service. Quand la réalité sort de la fourchette, des agents enquêtent, débattent et proposent un correctif chiffré. Un humain valide sur son téléphone. Langfuse trace tout.

- Une app, deux vues, dans le même code : le tableau de bord et la salle de contrôle.
- Une page mobile pour le « oui » du juge, ouverte par un QR code.
- LibreChat en bonus : après la démo, le jury y pose ses questions (« Pourquoi ce retour arrière ? »).
- Premier waouh : les agents au travail. L'écran montre le plan de l'Orchestrateur et les messages entre agents. Le plan liste chaque étape et son acteur : l'Orchestrateur (SQL, Timestral, brouillon du correctif), le Critique, le Juge, l'Humain.
- Le SQL, la prévision, la latence et le coût s'ouvrent d'un clic sur chaque agent.
- Nom : Sentinelle. Look clair et chaud, inspiré d'incident.io : fond blanc cassé, une seule couleur d'accent pour les actions, rouge pour les pannes. Un mode sombre reprend les mêmes couleurs. Décision du 5 décembre : elle remplace la « salle de contrôle de nuit ».

## Périmètre
**Inclus :** les 2 vues, la page mobile, la chaîne complète (détection, enquête, débat, décision, « oui » humain, trace), le backtest, l'évaluation notée, le coût par run, le bouton à 3 pannes.

**Si on est en retard :** le waouh passe d'abord. Au jalon de 13h45, si la chaîne ne marche pas de bout en bout, on coupe le Juge et LibreChat. Le backtest peut s'alléger, mais jamais sous la preuve minimum (voir « Critères de succès »).

**Exclu (pour l'instant) :** le mode rejeu. Toute action réelle hors du bac à sable.

## Personnes
- **Équipe (4 à 5) :** Python : agents et Langfuse. SQL : télémétrie, Timestral, backtest. Front : l'app. Design : vidéo et pitch. 5e personne : FastAPI. À 4, la personne Python fait aussi FastAPI. Capitaine : inscription, mentors, jalons et rendu ; ce rôle s'ajoute à un autre.
- **Pendant la démo :** la personne design parle. La personne front pilote l'app. La personne Python répond aux questions.
- **Utilisateurs et clients :**
  - la SRE d'astreinte : elle reçoit l'alerte et valide le correctif ;
  - le chef SRE ou CTO : il paie l'outil et lit le coût par incident ;
  - l'équipe du service touché : elle reçoit le message « qui doit savoir » ;
  - le support client : il prévient les clients pendant la panne.

## Données
- La télémétrie de la track 2 (boutique de démo avec une vraie panne de paiement), rejouée en accéléré comme du direct.
- Nos 3 pannes s'injectent dans ce rejeu.
- Séries : débit, latence p95 et erreurs de chaque service, prévus toutes les 5 minutes.
- ClickHouse stocke tout : les données brutes, chaque prévision (avec son heure et la taille du modèle) et chaque sortie d'agent.
- Les IP, e-mails et identifiants sont masqués avant d'aller au LLM.

## Technique et intégrations
- Front en React. Back en FastAPI (Python). Les messages des agents arrivent en direct.
- Timestral tourne en local sur CPU. Il est appelé depuis SQL.
- Plan B : si l'appel de Timestral en SQL échoue à 12h45, Timestral tourne en Python et écrit ses prévisions dans ClickHouse. On le dit au jury.
- Agents : l'Orchestrateur (Mistral Large 4) fait tout le travail : l'enquête SQL, l'appel à Timestral et la rédaction du correctif. Le Critique (Mistral Small) et le Juge (Mistral Large 4) le contrôlent.
- Langfuse : une trace par enquête, un dataset d'incidents, le score « cause juste », la latence et le coût de chaque run.
- Accès mobile : un tunnel HTTPS (cloudflared) et un QR code. Le Wi-Fi de l'école ne bloque plus le téléphone.
- Les agents rendent un JSON fixe : action, fourchette, preuves, qui prévenir.

## Légal et sécurité
- Les agents lisent ClickHouse avec un utilisateur en lecture seule, avec une limite de temps et de lignes.
- Aucune action sans le « oui » d'un humain. Le retour arrière et les messages partent dans un bac à sable.
- Les données personnelles sont masquées avant d'aller au LLM.
- Les clés API restent dans un fichier `.env`. Elles ne vont jamais dans le dépôt Git, qui part au jury.

## Comportements attendus
1. **Détection.** La télémétrie rejouée sort de la fourchette de Timestral. Le score d'anomalie vient de Timestral.
2. **Enquête générique.** La méthode est la même pour toute panne :
   1. trouver la mesure qui sort de la fourchette : débit, latence ou erreurs ;
   2. trouver le service touché ;
   3. découper par version, région, endpoint et machine ;
   4. chercher un changement juste avant la panne : déploiement, configuration, pic de trafic ;
   5. choisir dans un menu fixe : revenir en arrière, ajouter de la capacité ou ne rien faire. Puis dire qui prévenir.
3. **Débat.** L'Orchestrateur propose une action. Le Critique répond avec des chiffres : le résultat SQL et la fourchette. Le débat dure 2 tours au plus. Il a 3 issues : accord, compromis (une action sous condition, qui redemande le « oui ») ou désaccord.
4. **Juge.** Il ne tourne que si le désaccord reste après 2 tours. Il donne son avis.
5. **Décision.** Une action avec sa fourchette, et qui prévenir. L'humain valide toujours. Sur le téléphone : une ligne et un bouton.
6. **Bouton de démo.** 3 pannes : paiement cassé après le déploiement v2.3, panier qui ralentit, pic de trafic juste après un déploiement. Cette 3e panne a deux causes possibles : elle provoque un vrai débat. Aucune réponse n'est écrite dans le code.
7. **Démo de 5 minutes**, au format du jury : la panne (celle du jury ou la nôtre), le plan de l'Orchestrateur, le SQL et l'appel à Timestral (d'un clic), la décision avec sa fourchette, la trace Langfuse de ce run avec sa latence et son coût. Phrase de fin : « Timestral voit venir. Les agents débattent. L'humain décide. »
8. **Cas limites :**
   - une panne injectée par le jury suit la même méthode générique ;
   - un désaccord qui reste va au Juge, puis à l'humain ;
   - si la démo plante devant le jury, la vidéo prend le relais.

## Alternatives écartées
- Quatre surfaces séparées : trop long en 4h20.
- LibreChat au centre : les agents se voient moins.
- Salle de contrôle seule : le backtest et la trace risquent de manquer.
- Streamlit : le waouh visuel est limité.
- Look « salle de contrôle de nuit » seul (bleu nuit, or) : moins lisible en vidéo. Il survit comme mode sombre.
- Next.js tout-en-un : Timestral tourne en Python, il faudrait un 2e service.
- Débat libre : le coût et la durée sont imprévisibles.
- Simulateur maison : on perdrait la vraie panne de paiement fournie.
- Seulement nos pannes : une panne du jury pourrait nous prendre de court.
- Évaluateur IA : une IA qui juge une IA. Le score « cause juste » se calcule par une règle.
- Mode rejeu : écarté, la vidéo sert de secours.
- Agents séparés (Données, Prévision, Rédacteur) : écartés, tout reste dans l'Orchestrateur.
- Face à Datadog Bits AI SRE, nos arguments sont : « prévoir » (ce qui arrive si on ne fait rien, avec une fourchette) et « une ligne et un bouton ».

## Hypothèses assumées et risques
**Hypothèses déléguées par l'utilisateur (« fais comme tu veux ») :**
- Rejeu à ×60 : 1 seconde = 1 minute. On ajuste si la courbe est illisible en répétition.
- Le débat tient en moins de 30 secondes. Si le test de 13h45 dépasse 30 secondes, il passe à 1 tour.
- Les agents rendent un JSON fixe. On change si le front a besoin d'autre chose.
- Le Juge ne tourne qu'en cas de désaccord. On revoit si le désaccord arrive plus d'une fois sur deux.

**Hypothèses tirées des slides :** track 2. Rendu à 16h00. Le jury teste un holdout. Le jury injecte peut-être sa propre panne (à vérifier, voir « Actions »).

**Risques (pré-mortem) :** la démo plante. La chaîne n'est pas finie à 16h00. La preuve est trop faible.

**Risque assumé :** avec tout le travail dans l'Orchestrateur, on peut perdre des points sur le design multi-agent (25 points).

**Parades :** le jalon de 13h45. Une vidéo enregistrée dès que la chaîne marche. Le plan B Timestral en Python.

## Critères de succès
Les 4 chiffres à annoncer au jury, chacun en une phrase :
1. l'avance sur la panne, contre un seuil fixe ;
2. la cause trouvée : X cas sur Y (score « cause juste ») ;
3. le coût et la durée d'une enquête ;
4. les paiements sauvés, avec leur fourchette (q90).

**Preuve minimum, qui ne tombe jamais :** 1 backtest sur une fenêtre jamais vue, 1 évaluation notée, le coût par run.

Le backtest compare Timestral à 2 baselines (un seuil fixe et la même heure la veille). Il montre l'écart et les ratés.

**Résultat minimum acceptable :** les 4 chiffres sont calculés sur la fenêtre jamais vue, même s'ils sont mauvais, et les ratés sont expliqués.

## Contraintes
- Rendu à 16h00, sans retard possible : dépôt Git, vidéo de démo, lien du projet Langfuse.
- Départ à zéro à 11h35, avec une équipe de 4 à 5.
- Règles du jury : Timestral fait les prévisions, chaque run est tracé dans Langfuse, tout va dans ClickHouse, rien ne touche le monde réel sans humain.

## Lancement et maintenance
- **Lancement :** une équipe qui envoie déjà sa télémétrie en OpenTelemetry vers ClickHouse branche Sentinelle sans toucher à son code.
- **Maintenance :** Langfuse suit le coût de chaque enquête, et un plafond mensuel bloque les dérives. L'équipe plateforme met à jour le menu d'actions et les règles du Critique.

## Calendrier
- 12h30 : inscription de l'équipe.
- 13h00 : lancement du backtest, après le schéma des données.
- 13h45 : la chaîne marche de bout en bout sur 1 panne.
- 14h45 : débat, Juge et page mobile.
- 15h15 : gel des fonctions.
- 15h45 : vidéo de démo.
- 16h00 : rendu.
- 17h00 : démo de 5 minutes. 19h30 : finalistes. 20h00 : finale.

## Actions avant démarrage
| Action | Responsable | Échéance |
|---|---|---|
| Demander à un mentor ClickHouse si le jury injecte une panne | Capitaine | 12h30 |
| Schéma et durée de la télémétrie, avec le resource pack | Personne SQL | 12h45 |
| Appel de Timestral en SQL et vitesse sur CPU, aux office hours | Personne SQL | 12h45 |
| Accès du jury aux traces Langfuse, prix de Mistral Large 4 | Personne Python | 13h00 |

## Prochaines étapes
Le détail par rôle et par heure est dans [TACHES.md](TACHES.md).

1. Inscrire l'équipe avant 12h30.
2. Lancer les 4 actions ci-dessus.
3. Construire la chaîne de bout en bout sur 1 panne pour 13h45.
4. Ajouter le débat, le Juge et la page mobile pour 14h45.
5. Geler à 15h15, enregistrer la vidéo, rendre avant 16h00.
