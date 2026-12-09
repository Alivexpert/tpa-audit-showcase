# AI-Assisted TPA Audit Intelligence Platform (Architecture Showcase)

> **What this is:** a sanitized portfolio walkthrough of a production AI platform I designed and built —
> an AI-assisted audit system for TPA (third-party administrator) claims audits in a specialty insurance market.
>
> **What this is *not*:** the source. The production repo is private — it holds real client engagement
> data and proprietary audit methodology (prompts + criteria), so this showcase carries **no client
> data, no live prompts, and no live criteria**. Everything here is architecture, design reasoning, and
> illustrative (mock) code patterns.

### ▶ Try it — [clickable demo](https://alivexpert.github.io/tpa-audit-showcase/demo/) (no install, no sign-in)
The real frontend, running on a **fictional** TPA with made-up criteria and evidence. The AI answers were
recorded from a real end-to-end run and are replayed in your browser; your changes stay in your tab.
How and why: [ADR-001](docs/adr-001-static-demo.md).

---

## The problem

TPA audits are slow, expert-bound, and deliver a fragile Excel "workbook" that breaks when
emailed around. A senior subject-matter expert (SME) reviews evidence, judges each control, and writes
up exceptions by hand. The goal: **make the expert faster without ever taking away their judgment or the
defensibility of the record** — a regulator must be able to ask "why did this fail?" and get a
traceable answer.

## The core idea: two AIs with a human gate

```
evidence → AI#1 (criteria analysis) → HUMAN GATE (SME scrub) → AI#2 (report) → deliverable
```

- **AI#1** drafts a judgment per criterion (status + justification + citations).
- **The human gate** is the SME accepting / correcting / waiving each row — the trust step.
- **AI#2** writes the report from **only the validated record**, never the raw docs — which is what keeps
  the deliverable deterministic and defensible.

The methodology is **data, not code** ("criteria-as-data"): uploading a different audit profile reshapes
the whole audit with no code change.

## Screenshots (from the demo, fictional data)

| | |
|---|---|
| ![Engagement overview](docs/screenshots/1-engagement-overview.png) **Engagement overview** — five sections, all scrubbed | ![Payload routing](docs/screenshots/2-payload-routing.png) **Payload** — documents auto-routed to sections; the SME can re-route |
| ![The scrub](docs/screenshots/3-scrub-human-gate.png) **The human gate** — AI#1's verdicts on the left, AI#2's chapter on the right | ![Row detail](docs/screenshots/4-scrub-row-detail.png) **Row detail** — observed practice, justification, citation, recommendation. Here the SME **corrected** an AI verdict to GAP |
| ![Compiled report](docs/screenshots/5-compiled-report.png) **Compiled report** — executive summary across all sections | ![Criteria as data](docs/screenshots/6-criteria-as-data.png) **Criteria-as-data** — the methodology is an editable template |

## Architecture (C4)

System context below; full **C1 / C2 / C3** diagrams in [`docs/architecture-c4.md`](docs/architecture-c4.md).

```mermaid
flowchart TB
    sme["👤 SME Auditor<br/><i>the human gate</i>"]
    admin["👤 Admin / Coordinator"]
    platform["🏛️ TPA Audit Intelligence Platform"]
    claimsys["TPA Claims System<br/><i>(alongside, not replaced)</i>"]
    anthropic["Anthropic API (Claude)"]
    embeddings["In-cluster Embeddings (bge-base)"]
    client["The Client<br/><i>(insurer / market)</i>"]

    admin -->|"uploads evidence"| platform
    sme -->|"scrubs / validates"| platform
    sme -.->|"reviews claim files in"| claimsys
    platform -->|"analysis + report"| anthropic
    platform -->|"semantic retrieval"| embeddings
    platform -->|"delivers report"| client
    claimsys -.->|"claim / loss-run data"| platform
```

## The AI stack (built as four thin, verified slices)

- **A · Semantic retrieval** — hybrid RAG on Postgres/pgvector: dense (cosine, HNSW) + sparse (full-text)
  fused by Reciprocal Rank Fusion, partitioned per engagement. Routes the right evidence to each
  criterion. → [`snippets/hybrid_retrieval.py`](snippets/hybrid_retrieval.py)
- **B · Glass-box trace** — every AI#1 decision records *why* (per-criterion provenance) so the SME (and
  a regulator) can inspect it. Instrumentation, not autonomy — the verdict path stays deterministic.
- **C · Learning loop** — retrieves similar *past validated decisions* to inform the scrub. "Retrieve,
  don't retrain": the system improves via readable precedent, not opaque weight updates. Profile-partitioned.
- **D · Criteria induction** — drafts candidate criteria from the accumulated corpus (assist-only; a human
  always authors the methodology).

All four shipped behind **feature flags (dark launches)** with graceful fallback, verified with an
evaluation harness (recall@k). → [`snippets/dark_launch.py`](snippets/dark_launch.py)

## Running today vs designed

| Capability | Status |
|---|---|
| Two-AI + human-gate pipeline, criteria-as-data, cite-gated verdicts | **Running in production** |
| Prompt caching of the stable instruction prompts | **Running** |
| In-cluster embeddings service (CPU, no external API) | **Running** |
| A · Semantic retrieval / B · Glass-box trace | **Running** (B records whenever A runs) |
| C · Learning loop / D · Criteria induction | **Deployed, flag off.** The code is live but inert, waiting for enough validated decisions to be useful |
| Postgres + pgvector | **Running as a single in-cluster pod**, not yet HA or backed up |
| Terraform (managed Postgres with PITR backups) + GitHub Actions CI/CD with OIDC | **Written, not yet applied.** Deploys are currently scripted from a workstation |
| Autoscaling (HPA / KEDA scale-to-zero) | **Designed**, on the roadmap |
| Clickable static demo (fictional data, recorded AI replay) | **Live**: [demo](https://alivexpert.github.io/tpa-audit-showcase/demo/) · [ADR-001](docs/adr-001-static-demo.md) |

The retrieval eval harness is small and hand-labelled. It took recall@5 from 50% to 100% by catching two
real retrieval bugs, which makes it a regression guard rather than a benchmark.

## AI cost engineering (the part I'm proudest of)

Running LLMs in production is a FinOps problem. What I did → [`snippets/cost-engineering.md`](snippets/cost-engineering.md):

- **Cached input tokens billed at ~10% of the normal rate** via prompt caching of the large, stable instruction prompts.
- **Eliminated per-call embedding API spend + data egress** by self-hosting embeddings in-cluster.
- **Smaller context** via retrieval (only the relevant passages reach the model), token budgets, and
  non-streaming tuning.
- **Cloud hygiene**: idle-cluster stop, image/build-cache reclaim.

## Engineering practices

- **Thin vertical slices**, each: build → verify in layers (unit → real Postgres+pgvector → eval harness)
  → deploy → document.
- **Determinism + auditability as invariants** — the verdict path is reproducible and cite-gated;
  strict per-tenant / per-profile partitioning prevents cross-client data bleed.
- **IaC + CI/CD (written, not yet applied)** — Terraform (AKS, ACR, managed pgvector Postgres with PITR
  backups) and GitHub Actions with **OIDC federated auth (no stored cloud secrets)**.
- A pre-commit **confidentiality guard** that blocks secrets/client-data from ever being committed.

## Tech stack

Python · FastAPI · SQLAlchemy · Alembic · PostgreSQL + **pgvector** · HuggingFace TEI embeddings ·
Anthropic Claude · React + TypeScript · Docker · **Azure Kubernetes Service** · Azure Container Registry ·
**Terraform** · **GitHub Actions (OIDC)**.

## Where this sits in the market
This is a **specialist, vertical build of what the category leader ([Fieldguide](https://www.fieldguide.com/))
does** — AI + human-in-the-loop audit automation — focused on the specialty-insurance TPA / delegated-authority niche.
The bet isn't breadth; it's **depth**: encoding a senior SME's methodology as data, and a
**determinism/glass-box** architecture (reproducible, cite-gated verdicts) that a regulator-facing audit
demands.

## Results & what I'd do next
**Shipped:** the four AI slices (retrieval → trace → precedent → induction), each dark-launched behind a
flag with graceful fallback and checked by a recall@k eval harness; a two-AI + human-gate pipeline that
keeps the deliverable deterministic; prompt caching of the large stable prompts (cached input billed at ~10%
of the normal rate) and self-hosted in-cluster embeddings (no per-call API spend, no data egress).

**What I'd do next:** per-request **unit economics** (tokens-in/out + cache-hit + retrieval size → cost
per audit section, charted over time); a **precedent-quality** loop as the validated corpus grows;
**autoscaling / scale-to-zero** for the embeddings tier; and applying the Terraform + OIDC CI/CD that is
already written, which brings the managed, backed-up Postgres cutover with it.

## Author

**Ashutosh Sonawane** — designed and built the platform end to end with a senior audit SME.
GitHub: [@Alivexpert](https://github.com/Alivexpert)

---

*Sanitized showcase. © 2026 Ashutosh Sonawane. Code snippets are MIT-licensed and illustrative.*
