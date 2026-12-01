"""RegisterMe DevOps Control Panel.

A local web UI that runs the step scripts in ../scripts as tracked jobs
(live logs, status, duration, traceback on failure, retry/cancel), shows live
cluster state, GitHub Actions + Argo CD status, and edits config files.

Run:  control-panel/run.sh   then open http://localhost:7070
It binds to 127.0.0.1 only. It is a developer tool, never deploy it.
"""

from __future__ import annotations

import asyncio
import calendar
import difflib
import json
import os
import re
import shutil
import signal
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DATA = Path(__file__).resolve().parent / ".data"
LOGS = DATA / "logs"
BACKUPS = DATA / "backups"
JOBS_FILE = DATA / "jobs.json"
NS = "registerme"
ENV = {**os.environ, "PATH": f"{Path.home()}/.local/bin:{os.environ.get('PATH', '')}", "TERM": "dumb"}

for d in (LOGS, BACKUPS):
    d.mkdir(parents=True, exist_ok=True)

DEPLOYMENTS = ["backend", "frontend", "redis", "postgres"]

# --------------------------------------------------------------------------- steps

STEPS: list[dict] = [
    {"id": "check-tools", "group": "0 · Setup", "label": "Check tools", "script": "00-check-tools.sh",
     "help": "Lists docker, kubectl, kind, helm, gh, git and whether Docker is running."},
    {"id": "install-tools", "group": "0 · Setup", "label": "Install kubectl / kind / helm", "script": "01-install-tools.sh",
     "help": "Downloads the three binaries into ~/.local/bin (no sudo)."},
    {"id": "compose-up", "group": "1 · Local with Docker Compose", "label": "Start 4 containers", "script": "10-compose-up.sh",
     "link": "http://localhost:8070", "help": "docker compose up --build: postgres, redis, backend, frontend."},
    {"id": "compose-down", "group": "1 · Local with Docker Compose", "label": "Stop containers", "script": "11-compose-down.sh"},
    {"id": "cluster-create", "group": "2 · Kubernetes cluster", "label": "Create kind cluster", "script": "20-cluster-create.sh",
     "help": "3 nodes + ingress-nginx + metrics-server. First run takes a few minutes."},
    {"id": "cluster-delete", "group": "2 · Kubernetes cluster", "label": "Delete cluster", "script": "21-cluster-delete.sh",
     "danger": "This deletes the whole cluster, including the database data."},
    {"id": "build-load", "group": "3 · Build & deploy", "label": "Build images → load into kind", "script": "30-build-load.sh"},
    {"id": "deploy-local", "group": "3 · Build & deploy", "label": "Deploy & track rollout", "script": "31-deploy-local.sh",
     "link": "http://localhost", "help": "kubectl apply -k, then waits until every pod is ready."},
    {"id": "status", "group": "3 · Build & deploy", "label": "Cluster status", "script": "32-status.sh"},
    {"id": "logs", "group": "3 · Build & deploy", "label": "Backend logs", "script": "33-logs.sh"},
    {"id": "scale", "group": "3 · Build & deploy", "label": "Set autoscaler min / max", "script": "34-scale.sh",
     "args": [{"name": "min", "type": "int", "default": 2}, {"name": "max", "type": "int", "default": 8}]},
    {"id": "rollback", "group": "3 · Build & deploy", "label": "Rollback a deployment", "script": "35-rollback.sh",
     "args": [{"name": "deployment", "type": "choice", "choices": ["backend", "frontend"], "default": "backend"}],
     "danger": "Roll back to the previous revision?"},
    {"id": "apply-config", "group": "3 · Build & deploy", "label": "Apply config changes", "script": "40-apply-config.sh",
     "help": "Shows kubectl diff, applies, restarts backend, tracks rollout."},
    {"id": "monitoring", "group": "4 · Observe", "label": "Install Prometheus + Grafana", "script": "45-monitoring-install.sh",
     "link": "http://grafana.localtest.me"},
    {"id": "git-push", "group": "5 · CI/CD (GitOps)", "label": "Commit & push", "script": "50-git-push.sh",
     "args": [{"name": "message", "type": "text", "default": "update from control panel"}],
     "help": "Push triggers GitHub Actions: test → build → push to GHCR → bump tag → Argo CD deploys."},
    {"id": "ci-runs", "group": "5 · CI/CD (GitOps)", "label": "List Actions runs", "script": "51-ci-runs.sh"},
    {"id": "ghcr-check", "group": "5 · CI/CD (GitOps)", "label": "Check GHCR images are public", "script": "54-ghcr-check.sh"},
    {"id": "argocd-install", "group": "5 · CI/CD (GitOps)", "label": "Install Argo CD", "script": "55-argocd-install.sh",
     "link": "http://argocd.localtest.me"},
    {"id": "argocd-status", "group": "5 · CI/CD (GitOps)", "label": "Argo CD sync status", "script": "56-argocd-status.sh"},
    {"id": "loadtest-start", "group": "6 · Load test", "label": "Start Locust", "script": "60-loadtest-start.sh",
     "link": "http://locust.localtest.me"},
    {"id": "loadtest-stop", "group": "6 · Load test", "label": "Stop Locust", "script": "61-loadtest-stop.sh"},
    # Hidden steps: started from the Cluster and CI/CD tabs.
    {"id": "restart", "hidden": True, "label": "Restart", "script": "36-restart.sh",
     "args": [{"name": "deployment", "type": "choice", "choices": DEPLOYMENTS + ["locust"]}]},
    {"id": "ci-failed-log", "hidden": True, "label": "CI failed log", "script": "52-ci-failed-log.sh",
     "args": [{"name": "run_id", "type": "digits"}]},
    {"id": "ci-rerun", "hidden": True, "label": "CI rerun failed jobs", "script": "53-ci-rerun.sh",
     "args": [{"name": "run_id", "type": "digits"}]},
]
STEP_BY_ID = {s["id"]: s for s in STEPS}


def validate_args(step: dict, given: dict) -> list[str]:
    out = []
    for spec in step.get("args", []):
        raw = given.get(spec["name"], spec.get("default"))
        if raw is None or str(raw).strip() == "":
            raise HTTPException(400, f"missing argument: {spec['name']}")
        value = str(raw).strip()
        kind = spec["type"]
        if kind == "int" and not re.fullmatch(r"\d{1,3}", value):
            raise HTTPException(400, f"{spec['name']} must be a number")
        if kind == "digits" and not re.fullmatch(r"\d{1,20}", value):
            raise HTTPException(400, f"{spec['name']} must be digits")
        if kind == "choice" and value not in spec["choices"]:
            raise HTTPException(400, f"{spec['name']} must be one of {spec['choices']}")
        if kind == "text" and len(value) > 200:
            raise HTTPException(400, f"{spec['name']} is too long")
        out.append(value)
    return out


# --------------------------------------------------------------------------- jobs


@dataclass
class Job:
    id: str
    step_id: str
    label: str
    command: str
    args: list[str]
    status: str = "running"  # running | success | failed | cancelled | interrupted
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    exit_code: int | None = None
    traceback: list[str] = field(default_factory=list)
    retry_of: str | None = None
    pid: int | None = None

    @property
    def log_path(self) -> Path:
        return LOGS / f"{self.id}.log"

    def public(self) -> dict:
        data = asdict(self)
        data.pop("pid")
        end = self.finished_at or time.time()
        data["duration"] = round(end - self.started_at, 1)
        return data


class JobManager:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self.procs: dict[str, asyncio.subprocess.Process] = {}
        self._load()

    def _load(self) -> None:
        if not JOBS_FILE.exists():
            return
        for raw in json.loads(JOBS_FILE.read_text()):
            raw.pop("duration", None)
            job = Job(**{k: v for k, v in raw.items() if k in Job.__dataclass_fields__})
            if job.status == "running":  # the panel was stopped while this ran
                job.status, job.finished_at = "interrupted", job.finished_at or time.time()
            self.jobs[job.id] = job

    def _save(self) -> None:
        recent = sorted(self.jobs.values(), key=lambda j: j.started_at)[-300:]
        JOBS_FILE.write_text(json.dumps([asdict(j) for j in recent], indent=1))

    def running_for(self, step_id: str) -> Job | None:
        return next((j for j in self.jobs.values() if j.step_id == step_id and j.status == "running"), None)

    async def start(self, step_id: str, args: list[str], retry_of: str | None = None) -> Job:
        step = STEP_BY_ID[step_id]
        if busy := self.running_for(step_id):
            raise HTTPException(409, f"'{step['label']}' is already running (job {busy.id})")
        script = SCRIPTS / step["script"]
        command = " ".join([f"scripts/{step['script']}", *[json.dumps(a) if " " in a else a for a in args]])
        job = Job(id=uuid.uuid4().hex[:8], step_id=step_id, label=step["label"], command=command,
                  args=args, retry_of=retry_of)
        job.log_path.write_text(f"# {command}\n# started {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        proc = await asyncio.create_subprocess_exec(
            "bash", str(script), *args, cwd=ROOT, env=ENV,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True,
        )
        job.pid = proc.pid
        self.jobs[job.id] = job
        self.procs[job.id] = proc
        self._save()
        asyncio.create_task(self._follow(job, proc))
        return job

    async def _follow(self, job: Job, proc: asyncio.subprocess.Process) -> None:
        with job.log_path.open("a", buffering=1) as log:
            assert proc.stdout
            async for raw in proc.stdout:
                log.write(raw.decode(errors="replace").replace("\r", ""))
        code = await proc.wait()
        self.procs.pop(job.id, None)
        job.exit_code, job.finished_at = code, time.time()
        if job.status == "cancelled":
            pass
        elif code == 0:
            job.status = "success"
        else:
            job.status = "failed"
            job.traceback = self._traceback(job)
        with job.log_path.open("a") as log:
            log.write(f"\n# finished: {job.status} (exit {code}) in {job.public()['duration']}s\n")
        self._save()

    @staticmethod
    def _traceback(job: Job) -> list[str]:
        """Failure summary: the '!!' lines our scripts print, else the last 25 lines."""
        lines = job.log_path.read_text(errors="replace").splitlines()
        marked = [ln for ln in lines if ln.startswith("!!")]
        tail = [ln for ln in lines[-25:] if not ln.startswith("#")]
        return marked or tail

    def cancel(self, job_id: str) -> Job:
        job = self.get(job_id)
        proc = self.procs.get(job_id)
        if job.status != "running" or not proc:
            raise HTTPException(409, "job is not running")
        job.status = "cancelled"
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        return job

    def get(self, job_id: str) -> Job:
        if job_id not in self.jobs:
            raise HTTPException(404, "job not found")
        return self.jobs[job_id]


jobs = JobManager()

# --------------------------------------------------------------------------- helpers


def sh(*cmd: str, timeout: int = 10) -> tuple[int, str]:
    try:
        res = subprocess.run(cmd, cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=timeout)
        return res.returncode, (res.stdout or "") + (res.stderr or "")
    except FileNotFoundError:
        return 127, f"{cmd[0]}: not installed"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s: {' '.join(cmd)}"


def kube_json(*args: str) -> dict | None:
    code, out = sh("kubectl", *args, "-o", "json", "--request-timeout=6s")
    if code != 0:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def age(ts: str | None) -> str:
    if not ts:
        return ""
    secs = max(0, int(time.time() - calendar.timegm(time.strptime(ts[:19] + "Z", "%Y-%m-%dT%H:%M:%SZ"))))
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if secs >= size:
            return f"{secs // size}{unit}"
    return f"{secs}s"


_status_cache: dict = {"at": 0.0, "data": None}

# --------------------------------------------------------------------------- app

app = FastAPI(title="RegisterMe Control Panel")
STATIC = Path(__file__).resolve().parent / "static"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/steps")
def list_steps():
    return [{k: v for k, v in s.items() if k != "script"} | {"script": f"scripts/{s['script']}"} for s in STEPS]


@app.get("/api/steps/{step_id}/source")
def step_source(step_id: str):
    step = STEP_BY_ID.get(step_id) or {}
    if not step:
        raise HTTPException(404, "unknown step")
    return {"path": f"scripts/{step['script']}", "source": (SCRIPTS / step["script"]).read_text()}


class RunRequest(BaseModel):
    step_id: str
    args: dict = {}


@app.post("/api/jobs")
async def run_job(req: RunRequest):
    step = STEP_BY_ID.get(req.step_id)
    if not step:
        raise HTTPException(404, "unknown step")
    job = await jobs.start(req.step_id, validate_args(step, req.args))
    return job.public()


@app.get("/api/jobs")
def list_jobs():
    return [j.public() for j in sorted(jobs.jobs.values(), key=lambda j: j.started_at, reverse=True)[:150]]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    return jobs.get(job_id).public()


@app.get("/api/jobs/{job_id}/log")
def job_log(job_id: str, offset: int = 0):
    job = jobs.get(job_id)
    lines = job.log_path.read_text(errors="replace").splitlines() if job.log_path.exists() else []
    return {"job": job.public(), "lines": lines[offset:], "next": len(lines)}


@app.post("/api/jobs/{job_id}/retry")
async def retry_job(job_id: str):
    old = jobs.get(job_id)
    job = await jobs.start(old.step_id, old.args, retry_of=old.id)
    return job.public()


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    return jobs.cancel(job_id).public()


@app.get("/api/status")
def status():
    if time.time() - _status_cache["at"] < 4 and _status_cache["data"]:
        return _status_cache["data"]
    tools = {t: bool(shutil.which(t, path=ENV["PATH"])) for t in ("docker", "kubectl", "kind", "helm", "gh", "git")}
    docker_ok = sh("docker", "info", "--format", "{{.ServerVersion}}", timeout=5)[0] == 0
    cluster = tools["kind"] and "registerme" in sh("kind", "get", "clusters", timeout=5)[1].split()
    compose = docker_ok and "running" in sh("docker", "compose", "ps", "--format", "{{.State}}", timeout=5)[1]
    argocd = cluster and sh("kubectl", "get", "ns", "argocd", "--request-timeout=4s")[0] == 0
    monitoring = cluster and sh("kubectl", "get", "ns", "monitoring", "--request-timeout=4s")[0] == 0
    code, remote = sh("git", "remote", "get-url", "origin") if tools["git"] else (1, "")
    remote = remote.strip() if code == 0 else ""
    data = {"tools": tools, "docker": docker_ok, "cluster": cluster, "compose": compose,
            "argocd": argocd, "monitoring": monitoring, "remote": remote,
            "running": [j.public() for j in jobs.jobs.values() if j.status == "running"]}
    _status_cache.update(at=time.time(), data=data)
    return data


# ----- cluster view


def workload_state(obj: dict) -> dict:
    spec, st = obj.get("spec", {}), obj.get("status", {})
    desired = spec.get("replicas", 1)
    ready = st.get("readyReplicas", 0)
    updated = st.get("updatedReplicas", st.get("currentReplicas", 0))
    stale = obj["metadata"].get("generation", 0) > st.get("observedGeneration", 0)
    conds = {c["type"]: c for c in st.get("conditions", [])}
    progressing = conds.get("Progressing", {})
    if progressing.get("reason") == "ProgressDeadlineExceeded":
        state = "Failed"
    elif ready >= desired and updated >= desired and not stale and st.get("replicas", desired) <= desired:
        state = "Healthy"
    else:
        state = "Rolling out"
    container = obj["spec"]["template"]["spec"]["containers"][0]
    return {"kind": obj["kind"], "name": obj["metadata"]["name"], "desired": desired, "ready": ready,
            "updated": updated, "image": container["image"], "state": state,
            "message": progressing.get("message", "")}


@app.get("/api/cluster")
def cluster():
    if not shutil.which("kubectl", path=ENV["PATH"]):
        return {"error": "kubectl is not installed. Run 'Install kubectl / kind / helm'."}
    workloads = kube_json("get", "deploy,statefulset", "-n", NS)
    if workloads is None:
        return {"error": "Cluster not reachable. Run 'Create kind cluster' (and Docker must be running)."}
    pods = kube_json("get", "pods", "-n", NS) or {"items": []}
    hpas = kube_json("get", "hpa", "-n", NS) or {"items": []}
    events = kube_json("get", "events", "-n", NS) or {"items": []}
    nodes = kube_json("get", "nodes") or {"items": []}
    _, top = sh("kubectl", "top", "pods", "-n", NS, "--no-headers", "--request-timeout=5s")
    usage = {}
    for line in top.splitlines():
        parts = line.split()
        if len(parts) == 3:
            usage[parts[0]] = {"cpu": parts[1], "memory": parts[2]}

    pod_rows = []
    for p in pods["items"]:
        statuses = p["status"].get("containerStatuses", [])
        reason = ""
        for cs in statuses:
            waiting = cs.get("state", {}).get("waiting")
            terminated = cs.get("lastState", {}).get("terminated")
            if waiting:
                reason = waiting.get("reason", "")
            elif terminated and not reason and cs.get("restartCount"):
                reason = f"last exit: {terminated.get('reason')} ({terminated.get('exitCode')})"
        name = p["metadata"]["name"]
        pod_rows.append({
            "name": name, "app": p["metadata"].get("labels", {}).get("app", ""),
            "phase": "Terminating" if p["metadata"].get("deletionTimestamp") else p["status"].get("phase"),
            "ready": f"{sum(1 for c in statuses if c.get('ready'))}/{len(p['spec']['containers'])}",
            "restarts": sum(c.get("restartCount", 0) for c in statuses),
            "reason": reason, "node": p["spec"].get("nodeName", ""),
            "age": age(p["metadata"].get("creationTimestamp")), **usage.get(name, {}),
        })

    hpa_rows = []
    for h in hpas["items"]:
        cur = h.get("status", {}).get("currentMetrics") or []
        cpu = next((m["resource"]["current"].get("averageUtilization") for m in cur
                    if m.get("type") == "Resource"), None)
        target = next((m["resource"]["target"].get("averageUtilization") for m in h["spec"].get("metrics", [])), None)
        hpa_rows.append({"name": h["metadata"]["name"], "min": h["spec"].get("minReplicas"),
                         "max": h["spec"]["maxReplicas"], "current": h["status"].get("currentReplicas"),
                         "desired": h["status"].get("desiredReplicas"), "cpu": cpu, "target": target})

    ev = sorted(events["items"], key=lambda e: e.get("lastTimestamp") or e.get("eventTime") or "", reverse=True)
    event_rows = [{"type": e.get("type"), "reason": e.get("reason"), "object": f"{e['involvedObject']['kind']}/"
                   f"{e['involvedObject']['name']}", "message": e.get("message", ""), "count": e.get("count", 1),
                   "age": age(e.get("lastTimestamp") or e.get("eventTime"))} for e in ev[:25]]

    node_rows = [{"name": n["metadata"]["name"],
                  "ready": next((c["status"] for c in n["status"]["conditions"] if c["type"] == "Ready"), "?"),
                  "role": "control-plane" if "node-role.kubernetes.io/control-plane" in n["metadata"]["labels"]
                  else "worker"} for n in nodes["items"]]

    return {"workloads": [workload_state(w) for w in workloads["items"]], "pods": pod_rows, "hpa": hpa_rows,
            "events": event_rows, "nodes": node_rows}


POD_RE = re.compile(r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$")


@app.get("/api/pods/{name}/logs")
def pod_logs(name: str, previous: bool = False):
    if not POD_RE.match(name):
        raise HTTPException(400, "bad pod name")
    args = ["kubectl", "logs", "-n", NS, name, "--all-containers", "--tail=300", "--request-timeout=8s"]
    if previous:
        args.append("--previous")
    return {"text": sh(*args)[1]}


@app.get("/api/pods/{name}/describe")
def pod_describe(name: str):
    if not POD_RE.match(name):
        raise HTTPException(400, "bad pod name")
    return {"text": sh("kubectl", "describe", "pod", "-n", NS, name, "--request-timeout=8s")[1]}


# ----- CI/CD view


@app.get("/api/cicd")
def cicd():
    out: dict = {}
    code, text = sh("gh", "run", "list", "--limit", "15", "--json",
                    "databaseId,displayTitle,status,conclusion,workflowName,headBranch,event,createdAt,updatedAt,url,headSha",
                    timeout=15)
    if code == 0:
        out["runs"] = json.loads(text or "[]")
    else:
        out["runs_error"] = text.strip() or "gh failed"
    app_obj = kube_json("get", "application", "registerme", "-n", "argocd")
    if app_obj:
        st = app_obj.get("status", {})
        op = st.get("operationState", {})
        out["argocd"] = {
            "sync": st.get("sync", {}).get("status"), "health": st.get("health", {}).get("status"),
            "revision": (st.get("sync", {}).get("revision") or "")[:7],
            "operation": op.get("phase"), "message": op.get("message", ""),
            "resources": [{"kind": r.get("kind"), "name": r.get("name"), "status": r.get("status"),
                           "health": (r.get("health") or {}).get("status", "")} for r in st.get("resources", [])],
        }
    code, tag = sh("git", "log", "-1", "--format=%h %s")
    out["head"] = tag.strip() if code == 0 else ""
    return out


# ----- config editor

EDITABLE_GLOBS = ["k8s/**/*.yaml", "k8s/**/*.json", "docker-compose.yml", "loadtest/locustfile.py"]
CONFIGMAP = ROOT / "k8s/base/config.yaml"
BACKEND = ROOT / "k8s/base/backend.yaml"
KV_RE = re.compile(r'^(  )([A-Z0-9_]+): ("?)([^"#\n]*)\3(\s*#.*)?$')


def editable_files() -> list[str]:
    files = {str(p.relative_to(ROOT)) for g in EDITABLE_GLOBS for p in ROOT.glob(g) if p.is_file()}
    return sorted(files)


def safe_path(rel: str) -> Path:
    if rel not in editable_files():
        raise HTTPException(403, "this file is not editable from the panel")
    return ROOT / rel


def check_content(rel: str, content: str) -> None:
    try:
        if rel.endswith((".yaml", ".yml")):
            list(yaml.safe_load_all(content))
        elif rel.endswith(".json"):
            json.loads(content)
        elif rel.endswith(".py"):
            compile(content, rel, "exec")
    except Exception as exc:  # noqa: BLE001 - show any parse error to the user
        raise HTTPException(422, f"Not saved, {rel} is invalid:\n{exc}") from exc


def write_with_backup(path: Path, content: str) -> dict:
    old = path.read_text()
    if old == content:
        return {"changed": False, "diff": ""}
    backup = BACKUPS / f"{path.name}.{time.strftime('%Y%m%d-%H%M%S')}"
    backup.write_text(old)
    path.write_text(content)
    rel = str(path.relative_to(ROOT))
    diff = "".join(difflib.unified_diff(old.splitlines(True), content.splitlines(True), f"a/{rel}", f"b/{rel}"))
    return {"changed": True, "diff": diff, "backup": str(backup.relative_to(ROOT))}


@app.get("/api/config/settings")
def get_settings():
    settings = []
    for line in CONFIGMAP.read_text().splitlines():
        if m := KV_RE.match(line):
            settings.append({"key": m[2], "value": m[4].strip(), "comment": (m[5] or "").strip().lstrip("# ")})
    hpa = yaml.safe_load_all(BACKEND.read_text())
    spec = next(d for d in hpa if d and d.get("kind") == "HorizontalPodAutoscaler")["spec"]
    return {"settings": settings, "hpa": {"min": spec["minReplicas"], "max": spec["maxReplicas"],
                                          "cpu": spec["metrics"][0]["resource"]["target"]["averageUtilization"]}}


class SettingsUpdate(BaseModel):
    settings: dict[str, str]
    hpa: dict[str, int]


@app.put("/api/config/settings")
def put_settings(req: SettingsUpdate):
    for key, value in req.settings.items():
        if not re.fullmatch(r"[A-Z0-9_]+", key) or not re.fullmatch(r"[\w:/.@\-]{0,200}", value):
            raise HTTPException(400, f"invalid value for {key}")
    lines = []
    for line in CONFIGMAP.read_text().splitlines():
        m = KV_RE.match(line)
        if m and m[2] in req.settings:
            comment = f"   {m[5].strip()}" if m[5] else ""
            line = f'{m[1]}{m[2]}: "{req.settings[m[2]]}"{comment}'
        lines.append(line)
    cm_text = "\n".join(lines) + "\n"
    check_content("k8s/base/config.yaml", cm_text)

    h = req.hpa
    if not (1 <= h["min"] <= h["max"] <= 20 and 10 <= h["cpu"] <= 100):
        raise HTTPException(400, "need 1 <= min <= max <= 20 and 10 <= cpu target <= 100")
    be = BACKEND.read_text()
    be = re.sub(r"(minReplicas: )\d+", rf"\g<1>{h['min']}", be)
    be = re.sub(r"(maxReplicas: )\d+", rf"\g<1>{h['max']}", be)
    be = re.sub(r"(averageUtilization: )\d+", rf"\g<1>{h['cpu']}", be)
    check_content("k8s/base/backend.yaml", be)

    r1, r2 = write_with_backup(CONFIGMAP, cm_text), write_with_backup(BACKEND, be)
    return {"changed": r1["changed"] or r2["changed"], "diff": r1["diff"] + r2["diff"]}


@app.get("/api/config/files")
def list_files():
    return editable_files()


@app.get("/api/config/file")
def read_file(path: str):
    return {"path": path, "content": safe_path(path).read_text()}


class FileUpdate(BaseModel):
    path: str
    content: str


@app.put("/api/config/file")
def write_file(req: FileUpdate):
    target = safe_path(req.path)
    check_content(req.path, req.content)
    return write_with_backup(target, req.content)


@app.get("/api/config/git-diff")
def git_diff():
    _, stat = sh("git", "status", "--short")
    _, diff = sh("git", "diff")
    return {"status": stat, "diff": diff}
