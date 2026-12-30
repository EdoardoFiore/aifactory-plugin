---
name: domain-docs
description: Formats and rules for GLOSSARY.md (the project's own words) and docs/adr/ (decisions that are hard to reverse, surprising and a real trade-off). Use when writing or editing either, during an interview or when a change alters the domain.
---

# Domain docs: glossary and ADRs

Adapted from Matt Pocock's `domain-modeling` skill (MIT, see NOTICE.md).

## GLOSSARY.md

The project's vocabulary and nothing else: no implementation details, no spec, no notes. One file at the root
(a `GLOSSARY-MAP.md` lists contexts when a repository has several). Create it when the first term settles.

```md
# {Context name}

{One or two sentences: what this context is.}

## Language

**Paziente**:
Persona seguita dallo studio, con una **Scheda clinica** e i **Consensi** firmati.
_Avoid_: cliente, utente

**Seduta**:
Un appuntamento svolto con un **Paziente**, registrato nella sua **Scheda clinica**.
_Avoid_: visita, appuntamento (quando è già svolto)
```

Rules: pick one word per concept and list the others under _Avoid_; definitions of one or two sentences, what
it IS; bold other glossary terms inside a definition; only terms specific to this domain; group under
subheadings when clusters appear. Write terms in the language the users speak (Italian for an Italian
studio), the code may use English names: say so in the definition when they differ.

## ADRs

`docs/adr/0001-slug.md`, numbered in sequence. Write one only when all three hold: **hard to reverse**,
**surprising without context**, **a real trade-off**. Examples: the database, the auth approach, data that is
deliberately not stored, a law that forces a design, a deliberate deviation from the obvious path.

```md
# {Short title of the decision}

{1-3 sentences: the context, what was decided, and why.}
```

Optional sections only when they add value: Considered options, Consequences. When a decision changes, write
a new ADR that lists the old approach under Considered options, and delete the old one (git keeps it).
