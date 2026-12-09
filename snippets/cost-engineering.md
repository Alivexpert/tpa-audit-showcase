# AI Cost Engineering (LLM FinOps)

Running LLMs in production is a cost-optimization discipline, not an afterthought. These are the levers
I used on the platform, in rough order of impact. (Sanitized patterns, not the proprietary prompts.)

## 1. Prompt caching → cached input at ~10% of the normal rate
The two AI stages (analysis, report) share a large, **byte-stable** instruction prompt that repeats on
every call. Putting it in a cache-controlled system block means the provider serves it at ~0.1× input
cost after the first write (within the cache TTL), and cuts latency too. The rule that makes it work:
keep the stable, expensive instructions in the *cached* block and put only the small, volatile
per-request data in the uncached turn.

**Lesson:** the cheapest token is one you don't re-send. Structure prompts so the big invariant part is
cacheable and the variable part is tiny.

## 2. Self-hosted embeddings → zero per-call API spend + no data egress
Semantic retrieval needs an embedding per chunk and per query. Instead of a per-call third-party
embeddings API, I run a small **in-cluster** embeddings service (HuggingFace Text-Embeddings-Inference,
a compact open model). That removes a per-token line item entirely *and* keeps client data inside the
trust boundary (a compliance requirement, not just a cost one).

**Lesson:** for high-volume, low-complexity model calls (embeddings), self-hosting a small model often
beats a metered API on both cost and data-residency.

## 3. Retrieval shrinks the context you pay for
Rather than stuffing whole documents into the model, hybrid retrieval sends **only the passages relevant
to each criterion**. Fewer input tokens per call, and better answers (less distraction). Retrieval is a
cost lever as much as a quality one.

## 4. Token budgets + right-sized calls
Per-request `max_tokens` are bounded to what each task actually needs, and non-streaming calls are tuned
so timeouts don't force expensive retries. Small, unglamorous, adds up at volume.

## 5. Cloud hygiene (the non-LLM half of FinOps)
- **Idle-cluster stop** when not in use (compute is the biggest cloud line item).
- **Image / build-cache reclaim** to keep the registry and local disk from ballooning.
- **Version-pinned images** (and, with the CI pipeline, git-SHA tags) so you always know what's running
  (no wasteful "which build is this?" redeploys).

---
### How I'd measure it next
The natural next step is **per-request unit economics**: log tokens-in/out + cache-hit ratio + retrieval
size per call, and chart cost-per-audit-section over time — turning cost from a monthly surprise into a
tracked, optimizable metric.
