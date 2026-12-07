#!/usr/bin/env bash
# Vérifications de la CI locale de mailflow (pas de GitHub Actions).
# Lancé par `ci-local` (hook pre-push) sur une copie propre du commit ; à la main : `ci-local`.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
# shellcheck source=/dev/null
source "$CI_LIB"

echo "::: tests"
python3 -m unittest discover -s tests

# Instrumentation Rustrak (node:test) : npm ci seulement quand le lockfile change.
echo "::: rustrak (npm test)"
( cd rustrak
  h=$(sha256sum package-lock.json | cut -d' ' -f1)
  if [ ! -d node_modules ] || [ "$(cat "$CI_ENV/rustrak.lock" 2>/dev/null)" != "$h" ]; then
    npm ci --no-audit --no-fund --silent
    echo "$h" > "$CI_ENV/rustrak.lock"
  fi
  npm test )

# Secrets : les commits poussés. Sans base connue, tous les commits absents des branches distantes
# (pas seulement le dernier). L'historique déjà publié a été vérifié sans fuite le 2026-12-04.
ci_gitleaks
