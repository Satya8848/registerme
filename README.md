# RegisterMe

A user registration app used as a hands-on DevOps project: **4 Docker containers → Kubernetes (kind) → CI/CD with GitHub Actions + Argo CD (GitOps) → load testing with Locust → monitoring with Prometheus + Grafana**, all driven from a local **Control Panel UI**.

```mermaid
flowchart LR
  dev[git push] --> gha[GitHub Actions<br/>lint · tests · smoke test]
  gha --> ghcr[(GHCR images<br/>tag = commit sha)]
  gha --> bump[commit new tag<br/>to k8s/base]
  bump --> argo[Argo CD<br/>in cluster]
  argo --> k8s
  subgraph k8s [kind cluster · namespace registerme]
    ing[ingress-nginx] --> fe[frontend · React + nginx]
    ing --> be[backend · FastAPI<br/>HPA 2→8 pods]
    fe --> be
    be --> pg[(PostgreSQL<br/>StatefulSet + PVC)]
    be --> rd[(Redis)]
  end
  locust[Locust UI] --> be
  prom[Prometheus] -. scrapes /metrics .-> be
  prom --> graf[Grafana]
```

## What's inside

| Path | What |
|---|---|
| `backend/` | FastAPI API: `POST /api/register`, `GET /api/users`, `/health`, `/ready`, `/metrics`. bcrypt hashing, Redis rate limit + cache, pytest suite |
| `frontend/` | React (Vite) registration form, served by unprivileged nginx which proxies `/api` |
| `docker-compose.yml` | All 4 containers locally on http://localhost:8070 |
| `k8s/base/` | Namespace, ConfigMap, Postgres StatefulSet, Redis, backend Deployment + HPA, frontend, Ingress (Kustomize) |
| `k8s/overlays/local/` | Same app using images built on your laptop (`kind load`) |
| `k8s/argocd/` | Argo CD Application (auto-sync, prune, self-heal) + UI ingress |
| `k8s/monitoring/` | kube-prometheus-stack values, ServiceMonitor, Grafana dashboard |
| `k8s/loadtest/`, `loadtest/` | Locust in the cluster with its web UI |
| `.github/workflows/pipeline.yml` | CI + CD pipeline |
| `scripts/` | One script per step. Every Control Panel button runs one of these |
| `control-panel/` | Local UI: run steps as tracked jobs, live logs, tracebacks, retry, cluster view, CI/CD view, config editor |

## Quick start

```bash
git clone https://github.com/Satya8848/registerme.git && cd registerme
control-panel/run.sh          # → open http://localhost:7070
```

Then go top to bottom in the **Pipeline** tab:

1. **Check tools** → **Install kubectl / kind / helm**
2. **Start 4 containers** → http://localhost:8070 (Docker Compose)
3. **Create kind cluster** (3 nodes + ingress + metrics-server)
4. **Build images → load into kind** → **Deploy & track rollout** → http://localhost
5. **Install Prometheus + Grafana** → http://grafana.localtest.me (admin / registerme)
6. **Install Argo CD** → http://argocd.localtest.me. From now on `git push` = deploy
7. **Start Locust** → http://locust.localtest.me. Ramp to 200–500 users and watch the HPA scale in the **Cluster** tab and Grafana

`*.localtest.me` is public DNS that always resolves to 127.0.0.1, so no `/etc/hosts` edits are needed.

## Control Panel

| Tab | What you can do |
|---|---|
| **Pipeline** | Run each step. See the script source before running. Last status, retry, links to the app/UIs |
| **Jobs** | History of every run with full logs, duration, exit code. Retry / cancel. Toast when a job finishes |
| **Cluster** | Live rollout tracking (ready/updated per workload), HPA current → desired and CPU vs target, pods with restarts and failure reasons (`CrashLoopBackOff`, `ImagePullBackOff`…), pod logs / crashed-container logs / describe, warning events, restart and rollback buttons |
| **CI/CD** | GitHub Actions runs with **Failed log** and **Rerun failed**, Argo CD sync/health per resource |
| **Config** | Edit ConfigMap values and HPA min/max/CPU target in a form, or edit any manifest in the raw editor. YAML/JSON/Python is validated before saving, each save is backed up, then **Apply to cluster** or **Commit & push** |

When a step fails, the job shows a **traceback**: the failing command, the script call stack, and automatic Kubernetes diagnostics (not-ready pods, their events, current and previous container logs, warning events).

The panel binds to `127.0.0.1` only. It is a developer tool and is never deployed.

## CI/CD

| Stage | Runs on | Does |
|---|---|---|
| `backend-test` | every PR/push | ruff lint + format check, pytest |
| `frontend-build` | every PR/push | `npm ci`, `vite build` |
| `smoke-test` | every PR/push | `docker compose up`, registers a user through the frontend proxy |
| `publish` | push to main | builds both images, pushes `ghcr.io/satya8848/registerme-*:{sha,latest}`, Trivy scan |
| `deploy` | push to main | commits the new sha into `k8s/base/kustomization.yaml` → Argo CD rolls it out |

**One-time step after the first publish:** GHCR packages start private. Make both public so kind can pull them without credentials:
`https://github.com/users/Satya8848/packages/container/registerme-backend/settings` (same for `registerme-frontend`) → *Change visibility → Public*. The **Check GHCR images are public** button verifies this.

## Design decisions (interview notes)

- **GitOps instead of `kubectl` in CI.** CI never holds cluster credentials. Argo CD pulls from git, so git is the audit log and a rollback is a `git revert`.
- **HPA on CPU with bcrypt as real CPU load.** Registration is deliberately CPU-bound, so load tests visibly trigger scaling. `requests.cpu` is what the HPA percentage is measured against.
- **Readiness ≠ liveness.** `/ready` checks the database, so traffic stops when the DB is down. `/health` stays cheap, so pods aren't killed for a DB outage.
- **Zero-downtime rollouts:** `maxUnavailable: 0`, `maxSurge: 1`, plus readiness probes.
- **Security basics:** non-root containers, read-only root FS for the backend, secrets created at deploy time (never in git), Trivy scan in CI.
- **Kustomize base + overlay:** the same manifests serve the GitOps path (GHCR images) and the laptop path (locally built images).
- **Known trade-off:** ingress-nginx is used because it's the simplest kind setup. The upstream project was retired in 2026, so a production cluster would move to the Gateway API (e.g. Envoy Gateway).

## Run without the panel

Every step is a plain script, for example:

```bash
scripts/20-cluster-create.sh
scripts/30-build-load.sh
scripts/31-deploy-local.sh
scripts/34-scale.sh 3 10
```
