#!/usr/bin/env bash
# CI locale de la branche applicative `main` (reprend .github/workflows/ci.yml, sans GitHub Actions).
# Lancé par `ci-local` (hook pre-push, ou `ci-local run --rev <commit>` par deps_local) sur une copie
# propre du commit. La branche de déploiement (deploy/m720q) a son propre scripts/ci.sh.
# Différences avec le workflow GitHub :
#  - les suites *.postgres.test.js sont sautées (pas de MAILFLOW_TEST_DATABASE_URL ici) ;
#  - pas de `npm audit` bloquant : les vulnérabilités sont suivies par rustrak-autofix/deps_local.py,
#    qui les signale chaque lundi sans bloquer les autres correctifs.
set -euo pipefail
# shellcheck source=/dev/null
source "$CI_LIB"

ci_gitleaks

# Langue et fuseau des machines GitHub (les tests de rendu attendent des dates en anglais, en UTC) :
# la machine est en français.
export LC_ALL=C.UTF-8 LANG=C.UTF-8 TZ=UTC

ci_use_node 22.23.5
node -v
# `npm ci` seulement si le lockfile ou Node change (node_modules survit d'un passage à l'autre ;
# empreinte propre à cette branche, pour ne pas la confondre avec celle de la branche de déploiement).
# Bac à sable (CI_SANDBOXED=1, pas de réseau) : uniquement le cache npm de la machine.
npm_deps() { # $1 dossier du package-lock.json, $2 nom court
  local lock marque="$CI_ENV/app-npm-$2.sha"
  lock=$(echo "$(node -v) $(sha256sum "$1/package-lock.json" | cut -d' ' -f1)" | sha256sum | cut -d' ' -f1)
  if [ -d "$1/node_modules" ] && [ "$(cat "$marque" 2>/dev/null)" = "$lock" ]; then return 0; fi
  if [ "${CI_SANDBOXED:-0}" = 1 ]; then
    (cd "$1" && npm ci --offline --prefer-offline --no-audit --no-fund) \
      || { echo "dépendances absentes du cache npm : non validable en bac à sable" >&2; return 1; }
  else
    (cd "$1" && npm ci --no-audit --no-fund)
  fi
  echo "$lock" > "$marque"
}
echo "::: npm ci (backend, frontend)"
npm_deps backend backend
npm_deps frontend frontend

ci_parallel \
  "backend lint:cd backend && npm run lint" \
  "backend plugins:cd backend && npm run lint:plugins" \
  "backend syntaxe:node --check backend/src/index.js" \
  "frontend lint:cd frontend && npm run lint" \
  "frontend build:cd frontend && npm run build"

# Tests l'un après l'autre : plusieurs sont minutés et échouent si la machine est chargée. La CI
# locale tourne en priorité basse : délai par test vitest porté de 5 s à 20 s (imageShrink, sharp).
echo "::: backend tests"
(cd backend && npm test -- --testTimeout=20000)
echo "::: frontend tests"
(cd frontend && npm test)
