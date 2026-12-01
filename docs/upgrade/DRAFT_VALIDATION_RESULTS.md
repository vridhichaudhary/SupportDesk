# Draft citation validation and bounded context

Implemented 1 December 2026 as a Phase 4 checkpoint. This does not complete the
planned LangGraph workflow, accounting or evaluation phases.

## Behavior

Ticket drafts now follow explicit authorized retrieval, generation, deterministic
citation validation and safe fallback paths. Missing configuration skips query
embedding entirely. Missing sources skip generation. Retrieval and generation
failures produce distinct unavailable outcomes, without exposing provider errors
or claiming that missing documentation caused a provider outage.

Generated text must be nonempty, at most 12,000 characters, and contain supported
inline source numbers. Out-of-range, zero, negative, padded and grouped/range
references are rejected. A rejected answer is replaced with an escalation
recommendation and no citations. Only actually cited sources are returned, keeping
their original prompt numbers. The retrieval match is calculated from those
sources, without the former artificial minimum score.

The API adds `outcome`, `reason`, `citation_validation` and `context_truncated`.
The ticket UI explains missing evidence, invalid/missing citations and temporary
provider failures separately. It states that a reference check does not establish
answer accuracy. Acceptance still only inserts a draft; sending a customer reply
remains a separate human action. Late generation results are discarded when the
user changes ticket or a newer generation request supersedes them.

Context uses at most ten recent public messages, selected at the database, in
chronological order. Internal notes are excluded before the limit. Subject/body
limits are 500/6,000 characters; each history body is capped at 1,000 characters.
Up to five source excerpts use at most 200 title and 2,000 content characters each.
The UI warns when text was shortened. Search queries remain capped at 500
characters. These are character limits, not measured token or monetary budgets.

When the database is available, each suggestion and a metadata-only
`COPILOT_DRAFT_GENERATED` audit event commit
together. The audit event records outcome/reason, validation status, context
shortening, source/citation counts and model name; no prompt, answer, source
content or raw exception is included. Existing acceptance/edit/rejection audit
events remain separate. A knowledge-database error returns a safe service-unavailable
error rather than trying to save a fallback in an aborted transaction. No database
migration or new credentials are required.

## Verification

- **304 passed, 1 skipped**; backend Ruff and Black passed.
- Regression coverage includes invalid references alongside valid ones, very
  long numeric references, missing citations, source subset/score selection,
  external failures, saved safe outcomes, generation audits, missing-key call
  avoidance, context bounds and recent-public-message selection.
- The existing authenticated HTTP draft-to-accept-to-public-reply integration
  path passes with the new contract. External providers are mocked in these tests.
- Frontend lint passed; Webpack production build generated all 34 pages. The
  existing local standalone trace-copy warning for the root portal manifest
  remains. Vercel packaging must be verified separately.

## Limits and next work

Citation validation checks that references point to the supplied source list. It
does not prove semantic entailment, source relevance, factual correctness or
resistance to every prompt injection. Live model-quality evaluations and human
review are still required. Retrieval currently uses the existing distance ranking
without a newly calibrated relevance threshold.

The orchestration remains ordinary Python rather than LangGraph. There is no
durable run-state/idempotency contract, aggregate workflow deadline, usage ledger,
concurrent budget reservation or additional live quality benchmark in this
checkpoint. Per-call limits remain those of the shared Gemini provider. Hosted
authenticated draft walkthroughs and provider availability need separate checks;
passing mocked tests or public health probes does not establish them.
