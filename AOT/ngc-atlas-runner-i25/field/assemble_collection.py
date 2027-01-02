"""Build the separate field collector. The pinned R1 rehearsal stays unchanged."""
from hashlib import sha256

R1_SHA256 = "9d42f7c4b31b97f9d49e1b6322cd309a32ed96bcfb926367b219ea1d68c541ba"


def field_collection(r1_source: bytes) -> bytes:
    """Apply the field session contract once, during offline package assembly."""
    normal = r1_source.replace(b"\r\n", b"\n")
    if sha256(normal).hexdigest() != R1_SHA256:
        raise ValueError("Unexpected R1 collector. Review the field integration again.")
    text = normal.decode("utf-8")

    def change(before, after, n=1):
        nonlocal text
        if text.count(before) != n:
            raise ValueError("Unexpected number of integration points.")
        text = text.replace(before, after)

    # Every collection, preflight, and post-parse boundary must authenticate the
    # run-local map before any adapter choice. Fictional runs still invoke the
    # original inventory and file guards at each of those same boundaries.
    change("atlas_i25_rehearsal(", "atlas_i25_field_check(", 5)
    change('  # Never resolve an inherited connection setup during a file-only rehearsal.\n'
           '  bootstrap_path <- ""\n', "")
    # Keep run_atlas's existing lazy bootstrap_path default. An explicitly
    # allowed non-DB loader may need it too. File-only branches never force it.
    # Require successful access before declaring a live collection usable,
    # even if a legacy skeleton setting was left in the operator's environment.
    change("  if (atlas_allow_empty_live_run()) return(FALSE)\n", "")
    change("Set DALYCARE_ATLAS_ALLOW_EMPTY_LIVE_RUN=TRUE only for fixture/skeleton dry-runs.",
           "Review local access and retry. A field run cannot publish an empty skeleton.")
    # MCL cohort analysis is an independent optional study. A fresh Atlas
    # must neither grant it live access nor ingest prior standalone ZIPs.
    change("    mcl_count_run_mode <- mcl_count_mode(db_adapter)",
           '    mcl_count_run_mode <- "plan"')
    change("      mode = mcl_count_run_mode,\n      db_adapter = db_adapter,",
           '      mode = mcl_count_run_mode,\n      db_adapter = NULL,\n'
           '      atlas_output_dir = "", atlas_output_zip = "", ki67_text_scan = FALSE,')
    change('  mcl_triangle_count_source <- if (exists("mcl_count_resolve_standalone_output_source", mode = "function")) {\n'
           '    mcl_count_resolve_standalone_output_source(project_root = project_root, outputs_dir = output_dir)\n'
           '  } else {\n'
           '    list(outputs_dir = "", metadata = mcl_triangle_empty_standalone_output_source())\n'
           '  }\n'
           '  payload_mcl_triangle_counts <- if (exists("mcl_count_read_outputs", mode = "function") &&\n'
           '                                      nzchar(mcl_triangle_count_source$outputs_dir %||% "")) {\n'
           '    atlas_read_selected_mcl_outputs(mcl_triangle_count_source$outputs_dir, project_root)\n'
           '  } else {\n'
           '    list()\n'
           '  }',
           '  mcl_triangle_count_source <- list(metadata=mcl_triangle_empty_standalone_output_source())\n'
           '  payload_mcl_triangle_counts <- list()')
    return ("# I25 field collector. Load through i25/field/engine.R.\n"
            "atlas_i25_field_version <- 1L\n" + text).encode("utf-8")
