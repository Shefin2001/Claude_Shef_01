"""
app.py  –  Job Tailor web application (Flask)

Run:
    cd C:\\Users\\Shefin\\Claude_Job_tailor
    python app.py

Then open:  http://localhost:5000
"""

import os, sys, json, uuid, io, copy, time, threading
import warnings
warnings.filterwarnings("ignore")

from flask import (Flask, render_template, request, jsonify,
                   send_file, session as flask_session)
from werkzeug.utils import secure_filename

# ── Local modules ─────────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from generate_pdfs import (build_resume, build_cover_letter, build_all,
                            EN, DE, CL_EN, CL_DE, PHOTO_PATH, SCRIPT_DIR as _GEN_DIR)
from ats_scorer import score_resume, get_resume_text_from_data

# ── Optional: Anthropic Claude API for intelligent tailoring ──────────────────
try:
    import anthropic
    _ANTHROPIC_AVAILABLE = True
except ImportError:
    _ANTHROPIC_AVAILABLE = False

# ── Optional: pdfplumber for PDF text extraction ──────────────────────────────
try:
    import pdfplumber
    _PDFPLUMBER_AVAILABLE = True
except ImportError:
    _PDFPLUMBER_AVAILABLE = False

# ── App setup ─────────────────────────────────────────────────────────────────
app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("FLASK_SECRET", os.urandom(32))
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32 MB

UPLOAD_DIR  = os.path.join(SCRIPT_DIR, "uploads")
OUTPUT_DIR  = os.path.join(SCRIPT_DIR, "generated")
ALLOWED_IMG = {"png", "jpg", "jpeg", "gif", "webp"}
ALLOWED_PDF = {"pdf"}

for d in (UPLOAD_DIR, OUTPUT_DIR):
    os.makedirs(d, exist_ok=True)

# ── In-memory session store  (keyed by sid) ───────────────────────────────────
# Each entry: { photo_path, resume_text, jd, mods, pdfs:{key:filepath}, ats:{} }
_STORE: dict = {}
_STORE_LOCK  = threading.Lock()

SESSION_TTL = 3600 * 8  # 8 hours

def _purge_old():
    """Remove sessions older than SESSION_TTL."""
    now = time.time()
    with _STORE_LOCK:
        stale = [k for k, v in _STORE.items()
                 if now - v.get("ts", 0) > SESSION_TTL]
        for k in stale:
            del _STORE[k]


def _get_store(sid: str) -> dict:
    with _STORE_LOCK:
        if sid not in _STORE:
            _STORE[sid] = {"ts": time.time()}
        _STORE[sid]["ts"] = time.time()
        return _STORE[sid]


# ── PDF helpers ───────────────────────────────────────────────────────────────

def _pdf_bytes(pdf_obj) -> bytes:
    """Get PDF bytes from an fpdf object."""
    return bytes(pdf_obj.output())


def _generate_pdfs(en_data: dict, de_data: dict,
                   cl_en_data: dict, cl_de_data: dict,
                   photo_path: str, sid: str) -> dict:
    """Build all 4 PDFs and save to OUTPUT_DIR. Returns {key: filepath}."""
    photo = photo_path if photo_path and os.path.isfile(photo_path) else PHOTO_PATH
    if not os.path.isfile(photo):
        photo = ""

    pairs = [
        (build_resume(en_data, photo),      f"{sid}_resume_EN.pdf"),
        (build_resume(de_data, photo),      f"{sid}_resume_DE.pdf"),
        (build_cover_letter(cl_en_data),    f"{sid}_cl_EN.pdf"),
        (build_cover_letter(cl_de_data),    f"{sid}_cl_DE.pdf"),
    ]
    paths = {}
    keys  = ["resume_EN", "resume_DE", "cl_EN", "cl_DE"]
    for (pdf_obj, fname), key in zip(pairs, keys):
        out = os.path.join(OUTPUT_DIR, fname)
        pdf_obj.output(out)
        paths[key] = out
    return paths


# ── Claude tailoring (optional) ───────────────────────────────────────────────

def _tailor_with_claude(en_data: dict, jd: str, mods: str) -> dict:
    """
    Use Claude API to rewrite summary and bullets to better match the JD.
    Falls back to original en_data if API unavailable or call fails.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not (_ANTHROPIC_AVAILABLE and api_key):
        return en_data

    # Build a compact profile for the prompt
    profile = {
        "summary":    en_data["summary"],
        "experience": [{"company": e["company"], "role": e["role"],
                        "bullets": e["bullets"]}
                       for e in en_data["experience"]],
        "projects":   [{"name": p["name"], "bullets": p["bullets"]}
                       for p in en_data["projects"]],
    }

    prompt = f"""You are a professional resume tailoring specialist.

RULES (non-negotiable):
1. Every bullet must follow PSI format: Problem → Strategy (specific tools/skills used) → Solution → Impact (quantified where possible)
2. NEVER use: leverage, utilize, spearhead, synergy, holistic, robust, streamline, cutting-edge, dynamic, innovative, impactful, seamless, empower, transformative, proactive, game-changer, paradigm, ecosystem, scalable, next-generation, revolutionize, best-in-class
3. Write like a human engineer explaining their work — direct, grounded, specific
4. Keep ALL facts accurate — never invent skills, tools, or numbers not in the profile
5. Emphasise skills and experiences most relevant to the JD
6. Reorder bullets to put most JD-relevant first
7. Minimum 2 bullets per project

CANDIDATE PROFILE (Python dict):
{json.dumps(profile, indent=2)}

JOB DESCRIPTION:
{jd[:4000]}

SPECIFIC MODIFICATIONS REQUESTED BY CANDIDATE:
{mods or "(none)"}

Return ONLY valid JSON with this exact structure (no markdown fences, no commentary):
{{
  "summary": "...",
  "experience": [
    {{"company": "...", "role": "...", "bullets": ["...", "..."]}}
  ],
  "projects": [
    {{"name": "...", "bullets": ["...", "..."]}}
  ]
}}"""

    try:
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = resp.content[0].text.strip()
        # Strip accidental markdown fences
        raw = raw.lstrip("```json").lstrip("```").rstrip("```").strip()
        tailored = json.loads(raw)

        result = copy.deepcopy(en_data)
        result["summary"] = tailored.get("summary", en_data["summary"])

        for i, exp in enumerate(tailored.get("experience", [])):
            if i < len(result["experience"]):
                result["experience"][i] = dict(result["experience"][i])
                result["experience"][i]["bullets"] = exp.get(
                    "bullets", result["experience"][i]["bullets"])

        for i, proj in enumerate(tailored.get("projects", [])):
            if i < len(result["projects"]):
                result["projects"][i] = dict(result["projects"][i])
                result["projects"][i]["bullets"] = proj.get(
                    "bullets", result["projects"][i]["bullets"])

        return result

    except Exception as exc:
        app.logger.warning(f"Claude tailoring failed: {exc}")
        return en_data


def _extract_pdf_text(file_bytes: bytes) -> str:
    """Extract plain text from uploaded PDF bytes."""
    if not _PDFPLUMBER_AVAILABLE:
        return ""
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception:
        return ""


# ═══════════════════════════════════════════════════════════════════════════════
# Routes
# ═══════════════════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    _purge_old()
    return render_template("index.html",
                           claude_available=(_ANTHROPIC_AVAILABLE and
                                             bool(os.environ.get("ANTHROPIC_API_KEY"))))


# ── Upload photo / resume ─────────────────────────────────────────────────────

@app.route("/api/upload", methods=["POST"])
def upload():
    sid = request.form.get("sid") or str(uuid.uuid4())
    store = _get_store(sid)
    result = {"sid": sid, "uploaded": []}

    # Photo
    if "photo" in request.files:
        f = request.files["photo"]
        if f and f.filename:
            ext = f.filename.rsplit(".", 1)[-1].lower()
            if ext in ALLOWED_IMG:
                fname = f"{sid}_photo.{ext}"
                path  = os.path.join(UPLOAD_DIR, fname)
                f.save(path)
                store["photo_path"] = path
                result["uploaded"].append("photo")

    # Resume PDF (for text extraction / ATS pre-score)
    if "resume" in request.files:
        f = request.files["resume"]
        if f and f.filename:
            ext = f.filename.rsplit(".", 1)[-1].lower()
            if ext in ALLOWED_PDF:
                data = f.read()
                text = _extract_pdf_text(data)
                store["uploaded_resume_text"] = text
                result["uploaded"].append("resume")
                result["resume_text_len"] = len(text)

    return jsonify(result)


# ── Generate tailored PDFs ────────────────────────────────────────────────────

@app.route("/api/generate", methods=["POST"])
def generate():
    body  = request.get_json(silent=True) or {}
    sid   = body.get("sid") or str(uuid.uuid4())
    jd    = body.get("jd", "").strip()
    mods  = body.get("modifications", "").strip()
    store = _get_store(sid)

    store["jd"]   = jd
    store["mods"] = mods

    # Decide photo
    photo_path = store.get("photo_path", PHOTO_PATH)

    # Tailor EN data (with Claude if available, else use base)
    en_data = _tailor_with_claude(copy.deepcopy(EN), jd, mods)
    de_data = copy.deepcopy(DE)

    # Generate PDFs
    try:
        paths = _generate_pdfs(en_data, de_data, CL_EN, CL_DE, photo_path, sid)
        store["pdfs"] = paths
    except Exception as exc:
        app.logger.error(f"PDF generation error: {exc}")
        return jsonify({"error": str(exc)}), 500

    # ATS score
    resume_text = get_resume_text_from_data(en_data)
    ats = score_resume(resume_text, jd) if jd else None
    store["ats"] = ats

    return jsonify({
        "sid":  sid,
        "ats":  ats,
        "docs": list(paths.keys()),
        "claude_used": (_ANTHROPIC_AVAILABLE and
                        bool(os.environ.get("ANTHROPIC_API_KEY")) and
                        bool(jd)),
    })


# ── Revise with feedback ──────────────────────────────────────────────────────

@app.route("/api/revise", methods=["POST"])
def revise():
    body     = request.get_json(silent=True) or {}
    sid      = body.get("sid", "")
    feedback = body.get("feedback", "").strip()
    store    = _get_store(sid)

    if not feedback:
        return jsonify({"error": "No feedback provided"}), 400

    # Append feedback to existing mods and re-run generate
    prev_mods = store.get("mods", "")
    combined  = (prev_mods + "\n\nRevision feedback:\n" + feedback).strip()
    store["mods"] = combined

    jd         = store.get("jd", "")
    photo_path = store.get("photo_path", PHOTO_PATH)

    en_data = _tailor_with_claude(copy.deepcopy(EN), jd, combined)
    de_data = copy.deepcopy(DE)

    try:
        paths = _generate_pdfs(en_data, de_data, CL_EN, CL_DE, photo_path, sid)
        store["pdfs"] = paths
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

    resume_text = get_resume_text_from_data(en_data)
    ats = score_resume(resume_text, jd) if jd else None
    store["ats"] = ats

    return jsonify({"sid": sid, "ats": ats, "docs": list(paths.keys())})


# ── ATS score only (no regen) ─────────────────────────────────────────────────

@app.route("/api/score", methods=["POST"])
def ats_score():
    body  = request.get_json(silent=True) or {}
    jd    = body.get("jd", "").strip()
    sid   = body.get("sid", "")
    store = _get_store(sid) if sid else {}

    resume_text = store.get("uploaded_resume_text", "")
    if not resume_text:
        # Fall back to scoring the built-in EN data
        resume_text = get_resume_text_from_data(EN)

    result = score_resume(resume_text, jd)
    return jsonify(result)


# ── Preview PDF (inline) ──────────────────────────────────────────────────────

@app.route("/api/preview/<sid>/<doc>/<lang>")
def preview(sid: str, doc: str, lang: str):
    return _serve_pdf(sid, doc, lang, inline=True)


# ── Download PDF ──────────────────────────────────────────────────────────────

@app.route("/api/download/<sid>/<doc>/<lang>")
def download(sid: str, doc: str, lang: str):
    return _serve_pdf(sid, doc, lang, inline=False)


def _serve_pdf(sid: str, doc: str, lang: str, inline: bool):
    """Shared helper for preview and download."""
    store = _get_store(sid)
    key   = f"{doc}_{lang}"   # e.g. resume_EN, cl_DE
    pdfs  = store.get("pdfs", {})

    if key not in pdfs or not os.path.isfile(pdfs[key]):
        # Fall back: generate from base data on the fly
        photo = store.get("photo_path", PHOTO_PATH)
        if not os.path.isfile(photo):
            photo = ""
        try:
            if doc == "resume":
                data = EN if lang == "EN" else DE
                pdf_bytes = _pdf_bytes(build_resume(data, photo))
            else:
                data = CL_EN if lang == "EN" else CL_DE
                pdf_bytes = _pdf_bytes(build_cover_letter(data))
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

        buf = io.BytesIO(pdf_bytes)
        buf.seek(0)
        fname = f"shefin_{doc}_{lang}.pdf"
        return send_file(buf, mimetype="application/pdf",
                         as_attachment=not inline,
                         download_name=fname)

    fname = f"shefin_{doc}_{lang}.pdf"
    return send_file(pdfs[key], mimetype="application/pdf",
                     as_attachment=not inline,
                     download_name=fname)


# ── Status ────────────────────────────────────────────────────────────────────

@app.route("/api/status")
def status():
    return jsonify({
        "ok":             True,
        "claude":         _ANTHROPIC_AVAILABLE and bool(os.environ.get("ANTHROPIC_API_KEY")),
        "pdfplumber":     _PDFPLUMBER_AVAILABLE,
        "active_sessions": len(_STORE),
    })


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("  Job Tailor  –  http://localhost:5000")
    print(f"  Claude API : {'YES' if _ANTHROPIC_AVAILABLE and os.environ.get('ANTHROPIC_API_KEY') else 'NO (set ANTHROPIC_API_KEY to enable)'}")
    print(f"  pdfplumber : {'YES' if _PDFPLUMBER_AVAILABLE else 'NO (pip install pdfplumber)'}")
    print("=" * 60)
    app.run(host="0.0.0.0", port=5000, debug=False)
