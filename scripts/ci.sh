#!/usr/bin/env bash
# Vérifications de la CI locale de mailflow (pas de GitHub Actions).
# Lancé par `ci-local` (hook pre-push) sur une copie propre du commit ; à la main : `ci-local`.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
# shellcheck source=/dev/null
source "$CI_LIB"

# Instrumentation Rustrak (node:test) : npm ci seulement quand le lockfile change.
rustrak() {
  cd rustrak
  h=$(sha256sum package-lock.json | cut -d' ' -f1)
  if [ ! -d node_modules ] || [ "$(cat "$CI_ENV/rustrak.lock" 2>/dev/null)" != "$h" ]; then
    npm ci --no-audit --no-fund --silent || return
    echo "$h" > "$CI_ENV/rustrak.lock"
  fi
  npm test
}

# Secrets : les commits poussés. Sans base connue, tous les commits absents des branches distantes
# (pas seulement le dernier). L'historique déjà publié a été vérifié sans fuite le 2026-12-04.
export -f rustrak ci_gitleaks

# Tout en même temps (chaque test travaille dans son propre dossier temporaire) : un job par fichier
# de tests Python, l'instrumentation Rustrak et gitleaks.
jobs=()
for f in tests/test_*.py; do
  jobs+=("${f##*/}:python3 -m unittest discover -s tests -p ${f##*/}")
done
ci_parallel "${jobs[@]}" "rustrak (npm test):set -e; rustrak" "gitleaks:CI_GITLEAKS_QUIET=1 ci_gitleaks"
