#!/bin/bash
# surveiller-reception.sh — détecte les échecs persistants d'ouverture de dossiers IMAP
# dans les journaux de mailflow-backend (lecture seule) et alerte via $HOME/telegram-alert.sh.
#
# Contexte (incident du 25 au 28/11/2026) : sessions IMAP mortes dans le pool du backend ;
# le conteneur restait healthy mais « Reconcile: could not open <compte>/<dossier>:
# Connection not available » tournait en boucle et plus aucun message n'arrivait.
#
# Détection : le Reconcile tourne environ chaque heure et ouvre 9 dossiers par compte.
# Un pool mort produit donc 18 erreurs en 2 h (2 cycles complets), alors qu'un incident
# isolé (coupure réseau brève, redémarrage) en produit au plus 9. Seuil par défaut :
# 10 erreurs sur une fenêtre de 2 h, étalées sur au moins 45 min (donc deux passages
# distincts, et non une coupure brève qui touche plusieurs comptes d'un même domaine)
# = échec persistant. L'alerte ne contient
# que le domaine du compte (l'application masque déjà le début des adresses dans ses
# journaux). Pas de redémarrage automatique : le message dit quoi faire.
#
# Déduplication : au plus une alerte par compte toutes les 6 h. L'état (horodatage de la
# dernière alerte, hors dépôt) n'est écrit qu'après un envoi réussi. Quand un compte
# alerté redevient sans erreur sur toute la fenêtre, un message de retour à la normale
# est envoyé et l'état est effacé.
#
# Codes retour :
#   0  rien à signaler (ou bascule en cours, ou alerte déjà envoyée il y a moins de 6 h)
#   1  alerte émise (envoi réussi ou en échec ; un échec d'envoi est journalisé)
#   2  contrôle impossible (docker indisponible, conteneur absent hors bascule)
#
# Seules les erreurs postérieures au dernier démarrage du conteneur comptent. Le retour à
# la normale n'est annoncé qu'après une fenêtre entière de fonctionnement sans erreur.
#
# Réglages par variables d'environnement : FENETRE_SECONDES (défaut 7200), SEUIL (défaut 10),
# ECART_SECONDES (défaut 2700 = 45 min), DEDUP_SECONDES (défaut 21600 = 6 h).
set -u

SCRIPT_DIR=$(dirname "$(readlink -f "$0")")
# Vrai chemin du marqueur de bascule (cf. mailflow-sync.sh : MARKER=$HOME/mailflow/.standby-active,
# et $HOME/mailflow est un raccourci vers ce dépôt).
MARKER="$SCRIPT_DIR/.standby-active"
CONTENEUR=mailflow-backend
FENETRE_SECONDES="${FENETRE_SECONDES:-7200}"
SEUIL="${SEUIL:-10}"
ECART_SECONDES="${ECART_SECONDES:-2700}"
DEDUP_SECONDES="${DEDUP_SECONDES:-21600}"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/surveiller-reception"

# Bascule en cours : la pile locale peut être arrêtée, contrôle sauté sans échec.
if [ -e "$MARKER" ]; then
  echo "$(date -Is) SKIP: bascule en cours (marqueur présent)"
  exit 0
fi

# Un conteneur arrêté n'écrit plus d'erreurs : ce n'est pas un retour à la normale.
if [ "$(docker inspect -f '{{.State.Running}}' "$CONTENEUR" 2>/dev/null)" != "true" ]; then
  echo "$(date -Is) FAIL: $CONTENEUR absent ou arrêté" >&2
  logger -t surveiller-reception -p user.err "contrôle impossible: $CONTENEUR absent ou arrêté"
  exit 2
fi

now=$(date +%s)
demarrage=$(date -d "$(docker inspect -f '{{.State.StartedAt}}' "$CONTENEUR" 2>/dev/null)" +%s) || {
  echo "$(date -Is) FAIL: date de démarrage de $CONTENEUR illisible" >&2
  exit 2
}
depuis=$(( now - FENETRE_SECONDES ))
fenetre_complete=1
if [ "$demarrage" -gt "$depuis" ]; then depuis=$demarrage; fenetre_complete=0; fi

logs=$(docker logs -t --since "$depuis" "$CONTENEUR" 2>&1) || {
  echo "$(date -Is) FAIL: docker logs indisponible pour $CONTENEUR" >&2
  logger -t surveiller-reception -p user.err "contrôle impossible: docker logs $CONTENEUR en échec"
  exit 2
}

alerte_emise=0

# Comptage des erreurs par domaine (le compte est déjà masqué par l'application).
lignes_erreur=$(printf '%s\n' "$logs" | grep "Reconcile: could not open .*Connection not available" || true)

# Retour à la normale : compte alerté précédemment, plus aucune erreur sur la fenêtre.
if [ "$fenetre_complete" -eq 1 ] && [ -d "$STATE_DIR" ]; then
  for state_file in "$STATE_DIR"/*.ts; do
    [ -f "$state_file" ] || continue
    domaine=$(basename "$state_file" .ts)
    if ! printf '%s\n' "$lignes_erreur" | grep -qF "@$domaine/"; then
      msg="Réception MailFlow revenue à la normale pour le compte $domaine (plus d'erreur d'ouverture de dossiers sur la période observée)."
      echo "$(date -Is) OK: $msg"
      if printf '%s\n' "$msg" | "$HOME/telegram-alert.sh" -s "Réception MailFlow : retour à la normale"; then
        rm -f "$state_file"
      else
        logger -t surveiller-reception -p user.crit "envoi Telegram impossible (retour à la normale $domaine)"
      fi
    fi
  done
fi

for domaine in $(printf '%s\n' "$lignes_erreur" | grep -oE '@[A-Za-z0-9.-]+/' | tr -d '@/' | sort -u); do
  nb=$(printf '%s\n' "$lignes_erreur" | grep -cF "@$domaine/")
  [ "$nb" -ge "$SEUIL" ] || continue
  # Premier mot de chaque ligne : horodatage ajouté par « docker logs -t ».
  horodatages=$(printf '%s\n' "$lignes_erreur" | grep -F "@$domaine/" | cut -d' ' -f1 | sort)
  debut=$(date -d "$(printf '%s\n' "$horodatages" | head -n1)" +%s) || continue
  fin=$(date -d "$(printf '%s\n' "$horodatages" | tail -n1)" +%s) || continue
  [ $(( fin - debut )) -ge "$ECART_SECONDES" ] || continue

  state_file="$STATE_DIR/$domaine.ts"
  if [ -f "$state_file" ]; then
    dernier=$(cat "$state_file" 2>/dev/null || echo 0)
    if [ "$now" -lt $(( dernier + DEDUP_SECONDES )) ]; then
      echo "$(date -Is) SKIP: $domaine déjà alerté il y a moins de 6 h ($nb erreurs récentes)"
      continue
    fi
  fi

  msg="Réception MailFlow bloquée pour le compte $domaine : les dossiers IMAP ne s'ouvrent plus ($nb erreurs récentes). Action : docker restart $CONTENEUR"
  echo "$(date -Is) ALERTE: $msg"
  logger -t surveiller-reception -p user.err "ALERTE: $msg"
  alerte_emise=1
  if printf '%s\n' "$msg" | "$HOME/telegram-alert.sh" -s "ALERTE réception MailFlow"; then
    mkdir -p "$STATE_DIR"
    printf '%s\n' "$now" > "$state_file"
  else
    logger -t surveiller-reception -p user.crit "envoi Telegram impossible pour $domaine"
  fi
done

if [ "$alerte_emise" -eq 1 ]; then exit 1; fi
exit 0
