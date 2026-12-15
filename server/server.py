"""SheetZero local server. Standard library only.

Run:  python server/server.py            (opens the browser)
      python server/server.py --no-browser
Listens on 127.0.0.1 only. It makes no network calls of its own, except AI options: when a person has saved an
access key and asks for options, it calls the model service named in config.json ("assist"), and nothing else.
"""
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shared import assist, blender, catalogue, drawings, dxf, edits, furnish, generate, inside, look, quantities, rules, settings, solids  # noqa: E402
from shared.outputs import write_drawings  # noqa: E402

VERSION = "0.7.0"
WEB = os.path.join(ROOT, "web")
PROJECTS = os.path.abspath(settings.env("PROJECTS")[0] or os.path.join(ROOT, "projects"))
ARCHIVE = os.path.join(PROJECTS, "_archive")
LOCK = threading.RLock()
MAX_BODY = 5 * 1024 * 1024


def load_config():
    cfg = {"blender": "", "ffmpeg": "ffmpeg", "port": 8777, "gpu": True}
    try:
        with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


CFG = load_config()


# ---------------------------------------------------------------- AI options: settings, the access key, proposals
# The key lives in its own local file, never in config.json, and is never sent back to the browser.
KEY_FILE = os.environ.get("SHEETZERO_ASSIST_KEY_FILE") or os.path.join(ROOT, "assist.key")
PROPOSALS = {}
PROPOSAL_TTL = 30 * 60
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]", "::1")


def assist_cfg():
    c = dict(assist.DEFAULTS)
    if isinstance(CFG.get("assist"), dict):
        c.update({k: v for k, v in CFG["assist"].items() if k in assist.DEFAULTS and isinstance(v, str)})
    return c


def read_key():
    try:
        with open(KEY_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def write_key(key):
    if not key:
        try:
            os.remove(KEY_FILE)
        except OSError:
            pass
        return
    fd = os.open(KEY_FILE + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key)
    os.replace(KEY_FILE + ".tmp", KEY_FILE)


def assist_status():
    key, c = read_key(), assist_cfg()
    return {"key": bool(key), "ends": key[-4:] if len(key) >= 8 else "", "model": c["model"],
            "service": urlparse(c["endpoint"]).hostname or "", "credits_mail": assist.CREDITS_MAIL,
            "limits": {"text": assist.MAX_TEXT, "options": assist.MAX_OPTIONS, "operations": assist.MAX_OPS, "timeout": assist.TIMEOUT}}


def make_client(key):
    """The model client. Tests replace this with one that returns recorded answers."""
    c = assist_cfg()
    return assist.Client(c["endpoint"], c["model"], key, reasoning=c.get("reasoning") or None, data_collection=c.get("data_collection") or None)


def keep_proposal(pid, spec, res):
    now = time.time()
    with LOCK:
        for k in [k for k, v in PROPOSALS.items() if now - v["time"] > PROPOSAL_TTL]:
            PROPOSALS.pop(k, None)
        while len(PROPOSALS) >= 40:
            PROPOSALS.pop(min(PROPOSALS, key=lambda k: PROPOSALS[k]["time"]))
        prid = uuid.uuid4().hex[:12]
        PROPOSALS[prid] = {"project": pid, "base": edits.stable_dump(spec), "model": res["model"], "time": now,
                           "options": [{"title": o["title"], "ops": [a["op"] for a in o["accepted"]]} for o in res["options"]]}
    return prid


ASSIST_STATUS = {"no_key": 400, "text_empty": 400, "text_long": 400, "credits": 402, "busy": 429, "timeout": 504}


def find_blender():
    return blender.find(CFG)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def pdir(pid):
    if not re.fullmatch(r"[a-z0-9\-]{3,60}", pid or ""):
        raise KeyError("project")
    d = os.path.join(PROJECTS, pid)
    if not os.path.isdir(d):
        raise KeyError("project")
    return d


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:32] or "design"
    return "%s-%s" % (s, uuid.uuid4().hex[:5])


def builds_of(pid):
    d = os.path.join(pdir(pid), "builds")
    out = []
    if os.path.isdir(d):
        for b in sorted(os.listdir(d), reverse=True):
            rep = read_json(os.path.join(d, b, "report.json"))
            if rep:
                rep["build"] = b
                rep.pop("trace", None)
                rep.pop("quantities", None)
                out.append(rep)
    return out


def project_summary(pid):
    meta = read_json(os.path.join(PROJECTS, pid, "meta.json"), {}) or {}
    thumb = None
    for b in builds_of(pid):
        st = (b.get("files") or {}).get("stills") or []
        if st:
            thumb = "/files/%s/builds/%s/%s" % (pid, b["build"], st[0])
            break
    return {**meta, "id": pid, "thumb": thumb}


def structure_ok(issues):
    return not any(i["code"] in ("structure", "kind", "spec", "storeys", "footprint", "spans", "type", "lanes") and i["level"] == "error"
                   for i in issues)


def project_detail(pid):
    d = pdir(pid)
    spec = read_json(os.path.join(d, "spec.json"), {})
    issues = rules.validate(spec)
    return {"meta": project_summary(pid), "spec": spec, "issues": issues,
            "views": drawings.views(spec) if structure_ok(issues) else [], "builds": builds_of(pid)}


def save_spec(pid, spec, name=None):
    d = pdir(pid)
    meta = read_json(os.path.join(d, "meta.json"), {})
    if name:
        meta["name"] = name
        spec["name"] = name
    meta["updated"] = time.time()
    meta["kind"] = spec.get("kind")
    write_json(os.path.join(d, "spec.json"), spec)
    write_json(os.path.join(d, "meta.json"), meta)


def log_path(pid):
    return os.path.join(pdir(pid), "edits.json")


def read_log(pid):
    log = read_json(log_path(pid))
    return log if edits.valid_log(log) else edits.new_log()


# ---------------------------------------------------------------- design by brief: jobs in threads, kept in memory
DESIGN_JOBS = {}
DESIGN_TTL = 60 * 60
DESIGN_FINAL = {"plans": "done", "refused": "refused", "conflict": "conflict", "undecided": "undecided", "error": "error"}


def layout_understand_max():
    from shared.layout import understand
    return understand.MAX_TEXT


def make_design_client(key, max_tokens=8000, reasoning="low"):
    """The model client for design by brief. Tests replace this with one that returns recorded answers."""
    c = assist_cfg()
    return assist.Client(c["endpoint"], c["model"], key, max_tokens=max_tokens, reasoning=reasoning, data_collection=c.get("data_collection") or "deny")


def design_options():
    from shared.layout import DATA, INSTALL_HINT, solver_available
    from shared.layout.brief import EXTRA_TYPES
    packs = []
    for f in sorted(os.listdir(os.path.join(DATA, "packs"))):
        if f.endswith(".json"):
            p = read_json(os.path.join(DATA, "packs", f), {})
            packs.append({"id": p.get("id", f[:-5]), "name": p.get("name", f[:-5]), "kind": p.get("kind", "region"),
                          "status": p.get("status", "not verified against the official text"),
                          "verified": bool(p.get("verified")),
                          "note": "Region values are not verified against the official text." if p.get("kind", "region") == "region"
                          else p.get("status", "")})
    d = read_json(os.path.join(DATA, "defaults.json"), {})
    ms = read_json(os.path.join(DATA, "min_sizes_national.json"), {})
    ok = solver_available()
    out = {"rule_sets": packs, "walls_mm": {"outer": d.get("walls_mm", {}).get("outer", 230), "inner": d.get("walls_mm", {}).get("inner", 115)},
           "min_sizes": {"name": ms.get("name"), "status": ms.get("status"), "rooms": ms.get("rooms"), "stair": ms.get("stair")},
           "room_types": list(EXTRA_TYPES), "vastu_levels": ["none", "prefer", "strict"], "floors": [1, 2],
           "key": bool(read_key()), "credits_mail": assist.CREDITS_MAIL, "solver": ok}
    if not ok:
        out["install_hint"] = INSTALL_HINT
    return out


def design_job_seconds():
    """How long a design job may take before it answers (config.json: "design": {"job_seconds": 60})."""
    d = CFG.get("design") if isinstance(CFG.get("design"), dict) else {}
    try:
        return max(15, min(600, int(d.get("job_seconds", 60))))
    except (TypeError, ValueError):
        return 60


def card_pictures(res, specs, brief):
    """Each plan card's pictures, drawn from the project spec that "Use this plan" will make, with the app's own plan
    drawing in the brief's units, plus the site plan (plot, setbacks, road) as plot_svg. A floor that cannot be drawn keeps
    the picture it came with."""
    plot = (brief or {}).get("plot") if isinstance(brief, dict) else None
    units = "ft" if isinstance(plot, dict) and str(plot.get("unit", "")).lower().startswith("f") else "m"
    for p in res.get("plans") or []:
        spec = specs.get(p.get("id"))
        if not spec:
            continue
        spec = dict(spec, name=p.get("title") or spec.get("name"))
        names = [st["name"] for st in spec.get("storeys", [])]
        for fl in p.get("floors", []):
            lv = fl.get("level")
            if isinstance(lv, int) and 0 <= lv < len(names):
                try:
                    svg = drawings.plan_svg(spec, names[lv], units)
                    fl["svg"] = svg if isinstance(svg, str) else svg[0]
                except Exception:  # keep the picture the plan came with
                    pass
        try:
            svg = drawings.site_svg(spec, units)
            p["plot_svg"] = svg if isinstance(svg, str) else svg[0]
        except Exception:
            pass


def start_design(brief, room_list, key):
    from shared.layout import design
    now = time.time()
    with LOCK:
        for k in [k for k, v in DESIGN_JOBS.items() if now - v["created"] > DESIGN_TTL]:
            DESIGN_JOBS.pop(k, None)
        while len(DESIGN_JOBS) >= 30:
            DESIGN_JOBS.pop(min(DESIGN_JOBS, key=lambda k: DESIGN_JOBS[k]["created"]))
        jid = uuid.uuid4().hex[:12]
        j = {"id": jid, "created": now, "stage": "reading", "result": None, "specs": None,
             "stages": [{"id": i, "label": l, "seconds": 0.0, "done": False} for i, l in design.STAGES]}
        DESIGN_JOBS[jid] = j

    def report(stage, stages):
        if stage:
            j["stage"] = stage
        j["stages"] = [dict(x) for x in stages]

    def go():
        try:
            client = make_design_client(key) if room_list == "ai" else None
            res, specs = design.run(brief, room_list, client, report, rules_validate=rules.validate, deadline_s=design_job_seconds())
        except assist.AssistError as e:
            res, specs = {"status": "error", "plans": [], "reasons": [e.msg], "ways_out": [], "brief": brief, "room_list": room_list,
                          "model": None, "usd": 0.0, "seconds": round(time.time() - now, 1), "calls": 0}, {}
        except Exception as e:  # a job never hangs: it ends in error with the reason
            res, specs = {"status": "error", "plans": [], "reasons": ["Something went wrong while designing: %s" % type(e).__name__],
                          "ways_out": [], "brief": brief, "room_list": room_list, "model": None, "usd": 0.0,
                          "seconds": round(time.time() - now, 1), "calls": 0}, {}
        card_pictures(res, specs, brief)
        j["specs"] = specs
        j["result"] = res
        j["stage"] = DESIGN_FINAL.get(res["status"], "error")

    threading.Thread(target=go, daemon=True).start()
    return jid


def model_of(spec):
    """Solids and volumes by kind for a building, and the look as a screen shows it (shared/look.py summary).
    None for a bridge (the Python model covers buildings only)."""
    if spec.get("kind") != "building":
        return None
    sl = solids.solids(spec)
    return {"solids": sl, "volumes": solids.volumes(sl), "bounds": solids.bounds(sl), "look": look.summary(spec), **inside_of(spec)}


def inside_of(spec):
    """Furniture, floor finishes and the rooms to step into, for the live view. For the picture only, not part of the
    design: kept apart from the solids, so nothing here is counted, checked or exported. A design whose rooms cannot be
    furnished still gets its model, with no furniture."""
    try:
        furn = furnish.furnish(spec)
    except Exception:  # noqa: BLE001  the picture must never stop the model
        furn = []
    index = [i for i, r in enumerate(spec.get("rooms") or []) if isinstance(r, dict)]
    flat = []
    for k, f in enumerate(furn):
        for s in f.get("solids") or []:
            flat.append(dict(s, storey=f.get("storey"), room_index=index[k] if k < len(index) else None))
    try:
        rooms = inside.rooms(spec, furn)
    except Exception:  # noqa: BLE001
        rooms = []
    try:
        placed = catalogue.placed_solids(spec)
    except Exception:  # noqa: BLE001  the picture must never stop the model
        placed = []
    note = furnish.NOTE.strip().rstrip(".")
    return {"furniture": flat, "furniture_note": note[:1].upper() + note[1:] + ".", "rooms": rooms,
            "placed": placed, "catalogue": catalogue.catalogue()}


def create_project(spec, name):
    os.makedirs(PROJECTS, exist_ok=True)
    pid = slug(name)
    d = os.path.join(PROJECTS, pid)
    os.makedirs(os.path.join(d, "builds"))
    spec["name"] = name
    write_json(os.path.join(d, "meta.json"), {"name": name, "kind": spec["kind"], "created": time.time(), "updated": time.time()})
    write_json(os.path.join(d, "spec.json"), spec)
    return pid


def safe_drawing(spec, view, units, style="line"):
    issues = rules.validate(spec)
    if not structure_ok(issues):
        msg = issues[0]["msg"] if issues else "The spec cannot be drawn."
        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 90" width="640" height="90"><rect width="100%%" height="100%%" fill="#FBFCFD"/>'
                '<text x="20" y="50" font-family="sans-serif" font-size="14" fill="#14213D">Nothing to draw yet. %s</text></svg>') \
            % msg.replace("&", "&amp;").replace("<", "&lt;")
    return drawings.drawing(spec, view, units, style)


# ---------------------------------------------------------------- build jobs
JOBS = {}
QUEUE = deque()
WAKE = threading.Event()
_worker = None


def ensure_worker():
    global _worker
    if _worker is None:
        _worker = threading.Thread(target=worker, daemon=True)
        _worker.start()


# What a build can be asked for. "inside" is the 360 room pictures with panos.json and a cutaway of each storey;
# "dusk" the dusk still; "walkthrough" the walk video. These and the turntable are for the picture only.
BUILD_OUTPUTS = ("stills", "glb", "turntable", "blend", "inside", "dusk", "walkthrough")


def start_job(pid, quality, outputs):
    d = pdir(pid)
    spec = read_json(os.path.join(d, "spec.json"), {})
    if any(i["level"] == "error" for i in rules.validate(spec)):
        raise ValueError("Fix the errors in the design before building.")
    build = time.strftime("%Y%m%d-%H%M%S")
    out = os.path.join(d, "builds", build)
    k = 1
    while os.path.exists(out):
        k += 1
        out = os.path.join(d, "builds", "%s-%d" % (build, k))
    build = os.path.basename(out)
    os.makedirs(out)
    shutil.copy(os.path.join(d, "spec.json"), os.path.join(out, "spec.json"))
    write_drawings(spec, out)
    job = {"id": uuid.uuid4().hex[:8], "project": pid, "name": spec.get("name", pid), "build": build, "status": "queued",
           "pct": 0, "msg": "Waiting to start", "quality": quality, "outputs": outputs, "log": deque(maxlen=400),
           "created": time.time(), "proc": None, "note": ""}
    with LOCK:
        JOBS[job["id"]] = job
        QUEUE.append(job["id"])
    ensure_worker()
    WAKE.set()
    return job


def job_view(j, with_log=False):
    v = {k: j[k] for k in ("id", "project", "name", "build", "status", "pct", "msg", "quality", "outputs", "created", "note")}
    v["seconds"] = round((j.get("ended") or time.time()) - j.get("started", time.time()), 1) if j.get("started") else 0
    if with_log:
        v["log"] = list(j["log"])[-120:]
    return v


def run_job(j):
    found = find_blender()
    out = os.path.join(PROJECTS, j["project"], "builds", j["build"])
    if not found["ok"]:
        j.update(status="failed", msg=found["label"], ended=time.time())
        write_json(os.path.join(out, "report.json"), {"ok": False, "error": found["label"], "files": {}})
        return
    for n in found["notes"]:
        j["log"].append(n)
    args = blender.build_command(found, os.path.join(out, "spec.json"), out, j["quality"], j["outputs"],
                                 gpu=bool(CFG.get("gpu", True)), ffmpeg=CFG.get("ffmpeg", "ffmpeg"))
    j.update(status="running", started=time.time(), msg="Starting Blender (%s)" % found["how"])
    j["log"].append("Blender: " + found["label"])
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding="utf-8", errors="replace", cwd=ROOT, creationflags=flags)
        j["proc"] = p
        for line in p.stdout:
            line = line.rstrip()
            m = re.match(r"PROGRESS (\d+) (.*)", line)
            if m:
                j["pct"], j["msg"] = int(m.group(1)), m.group(2)
                j["log"].append(line[9:])
            elif line.startswith("NOTE "):
                j["note"] = line[5:]
                j["log"].append(line[5:])
            elif "could not be found at" in line and ("Draco" in line or "MeshOptimizer" in line):
                continue    # optional GLB compression libraries; the export works without them
            elif line and not line.startswith(("Fra:", " ")) and "INFO" not in line:
                j["log"].append(line[:300])
        p.wait()
        rep = read_json(os.path.join(out, "report.json"))
        if j["status"] == "cancelled":
            pass
        elif not rep:
            j.update(status="failed", msg="Blender stopped before it wrote a report (exit code %s). Open Activity for the log." % p.returncode)
            write_json(os.path.join(out, "report.json"), {"ok": False, "error": j["msg"], "files": {}})
        elif rep.get("error"):
            j.update(status="failed", msg=rep["error"])
        else:
            msg = "Built. All checks passed." if rep.get("ok") else "Built, but some checks failed."
            if j["note"]:
                msg += " " + j["note"]
            j.update(status="done", pct=100, msg=msg)
    except Exception as e:
        j.update(status="failed", msg="Could not run Blender: %s" % e)


def worker():
    while True:
        WAKE.wait()
        with LOCK:
            jid = QUEUE.popleft() if QUEUE else None
            if not QUEUE:
                WAKE.clear()
        if not jid:
            continue
        j = JOBS[jid]
        if j["status"] == "cancelled":
            continue
        run_job(j)
        j["ended"] = time.time()
        j["proc"] = None


# ---------------------------------------------------------------- http
def rates_of(pid):
    return (read_json(os.path.join(pdir(pid), "meta.json"), {}) or {}).get("rates") or {}


class H(BaseHTTPRequestHandler):
    server_version = "SheetZero/" + VERSION

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json", cache=False, filename=None):
        if not isinstance(body, (bytes, bytearray)):
            body = (json.dumps(body) if ctype == "application/json" else str(body)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text/", "application/json", "image/svg")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % re.sub(r'[^A-Za-z0-9 ._\-]', "_", filename))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("That request is too large.")
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def static(self, base, rel, cache=False):
        full = os.path.realpath(os.path.join(base, rel))
        if not full.startswith(os.path.realpath(base) + os.sep) or not os.path.isfile(full):
            return self.send(404, {"error": "Not found"})
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if full.endswith(".js"):
            ctype = "text/javascript"
        elif full.endswith(".glb"):
            ctype = "model/gltf-binary"
        elif full.endswith(".svg"):
            ctype = "image/svg+xml"
        elif full.endswith(".dxf"):
            ctype = "application/dxf"
        with open(full, "rb") as f:
            self.send(200, f.read(), ctype, cache)

    def route(self, method):
        u = urlparse(self.path)
        path = unquote(u.path)
        q = parse_qs(u.query)
        units = "ft" if (q.get("units") or ["m"])[0] == "ft" else "m"
        parts = [p for p in path.split("/") if p]
        try:
            if method == "GET" and (not parts or parts[0] != "api"):
                if parts and parts[0] == "files":
                    return self.static(PROJECTS, os.path.join(*parts[1:]) if len(parts) > 1 else "")
                return self.static(WEB, os.path.join(*parts) if parts else "index.html", cache=bool(parts and parts[0] == "vendor"))
            if parts[:2] == ["api", "state"]:
                found = find_blender()
                return self.send(200, {"version": VERSION, "blender": {"ok": found["ok"], "label": found["label"], "how": found["how"],
                                                                       "notes": found["notes"]},
                                       "templates": generate.TEMPLATES, "rate_keys": quantities.RATE_KEYS,
                                       "defaults": {"building": generate.BUILDING_DEFAULTS, "bridge": generate.BRIDGE_DEFAULTS}})
            if parts[:2] == ["api", "check"] and method == "POST":
                spec = self.body().get("spec")
                issues = rules.validate(spec)
                ok = isinstance(spec, dict) and structure_ok(issues)
                return self.send(200, {"issues": issues, "views": drawings.views(spec) if ok else [],
                                       "svg": safe_drawing(spec, None, units) if ok else None})
            if parts[:2] == ["api", "preview"] and method == "POST":
                b = self.body()
                spec = b.get("spec") or generate.generate(b["kind"], b.get("params"))
                return self.send(200, {"svg": safe_drawing(spec, b.get("view"), units), "issues": rules.validate(spec),
                                       "views": drawings.views(spec), "spec": spec})
            if parts[:2] == ["api", "jobs"]:
                if len(parts) == 2:
                    return self.send(200, [job_view(j) for j in sorted(JOBS.values(), key=lambda x: -x["created"])][:30])
                j = JOBS[parts[2]]
                if len(parts) == 4 and parts[3] == "cancel" and method == "POST":
                    if j["status"] in ("queued", "running"):
                        j.update(status="cancelled", msg="Cancelled", ended=time.time())
                        if j.get("proc"):
                            j["proc"].terminate()
                return self.send(200, job_view(j, True))
            if parts[:2] == ["api", "assist"]:
                return self.assist_paths(method, parts)
            if parts[:2] == ["api", "design"]:
                return self.design_paths(method, parts)
            if parts == ["api", "edits", "schema"] and method == "GET":
                return self.send(200, edits.schema())
            if parts == ["api", "catalogue"] and method == "GET":
                return self.send(200, {"items": catalogue.catalogue(), "categories": catalogue.categories()})
            if parts[:2] == ["api", "projects"]:
                return self.projects(method, parts, q, units)
            self.send(404, {"error": "Not found"})
        except KeyError:
            self.send(404, {"error": "That project or job does not exist."})
        except (ValueError, json.JSONDecodeError) as e:
            self.send(400, {"error": str(e)})
        except Exception as e:  # keep the server up and say what went wrong
            self.send(500, {"error": "%s: %s" % (type(e).__name__, e)})

    def projects(self, method, parts, q, units):
        if len(parts) == 2 and method == "GET":
            ids = [p for p in os.listdir(PROJECTS) if not p.startswith("_") and os.path.isfile(os.path.join(PROJECTS, p, "meta.json"))] \
                if os.path.isdir(PROJECTS) else []
            return self.send(200, sorted((project_summary(p) for p in ids), key=lambda m: -m.get("updated", 0)))
        if len(parts) == 2 and method == "POST":
            b = self.body()
            if b.get("spec"):
                spec = b["spec"]
                if not isinstance(spec, dict) or spec.get("kind") not in ("building", "bridge"):
                    raise ValueError("The spec needs a kind: building or bridge.")
                spec["custom"] = True
            else:
                t = next((t for t in generate.TEMPLATES if t["id"] == b.get("template")), None)
                if not t:
                    raise ValueError("Pick a starting point.")
                spec = generate.generate(t["kind"], t["params"], t["title"])
            pid = create_project(spec, (b.get("name") or "").strip()[:80] or spec.get("name") or "New design")
            return self.send(200, project_detail(pid))
        pid = parts[2]
        d = pdir(pid)
        tail = parts[3] if len(parts) > 3 else None
        if tail is None and method == "GET":
            return self.send(200, project_detail(pid))
        if tail is None and method == "PUT":
            b = self.body()
            spec = b.get("spec") or read_json(os.path.join(d, "spec.json"))
            if not isinstance(spec, dict) or spec.get("kind") not in ("building", "bridge"):
                raise ValueError("The spec needs a kind: building or bridge.")
            with LOCK:
                old = read_json(os.path.join(d, "spec.json"), {})
                if b.get("params") is not None:
                    # a rebuild from the Design tab's fields keeps the look set in the 3D model tab (shared/look.py)
                    spec = look.carry(old, generate.generate(spec["kind"], b["params"], spec.get("name")))
                log = edits.sync(read_log(pid), old)
                save_spec(pid, spec, (b.get("name") or "").strip()[:80] or None)
                new = read_json(os.path.join(d, "spec.json"), {})
                if edits.stable_dump(new) != edits.stable_dump(old):
                    write_json(log_path(pid), edits.record(log, old, new, "replace", "Spec replaced"))
            return self.send(200, project_detail(pid))
        spec = read_json(os.path.join(d, "spec.json"), {})
        name = spec.get("name") or pid
        view = (q.get("view") or [None])[0]
        if tail == "drawing":
            style = "colour" if (q.get("style") or ["line"])[0] == "colour" else "line"
            return self.send(200, safe_drawing(spec, view, units, style), "image/svg+xml")
        if tail == "drawing.dxf":
            if rules.errors(spec):
                raise ValueError("Fix the errors in the design before exporting DXF.")
            return self.send(200, dxf.dxf(spec, view), "application/dxf",
                             filename="%s %s.dxf" % (name, drawings.view_label(view) if drawings.elevation_side(view) else view or "drawing"))
        if tail == "quantities" and method == "GET":
            if not structure_ok(rules.validate(spec)):
                raise ValueError("Fix the errors in the design to see quantities.")
            return self.send(200, quantities.quantities(spec, rates_of(pid)))
        if tail == "quantities.csv":
            if not structure_ok(rules.validate(spec)):
                raise ValueError("Fix the errors in the design to see quantities.")
            return self.send(200, quantities.to_csv(quantities.quantities(spec, rates_of(pid))), "text/csv", filename="%s quantities.csv" % name)
        if tail == "solids" and method == "GET":
            if not structure_ok(rules.validate(spec)):
                raise ValueError("Fix the errors in the design to see the 3D model.")
            if spec.get("kind") != "building":
                raise ValueError("The 3D model in Python covers buildings only. Bridges are built by the engine.")
            return self.send(200, model_of(spec))
        if tail == "edits" and method == "GET" and len(parts) == 4:
            return self.send(200, edits.log_view(read_log(pid)))
        if tail == "edits" and method == "GET" and parts[4:] == ["schema"]:
            return self.send(200, edits.schema())
        if tail in ("edit", "undo", "redo") and method == "POST":
            return self.edit(pid, d, tail, units)
        if tail == "assist" and method == "POST" and parts[4:] in ([], ["use"]):
            if not self.local():
                return self.send(403, {"error": "AI options answer only to this computer."})
            return self.assist_use(pid, d, units) if parts[4:] == ["use"] else self.assist(pid, spec, units)
        if tail == "rates" and method == "PUT":
            b = self.body().get("rates") or {}
            clean = {}
            for k, v in b.items():
                if v in (None, ""):
                    continue
                v = float(v)
                if v < 0:
                    raise ValueError("Rates cannot be negative.")
                clean[str(k)[:40]] = v
            meta = read_json(os.path.join(d, "meta.json"), {})
            meta["rates"] = clean
            write_json(os.path.join(d, "meta.json"), meta)
            return self.send(200, quantities.quantities(spec, clean))
        if tail == "build" and method == "POST":
            b = self.body()
            outs = [o for o in (b.get("outputs") or ["stills", "glb"]) if o in BUILD_OUTPUTS]
            quality = b.get("quality", "draft") if b.get("quality") in ("draft", "standard", "final") else "draft"
            return self.send(200, job_view(start_job(pid, quality, outs or ["glb"])))
        if tail == "duplicate" and method == "POST":
            return self.send(200, project_detail(create_project(spec, spec.get("name", "Design") + " copy")))
        if tail == "archive" and method == "POST":
            os.makedirs(ARCHIVE, exist_ok=True)
            dest = os.path.join(ARCHIVE, pid)
            if os.path.exists(dest):
                dest += "-" + uuid.uuid4().hex[:4]
            shutil.move(d, dest)
            return self.send(200, {"ok": True})
        self.send(404, {"error": "Not found"})

    def edit(self, pid, d, what, units="m"):
        """Apply one edit operation, or undo or redo, under the lock. The spec and the log file are written together.
        units (from ?units=) is the unit the description is written in."""
        op = self.body() if what == "edit" else None
        with LOCK:
            spec = read_json(os.path.join(d, "spec.json"), {})
            log = edits.sync(read_log(pid), spec)
            if what == "edit":
                log, res = edits.log_apply(log, spec, op, units)
                if not res["ok"]:
                    if edits.stable_dump(log) != edits.stable_dump(read_log(pid)):
                        write_json(log_path(pid), log)
                    return self.send(400, dict(res, log=edits.log_view(log)))
                new = res["spec"]
                out = {k: v for k, v in res.items() if k != "spec"}
            else:
                res = (edits.undo if what == "undo" else edits.redo)(log, spec)
                if not res["ok"]:
                    return self.send(400, {"ok": False, "error": res["error"], "log": edits.log_view(log)})
                log, new = res["log"], res["spec"]
                out = {"ok": True, "description": res["description"], "entry": res["entry"], "issues": rules.validate(new)}
            save_spec(pid, new)
            write_json(log_path(pid), log)
        out["spec"] = new
        out["log"] = edits.log_view(log)
        out["model"] = model_of(new)
        return self.send(200, out)

    # ---------------------------------------------------------------- AI options
    def local(self):
        """True when the request names this computer in Host and, if sent, in Origin. Stops other sites from using the
        local server through the browser (DNS rebinding, cross-site posts)."""
        def ok(host):
            if not host:
                return False
            host = host.strip().lower()
            if host.startswith("["):
                name = host.split("]")[0] + "]"
            else:
                name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
            return name in LOCAL_HOSTS
        if not ok(self.headers.get("Host")):
            return False
        origin = self.headers.get("Origin")
        return origin is None or ok(urlparse(origin).netloc)

    def assist_paths(self, method, parts):
        if not self.local():
            return self.send(403, {"error": "AI options answer only to this computer."})
        if parts == ["api", "assist", "status"] and method == "GET":
            return self.send(200, assist_status())
        if parts == ["api", "assist", "key"] and method == "POST":
            k = self.body().get("key")
            if k in (None, ""):
                write_key("")
                return self.send(200, assist_status())
            if not isinstance(k, str) or not re.fullmatch(r"[A-Za-z0-9_\-.:]{16,300}", k.strip()):
                return self.send(400, {"error": "That does not look like an access key. Paste the whole key, with no spaces."})
            write_key(k.strip())
            return self.send(200, assist_status())
        return self.send(404, {"error": "Not found"})

    def design_paths(self, method, parts):
        """Design by brief: /api/design/options, understand, start, job/<id>, use."""
        if not self.local():
            return self.send(403, {"error": "Design by brief answers only to this computer."})
        what = parts[2] if len(parts) > 2 else ""
        if what == "options" and method == "GET":
            return self.send(200, design_options())
        if what == "understand" and method == "POST":
            key = read_key()
            if not key:
                return self.send(400, {"error": "Reading a sentence needs an access key. The fields and the standard room list work without one. "
                                                "Write to %s for test credits." % assist.CREDITS_MAIL})
            text = self.body().get("text")
            if not isinstance(text, str) or not text.strip():
                return self.send(400, {"error": "Write a sentence about the house first."})
            if len(text) > layout_understand_max():
                return self.send(400, {"error": "Keep the description under %d characters." % layout_understand_max()})
            from shared.layout import understand
            try:
                res = understand.understand(text, make_design_client(key, max_tokens=2500, reasoning="minimal"))
            except assist.AssistError as e:
                return self.send(ASSIST_STATUS.get(e.code, 502), {"error": e.msg})
            except ValueError as e:
                return self.send(400, {"error": str(e)})
            return self.send(200, res)
        if what == "start" and method == "POST":
            b = self.body()
            brief = b.get("brief")
            room_list = b.get("room_list", "standard")
            if not isinstance(brief, dict):
                return self.send(400, {"error": "Send the brief as an object."})
            if room_list not in ("ai", "standard"):
                return self.send(400, {"error": "room_list must be ai or standard."})
            key = read_key() if room_list == "ai" else ""
            if room_list == "ai" and not key:
                return self.send(400, {"error": "The AI room list needs an access key. The standard room list works without one."})
            return self.send(200, {"job": start_design(brief, room_list, key)})
        if what == "job" and len(parts) == 4 and method == "GET":
            j = DESIGN_JOBS.get(parts[3])
            if not j:
                return self.send(404, {"error": "That design job does not exist or has expired."})
            return self.send(200, {"stage": j["stage"], "stages": j["stages"], "result": j["result"]})
        if what == "use" and method == "POST":
            b = self.body()
            j = DESIGN_JOBS.get(str(b.get("job") or ""))
            if not j or not j.get("specs"):
                return self.send(400, {"error": "That design is not ready or has expired. Design it again."})
            spec = j["specs"].get(str(b.get("plan") or ""))
            if not spec:
                return self.send(400, {"error": "There is no such plan in that design."})
            name = str(b.get("name") or "Designed house").strip()[:80] or "Designed house"
            spec = json.loads(json.dumps(spec))
            if any(i["level"] == "error" for i in rules.validate(spec)):
                return self.send(400, {"error": "This plan does not pass the app's own rules, so it cannot be used."})
            with LOCK:
                pid = create_project(spec, name)
                # the starting look, through the edit log so each step shows in the activity list and can be undone
                from shared.layout import starting_look
                d = pdir(pid)
                spec = read_json(os.path.join(d, "spec.json"), {})
                log = edits.sync(read_log(pid), spec)
                spec, log, rep = starting_look.apply(spec, log, starting_look.palette_for(b.get("plan")))
                save_spec(pid, spec)
                write_json(log_path(pid), log)
            return self.send(200, {"project": pid, "look": rep})
        return self.send(404, {"error": "Not found"})

    def assist(self, pid, spec, units="m"):
        """Ask the model for options. Nothing is saved: the options are kept in memory for a short time."""
        try:
            b = self.body()
            if spec.get("kind") != "building":
                return self.send(400, {"error": "AI options work on buildings only.", "code": "kind"})
            key = read_key()
            if not key:
                raise assist.AssistError("no_key")
            text = assist.check_text(b.get("text"))
            n = b.get("options", 3)
            n = n if isinstance(n, int) and not isinstance(n, bool) else 3
            geometry = b.get("geometry") is True
            try:
                edits._precheck(spec)
            except edits.Refusal as r:
                return self.send(400, {"error": r.msg, "code": "spec"})
            res = assist.propose(spec, text, n, make_client(key), geometry=geometry, units=units)
        except assist.AssistError as e:
            return self.send(ASSIST_STATUS.get(e.code, 502), {"error": e.msg, "code": e.code})
        except Exception:
            return self.send(500, {"error": "Something went wrong while checking the options. Nothing was changed.", "code": "internal"})
        prid = keep_proposal(pid, spec, res)
        out = {"proposal": prid, "model": res["model"], "cannot": res["cannot"], "left_out": res.get("left_out"),
               "repaired": res["repaired"], "geometry": geometry,
               "note": "Proposed by an AI model (%s). Every change was checked by SheetZero's rules. Concept only." % res["model"],
               "dropped": [{"title": d["title"], "refused": [{"op": r["op"], "reason": r["reason"]} for r in d["refused"]]} for d in res["dropped"]],
               "options": []}
        for o in res["options"]:
            out["options"].append({"title": o["title"], "why": o["why"], "partial": o["partial"],
                                   "accepted": [{"op": a["op"], "description": a["description"]} for a in o["accepted"]],
                                   "refused": [{"op": r["op"], "reason": r["reason"]} for r in o["refused"]],
                                   "new_issues": o["new_issues"], "model": model_of(o["spec"])})
        return self.send(200, out)

    def assist_use(self, pid, d, units="m"):
        """Apply one option of a proposal through the edit log: one entry of kind "assist", one undo step."""
        b = self.body()
        pr = PROPOSALS.get(str(b.get("proposal") or ""))
        k = b.get("option")
        if not pr or pr["project"] != pid or time.time() - pr["time"] > PROPOSAL_TTL:
            return self.send(400, {"ok": False, "error": "These options are too old or were not made for this design. Ask again."})
        if not isinstance(k, int) or isinstance(k, bool) or not 0 <= k < len(pr["options"]):
            return self.send(400, {"ok": False, "error": "There is no such option."})
        o = pr["options"][k]
        with LOCK:
            spec = read_json(os.path.join(d, "spec.json"), {})
            log = edits.sync(read_log(pid), spec)
            log, res = edits.log_apply_many(log, spec, o["ops"], o["title"], pr["model"], units)
            if not res["ok"]:
                return self.send(400, {"ok": False, "error": res["error"] + " The design changed after these options were made. Ask again.",
                                       "log": edits.log_view(log)})
            new = res["spec"]
            save_spec(pid, new)
            write_json(log_path(pid), log)
        out = {k2: v for k2, v in res.items() if k2 != "spec"}
        out["op"] = {"op": "assist", "title": o["title"], "model": pr["model"], "ops": res["ops"]}
        out["spec"] = new
        out["log"] = edits.log_view(log)
        out["model"] = model_of(new)
        return self.send(200, out)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")


def make_server(port=0):
    os.makedirs(PROJECTS, exist_ok=True)
    return ThreadingHTTPServer(("127.0.0.1", port), H)


def main():
    port = int(settings.env("PORT")[0] or CFG.get("port", 8777))
    try:
        srv = make_server(port)
    except OSError as e:
        print("Could not start on port %d (%s). Is SheetZero already running? Set SHEETZERO_PORT to use another port." % (port, e))
        sys.exit(1)
    found = find_blender()
    ensure_worker()
    print("SheetZero %s is running at http://127.0.0.1:%d" % (VERSION, port))
    print("Blender: %s" % found["label"])
    for n in found["notes"]:
        print("Note: " + n)
    print("Keep this window open while you work. Press Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        try:
            import webbrowser
            webbrowser.open("http://127.0.0.1:%d" % port)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
