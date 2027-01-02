# The public manifest sits outside its own file inventory. Mutate its claims
# in memory using a fictional site shell and the two public reference inventories.
for(module in c("output_evidence","publication","metadata_schema","metadata_registry","metadata_export",
                "i25_resolved","i25_project"))
  source(paste0("R/",module,".R"),encoding="UTF-8")
fails <- function(expr) stopifnot(inherits(try(force(expr),silent=TRUE),"try-error"))
hash <- paste(rep("0",64),collapse="")
record <- function(path,sha=hash) list(path=path,sha256=sha,bytes=1L)
outcome <- list(collection="complete",interpretation="partial",website="complete")
term <- list(snapshot="FICT",raw_sha256=hash)
catalog <- list(build_id="fictional",run_id="fixture",build_origin="offline_rebuild",
                parent_build_id="parent",outcomes=outcome,terminology=term,
                runner_release="I25",synthetic_validation=TRUE,evidence=list(reference_use="definition_only"))
base <- c(catalog[c("build_id","run_id","build_origin","parent_build_id","outcomes","terminology")],
          list(schema_version=1L,state="partial",privacy_policy_version="synthetic",
               files=list(record("metadata/catalog.json"),record("DALYCARE_atlas.html"))))
site <- tempfile()
stopifnot(dir.create(site))
home <- file.path(site,"DALYCARE_atlas.html")
writeLines("Synthetic standalone atlas",home)
stopifnot(atlas_check_site_claims(site,base,catalog))
writeLines('<a id="i25-terminology" href="reference/index.html">Code definitions</a>',home)
fails(atlas_check_site_claims(site,base,catalog))
stopifnot(dir.create(file.path(site,"reference")))
web <- file.path(site,"reference","manifest.json")
for(edition in c("i25-resolved","i25-project")) {
  stopifnot(file.copy(file.path("config",edition,"web","manifest.json"),web,overwrite=TRUE))
  index <- jsonlite::fromJSON(web,simplifyVector=FALSE)
  manifest <- base
  manifest$display_reference <- list(pack=index$pack,inventory=atlas_public_hash(web),
      path="reference/index.html",purpose="definition_only",observation="not_collected")
  manifest$files <- c(base$files,list(record("reference/manifest.json",atlas_public_hash(web))),
      lapply(names(index$files),function(key)record(paste0("reference/",key),index$files[[key]])))
  check <- function(m=manifest,c=catalog)atlas_check_site_claims(site,m,c)
  stopifnot(check(),length(manifest$files)==134L)
  changed <- list(pack=hash,inventory=hash,path="downloads/other.csv",purpose="local_mapping",
                  observation="confirmed",extra="unrecognised")
  for(k in names(changed)) {
    bad <- manifest
    bad$display_reference[[k]] <- changed[[k]]
    fails(check(bad))
  }
  bad <- manifest
  bad$display_reference <- NULL
  fails(check(bad))
  bad <- manifest
  bad$display_reference$pack <- i25_project_pin()
  bad$display_reference$inventory <- i25_project_reader_pin()
  if(edition=="i25-resolved")fails(check(bad))
  bad <- manifest
  bad$files[[4]]$sha256 <- hash
  fails(check(bad))
  bad <- manifest
  bad$files <- bad$files[-4L]
  fails(check(bad))
  bad <- manifest
  bad$files <- c(bad$files,list(record("reference/unexpected.js")))
  fails(check(bad))
  bad <- manifest
  bad$state <- "complete"
  fails(check(bad))
  bad <- manifest
  bad$terminology$snapshot <- "stale"
  fails(check(bad))
  bad <- manifest
  bad$terminology$raw_sha256 <- "stale"
  fails(check(bad))
  cat_bad <- catalog
  cat_bad$synthetic_validation <- FALSE
  fails(check(c=cat_bad))
  cat_bad <- catalog
  cat_bad$build_origin <- "collection"
  bad <- manifest
  bad$build_origin <- "collection"
  fails(check(bad,cat_bad))
  writeLines("{}",web)
  fails(check())
}
for(path in c("reviewer/other.json","questions.json","answer-key.json","decisions-template.csv",
              "round-03/form.csv","downloads/next-build.json","other/votes.csv","review-items.csv",
              "private/.hidden","./reference/index.html","reference/../file.js","reference//index.html"))
  fails(atlas_check_public_paths(path))
fails(atlas_check_public_paths(c("reference/one.js","Reference/one.js")))
stopifnot(atlas_check_public_paths(c("downloads/query_review.csv","table-descriptors/unreviewed_1.js")))
cat("PASS public terminology, evidence scope, cross-edition substitution, review assets and hidden paths\n")

# CSV shape is independent of the file hash. Recompute the digest even for
# malformed fixtures to prove that a stale row count or header still fails.
csv <- tempfile()
check_csv <- function(s,keys,rows) {
  writeBin(charToRaw(enc2utf8(s)),csv)
  atlas_check_csv_shape(csv,keys,rows,atlas_public_hash(csv))
}
keys <- c("first","second")
multi <- paste0('\ufeff"first","second"\r\n"multiple,\r\nlines and ""quotes""",2\r\n',
                ',""\r\n"",\r\n,\r\n')
stopifnot(check_csv(multi,keys,4L),check_csv('"first","second"\n',keys,0L),
          check_csv('"first"\n""\n',"first",1L),check_csv('"NA","a,b"\n1,2\n',c("NA","a,b"),1L))
fails(atlas_check_csv_shape(csv,c("NA","a,b"),1L,hash))
fails(check_csv(multi,keys,5L))
fails(check_csv(multi,rev(keys),4L))
fails(check_csv("first,second\none\n",keys,1L))
fails(check_csv("first,second\n1,2,3\n",keys,1L))
fails(check_csv("first,second\n1,\"unfinished\n",keys,1L))
fails(check_csv("first,second\n\n",keys,1L))
fails(check_csv("",keys,0L))
cat("PASS CSV header, logical records, empty cells, UTF-8 BOM, multiline quoting and zero rows\n")

# Optionally check full delivered sites, without requiring them in a standalone runner.
for(folder in commandArgs(trailingOnly=TRUE)) {
  manifest <- atlas_validate_public_site(folder)
  catalog <- atlas_check_metadata(folder,manifest)
  stopifnot(isTRUE(catalog$synthetic_validation))
  if(!is.null(manifest$display_reference)) {
    bad <- manifest
    bad$display_reference$observation <- "confirmed"
    fails(atlas_check_metadata(folder,bad))
  }
  cat("PASS verified site",catalog$runner_release,catalog$build_id,"\n")
}
