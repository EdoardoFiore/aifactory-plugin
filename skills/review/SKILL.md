---
name: review
description: Independent review of finished or nearly finished work by reviewer agents with fresh context, then triage, fixes and a recorded verdict on the final commit. Use when a change is finished, before telling the user it is done, and when the user asks for a review.
---

# Review with fresh eyes

This skill adds method, it does not replace anything: every Claude Code ability (tools, agents, background
work, browser, containers, the user's own instructions) still applies, and the user's wishes win over any step.

`af` is the aifactory CLI given at session start.

1. All work committed on the task branch, `af checks run --quiet` green.
2. Start the **reviewer** agent (opus) with: the request in one paragraph, the acceptance criteria, the range
   (`git diff <task base>...HEAD`; `af task show` gives the base), the af path, and what is sensitive. On a large
   diff or one touching accounts, permissions, personal data, money or uploads, start a second reviewer in
   parallel with a different focus (e.g. security and data flow), and use the security-audit skill on the
   sensitive flows when it is installed.
3. **Triage** each finding: fix it (yourself for small things, a builder for larger ones) or reject it with a
   reason you would defend to the user. Don't fix style the project does not follow.
4. After fixes: commit, `af checks run --quiet`, and review again what changed since (a short range, one
   reviewer) when the fixes were more than trivial.
5. Record the verdict on the final commit: `af review --verdict pass --summary "<n> findings, <m> fixed,
   <k> rejected: …"` (or `--verdict changes` when something real remains, and tell the user).
6. Tell the user what was found and what you did about it.
