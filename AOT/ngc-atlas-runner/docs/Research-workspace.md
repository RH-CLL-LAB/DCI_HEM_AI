# Research workspace for the single73 runner

Use [NGC-runner-operations.txt](NGC-runner-operations.txt) for the existing readiness and collection procedure. Extract the whole source archive in a new directory. Keep the existing approved local configuration and disclosure review in force. No connection, credentials, clinical data or private mappings are supplied by this change.

## What the site builds

The R collector and the offline CSV rebuild both use the same site templates. The Python site writer packages the same workspace. Open the generated DALYCARE_atlas.html inside the extracted site directory. No web service is needed. The public manifest records the build ID, collection and interpretation outcomes, asset sizes and SHA-256 digests. Both publishers charge the workspace against the existing cold-load budget.

Home combines the clinical questions and the indexes for the current export. For a study, choose a disease, open the worked study, follow a step and resume. Checkmarks only track reading. For a field assessment, search the full source.column identifier. Measurements distinguishes pinned terminology from observed evidence. Use the calendar to compare supplied source years. Source names, disease guides, and event labels do not establish clinical equivalence, a shared population, test-year counts or permission to link. Unknown and withheld evidence cannot support a numerical conclusion.

The search uses local English and Danish keywords and labels partial paths. It does not interpret arbitrary study protocols. Do not enter personal data. Workspace searches, filters and checklist progress expire with the open document. A reload on a detail screen explains the expired selection. Native detail links open a new tab to preserve the workspace.

## Reading a study or checking a citation

A disease filter moves focus to the results heading. Press Tab for the first topic. The worked studies are fixed examples. Where a search identifies another event or the opposite order, the study and note flag the difference. Keep the requested sequence separate from the example. Search text stays in memory. The note uses “Matched topic” for a recognized event pair and states which criteria were not evaluated. For example, an infection after treatment and infection-free survival are different endpoints. Recognized infection-free wording stops before the positive example. For a more complex infection query the note leads with “Endpoint unresolved”. It asks whether infection must be present or absent and separates any timing clue from the fixed example. Confirm the full endpoint, window, specimen and treatment line separately with the investigator. The search cannot interpret every wording or infer feasibility. Each new search starts its own review marks. Check the registry, any additional candidate sources and the dates separately. A sampling date cannot establish treatment administration or infection onset.

Paste the full evidence key from a preview into Home, including the table name and middle dot. Record profile shows the supplied source record counts. Registry assessment opens the separate reviewed summary or states why it is unavailable. Neither a missing summary nor a withheld value means zero. Untyped historical registry links keep the assessment view.

## Reproducible local validation

Use an isolated checkout with the dependencies in DESCRIPTION, the local R packages required by the synthetic fixture, Python 3.10+, Node, Playwright and Chrome. No database or real run folder is needed. From the source directory in PowerShell run

```powershell
$env:DALYCARE_SYNTHETIC_WORK = '.artifact-temp/i21-check'
Rscript --vanilla tests/generate-production-site.R
python -B tests/audit-synthetic-site.py $env:DALYCARE_SYNTHETIC_WORK
foreach ($phase in @('collected','rebuilt')) {
  $env:ATLAS_TEST_SITE = Join-Path $env:DALYCARE_SYNTHETIC_WORK "verified/$phase"
  $env:DALYCARE_EVIDENCE_FIXTURE = $env:ATLAS_TEST_SITE
  node --test tests/test-research-workspace.cjs tests/test-runner-evidence.js tests/test-i20-questions.cjs tests/test-i20-navigation.cjs tests/test-i20-profile.cjs tests/test-i21-endpoints.cjs
}
```

The exercise supplies six artificial file sources to the normal entry point using a test map and a synthetic unit policy. It validates both the original archive and the offline rebuild. The browser test requires the synthetic marker. The database, live schema and deployment remain separate checks inside the authorized environment. Never use the fixture settings, mappings or evidence as configuration for a live run.
## Exercise all 73 configured names

In a fresh R process, set `DALYCARE_TEST_MAP_73=TRUE` and choose a new `DALYCARE_SYNTHETIC_WORK` under `.artifact-temp`. Repeat the procedure above, adding `--full-map` to the Python audit. This uses the 73 table names and domain labels, with file inputs only. Six sources have purpose-built examples. The others have two invented columns each to exercise routing, indexing and unavailable assessments. This does not model production schemas, credentials, permissions or clinical validity.

Run `Rscript --vanilla tests/test-runner-unbound-pathology.R` for the file-backed and unresolved pathology source checks. Those cases keep counts unavailable and omit the database template. Custom query text must still be rejected.
