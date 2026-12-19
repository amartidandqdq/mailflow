# mailflow — fiche projet et consignes agents

> Dernière mise à jour de la fiche : 2026-12-18

## Fiche projet

- **À quoi ça sert** : fait tourner MailFlow, une messagerie à consulter dans le navigateur, sur la machine m720q. Ce dépôt contient seulement les réglages et la sauvegarde ; le logiciel lui-même vient d'un autre projet.
- **État au 2026-12-18 (digest Postgres)** : `mailflow-postgres` ré-épinglé sur le digest d'index `postgres@sha256:e7642ac3…` (même build Postgres 16.16 du 2026-12-16) dans `compose.override.yaml` et `~/image-backup/container-policy.json`, après sauvegarde `backups/mailflow-auto-20261218-2039.dump` ; l'ancien digest `32d89e53…` n'avait plus de référence locale et faisait échouer `backup-watchdog` et `vulnscan`. Secours pi5max à aligner sur `e7642ac3…`.
- **État au 2026-12-17 (build Postgres)** : nouveau build de `postgres:16-alpine` (`32d89e53…`) en service après sauvegarde `backups/mailflow-pre-postgres-20261217-1745.dump`. Postgres 16.16, trois conteneurs sains et HTTP 200. Le secours pi5max utilise le même digest, avec l’image téléchargée et la pile laissée arrêtée.
- **État au 2026-12-17 (SDK Rustrak)** : `rustrak/` passe à `@sentry/node` 11.28.0. `dataCollection` désactive explicitement les données utiles, les traces et les spans sont refusés. Node 20.19+ (avant 22), 22.12+ (avant 23) ou 23.2+ est requis ; le backend utilise Node 22.24. Les 10 tests Node passent, y compris l’envoi nettoyé avec le vrai SDK.
- **État au 2026-12-17 (essai de bascule)** : vrai essai m720q → secours → m720q fait en 4.7.0, base identique avant et après (13 836 messages, 6 boîtes), MailFlow de retour sur m720q, secours éteint, synchro repartie. Deux leçons notées dans `TEST-BASCULE.md` : `tailscale serve drain svc:mailflow` obligatoire à l'arrêt manuel, et le backend peut dépasser 300 s pour être healthy au retour (le script abandonne à tort). Pas testé : connexion réelle et e-mail de test.
- **État au 2026-12-17 (version 4.7.0)** : MailFlow 4.7.0 en service sur m720q (digests dans `compose.override.yaml`), et chargée sans être démarrée sur le secours. Nouveautés : filtres Sieve, moins de connexions IMAP, plus d'en-tête `X-Mailer`. Une petite migration (0084) appliquée. Vérifié : services healthy, HTTP 200 sur l'adresse tailnet, assistant IA OK. Sauvegarde juste avant : `backups/mailflow-pre-4.7.0-20261217-1026.dump`. Retour arrière : `git revert` du commit puis `docker compose up -d`.
- **État au 2026-12-13 (optimisation RAM)** : plafonds `mem_limit` de `mailflow-backend` et `mailflow-postgres` recalibrés de `2g` à `512m` dans `compose.override.yaml` (pics observés `184 Mio` et `311 Mio`).
- **État au 2026-12-13 (CI plus rapide)** : la CI locale lance en même temps les fichiers de tests, `npm test` et `gitleaks`, et trois attentes artificielles des tests sont raccourcies : environ 1,3 s au lieu de 8 s avant chaque envoi.
- **État au 2026-12-11 (optimisations & surveillance)** : `surveiller-reception.sh` combine ses deux appels `docker inspect` en un seul (et tolère un fichier `.ts` vide ou corrompu) ; `rustrak/rustrak-mailflow.mjs` regroupe les regex de filtrage du bruit et évite les allocations intermédiaires dans `scrubEvent()`.
- **État au 2026-12-12 (secours)** : secours réaligné sur la production (Postgres `a0aa83bb…`), pile créée mais laissée arrêtée. Le nouveau build amont `38fc304a…` contient les mêmes paquets : non appliqué.
- **État au 2026-12-15 (version 4.6.1)** : MailFlow 4.6.1 en service sur m720q (digests dans `compose.override.yaml`), et chargée sans être démarrée sur le secours. Elle corrige trois failles de sécurité (4.6.0) et des bugs mineurs ; deux petites migrations (0082, 0083) appliquées au démarrage. Vérifié : services healthy, HTTP 200 sur l'adresse tailnet, boîtes en synchronisation. Sauvegarde juste avant : `backups/mailflow-pre-4.6.1-20261215-0939.dump`. Retour arrière : `git revert` du commit puis `docker compose up -d` (les migrations ajoutent seulement des colonnes, restaurer le dump si besoin).
- **État au 2026-12-10 (base)** : image `postgres:16-alpine` mise à jour (`sha256:a0aa83bb…`) dans `compose.override.yaml` et `~/image-backup/container-policy.json`, après sauvegarde `backups/mailflow-auto-20261210-1203.dump` ; pile en bonne santé.
- **État au 2026-12-09 (Rustrak `request aborted`)** : `rustrak/rustrak-mailflow.mjs` filtre aussi les requêtes interrompues par le client (`ECONNABORTED`, `request aborted`) en plus des erreurs réseau/IMAP transitoires.
- **État au 2026-12-09 (healthchecks espacés)** : contrôles de santé Docker espacés à `120s` (frontend, backend) et `60s` (postgres) avec `start_interval: 5s` pour alléger la charge continue de Docker sans ralentir le démarrage.
- **État au 2026-12-07 (version 4.5.3)** : MailFlow 4.5.3 en service sur m720q, et chargé sans être démarré sur le secours. Elle corrige le blocage de réception (n°832) d'après les notes du créateur, avec des correctifs de sécurité ; aucune migration de base. Vérifié : services en bonne santé, boîtes reconnectées, assistant IA et suivi Rustrak OK. Sauvegarde juste avant : `backups/mailflow-auto-20261207-2334.dump`. Retour arrière : `git revert` du commit puis `docker compose up -d`.
- **État au 2026-12-07 (base)** : Postgres passé à 16.16 (nouveau build de `postgres:16-alpine`), index reconstruits, backend et frontend en bonne santé. Le secours utilise maintenant exactement la même image (téléchargée et vérifiée, pile laissée arrêtée). Sauvegarde juste avant : `backups/mailflow-auto-20261207-1708.dump`.
- **État au 2026-12-07 (assistant IA)** : l'assistant IA passe maintenant par le pont Vibe du relais (quota Mistral Vibe, phase 2a) : adresse `http://172.17.0.1:18800/vibe/v1`, modèle `zai-glm-5-3-flash`. Vérifié le 07/12 : test de connexion OK, réponse en flux (SSE) OK, `surveiller-ia.sh` OK. Le réglage vit toujours dans la base, pas dans le dépôt.
- **État au 2026-12-04** : CI locale complétée : le hook appelle `ci-local` par son chemin complet (marche aussi sous cron), `gitleaks` vérifie tous les commits pas encore envoyés (avant : le dernier seulement), et la correction automatique vise bien `deploy/m720q`.
- **État au 2026-12-03** : le conteneur Redis, inutilisé par le backend depuis la 4.4, a été retiré de la pile (compose.yaml, override, volume supprimé) et le frontend est passé à la configuration v4.4+ officielle (TLS_MODE, healthcheck 2080, montages caddy) ; le service obsolète `caddy` (profil https) a été supprimé. Backend, frontend et postgres healthy après le redéploiement, HTTP 200 en local et sur l'adresse tailnet, instrumentation Rustrak et assistant IA vérifiés. Nettoyage sécurité fait sur les deux machines : `compose.gsd-005.candidate.yaml`, `backups/ai_config-*.json` (clé en clair), `backups/pre-4.0.5-*/` (vieux `.env`) et tous les `.bak-*` du secours supprimés ; la rétention des dumps ne touche plus que la racine de `backups/` (`-maxdepth 1`). Le blocage de réception outlook.com (n°832) est revenu tout seul le 03/12 au matin ; le ticket reste sans réponse. Restes de Redis supprimés le 03/12 (images sur m720q, images et volume `mailflow_redis_data` sur le secours, suivi `svc-updates`), y compris la ligne `REDIS_PASSWORD` des `.env` des deux machines (retirée à la main par l'utilisateur). Relecture de fin de journée : nettoyage revérifié sur les deux machines (plus aucun résidu, `.env` en 600), image-backup sans Redis et digests alignés sur la pile (dérive vide), compose du secours équivalent (mêmes services, sans Redis), `TEST-BASCULE.md` corrigé (double reconnexion due aux sessions non conservées, plus à Redis), drill de restauration OK sur l'archive du 03/12 (218 contrôles OK ; le moniteur `restore-drill-weekly`, en erreur depuis le 29/11 à cause de l'archive incomplète de ce jour-là, se remettra seul au passage du 06/12), tests OK (37 Python, 10 npm).
- **État au 2026-12-01** : version 4.5.2 (correctifs) en service sur m720q, et chargée sans être démarrée sur le secours. Le blocage de réception (n°832) n'est pas corrigé par cette version.
- **État au 2026-12-01 (assistant IA, réglage remplacé le 2026-12-07)** : à l'époque, l'assistant IA de Mailflow passait par le relais de la machine, adresse `http://172.17.0.1:18800/ocx/v1`, modèle `mistral/deepseek-v4-1-flash-1017`. Ce réglage vit dans la base (réglages d'administration), pas dans un fichier du dépôt. Un contrôle toutes les 15 minutes (`surveiller-ia.sh`, moniteur Rustrak `mailflow-ia`) prévient par Telegram si l'assistant ne répond plus ; deux échecs de suite sont nécessaires. Le 01/12, deux pannes successives ont eu deux causes différentes : un modèle retiré du catalogue (erreur 404) et un jeton remplacé (erreur 401). Le message d'alerte donne le détail.
- **État au 2026-11-30** : moins de messages Telegram : une boîte qui ne reçoit plus est signalée au plus une fois par 24 h, même si elle repart entre-temps.
- **État au 2026-11-29** : la base est sauvegardée chaque nuit, avec verrou, contrôle de place et délai maximal. Elle est copiée toutes les 10 minutes vers le secours. Les scripts de bascule et de retour ont été durcis le 28/11 et testés seulement avec de fausses commandes : aucun vrai essai depuis celui du 01/11. Une alerte Telegram prévient si une boîte ne reçoit plus (contrôle toutes les 15 minutes). Le moniteur Rustrak `mailflow-reception` suit ce contrôle. Les erreurs sont envoyées à Rustrak. Le signalement du blocage a été déposé chez le créateur (n°832).
- **Fichiers clés** :
  - `compose.yaml` : liste des services et réglages de base.
  - `compose.override.yaml` : versions figées et réglages propres à m720q.
  - `backup.sh` : sauvegarde nocturne de la base, avec contrôle.
  - `surveiller-reception.sh` : alerte Telegram quand une boîte ne reçoit plus.
  - `surveiller-ia.sh` : alerte Telegram quand l'assistant IA ne répond plus (contrôle toutes les 15 minutes, moniteur Rustrak `mailflow-ia`).
  - `compose.rustrak.yaml` et `rustrak/` : envoi des erreurs à Rustrak (m720q seulement).
  - `README.md` et `TEST-BASCULE.md` : mode d'emploi détaillé et essai de bascule. Certains passages sont datés ; ex. la copie vers le secours est passée d'une fois par heure à toutes les 10 minutes.
- **CI locale (depuis le 2026-12-03)** : plus de GitHub Actions pour les pushes. `scripts/ci.sh` est la suite de référence : tests unittest (un processus par fichier `tests/test_*.py`), `npm test` de `rustrak/` et `gitleaks` sur les commits envoyés, le tout en parallèle (sans base connue : tous les commits absents des branches distantes).
  - Le hook `.githooks/pre-push` lance `ci-local` et bloque le push si la CI échoue. Après un clone : `ci-local install`.
  - Tester avant de pousser : `ci-local run` (`ci-local run --full` pour tout forcer). Relire un échec : `ci-local log`.
  - `SKIP_CI=1` seulement exceptionnellement, et sur demande explicite de l'utilisateur.
  - Un échec poussé est corrigé seul par `rustrak-autofix/ci_local_fix.py` (cron toutes les 5 min), qui pousse directement sur la branche suivie, ici `deploy/m720q` (jamais sur `main`).
  - Pas de mise à jour automatique des dépendances : `rustrak-autofix/deps_local.py` exclut ce dépôt de déploiement.
  - Ne pas attendre de checks GitHub, ni ouvrir de PR pour faire tourner la CI.
  - Sur GitHub, `main` suit le projet d'origine (`maathimself/mailflow`) : on n'y touche pas. Ses 4 workflows hérités (`ci.yml`, `publish.yml`, `publish-apps.yml`, `sponsors.yml`) restent désactivés.
- **Lancer / tester** : `docker compose up -d` pour lancer ; `docker compose ps` pour l'état. Tests : `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v` (sauvegarde, `surveiller-reception.sh` et `surveiller-ia.sh`) et `cd rustrak && npm test` (Rustrak). Après un nouveau clonage : `cd rustrak && npm ci --omit=dev --ignore-scripts`. Ne pas partager la sortie de `docker compose config` : elle peut contenir des secrets.
- **Liens** : logiciel MailFlow du projet `maathimself/mailflow` (images prêtes à l'emploi). Machine de secours pi5max (alias `pihole`), à ne jamais démarrer en même temps que m720q. Tailscale (accès privé). Projet `rustrak` (suivi des erreurs et des tâches automatiques). Scripts hors dépôt dans le dossier personnel : `mailflow-sync.sh`, `mailflow-failback.sh`, `sync-watchdog.sh`, `backup-to-5max.sh`. `/home/m720q/mailflow` est un raccourci vers ce dossier. Sur GitHub, ce dépôt est une copie **publique** (fork) : rien de secret dedans. Envoyer avec `git push origin HEAD:deploy/m720q`, jamais vers la branche `main` distante ni vers le projet d'origine.
- **En attente** (à revérifier avant d'agir) :
  - Refaire l'essai de bascule avec une connexion réelle et un e-mail de test (le test du 2026-12-17 n'a vérifié que les bases et les services), après avoir allongé l'attente du backend dans `mailflow-failback.sh`.
  - Garder hors de la machine une copie de la clé `ENCRYPTION_KEY`, et décider quoi faire si elle est vide.
  - Tester une vraie restauration de sauvegarde sur m720q et le cas où m720q tombe en panne.
  - Vérifier dans la durée que le blocage de réception (n°832, corrigé en 4.5.3 selon le créateur) ne revient pas ; l'alerte `mailflow-reception` reste en place.

## Règle d'auto-mise-à-jour (obligatoire)

1. Tout agent lit cette fiche avant de travailler dans ce dépôt.
2. Tout agent qui modifie ce dépôt met à jour la fiche dans le même commit : la date en tête, la ligne « État au », et « En attente » si le changement les concerne. Un commit qui laisse la fiche fausse est incomplet.
3. Phrases courtes en français simple : l'utilisateur n'est pas développeur.

## Organisation du code (modular-code-guard)

Garde-fou repris de `anthonystepvoy/modular-code-guard`. Avant une nouvelle fonctionnalité ou un refactor, charger le skill `modular-code-guard` (installé pour tous les agents de la machine).

- Un fichier = une responsabilité. Pas de fichier fourre-tout.
- Avant un changement non trivial, écrire en quelques lignes où ira le code : fichiers à créer, à modifier, risques, commande de vérification.
- Suivre la structure existante du projet avant de créer des dossiers. Vérifier qu'un fichier adapté n'existe pas déjà.
- Routes, pages, écrans et points d'entrée restent minces : ils assemblent des modules.
- Interface dans des composants ; comportement réutilisable (hooks) à part ; appels externes (API, SDK, base de données, auth) dans des services ou `lib` ; fonctions pures dans `utils` ; types partagés dans `types` ; validation dans `schemas`.
- Serveur, client et outils MCP séparés de l'interface.
- Petite correction, configuration ou texte : ne pas restructurer pour autant.

Seuils de taille, indicatifs (un fichier long mais d'un seul sujet peut rester tel quel) :

- 150 lignes : vérifier qu'il n'y a qu'une responsabilité.
- 250 lignes : envisager de découper si les sujets se mélangent.
- 400 lignes : préférer découper, sauf code généré ou table de données.
- 800 lignes et plus : proposer un plan de découpage avant d'ajouter du code. Agent sans interlocuteur (tâche automatique) : faire le changement minimal et le signaler.
- 1500 lignes et plus : fichier à risque, découper par petites étapes.

Refactor sûr :

- Ne pas réécrire un gros fichier de zéro. Extraire une responsabilité à la fois, sans changer le comportement.
- Une étape = un déplacement pur : mettre à jour tous les imports et chemins relatifs, éviter les imports circulaires.
- Lancer `scripts/ci.sh` (ou lint, types, tests, build) après chaque étape.
