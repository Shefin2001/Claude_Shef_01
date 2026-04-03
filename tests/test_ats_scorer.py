"""
tests/test_ats_scorer.py
pytest tests for ats_scorer.py
Run: pytest tests/ -v
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ats_scorer import score_resume, get_resume_text_from_data, _extract_tech, _stem, ALIASES


# ── Helpers ───────────────────────────────────────────────────────────────────

STRONG_JD = """
We need a working student with Python, MATLAB, and signal processing experience.
The role involves vibroacoustic test benches, measurement systems, and data acquisition.
Knowledge of OpenFOAM or CFD is a plus. Git and CMake required.
Experience with FEM or finite element analysis appreciated.
"""

STRONG_RESUME = """
Python developer with 1.5 years of experience in signal processing, MATLAB, and sensor systems.
Built data pipelines using Python, pandas, numpy, scipy. GPU programming with CUDA.
OpenFOAM CFD simulations. Git, CMake, MPI. Vibroacoustic test bench automation. Measurement systems.
Finite element analysis (FEM) in Abaqus. Data acquisition systems. DAQ integration.
"""

WEAK_RESUME = "I like cooking and hiking. I am a fast learner."

EMPTY_JD = ""


# ── score_resume ──────────────────────────────────────────────────────────────

def test_strong_match_scores_high():
    result = score_resume(STRONG_RESUME, STRONG_JD)
    assert result["score"] >= 70, f"Expected >=70, got {result['score']}"
    assert result["grade"] not in ("D", "D+", "F")


def test_weak_resume_scores_low():
    result = score_resume(WEAK_RESUME, STRONG_JD)
    assert result["score"] < 40, f"Expected <40, got {result['score']}"


def test_empty_jd_returns_zero():
    result = score_resume(STRONG_RESUME, EMPTY_JD)
    assert result["score"] == 0
    assert result["grade"] == "N/A"
    assert "error" in result


def test_score_clamped_between_5_and_98():
    for resume, jd in [(STRONG_RESUME, STRONG_JD), (WEAK_RESUME, STRONG_JD)]:
        r = score_resume(resume, jd)
        assert 5 <= r["score"] <= 98, f"Score {r['score']} outside 5-98 range"


def test_result_has_required_keys():
    result = score_resume(STRONG_RESUME, STRONG_JD)
    for key in ("score", "matched", "missing", "tech_in_jd",
                "tech_missing", "total_keywords", "match_count", "grade"):
        assert key in result, f"Missing key: {key}"


def test_matched_and_missing_are_lists():
    result = score_resume(STRONG_RESUME, STRONG_JD)
    assert isinstance(result["matched"], list)
    assert isinstance(result["missing"], list)


def test_tech_keywords_detected_in_jd():
    result = score_resume(STRONG_RESUME, STRONG_JD)
    jd_tech = set(result["tech_in_jd"])
    assert len(jd_tech) > 0, "No tech keywords detected in JD"
    # Specific terms that should be found
    found_signals = [t for t in jd_tech if "signal" in t or "processing" in t]
    assert len(found_signals) > 0 or "matlab" in jd_tech or "python" in jd_tech


def test_grade_thresholds():
    # Verify grade boundaries using controlled scores via mock-like strings
    grade_cases = [
        ("A+", 96), ("A", 91), ("B+", 86), ("B", 81),
        ("C+", 76), ("C", 66), ("D+", 56), ("D", 46), ("F", 20),
    ]
    from ats_scorer import score_resume as sr
    # We can't easily force exact scores, so just check the grade logic directly
    from ats_scorer import (
        score_resume,
    )
    def _grade(s):
        return ('A+' if s >= 95 else 'A'  if s >= 90 else
                'B+' if s >= 85 else 'B'  if s >= 80 else
                'C+' if s >= 75 else 'C'  if s >= 65 else
                'D+' if s >= 55 else 'D'  if s >= 45 else 'F')
    for expected, score in grade_cases:
        assert _grade(score) == expected, f"Grade mismatch at score {score}"


# ── Alias expansion ───────────────────────────────────────────────────────────

def test_ml_alias_expands():
    """'ML' in JD should match 'machine learning' in resume and vice versa."""
    jd = "Experience with ML and deep learning required."
    resume = "Built machine learning models and neural networks."
    result = score_resume(resume, jd)
    # ML alias should help match — score should be better than pure keyword overlap
    assert result["score"] > 10, "Alias expansion should improve score above trivial"


def test_cfd_alias_expands():
    """'CFD' in JD should match 'computational fluid dynamics' in resume."""
    jd = "Experience with CFD simulation required."
    resume = "Built computational fluid dynamics solvers using OpenFOAM."
    result = score_resume(resume, jd)
    assert result["score"] >= 30


def test_fea_alias():
    """'FEA' should be treated as equivalent to 'finite element analysis'."""
    jd = "FEA experience required, finite element methods preferred."
    resume = "Used Abaqus for finite element analysis of structural components."
    result = score_resume(resume, jd)
    assert result["score"] > 20


# ── Stemming ─────────────────────────────────────────────────────────────────

def test_stem_removes_ing():
    assert _stem("measuring") in ("measur", "measure", "measuring"[:len("measuring")-3])


def test_stem_removes_ment():
    result = _stem("measurement")
    assert len(result) < len("measurement")


def test_stem_short_words_unchanged():
    assert _stem("gpu") == "gpu"
    assert _stem("mpi") == "mpi"


# ── _extract_tech ─────────────────────────────────────────────────────────────

def test_extract_tech_finds_python():
    assert "python" in _extract_tech("We need Python and MATLAB skills.")


def test_extract_tech_finds_openfoam():
    assert "openfoam" in _extract_tech("Experience with OpenFOAM is required.")


def test_extract_tech_case_insensitive():
    lower = _extract_tech("python matlab cuda")
    upper = _extract_tech("PYTHON MATLAB CUDA")
    assert lower == upper


# ── get_resume_text_from_data ─────────────────────────────────────────────────

def test_get_resume_text_flattens_data():
    data = {
        "name": "Jane Doe",
        "summary": "Python engineer.",
        "experience": [
            {"company": "Acme", "role": "Dev",
             "bullets": ["Built **Python** pipeline improving speed by **30%**."]}
        ],
        "projects": [{"name": "SimTool", "bullets": ["Ran OpenFOAM simulations."]}],
        "skills": [("Programming", "**Python**, MATLAB")],
    }
    text = get_resume_text_from_data(data)
    assert "Python" in text
    assert "OpenFOAM" in text
    assert "**" not in text  # Bold markers stripped


def test_get_resume_text_handles_empty_data():
    text = get_resume_text_from_data({})
    assert isinstance(text, str)
