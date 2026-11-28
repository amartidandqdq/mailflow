#!/bin/sh
# Daily pg_dump (format custom, -Fc) of the mailflow database.
# - takes a lock (flock): a second concurrent run fails visibly;
# - checks free disk space before dumping (based on the last dump size);
# - caps every docker exec with a timeout;
# - verifies the dump with `pg_restore --list` before keeping it;
# - appends one timestamped OK/ECHEC line to backups/backup.log;
# - exits non-zero on any failure (the cron mail / watchdog can see it);
# - rotation: keeps the last 7 AUTOMATIC dumps only. Automatic dumps are
#   mailflow-auto-*.dump, plus the legacy name mailflow-AAAAMMJJ-0330.dump
#   written by the previous version of this script. Manual dumps (pre-update,
#   failback, any other mailflow-*.dump) are never counted nor removed.
set -eu
umask 077  # dumps contain mail data: owner-only

D="$HOME/mailflow/backups"
LOG="$D/backup.log"
CT=mailflow-postgres
KEEP=7
TMO=${TMO:-900}  # delai max (secondes) pour chaque docker exec
TS=$(date +%Y%m%d-%H%M)
OUT="$D/mailflow-auto-$TS.dump"
TMP="$OUT.tmp"

mkdir -p "$D"
touch "$LOG"
chmod 600 "$LOG"  # journal en 600, meme s'il existait deja avec d'autres droits

# Writes to the log file only (cron also appends stdout/stderr to the same file).
log() {
  printf '%s %s\n' "$(date -Iseconds)" "$*" >> "$LOG"
  if [ -t 2 ]; then printf '%s\n' "$*" >&2; fi
}

fail() {
  log "ECHEC $*"
  rm -f "$TMP"
  exit 1
}

trap 'exit 1' HUP INT TERM

# Verrou : une seule execution a la fois ; sinon echec visible.
LOCK="$D/.backup.lock"
touch "$LOCK" || fail "verrou inaccessible ($LOCK)"
exec 9>"$LOCK"
flock -n 9 || fail "sauvegarde deja en cours ($LOCK)"

# Nettoie le .tmp meme sur interruption ; armé après le verrou pour ne jamais effacer le .tmp d'une autre exécution.
trap 'rm -f "$TMP"' EXIT

# Espace disque : au moins 2x la taille du dernier dump (plancher 100 Mo).
LAST=$(ls -1t "$D"/mailflow-auto-*.dump "$D"/mailflow-????????-0330.dump 2>/dev/null | head -n 1)
NEED=102400  # Ko
if [ -n "$LAST" ]; then
  SZ=$(stat -c %s "$LAST" 2>/dev/null || echo 0)
  if [ "$SZ" -gt $((NEED * 1024)) ]; then NEED=$((SZ / 512)); fi
fi
FREE=$(df -Pk "$D" | awk 'NR==2 {print $4}') || FREE=0
FREE=${FREE:-0}
[ "$FREE" -ge "$NEED" ] \
  || fail "espace disque insuffisant ($FREE Ko libres, $NEED Ko requis) ($OUT)"

timeout "$TMO" docker exec "$CT" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$TMP" \
  || fail "pg_dump a echoue ($OUT)"

SIZE=$(wc -c < "$TMP")
[ "$SIZE" -gt 0 ] || fail "dump vide ($OUT)"

# Use the matching Postgres tools through stdin: no host dependency,
# docker cp, or temporary file to clean up inside the container.
LIST=$(timeout "$TMO" docker exec -i "$CT" pg_restore --list < "$TMP" 2>&1) \
  || fail "pg_restore --list refuse le dump ($OUT) : $(printf '%s' "$LIST" | head -n 1)"

TABLES=$(printf '%s\n' "$LIST" | grep -c 'TABLE DATA' || true)
[ "$TABLES" -gt 0 ] || fail "dump sans donnees de table dans le sommaire ($OUT)"

mv "$TMP" "$OUT" || fail "renommage impossible ($TMP)"

# Rotation: automatic dumps only (newest first, drop everything past $KEEP).
# The newest dump is always rank 1, so the last good dump is never removed.
ls -1t "$D"/mailflow-auto-*.dump "$D"/mailflow-????????-0330.dump 2>/dev/null \
  | tail -n +"$((KEEP + 1))" | xargs -r rm -f

log "OK $(basename "$OUT") ($SIZE octets, $TABLES tables, verifie par pg_restore --list)"
