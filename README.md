# MailFlow — stack Docker Compose (hôte m720q)

## Maintenance — chemin simple

- Configuration : `compose.yaml` + surcharge locale `compose.override.yaml`, en YAML lisible (avec commentaires).
- Sauvegarde : le script nocturne `backup.sh`, pas de nouveau service. Il sauvegarde la base Postgres, pas la configuration. Un sommaire valide ne prouve pas une restauration.
- Avant mise à jour : vérifier une sauvegarde et identifier le point de retour. Les anciens `.bak-*` et `compose.gsd-005.candidate.yaml` ont été supprimés (m720q et secours, 2026-12-03).
- Contrôles : `docker compose config --quiet`, `docker compose ps`, `tail -n 5 backups/backup.log`. Ne pas partager la configuration complète : elle peut contenir des secrets.

Dépôt de configuration de la stack MailFlow. Il ne contient que la configuration écrite à la main. Les données, les sauvegardes, les secrets et les fichiers `.bak-*` restent locaux et sont ignorés par git.

État documenté au 2026-12-03, à partir des fichiers du dépôt, des scripts installés (`backup.sh`, `mailflow-sync.sh`, `mailflow-failback.sh`, `sync-watchdog.sh`, `surveiller-reception.sh`), de la crontab de l'utilisateur m720q (`crontab -l`), de l'état des conteneurs, réseaux et volumes Docker des deux machines, de `tailscale serve status` sur m720q et des scripts du secours (`pihole:~/mailflow/mailflow-failover.sh`, `pihole:~/standby/arbitre.sh`). Tout ce qui n'a pas été contrôlé est marqué « non vérifié ».

## Fichiers suivis par git

- `compose.yaml` : définition des services, valeurs par défaut des variables.
- `compose.override.yaml` : surcharge fusionnée automatiquement par `docker compose`. Fixe les images par digest, `TLS_MODE=off`, les limites mémoire et l'URL tailnet ; la rotation des journaux et `no-new-privileges`, communs aux trois services, sont écrits une seule fois (`x-durcissement`). En YAML lisible, avec commentaires.
- `compose.rustrak.yaml` et `rustrak/` : surcouche Rustrak (erreurs du backend), m720q seulement (voir « Rustrak »).
- `backup.sh` : sauvegarde de la base (voir « Sauvegardes »).
- `surveiller-reception.sh` : détecte les boîtes qui ne reçoivent plus et alerte (voir « Une boîte ne reçoit plus »).
- `surveiller-ia.sh` : détecte un assistant IA muet et alerte (voir « L'assistant IA ne répond plus »).
- `.gitignore`.

Ignorés (présents localement) : `.env`, `backups/`. Le dossier `certs/` (vide actuellement) est ignoré par `.gitignore` (règle `certs/`). Les anciens fichiers `.bak-*`, `.env.bak-*` et `compose.gsd-005.candidate.yaml` ont été supprimés (m720q et secours, 2026-12-03).

## Services

| Service | Conteneur | Image | Ports publiés | Volume | Remarques |
|---|---|---|---|---|---|
| frontend | `mailflow-frontend` | `ghcr.io/maathimself/mailflow-frontend` (digest) | `127.0.0.1:${APP_PORT:-18443}` → 443 (tcp + udp) ; `127.0.0.1:${APP_HTTP_PORT:-18081}` → 80 | `./certs` → `/etc/mailflow/certs` ; `caddy_data` → `/data` ; `caddy_config` → `/config` | Configuration v4.4+ : le frontend est lui-même Caddy. `TLS_MODE=off` (override) : seul le port 80 sert HTTP, derrière le proxy qui termine le TLS. Healthcheck sur `http://127.0.0.1:2080/healthz`. |
| backend | `mailflow-backend` | `ghcr.io/maathimself/mailflow-backend` (digest) | aucun | aucun | Port interne 3000. Healthcheck `/api/health`. Démarre après postgres (healthy). `stop_grace_period` 30 s. |
| postgres | `mailflow-postgres` | `postgres` (digest) | aucun | `postgres_data` → `/var/lib/postgresql/data` | Le tag d'origine `postgres:16-alpine` est remplacé par le digest dans l'override. Version exacte : Postgres 16.16 (build contrôlé le 2026-12-17). |

Réseau : bridge `mailflow_mailflow` (préfixé par le nom du projet). Volumes réels : `mailflow_postgres_data`, `mailflow_caddy_data`, `mailflow_caddy_config`. Redis a été retiré de la pile le 2026-12-03 (inutilisé par le backend depuis la 4.4, volume `mailflow_redis_data` supprimé).

## Lancement

Depuis le dossier du projet :

    docker compose up -d

`compose.override.yaml` est lu automatiquement. Sans ce fichier, les images reviennent à `${MAILFLOW_VERSION:-latest}` et `TLS_MODE`/`NGINX_TLS` valent leur valeur vide par défaut. Le comportement dans ce cas : non vérifié.

`compose.yaml` vient du fichier amont `docker-compose.ghcr.yml`, adapté ; son en-tête renvoie à ce README (l'ancienne procédure d'installation amont par `curl` a été retirée le 2026-11-29).

Chemin : `/home/m720q/mailflow` est un lien symbolique vers `/home/m720q/projects/mailflow`. Le cron appelle les scripts par le premier chemin ; `backup.sh` et `surveiller-reception.sh` trouvent leurs fichiers à côté d'eux-mêmes (lien résolu), sans dépendre de ce raccourci.

## Accès et réseau

- Accès prévu : tailnet Tailscale. `APP_URL` et `FRONTEND_URL` valent l'adresse du Service (`compose.override.yaml` ; au 2026-10-31 : backend recréé, sessions Redis conservées à l'époque).
- Depuis le 2026-10-31, le Service Tailscale `svc:mailflow` (`https://mailflow.taild49e80.ts.net`, VIP 100.105.105.253) est annoncé par m720q (même cible `http://127.0.0.1:18081`). C'est l'adresse officielle depuis le 2026-10-31 (re-vérifié le 2026-11-28). Voir « Redondance ».
- Mapping côté hôte : `tailscale serve --bg --https=10000 http://127.0.0.1:18081`, posé par le garde-fou `mailflow-failback.sh guard` au démarrage. Confirmé par `tailscale serve status` le 2026-11-28.
- `TLS_MODE=off` (override) : le frontend (Caddy depuis la 4.4) ne sert que le port 80 en HTTP, derrière un proxy qui termine le TLS. Comportement réel du cookie de session : non vérifié (code du backend absent du dépôt).
- `TRUST_PROXY_HOPS` : vide par défaut dans `compose.yaml`. Nombre de sauts requis : non vérifié.
- `MS_REDIRECT_URI` et `GOOGLE_REDIRECT_URI` : valeurs non documentées ici. Valeurs effectives et origine (`.env`) : non vérifié, `.env` n'a pas été lu.

## Variables d'environnement (noms uniquement)

Le fichier `.env` est à la racine, ignoré par git. Son contenu n'est pas documenté ici. Il n'y a pas de `.env.example` dans le dépôt.

- Sans valeur par défaut dans `compose.yaml` : `SESSION_SECRET`, `DB_PASSWORD`.
- Valeur par défaut vide : `APP_URL`, `ENCRYPTION_KEY` (voir ci-dessous), `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`, `IMAP_MAX_PERSISTENT_PER_HOST`, `TRUST_PROXY_HOPS`, `MS_BUILTIN_APP`, `MS_CLIENT_ID`, `MS_CLIENT_SECRET`, `MS_TENANT_ID`, `MS_REDIRECT_URI`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `TLS_MODE`, `NGINX_TLS`.
- Valeur par défaut non vide : `MAILFLOW_VERSION` (`latest`), `APP_PORT` (`18443`), `APP_HTTP_PORT` (`18081`), `DB_HOST` (`postgres`), `DB_PORT` (`5432`), `DB_NAME` (`mailflow`), `DB_USER` (`mailflow`).
- `ENCRYPTION_KEY` : d'après l'audit du 2026-11-02, cette clé n'existe que dans `.env` (valeur non lue pour cette mise à jour). Elle n'est ni dans `compose.yaml` (défaut vide), ni dans le dépôt git, ni dans les dumps `pg_dump`. Elle voyage donc seulement avec les copies de `.env` (pile de secours pi5max ; la copie locale `backups/pre-4.0.5-*/.env` a été supprimée le 2026-12-03). Perdre `.env` = perdre la clé : en garder une copie hors de la machine, et ne pas la régénérer. Ce que la clé protège exactement et ce qui se passe si elle est vide ou différente : non vérifié (le code du backend n'est pas dans ce dépôt).

## Images et versions

- Les images backend, frontend et postgres sont figées par digest dans `compose.override.yaml`. La clé `image` de l'override remplace celle de `compose.yaml`. `MAILFLOW_VERSION` n'a donc aucun effet sur backend et frontend.
- Depuis le 2026-12-17, backend et frontend sont en v4.7.0 (digests dans `compose.override.yaml`) : filtres Sieve côté serveur, bien moins de connexions IMAP, plus d'en-tête `X-Mailer` (réglable par `SMTP_X_MAILER`), correctifs divers ; une petite migration (0084). Sauvegarde avant mise à jour : `backups/mailflow-pre-4.7.0-20261217-1026.dump` ; retour arrière : `git revert` du commit puis `docker compose up -d`. Pile de secours pi5max : mêmes digests, images téléchargées, pile non démarrée.
- Depuis le 2026-12-18, Postgres est épinglé sur le digest d'index `e7642ac3…` de `postgres:16-alpine` (même build 16.16 du 2026-12-16 ; l'ancien digest `32d89e53…` avait perdu sa référence locale). Sauvegarde avant mise à jour : `backups/mailflow-auto-20261218-2039.dump` ; retour arrière : `git revert` du commit puis `docker compose up -d`. Le secours pi5max est resté sur `32d89e53…`, à aligner sur `e7642ac3…`.
- Du 2026-12-17 au 2026-12-18, Postgres utilisait le build `32d89e53…` de `postgres:16-alpine` (toujours 16.16). Sauvegarde avant mise à jour : `backups/mailflow-pre-postgres-20261217-1745.dump`.
- Du 2026-12-15 au 2026-12-17, backend et frontend étaient en v4.6.1 : trois correctifs de sécurité (4.6.0) et correctifs divers, deux petites migrations (0082, 0083). Sauvegarde avant mise à jour : `backups/mailflow-pre-4.6.1-20261215-0939.dump` ; retour arrière : `git revert` du commit puis `docker compose up -d`. Pile de secours pi5max : mêmes digests, images téléchargées, pile non démarrée.
- Depuis le 2026-12-07 et jusqu'au 2026-12-15, backend et frontend étaient en v4.5.3 (digests dans `compose.override.yaml`). Correctifs (dont n°832) et sécurité, sans migration de base (au démarrage : « schema up to date »). Sauvegarde avant mise à jour : `backups/mailflow-auto-20261207-2334.dump` (7 dumps automatiques gardés) ; retour arrière : `git revert` du commit de mise à jour puis `docker compose up -d`. Contrôlé : label d'image 4.5.3, backend et frontend healthy, HTTP 200 en local et sur l'adresse tailnet.
- Pile de secours pi5max : backend et frontend passés en 4.5.3 le 2026-12-07 (mêmes digests que m720q, images téléchargées), **sans essai de démarrage depuis le passage en 4.5.x**.
- Historique : v4.1.2 depuis le 2026-11-02 (v4.1.1 avant), migration de base au démarrage (notes de version amont).

## Sauvegardes

- Script : `backup.sh`. Lancé chaque jour à 03:30 par la crontab de l'utilisateur m720q (via `cron-wrap` et le contrôle Rustrak `mailflow-backup`). Journal : `backups/backup.log`, qui reçoit la sortie standard et d'erreur de la ligne de crontab (`2>&1`) et une ligne horodatée `OK …` ou `ECHEC …` par exécution. Dernière écriture : 2026-11-28 03:30 (date du fichier ; contenu non lu) : le passage réel tourne.
- Destination : `backups/` à côté du script, soit ce dossier (`$HOME/mailflow/backups` par le raccourci).
- Méthode : `docker exec mailflow-postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc'` (format custom), chaque `docker exec` sous `timeout` (900 s par défaut). Le fichier est écrit en `.dump.tmp`, vérifié, puis renommé en `mailflow-auto-AAAAMMJJ-HHMM.dump`. `umask 077` : fichiers en 600. Verrou `flock` : une seconde exécution simultanée échoue visiblement. Espace disque vérifié avant le dump : au moins deux fois la taille du dernier dump (plancher 100 Mo).
- Rétention : les 7 plus récents dumps **automatiques** au premier niveau de `backups/` : `mailflow-auto-*.dump` (plus aucun dump à l'ancien nom `mailflow-AAAAMMJJ-0330.dump` depuis fin novembre 2026). Les dumps manuels (`mailflow-AAAAMMJJ-HHMM.dump`, `failback-*`, `pre-failback-*`) ne sont ni comptés ni supprimés par `backup.sh` ; un cron séparé (`mailflow-dumps-retention`, 04:15) supprime les dumps non automatiques de plus de 30 jours **à la racine de `backups/` seulement** (`-maxdepth 1` ajouté le 2026-12-03) : les sous-dossiers ne sont jamais touchés.
- Vérification du dump : taille non nulle, puis `docker exec -i mailflow-postgres pg_restore --list < "$TMP"` avec au moins une entrée `TABLE DATA`. Un seul chemin utilise les outils du conteneur : aucune dépendance Postgres sur l'hôte, aucune copie ni fichier temporaire dans le conteneur. En cas d'échec : dump `.tmp` retiré, ligne `ECHEC`, code de sortie 1, pas de rotation.
- Tests hors production : `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`. Faux Docker, HOME temporaire ; succès, permissions 600, rétention de sept dumps automatiques, conservation des manuels et quatre échecs simulés validés. Syntaxe `sh -n` valide.
- Vérification réelle en lecture seule : le dump existant `mailflow-20261102-1159.dump` est accepté par `pg_restore --list` via stdin dans le conteneur (34 entrées `TABLE DATA`). Cela ne prouve pas une restauration.
- Restauration : le format `-Fc` se restaure avec `pg_restore` dans une base recréée (`dropdb --force --if-exists` puis `createdb`, puis `pg_restore --no-owner --exit-on-error --single-transaction`), comme à l'étape 4/8 de `mailflow-failback.sh` (voir TEST-BASCULE.md). Restauration complète d'un dump nocturne : non testée.
- Autres lignes crontab (lues avec `crontab -l` le 2026-11-28) : `backup-to-5max.sh` à 03:45 (archive ce dossier vers pi5max, `/mnt/ssd/m720q-backups`), `backup-watchdog.sh` à 08:00 (alerte si une sauvegarde manque ou est périmée), `mailflow-sync.sh` toutes les 10 minutes et `mailflow-failback.sh guard` au démarrage (voir « Redondance »), `mailflow-dumps-retention` à 04:15 (dumps manuels de plus de 30 jours), `restore-drill-weekly.sh` le dimanche à 04:30.
- Dumps hors horaire observés : `mailflow-20261027-2137`, `mailflow-20261028-1414`, `mailflow-20261030-2036`, `mailflow-20261102-1159` (ce dernier est la sauvegarde avant mise à jour 4.1.2). Lancement manuel, non vérifié pour les autres.

## Redondance sur pi5max (ajouté le 2026-10-31)

Principe : actif/passif. m720q sert MailFlow ; pi5max (Orange Pi 5 Max, DietPi, aarch64, alias SSH `pihole`, nœud Tailscale `pihole`, 100.114.54.27) garde une copie prête, **arrêtée**. Ne jamais faire tourner les deux piles en même temps (clients IMAP en double sur les mêmes boîtes).

- **Adresse** : Service Tailscale `svc:mailflow` (TCP 443, HTTPS automatique), défini via l'API le 2026-10-31 (client OAuth temporaire supprimé le jour même, accès vérifié révoqué : HTTP 401). m720q et pi5max portent l'étiquette `tag:mailflow-host` (nécessaire pour héberger un Service ; elles ne sont plus rattachées au compte utilisateur, retirer l'étiquette demande une ré-authentification). Règle d'accès : `autoApprovers.services` pour cette étiquette et un grant `* → svc:mailflow` port 443. L'ancienne règle (tout autorisé) est sauvegardée dans `~/tailscale-admin/acl-2026*.hujson`. Si deux hôtes annoncent le service, le trafic est réparti entre eux : un seul doit l'annoncer.
- **Données** : `~/mailflow-sync.sh` (m720q, cron toutes les 10 minutes, journal `~/mailflow-sync.log`) envoie un `pg_dump -Fc` vers `pihole:~/mailflow/backups-hourly/` (120 gardés, soit ~20 h de profondeur, 600). Validation avant envoi : `pg_restore --list` dans le conteneur, refus d'un dump de moins de 50 % du précédent, purge des `.tmp`. Se coupe tout seul si le marqueur `.standby-active` est posé (bascule en cours) ou si la pile de secours est active sur pi5max : un dump de la base m720q gelée ne doit jamais devenir le « latest » là-bas. Distinct de `backup.sh` (nocturne, 7 gardés). Perte maximale : environ 10 minutes de réglages et de cache MailFlow (les mails restent sur les serveurs IMAP). Redis a été retiré de la pile (inutilisé par le backend depuis la 4.4) ; une reconnexion des comptes reste à prévoir après la bascule et après le retour.
- **Pile de secours** : `~/mailflow` sur pi5max, restauré depuis l'archive nocturne. `compose.yaml` adapté : copie de celui de m720q (tous deux sans service Redis depuis le 2026-12-03). `compose.override.yaml` : digests backend, frontend et postgres de la pile de secours (build Postgres `32d89e53…`, vérifié le 2026-12-17) — ils ont divergé de ceux de m720q (postgres `e7642ac3…`) : à réaligner lors du prochain déploiement (voir AGENTS.md « En attente ») ; images téléchargées et pile laissée arrêtée. `APP_URL`/`FRONTEND_URL` = adresse du Service.
- **Bascule** (pi5max) : `~/mailflow/mailflow-failover.sh up [options] | down | status`. Quatre refus possibles avant toute destruction : l'**arbitre** (`pihole:~/standby/arbitre.sh`, demande à zero-sentinel — Gatus — s'il voit encore la machine m720q par ping LAN, SSH ou tailnet ; REFUS tant qu'elle est joignable, REFUS aussi si la sentinelle est injoignable : pi5max est peut-être lui-même isolé), la pile de secours déjà active ici (`--force-standby` pour réinitialiser), la **sonde HTTP** (code 2xx-4xx sur `https://m720q…:10000/`, par l'IP tailnet 100.66.86.108 car pi5max ne résout pas les noms MagicDNS), et le **dump** (absent, vieux de plus de 26 h ou illisible ; `--force-dump-age`). Options : `--force-arbitre`, `--force-sonde`, `--force-dump-age`, `--force-standby` ; `--force` = `--force-arbitre` seulement (les autres gardes restent actives). Puis : export de sécurité du volume Postgres existant (`backups-hourly/pre-up-*.dump`, 3 gardés) avant `down -v`, restauration du dernier dump dans une base neuve, `up -d`, annonce `svc:mailflow`, préchauffage du certificat.
- **Retour** (m720q) : `~/mailflow-failback.sh back` enchaîne 8 étapes : 1/8 arrêt de MailFlow sur m720q ; 2/8 arrêt de l'écriture sur pi5max (frontend/backend) et export de sa base (validé : plus de 1 Mo et `pg_restore --list`) ; 3/8 sauvegarde de sécurité `backups/pre-failback-*.dump` ; 4/8 remise à zéro de la base m720q (`dropdb --force --if-exists` puis `createdb`) et restauration (`pg_restore --no-owner --exit-on-error --single-transaction`) ; 5/8 redémarrage backend (300 s) puis frontend (180 s) avec healthchecks ; 6/8 retrait de l'annonce svc:mailflow sur pi5max ; 7/8 annonce par m720q et retrait du marqueur `.standby-active` (la synchro repart) ; 8/8 arrêt complet de la pile de secours (`mailflow-failover.sh down`). `~/mailflow-failback.sh guard` (cron `@reboot`) coupe l'annonce svc:mailflow locale sans condition au boot (la config tailscaled survit au reboot), puis surveille 15 min : si pi5max sert MailFlow, arrête la pile m720q et pose le marqueur `.standby-active` (suspend la synchro) ; ré-annonce le primaire seulement après confirmation SSH du secours arrêté. Un chevauchement d'environ une minute est possible au redémarrage (Docker relance les conteneurs avant le garde-fou).
- **Alerte** : bloc ajouté dans `/root/surveillance.sh` de pi5max (cron toutes les 15 min, notification téléphone via ntfy quand la liste des problèmes change) : deux essais HTTPS sur `m720q…:10000` espacés de 20 s. Indépendant de m720q. Côté m720q : `sync-watchdog.sh` (cron horaire à :40 ; primaire hermes, repli `telegram-alert.sh`) alerte si le dernier OK de la synchro mailflow date de plus de 3 h (déduplication 6 h) ; `surveiller-reception.sh` (cron toutes les 15 min, slug Rustrak `mailflow-reception`, journal `~/surveiller-reception.log`, alerte via `telegram-alert.sh`) détecte les boîtes qui ne reçoivent plus (voir « Une boîte ne reçoit plus »).
- **Vérifié le 2026-10-31** : accès à l'adresse du Service confirmé par l'utilisateur (fonctionne très bien) ; restauration d'un vrai dump dans `postgres:16-alpine` sur pi5max (34 tables, comme m720q) ; Service joignable depuis le nuc (HTTP 200) ; refus de `up` tant que m720q répond ; envoi horaire des dumps ; alerte simulée sur mauvaise IP.
- **Bascule en conditions réelles** : artefacts de bascule présents du 2026-11-01 (`backups/failback-20261101-0940.dump` et `backups/pre-failback-20261101-0940.dump`, créés à 09:40), résultat non documenté (aucun journal ni compte rendu dans le dépôt ; ces fichiers prouvent qu'un `back` a démarré, pas qu'il a abouti). Comportement du Service quand m720q tombe vraiment : non testé.
- **Au 2026-12-07** : secours en 4.5.3 (mêmes digests backend/frontend que m720q), pile arrêtée, rien d'annoncé (`tailscale serve status` : aucune config), aucun conteneur mailflow. Essai de démarrage depuis la mise à jour : pas fait.
- **Limite connue** : pi5max n'utilise pas MagicDNS (`CorpDNS` désactivé) et n'atteint pas le Service depuis lui-même (test par nom et par VIP en échec le 2026-10-31).

## Une boîte ne reçoit plus (ajouté le 2026-11-28)

Symptôme : plus aucun message n'arrive dans une boîte, alors que le conteneur backend est healthy. Cause connue : sessions IMAP mortes dans le pool du backend (incident du 25 au 28/11/2026) ; les journaux tournent en boucle sur « Reconcile: could not open <compte>/<dossier>: Connection not available ». La 4.5.3 (installée le 2026-12-07) corrige cette cause d'après le créateur (n°832) ; la détection reste en place.

Action : `docker restart mailflow-backend` (quelques secondes de coupure, pas de perte de données).

Vérification : les nouveaux messages arrivent dans la boîte ; plus d'erreur « Reconcile: could not open » dans `docker logs --since 2h mailflow-backend` ; le message « retour à la normale » arrive dans les 2 h.

Détection automatique : `surveiller-reception.sh` (dans le dépôt, cron toutes les 15 min, slug Rustrak `mailflow-reception`, journal `~/surveiller-reception.log`) compte ces erreurs par domaine et alerte via `telegram-alert.sh` : 10 erreurs sur 2 h, étalées sur au moins 45 min = échec persistant ; au plus une alerte par compte et par 24 h, même après un retour à la normale (depuis le 2026-11-30) ; retour à la normale annoncé une fois, après une fenêtre entière sans erreur. Se coupe tout seul pendant une bascule (marqueur `.standby-active`). Pas de redémarrage automatique : le message dit quoi faire. Tests hors production : `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v` (faux Docker, même suite que la sauvegarde).

## L'assistant IA ne répond plus (ajouté le 2026-12-01)

Symptôme : dans Mailflow, la rédaction assistée et le résumé de message échouent (« AI request failed »), alors que le reste de la messagerie fonctionne. Le test de connexion des réglages d'administration affiche l'erreur complète.

Deux causes vues le 01/12/2026, reconnaissables au code de l'erreur :

- **404 « The requested model is not available from the provider »** : le modèle réglé n'existe plus dans le catalogue du fournisseur. Choisir un modèle présent dans la liste (voir plus bas).
- **401 « mux_unauthorized »** : la clé (jeton) a changé et n'est plus connue du relais. Remettre la clé attendue par le relais (client `mailflow` de `~/kb-router/secrets/client-tokens.json`, qui ne garde qu'une empreinte et non la valeur).

Réglage actuel, dans l'administration (stocké en base, pas dans un fichier de ce dépôt) : adresse `http://172.17.0.1:18800/vibe/v1`, modèle `mistral-5-0-flash` (depuis le 17/12/2026 ; `zai-glm-5-3-flash` avant). Depuis le 07/12/2026, l'assistant passe par le pont Vibe du relais (quota Mistral Vibe). Avant, il passait par `/ocx/v1` (OpenCodex) avec le modèle `mistral/deepseek-v4-1-flash-1017`. La clé (`apiKey`, chiffrée en base) n'a pas changé. Ne pas ajouter `/chat/completions` à l'adresse : Mailflow le fait lui-même.

Lister les modèles réellement servis : `curl -s http://127.0.0.1:10120/v1/models` (pont Vibe). Tester un modèle depuis le conteneur, comme le fait l'interface : `docker exec mailflow-backend node --input-type=module -e 'const s=await import("/app/src/services/aiProvider.js"); await s.testAiProvider()'` — cette fonction relit la configuration en base, elle ne prend aucun argument. Tester aussi le flux en continu (SSE) : `docker exec mailflow-backend node --input-type=module -e 'const s=await import("/app/src/services/aiProvider.js"); let t=""; for await (const d of s.streamChat([{ role: "user", content: "Dis bonjour en 3 mots" }])) t+=d; console.log(t)'`.

Détection automatique : `surveiller-ia.sh` (dans le dépôt, cron toutes les 15 min, slug Rustrak `mailflow-ia`, journal `~/surveiller-ia.log`) appelle ce même test et alerte via `telegram-alert.sh` : deux échecs consécutifs = panne confirmée, une alerte au plus par 24 h, retour à la normale annoncé une fois. Il se coupe pendant une bascule (marqueur `.standby-active`) et ne modifie rien. Tests hors production : `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`.

## Points connus (état au 2026-10-30, mis à jour le 2026-12-03 là où indiqué)

- Pas de dump `mailflow-20261030-0330.dump` (présents : `20261029-0330` et `20261030-2036`). Cause : non vérifiée.
- Les sauvegardes sont dans le dossier du projet, ignoré par git (`backups/` dans `.gitignore`). Une copie hors de ce dossier est faite vers pi5max par `backup-to-5max.sh` (03:45, voir « Redondance »).
- Les dumps contiennent des données de messagerie (commentaire de `backup.sh`).
- Résolu le 2026-12-03 : `backups/pre-4.0.5-20261025-211311/` (vieux `.env` et composes) et `backups/ai_config-20261028-182903.json` (clé d'API en clair) supprimés, sur m720q comme sur le secours.

## Points ouverts (décisions hors de ce dépôt)

- Pas de `.env.example`.
- Valeur de `TRUST_PROXY_HOPS` à confirmer.
- Échec de `ENCRYPTION_KEY` vide : à décider (échec immédiat ou comportement actuel).
- Cause de l'absence du dump du 2026-10-30 03:30 à identifier.
- Redondance : test réel de bascule et de retour à refaire avec la procédure à jour (le retour du 2026-11-01 est resté sans compte rendu) ; essai de démarrage du secours en 4.5.3 à faire ; alerte « nuc (secours DNS) ne repond plus » préexistante dans la surveillance de pi5max.

## Non vérifié

- Contenu de `.env` (les `.env.bak-*` ont été supprimés).
- Contenu de `backup-to-5max.sh`, `backup-watchdog.sh` et `pihole/backup.sh`.
- Comportement du backend (code absent du dépôt) : cookie de session, `TRUST_PROXY_HOPS`, sessions sans Redis, `ENCRYPTION_KEY` vide.
- Restaurabilité complète des dumps (le sommaire `pg_restore --list` ne prouve pas une restauration).

### Mise à jour 2026-10-31 (après les tests sur Kanban-AO et OpenTodo)
- `mailflow-failover.sh` (pi5max) utilise maintenant `sudo -n tailscale serve` (sans cela, l'annonce échouait : dietpi n'est pas opérateur), attend le certificat HTTPS de l'adresse avant de rendre la main, et son contrôle « m720q répond ? » regarde le code HTTP (< 500). Sauvegarde : `mailflow-failover.sh.bak-20261031b` (toujours présent sur pi5max). Le bloc d'alerte de `/root/surveillance.sh` utilise la même règle.
- `up` et `back` de MailFlow en réel : voir « Bascule en conditions réelles » ci-dessus, résultat non documenté (même méthode que celle validée sur Kanban-AO et OpenTodo, voir `~/RESTORE-RUNBOOK.md`).

## Correctifs bascule du 2026-11-01 (audit + tests de restaurabilité)

- mailflow-failover.sh (pi5max) : verrou flock ; refuse un dump absent, > 26 h ou illisible
  (pg_restore --list via conteneur jetable) AVANT toute destruction ; re-vérifie m720q juste avant
  up -d ; export de sécurité du volume Postgres existant (backups-hourly/pre-up-*.dump, 3 gardés)
  avant down -v ; pg_restore --exit-on-error --single-transaction ; timeouts sur les boucles.
- mailflow-failback.sh (m720q) : guard coupe l'annonce svc:mailflow sans condition au boot puis
  surveille 15 min (échec SSH ≠ standby absent) ; pose le marqueur .standby-active qui suspend
  mailflow-sync.sh ; back valide le dump pi5max avant de couper, recrée la base (dropdb/createdb)
  au lieu de --clean, retire l'annonce pi5max AVANT de ré-annoncer m720q, messages d'échec
  explicites (trap ERR) avec instructions de reprise.
- mailflow-sync.sh : skip si marqueur présent ou pile de secours active sur pi5max ; verrou flock ;
  ConnectTimeout ; validation pg_restore --list ; refuse un dump < 50 % du précédent ; purge des .tmp.
- Sauvegardes des versions précédentes faites ce jour-là : sur pi5max
  (`mailflow-failover.sh.bak-20261101`, toujours présent) ; celles de m720q ont été supprimées depuis.
- Vérifié : up refuse quand m720q répond (HTTP 200) ; syntaxe bash validée sur les trois scripts.
- Reste : documenter le résultat de la bascule/retour du 2026-11-01 (artefacts présents, voir TEST-BASCULE.md pour la procédure).

## Rustrak : erreurs du backend (ajouté le 2026-11-25, m720q seulement)

- **Principe** : aucun fork du code tiers. `compose.rustrak.yaml` ajoute au service `backend` `NODE_OPTIONS=--import /opt/rustrak/instrument.mjs`, monte `./rustrak` en lecture seule sur `/opt/rustrak` et rattache le conteneur au réseau externe dédié `rustrak-mailflow` (créé par `~/projects/rustrak/scripts/networks.sh` ; seul le conteneur rustrak y est aussi branché ; DSN inchangé : `rustrak:8080`). Activation par `COMPOSE_FILE=compose.yaml:compose.override.yaml:compose.rustrak.yaml` dans `.env` ; le DSN est `RUSTRAK_DSN_MAILFLOW` dans `.env` (non versionné, 600, copié depuis `~/projects/rustrak/secrets/dsn.env`). Sauvegarde du `.env` précédent faite ce jour-là, depuis supprimée.
- **Ce qui part vers Rustrak (projet 13)** : erreurs seulement (traces et spans refusés, `dataCollection` sans données utiles, aucune intégration par défaut, pas d'OpenTelemetry, pas de breadcrumbs) : exceptions non attrapées, et les deux `console.error` du backend « Unhandled route error: » (gestionnaire d'erreurs Express) et « Unhandled promise rejection: ». Erreurs IMAP/DNS bruyantes ignorées (`ENOTFOUND`, `EAI_AGAIN`, `ECONNRESET`, `ETIMEDOUT`, « Connection not available », etc.). `beforeSend` retire requête, en-têtes, cookies, breadcrumbs, extra, user, variables, contexte source ; message libre remplacé par `[redacted]` ; adresses mail, jetons et paramètres d'URL masqués dans la valeur des exceptions.
- **SDK** : `@sentry/node` 11.28.0 épinglé (`rustrak/package.json` + `package-lock.json`), avec Node 20.19+ (avant 22), 22.12+ (avant 23) ou 23.2+ ; le backend utilise Node 22.24. `rustrak/node_modules/` n'est pas versionné : après un clone, `cd rustrak && npm ci --omit=dev --ignore-scripts`. Sans `node_modules` ou sans DSN, `instrument.mjs` ne fait rien et le backend démarre normalement (vérifié dans l'image).
- **Tests** : `cd rustrak && npm test` (node:test, dont un test de bout en bout avec le vrai SDK et un transport factice).
- **pi5max** : rien n'est propagé automatiquement (`mailflow-sync.sh` n'envoie que des dumps, `backup-to-5max.sh` archive dans `/mnt/ssd/m720q-backups`, le dépôt de pi5max n'a pas de remote). **Ne pas recopier** sur pi5max les lignes `COMPOSE_FILE` et `RUSTRAK_DSN_MAILFLOW` du `.env` : le réseau `rustrak-mailflow` n'y existe pas (vérifié le 2026-11-28 : seuls bridge/host/none) et `mailflow-failover.sh up` échouerait. Copier `compose.yaml`/`compose.override.yaml` reste sans risque (la surcouche est dans un fichier séparé).
- **Retour arrière** : retirer les 3 lignes Rustrak de `.env`, puis `docker compose up -d --no-deps backend` ; `git revert` du commit pour les fichiers. Dump pris avant la recréation : `backups/mailflow-pre-rustrak-20261125-1354.dump`.
- **Réception** : `surveiller-reception.sh` (dans le dépôt, cron toutes les 15 min, slug Rustrak `mailflow-reception`, journal `~/surveiller-reception.log`) — voir « Une boîte ne reçoit plus ».

## CI locale

Les vérifications tournent sur la machine, pas sur GitHub Actions : `scripts/ci.sh` lance en parallèle les tests unittest (un processus par fichier), `npm test` de `rustrak/` et `gitleaks` sur les commits poussés. Il est appelé par `ci-local` et par le hook `.githooks/pre-push`, qui bloque le push si la CI échoue. Après un clone : `ci-local install`. Tester avant de pousser : `ci-local run` (`--full` pour tout forcer) ; relire un échec : `ci-local log`. Un échec poussé est corrigé seul par `rustrak-autofix/ci_local_fix.py` (cron 5 min), qui pousse directement sur la branche suivie `deploy/m720q`. La `main` de GitHub suit le projet d'origine ; ses 4 workflows hérités restent désactivés. Détails et consignes : `AGENTS.md`.
