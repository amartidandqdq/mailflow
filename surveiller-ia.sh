#!/bin/bash
# surveiller-ia.sh — vérifie que l'assistant IA de MailFlow répond encore, et alerte via
# $HOME/telegram-alert.sh. Lecture seule : rien n'est modifié, ni dans la base, ni côté relais.
#
# Contexte (panne du 01/12/2026) : l'assistant IA a cessé de répondre sans que rien ne le signale.
# Deux causes vues le même jour : un modèle retiré du catalogue du fournisseur (erreur 404
# « model is not available ») et un jeton remplacé par une valeur inconnue du relais (401
# « mux_unauthorized »). Le reste de MailFlow continuait de tourner : personne ne s'en apercevait.
#
# Le contrôle appelle le vrai test de connexion de MailFlow, testAiProvider(), depuis le conteneur.
# C'est volontaire : le test officiel relit la configuration en base, déchiffre la clé et attaque
# le relais comme le fait l'interface. Un simple appel HTTP ne verrait pas une clé chiffrée illisible
# ni une base désynchronisée, et comparer le jeton demanderait de le déchiffrer hors de l'application.
#
# Un échec isolé n'est pas une panne : le relais peut redémarrer, une requête peut échouer une fois.
# CONFIRMATIONS passages consécutifs en échec sont nécessaires (défaut 2) avant l'alerte, et l'alerte
# n'est pas répétée avant DEDUP_SECONDES. Un retour à la normale est annoncé une seule fois.
#
# Codes retour (cron-checkin --ok-codes 0,1) :
#   0  l'assistant IA répond (ou panne pas encore confirmée, ou alerte déjà envoyée récemment)
#   1  alerte émise (envoi réussi ou en échec ; un échec d'envoi est journalisé)
#   2  contrôle impossible (docker indisponible, conteneur absent hors bascule)
#
# Dans STATE_DIR : etat = nombre de passages en échec consécutifs, <slug>.ts = date de la dernière
# alerte envoyée, panne.ouverte = retour à la normale pas encore annoncé.
#
# Réglages par variables d'environnement (défauts ci-dessous) : CONFIRMATIONS, DEDUP_SECONDES,
# DELAI_SECONDES (délai maximal de l'appel au fournisseur).
set -u

SCRIPT_DIR=$(dirname "$(readlink -f "$0")")
# Vrai chemin du marqueur de bascule (cf. mailflow-sync.sh : MARKER=$HOME/mailflow/.standby-active,
# et $HOME/mailflow est un raccourci vers ce dépôt).
MARKER="$SCRIPT_DIR/.standby-active"
CONTENEUR=mailflow-backend
SLUG=mailflow-ia
CONFIRMATIONS="${CONFIRMATIONS:-2}"
DEDUP_SECONDES="${DEDUP_SECONDES:-86400}"
DELAI_SECONDES="${DELAI_SECONDES:-90}"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/surveiller-ia"

# Bascule en cours : la pile locale peut être arrêtée, contrôle sauté sans échec.
if [ -e "$MARKER" ]; then
  echo "$(date -Is) SKIP: bascule en cours (marqueur présent)"
  exit 0
fi

impossible() {
  echo "$(date -Is) FAIL: $1" >&2
  logger -t surveiller-ia -p user.err "contrôle impossible: $1"
  exit 2
}

# Message sur l'entrée standard.
envoyer() {
  local sujet=$1
  "$HOME/telegram-alert.sh" -s "$sujet" && return 0
  logger -t surveiller-ia -p user.crit "envoi Telegram impossible ($sujet)"
  return 1
}

# Un conteneur arrêté ne répond pas à l'IA : ce n'est pas un retour à la normale.
if [ "$(docker inspect -f '{{.State.Running}}' "$CONTENEUR" 2>/dev/null)" != "true" ]; then
  impossible "$CONTENEUR absent ou arrêté"
fi

mkdir -p "$STATE_DIR" || impossible "état impossible à écrire dans $STATE_DIR"
now=$(date +%s)

# Le test officiel de MailFlow, dans le conteneur. Sortie gardée pour le message : elle dit laquelle
# des deux causes connues est en jeu (401 le jeton, 404 le modèle) sans révéler de secret — MailFlow
# retire lui-même la clé et les en-têtes secrets de ses messages d'erreur.
# La sortie est suivie d'un process.exit : sinon le pool Postgres de MailFlow garde node en vie
# 30 s (idleTimeoutMillis) après la réponse, à chaque passage.
resultat=$(timeout "$DELAI_SECONDES" docker exec "$CONTENEUR" node --input-type=module -e '
  const service = await import("/app/src/services/aiProvider.js");
  const dire = (ligne) => process.stdout.write(ligne + "\n", () => process.exit(0));
  try {
    await service.testAiProvider();
    dire("OK");
  } catch (erreur) {
    dire("ECHEC " + String(erreur && erreur.message ? erreur.message : erreur).replace(/\s+/g, " ").slice(0, 300));
  }
' 2>&1)
code=$?

if [ "$code" -eq 124 ]; then
  detail="pas de réponse en $DELAI_SECONDES s"
  en_echec=1
elif [ "$code" -ne 0 ]; then
  # docker exec en échec : conteneur disparu entre-temps, image sans le module...
  impossible "test dans $CONTENEUR impossible (code $code): $(printf '%s' "$resultat" | tail -n1)"
elif printf '%s' "$resultat" | grep -qx "OK"; then
  en_echec=0
  detail=""
else
  en_echec=1
  detail=$(printf '%s' "$resultat" | grep '^ECHEC ' | head -n1 | cut -c7-)
  [ -n "$detail" ] || detail=$(printf '%s' "$resultat" | tail -n1)
fi

etat_file="$STATE_DIR/etat"
echecs=$(cat "$etat_file" 2>/dev/null || echo 0)
case "$echecs" in ''|*[!0-9]*) echecs=0 ;; esac

if [ "$en_echec" -eq 0 ]; then
  printf '0\n' > "$etat_file"
  if [ -f "$STATE_DIR/panne.ouverte" ]; then
    msg="Assistant IA de MailFlow de nouveau opérationnel (le test de connexion répond)."
    echo "$(date -Is) OK: $msg"
    if printf '%s\n' "$msg" | envoyer "IA MailFlow : retour à la normale"; then
      rm -f "$STATE_DIR/panne.ouverte"
    fi
  else
    echo "$(date -Is) OK: assistant IA de MailFlow opérationnel"
  fi
  exit 0
fi

echecs=$(( echecs + 1 ))
printf '%s\n' "$echecs" > "$etat_file"
echo "$(date -Is) ECHEC ($echecs/$CONFIRMATIONS): $detail"

# Panne pas encore confirmée : un échec isolé ne réveille personne.
if [ "$echecs" -lt "$CONFIRMATIONS" ]; then
  exit 0
fi

state_file="$STATE_DIR/$SLUG.ts"
if [ -f "$state_file" ]; then
  dernier=$(cat "$state_file" 2>/dev/null || echo 0)
  case "$dernier" in ''|*[!0-9]*) dernier=0 ;; esac
  if [ "$now" -lt $(( dernier + DEDUP_SECONDES )) ]; then
    echo "$(date -Is) SKIP: panne déjà signalée le $(date -d "@$dernier" -Is)"
    exit 0
  fi
fi

msg="Assistant IA de MailFlow en panne : le test de connexion échoue ($echecs échecs consécutifs). Détail : $detail Action : vérifier les réglages IA dans l'administration de MailFlow (adresse, clé, modèle) ; la fiche du projet donne l'adresse du relais."
echo "$(date -Is) ALERTE: $msg"
logger -t surveiller-ia -p user.err "ALERTE: $msg"
printf '%s\n' "$now" > "$state_file"
: > "$STATE_DIR/panne.ouverte"
printf '%s\n' "$msg" | envoyer "ALERTE IA MailFlow"
exit 1
