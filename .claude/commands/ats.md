# /ats — Run a standalone ATS check on the most recent resume draft
#
# Usage: /ats
# Checks latest resume draft against the loaded JD using Jobscan.

Please run a standalone ATS check:

1. Find the most recently modified resume draft in the current company folder
   (or ask me which resume file to check if unclear).

2. Load the keyword_map.json from the same folder to get the JD context.

3. Use puppeteer MCP to open https://www.jobscan.co
   - Upload the resume
   - Paste the JD keywords
   - Extract the ATS score and gap report

4. If score < 95:
   - List the top 5 improvement actions clearly
   - Ask: "Should I rewrite the resume now to address these gaps?"

5. If score ≥ 95:
   - Confirm approval
   - Mark resume as final in the session log
