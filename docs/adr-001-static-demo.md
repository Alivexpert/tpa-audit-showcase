# ADR-001 — A static, clickable demo instead of hosting the app

**Status:** Accepted · 2026-12-09

## Context
The platform is private: its repository holds real client engagement data and a subject-matter
expert's proprietary methodology (criteria and prompts). I still want reviewers to *use* the product,
not just read about it, with nothing to install and no sign-in.

Hosting the real app publicly would mean exposing a backend, a database and a paid model API, and it
would put the methodology one network call away from anyone.

## Decision
Publish a **static build of the real frontend**, backed by an in-browser stand-in for the API:

- **Fictional data, real run.** A copy of the app (made with `git archive`, so nothing uncommitted or
  ignored comes along) was seeded with a made-up TPA, made-up criteria and made-up evidence, then run
  end to end against the real model: AI#1 analysis → auditor scrub → AI#2 report → compiled report.
  The demo copy used short **generic prompts**, not the production ones.
- **Snapshot + replay.** Every API response the remaining screens need was captured. In the static
  build, `fetch` calls to the API base are answered in the browser: reads come from the snapshot,
  edits (scrub decisions, routing, criteria) apply in memory for that tab, and AI calls **replay the
  recorded answers**. Nothing reaches a model or a server.
- **Build-time flag.** `VITE_DEMO=1` swaps the API base, installs the stand-in, adds a banner and
  removes sign-in/sign-out and the live-only buttons. Because it is a compile-time constant, the
  production endpoints and auth code are not in the demo bundle at all.
- **Hash routing + relative base**, so it works from a GitHub Pages sub-path; the font is bundled,
  so the page makes **no third-party requests**.
- **Smaller surface.** Only the core story ships: audits → payload routing → section scrub →
  compiled report → criteria templates. Admin, prompt-management and prototype screens were removed
  from the demo build.

## Leak-scan gate (zero hits required)
Before anything is published, a scanner checks the bundle, every snapshot file, the exports, the
compiled report and the visible text of every screen for:
- a denylist of client, people, firm and market names, personal identifiers, local paths, cloud
  resource names and key prefixes;
- **8-word fingerprints of the real criteria, data and prompts** — so the proprietary wording can't
  slip through even if a model echoes it.

A positive control (planted name, planted key, one real criterion sentence) confirms it catches
leaks. Every screenshot is also checked by eye.

The gate caught real issues during the build, which is why it exists. The first AI run echoed the
expert's own criterion wording because the demo copy still used the production prompts, so they were
replaced with generic ones and the run was repeated.

## Consequences
- ✅ Reviewers get the real UI and real (recorded) AI output, with no install, no cost per visit and
  no data or methodology exposure.
- ✅ Hosting is free and static; there is nothing to patch or keep running.
- ⚠️ The AI is **replayed, not live**: re-running a section returns the same recorded answer, and the
  report copilot is off. The banner says so.
- ⚠️ The generic prompts produce plainer prose than production. That is deliberate: the expert's
  voice is part of what stays private.
- ⚠️ The snapshot must be regenerated (scripted) if the UI's API usage changes.
