# mailflow — fiche projet et consignes agents

> Dernière mise à jour de la fiche : 2026-11-27

## Fiche projet

- **À quoi ça sert** : fait tourner MailFlow, une messagerie à consulter dans le navigateur, sur la machine m720q. Ce dépôt contient seulement les réglages et la sauvegarde ; le logiciel lui-même vient d'un autre projet.
- **État au 2026-11-27** : version 4.5.1 en service, ses 4 éléments sont en bonne santé. La base est sauvegardée chaque nuit (dernière réussie le 27/11) et copiée toutes les 10 minutes vers la machine de secours. Les erreurs sont envoyées à Rustrak. La bascule vers le secours a été essayée le 01/11 : le retour a dû être terminé à la main, puis corrigé. La version installée sur le secours est à préciser.
- **Fichiers clés** :
  - `compose.yaml` : liste des services et réglages de base.
  - `compose.override.yaml` : versions figées et réglages propres à m720q.
  - `backup.sh` : sauvegarde nocturne de la base, avec contrôle.
  - `compose.rustrak.yaml` et `rustrak/` : envoi des erreurs à Rustrak (m720q seulement).
  - `README.md` et `TEST-BASCULE.md` : mode d'emploi détaillé et essai de bascule. Certains passages sont datés ; ex. la copie vers le secours est passée d'une fois par heure à toutes les 10 minutes.
- **Lancer / tester** : `docker compose up -d` pour lancer ; `docker compose ps` pour l'état. Tests : `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v` (sauvegarde) et `cd rustrak && npm test` (Rustrak). Après un nouveau clonage : `cd rustrak && npm ci --omit=dev --ignore-scripts`. Ne pas partager la sortie de `docker compose config` : elle peut contenir des secrets.
- **Liens** : logiciel MailFlow du projet `maathimself/mailflow` (images prêtes à l'emploi). Machine de secours pi5max (alias `pihole`), à ne jamais démarrer en même temps que m720q. Tailscale (accès privé). Projet `rustrak` (suivi des erreurs et des tâches automatiques). Scripts hors dépôt dans le dossier personnel : `mailflow-sync.sh`, `mailflow-failback.sh`, `backup-to-5max.sh`. `/home/m720q/mailflow` est un raccourci vers ce dossier. Sur GitHub, ce dépôt est une copie **publique** (fork) : rien de secret dedans. Envoyer avec `git push origin HEAD:deploy/m720q`, jamais vers la branche `main` distante ni vers le projet d'origine.
- **En attente** (relevé dans le README et les notes, à revérifier avant d'agir) :
  - Vérifier la version de la machine de secours.
  - Garder hors de la machine une copie de la clé `ENCRYPTION_KEY`, et décider quoi faire si elle est vide.
  - Supprimer ou chiffrer les anciens fichiers de réglages sensibles et les anciennes copies (voir README).
  - Tester une vraie restauration de sauvegarde sur m720q et le cas où m720q tombe en panne.
  - Remettre le README à jour.

## Règle d'auto-mise-à-jour (obligatoire)

1. Tout agent lit cette fiche avant de travailler dans ce dépôt.
2. Tout agent qui modifie ce dépôt met à jour la fiche dans le même commit : la date en tête, la ligne « État au », et « En attente » si le changement les concerne. Un commit qui laisse la fiche fausse est incomplet.
3. Phrases courtes en français simple : l'utilisateur n'est pas développeur.
