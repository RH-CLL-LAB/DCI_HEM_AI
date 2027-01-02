# Workstation authoring sources

These scripts document the earlier reference compilation, quality workflow and design review. They are separate from the R1 source runner and are unnecessary for its fictional tests. They expect their original local workspace layout, including version-specific inputs that are deliberately absent from Git. Some test scripts refer to earlier evidence contracts. Use the runner tests for R1 behaviour.

* `reference-work` contains compilation, checking and reader-generation code. Its source editions, reference files, computed dictionaries, ballots, authority records and generated websites are excluded.
* `policy-review` contains the independent proposal, rehearsal, reconciliation, workbook-generation and read-only review utilities. The original pre-revision rehearsal documents the prior controls. Proposals, review text, decisions, workbook, receipts and generated evidence are excluded. The workbook example uses a generic local output folder.

Only use separate, authorised local inputs. Do not copy data or evidence into this checkout, commit generated artefacts or relax failed verification checks.
