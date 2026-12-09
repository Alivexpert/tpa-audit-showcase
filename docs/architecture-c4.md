# TPA Audit Intelligence Platform — Architecture (C4 Model)

An AI-assisted audit platform for TPA (Third-Party Administrator) claims audits in a specialty insurance market. Its core methodology is a **two-AI + human-gate flow**: **AI#1** analyses each piece of evidence against the audit criteria, a human **SME auditor scrubs and validates** every row (the trust gate), and only then does **AI#2** write the report — reading *only* the validated record, which keeps the output deterministic and defensible. The methodology itself is treated as **data (criteria-as-data)** rather than hardcoded logic, so uploading a new audit profile reshapes the entire audit without code changes.

These diagrams follow the [C4 model](https://c4model.com/) at three levels of zoom: **C1 System Context** (the people and external systems around the platform), **C2 Containers** (the deployable units), and **C3 Components** (the internals of the backend). Diagrams are written in Mermaid, which GitHub renders natively.

---

## C1 — System Context

```mermaid
flowchart TB
    sme["👤 SME Auditor<br/><i>Domain expert; the human gate.<br/>Validates AI drafts on the scrub.</i>"]
    admin["👤 Admin / Coordinator<br/><i>Sets up engagements,<br/>uploads the evidence payload.</i>"]

    platform["🏛️ TPA Audit Intelligence Platform<br/><i>AI-assisted TPA claims audits via a<br/>two-AI + human-gate methodology.</i>"]

    claimsys["TPA Claims System<br/><i>The TPA's system of record. Source of<br/>loss-run / claim-file data.<br/>Sits alongside — not replaced.</i>"]
    anthropic["Anthropic API (Claude LLMs)<br/><i>Powers AI#1 and AI#2.</i>"]
    embeddings["In-cluster Embeddings Service<br/><i>HuggingFace TEI, bge-base-en-v1.5.<br/>Local — kept in-cluster for confidentiality.</i>"]
    client["The Client (insurer / market)<br/><i>Recipient of the final audit report.</i>"]

    admin -->|"uploads evidence,<br/>sets up engagements"| platform
    sme -->|"scrubs / validates<br/>each row"| platform
    sme -.->|"reviews individual<br/>claim files in"| claimsys

    platform -->|"analysis + report<br/>generation (HTTPS)"| anthropic
    platform -->|"embeds evidence<br/>for retrieval (HTTP)"| embeddings
    platform -->|"delivers the<br/>audit report"| client
    claimsys -.->|"claim / loss-run<br/>data feeds evidence"| platform
```

**What this shows.** Two human actors drive the platform: the **Admin/Coordinator** dumps the evidence payload and sets up engagements, and the **SME Auditor** performs the scrub — the human gate at the heart of the methodology. The platform sits *alongside* the **TPA's claims system** (its system of record for individual claim files), not in place of it; claim and loss-run data flow in as evidence, while the auditor still reviews source files there. Externally, the platform calls the **Anthropic API** for the two AI stages and a **local in-cluster embeddings service** for semantic retrieval — embeddings are kept in-cluster because Anthropic offers no embeddings model and client data must not leave the boundary. The finished report is delivered to **the client** (the insurer / market).

---

## C2 — Containers

```mermaid
flowchart TB
    admin["👤 Admin / Coordinator"]
    sme["👤 SME Auditor"]
    anthropic["Anthropic API (Claude LLMs)"]

    subgraph aks["Azure Kubernetes Service (AKS)"]
        oauth["oauth2-proxy<br/><i>Auth gateway / ingress.</i>"]
        frontend["Frontend<br/><i>React + TypeScript SPA,<br/>served by nginx.</i>"]
        backend["Backend<br/><i>Python FastAPI —<br/>API + AI orchestration.</i>"]
        tei["Embeddings Service<br/><i>HuggingFace TEI, bge-base-en-v1.5<br/>(768-dim). ClusterIP, in-cluster only.</i>"]
        db[("Database<br/><i>PostgreSQL 16 + pgvector.<br/>Evidence, embeddings, validated<br/>records, precedents, knowledge graph.</i>")]
    end

    acr["Azure Container Registry (ACR)<br/><i>Image registry.</i>"]

    admin --> oauth
    sme --> oauth
    oauth -->|"HTTPS via ingress"| frontend
    frontend -->|"HTTPS (authenticated)"| backend
    backend -->|"SQL"| db
    backend -->|"HTTP (in-cluster)"| tei
    backend -->|"HTTPS"| anthropic

    acr -.->|"pulls images"| aks
```

**What this shows.** All runtime containers are deployed on **Azure Kubernetes Service (AKS)**. User traffic enters through **oauth2-proxy** (the auth gateway), reaching the **React/TypeScript SPA** served by nginx. The SPA calls the **FastAPI backend**, which holds both the API surface and the AI orchestration. The backend talks to three data planes: **PostgreSQL 16 + pgvector** over SQL (the single source of truth — evidence, embeddings, validated records, precedents, and the knowledge graph), the **in-cluster TEI embeddings service** over plain HTTP (ClusterIP, never exposed externally), and the **Anthropic API** over HTTPS for the LLM work. Container images are pulled from **Azure Container Registry (ACR)**.

---

## C3 — Components (Backend)

```mermaid
flowchart TB
    evidence(["Evidence payload"])
    report(["Audit report"])
    anthropic["Anthropic API"]
    tei["Embeddings Service (TEI)"]

    subgraph backend["Backend (FastAPI)"]
        criteria["Criteria-as-data<br/><i>Templates/store that<br/>drive AI#1 (methodology = data).</i>"]

        retrieval["Retrieval / Semantic Matching (A)<br/><i>Chunking + embeddings client +<br/>hybrid dense (pgvector cosine) &<br/>sparse (full-text), fused by RRF.<br/>Engagement-partitioned.</i>"]

        ai1["AI#1 — Criteria Analysis Engine<br/><i>Scores evidence per criterion →<br/>status + justification + citations.</i>"]

        trace["Glass-box Trace (B)<br/><i>Per-criterion provenance:<br/>which passages, what scores.</i>"]
        precedent["Precedent / Learning Loop (C)<br/><i>Retrieves similar past validated<br/>decisions (profile-partitioned).</i>"]
        induction["Criteria Induction (D)<br/><i>Drafts candidate criteria from<br/>past decisions (assist-only).</i>"]

        gate{{"Human Gate — the Scrub<br/><i>SME accepts / corrects / waives<br/>each row. THE TRUST BOUNDARY.</i>"}}

        ai2["AI#2 — Report Construction<br/><i>Writes the report from the<br/>validated record ONLY.</i>"]

        persistence["Persistence Layer<br/><i>SQLAlchemy ORM over Postgres.</i>"]
        kstore[("Knowledge Store<br/><i>Graph + vector store<br/>in Postgres/pgvector.</i>")]
    end

    evidence --> retrieval
    retrieval -->|"embed"| tei
    retrieval --> ai1
    criteria -->|"feeds criteria"| ai1
    ai1 -->|"LLM analysis"| anthropic

    ai1 --> trace
    ai1 --> gate
    trace -.->|"inspectable draft"| gate
    precedent -.->|"informs SME"| gate
    induction -.->|"assist-only"| criteria

    gate -->|"validated record"| ai2
    ai2 -->|"LLM writing"| anthropic
    ai2 --> report

    retrieval <--> persistence
    ai1 <--> persistence
    gate <--> persistence
    ai2 <--> persistence
    trace --> persistence
    precedent <--> persistence
    persistence <--> kstore
```

**What this shows.** A request flows left-to-right through the methodology: the **evidence payload** is chunked and embedded by **Retrieval (Slice A)**, which uses hybrid search — dense pgvector cosine similarity plus sparse full-text, fused by Reciprocal Rank Fusion and partitioned per engagement — to surface relevant passages. **AI#1** then scores that evidence against each criterion, driven by the swappable **Criteria-as-data** store, and emits a status, justification, and citations. Before a human ever sees it, **Glass-box Trace (Slice B)** captures per-criterion provenance and **Precedent (Slice C)** pulls similar past validated decisions, so the draft the SME reviews is both inspectable and informed. The **Human Gate (the scrub)** is the explicit trust boundary — the SME accepts, corrects, or waives every row — and only that **validated record** feeds **AI#2**, which writes the final report from nothing else. Every component reads and writes through the **SQLAlchemy persistence layer** into a unified Postgres/pgvector graph-and-vector store; **Criteria Induction (Slice D)** rounds out the loop by drafting candidate criteria from past decisions on an assist-only basis.

---

## C4 — Deployment / Infrastructure (target state)

> **Status:** this is the *designed* deployment. The Terraform and the three GitHub Actions workflows are
> written but **not yet applied**. Today the same containers run on AKS (as in C2), Postgres + pgvector runs
> as a single in-cluster pod, and images are built and rolled out from a workstation.

```mermaid
flowchart TB
    dev["👤 Developer"] -->|"git push / PR"| gha
    subgraph github["GitHub"]
        gha["GitHub Actions<br/><i>CI (tests) · Deploy (build+push+rollout) ·<br/>Terraform (plan/apply). OIDC — no stored secrets.</i>"]
    end
    tf["Terraform<br/><i>provisions the Azure stack</i>"]
    anthropic["Anthropic API<br/><i>hosted LLM (vendor's GPUs, not ours)</i>"]

    subgraph azure["Azure — Resource Group"]
        acr["Azure Container Registry"]
        subgraph aks["AKS — general-purpose CPU nodes"]
            oauth["oauth2-proxy<br/><i>auth / ingress</i>"]
            fe["Frontend (nginx)"]
            be["Backend (FastAPI)"]
            tei["Embeddings (TEI, bge-base)<br/><i>CPU — no GPU, by design</i>"]
        end
        pg[("Azure PostgreSQL Flexible Server<br/>pgvector + PITR backups")]
    end

    gha -->|"terraform apply (gated)"| tf
    gha -->|"build + push images"| acr
    gha -->|"kubectl rollout"| aks
    tf -.->|"provisions"| acr
    tf -.->|"provisions"| aks
    tf -.->|"provisions"| pg

    acr -->|"pull images"| aks
    oauth --> fe --> be
    be -->|"SQL"| pg
    be -->|"HTTP (in-cluster)"| tei
    be -->|"HTTPS"| anthropic
```

**What this shows — and the deliberate cost/ops decisions in it.** Infrastructure is **Terraform** (RG,
ACR with managed-identity pull, AKS, and a **managed PostgreSQL Flexible Server with pgvector + PITR
backups** for durability). **GitHub Actions** handles CI, deploy, and gated Terraform — authenticating to
Azure via **OIDC federation (no long-lived cloud secrets)**, and building images on Linux runners. Two decisions worth calling out: the **LLM is hosted**
(Anthropic) — no GPU capex or model-ops on our side; the vendor's GPUs do the work — and **embeddings run
on CPU in-cluster** (bge-base via TEI), a deliberate trade to eliminate per-call API cost and keep data
inside the boundary. GPUs are intentionally *absent* — a cost liability avoided, not a gap.

**Scaling (honest status + roadmap).** Today the app tier runs at fixed replicas with a manual
idle-stop; it is **not** autoscaled. On the roadmap: **HPA** on the backend, **KEDA /
scale-to-zero** for the embeddings service, the **cluster autoscaler**, and — only if self-hosting a
model ever beats the hosted API on cost — an optional **GPU node pool**. That is where "dynamic" and
"GPU" legitimately belong: as planned evolution, not present-tense claims.
