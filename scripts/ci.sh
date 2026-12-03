#!/usr/bin/env bash
# Vérifications de la CI locale de mailflow (pas de GitHub Actions).
# Lancé par `ci-local` (hook pre-push) sur une copie propre du commit ; à la main : `ci-local`.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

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

# Secrets : les commits poussés (sans base connue, seulement le dernier : l'historique ancien a des
# jetons factices dans les tests).
echo "::: gitleaks"
range=(--log-opts "-1")
[ -n "${CI_BASE:-}" ] && range=(--log-opts "$CI_BASE..$CI_REV")
gitleaks git --no-banner --redact "${range[@]}" "$CI_REPO"
