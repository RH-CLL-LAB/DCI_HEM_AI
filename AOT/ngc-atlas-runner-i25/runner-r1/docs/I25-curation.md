# I25 local quality rounds

This workflow uses fictional decisions. It cannot grant collection, local mapping,
transfer or release permissions. Keep the queue, forms and history outside reader
sites. The earlier sampling format lacks class revisions and requires a fresh
review under this revision.

## What opens a definition for the fictional display

Only verified exact definitions can enter quality sampling. The scope combines
source, field, system, edition, relation and rule. All claims in that scope,
including objections, contribute to the revision. The first display is empty.
Each class needs at least one actual quality check and every sampled item in that
class must pass. Unsampled exact definitions in a passing class can then appear.
A deferral holds that revision. A failed quality check suspends the whole scope,
including after changes. A display alias needs its own confirmed response and an
eligible underlying definition. A grouped exception cannot approve other members.

## Running a round

1. Use `i25_batch` on the independently verified proposals and freeze the result.
   The recorded seed gives a reproducible order. Each new or changed class gets
   one place before any gets a second, up to five quality checks. At most five
   exception groups contribute one representative each. Overflow stays pending.
2. Use `i25_import` with the trusted batch, both review tables and a freshly
   reconstructed current batch. Preserve independent custody of the original
   evidence and review history. A local checksum cannot authenticate a reviewer.
3. Keep the ordered history for `i25_display_revision` and `i25_backlog`.
   The round records four disjoint sets. `checked` contains actual responses
   and is also carried as `covered` for existing callers. `eligible` contains
   unsampled peers of passing samples. `grouped` contains unseen exceptions
   in represented groups. `pending` contains remaining candidates and held
   peers from the round. The backlog additionally tracks earlier deferrals,
   suspended scopes and unresolved or unused aliases.
4. For changing evidence, pass the preceding frozen batch and full history to
   `i25_refresh_review`. It reopens changed classes, including a return to
   earlier inputs, and reports affected builds. Carry the returned batch into
   the next refresh. Starting over with an unrelated batch loses this continuity.
   A list of previous IDs can help schedule checks but cannot activate a display.

Run `Rscript --vanilla tests/test-i25-curation.R` from the runner directory.
The regression uses simulated forms in memory. It checks the six-class overflow,
multi-round carryover, reversion, suspension, grouped aliases and tampering.
