# Verify a side-by-side synthetic I24 upgrade

This optional CLI is restricted to local synthetic runs with a verified
I24 site. The original run stays in place. The normal RStudio entry point
does not call this script. The CLI additionally requires the R package
fs for directory, symbolic link and hard link checks. Use a fresh process
from the trusted I25 runner directory with its regular R dependencies.

~~~text
Rscript --vanilla scripts/upgrade_verified_i24.R <source_run> <new_destination> <trusted_inventory.csv> [project_root]
~~~

Use direct absolute local paths or direct paths relative to the runner.
The default project root is the current directory. The destination's parent
must already exist. Choose a new directory name beginning with a letter,
digit or underscore and containing only those characters, hyphens and
periods. Existing destinations, overlapping trees, path traversal, linked
files and linked directories are rejected. Keep the source, trusted
inventory and staging area under exclusive local control throughout.

## Trust and inputs

The inventory is an external, already trusted UTF-8 CSV with exactly two
columns named relative_path and sha256. Each record contains one path
relative to the source run, using forward slashes, and one lowercase
64-character hexadecimal SHA-256 digest. Include every regular file under
outputs/ recursively, including outputs/atlas_build_context.json and
outputs/output_manifest.csv. Include exactly one additional record for
site/public-manifest.json. That manifest binds the parent site contents.
Exclude the site archive, logs and reviewer materials. Store this inventory
outside both runs. The CSV limit is 1 MiB and each checked file is limited
to 64 MiB. The runner's own input and publication limits still apply.

The inventory must come from a known and trusted snapshot. It carries no
signature. Computing checksums from an unknown folder at upgrade time
cannot establish provenance. The synthetic exercise below records a
baseline immediately after the controlled fixture generator finishes.
It supplies no trust evidence for another run.

The CLI checks the parent manifest hash, site files, metadata version,
synthetic flag, run identity and all retained hashes. It selects only
registered aggregate inputs, the build context and the completion status.
I24 writes the mutable completion status after its internal output manifest,
so only that status may be absent from the old path list. Its external hash
is mandatory when the file exists. Unregistered files are checked against
the external inventory and excluded from staging.

## What changes

The CLI creates a new staging directory beside the requested destination.
It copies only selected inputs, rechecks their hashes and runs the same
strict offline CSV hydration and writer used by rebuild_atlas_from_outputs.R.
The verified parent build ID is passed directly to the new writer. The
new run retains the original run ID and records offline_rebuild as its
origin. The I25 project supplies current resources and screening rules.
Missing local policy evidence can withhold previously visible results.
An upgrade does not collect missing measurements or repair incomplete
interpretation.

To preserve an eligible grouped numeric distribution, start the new CLI
process with both DALYCARE_REGISTRY_NUMERIC_POLICY_FILE and
DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE pointing to the independently verified
resources used for collection. Identical reviewed policy and binding bytes
are required. The wrapper never reconstructs that authority from archived
rows or a public site. In the fictional fixtures, an upgrade without these
two resources changes the existing published numeric row to invalid_contract
and withholds its groups. This is a loss of usable evidence in the new site.
The original is unchanged. Check the registry assessments before using a
rebuilt site.

The staged site must pass metadata and lineage verification. Packaging
checks the site allowlist, extracts the ZIP and compares each file's hash.
The writer keeps any newly generated internal review artifacts outside
the site and ZIP. The private output manifest is rebased to the destination.
The wrapper checks retained and staged inputs again before promoting the
directory by a single sibling rename. Failed checks stop promotion and
trigger cleanup of the wrapper's own staging directory. A process killed
before cleanup can leave an unpromoted staging directory.

## Reproduce the synthetic checks

~~~text
Rscript --vanilla tests/test-i25-upgrade.R
Rscript --vanilla tests/exercise-i25-upgrade.R
Rscript --vanilla tests/exercise-i25-upgrade.R 73
Rscript --vanilla tests/exercise-i25-upgrade-bound.R
Rscript --vanilla tests/exercise-i25-upgrade-bound.R 73
~~~

The first command covers isolated controls. The integration exercise uses
the adjacent baseline/.artifact-temp/s/runs directory with one completed
six-source synthetic run and the adjacent i24-six.log completion record.
It writes trusted-synthetic.csv and the new upgraded directory under
upgrade-test beside the runner. The optional 73 argument selects the sibling
baseline/.artifact-temp/f/runs and i24-f.log for the broader fictional run,
writing trusted-synthetic-73.csv and upgraded-73 instead. An existing
destination is refused. Append --verify-existing to either exercise command
to repeat verification of its existing outputs without rerunning the upgrade.
The helper never generates an inventory for an arbitrary input path.

The last two commands reuse the same inventories. Each independently
generates fictional policy and unit resources in a dedicated fixture
directory, compares their hashes to the freshly generated baseline resources
and explicitly supplies both to the upgrade. These runs create upgraded-bound
and upgraded-73-bound. The test compares the released numeric distribution
and public policy with the corresponding baseline, requiring the complete
screened numeric row to agree and no invalid contracts among the 217 registry
rows. The synthetic resources have no standing outside these tests.

The optional --temporary argument to exercise-i25-upgrade-bound.R repeats
the entire upgrade under the R session's temporary directory. It preserves
the earlier verified copies. Use the actual F project path for these tests
because the path guard deliberately rejects directory junctions. The old
C project path is retained for existing links.
