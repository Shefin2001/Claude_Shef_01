#!/bin/bash

# ============================================================
# Job Application Agent System — One-Shot Setup Script
# Run: bash setup.sh
# ============================================================

set -e

BOLD='\033[1m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m'

echo ""
echo -e "${CYAN}${BOLD}╔═══════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}${BOLD}║   Job Application Agent System — Setup        ║${NC}"
echo -e "${CYAN}${BOLD}╚═══════════════════════════════════════════════╝${NC}"
echo ""

# ── Step 1: Detect OS ─────────────────────────────────────
OS="$(uname -s)"
echo -e "${BOLD}[1/8] Detected OS:${NC} $OS"

if [[ "$OS" == "Darwin" ]]; then
  HOME_DIR="$HOME"
  CLAUDE_JSON="$HOME/.claude.json"
elif [[ "$OS" == "Linux" ]]; then
  HOME_DIR="$HOME"
  CLAUDE_JSON="$HOME/.claude.json"
else
  echo -e "${RED}Windows detected — please run setup_windows.bat instead${NC}"
  exit 1
fi

# ── Step 2: Check Node.js ─────────────────────────────────
echo -e "${BOLD}[2/8] Checking Node.js...${NC}"
if ! command -v node &> /dev/null; then
  echo -e "${RED}Node.js not found. Install from https://nodejs.org (v18+)${NC}"
  exit 1
fi
NODE_VER=$(node -v)
echo -e "${GREEN}✓ Node.js $NODE_VER found${NC}"

# ── Step 3: Check Claude Code ─────────────────────────────
echo -e "${BOLD}[3/8] Checking Claude Code (claude CLI)...${NC}"
if ! command -v claude &> /dev/null; then
  echo -e "${YELLOW}Claude Code not found. Installing...${NC}"
  npm install -g @anthropic-ai/claude-code
  echo -e "${GREEN}✓ Claude Code installed${NC}"
else
  echo -e "${GREEN}✓ Claude Code found: $(claude --version)${NC}"
fi

# ── Step 4: Create output directory ──────────────────────
echo -e "${BOLD}[4/8] Creating JobApplications folder...${NC}"
JOB_DIR="$HOME/JobApplications"
mkdir -p "$JOB_DIR/_skills"
echo -e "${GREEN}✓ Created: $JOB_DIR${NC}"

# ── Step 5: Prompt for GitHub token ──────────────────────
echo ""
echo -e "${BOLD}[5/8] GitHub Personal Access Token${NC}"
echo -e "  Needed for: repo search, clone, and push of replicated projects"
echo -e "  Create one at: ${CYAN}https://github.com/settings/tokens/new${NC}"
echo -e "  Required scopes: ${YELLOW}repo, read:user${NC}"
echo ""
read -p "  Paste your GitHub PAT (or press Enter to skip): " GITHUB_TOKEN
echo ""

if [[ -z "$GITHUB_TOKEN" ]]; then
  GITHUB_TOKEN="YOUR_GITHUB_PAT_HERE"
  echo -e "${YELLOW}⚠ Skipped — GitHub MCP will not work until you set the token${NC}"
else
  echo -e "${GREEN}✓ GitHub token received${NC}"
fi

# ── Step 6: Write ~/.claude.json ─────────────────────────
echo -e "${BOLD}[6/8] Writing MCP config to ~/.claude.json...${NC}"

# Back up existing config if present
if [[ -f "$CLAUDE_JSON" ]]; then
  cp "$CLAUDE_JSON" "$CLAUDE_JSON.backup-$(date +%Y%m%d%H%M%S)"
  echo -e "${YELLOW}  Backed up existing ~/.claude.json${NC}"
fi

cat > "$CLAUDE_JSON" <<EOF
{
  "mcpServers": {

    "filesystem": {
      "command": "npx",
      "args": [
        "-y",
        "@modelcontextprotocol/server-filesystem",
        "$JOB_DIR",
        "$HOME/Documents",
        "$HOME/Downloads"
      ]
    },

    "github": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-github"],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "$GITHUB_TOKEN"
      }
    },

    "memory": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-memory"]
    },

    "fetch": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-fetch"]
    },

    "puppeteer": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-puppeteer"]
    },

    "sequential-thinking": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-sequential-thinking"]
    }

  }
}
EOF

echo -e "${GREEN}✓ ~/.claude.json written${NC}"

# ── Step 7: Copy CLAUDE.md to JobApplications ────────────
echo -e "${BOLD}[7/8] Installing CLAUDE.md persistent instructions...${NC}"

# Replace placeholder username in CLAUDE.md
sed "s|YOUR_USERNAME|$(whoami)|g" CLAUDE.md > "$JOB_DIR/CLAUDE.md"
sed "s|YOUR_USERNAME|$(whoami)|g" CLAUDE.md > "$HOME/.claude/CLAUDE.md" 2>/dev/null || \
  (mkdir -p "$HOME/.claude" && sed "s|YOUR_USERNAME|$(whoami)|g" CLAUDE.md > "$HOME/.claude/CLAUDE.md")

echo -e "${GREEN}✓ CLAUDE.md placed in $JOB_DIR and ~/.claude/${NC}"

# ── Step 8: Pre-fetch MCP packages ───────────────────────
echo -e "${BOLD}[8/8] Pre-fetching MCP server packages (first run only)...${NC}"
echo -e "  This may take 1-2 minutes..."

npx -y @modelcontextprotocol/server-filesystem --help > /dev/null 2>&1 && \
  echo -e "${GREEN}  ✓ filesystem MCP${NC}" || echo -e "${YELLOW}  ⚠ filesystem MCP — will install on first use${NC}"

npx -y @modelcontextprotocol/server-memory --help > /dev/null 2>&1 && \
  echo -e "${GREEN}  ✓ memory MCP${NC}" || echo -e "${YELLOW}  ⚠ memory MCP — will install on first use${NC}"

npx -y @modelcontextprotocol/server-fetch --help > /dev/null 2>&1 && \
  echo -e "${GREEN}  ✓ fetch MCP${NC}" || echo -e "${YELLOW}  ⚠ fetch MCP — will install on first use${NC}"

npx -y @modelcontextprotocol/server-sequential-thinking --help > /dev/null 2>&1 && \
  echo -e "${GREEN}  ✓ sequential-thinking MCP${NC}" || echo -e "${YELLOW}  ⚠ sequential-thinking MCP — will install on first use${NC}"

# puppeteer and github are heavier — skip pre-fetch
echo -e "${YELLOW}  ⚠ puppeteer + github MCP will install on first use${NC}"

# ── Done ──────────────────────────────────────────────────
echo ""
echo -e "${CYAN}${BOLD}╔═══════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}${BOLD}║   Setup complete!                             ║${NC}"
echo -e "${CYAN}${BOLD}╚═══════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${BOLD}Next steps:${NC}"
echo ""
echo -e "  1. ${CYAN}cd ~/JobApplications${NC}"
echo -e "  2. ${CYAN}claude${NC}                      ← launches Claude Code"
echo -e "  3. ${CYAN}/mcp${NC}                        ← verify all 6 servers connected"
echo -e "  4. Upload your resume + cover letter + headshot"
echo -e "  5. Paste a job description and say: ${YELLOW}\"Start Phase 1\"${NC}"
echo ""
echo -e "${BOLD}Config files written:${NC}"
echo -e "  ~/.claude.json              ← MCP server definitions"
echo -e "  ~/JobApplications/CLAUDE.md ← agent instructions (auto-loaded)"
echo -e "  ~/.claude/CLAUDE.md         ← global fallback instructions"
echo ""
if [[ "$GITHUB_TOKEN" == "YOUR_GITHUB_PAT_HERE" ]]; then
  echo -e "${YELLOW}${BOLD}Action needed:${NC} Add your GitHub PAT to ~/.claude.json"
  echo -e "  Line to update: ${CYAN}\"GITHUB_PERSONAL_ACCESS_TOKEN\": \"YOUR_GITHUB_PAT_HERE\"${NC}"
  echo ""
fi
