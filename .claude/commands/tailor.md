# /tailor — Tailor resume + cover letter to a new JD
#
# Usage: /tailor
# Claude will prompt you to paste the JD, then run the full Phase 1 pipeline.

Please run the full Phase 1 job tailoring pipeline:

1. Check that my candidate profile is loaded from memory MCP (candidate_profile_v1.json).
   If not found, ask me to upload my resume and cover letter first.

2. Ask me to paste the job description now if I haven't already.

3. Once I paste the JD, sequentially activate:
   - JD_PARSER_AGENT: extract company, role, keyword_map.json
   - RESUME_TAILOR_AGENT: PSI rewrite, keyword injection, photo embed (EN + DE)
   - ATS_CHECKER_AGENT: loop until score ≥ 95 (max 5 iterations)
     - If score stagnates: trigger PROJECT_AGENT automatically
   - CL_AGENT: 3-paragraph cover letter (EN + DE)
   - FILE_AGENT: create company folder, save all 4 docs + JSON logs

4. Report the final ATS score, folder path, and confirm all 6 quality gates passed.

Do not ask for confirmation between agents — run autonomously until completion.
