"""
app.py  –  Job Tailor Flask backend
Run:  python app.py
Open: http://localhost:5001
"""

import os, sys, json, uuid, io, copy, time, threading, traceback, atexit
import warnings
warnings.filterwarnings("ignore")

# Load .env (ANTHROPIC_API_KEY=sk-ant-...)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass

from flask import Flask, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from generate_pdfs import (build_resume, build_cover_letter, EN, DE,
                            CL_EN, CL_DE, PHOTO_PATH)
from ats_scorer import score_resume, get_resume_text_from_data

try:
    import anthropic
    _HAS_CLAUDE = True
except ImportError:
    _HAS_CLAUDE = False

try:
    import pdfplumber
    _HAS_PDFPLUMBER = True
except ImportError:
    _HAS_PDFPLUMBER = False

# ── Flask app ──────────────────────────────────────────────────────────────────
app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("FLASK_SECRET", "jobtailor-dev-secret")
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024

UPLOAD_DIR = os.path.join(SCRIPT_DIR, "uploads")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "generated")
for d in (UPLOAD_DIR, OUTPUT_DIR):
    os.makedirs(d, exist_ok=True)

# ── Session store (in-memory + JSON persistence) ──────────────────────────────
_SESSIONS_FILE = os.path.join(SCRIPT_DIR, "sessions.json")
_STORE: dict = {}
_LOCK = threading.Lock()
SESSION_TTL = 28800  # 8 hours


def _load_sessions() -> None:
    """Load persisted sessions from disk on startup."""
    if not os.path.isfile(_SESSIONS_FILE):
        return
    try:
        with open(_SESSIONS_FILE) as f:
            data = json.load(f)
        now = time.time()
        with _LOCK:
            for sid, sess in data.items():
                if now - sess.get("ts", 0) < SESSION_TTL:
                    _STORE[sid] = sess
    except Exception:
        pass  # corrupt file — start fresh


def _save_sessions() -> None:
    """Persist current sessions to disk (called on purge and shutdown)."""
    try:
        with _LOCK:
            snapshot = {k: v for k, v in _STORE.items()
                        if isinstance(v, dict) and "ts" in v}
        with open(_SESSIONS_FILE, "w") as f:
            json.dump(snapshot, f)
    except Exception:
        pass


def store_get(sid: str) -> dict:
    with _LOCK:
        if sid not in _STORE:
            _STORE[sid] = {"ts": time.time()}
        _STORE[sid]["ts"] = time.time()
        return _STORE[sid]


def store_purge() -> None:
    now = time.time()
    with _LOCK:
        stale = [k for k, v in _STORE.items() if now - v.get("ts", 0) > SESSION_TTL]
        for k in stale:
            del _STORE[k]
    _save_sessions()


def _purge_loop() -> None:
    """Background thread: purge stale sessions every 30 minutes."""
    while True:
        time.sleep(1800)
        store_purge()


# Load persisted sessions and start background purge thread
_load_sessions()
_purge_thread = threading.Thread(target=_purge_loop, daemon=True)
_purge_thread.start()
atexit.register(_save_sessions)


# ── PDF helpers ────────────────────────────────────────────────────────────────

def pdf_bytes(obj) -> bytes:
    return bytes(obj.output())


def generate_pdfs(en, de, cl_en, cl_de, photo, sid) -> dict:
    """Build 4 PDFs, return {key: filepath}."""
    p = photo if photo and os.path.isfile(photo) else \
        PHOTO_PATH if os.path.isfile(PHOTO_PATH) else ""
    pairs = [
        (build_resume(en, p),         f"{sid}_resume_EN.pdf",  "resume_EN"),
        (build_resume(de, p),         f"{sid}_resume_DE.pdf",  "resume_DE"),
        (build_cover_letter(cl_en),   f"{sid}_cl_EN.pdf",      "cl_EN"),
        (build_cover_letter(cl_de),   f"{sid}_cl_DE.pdf",      "cl_DE"),
    ]
    paths = {}
    for obj, fname, key in pairs:
        out = os.path.join(OUTPUT_DIR, fname)
        obj.output(out)
        paths[key] = out
    return paths


# ── Claude tailoring ───────────────────────────────────────────────────────────

def tailor_with_claude(en_data: dict, jd: str, mods: str) -> dict:
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not (_HAS_CLAUDE and api_key and jd):
        return en_data

    profile = {
        "summary": en_data["summary"],
        "experience": [
            {"company": e["company"], "role": e["role"], "bullets": e["bullets"]}
            for e in en_data["experience"]
        ],
        "projects": [
            {"name": p["name"], "bullets": p["bullets"]}
            for p in en_data["projects"]
        ],
    }

    prompt = f"""You are a resume tailoring expert. Rewrite the candidate's resume content to match the job description.

STRICT RULES:
1. Every bullet: Problem first, then tools/strategy used, then quantified outcome
2. Bold key tools and numbers with **asterisks** like **Python**, **15%**, **CUDA**
3. Write like an engineer — direct, specific, no fluff
4. Never invent skills or numbers not in the original profile
5. Emphasise what matches the JD most — reorder bullets accordingly
6. Minimum 2 bullets per project
7. Do NOT use: leverage, utilize, spearhead, synergy, innovative, scalable, dynamic, robust, seamless, holistic, empower, transformative, streamline, cutting-edge, impactful

ORIGINAL PROFILE:
{json.dumps(profile, indent=2)}

JOB DESCRIPTION:
{jd[:4000]}

MODIFICATIONS REQUESTED:
{mods or "None"}

Return ONLY a JSON object. No markdown. No explanation. Exact schema:
{{"summary":"...","experience":[{{"company":"...","role":"...","bullets":["..."]}}],"projects":[{{"name":"...","bullets":["..."]}}]}}"""

    try:
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = resp.content[0].text.strip()

        # Strip any accidental markdown code fences
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
        if raw.endswith("```"):
            raw = raw.rsplit("```", 1)[0]
        raw = raw.strip()

        tailored = json.loads(raw)
        result = copy.deepcopy(en_data)

        if "summary" in tailored:
            result["summary"] = tailored["summary"]

        for i, exp in enumerate(tailored.get("experience", [])):
            if i < len(result["experience"]) and exp.get("bullets"):
                result["experience"][i] = dict(result["experience"][i])
                result["experience"][i]["bullets"] = exp["bullets"]

        for i, proj in enumerate(tailored.get("projects", [])):
            if i < len(result["projects"]) and proj.get("bullets"):
                result["projects"][i] = dict(result["projects"][i])
                result["projects"][i]["bullets"] = proj["bullets"]

        return result

    except Exception as e:
        app.logger.error(f"Claude tailoring failed: {e}\n{traceback.format_exc()}")
        return en_data  # fall back to original


def _clean_json(raw: str) -> str:
    """Strip markdown fences from a Claude response."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
    if raw.endswith("```"):
        raw = raw.rsplit("```", 1)[0]
    return raw.strip()


def _haiku_call(prompt: str, max_tokens: int = 800) -> str | None:
    """Call Claude Haiku — cheap, fast, for content tasks."""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not (_HAS_CLAUDE and api_key):
        return None
    try:
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}]
        )
        return resp.content[0].text
    except Exception as e:
        app.logger.error(f"Haiku call failed: {e}")
        return None


def tailor_cover_letter(cl_data: dict, jd: str, mods: str) -> dict:
    """Rewrite cover letter opening/body to match JD — uses Haiku."""
    if not jd:
        return cl_data
    prompt = f"""Rewrite this cover letter body to match the job description.

Current body: {cl_data.get('body', '')[:500]}
Role applied for: {cl_data.get('role', '')}
Company: {cl_data.get('company', '')}

JD (first 800 chars): {jd[:800]}
Extra instructions: {mods or 'None'}

Rules:
- 3–4 sentences, formal tone
- Include exact keywords from JD naturally
- No banned words: leverage, utilize, spearhead, synergy, robust, streamline, innovative
- Return ONLY JSON, no markdown: {{"body": "...", "role": "...", "company": "..."}}"""

    raw = _haiku_call(prompt, max_tokens=600)
    if not raw:
        return cl_data
    try:
        result = copy.deepcopy(cl_data)
        result.update(json.loads(_clean_json(raw)))
        return result
    except Exception:
        return cl_data


def keyword_boost(en_data: dict, missing: list, jd: str) -> dict:
    """Targeted rewrite: inject missing keywords into existing bullets without adding projects."""
    if not missing:
        return en_data

    # Flatten bullets with section tags
    bullets = []
    for exp in en_data.get("experience", []):
        for b in exp.get("bullets", []):
            bullets.append(b)
    for proj in en_data.get("projects", []):
        for b in proj.get("bullets", []):
            bullets.append(b)

    numbered = "\n".join(f"{i+1}. {b}" for i, b in enumerate(bullets[:18]))
    prompt = f"""Resume bullets (numbered):
{numbered}

Missing keywords to add: {', '.join(missing[:8])}
JD context: {jd[:400]}

Rewrite only the 3–4 most relevant bullets to include the missing keywords naturally.
Keep PSI structure (Problem → Tool/strategy → Quantified result). Bold tools/numbers with **asterisks**.
Do NOT invent new facts. Use simple direct language.

Return ONLY a JSON array — only changed bullets:
[{{"index": 1, "text": "..."}}]"""

    raw = _haiku_call(prompt, max_tokens=900)
    if not raw:
        return en_data
    try:
        changes = {c["index"]: c["text"] for c in json.loads(_clean_json(raw))}
    except Exception:
        return en_data

    result = copy.deepcopy(en_data)
    idx = 1
    for exp in result.get("experience", []):
        for j in range(len(exp.get("bullets", []))):
            if idx in changes:
                exp["bullets"][j] = changes[idx]
            idx += 1
    for proj in result.get("projects", []):
        for j in range(len(proj.get("bullets", []))):
            if idx in changes:
                proj["bullets"][j] = changes[idx]
            idx += 1
    return result


def _github_search(keywords: list) -> dict:
    """Search GitHub REST API for a relevant repo, return name/description/readme."""
    import urllib.request, urllib.parse
    query = urllib.parse.quote(" ".join(keywords[:3]))
    url = f"https://api.github.com/search/repositories?q={query}&sort=stars&per_page=5"
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "JobTailor/1.0",
                          "Accept": "application/vnd.github.v3+json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            items = json.loads(r.read()).get("items", [])
        if not items:
            return {}
        repo = items[0]
        readme = ""
        rurl = f"https://api.github.com/repos/{repo['full_name']}/readme"
        try:
            req2 = urllib.request.Request(
                rurl, headers={"User-Agent": "JobTailor/1.0",
                               "Accept": "application/vnd.github.v3.raw"})
            with urllib.request.urlopen(req2, timeout=8) as r2:
                readme = r2.read().decode("utf-8", errors="ignore")[:1500]
        except Exception:
            pass
        return {"name": repo["name"], "description": repo.get("description", ""),
                "url": repo["html_url"], "readme": readme}
    except Exception as e:
        app.logger.warning(f"GitHub search failed: {e}")
        return {}


def create_project(github: dict, tech_missing: list, jd: str) -> dict | None:
    """Use Haiku to create an adapted project entry from a GitHub reference."""
    prompt = f"""Create a resume project entry for a student applying to this role.

Keywords to include: {', '.join(tech_missing[:6])}
Reference repo (change all names/context — this is inspiration only):
  Name: {github.get('name', 'N/A')}
  Description: {github.get('description', '')}
  README: {github.get('readme', '')[:600]}

JD context: {jd[:400]}

Rules:
- 2–3 bullets, PSI format: Problem → Strategy (tools used) → Quantified result
- Bold tools and numbers with **asterisks**
- Rename the project completely to fit an engineering/academic context
- No banned words: leverage, utilize, spearhead, synergy, robust, streamline, innovative

Return ONLY JSON, no markdown:
{{"name": "Project Title — Tool1, Tool2", "dates": "Jan 2025–Apr 2025", "bullets": ["...", "..."]}}"""

    raw = _haiku_call(prompt, max_tokens=700)
    if not raw:
        return None
    try:
        return json.loads(_clean_json(raw))
    except Exception:
        return None


def extract_pdf_text(file_bytes: bytes) -> str:
    if not _HAS_PDFPLUMBER:
        return ""
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            return "\n".join(p.extract_text() or "" for p in pdf.pages)
    except Exception:
        return ""


# ═══════════════════════════════════════════════════════════════════════════════
# Routes
# ═══════════════════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    claude_on = _HAS_CLAUDE and bool(os.environ.get("ANTHROPIC_API_KEY"))
    return render_template("index.html", claude_available=claude_on)


@app.route("/api/status")
def api_status():
    return jsonify({
        "ok": True,
        "claude": _HAS_CLAUDE and bool(os.environ.get("ANTHROPIC_API_KEY")),
        "pdfplumber": _HAS_PDFPLUMBER,
        "sessions": len(_STORE),
    })


@app.route("/api/upload", methods=["POST"])
def api_upload():
    sid = request.form.get("sid") or str(uuid.uuid4())
    store = store_get(sid)
    uploaded = []

    if "photo" in request.files:
        f = request.files["photo"]
        if f and f.filename:
            ext = f.filename.rsplit(".", 1)[-1].lower()
            if ext in {"png", "jpg", "jpeg", "webp"}:
                path = os.path.join(UPLOAD_DIR, f"{sid}_photo.{ext}")
                f.save(path)
                store["photo_path"] = path
                uploaded.append("photo")

    resume_text_len = 0
    if "resume" in request.files:
        f = request.files["resume"]
        if f and f.filename and f.filename.lower().endswith(".pdf"):
            data = f.read()
            text = extract_pdf_text(data)
            store["uploaded_resume_text"] = text
            resume_text_len = len(text)
            uploaded.append("resume")

    return jsonify({"sid": sid, "uploaded": uploaded,
                    "resume_text_len": resume_text_len})


@app.route("/api/generate", methods=["POST"])
def api_generate():
    body  = request.get_json(force=True, silent=True) or {}
    sid   = body.get("sid") or str(uuid.uuid4())
    jd    = body.get("jd", "").strip()
    mods  = body.get("modifications", "").strip()
    store = store_get(sid)

    store["jd"]   = jd
    store["mods"] = mods

    # Tailor content (Sonnet for resume, Haiku for cover letter)
    en_data  = tailor_with_claude(copy.deepcopy(EN), jd, mods)
    de_data  = copy.deepcopy(DE)
    cl_en_tailored = tailor_cover_letter(copy.deepcopy(CL_EN), jd, mods)
    cl_de_tailored = tailor_cover_letter(copy.deepcopy(CL_DE), jd, mods)

    # Build PDFs
    try:
        photo = store.get("photo_path", "")
        paths = generate_pdfs(en_data, de_data, cl_en_tailored, cl_de_tailored, photo, sid)
        store["pdfs"]    = paths
        store["en_data"] = en_data
        store["cl_en"]   = cl_en_tailored
        store["cl_de"]   = cl_de_tailored
    except Exception as e:
        app.logger.error(f"PDF generation error: {e}\n{traceback.format_exc()}")
        return jsonify({"error": f"PDF generation failed: {e}"}), 500

    # ATS score — always compute (score=0 if no JD)
    resume_text = get_resume_text_from_data(en_data)
    ats = score_resume(resume_text, jd) if jd else {"score": 0, "grade": "N/A",
        "matched": [], "missing": [], "tech_in_jd": [], "tech_missing": [],
        "total_keywords": 0, "match_count": 0}
    store["ats"] = ats

    claude_used = _HAS_CLAUDE and bool(os.environ.get("ANTHROPIC_API_KEY")) and bool(jd)
    return jsonify({
        "sid": sid,
        "ats": ats,
        "docs": list(paths.keys()),
        "claude_used": claude_used,
    })


@app.route("/api/revise", methods=["POST"])
def api_revise():
    body     = request.get_json(force=True, silent=True) or {}
    sid      = body.get("sid", "")
    feedback = body.get("feedback", "").strip()

    if not sid:
        return jsonify({"error": "No session ID — generate first"}), 400
    if not feedback:
        return jsonify({"error": "No feedback provided"}), 400

    store = store_get(sid)
    prev  = store.get("mods", "")
    combined = (prev + "\n\nRevision:\n" + feedback).strip()
    store["mods"] = combined

    jd    = store.get("jd", "")
    photo = store.get("photo_path", "")

    en_data = tailor_with_claude(copy.deepcopy(EN), jd, combined)
    de_data = copy.deepcopy(DE)
    cl_en_tailored = tailor_cover_letter(copy.deepcopy(CL_EN), jd, combined)
    cl_de_tailored = tailor_cover_letter(copy.deepcopy(CL_DE), jd, combined)

    try:
        paths = generate_pdfs(en_data, de_data, cl_en_tailored, cl_de_tailored, photo, sid)
        store["pdfs"]    = paths
        store["en_data"] = en_data
        store["cl_en"]   = cl_en_tailored
        store["cl_de"]   = cl_de_tailored
    except Exception as e:
        return jsonify({"error": f"PDF generation failed: {e}"}), 500

    resume_text = get_resume_text_from_data(en_data)
    ats = score_resume(resume_text, jd) if jd else {"score": 0, "grade": "N/A",
        "matched": [], "missing": [], "tech_in_jd": [], "tech_missing": [],
        "total_keywords": 0, "match_count": 0}
    store["ats"] = ats

    return jsonify({"sid": sid, "ats": ats, "docs": list(paths.keys())})


@app.route("/api/keyword-boost", methods=["POST"])
def api_keyword_boost():
    body = request.get_json(force=True, silent=True) or {}
    sid  = body.get("sid", "")
    if not sid:
        return jsonify({"error": "No session ID — generate first"}), 400

    store   = store_get(sid)
    jd      = store.get("jd", "")
    ats     = store.get("ats", {})
    missing = ats.get("missing", [])

    if not missing:
        return jsonify({"error": "No missing keywords — score is already strong"}), 400

    en_data = copy.deepcopy(store.get("en_data", copy.deepcopy(EN)))
    en_data = keyword_boost(en_data, missing, jd)

    de_data        = copy.deepcopy(DE)
    cl_en_tailored = store.get("cl_en", copy.deepcopy(CL_EN))
    cl_de_tailored = store.get("cl_de", copy.deepcopy(CL_DE))
    photo          = store.get("photo_path", "")

    try:
        paths = generate_pdfs(en_data, de_data, cl_en_tailored, cl_de_tailored, photo, sid)
        store["pdfs"]    = paths
        store["en_data"] = en_data
    except Exception as e:
        return jsonify({"error": f"PDF generation failed: {e}"}), 500

    resume_text = get_resume_text_from_data(en_data)
    new_ats = score_resume(resume_text, jd) if jd else store["ats"]
    store["ats"] = new_ats

    return jsonify({"sid": sid, "ats": new_ats, "docs": list(paths.keys())})


@app.route("/api/project-agent", methods=["POST"])
def api_project_agent():
    body = request.get_json(force=True, silent=True) or {}
    sid  = body.get("sid", "")
    if not sid:
        return jsonify({"error": "No session ID — generate first"}), 400

    store        = store_get(sid)
    jd           = store.get("jd", "")
    ats          = store.get("ats", {})
    tech_missing = ats.get("tech_missing", [])

    if not tech_missing:
        return jsonify({"error": "No missing tech keywords — score is already strong"}), 400

    # Step 1: find a GitHub reference
    github_info = _github_search(tech_missing[:3])

    # Step 2: Claude Haiku creates an adapted project entry
    new_project = create_project(github_info, tech_missing, jd)
    if not new_project:
        return jsonify({"error": "Could not create project — check ANTHROPIC_API_KEY"}), 500

    # Step 3: prepend project and regenerate
    en_data = copy.deepcopy(store.get("en_data", copy.deepcopy(EN)))
    en_data["projects"].insert(0, new_project)

    de_data        = copy.deepcopy(DE)
    cl_en_tailored = store.get("cl_en", copy.deepcopy(CL_EN))
    cl_de_tailored = store.get("cl_de", copy.deepcopy(CL_DE))
    photo          = store.get("photo_path", "")

    try:
        paths = generate_pdfs(en_data, de_data, cl_en_tailored, cl_de_tailored, photo, sid)
        store["pdfs"]    = paths
        store["en_data"] = en_data
    except Exception as e:
        return jsonify({"error": f"PDF generation failed: {e}"}), 500

    ats_before   = ats.get("score", 0)
    resume_text  = get_resume_text_from_data(en_data)
    new_ats      = score_resume(resume_text, jd) if jd else ats
    store["ats"] = new_ats

    return jsonify({
        "sid":         sid,
        "new_project": new_project,
        "ats_before":  ats_before,
        "ats_after":   new_ats.get("score", 0),
        "github_url":  github_info.get("url", ""),
        "ats":         new_ats,
        "docs":        list(paths.keys()),
    })


@app.route("/api/score", methods=["POST"])
def api_score():
    body  = request.get_json(force=True, silent=True) or {}
    jd    = body.get("jd", "").strip()
    sid   = body.get("sid", "")

    if not jd:
        return jsonify({"error": "No JD provided"}), 400

    store = store_get(sid) if sid else {}
    text  = store.get("uploaded_resume_text") or get_resume_text_from_data(EN)
    result = score_resume(text, jd)
    return jsonify(result)


@app.route("/api/preview/<sid>/<doc>/<lang>")
def api_preview(sid, doc, lang):
    return serve_pdf(sid, doc, lang, inline=True)


@app.route("/api/download/<sid>/<doc>/<lang>")
def api_download(sid, doc, lang):
    return serve_pdf(sid, doc, lang, inline=False)


def serve_pdf(sid, doc, lang, inline):
    store = store_get(sid)
    key   = f"{doc}_{lang}"
    pdfs  = store.get("pdfs", {})
    fname = f"shefin_{doc}_{lang}.pdf"

    if key in pdfs and os.path.isfile(pdfs[key]):
        return send_file(pdfs[key], mimetype="application/pdf",
                         as_attachment=not inline, download_name=fname)

    # Fallback: build on the fly from base data
    try:
        photo = store.get("photo_path", PHOTO_PATH)
        if not os.path.isfile(photo):
            photo = ""
        if doc == "resume":
            obj = build_resume(EN if lang == "EN" else DE, photo)
        else:
            obj = build_cover_letter(CL_EN if lang == "EN" else CL_DE)
        buf = io.BytesIO(pdf_bytes(obj))
        buf.seek(0)
        return send_file(buf, mimetype="application/pdf",
                         as_attachment=not inline, download_name=fname)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Run ────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    claude_on = _HAS_CLAUDE and bool(os.environ.get("ANTHROPIC_API_KEY"))
    print("=" * 58)
    print("  Job Tailor  →  http://localhost:5001")
    print(f"  Claude AI   : {'ACTIVE' if claude_on else 'OFF  (set ANTHROPIC_API_KEY)'}")
    print(f"  PDF extract : {'YES' if _HAS_PDFPLUMBER else 'NO   (pip install pdfplumber)'}")
    print("=" * 58)
    app.run(host="0.0.0.0", port=5001, debug=False, threaded=True)
