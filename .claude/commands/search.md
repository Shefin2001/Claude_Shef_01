# /search — Run Phase 2 job search across German platforms
#
# Usage: /search
# Searches LinkedIn, Xing, Indeed, StepStone for Werkstudent/Masterarbeit roles
# in Bavaria and Baden-Württemberg, filtered against candidate profile.

Please run the Phase 2 job search pipeline:

1. Load candidate profile from memory MCP to get skills and keywords for matching.

2. Use puppeteer MCP to search each platform in sequence:
   - LinkedIn: search "Werkstudent" + "Masterarbeit" + "Bayern" and "Baden-Württemberg"
   - Xing: same queries
   - Indeed.de: same queries
   - StepStone.de: same queries

3. For each result, calculate a match % against my skill profile keywords.

4. Return results as a numbered table:
   # | Role | Company | City | Match % | Platform | JD Link

5. Ask me: "Which numbers would you like to apply for?"

6. Wait for my response before triggering any document generation.

Only proceed to parallel application generation AFTER I confirm which roles to apply for.
