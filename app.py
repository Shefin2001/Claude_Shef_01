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

    # Tailor content
    en_data = tailor_with_claude(copy.deepcopy(EN), jd, mods)
    de_data = copy.deepcopy(DE)

    # Build PDFs
    try:
        photo = store.get("photo_path", "")
        paths = generate_pdfs(en_data, de_data, CL_EN, CL_DE, photo, sid)
        store["pdfs"] = paths
        store["en_data"] = en_data
    except Exception as e:
        app.logger.error(f"PDF generation error: {e}\n{traceback.format_exc()}")
        return jsonify({"error": f"PDF generation failed: {e}"}), 500

    # ATS score
    resume_text = get_resume_text_from_data(en_data)
    ats = score_resume(resume_text, jd) if jd else None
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

    try:
        paths = generate_pdfs(en_data, de_data, CL_EN, CL_DE, photo, sid)
        store["pdfs"]    = paths
        store["en_data"] = en_data
    except Exception as e:
        return jsonify({"error": f"PDF generation failed: {e}"}), 500

    resume_text = get_resume_text_from_data(en_data)
    ats = score_resume(resume_text, jd) if jd else None
    store["ats"] = ats

    return jsonify({"sid": sid, "ats": ats, "docs": list(paths.keys())})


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
