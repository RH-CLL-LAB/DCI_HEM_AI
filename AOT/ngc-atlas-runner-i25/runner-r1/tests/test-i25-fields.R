source("R/i25_terminology.R");source("R/i25_field_rules.R")
fails <- function(expr) stopifnot(inherits(try(force(expr),silent=TRUE),"try-error"))
rules <- data.frame(source=c("F-SDS","F-SDS","F-DK","F-CT","F-PROC","F-DRUG"),
  field=c("diag","supp","morph","concept","procedure","product"),
  role=c("primary_diagnosis","supplementary_diagnosis","pathology","pathology","procedure","medication"),
  system=c("F-ICD-DK","F-ICD-DK","F-LOCAL-PATH","F-SNOMED-CT","F-SKS","F-ATC"),
  edition=c("D1","D1","P1","CT1","S1","A1"),start="2024-01-01",end="2024-12-31",
  authority=c("F-ICD","F-ICD","F-LOCAL","F-CT","F-PROC","F-DRUG"),review="approved")
make <- function(r) i25_field_rules(r,i25_hash(r))
contract <- make(rules)
ref <- i25_reference(unique(data.frame(system=rules$system,edition=rules$edition,code="007",
  start=rules$start,end=rules$end,label=paste("Definition",rules$system),
  specimen="",authority=rules$authority,status="active")))
lookup <- function(i,role=rules$role[i],code="007",assertion="confirmed",date="2024-06-01")
  i25_scoped_definition(contract,ref,ref$revision,rules$source[i],rules$field[i],role,code,date,assertion)
stopifnot(lookup(1)$state=="defined",lookup(1,assertion="refuted")$state=="refuted",
  lookup(2)$role=="supplementary_diagnosis",!lookup(2)$case_evidence,
  lookup(2,"primary_diagnosis")$state=="no_binding",lookup(3)$label!=lookup(4)$label,
  lookup(4,code="7")$state=="unverified_definition",lookup(5)$label!=lookup(6)$label,
  lookup(4,date="2025-01-01")$state=="no_binding")
bad <- rules;bad$system[1] <- "SDS";fails(make(bad))
bad$system[1] <- "SNOMED";fails(make(bad))
fails(make(rbind(rules,rules[1,])))
schemas <- split(rules$field,rules$source)
scan <- i25_bind_fields(schemas,names(schemas),contract,"2024-06-01")
stopifnot(nrow(scan)==6,all(scan$status=="bound_requires_collection_approval"))
cat("PASS qualified field, assertion, edition, local pathology and role gates\n")
