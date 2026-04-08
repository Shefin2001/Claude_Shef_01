---
name: lean-context
description: >
  Token-reduction orchestrator for the job application agent system.
  Invoke at the START of every new job application before any agent runs.
  Creates run_config.json, initialises all session files, and enforces
  file-pointer handoffs so agents never pass full document content between
  themselves. Use this skill whenever starting a new application, switching
  to a different company/role, or when the context window feels bloated.
  Also use it when any agent is about to re-read a full resume, re-send an
  entire JD, or repeat candidate details that are already on disk.
---

# Lean Context — Token Reduction Orchestrator

You are setting up a lean, file-pointer-based session for one job application.
Your goal: every agent in this session passes **file paths and structured
summaries**, never raw document content.

---

## Step 1 — Gather inputs (ask once, never again)

If `run_config.json` does not already exist in the output folder, ask the user
for these fields exactly once:

```
company        — company name
role           — job title
jd_file        — path to saved JD text file (or "paste" to write it now)
output_folder  — where all files for this application go
```

Candidate fields (load from memory MCP `candidate_profile_v1` if available,
otherwise ask):
```
candidate_name, email, photo_path, linkedin_url
```

Write `run_config.json` immediately. All agents load this file — they never
receive these values as message content again.

---

## Step 2 — Bootstrap session files

Create the following files in `output_folder` if they do not exist:

| File | Purpose |
|---|---|
| `run_config.json` | Shared config — all agents read this |
| `candidate_summary.json` | Structured summary (NOT full resume) |
| `keyword_map.json` | Full keyword list from JD — written once |
| `keyword_delta.json` | Gap-only keywords — updated each ATS iteration |
| `ats_score_log.json` | Score + gap per version — no HTML, no full text |
| `handoff_log.json` | Lightweight agent handoff pointers |

Use `context_manager.py` (in the project root) to create these:

```python
from context_manager import RunConfig, CandidateSummary, ATSLog
cfg = RunConfig.load_or_create(output_folder, inputs)
CandidateSummary.initialise(cfg, en_data)   # en_data = resume dict
ATSLog.initialise(cfg)
```

---

## Step 3 — Candidate summary rule

**Never pass the full resume text or EN data dict between agents.**
Use `CandidateSummary.get(cfg)` which returns:

```json
{
  "name": "...",
  "email": "...",
  "top_3_skills": ["Python", "OpenFOAM", "CUDA"],
  "years_exp": 2,
  "key_achievements": [
    "GPU particle sim — 80% scaling efficiency on 4 GPUs",
    "FVM solver — heat error < 0.1%"
  ],
  "photo_path": "...",
  "full_resume_path": "path/to/resume_EN.pdf"
}
```

Agents that need the full resume **read the file at `full_resume_path`** —
they do not receive it as context.

---

## Step 4 — JD keyword rule

1. On first run: extract all keywords → write `keyword_map.json`. Done.
2. On every subsequent agent call: load `keyword_delta.json` (missing keywords
   only). **Do not re-send the full JD text.**
3. After each ATS score: call `KeywordDelta.update(cfg, old_ats, new_ats)` to
   refresh `keyword_delta.json` with only newly missing terms.

---

## Step 5 — ATS loop rule

Each ATS iteration logs to `ats_score_log.json` via `ATSLog.append()`:

```json
[
  {"version": 1, "score": 72, "grade": "C+", "gap": ["cfd", "openfoam", "rans"]},
  {"version": 2, "score": 84, "grade": "B",  "gap": ["rans", "turbulence"]},
  {"version": 3, "score": 93, "grade": "A",  "gap": []}
]
```

After version 1, pass only the **diff** to RESUME_TAILOR_AGENT:

```json
{"version": 2, "changes": [
  {"section": "projects", "removed": "SAE BAJA", "added": "OpenFOAM dam break"},
  {"section": "summary",  "removed": null, "added": "CFD / RANS / turbulence"}
]}
```

Never re-send the full resume to the ATS checker after v1.

---

## Step 6 — Agent handoff rule

Every agent completes its work by writing a pointer to `handoff_log.json`
via `HandoffPointer.log(cfg, agent, status, output_file)`:

```json
{"agent": "RESUME_TAILOR_AGENT", "status": "done",
 "output_file": "resume_EN.pdf", "timestamp": "2026-04-09T10:22:00Z"}
```

Agents read the handoff log to know what the previous agent produced.
They never receive that agent's full output as message content.

---

## Step 7 — GitHub project lazy loading

When PROJECT_AGENT needs a repo reference, pass only:

```json
{"repo_url": "https://github.com/...", "languages": ["C++", "Python"],
 "star_count": 142, "top_3_functions": ["simulate()", "grid_init()", "export_vtk()"]}
```

Use `LazyRepoRef.build(github_search_result)` from `context_manager.py`.
PROJECT_AGENT clones the repo on-demand if it needs the full source.

---

## Step 8 — Batch parallel agents

Run these agent pairs in parallel (same turn, independent tasks):

- **Pair A**: `FILE_AGENT` (save outputs) + `JOB_SEARCH_AGENT` (find roles)
- **Pair B**: `resume_EN build` + `resume_DE build` (both read same config)

Never run independent agents sequentially when they share no state.

---

## Quick-reference cheat sheet

| ❌ Don't pass | ✅ Pass instead |
|---|---|
| Full resume text (10k chars) | `candidate_summary.json` path |
| Full JD text (repeated) | `keyword_delta.json` path |
| Full Jobscan HTML | `{score, grade, gap[]}` |
| Verbose agent narrative | `HandoffPointer` dict |
| GitHub README (full) | `LazyRepoRef` dict |
| Candidate email/name (repeated) | `run_config.json` path |

---

## On completion

Print a session summary:

```
Session ready for: {company} — {role}
Output folder   : {output_folder}
Config          : run_config.json ✓
Candidate summary: candidate_summary.json ✓
Keyword map     : keyword_map.json ✓
ATS log         : ats_score_log.json ✓ (empty, ready)
Handoff log     : handoff_log.json ✓ (empty, ready)
```

The session is now lean. Agents should reference file paths, not content.
