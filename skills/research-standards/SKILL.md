---
name: research-standards
description: Research standards, specifications, libraries and best practices from primary sources, with citations and a source hierarchy. Use for technical research and fact-checking.
---

# Research with standards

## Source hierarchy (prefer the highest available)
1. The standard or specification itself (IETF RFC, W3C/WHATWG, ISO, OWASP ASVS/Cheat Sheets, NIST, OpenAPI, language specs).
2. Official documentation and changelogs of the library, framework or vendor.
3. The source repository: README, releases, issues (for maintenance state and known bugs).
4. Peer-reviewed papers and well-known reference implementations.
5. Reputable engineering blogs. Forums and AI-generated pages only as leads, never as proof.

## Method
- Start from exact names: the standard number, the library name, the API.
- Open and read the relevant section before citing; quote a short passage.
- Record the version or date; flag anything older than 2 years for fast-moving topics.
- For libraries check: last release, open security advisories, licence, adoption, maintenance (bus factor).
- For standards check: status (draft, proposed, final, obsoleted by …).

## Output discipline
- Each claim carries a source id; model knowledge is labelled `model-knowledge` and lowers confidence.
- Separate what the source says from your interpretation.
- State gaps: what you could not verify and where it would be found.

## Fact-checking another report
- Match each important claim to a source in the findings; mark unsupported or mis-cited claims.
- Check numbers, versions and dates against the quotes.
- Note important findings the report omits.
