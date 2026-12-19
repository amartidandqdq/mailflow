# mailflow — fiche projet et consignes agents

> Dernière mise à jour de la fiche : 2026-12-19

## Fiche projet

- **À quoi ça sert** : fait tourner MailFlow, une messagerie à consulter dans le navigateur, sur la machine m720q. Ce dépôt contient seulement les réglages et la sauvegarde ; le logiciel lui-même vient d'un autre projet.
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
  - Aligner les digests de la pile de secours pi5max sur ceux de m720q (ils ont divergé, ex. postgres `32d89e53…` contre `e7642ac3…`) : recopier le `compose.override.yaml` de m720q sur pi5max et retélécharger les images, pile arrêtée.
  - Refaire l'essai de bascule avec une connexion réelle et un e-mail de test (le test du 2026-12-17 n'a vérifié que les bases et les services), après avoir allongé l'attente du backend dans `mailflow-failback.sh`.
  - Garder hors de la machine une copie de la clé `ENCRYPTION_KEY`, et décider quoi faire si elle est vide.
  - Tester une vraie restauration de sauvegarde sur m720q et le cas où m720q tombe en panne.
  - Vérifier dans la durée que le blocage de réception (n°832, corrigé en 4.5.3 selon le créateur) ne revient pas ; l'alerte `mailflow-reception` reste en place.

## Règle d'auto-mise-à-jour (obligatoire)

1. Tout agent lit cette fiche avant de travailler dans ce dépôt.
2. Tout agent qui modifie ce dépôt met à jour les parties durables de la fiche dans le même commit (« Fichiers clés », « Lancer / tester », « En attente » si le changement les concerne). Pas de ligne datée « État au … » : l'historique reste dans `git log`. Un commit qui laisse la fiche fausse est incomplet.
3. Phrases courtes en français simple : l'utilisateur n'est pas développeur.

## Organisation du code

Suivre le skill global `modular-code-guard` (installé pour tous les agents de la
machine) : un fichier = une responsabilité, seuils de taille et méthode de
refactor sûr y sont définis.
