---
name: demo
description: Run the app, look at it in a real browser (screenshots on desktop and phone, console errors) and check its flows with recorded commands. Use whenever there is something to show, to verify UI work, and for the baseline before changing pages.
---

# Demo and visual check

This skill adds method, it does not replace anything: every Claude Code ability (tools, agents, background
work, browser, containers, the user's own instructions) still applies, and the user's wishes win over any step.

`af` is the aifactory CLI given at session start.

1. Build first when the dev server would hide errors (`npm run build` catches type and route errors), through
   `af run -- …` so it is evidence.
2. Start the app as the project runs it (README, package scripts), in the background (Bash with
   run_in_background), bound to localhost; seed the database first if the app needs data. Third-party code runs
   inside the sandbox; if the sandbox blocks the port or the network the app needs, tell the user what to allow
   instead of turning the sandbox off.
3. Look at each page you changed or will change: with a browser tool when one is available (Claude in Chrome,
   the built-in browser), otherwise a Playwright script if the project has Playwright
   (`af run -- npx playwright …` with screenshots to a file you then Read). Desktop (1366x860) and phone
   (375x812). Look for real: layout, alignment, empty or broken areas, overflowing text, fonts, contrast, copy,
   JavaScript console errors (zero is the target).
4. Flows (login, create, edit): check them with recorded commands too — `af run -- curl …` with a cookie jar,
   or the Playwright script — and verify the data changed. Those `cmd:N` are the ledger's proof for behaviour.
5. Stop the processes you started when you are done, unless the user wants the app left running.
