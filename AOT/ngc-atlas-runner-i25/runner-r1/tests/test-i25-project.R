for(module in c("i25_terminology","i25_reference_pack","i25_resolved","i25_project"))
  source(paste0("R/",module,".R"),encoding="UTF-8")
stop_error <- function(e)stopifnot(inherits(try(force(e),silent=TRUE),"try-error"))
release <- i25_open_project()
lookup <- function(s,code,day=NULL)
  release$lookup(s,release$manifest$editions[[s]],code,day)
pat <- function(code,day=NULL)lookup("DK-PATO",code,day)
before <- i25_read_text("config/i25-resolved/definitions.csv")
d <- i25_read_text("config/i25-project/definitions.csv")
one <- before$system=="DK-PATO" & before$code=="FE14K0"
stopifnot(sum(one)==1L,identical(d[!one,],before[!one,]),identical(d[1:6],before[1:6]),
          before$disposition[one]=="hold",all(d$disposition=="display"),nrow(d)==46359L)
compare <- function(x,y){
  for(k in c("code","label","full","axis","unit","context","notice","reason","source_row"))
    stopifnot(identical(x[[k]],y[[k]]))
  stopifnot(all(x$state=="defined" & x$local_mapping=="unapproved" & x$observation=="not_collected"))
}
n <- d[d$system=="IFCC-NPU",]
p <- d[d$system=="DK-PATO",]
compare(lookup("IFCC-NPU",n$code),n)
compare(pat(p$code,p$start),p)
compare(pat(p$code,p$end),p)
pair <- pat(c("FE14K0","FE13M0"),"2027-01-01")
stopifnot(identical(pair$label,c("CSF1R mutation ikke p\u00e5vist","CEBPA mutation ikke p\u00e5vist")),
          pair$full[1]=="",nzchar(pair$notice[1]),pair$warning[1]=="project_confirmed_short_text",
          pair$full[2]==pair$label[2],!nzchar(pat("FE14K0")$label),
          !nzchar(lookup("IFCC-NPU","FE14K0")$label),
          all(!nzchar(pat(c("fe14k0","FE14K0 ","FE14K0","FE14K0"),
                          c("2027-01-01","2027-01-01","1939-12-31","2500-01-02"))$label)))
stop_error(release$lookup("SNOMED-CT","patoSnoMed-2027-01","FE14K0"))
stop_error(i25_stage_project(".",tempdir(),i25_project_pin(),FALSE,"offline_rebuild"))
stop_error(i25_stage_project(".",tempdir(),i25_project_pin(),TRUE,"collection"))
stop_error(i25_stage_project(".",tempdir(),i25_resolved_pin(),TRUE,"offline_rebuild"))
cat("PASS project reference, all rows and boundaries, one scoped correction, no change to approvals\n")
