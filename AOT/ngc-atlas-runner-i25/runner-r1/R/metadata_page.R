# Static, script-free reading guide. Never interpolate patient values or local paths.
atlas_meta_page <- function(x,project_root) {
  h <- function(v) {
    v <- gsub("&","&amp;",as.character(v),fixed=TRUE)
    gsub(">","&gt;",gsub("<","&lt;",v,fixed=TRUE),fixed=TRUE)
  }
  d <- x$dictionary
  a <- x$registry$assessments
  number <- function(rows,k,val) sum(vapply(rows,function(r)identical(r[[k]],val),logical(1)))
  stat <- function(n,title) paste0("<div><strong>",n,"</strong> ",title,"</div>")
  resolved <- number(d$mappings,"state","resolved")
  unresolved <- length(d$mappings)-resolved
  held <- d$withheld_definitions+d$withheld_raw_rows
  orphan <- d$orphan_raw_rows+d$orphan_link_rows
  example <- Filter(function(r)identical(r$kind,"numeric") && identical(r$evidence_scope,"distribution"),a)
  example <- if(length(example)) {
    r <- example[[1]]
    paste0("<h3>Trace a grouped result</h3><p>Paste this citation into the atlas search. On the assessment, check the exact field and policy before citing the group.</p><code>",
      h(paste("registry_field_summaries",r$table_name,r$source_column,x$run_id,paste("build",x$build_id),sep=" / ")),
      "</code><p>Verified for this grouped result <b>",h(r$verified_unit),"</b>. Configured hint <b>",
      h(atlas_meta_text(r$configured_unit,"unknown")),"</b>. Only the verified binding authorises the displayed group bounds.</p>")
  } else "<p>No verified numeric distribution is available here. Ask the source owner for exact unit evidence and an approved grouping policy.</p>"
  ids <- vapply(x$tables,function(t)t$id,character(1))
  origins <- paste(vapply(x$tables,function(t)
    paste0("<li><b>",h(t$id),"</b> &middot; ",h(t$provenance)," &middot; ",h(t$status)," &middot; ",h(t$row_grain),"</li>"),
    character(1)),collapse="")
  parent <- if(!is.null(x$parent_build_id)) h(x$parent_build_id) else
    if(x$build_origin=="collection") "none, collected in this run" else "unavailable"
  links <- paste(vapply(intersect(c("semantic_dictionary","column_profiles","registry_field_summaries"),ids),function(id) {
    t <- x$tables[[match(id,ids)]]
    if(!identical(t$status,"available")) return(paste0("<li>",id," &middot; ",h(t$status),"</li>"))
    paste0('<li><a href="../',t$csv,'">',id,'.csv</a> &middot; ',t$represented_row_count,' rows &middot; ',h(t$provenance),'</li>')
  },character(1)),collapse="")
  paste0('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
    '<meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;; style-src &#39;unsafe-inline&#39;; img-src &#39;self&#39;">',
    '<title>Metadata | DALY-CARE atlas</title><link rel="icon" href="../favicon.svg"><style>',
    '*{box-sizing:border-box}body{margin:0;color:#163149;background:#f2f6f7;font:1rem/1.53 system-ui,sans-serif;overflow-wrap:anywhere}',
    'header{background:#12354c;color:white}header a{color:white}header>div,main{max-width:70rem;margin:auto;padding:1.4rem clamp(1rem,4vw,3rem)}',
    'h1,h2,h3,p{margin:0 0 .7rem}h1{font-size:clamp(2rem,4vw,2.7rem);line-height:1.15}h2{font-size:1.3rem}h3{font-size:1.04rem;margin-top:1rem}a{color:#005d70;text-underline-offset:.2em;font-weight:650}a:focus-visible{outline:4px solid #d87d14;outline-offset:3px}',
    '.stats,.pair,nav{display:flex;gap:.8rem;flex-wrap:wrap;margin:0 0 1rem}.stats>div,.pair>section,article{background:white;border:1px solid #c9dade;border-radius:.65rem;padding:1.1rem;min-width:0}',
    '.stats>div{flex:1 1 8rem}.stats strong{display:block;color:#066659;font-size:1.8rem;line-height:1.2}.pair>section{flex:1 1 22rem}',
    'nav a{display:block;padding:.65rem 1rem;background:#00695c;border-radius:.4rem;color:white;text-decoration:none}nav a:hover{text-decoration:underline}',
    '.warning{background:#fff1d2;color:#583800;border-left:.3rem solid #a46806;padding:.8rem 1rem;margin-bottom:1rem}',
    'code{display:block;background:#edf4f5;padding:.75rem;user-select:all;white-space:normal}small{display:block;padding-top:.7rem}ul{padding-left:1.3rem;margin-bottom:0}li{margin:.5rem 0}',
    '</style></head><body><header><div><p><a href="../DALYCARE_atlas.html">&larr; DALY-CARE atlas</a> &nbsp; / &nbsp; ',
    if(x$synthetic_validation) "Synthetic test data" else "Internal review",'</p><h1>Metadata and evidence</h1>',
    'Collection <b>',h(x$outcomes$collection),'</b> &nbsp; Interpretation <b>',h(x$outcomes$interpretation),
    '</b> &nbsp; Website <b>',h(x$outcomes$website),'</b></div></header><main>',
    '<p class="warning"><b>Review only.</b> Keep inside the authorised environment. No training, automatic ingestion, patient linkage, feature use or external release is approved.</p>',
    if(identical(x$runner_release,"I25")) paste0('<section><h2>Limits of this collection</h2>',
      '<p>A reference definition identifies a code. Local grouping is a separate interpretation. Neither establishes that the code occurred here.</p>',
      '<p><b>Not collected in this catalogue</b> &middot; distinct people per code, full field mapping coverage, ',
      'reading and person-level quartiles and annual distributions. Missing evidence cannot be treated as zero. ',
      'Withheld results have a separate disclosure restriction.</p></section>') else '',
    '<nav aria-label="Metadata files"><a href="catalog.json">Open catalogue JSON</a><a href="schema.json">JSON Schema ',h(x$schema_version),'</a><a href="../public-manifest.json">Open hash manifest</a><a href="../DALYCARE_outputs.html">Browse data tables</a></nav>',
    '<p><b>Build origin</b> ',h(x$build_origin),' &middot; <b>Parent build</b> ',parent,
    if(x$build_origin=="screened_reconstruction") ' &middot; Reconstructed from an earlier screened export. Some metadata was rebuilt. No new collection.' else '',
    '</p>',
    '<div class="stats">',stat(length(d$sources),"listed sources"),stat(length(d$fields),"qualified fields"),
    stat(length(d$mappings),"mappings"),stat(length(a),"registry checks"),stat(length(x$tables),"output tables"),'</div>',
    '<div class="pair"><section><h2>For researchers</h2><p>Find a field by source and column. The profile counts records. The registry assessment uses its own person denominator. A date column alone cannot establish baseline or treatment order.</p>',
    '<p><b>',number(a,"evidence_scope","distribution"),'</b> grouped distributions &middot; <b>',number(a,"evidence_scope","assessed_counts_only"),
    '</b> counts only &middot; <b>',number(a,"evidence_scope","unavailable"),'</b> unavailable. Unavailable does not mean zero.</p>',example,
    '</section><section><h2>For data managers</h2><p>',resolved,' structurally resolved mappings, ',unresolved,
    ' unresolved, ',held,' withheld definition or lineage rows and ',orphan,' orphan rows. ',d$unlinked_code_rows,
    ' code-map rows are intentionally unlinked. A resolved link does not validate clinical meaning.</p>',
    '<p>Keep source, descriptor and result column together. Ask the source owner about missing definitions, units and event timing. Check disclosure with the custodian.</p>',
    '<h3>Screened CSVs across all scopes</h3><ul>',links,'</ul></section></div>',
    '<article><h2>Verify this build in RStudio</h2><p>Opening the manifest only displays hashes. From the extracted runner folder after a successful run, use these commands. For a saved site, set site to its folder instead.</p>',
    '<code>site &lt;- file.path(dalycare_atlas_result$run_dir, "site")<br>source("scripts/verify_metadata.R", encoding="UTF-8")<br>meta &lt;- verify_atlas_metadata(site)</code>',
    '<p>Stop on a mismatch. Compare the run, build and outcomes below. Keep all files from one build together.</p>',
    '<details><summary>Check origin, status and grain by table</summary><ul>',origins,'</ul></details></article>',
    '<article><h2>For the offline model team</h2><p>Read <b>governance</b> and <b>rules</b> first. Inspect <b>tables</b> for schemas, grain, status and hashes, <b>dictionary</b> for field and concept links, and <b>registry</b> for verified policies. Check <b>effective_action</b> and <b>decision_reason</b> for each assessment. Protected or unknown fields require abstention even if a count was assessed. Never infer permission from a summary status. No scripts or internet access are needed to read the JSON.</p>',
    '<p>Only in a complete internal run, check <b>verify_atlas_review(site)</b>. Keep the matching reviewer key separate from the questions and model inputs. Neither file belongs in site.zip.</p>',
    '<p>Verify this complete site with the runner before use. A rebuild gets a new build identifier and reuses the saved data. Only a fresh collection can refresh the sources.</p>',
    '<small>Run <b>',h(x$run_id),'</b> &middot; Build <b>',h(x$build_id),'</b><br>Policy ',h(x$governance$privacy_policy_version),
    ' &middot; Minimum cell count ',x$governance$minimum_cell_count,' &middot; Vocabulary ',h(atlas_meta_text(x$terminology$snapshot,"unknown")),
    '</small></article></main></body></html>')
}
