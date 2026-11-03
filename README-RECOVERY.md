# Récupération de MailFlow

Preuves établies le 1er novembre 2026 depuis le clone local
`/home/m720q/source-recovery/mailflow`. Les services MailFlow en marche
(backend, frontend, PostgreSQL et Redis) n'ont pas été utilisés ni modifiés.

## Provenance

| Élément | Valeur |
| --- | --- |
| Dépôt public | https://github.com/maathimself/mailflow |
| Commit | `a417fc4def03bab026ef29bf4c319722d78aacef` |
| Message / date | `chore: bump version to 4.1.1`, 29 octobre 2026 10:32:16 -0400 |
| Version annoncée | 4.1.1 (backend et frontend) |
| Image backend | `ghcr.io/maathimself/mailflow-backend:gsd-recovery-0bc1daccfcd1bb532145624569faaff7d4796da016f0dfb2fd4dc9ba17fa7eeb` |
| Digest backend | `sha256:0bc1daccfcd1bb532145624569faaff7d4796da016f0dfb2fd4dc9ba17fa7eeb` |
| Image frontend | `ghcr.io/maathimself/mailflow-frontend:gsd-recovery-1477a36a63308bae59e3ed66cee2072188793ab18e3c8b7ba757f5ddd7e7f62b` |
| Digest frontend | `sha256:1477a36a63308bae59e3ed66cee2072188793ab18e3c8b7ba757f5ddd7e7f62b` |
| Architecture inspectée | linux/amd64 |
| Licence | AGPL-3.0 (voir `LICENSE`) |

Les deux images portent les labels OCI `org.opencontainers.image.revision` =
`a417fc4def03bab026ef29bf4c319722d78aacef`, `...version` = `4.1.1`,
`...source` = le dépôt ci-dessus et `...licenses` = `AGPL-3.0`. Ces labels
sont ajoutés par le workflow de publication (`.github/workflows/publish.yml`),
pas par les Dockerfiles.

## Ce qui est identique

### Backend

- Les 356 fichiers de `backend/src` et les 71 fichiers de
  `backend/migrations` avaient déjà été comparés à l'image
  `0bc1daccfcd1:/app` et sont identiques. Contrôle complémentaire :
  `backend/package.json` et `backend/src/index.js` ont exactement les mêmes
  SHA-256 que leurs copies dans l'image
  (`846afc1ce689…` et `3f91d95f2f1d…`), et l'image contient bien 356
  fichiers dans `/app/src` et 71 dans `/app/migrations`.
- L'image contient `/app/package.json`, `/app/src`,
  `/app/migrations`, `/app/node_modules`, `/app/build-meta.json`
  (`{"version":"4.1.1"}`) et `/var/cache/mailflow/images`, sans le
  répertoire de build `/repo`.
- `npm ci` s'installe depuis le `package-lock.json` du commit : 399 paquets,
  Node v22.23.4 (le `package.json` exige Node >=22 <23).

### Frontend

Le build local a été produit avec les mêmes paramètres que l'image
(`VITE_BUILD_SHA=a417fc4…`, `VITE_EMAIL_DIV_RENDER=false`). Contrairement
au cas habituel des bundles à noms hachés, il est **identique octet pour
octet** :

- 711 fichiers présents dans les deux arborescences, mêmes chemins et mêmes
  SHA-256, y compris `index-DNUD5UNF.js` et `index-BKcc11cZ.css`.
- Aucun fichier différent, aucun fichier manquant côté build local.
- L'image contient un 712e fichier, `50x.html`, fourni par l'image de base
  nginx et absent du build Vite. C'est le seul écart.
- Les cinq fichiers de configuration nginx sont identiques :
  `nginx.conf`, `detect-resolver.sh`, `set-backend.sh`,
  `generate-cert.sh` et `set-tls.sh` (mêmes SHA-256, dont
  `5fe68b341cfe…` pour `nginx.conf`).

Versions observées : Vite 8.1.5 (lockfile), React 18.2.0 déclaré, nginx 1.31.8
dans l'image.

### Dockerfiles

| Contrôle | Dockerfile du dépôt | Image observée | Verdict |
| --- | --- | --- | --- |
| Backend, base | `node:22-alpine` | Node 22.23.4 | conforme |
| Backend, utilisateur | `USER node` | uid/gid 1000 `node` | conforme |
| Backend, travail et port | `WORKDIR /app`, `EXPOSE 3000` | `/app`, 3000/tcp | conforme |
| Backend, entrypoint / commande | entrypoint hérité, `CMD ["node","src/index.js"]` | `docker-entrypoint.sh` + `node src/index.js` | conforme |
| Backend, build args | `BUILD_SHA`, `APP_VERSION` | `BUILD_SHA=a417fc4…`, `APP_VERSION=v4.1.1` | conforme |
| Frontend, base | `nginx:alpine` | nginx 1.31.8 | conforme à la base flottante |
| Frontend, utilisateur | aucun `USER` | root | conforme |
| Frontend, ports | `EXPOSE 80 443` | 80/tcp, 443/tcp | conforme |
| Frontend, entrypoint / commande | entrypoint hérité, `CMD ["nginx","-g","daemon off;"]` | `/docker-entrypoint.sh` + même commande | conforme |
| Frontend, fichiers | 4 scripts + `nginx.conf` copiés | présents, exécutables, hash identiques | conforme |
| Frontend, paquets | `apk add openssl` | `/usr/bin/openssl` présent | conforme |

L'historique des images montre les mêmes étapes que les Dockerfiles, y compris
la copie de `/repo/backend` puis la suppression de `/repo`, et la copie de
`/app/dist` vers `/usr/share/nginx/html`.

## Ce qui reste incertain

- Les labels OCI et `BUILD_SHA` rattachent fortement les images au commit,
  mais ce ne sont pas des attestations de provenance signées. Aucun SBOM ni
  attestation n'a été trouvé dans les images inspectées.
- Les bases `node:22-alpine` et `nginx:alpine` sont des tags flottants. Le
  dépôt n'épingle pas leur digest, donc une reconstruction future peut
  utiliser une base différente. Seule l'architecture amd64 a été vérifiée ;
  la CI publie aussi arm64.
- Le démarrage complet de l'application n'a pas été testé : il exige
  PostgreSQL et Redis, et les conteneurs de production ne devaient pas être
  sollicités. La preuve porte sur l'installation, les tests, le build et la
  comparaison des images.
- `npm ci` signale des vulnérabilités de dépendances (13 côté backend dont 1
  haute, 31 côté frontend dont 5 hautes, dépendances de développement
  incluses). Elles n'ont pas été corrigées pour rester fidèle au commit.
- `frontend/package.json` déclare `"license": "GPL-3.0"`, alors que
  `LICENSE`, le README et le label OCI indiquent AGPL-3.0. La licence
  racine fait foi ; ce champ paraît erroné en amont.

## Résultats des tests

Les tests backend ont été lancés sans variable de base de données, puis avec
un PostgreSQL 16 jetable sur `127.0.0.1:55432`, arrêté et supprimé après
usage. Aucune URL de production n'a été fournie.

| Contrôle | Résultat |
| --- | --- |
| `npm test` backend, suite complète avec PostgreSQL jetable | **3977 réussis, 0 échec, 2 ignorés** (219 fichiers : 218 passés, 1 ignoré) |
| `npm test` backend, sans base | 3792 réussis, 0 échec, 187 ignorés (18 fichiers PostgreSQL) |
| `npm run lint` backend | passe |
| `npm run lint:plugins` backend | passe |
| `node --check src/index.js` | passe |
| `npm run build` frontend | passe |
| `npm run lint` frontend | passe |
| `npm test` frontend | **4195 réussis, 0 échec** (738 suites) |

Les 2 tests ignorés sont attendus : `describe.skipIf(msBuiltinAppShipped())`
dans `src/routes/oauth.builtinPlaceholder.test.js`, car le client Microsoft
intégré est désormais livré. Un premier passage sans PostgreSQL a enregistré
un unique timeout de 5 s dans `imageShrink.test.js` (« keeps an animated image
whole ») sous forte charge ; le test isolé et la suite complète repassent
ensuite sans échec.

## Lancer et tester

Backend :

```bash
cd backend
npm ci
npm test
npm run lint
npm run lint:plugins
node --check src/index.js
```

Pour exécuter aussi les suites PostgreSQL, utiliser uniquement une base
jetable :

```bash
docker run --rm -d --name mailflow-recovery-test-pg \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=mailflow_test -p 127.0.0.1:55432:5432 postgres:16-alpine

cd backend
MAILFLOW_TEST_DATABASE_URL=postgres://postgres:postgres@127.0.0.1:55432/mailflow_test npm test

docker stop mailflow-recovery-test-pg
```

Ne jamais pointer `MAILFLOW_TEST_DATABASE_URL` vers PostgreSQL de production :
les suites créent et suppriment leurs propres bases et tables.

Frontend :

```bash
cd frontend
ELECTRON_SKIP_BINARY_DOWNLOAD=1 npm ci
VITE_BUILD_SHA=$(git rev-parse HEAD) VITE_EMAIL_DIV_RENDER=false npm run build
npm test
npm run lint
```

Pour reconstruire les images, depuis la racine du dépôt :

```bash
docker build -f backend/Dockerfile \
  --build-arg BUILD_SHA=$(git rev-parse HEAD) \
  --build-arg APP_VERSION=v4.1.1 \
  -t mailflow-backend:local .

docker build -f frontend/Dockerfile \
  --build-arg VITE_BUILD_SHA=$(git rev-parse HEAD) \
  -t mailflow-frontend:local .
```

Le lancement complet par `docker compose up -d --build` est décrit dans
`README.md`. Il faut l'éviter sur un hôte où la pile MailFlow tourne déjà :
`docker-compose.yml` fixe les noms `mailflow-*` et les ports 80/443. Les
commandes de développement sont `npm run dev` dans `backend` et
`frontend`, avec les variables de `.env.example` et des services de base
jetables.

## Artefacts et licence

`node_modules/` (backend et frontend) et `frontend/dist/` sont déjà couverts
par le `.gitignore` du dépôt ; aucun de ces artefacts n'est suivi par Git et
`git status --porcelain` reste vide hors ce fichier. Aucun commit n'a été
créé.

MailFlow est distribué sous **GNU Affero General Public License v3.0**
(`LICENSE`). Le README mentionne aussi une licence commerciale facultative
pour les modifications privées (`LICENSE-COMMERCIAL`) et une licence
« Business » de soutien ; l'usage auto-hébergé reste couvert par l'AGPL.
