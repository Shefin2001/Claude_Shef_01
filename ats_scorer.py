"""
ats_scorer.py  –  Keyword-based ATS scoring for the Job Tailor web app.

score_resume(resume_text, jd_text) -> dict
  Returns: score (int 0-100), matched keywords, missing keywords,
           tech gap list, and per-section breakdown.
"""

import re
from collections import Counter

# ── Abbreviation aliases (both directions: abbrev→full and full→abbrev) ───────
ALIASES: dict[str, str] = {
    # ML / AI
    "ml":   "machine learning",   "machine learning": "ml",
    "ai":   "artificial intelligence",
    "dl":   "deep learning",
    "nlp":  "natural language processing",
    "cv":   "computer vision",
    "llm":  "large language model",
    # Engineering / physics
    "fea":  "finite element analysis",
    "fem":  "finite element",       "finite element": "fem",
    "fvm":  "finite volume",        "finite volume":  "fvm",
    "cfd":  "computational fluid dynamics", "computational fluid dynamics": "cfd",
    "ode":  "ordinary differential equation",
    "pde":  "partial differential equation",
    "dsp":  "digital signal processing",    "signal processing": "dsp",
    "fft":  "fast fourier transform",
    "pid":  "proportional integral derivative",
    "daq":  "data acquisition",             "data acquisition": "daq",
    # HPC / systems
    "hpc":  "high performance computing",
    "gpu":  "graphics processing unit",
    "cpu":  "central processing unit",
    "mpi":  "message passing interface",
    # Software
    "api":  "application programming interface",
    "sdk":  "software development kit",
    "ci":   "continuous integration",
    "cd":   "continuous deployment",
    "oop":  "object oriented programming",
    "ide":  "integrated development environment",
    "rest": "representational state transfer",
    "sql":  "structured query language",
    "nosql":"not only sql",
    # German abbreviations common in job ads
    "wstud":"werkstudent",  "werkstudent": "working student",
}

def _expand_aliases(text: str) -> str:
    """Append alias expansions so both the abbreviation and its full form are searchable."""
    tl = text.lower()
    extras = []
    for abbrev, expansion in ALIASES.items():
        # Word-boundary match for short terms
        pat = r'\b' + re.escape(abbrev) + r'\b'
        if re.search(pat, tl):
            extras.append(expansion)
    return text + " " + " ".join(extras) if extras else text


def _stem(word: str) -> str:
    """Very lightweight suffix stripping — catches common engineering term variants."""
    for suffix, replacement in [
        ("ations", "ate"), ("ation", "ate"), ("ations", ""),
        ("ings", ""), ("ing", ""), ("ments", ""), ("ment", ""),
        ("ities", ""), ("ity", ""), ("ical", ""), ("ically", ""),
        ("ers", ""), ("er", ""), ("ies", "y"), ("ied", "y"),
        ("ness", ""), ("less", ""), ("able", ""), ("ible", ""),
        ("ive", ""), ("ous", ""), ("al", ""), ("ly", ""),
        ("ed", ""), ("es", ""), ("s", ""),
    ]:
        if word.endswith(suffix) and len(word) - len(suffix) > 3:
            return word[: len(word) - len(suffix)] + replacement
    return word


# ── Stop words ────────────────────────────────────────────────────────────────
STOP = {
    'the','a','an','and','or','but','in','on','at','to','for','of','with',
    'by','from','as','is','was','are','were','be','been','being','have',
    'has','had','do','does','did','will','would','could','should','may',
    'might','shall','can','need','our','your','their','its','we','you',
    'they','it','he','she','this','that','these','those','what','which',
    'who','whom','how','when','where','why','all','any','both','each',
    'more','most','other','some','such','than','then','too','very','just',
    'also','not','no','if','so','up','out','about','into','through','during',
    'before','after','above','below','between','under','again','further',
    'while','per','work','working','experience','knowledge','ability','good',
    'strong','well','using','use','used','including','etc','e.g','i.e',
    'responsible','duties','tasks','role','position','team','company',
    'candidate','applicant','required','preferred','plus','bonus','nice',
    'must','minimum','years','year','degree','bachelor','master','phd',
    'university','ideally','familiar','understanding','background','related',
    'relevant','within','across','support','ensure','maintain','manage',
    'develop','implement','create','build','design','write','written',
}

# ── Hard tech keyword patterns  ───────────────────────────────────────────────
TECH_PATTERNS = [
    # Languages & tools
    r'\bpython\b', r'\bmatlab\b', r'\bc\+\+\b', r'\bcuda\b', r'\bmpi\b',
    r'\bopenfoam\b', r'\bstar-ccm\+?\b', r'\bsimul[ei]nk\b', r'\babaqus\b',
    r'\bnumpy\b', r'\bscipy\b', r'\bpandas\b', r'\bmatplotlib\b',
    r'\bpytorch\b', r'\btensorflow\b', r'\bsklearn\b', r'\bscikit[- ]learn\b',
    r'\bgit\b', r'\bcmake\b', r'\bdocker\b', r'\bkubernetes\b',
    r'\blinux\b', r'\bubuntu\b', r'\bbash\b', r'\bshell\b',
    r'\bcupy\b', r'\basyncio\b', r'\brequests\b', r'\bscipy\b',
    r'\bvba\b', r'\bexcel\b', r'\blatex\b',
    # Domains
    r'\b(?:signal|image)\s+processing\b',
    r'\bdata\s+(?:pipeline|analysis|processing|acquisition)\b',
    r'\b(?:finite\s+element|finite\s+volume|fem|fvm)\b',
    r'\b(?:computational\s+)?(?:fluid\s+dynamics|cfd)\b',
    r'\b(?:numerical\s+)?simulation\b',
    r'\bvibro[-\s]?acoustics?\b', r'\bvibration\b', r'\bacoustics?\b',
    r'\bnoise\b', r'\bfrequency\s+(?:analysis|response|domain)\b',
    r'\bfft\b', r'\bspectral\b', r'\bmodal\b', r'\bdamping\b',
    r'\btest\s*bench\b', r'\btest\s*stand\b', r'\bprüfstand\b',
    r'\bmeasurement\b', r'\bsensor\b', r'\btransducer\b', r'\bcalibration\b',
    r'\bdaq\b', r'\bdata\s+acquisition\b',
    r'\bembedded\b', r'\breal[-\s]?time\b', r'\bhardware\b', r'\bfirmware\b',
    r'\bmicrocontroller\b', r'\barduino\b', r'\bfpga\b',
    r'\bmechanics\b', r'\bstructural\b', r'\bfem\b', r'\bfea\b',
    r'\bagile\b', r'\bscrum\b', r'\bci/cd\b', r'\bdevops\b',
    r'\bapi\b', r'\bsdk\b', r'\brest\b', r'\bjson\b',
    r'\bgpu\b', r'\bhpc\b', r'\bmulti[-\s]?thread\b',
    r'\bwerkstudent\b', r'\bmasterarbeit\b', r'\bpraktikum\b',
    r'\bmehatronik\b', r'\bmechatronik?\b', r'\bmechatronic\b',
    r'\bautonomo\w*\b', r'\brobot\w*\b', r'\bcontrol\s+system\b',
    r'\bpid\b', r'\bstate\s+space\b',
    r'\brans\b', r'\bles\b', r'\burans\b', r'\bturbulence\b',
    r'\bopengl\b', r'\bvtk\b', r'\bparaview\b',
    r'\bansys\b', r'\bcomsol\b', r'\bnastran\b',
]

# ── Helpers ───────────────────────────────────────────────────────────────────

def _normalise(text: str) -> str:
    return re.sub(r'[^\w\s\+\-/]', ' ', text.lower())


def _extract_words(text: str) -> list[str]:
    norm = _normalise(_expand_aliases(text))
    return [w for w in norm.split() if w not in STOP and len(w) > 2]


def _extract_tech(text: str) -> set[str]:
    expanded = _expand_aliases(text)
    found = set()
    tl = expanded.lower()
    for pat in TECH_PATTERNS:
        m = re.search(pat, tl)
        if m:
            found.add(m.group(0).strip())
    return found


def _top_keywords(text: str, n=60) -> list[str]:
    """Extract top n keywords, grouping variants by stem so 'measuring' and
    'measurement' both boost the same concept. Returns original word forms
    so substring matching against resume text still works."""
    words = _extract_words(text)
    # Count each word normally
    counts = Counter(words)
    # Also accumulate counts by stem so morphological variants are merged
    stem_totals: dict[str, int] = {}
    stem_best: dict[str, str] = {}   # stem → most common original form
    for w, c in counts.items():
        if len(w) <= 3 or w.isdigit():
            continue
        s = _stem(w)
        stem_totals[s] = stem_totals.get(s, 0) + c
        if s not in stem_best or counts[w] > counts[stem_best[s]]:
            stem_best[s] = w
    ranked = sorted(stem_totals.items(), key=lambda x: x[1], reverse=True)
    return [stem_best[s] for s, _ in ranked if len(stem_best[s]) > 3][:n]


# ── Public API ────────────────────────────────────────────────────────────────

def score_resume(resume_text: str, jd_text: str) -> dict:
    """
    Score resume_text against jd_text.

    Returns dict:
      score          – int 0-100
      matched        – list[str]  keywords found in both JD and resume
      missing        – list[str]  JD keywords absent from resume (priority: tech first)
      tech_in_jd     – list[str]  tech keywords detected in JD
      tech_missing   – list[str]  tech keywords from JD not in resume
      total_keywords – int
      match_count    – int
      grade          – str  e.g. "B+"
    """
    if not jd_text or not jd_text.strip():
        return {
            'score': 0, 'matched': [], 'missing': [],
            'tech_in_jd': [], 'tech_missing': [],
            'total_keywords': 0, 'match_count': 0,
            'grade': 'N/A', 'error': 'No job description provided.'
        }

    # Expand aliases in both texts so abbreviations and full forms cross-match
    resume_expanded = _expand_aliases(resume_text)
    resume_lower    = resume_expanded.lower()

    # 1. Tech keyword extraction
    tech_jd     = _extract_tech(jd_text)
    tech_resume = _extract_tech(resume_expanded)
    tech_missing = sorted(tech_jd - tech_resume)

    # 2. General keyword extraction from JD
    top_jd = _top_keywords(jd_text, n=60)

    # Combine: tech keywords + general top words (deduplicated)
    all_jd_kw = list(dict.fromkeys(list(tech_jd) + top_jd))

    if not all_jd_kw:
        return {
            'score': 50, 'matched': [], 'missing': [],
            'tech_in_jd': [], 'tech_missing': [],
            'total_keywords': 0, 'match_count': 0, 'grade': 'C'
        }

    # 3. Check which are present in resume
    matched, missing = [], []
    for kw in all_jd_kw:
        # Use word-boundary match for short keywords to avoid false positives
        if len(kw) <= 4:
            pattern = r'\b' + re.escape(kw) + r'\b'
            found = bool(re.search(pattern, resume_lower))
        else:
            found = kw in resume_lower
        (matched if found else missing).append(kw)

    # 4. Compute weighted score
    # Tech matches worth more (1.5x weight)
    tech_matched = [k for k in matched if k in tech_jd]
    non_tech_matched = [k for k in matched if k not in tech_jd]
    tech_total  = len(tech_jd)
    other_total = len(all_jd_kw) - tech_total

    tech_score  = (len(tech_matched)     / max(tech_total, 1))  * 60  # 60 pts from tech
    other_score = (len(non_tech_matched) / max(other_total, 1)) * 40  # 40 pts from general
    raw_score   = int(tech_score + other_score)

    # Clamp 5-98
    score = max(5, min(98, raw_score))

    # 5. Grade
    grade = ('A+' if score >= 95 else 'A'  if score >= 90 else
             'B+' if score >= 85 else 'B'  if score >= 80 else
             'C+' if score >= 75 else 'C'  if score >= 65 else
             'D+' if score >= 55 else 'D'  if score >= 45 else 'F')

    # 6. Prioritise missing list: tech first
    missing_tech  = [k for k in missing if k in tech_jd]
    missing_other = [k for k in missing if k not in tech_jd]
    priority_missing = (missing_tech + missing_other)[:25]

    return {
        'score':          score,
        'matched':        matched[:25],
        'missing':        priority_missing,
        'tech_in_jd':     sorted(tech_jd),
        'tech_missing':   tech_missing,
        'total_keywords': len(all_jd_kw),
        'match_count':    len(matched),
        'grade':          grade,
    }


def get_resume_text_from_data(data: dict) -> str:
    """Flatten resume data dict into plain text for scoring."""
    parts = [data.get('name', ''), data.get('summary', '')]
    for exp in data.get('experience', []):
        parts += [exp.get('company',''), exp.get('role','')]
        parts += exp.get('bullets', [])
    for proj in data.get('projects', []):
        parts += [proj.get('name','')]
        parts += proj.get('bullets', [])
    for cat, val in data.get('skills', []):
        parts += [cat, val]
    # Strip markdown bold markers
    text = ' '.join(parts)
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    return text


if __name__ == '__main__':
    # Quick smoke test
    sample_jd = """
    We are looking for a working student with experience in Python, MATLAB, and signal processing.
    You will work on vibroacoustic test benches, perform measurements, and analyse data.
    Knowledge of OpenFOAM or CFD is a plus. Familiarity with Git and CMake required.
    """
    sample_resume = """
    Python developer with experience in signal processing, MATLAB, and sensor systems.
    Built data pipelines using Python, pandas, numpy, scipy. GPU programming with CUDA.
    OpenFOAM simulations, Git, CMake, MPI.
    """
    result = score_resume(sample_resume, sample_jd)
    print(f"Score: {result['score']}  Grade: {result['grade']}")
    print(f"Matched ({result['match_count']}/{result['total_keywords']}): {result['matched']}")
    print(f"Missing: {result['missing']}")
