# Publishing a PiHerder image (Docker Hub / GHCR)

**Status:** Docker Hub **live**. **v1.15.0** is ready to publish from `v1.15.0-dev` and is not on Hub yet. [bjorngluck/piherder](https://hub.docker.com/r/bjorngluck/piherder) (public). Multi-arch **linux/amd64 + linux/arm64**. Tags to move: `1.15.0` / `1.15` / `latest`. Hub `latest` is still **v1.14.0**, manifest `sha256:681ba3384f235d3e354c1320223a65c359c33c2478bd34dc3598723fae029334`. Pin `1.14.0` stays that release. Pin `1.13.0` stays that release (`sha256:bb38e2c547b0599e860d60305934ff45251f5818da71fe6db040450e63fdc045`). Pin `1.12.1` stays that patch. Pin `1.12.0` stays that patch. The previous `1.12.1` / `1.12` / `latest` manifest was `sha256:4c88b673dfa9d94cf275487c3a6303d9113f7667c9cb43349d04c08c11d14a21`. Pin `1.11.1` / `1.11` is `sha256:679c1edd771592ca09958675998d6da4b86a36e0cb92632f8208126a71d675f4`. Pin `1.10.1` / `1.10` is `sha256:bb8e5c7e7ae019acd3ed645149b43268fc7529ddc7880f34f0aa3df946625da3`. Pins `1.11.0`, `1.10.0`, `1.9.0` / `1.9`, `1.8.1` / `1.8`, `1.8.0`, and `1.7.0` / `1.7` stay valid.
**Related:** [ADMIN](https://piherder-docs.hacknow.info/operations/upgrades/) · [wiki publish page](https://piherder-docs.hacknow.info/developers/publish-image/) · live docs: https://piherder-docs.hacknow.info/

Official compose pulls the published image:

```bash
docker compose up -d
# optional pin:
# PIHERDER_IMAGE=bjorngluck/piherder:1.10.0 docker compose up -d
```

**Dependency pins:** the image installs from committed `requirements.runtime.lock.txt` (`pip install --require-hashes`). CI still uses `requirements.lock.txt` (runtime plus dev). Bump deps with `./scripts/refresh-lockfiles.sh` before a release build so Hub tags match the lockfile in the git tag.

---

## 1. Docker Hub account (one-time)

1. Create / sign in: [https://hub.docker.com](https://hub.docker.com)  
2. Confirm email; pick username (planned image: **`bjorngluck/piherder`** — username must own that namespace).  
3. **Account Settings → Security → New Access Token**
   - Description: `piherder-publish`
   - Permissions: **Read, Write, Delete** (or Read & Write)
   - Copy the token once (treat like a password)
4. **Create repository** (if it does not exist):
   - Name: `piherder`
   - Visibility: **Public** (matches public GitHub; software is **MIT**)
   - Short description: e.g. *Self-hosted Raspberry Pi / Linux fleet manager (backups, patch, Docker, templates)*
   - Full description: link to GitHub + docs:

     ```text
     https://github.com/bjorngluck/piherder
     Docs: https://piherder-docs.hacknow.info/
     License: MIT
     ```

5. On the build machine:

   ```bash
   docker login -u bjorngluck
   # password = Access Token (not your Hub password)
   ```

### Optional: GHCR instead of / in addition to Hub

```bash
echo "$GITHUB_TOKEN" | docker login ghcr.io -u bjorngluck --password-stdin
# image: ghcr.io/bjorngluck/piherder
```

---

## 2. Image names & tags

| Registry | Image |
|----------|--------|
| Docker Hub | `bjorngluck/piherder` |
| GHCR | `ghcr.io/bjorngluck/piherder` |

| Tag | Meaning |
|-----|---------|
| `1.9.0` | Immutable release (match git tag `v1.9.0`) |
| `1.9` | Rolling minor |
| `1.8.1` | Prior patch (still valid) |
| `1.8.0` | Prior 1.8 pin (still valid) |
| `1.8` | Rolling minor |
| `1.7.0` | Prior 1.7 pin (still valid) |
| `1.7` | Prior rolling minor |
| `1.6.0` | Prior 1.6 pin (still valid) |
| `1.6` | Prior rolling minor |
| `1.5.0` | Prior 1.5 pin (still valid) |
| `1.5` | Prior rolling minor |
| `1.4.0` | Prior 1.4 pin (still valid) |
| `1.4` | Prior rolling minor |
| `1.3.0` | Prior 1.3 pin (still valid) |
| `1.3` | Prior rolling minor |
| `1.2.0` | Prior 1.2 pin (still valid) |
| `1.2` | Prior rolling minor |
| `1.1.1` | Prior 1.1 pin (still valid) |
| `1.1.0` | Prior 1.1 pin (still valid) |
| `1.1` | Prior rolling minor |
| `1.0` | Prior production minor (optional pin) |
| `0.9.0` | Prior line (historical) |
| `0.9` | Optional rolling minor |
| `latest` | Current stable RC/release |
| `main` / `*-dev` | Optional CI/dev only — avoid as default for operators |

---

## 3. Multi-arch build & push

Arm64 matters for Raspberry Pi hosts running the herder itself.

```bash
# From repo root, after docker login
export IMAGE=bjorngluck/piherder
export VERSION=1.9.0   # match release

docker buildx create --use --name piherder-builder --driver docker-container 2>/dev/null || true
docker buildx use piherder-builder
docker buildx inspect --bootstrap
# On arm64 hosts: ensure QEMU for amd64
# docker run --privileged --rm tonistiigi/binfmt --install all

docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t "${IMAGE}:${VERSION}" \
  -t "${IMAGE}:1.9" \
  -t "${IMAGE}:latest" \
  --push \
  .
```

Single-arch test (local only):

```bash
docker build -t bjorngluck/piherder:local .
```

---

## 4. Compose with a published image

Official `docker-compose.yml` already uses:

```yaml
image: ${PIHERDER_IMAGE:-bjorngluck/piherder:latest}
```

for `web` and `celery-worker` when not building locally. Keep the same env vars and volumes.  
Install docs: https://piherder-docs.hacknow.info/getting-started/install/

To develop against local source again, temporarily restore `build: .` or point `PIHERDER_IMAGE` at a locally tagged build.

---

## Version pull request

Open it with the Grok GitHub connector (`github__create_pull_request`), not `gh`. Steps and the “connector not attached” case: [CONTRIBUTING.md](../CONTRIBUTING.md#opening-a-version-pull-request-maintainer). Body file is `docs/PR_vN.md`. Leave it a draft until `docs/QA_vN.md` stage gates are closed. Merge, tag, and this Hub checklist come after that.

## 5. Checklist before a release push

- [x] Multi-arch `docker buildx` push to Docker Hub (`1.0.0` / `1.0` / `latest`)  
- [x] Hardened `.dockerignore` (no backups/certs/local data/git)  
- [x] `pyproject.toml` version matches image tag  
- [x] `pytest` unit pack green (fail-under 55; v1.0 suites)  
- [x] Manual smoke: auth recovery, trusted device, avatar, fleet surfaces (operator freeze)  
- [x] Git tag + [RELEASE_v1.0.0.md](RELEASE_v1.0.0.md)  
- [x] Hub public repo + docs/GitHub links  
- [ ] Optional: GitHub Release UI notes + GHCR mirror  
- [x] [SECURITY.md](../SECURITY.md) still accurate  

---

## 6. Secrets (never commit)

| Secret | Where |
|--------|--------|
| Docker Hub access token | Local `docker login` or CI secret `DOCKERHUB_TOKEN` |
| Hub username | `DOCKERHUB_USERNAME` |

Do **not** put Hub passwords in the git repo or wiki.

---

## GitHub Actions (later)

Optional CI job on tag `v*`:

1. `docker/login-action` with Hub secrets  
2. `docker/build-push-action` with `platforms: linux/amd64,linux/arm64`  
3. Tags from git tag  

Add when account + token exist and first manual push has worked once.


---

## v1.12.1 publish checklist (maintainer)

- [x] `APP_VERSION` / `pyproject.toml` = `1.12.1`
- [x] [RELEASE_v1.12.1.md](RELEASE_v1.12.1.md) published with tag `v1.12.1`
- [x] Merge `release/1.12.1` → `main` · git tag `v1.12.1`
- [x] Multi-arch push: `1.12.1` / `1.12` / `latest` (amd64 + arm64) · digest `sha256:4c88b673dfa9d94cf275487c3a6303d9113f7667c9cb43349d04c08c11d14a21`
- [x] Pin `1.12.0` left on the previous patch (`sha256:3e0cf9c438b75500e64aebc5eb80fc89c640ae24bf18190ed2a950c40dd77f5e`). Pin `1.11.0` left on that patch. `1.11.1` / `1.11` are `sha256:679c1edd771592ca09958675998d6da4b86a36e0cb92632f8208126a71d675f4`. Pin `1.10.0` left on that patch. `1.10.1` / `1.10` are `sha256:bb8e5c7e7ae019acd3ed645149b43268fc7529ddc7880f34f0aa3df946625da3`

## v1.12.0 publish checklist (maintainer)

- [x] `APP_VERSION` / `pyproject.toml` = `1.12.0`
- [x] [RELEASE_v1.12.0.md](RELEASE_v1.12.0.md) published with tag `v1.12.0`
- [x] Merge `v1.12.0-dev` → `main` · git tag `v1.12.0`
- [x] Multi-arch push: `1.12.0` / `1.12` / `latest` (amd64 + arm64) · digest `sha256:3e0cf9c438b75500e64aebc5eb80fc89c640ae24bf18190ed2a950c40dd77f5e`
- [x] Pin `1.11.0` / `1.11` left on the previous image (`sha256:5b1a0ec8cfa5e2da26a486c5bc0f6d400ec86a8285e6eb9c2bbe64cfd30671b7`)

## v1.11.0 publish checklist (maintainer)

- [x] `APP_VERSION` / `pyproject.toml` = `1.11.0`
- [x] [RELEASE_v1.11.0.md](RELEASE_v1.11.0.md) published with tag `v1.11.0`
- [x] Merge `v1.11.0-dev` → `main` · git tag `v1.11.0`
- [x] Multi-arch push: `1.11.0` / `1.11` / `latest` (amd64 + arm64) · digest `sha256:5b1a0ec8cfa5e2da26a486c5bc0f6d400ec86a8285e6eb9c2bbe64cfd30671b7`
- [x] Pin `1.10.0` / `1.10` left on the previous image (`sha256:0a1286cb0864e153ea1af6ba8b458175da051c8a54fc98d701539c08dcd99d04`)

## v1.10.0 publish checklist (maintainer)

- [x] `APP_VERSION` / `pyproject.toml` = `1.10.0`
- [x] [RELEASE_v1.10.0.md](RELEASE_v1.10.0.md) published with tag `v1.10.0`
- [x] Merge `v1.10.0-dev` → `main` · git tag `v1.10.0`
- [x] Multi-arch push: `1.10.0` / `1.10` / `latest` (amd64 + arm64) · digest `sha256:0a1286cb0864e153ea1af6ba8b458175da051c8a54fc98d701539c08dcd99d04`
- [x] Pin `1.9.0` / `1.9` left on the previous image (`sha256:8519ad53e7d0ad0636164966bb876c4774f76b10101bb3c1a74dc6b2d0945472`)

## v1.8.1 publish checklist (maintainer)

- [x] `APP_VERSION` / `pyproject.toml` = `1.8.1`
- [x] [RELEASE_v1.8.1.md](RELEASE_v1.8.1.md) published with tag `v1.8.1`
- [x] Multi-arch push: `1.8.1` / `1.8` / `latest` (amd64 + arm64) · digest `sha256:289add1ce903c9cedf1bcff6a14b9d8e865284c2db22b17a99ea399693079f9a`
- [x] Pin `1.8.0` left in place (`sha256:8ce50bbce758e622a996cd58557b0846e03cb02613b09471405222df620c2e89`)

## v1.8.0 publish checklist (maintainer)

- [x] `APP_VERSION` / `pyproject.toml` = `1.8.0`
- [x] [RELEASE_v1.8.0.md](RELEASE_v1.8.0.md) finalized and published
- [x] Merge `v1.8.0-dev` → `main` · git tag `v1.8.0`
- [x] Multi-arch push: `1.8.0` (amd64 + arm64) · digest `sha256:8ce50bbce758e622a996cd58557b0846e03cb02613b09471405222df620c2e89`. Rolling tags `1.8` and `latest` moved to **1.8.1**
- [x] Pins `1.7.0` / `1.7` left in place (`sha256:174cb1313f6717d323211c8c899b30240e97f5097bd35770f7a6c4555de95270`)

### Prior: v1.7.0

- [x] `APP_VERSION` / `pyproject.toml` = `1.7.0`
- [x] [RELEASE_v1.7.0.md](RELEASE_v1.7.0.md) finalized
- [x] Merge `v1.7.0-dev` → `main` · git tag `v1.7.0`
- [x] Multi-arch push: `1.7.0` / `1.7` / `latest` (amd64 + arm64) · digest `sha256:174cb1313f6717d323211c8c899b30240e97f5097bd35770f7a6c4555de95270`

## v1.6.0 publish checklist (maintainer)

- [x] `APP_VERSION` / `pyproject.toml` = `1.6.0`
- [x] [RELEASE_v1.6.0.md](RELEASE_v1.6.0.md) finalized
- [x] Merge `v1.6.0-dev` → `main` · git tag `v1.6.0`
- [x] Multi-arch push: `1.6.0` / `1.6` / `latest` (amd64 + arm64) · digest `sha256:cdf88c70099f78830943e6529f05eff1b83bb5565e7b12f71ebf0877c7b018a8`

### Prior: v1.5.0

- [x] `APP_VERSION` / `pyproject.toml` = `1.5.0`
- [x] [RELEASE_v1.5.0.md](RELEASE_v1.5.0.md) finalized
- [x] Merge `v1.5.0-dev` → `main` · git tag `v1.5.0`
- [x] Multi-arch push: `1.5.0` / `1.5` / `latest` (amd64 + arm64) · digest `sha256:98cf929a6577b84ca03c5f8145f7cf24021ed56176a986a314f3b3cb59145949`

### Prior: v1.4.0

- [x] `APP_VERSION` / `pyproject.toml` = `1.4.0`
- [x] [RELEASE_v1.4.0.md](RELEASE_v1.4.0.md) finalized · Status **Tagged**
- [x] Merge `v1.4.0-dev` → `main` · git tag `v1.4.0`
- [x] Multi-arch push: `1.4.0` / `1.4` / `latest` (amd64 + arm64) · digest `sha256:ec7395f46461aa794c7f4a59370de5512d85839beb5f7eceb59d7be39cfbb210`

### Prior: v1.3.0

- [x] `APP_VERSION` / `pyproject.toml` = `1.3.0`
- [x] [RELEASE_v1.3.0.md](RELEASE_v1.3.0.md) finalized · Status **Tagged**
- [x] Merge `v1.3.0-dev` → `main` · git tag `v1.3.0`
- [x] Multi-arch push: `1.3.0` / `1.3` / `latest` (amd64 + arm64) · digest `sha256:79dcb78849dd89b5fe909bc892d732c1eed057238cba220d71d98c315c3cb20d`

### Prior: v1.2.0

- [x] `APP_VERSION` / `pyproject.toml` = `1.2.0`
- [x] [RELEASE_v1.2.0.md](RELEASE_v1.2.0.md) finalized · Status **Tagged**
- [x] Multi-arch push: `1.2.0` / `1.2` / `latest` (amd64 + arm64) · digest `sha256:e7e3b2a46b899961bb9c6336a53e8133ff39534e945242d165af2a035302aa98`
- [x] Git tag `v1.2.0`

### Prior: v1.1.1

- [x] `pyproject.toml` = `1.1.1`
- [x] [RELEASE_v1.1.1.md](RELEASE_v1.1.1.md) finalized · Status **Tagged**
- [x] Fix: `run_in_threadpool` import in `server_ssh.py`
- [x] Multi-arch push: `1.1.1` / `1.1` / `latest` (amd64 + arm64) · digest `sha256:5a769302e8285d997438740a469284c6fa51f507868515d2e00bb3cd14701349`
- [x] Git tag `v1.1.1`

### Prior: v1.1.0

- [x] `APP_VERSION` / `pyproject.toml` = `1.1.0`
- [x] [RELEASE_v1.1.0.md](RELEASE_v1.1.0.md) finalized · Status **Tagged**
- [x] Unit / Docs / E2E green (PR #1 + `main` merge)
- [x] Multi-arch push: `1.1.0` / `1.1` / `latest` (amd64 + arm64) · digest `sha256:7256a9cea6ba403b33c28dd74d7176c3c6e890850419efd70e7b7fb02ad725c1`
- [x] Git tag `v1.1.0`

### Prior: v1.0.0

- [x] Tagged and published (`1.0.0` / `1.0` / `latest` at the time)