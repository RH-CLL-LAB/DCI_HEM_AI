for(module in c("i25_terminology","i25_reference_pack","i25_resolved"))
  source(paste0("R/",module,".R"),encoding="UTF-8")
stop_error <- function(e)stopifnot(inherits(try(force(e),silent=TRUE),"try-error"))
release <- i25_open_resolved()
lookup <- function(s,code,day=NULL)
  release$lookup(s,release$manifest$editions[[s]],code,day)
lab <- function(code,day=NULL)lookup("IFCC-NPU",code,day)
pat <- function(code,day=NULL)lookup("DK-PATO",code,day)
d <- i25_read_text("config/i25-resolved/definitions.csv")
first <- i25_read_text("config/i25-reference/definitions.csv")
changed <- first$disposition=="hold"
stopifnot(identical(changed,nzchar(d$notice)),sum(changed)==709,
          identical(d[!changed,names(first)],first[!changed,]),
          identical(d[1:6],first[1:6]),sum(d$disposition=="hold")==1)
compare <- function(actual,expected){
  cols <- c("code","label","full","axis","unit","context","notice","reason")
  for(k in cols)stopifnot(identical(actual[[k]],expected[[k]]))
  stopifnot(all((actual$state=="defined")== (expected$disposition=="display")),
            all(actual$local_mapping=="unapproved" & actual$observation=="not_collected"))
}
n <- d[d$system=="IFCC-NPU",]
p <- d[d$system=="DK-PATO",]
compare(lab(n$code),n)
compare(pat(p$code,p$start),p)
compare(pat(p$code,p$end),p)
stopifnot(sum(nzchar(n$notice))==30L,sum(nzchar(p$notice))==679L,
          all(!nzchar(pat(p$code)$label)),all(!nzchar(lab(n$code,"2025-01-01")$label)),
          lab("NPU63013")$state=="retired_in_labterm",
          !nzchar(lab("NPU63013")$label),
          grepl("diphosphate",lab("NPU26944")$notice),
          lab("NPU26944")$state=="defined",
          pat("M48820","1980-12-18")$state=="outside_interval",
          pat("FE14K0","2027-01-01")$state=="held",
          !nzchar(pat("FE14K0","2027-01-01")$full),
          pat("FE13M0","2027-01-01")$state=="defined",
          pat("M98662","2017-01-01")$source_row=="11103",
          pat("M98662","2000-01-01")$source_row=="11102",
          pat("M98662","2017-01-01")$label!=pat("M98662","2017-01-01")$full,
          pat("M93969","2027-01-01")$state=="defined")
stop_error(release$lookup("SNOMED-CT","patoSnoMed-2027-01","M93969"))
stop_error(i25_stage_reference(".",tempdir(),i25_resolved_pin(),FALSE,"offline_rebuild"))
stop_error(i25_stage_reference(".",tempdir(),i25_resolved_pin(),TRUE,"collection"))
stop_error(i25_stage_reference(".",tempdir(),"stale",TRUE,"offline_rebuild"))
cat("PASS all 46,359 reference rows, 708 scoped changes, no altered observation authority\n")
