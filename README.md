# Job Application Agent System
## Setup & Usage Guide

---

## What this system does

Runs six AI agents in a pipeline to:
- Parse any job description and extract ATS keywords
- Rewrite your resume and cover letter in Problem→Strategy→Impact format
- Loop ATS checks until score ≥ 95 (via Jobscan)
- Automatically find and replicate a GitHub project if a skill gap is detected
- Generate English + German versions of all documents
- Save everything to a company-named folder
- Search LinkedIn, Xing, Indeed, StepStone for Werkstudent / Masterarbeit roles in Bavaria & BW
- Run parallel document generation for multiple applications

---

## Prerequisites

| Requirement | Version | Link |
|---|---|---|
| Node.js | v18 or higher | https://nodejs.org |
| Claude Code | Latest | `npm install -g @anthropic-ai/claude-code` |
| Anthropic API key | — | https://console.anthropic.com |
| GitHub PAT | — | https://github.com/settings/tokens/new |

---

## Installation

### macOS / Linux

```bash
# 1. Clone or download this folder, then:
cd job-agent-system
chmod +x setup.sh
bash setup.sh
```

The script will:
- Verify Node.js and Claude Code
- Create `~/JobApplications/` output folder
- Ask for your GitHub PAT and write it to `~/.claude.json`
- Install `CLAUDE.md` agent instructions (auto-loaded by Claude Code every session)
- Pre-fetch MCP packages so first run is faster

### Windows

```cmd
setup_windows.bat
```

---

## Configuration files (what goes where)

```
~/.claude.json                     ← MCP server definitions (user-level)
~/JobApplications/
  CLAUDE.md                        ← Agent instructions (auto-loaded)
  .mcp.json                        ← MCP config (project-level, optional)
  .claude/commands/
    tailor.md                      ← /tailor slash command
    search.md                      ← /search slash command
    ats.md                         ← /ats slash command
  _skills/
    job_tailor_workflow_v1.md      ← Saved after first run
  BMW_Group_Werkstudent_2026-04-01/
    resume_english_final.docx
    resume_german_final.docx
    cover_letter_english_final.docx
    cover_letter_german_final.docx
    keyword_map.json
    ats_score_log.json
```

---

## First run

```bash
cd ~/JobApplications
claude
```

Once Claude Code launches:

```
/mcp                          # Verify: 6 servers shown as connected
```

Then either:
- Type `/tailor` and paste a JD when prompted
- Or say: "I want to upload my resume and cover letter"

---

## Slash commands

| Command | What it does |
|---|---|
| `/tailor` | Full Phase 1 — parse JD → tailor → ATS loop → cover letter → save |
| `/search` | Phase 2 — search job boards, return JD links for you to select |
| `/ats` | Standalone ATS check on any resume draft |

---

## MCP servers explained

| Server | Package | Used for |
|---|---|---|
| filesystem | `@modelcontextprotocol/server-filesystem` | Read/write all documents |
| github | `@modelcontextprotocol/server-github` | Find + push replicated projects |
| memory | `@modelcontextprotocol/server-memory` | Persist your profile across sessions |
| fetch | `@modelcontextprotocol/server-fetch` | ATS API calls |
| puppeteer | `@modelcontextprotocol/server-puppeteer` | Headless browser (Jobscan, job boards) |
| sequential-thinking | `@modelcontextprotocol/server-sequential-thinking` | Complex multi-step reasoning |

---

## Troubleshooting

**MCPs not connecting after setup**
- Confirm `~/.claude.json` exists (not `~/.claude/settings.json` — that doesn't work for MCPs)
- Restart Claude Code fully after any config change
- Run `/mcp` inside Claude Code to see status

**Puppeteer fails to launch**
- On Linux, install Chromium deps: `sudo apt install -y chromium-browser`
- Or set env var: `PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium-browser`

**GitHub MCP not finding repos**
- Check your PAT has `repo` and `read:user` scopes
- Token must not be expired — regenerate at https://github.com/settings/tokens

**ATS site blocked by Jobscan**
- Fallback: use Resume Worded at https://resumeworded.com
- Or use local keyword density scoring (Claude will do this automatically as fallback)

**Windows: npx commands fail**
- All Windows MCP entries use `"command": "cmd", "args": ["/c", "npx", ...]` — this is already set in setup_windows.bat

---

## Updating your profile

If you change jobs, get new skills, or want to update your base resume:

```
# Inside Claude Code session:
"Please update my candidate profile — I have a new resume to upload"
```

Claude will re-run PROFILE_AGENT and overwrite `candidate_profile_v1.json` in memory MCP.

---

## Adding a new MCP server

Edit `~/.claude.json` directly and add to the `mcpServers` object:

```json
"new-server": {
  "command": "npx",
  "args": ["-y", "@some/mcp-server-package"],
  "env": {
    "API_KEY": "your-key-here"
  }
}
```

Then restart Claude Code and run `/mcp` to confirm it loaded.

---

## File naming convention

All output folders follow: `{Company}_{Role}_{YYYY-MM-DD}`
Special characters in company names are replaced with underscores.

Example: `BMW_Group_Werkstudent_DataScience_2026-04-01`

---

Maintained by: Job Application Agent System v1.0
Last updated: April 2026
