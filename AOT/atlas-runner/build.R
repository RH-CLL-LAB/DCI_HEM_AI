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
for (.module in c("io", "source_map", "database", "paths", "package", "transport")) {
  source(file.path(.atlas_engine, "R", paste0(.module, ".R")), local=TRUE, encoding="UTF-8")
}

build_atlas <- function(config_directory, output_directory, connection=NULL) {
  fail <- function(message) stop(message, call.=FALSE)
  if (!file.exists(file.path(config_directory, "atlas.json"))) {
    fail("Missing local configuration: supply a directory containing atlas.json")
  }
  config <- jsonlite::fromJSON(file.path(config_directory, "atlas.json"), simplifyVector=FALSE)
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
      n <- dbi_table_row_count(connections, "default", row$schema, row$table)
      types <- schema$data_type[match(fields, schema$column_name)]
      missing <- vapply(fields, function(field) {
        counts <- dbi_column_counts(connection, ref, DBI::dbQuoteIdentifier(connection, field), FALSE)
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
  collect_all <- function() do.call(rbind, lapply(seq_len(nrow(map)), collect))
  records <- if (any(map$source_type=="dataset")) {
    DBI::dbWithTransaction(connection, {
      DBI::dbExecute(connection,"SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
      collect_all()
    })
  } else collect_all()
  utils::write.csv(records, file.path(site,"fields.csv"), row.names=FALSE, na="", fileEncoding="UTF-8")
  escape <- function(x) {
    x <- gsub("&", "&amp;", x, fixed=TRUE)
    x <- gsub("<", "&lt;", x, fixed=TRUE)
    gsub(">", "&gt;", x, fixed=TRUE)
  }
  write_asset <- function(relative, text) {
    writeBin(charToRaw(enc2utf8(text)), file.path(site, relative))
  }
  for (asset in c("shard-reader.js","field-reader.js")) {
    if (!file.copy(file.path(.atlas_engine,"web",asset), file.path(site,asset)))
      fail("Cannot stage the offline reader")
  }
  dir.create(file.path(site, "table-descriptors"))
  dir.create(file.path(site, "output-shards"))
  build_id <- digest::digest(list(config,records), algo="sha256")
  columns <- lapply(names(records), function(key) list(key=key, label=key,
    type=if(key %in% c("available","missing")) "number" else "string"))
  table <- list(id="fields",title="Field metadata",status="available",columns=columns)
  rows <- unname(lapply(seq_len(nrow(records)), function(i)
    lapply(records[i,,drop=FALSE], function(value) if(is.na(value)) NULL else value)))
  published <- atlas_write_table_shards(table,rows,write_asset,build_id,"window.ATLAS_OUTPUTS")
  if(published$table$represented_row_count!=nrow(records))fail("Incomplete field metadata publication")
  directory <- list(schema_version=2L,build_id=build_id,minimum_cell_count=k,tables=list(
    list(id=table$id,title=table$title,status=table$status,descriptor="table-descriptors/fields.js")))
  write_asset("directory.js",paste0("window.ATLAS_DIRECTORY = ",atlas_bundle_json(directory),";\n"))
  html <- paste0("<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>",
       "<title>",escape(config$title),"</title><link rel='icon' href='data:,'><style>body{font:1rem/1.5 system-ui;max-width:65rem;margin:auto;padding:2rem}",
       "table{border-collapse:collapse}td,th{text-align:left;padding:.4rem 1rem;border-bottom:1px solid #ccc}</style>",
       "<main><h1>",escape(config$title),"</h1><p><a href='fields.csv'>Download field metadata</a></p>",
       "<button type='button' id='load'>Browse fields</button><p id='status' role='status'></p>",
       "<section id='results' hidden><label>Filter this page <input id='field-filter' type='search'></label>",
       "<table><thead><tr><th>Source</th><th>Field</th><th>Storage type</th><th>Available records</th>",
       "<th>Missing records</th></tr></thead><tbody id='fields'></tbody></table>",
       "<button type='button' id='previous'>Previous page</button> <button type='button' id='next'>Next page</button>",
       "</section></main><script src='directory.js'></script><script src='shard-reader.js'></script>",
       "<script src='field-reader.js'></script></html>")
  write_asset("index.html",html)
  assets <- c("index.html","fields.csv","directory.js","shard-reader.js","field-reader.js",
              "table-descriptors/fields.js", vapply(published$table$shards,function(s)s$src,character(1)))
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
