# mailflow — fiche projet et consignes agents

> Dernière mise à jour de la fiche : 2026-12-07

## Fiche projet

- **À quoi ça sert** : fait tourner MailFlow, une messagerie à consulter dans le navigateur, sur la machine m720q. Ce dépôt contient seulement les réglages et la sauvegarde ; le logiciel lui-même vient d'un autre projet.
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
- **CI locale (depuis le 2026-12-03)** : plus de GitHub Actions pour les pushes. `scripts/ci.sh` est la suite de référence : tests unittest, `npm test` de `rustrak/`, puis `gitleaks` sur les commits envoyés (sans base connue : tous les commits absents des branches distantes).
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
  - Faire un vrai essai de bascule vers le secours en 4.5.2, puis le retour (voir `TEST-BASCULE.md`).
  - Garder hors de la machine une copie de la clé `ENCRYPTION_KEY`, et décider quoi faire si elle est vide.
  - Tester une vraie restauration de sauvegarde sur m720q et le cas où m720q tombe en panne.
  - Suivre la réponse du créateur au signalement n°832 (boîtes qui ne reçoivent plus) ; revenu à la normale seul le 03/12, cause racine toujours pas corrigée amont.

## Règle d'auto-mise-à-jour (obligatoire)

1. Tout agent lit cette fiche avant de travailler dans ce dépôt.
2. Tout agent qui modifie ce dépôt met à jour la fiche dans le même commit : la date en tête, la ligne « État au », et « En attente » si le changement les concerne. Un commit qui laisse la fiche fausse est incomplet.
3. Phrases courtes en français simple : l'utilisateur n'est pas développeur.
