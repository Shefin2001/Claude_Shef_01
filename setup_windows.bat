@echo off
setlocal enabledelayedexpansion

echo.
echo =====================================================
echo   Job Application Agent System -- Windows Setup
echo =====================================================
echo.

:: ── Check Node.js ──────────────────────────────────────
echo [1/6] Checking Node.js...
node --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Node.js not found. Install from https://nodejs.org (v18+)
    pause
    exit /b 1
)
for /f "tokens=*" %%i in ('node --version') do echo OK: Node.js %%i found

:: ── Check / Install Claude Code ────────────────────────
echo [2/6] Checking Claude Code...
claude --version >nul 2>&1
if errorlevel 1 (
    echo Installing Claude Code...
    npm install -g @anthropic-ai/claude-code
) else (
    for /f "tokens=*" %%i in ('claude --version') do echo OK: Claude Code %%i found
)

:: ── Create output directory ────────────────────────────
echo [3/6] Creating JobApplications folder...
set JOB_DIR=%USERPROFILE%\JobApplications
if not exist "%JOB_DIR%\_skills" mkdir "%JOB_DIR%\_skills"
echo OK: %JOB_DIR% ready

:: ── GitHub Token ───────────────────────────────────────
echo.
echo [4/6] GitHub Personal Access Token
echo   Create at: https://github.com/settings/tokens/new
echo   Scopes needed: repo, read:user
echo.
set /p GITHUB_TOKEN="Paste your GitHub PAT (or Enter to skip): "
if "!GITHUB_TOKEN!"=="" set GITHUB_TOKEN=YOUR_GITHUB_PAT_HERE

:: ── Write ~/.claude.json ──────────────────────────────
echo [5/6] Writing MCP config to %USERPROFILE%\.claude.json...

:: Back up existing
if exist "%USERPROFILE%\.claude.json" (
    for /f "tokens=2 delims==" %%i in ('wmic os get localdatetime /value') do set DT=%%i
    copy "%USERPROFILE%\.claude.json" "%USERPROFILE%\.claude.json.backup-!DT:~0,14!" >nul
    echo   Backed up existing .claude.json
)

(
echo {
echo   "mcpServers": {
echo.
echo     "filesystem": {
echo       "command": "npx",
echo       "args": ["-y", "@modelcontextprotocol/server-filesystem", "%JOB_DIR:\=/%", "%USERPROFILE:\=/%/Documents", "%USERPROFILE:\=/%/Downloads"]
echo     },
echo.
echo     "github": {
echo       "command": "cmd",
echo       "args": ["/c", "npx", "-y", "@modelcontextprotocol/server-github"],
echo       "env": {
echo         "GITHUB_PERSONAL_ACCESS_TOKEN": "!GITHUB_TOKEN!"
echo       }
echo     },
echo.
echo     "memory": {
echo       "command": "cmd",
echo       "args": ["/c", "npx", "-y", "@modelcontextprotocol/server-memory"]
echo     },
echo.
echo     "fetch": {
echo       "command": "cmd",
echo       "args": ["/c", "npx", "-y", "@modelcontextprotocol/server-fetch"]
echo     },
echo.
echo     "puppeteer": {
echo       "command": "cmd",
echo       "args": ["/c", "npx", "-y", "@modelcontextprotocol/server-puppeteer"]
echo     },
echo.
echo     "sequential-thinking": {
echo       "command": "cmd",
echo       "args": ["/c", "npx", "-y", "@modelcontextprotocol/server-sequential-thinking"]
echo     }
echo.
echo   }
echo }
) > "%USERPROFILE%\.claude.json"

echo OK: ~/.claude.json written

:: ── Copy CLAUDE.md ────────────────────────────────────
echo [6/6] Installing CLAUDE.md...
if not exist "%USERPROFILE%\.claude" mkdir "%USERPROFILE%\.claude"
copy /y "CLAUDE.md" "%JOB_DIR%\CLAUDE.md" >nul
copy /y "CLAUDE.md" "%USERPROFILE%\.claude\CLAUDE.md" >nul
echo OK: CLAUDE.md installed

:: ── Done ──────────────────────────────────────────────
echo.
echo =====================================================
echo   Setup complete!
echo =====================================================
echo.
echo Next steps:
echo   1. cd %JOB_DIR%
echo   2. claude                  (launches Claude Code)
echo   3. /mcp                    (verify 6 servers connected)
echo   4. Upload resume + cover letter + headshot
echo   5. Paste a JD and say: "Start Phase 1"
echo.
if "!GITHUB_TOKEN!"=="YOUR_GITHUB_PAT_HERE" (
    echo ACTION NEEDED: Add GitHub PAT to %USERPROFILE%\.claude.json
)
pause
