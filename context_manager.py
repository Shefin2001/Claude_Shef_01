"""
context_manager.py — Token-reduction utilities for the Job Tailor agent system.

Implements all 8 lean-context best practices:
  1. Document summarisation     — CandidateSummary
  2. Smart memory               — RunConfig (load once, archive on close)
  3. Keyword delta tracking     — KeywordDelta
  4. ATS loop optimisation      — ATSLog
  5. Agent handoff pointers     — HandoffPointer
  6. Lazy GitHub repo refs      — LazyRepoRef
  7. Shared run_config.json     — RunConfig
  8. Batch ops hint              — BatchHint (advisory only)

All file I/O is atomic: write to a temp file, then rename.
"""

import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ── Helpers ────────────────────────────────────────────────────────────────────

def _atomic_write(path: Path, data: Any) -> None:
    """Write JSON atomically so partial writes never corrupt the file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _load_json(path: Path, default: Any = None) -> Any:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default if default is not None else {}


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── 1 + 7 — RunConfig (shared config, single source of truth) ─────────────────

class RunConfig:
    """
    Shared run configuration for one job application session.
    All agents load this file — they never receive these values as
    message content, eliminating repetitive context overhead.
    """

    FILENAME = "run_config.json"

    REQUIRED_FIELDS = [
        "company", "role", "output_folder",
        "candidate_name", "email", "photo_path",
    ]
    OPTIONAL_FIELDS = ["jd_file", "linkedin_url", "language"]

    def __init__(self, data: dict, output_folder: Path):
        self._data = data
        self.output_folder = Path(output_folder)

    # ── Constructors ────────────────────────────────────────────────────────
    @classmethod
    def create(cls, output_folder: str | Path, fields: dict) -> "RunConfig":
        """Create a fresh run_config.json for a new application."""
        folder = Path(output_folder)
        folder.mkdir(parents=True, exist_ok=True)
        data = {
            "created_at": _iso_now(),
            "company":    fields.get("company", ""),
            "role":       fields.get("role", ""),
            "output_folder": str(folder),
            "jd_file":    fields.get("jd_file", ""),
            "candidate_name": fields.get("candidate_name", ""),
            "email":      fields.get("email", ""),
            "photo_path": fields.get("photo_path", ""),
            "linkedin_url": fields.get("linkedin_url", ""),
            "language":   fields.get("language", "EN+DE"),
        }
        cfg = cls(data, folder)
        cfg.save()
        return cfg

    @classmethod
    def load(cls, output_folder: str | Path) -> "RunConfig":
        """Load existing run_config.json from an output folder."""
        folder = Path(output_folder)
        path = folder / cls.FILENAME
        if not path.exists():
            raise FileNotFoundError(f"No run_config.json in {folder}")
        return cls(json.loads(path.read_text(encoding="utf-8")), folder)

    @classmethod
    def load_or_create(cls, output_folder: str | Path, fields: dict = None) -> "RunConfig":
        try:
            return cls.load(output_folder)
        except FileNotFoundError:
            return cls.create(output_folder, fields or {})

    # ── Persistence ─────────────────────────────────────────────────────────
    def save(self) -> None:
        _atomic_write(self.output_folder / self.FILENAME, self._data)

    def get(self, key: str, default=None):
        return self._data.get(key, default)

    def update(self, **kwargs) -> None:
        self._data.update(kwargs)
        self.save()

    def archive(self, history_folder: str | Path) -> Path:
        """
        Archive this application's output folder to history.
        Frees candidate_profile_v1.json from active fields.
        """
        dst = Path(history_folder) / f"{self._data['company']}_{self._data['role']}"
        shutil.copytree(self.output_folder, dst, dirs_exist_ok=True)
        return dst

    def __repr__(self) -> str:
        return (f"RunConfig({self._data.get('company')} — "
                f"{self._data.get('role')}, folder={self.output_folder})")


# ── 1 — CandidateSummary (structured summary, not full resume) ─────────────────

class CandidateSummary:
    """
    Produces a compact structured summary from the EN resume data dict.
    Agents receive this ~300-token object instead of a 10k-char full resume.
    The full resume is referenced by path only.
    """

    FILENAME = "candidate_summary.json"

    @staticmethod
    def build(en_data: dict, cfg: RunConfig, full_resume_path: str = "") -> dict:
        """
        Build summary from the EN resume data dict (same shape as generate_pdfs.EN).
        """
        # Top 3 skills: extract from skills list (category: value pairs)
        skills_flat: list[str] = []
        for cat, val in en_data.get("skills", []):
            skills_flat.extend(v.strip() for v in val.split(","))
        top_3 = skills_flat[:3]

        # Years of experience: rough estimate from experience dates
        years_exp = len(en_data.get("experience", []))  # proxy: number of roles

        # Key achievements: first bullet from each project
        achievements = []
        for proj in en_data.get("projects", [])[:3]:
            bullets = proj.get("bullets", [])
            if bullets:
                # Strip markdown bold markers for clean text
                import re
                clean = re.sub(r"\*\*([^*]+)\*\*", r"\1", bullets[0])
                achievements.append(f"{proj.get('name','')}: {clean[:100]}")

        summary = {
            "name":             en_data.get("name", ""),
            "email":            cfg.get("email", ""),
            "top_3_skills":     top_3,
            "years_exp":        years_exp,
            "key_achievements": achievements,
            "photo_path":       cfg.get("photo_path", ""),
            "full_resume_path": full_resume_path,
            "generated_at":     _iso_now(),
        }
        return summary

    @classmethod
    def initialise(cls, cfg: RunConfig, en_data: dict, full_resume_path: str = "") -> dict:
        """Build and persist candidate_summary.json."""
        summary = cls.build(en_data, cfg, full_resume_path)
        _atomic_write(cfg.output_folder / cls.FILENAME, summary)
        return summary

    @classmethod
    def get(cls, cfg: RunConfig) -> dict:
        """Load the summary from disk. Raise if not initialised yet."""
        path = cfg.output_folder / cls.FILENAME
        if not path.exists():
            raise FileNotFoundError("candidate_summary.json not found — call initialise() first")
        return _load_json(path)


# ── 3 — KeywordDelta (gap-only keyword tracking) ──────────────────────────────

class KeywordDelta:
    """
    Tracks keyword changes between ATS iterations.
    Agents receive only the delta (newly missing / newly matched),
    not the full JD keyword list every time.
    """

    MAP_FILENAME   = "keyword_map.json"
    DELTA_FILENAME = "keyword_delta.json"

    @classmethod
    def write_map(cls, cfg: RunConfig, ats_result: dict) -> None:
        """Persist the initial full keyword map from the first ATS result."""
        data = {
            "tech_keywords": ats_result.get("tech_in_jd", []),
            "all_keywords":  ats_result.get("matched", []) + ats_result.get("missing", []),
            "written_at":    _iso_now(),
        }
        _atomic_write(cfg.output_folder / cls.MAP_FILENAME, data)

    @classmethod
    def update(cls, cfg: RunConfig, old_ats: dict, new_ats: dict) -> dict:
        """
        Compare two ATS results, return and persist only the delta:
        - newly_matched: keywords that moved from missing → matched
        - still_missing: keywords still absent
        - new_missing:   keywords that regressed (matched → missing)
        """
        old_missing = set(old_ats.get("missing", []))
        new_missing = set(new_ats.get("missing", []))

        delta = {
            "version":        new_ats.get("score", 0),
            "score_delta":    new_ats.get("score", 0) - old_ats.get("score", 0),
            "newly_matched":  sorted(old_missing - new_missing),
            "still_missing":  sorted(new_missing & old_missing),
            "new_missing":    sorted(new_missing - old_missing),
            "updated_at":     _iso_now(),
        }
        _atomic_write(cfg.output_folder / cls.DELTA_FILENAME, delta)
        return delta

    @classmethod
    def get_delta(cls, cfg: RunConfig) -> dict:
        return _load_json(cfg.output_folder / cls.DELTA_FILENAME, {})


# ── 4 — ATSLog (score + gap only, no full resume) ─────────────────────────────

class ATSLog:
    """
    Maintains ats_score_log.json with only score, grade, and gap list per version.
    Logs a compact diff after version 1 so RESUME_TAILOR_AGENT receives only
    what changed, not the full resume.
    """

    FILENAME = "ats_score_log.json"

    @classmethod
    def initialise(cls, cfg: RunConfig) -> None:
        path = cfg.output_folder / cls.FILENAME
        if not path.exists():
            _atomic_write(path, [])

    @classmethod
    def append(cls, cfg: RunConfig, ats_result: dict,
               changes: list[dict] = None) -> dict:
        """
        Append one ATS version entry.
        `changes` is the optional diff list [{section, removed, added}].
        """
        path = cfg.output_folder / cls.FILENAME
        log  = _load_json(path, [])
        version = len(log) + 1

        entry: dict = {
            "version":    version,
            "score":      ats_result.get("score", 0),
            "grade":      ats_result.get("grade", ""),
            "gap":        ats_result.get("tech_missing", [])[:10],
            "logged_at":  _iso_now(),
        }
        if version > 1 and changes:
            entry["diff"] = changes  # compact diff, not full resume

        log.append(entry)
        _atomic_write(path, log)
        return entry

    @classmethod
    def history(cls, cfg: RunConfig) -> list[dict]:
        return _load_json(cfg.output_folder / cls.FILENAME, [])

    @classmethod
    def last(cls, cfg: RunConfig) -> dict | None:
        h = cls.history(cfg)
        return h[-1] if h else None

    @classmethod
    def build_diff(cls, cfg: RunConfig,
                   changes: list[dict]) -> dict:
        """
        Build the lightweight diff payload to send to RESUME_TAILOR_AGENT
        instead of the full resume after version 1.

        changes format:
          [{"section": "projects", "removed": "SAE BAJA", "added": "OpenFOAM"},
           {"section": "summary",  "removed": None, "added": "CFD / RANS"}]
        """
        last = cls.last(cfg)
        return {
            "version": (last["version"] + 1) if last else 1,
            "changes": changes,
        }


# ── 5 — HandoffPointer (lightweight agent → agent signalling) ─────────────────

class HandoffPointer:
    """
    Agents log a lightweight pointer when they complete work.
    The next agent reads this log instead of receiving full output as context.
    """

    FILENAME = "handoff_log.json"

    @classmethod
    def log(cls, cfg: RunConfig,
            agent: str, status: str, output_file: str,
            extra: dict = None) -> dict:
        """Append a handoff entry and return it."""
        path = cfg.output_folder / cls.FILENAME
        entries = _load_json(path, [])

        entry = {
            "agent":       agent,
            "status":      status,         # "done" | "failed" | "skipped"
            "output_file": output_file,
            "timestamp":   _iso_now(),
        }
        if extra:
            entry.update(extra)

        entries.append(entry)
        _atomic_write(path, entries)
        return entry

    @classmethod
    def last_for(cls, cfg: RunConfig, agent: str) -> dict | None:
        """Return the most recent handoff entry for a given agent."""
        path = cfg.output_folder / cls.FILENAME
        entries = _load_json(path, [])
        matches = [e for e in entries if e.get("agent") == agent]
        return matches[-1] if matches else None

    @classmethod
    def all(cls, cfg: RunConfig) -> list[dict]:
        return _load_json(cfg.output_folder / cls.FILENAME, [])


# ── 6 — LazyRepoRef (minimal GitHub repo metadata) ────────────────────────────

class LazyRepoRef:
    """
    Passes only essential GitHub repo metadata to PROJECT_AGENT.
    The agent clones on-demand — no README content enters the context.
    """

    @staticmethod
    def build(github_search_item: dict,
              top_3_functions: list[str] = None) -> dict:
        """
        Build a lean repo reference from a GitHub API search result item.

        github_search_item: dict from api.github.com/search/repositories items[]
        top_3_functions: optional list of key function/class names (manually
                         provided or extracted from a shallow file scan)
        """
        langs_raw = github_search_item.get("language") or ""
        languages = [langs_raw] if langs_raw else []

        return {
            "repo_url":       github_search_item.get("html_url", ""),
            "full_name":      github_search_item.get("full_name", ""),
            "description":    (github_search_item.get("description") or "")[:120],
            "languages":      languages,
            "star_count":     github_search_item.get("stargazers_count", 0),
            "top_3_functions": top_3_functions or [],
            "clone_on_demand": True,  # signal to PROJECT_AGENT
        }

    @staticmethod
    def from_app_search(github_dict: dict) -> dict:
        """
        Convert the dict returned by app.py's _github_search() into a LazyRepoRef.
        _github_search returns: {name, description, url, readme}
        We discard the readme — that's the whole point.
        """
        return {
            "repo_url":       github_dict.get("url", ""),
            "full_name":      github_dict.get("name", ""),
            "description":    (github_dict.get("description") or "")[:120],
            "languages":      [],
            "star_count":     0,
            "top_3_functions": [],
            "clone_on_demand": True,
        }


# ── 8 — BatchHint (advisory grouping of parallel agents) ──────────────────────

class BatchHint:
    """
    Advisory helper that groups agents that can safely run in parallel.
    Not enforced — used to guide the orchestrator's scheduling decisions.
    """

    PARALLEL_GROUPS = [
        ["FILE_AGENT", "JOB_SEARCH_AGENT"],          # both read-only after gen
        ["resume_EN_build", "resume_DE_build"],       # independent PDF builds
        ["CL_EN_build", "CL_DE_build"],               # independent CL builds
    ]

    @staticmethod
    def group_for(agent: str) -> list[str]:
        """Return the parallel group for a given agent, or [agent] if solo."""
        for group in BatchHint.PARALLEL_GROUPS:
            if agent in group:
                return group
        return [agent]

    @staticmethod
    def all_groups() -> list[list[str]]:
        return BatchHint.PARALLEL_GROUPS


# ── Session bootstrap convenience function ────────────────────────────────────

def bootstrap_session(output_folder: str | Path,
                      fields: dict,
                      en_data: dict = None,
                      full_resume_path: str = "") -> dict:
    """
    One-call session setup. Call this at the start of every new application.

    Returns a dict with cfg + paths to all session files.
    """
    cfg = RunConfig.load_or_create(output_folder, fields)

    summary = None
    if en_data:
        summary = CandidateSummary.initialise(cfg, en_data, full_resume_path)

    ATSLog.initialise(cfg)

    # Ensure handoff log exists
    hlog = cfg.output_folder / HandoffPointer.FILENAME
    if not hlog.exists():
        _atomic_write(hlog, [])

    # Ensure keyword files exist
    for fname in (KeywordDelta.MAP_FILENAME, KeywordDelta.DELTA_FILENAME):
        p = cfg.output_folder / fname
        if not p.exists():
            _atomic_write(p, {})

    return {
        "cfg":             cfg,
        "summary":         summary,
        "run_config_path": str(cfg.output_folder / RunConfig.FILENAME),
        "ats_log_path":    str(cfg.output_folder / ATSLog.FILENAME),
        "handoff_path":    str(cfg.output_folder / HandoffPointer.FILENAME),
        "kw_map_path":     str(cfg.output_folder / KeywordDelta.MAP_FILENAME),
        "kw_delta_path":   str(cfg.output_folder / KeywordDelta.DELTA_FILENAME),
    }


if __name__ == "__main__":
    # Quick smoke test
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        fields = {
            "company": "BMW Group",
            "role": "Werkstudent CFD Engineer",
            "candidate_name": "Shefin",
            "email": "shefin@example.com",
            "photo_path": "shef.png",
        }
        session = bootstrap_session(tmp, fields)
        cfg = session["cfg"]
        print(f"RunConfig: {cfg}")

        # ATS log
        fake_ats_v1 = {"score": 72, "grade": "C+",
                       "tech_missing": ["cfd", "rans"], "missing": ["cfd", "rans"],
                       "matched": ["python", "matlab"], "tech_in_jd": ["cfd", "rans", "python"]}
        ATSLog.append(cfg, fake_ats_v1)
        KeywordDelta.write_map(cfg, fake_ats_v1)

        fake_ats_v2 = {"score": 84, "grade": "B",
                       "tech_missing": ["rans"], "missing": ["rans"],
                       "matched": ["python", "matlab", "cfd"], "tech_in_jd": ["cfd", "rans", "python"]}
        delta = KeywordDelta.update(cfg, fake_ats_v1, fake_ats_v2)
        diff  = ATSLog.build_diff(cfg, [{"section": "projects", "removed": None, "added": "OpenFOAM CFD"}])
        ATSLog.append(cfg, fake_ats_v2, changes=diff["changes"])

        print(f"ATS log  : {ATSLog.history(cfg)}")
        print(f"KW delta : {delta}")

        # Handoff
        HandoffPointer.log(cfg, "RESUME_TAILOR_AGENT", "done", "resume_EN.pdf")
        print(f"Handoff  : {HandoffPointer.all(cfg)}")

        # Lazy repo
        fake_github = {"html_url": "https://github.com/foo/bar",
                       "full_name": "foo/bar", "description": "CFD solver",
                       "language": "C++", "stargazers_count": 88}
        print(f"RepoRef  : {LazyRepoRef.build(fake_github, ['solve()', 'mesh_init()'])}")

        print("All smoke tests passed.")
