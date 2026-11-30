# Architectural and Design Decisions

## ADR-001: Direct Python + Ollama Pipeline over Multi-Agent Frameworks (OpenClaw)

- **Date:** 2026-11-30
- **Status:** Accepted
- **Context:**
  The system originally explored using an agentic framework (such as OpenClaw) running tool calls against local activity logs or vector stores to synthesize End-of-Day (EOD) activity reports. 

  Benchmarks and tests conducted on the target pilot server specification (Intel Core i5-10400, 8 GB RAM, no dedicated GPU, CPU-only inference) revealed critical operational issues:
  1. **Latency:** An agentic framework relying on iterative tool calling, re-prompting, and multi-turn loops took between **5 to 9 minutes** per daily report. In comparison, a direct deterministic Python fact extraction pipeline with a single-shot grounded narrative request takes approximately **30 seconds** total per report.
  2. **Reliability & Hallucinations:** Agentic loops frequently hallucinated metrics, fabricated non-existent commit hashes, invented test failure counts, or returned incomplete tool-call payloads rather than finalized reports.
  3. **Model Sizing (`1.5b` vs `3b`):** 
     - Evaluated on CPU inference, `qwen2.5:3b` was significantly slower and demonstrated lower grounded accuracy in first-prompt held-out tests (**50% pass rate** for 3b versus **80% pass rate** for `qwen2.5:1.5b`).
     - The smaller `qwen2.5:1.5b` model adhered closer to strict zero-shot constraints when factual tokens were pre-computed by deterministic Python logic.

- **Decision:**
  - **Direct Pipeline Architecture:** Python computes 100% of the facts, metrics, line counts, commit lists, and times deterministically. 
  - **Ollama LLM Boundary:** Ollama (`qwen2.5:1.5b`, `num_ctx: 4096`, `temperature: 0.1`) is invoked solely for a concise 3-to-5 sentence qualitative summary grounded entirely in the pre-computed facts.
  - **Narrative Guardrail:** Every LLM output is screened by a strict grounding validator (`validate_narrative`). Any ungrounded number, hash, file path, or duration causes an immediate retry or graceful fallback to facts-only reports, ensuring zero hallucinated reports are ever published.
  - **Concurrency Control:** LLM access is strictly constrained to **one call at a time** using an in-process thread lock and a PostgreSQL advisory lock (`998877665`) to prevent CPU starvation on low-spec host machines.
