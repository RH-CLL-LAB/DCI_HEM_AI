# Rscript build.R LOCAL_CONFIG_DIRECTORY NEW_OUTPUT_DIRECTORY
# For RStudio: source("build.R"); build_atlas(config_directory, new_output_directory)
# atlas.json specifies version=1, title, source_map, minimum_cell_count and fields
# (an object mapping each source name to its list of approved field names).
# The tab-separated map needs table_name, source_type, source, priority, profile_mode.
# File sources resolve relative to the configuration; database sources use schema
# and table from the map and a locally supplied DBI connection (or standard PG
# environment settings). Only aggregate record availability is written.
.atlas_engine <- local({
  origins <- unlist(lapply(sys.frames(), function(f) if (!is.null(f$ofile)) f$ofile))
  flag <- grep("^--file=", commandArgs(FALSE), value=TRUE)
  script <- if (length(origins)) tail(origins, 1) else sub("^--file=", "", flag[1])
  dirname(normalizePath(script, winslash="/", mustWork=TRUE))
})
for (.module in c("io", "source_map", "database", "registry_groups", "paths", "package", "transport", "reader_guides")) {
  source(file.path(.atlas_engine, "R", paste0(.module, ".R")), local=TRUE, encoding="UTF-8")
}

build_atlas <- function(config_directory, output_directory, connection=NULL, registry_review=NULL) {
  fail <- function(message) stop(message, call.=FALSE)
  if (!file.exists(file.path(config_directory, "atlas.json"))) {
    fail("Missing local configuration: supply a directory containing atlas.json")
  }
  config <- jsonlite::fromJSON(file.path(config_directory, "atlas.json"), simplifyVector=FALSE)
  if (!is.null(registry_review) && is.null(config$registry))
    fail("A private missing-value review requires an explicit registry configuration")
  scalar_text <- function(v) is.character(v) && length(v)==1L && !is.na(v) && nzchar(v)
  k <- config$minimum_cell_count
  if (!identical(config$version, 1L) || !scalar_text(config$title) || !scalar_text(config$source_map) ||
      !is.list(config$fields) || !length(config$fields) || anyDuplicated(names(config$fields)) ||
      !is.numeric(k) || length(k)!=1L || !is.finite(k) || k < 5 || k!=floor(k)) {
    fail("Invalid local configuration: check version, source map, fields, title and minimum cell count")
  }
  map <- read_source_map(atlas_confined_path(config_directory, config$source_map), config_directory)
  if (anyDuplicated(map$table_name) || !setequal(map$table_name, names(config$fields))) {
    fail("Source map and approved field directory disagree")
  }
  if (file.exists(output_directory)) fail("Select a new output directory")
  parent <- dirname(output_directory)
  dir.create(parent, recursive=TRUE, showWarnings=FALSE)
  stage <- tempfile("atlas-build-", tmpdir=parent)
  if (!dir.create(stage)) fail("Cannot stage the website")
  on.exit(if (dir.exists(stage)) unlink(stage, recursive=TRUE), add=TRUE)
  site <- file.path(stage, "site")
  dir.create(site)
  if (any(map$source_type=="dataset") && is.null(connection)) {
    connection <- DBI::dbConnect(RPostgres::Postgres())
    on.exit(DBI::dbDisconnect(connection), add=TRUE)
  }
  collect <- function(i) {
    row <- map[i, , drop=FALSE]
    fields <- unlist(config$fields[[row$table_name]], use.names=FALSE)
    if (!is.character(fields) || !length(fields) || anyNA(fields) ||
        any(!nzchar(fields)) || anyDuplicated(fields)) fail("Invalid approved fields")
    if (row$source_type=="file") {
      input <- atlas_confined_path(config_directory, row$source)
      size <- file.info(input)$size
      if (is.na(size) || size > 67108864) fail("Missing or oversized local file source")
      data <- read_delimited_file(input)
      if (anyDuplicated(names(data)) || !all(fields %in% names(data))) fail("Schema differs from approved fields")
      n <- nrow(data)
      missing <- vapply(data[fields], function(x) sum(is.na(x) | trimws(as.character(x))==""), numeric(1))
      types <- vapply(data[fields], class_scalar, character(1))
    } else {
      if (!all(c("schema", "table") %in% names(row)) || !scalar_text(row$schema) ||
          !scalar_text(row$table)) fail("Database sources need an exact schema and table")
      connections <- list(default=connection)
      schema <- dbi_table_schema(connections, "default", row$schema, row$table)
      if (!all(fields %in% schema$column_name)) fail("Database schema differs from approved fields")
      ref <- dbi_table_ref(connection, row$schema, row$table)
      n <- dbi_table_row_count(connections, "default", row$schema, row$table, in_snapshot=TRUE)
      types <- schema$data_type[match(fields, schema$column_name)]
      missing <- vapply(fields, function(field) {
        counts <- dbi_column_counts(connection, ref, DBI::dbQuoteIdentifier(connection, field), FALSE, in_snapshot=TRUE)
        if (n==0) 0 else as.numeric(counts$n_missing[[1]])
      }, numeric(1))
    }
    available <- n-missing
    valid <- is.finite(missing) & missing>=0 & available>=0 & n>=k &
      (missing==0 | missing>=k) & (available==0 | available>=k)
    data.frame(source=row$table_name, column_name=fields, storage_type=unname(types),
               available=ifelse(valid, available, NA_real_), missing=ifelse(valid, missing, NA_real_),
               status=ifelse(valid, "released", "withheld_or_unavailable"), stringsAsFactors=FALSE)
  }
  references <- NULL
  if(!is.null(config$guide_directory)) {
    if(!scalar_text(config$guide_directory))fail("Invalid guide directory")
    references <- atlas_confined_path(config_directory,config$guide_directory)
    if(!dir.exists(references))fail("Guide directory is missing")
    for(module in c("relationship_adapter","relationship_evidence","configured_pairs"))
      source(file.path(.atlas_engine,"R",paste0(module,".R")),local=environment(),encoding="UTF-8")
    private_run <- tempfile("relationship-run-")
    if(!dir.create(private_run)||!dir.create(file.path(private_run,"logs")))fail("Cannot stage relationship evidence")
    on.exit(unlink(private_run,recursive=TRUE),add=TRUE)
    receipt_id <- basename(private_run)
  }
  if(!is.null(config$registry))
    for(module in c("registry_contract","registry_producer","registry_privacy","configured_registry"))
      source(file.path(.atlas_engine,"R",paste0(module,".R")),local=environment(),encoding="UTF-8")
  collect_all <- function() {
    records <- do.call(rbind, lapply(seq_len(nrow(map)), collect))
    registry <- if(!is.null(config$registry))
      atlas_collect_configured_registry(config_directory,config$registry,map,connection,k,config$fields,registry_review)
    if(!is.null(references))
      atlas_collect_configured_pairs(.atlas_engine,references,private_run,receipt_id,map,connection,k,in_snapshot=TRUE)
    list(records=records,registry=registry)
  }
  published_data <- if (any(map$source_type=="dataset")) {
    DBI::dbWithTransaction(connection, {
      DBI::dbExecute(connection,"SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
      if("db_name" %in% names(map)) {
        declared <- map$db_name[map$source_type=="dataset"]
        actual <- DBI::dbGetQuery(connection,"SELECT current_database() AS database_name")$database_name
        if(length(actual)!=1L || is.na(actual) || any(!is.na(declared) & nzchar(declared) & declared!=actual))
          fail("Source map database identity differs from the open connection")
      }
      collect_all()
    })
  } else collect_all()
  records <- published_data$records
  registry_assets <- character()
  registry_link <- ""
  if(!is.null(published_data$registry)) {
    published_data$registry <- atlas_order_registry_outcomes(published_data$registry)
    utils::write.csv(published_data$registry,file.path(site,"registry.csv"),row.names=FALSE,na="",fileEncoding="UTF-8")
    registry_assets <- "registry.csv"
    registry_link <- "<p><a href='registry.csv'>Download screened registry outcomes</a></p>"
  }
  utils::write.csv(records, file.path(site,"fields.csv"), row.names=FALSE, na="", fileEncoding="UTF-8")
  escape <- function(x) {
    x <- gsub("&", "&amp;", x, fixed=TRUE)
    x <- gsub("<", "&lt;", x, fixed=TRUE)
    gsub(">", "&gt;", x, fixed=TRUE)
  }
  write_asset <- function(relative, text) {
    writeBin(charToRaw(enc2utf8(text)), file.path(site, relative))
  }
  for (asset in c("shard-reader.js","field-search.js","field-view.js","field-reader.js","shell.css")) {
    if (!file.copy(file.path(.atlas_engine,"web",asset), file.path(site,asset)))
      fail("Cannot stage the offline reader")
  }
  dir.create(file.path(site, "table-descriptors"))
  dir.create(file.path(site, "output-shards"))
  public_guides <- list()
  if(!is.null(references)) {
    dir.create(file.path(site,"downloads"))
    capture <- function(name,key,data) public_guides[[name]] <<- list(key=key,data=data)
    atlas_write_reader_guides(site,.atlas_engine,NULL,write_asset,private_run,receipt_id,k,references,capture)
  }
  runtime <- c("build.R","R/package.R","R/transport.R","R/reader_guides.R","web/shard-reader.js",
               "web/field-search.js","web/field-view.js","web/field-reader.js","web/shell.css",
               if(!is.null(references))c("web/guide.js","web/guide-host.js","OPERATING.txt"))
  runtime_hashes <- unname(vapply(file.path(.atlas_engine,runtime),atlas_public_hash,character(1)))
  build_id <- digest::digest(list(config$title,k,records,published_data$registry,public_guides,runtime_hashes),algo="sha256")
  columns <- lapply(names(records), function(key) list(key=key, label=key,
    type=if(key %in% c("available","missing")) "number" else "string"))
  table <- list(id="fields",title="Field metadata",status="available",columns=columns)
  rows <- unname(lapply(seq_len(nrow(records)), function(i)
    lapply(records[i,,drop=FALSE], function(value) if(is.na(value)) NULL else value)))
  published <- atlas_write_table_shards(table,rows,write_asset,build_id,"window.ATLAS_OUTPUTS",
                                        locator=function(row)list(row$source,row$column_name))
  if(published$table$represented_row_count!=nrow(records))fail("Incomplete field metadata publication")
  directory <- list(schema_version=2L,build_id=build_id,minimum_cell_count=k,tables=list(
    list(id=table$id,title=table$title,status=table$status,descriptor="table-descriptors/fields.js")))
  write_asset("directory.js",paste0("window.ATLAS_DIRECTORY = ",atlas_bundle_json(directory),";\n"))
  guide_assets <- character()
  guide_menu <- ""
  if(!is.null(references)) {
    for(name in names(public_guides))
      atlas_emit_reader_reference(name,public_guides[[name]]$key,public_guides[[name]]$data,build_id,write_asset)
    for(asset in c("guide.js","guide-host.js")) {
      if(!file.copy(file.path(.atlas_engine,"web",asset),file.path(site,asset)))fail("Cannot stage the guide renderer")
    }
    if(!file.copy(file.path(.atlas_engine,"OPERATING.txt"),file.path(site,"OPERATING.txt")))fail("Cannot stage operating instructions")
    guides <- public_guides[["reader-guides"]]$data
    audiences <- intersect(c("clinician","researcher"),names(guides))
    walkthroughs <- vapply(audiences,function(audience)
      paste0("<li><a href='guides.html#quickstart/quickstart-recipes?audience=",audience,"'>",
             escape(guides[[audience]]$title),"</a></li>"),character(1))
    guide_menu <- paste0("<nav aria-label='Reference guides'><ul>",paste(walkthroughs,collapse=""),
      "<li><a href='guides.html#quickstart/quickstart-resources'>Resource relationships</a></li>",
      "<li><a href='guides.html#quickstart/quickstart-definitions'>Field definitions</a></li>",
      "<li><a href='guides.html#quickstart/quickstart-recipes'>Study walkthroughs</a></li></ul></nav>")
    write_asset("guides.html",paste0("<!doctype html><html lang='en'><meta charset='utf-8'>",
      "<meta name='viewport' content='width=device-width, initial-scale=1'><title>",escape(config$title)," guides</title>",
      "<link rel='icon' href='data:,'><style>body{font:1rem/1.5 system-ui;max-width:65rem;margin:auto;padding:2rem}",
      ".topic-links{display:flex;flex-wrap:wrap;gap:1rem}dt{font-weight:bold}dd{margin:0 0 .75rem}</style>",
      "<main><a href='index.html'>Field directory</a><h1 id='route-title'></h1><div id='task-content'></div>",
      "<div id='route-content'></div></main><script src='directory.js'></script><script src='reader-guides.js'></script>",
      "<script src='reader-resources.js'></script><script src='reader-review.js'></script>",
      "<script src='field-search.js'></script><script src='guide.js'></script><script src='guide-host.js'></script></html>"))
    guide_assets <- c("guides.html","guide.js","guide-host.js","OPERATING.txt","reader-guides.js","reader-resources.js",
      "reader-review.js",list.files(site,pattern="^reader-review-[0-9]+[.]js$"),paste0("downloads/",
      c("resource-guide.csv","resource-pairs.csv","unassigned-sources.csv","registry-definition-review.csv","registry-definition-sources.csv")))
  }
  html <- paste0("<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>",
       "<title>",escape(config$title),"</title><link rel='icon' href='data:,'><link rel='stylesheet' href='shell.css'>",
       "<style>body{max-width:65rem;margin:auto;padding:1rem}.field-table{overflow-x:auto}",
       "table{border-collapse:collapse}td,th{text-align:left;padding:.4rem 1rem;border-bottom:1px solid #ccc}</style>",
       "<main><h1>",escape(config$title),"</h1><p><a id='back' hidden>Back to selected item</a></p>",
       "<section id='selected-field' aria-labelledby='selected-heading' hidden><h2 id='selected-heading'>Field availability</h2>",
       "<p><code id='selected-identity'></code></p><p id='selected-status' role='status'></p></section>",
       "<details class='shell-tools' id='topic-tools' open><summary>Guides and downloads</summary>",guide_menu,
       "<p><a href='fields.csv'>Download field metadata</a></p>",registry_link,"</details>",
       "<button type='button' id='load'>Browse fields</button><p id='status' role='status'></p>",
       "<section id='results' hidden><details class='shell-tools' id='field-search-tools' open><summary>Browse field metadata</summary>",
       "<label>Filter this page <input id='field-filter' type='search'></label><div class='field-table'>",
       "<table><thead><tr><th>Source</th><th>Field</th><th>Storage type</th><th>Available records</th>",
       "<th>Missing records</th></tr></thead><tbody id='fields'></tbody></table></div>",
       "<button type='button' id='previous'>Previous page</button> <button type='button' id='next'>Next page</button>",
       "</details></section></main><script src='directory.js'></script><script src='shard-reader.js'></script>",
       "<script src='field-search.js'></script><script src='field-view.js'></script><script src='field-reader.js'></script></html>")
  write_asset("index.html",html)
  assets <- c("index.html","fields.csv","directory.js","shard-reader.js","field-search.js","field-view.js","field-reader.js","shell.css",
              "table-descriptors/fields.js",vapply(published$table$shards,function(s)s$src,character(1)),guide_assets,registry_assets)
  entries <- lapply(assets, function(name) {
    path <- file.path(site,name)
    list(path=name, bytes=unname(file.info(path)$size), sha256=atlas_public_hash(path))
  })
  manifest <- list(schema_version=1L,build_id=build_id,files=entries)
  writeLines(atlas_bundle_json(manifest),file.path(site,"public-manifest.json"),useBytes=TRUE)
  atlas_package_site(site)
  if (file.exists(output_directory) || !file.rename(stage,output_directory)) fail("Could not promote the staged build")
  invisible(file.path(output_directory,"site.zip"))
}

if (sys.nframe()==0L) {
  args <- commandArgs(trailingOnly=TRUE)
  if (length(args)!=2L) stop("Usage: Rscript build.R LOCAL_CONFIG_DIRECTORY NEW_OUTPUT_DIRECTORY", call.=FALSE)
  build_atlas(args[1],args[2])
}
