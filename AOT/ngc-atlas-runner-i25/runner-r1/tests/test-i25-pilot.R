source("scripts/run_i25_pilot.R",encoding="UTF-8")
fails <- function(expr) stopifnot(inherits(try(force(expr),silent=TRUE),"try-error"))
# A stale screening flag cannot authorise a modified or partial pilot table.
local({
  old <- Sys.getenv("DALYCARE_MIN_CELL_COUNT",unset=NA_character_)
  on.exit(if(is.na(old)) Sys.unsetenv("DALYCARE_MIN_CELL_COUNT")
          else Sys.setenv(DALYCARE_MIN_CELL_COUNT=old))
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5")
  original <- i25_measurement_pilot(i25_measurement_pilot_release("joint"))$researcher
  stopifnot(nrow(i25_pilot_distributions(original)$quartiles)==6L)
  for(n in c(-1L,1L)) {
    x <- original
    x$bands$n[1] <- n
    fails(i25_pilot_distributions(x))
  }
  x <- original
  x$bands <- rbind(x$bands,x$bands[1,])
  fails(i25_pilot_distributions(x))
  x <- original
  x$estimates$median_band[1] <- "B4"
  fails(i25_pilot_distributions(x))
  x <- original
  x$estimates$nearest_rank_iqr_upper[1] <- 123.4
  fails(i25_pilot_distributions(x))
  x <- original
  x$bands <- subset(x$bands,period!="2024")
  x$estimates <- subset(x$estimates,period!="2024")
  fails(i25_pilot_distributions(x))
  display <- i25_display_revision(i25_pilot_batch())
  for(k in c("21","51","bad")) {
    Sys.setenv(DALYCARE_MIN_CELL_COUNT=k)
    fails(i25_pilot_distributions(original))
    result <- tryCatch(i25_pilot_tables(display),error=conditionMessage)
    stopifnot(identical(result,"withheld"))
  }
})
work <- tempfile();dir.create(work)
dir <- function(k) file.path(work,k)
first <- dir("first");second <- dir("second");third <- dir("third")
x <- i25_write_pilot(first)
receipt <- function(p)i25_sha(file.path(p,"receipt.json"))
verify <- function(p,x)i25_pilot_verify(file.path(p,"site"),x$manifest_sha256,x$run_id,x$build_id)
original <- verify(first,x)
stopifnot(original$schema_version=="pilot-3",
          original$measurement$quantile_method=="nearest_rank_ceiling_np",
          original$measurement$result_scope=="valid_uncensored",
          identical(original$measurement$bounds_type7,FALSE),
          original$measurement$denominator$person_median=="people_with_valid_readings",
          original$measurement$denominator$reading=="valid_readings")
for(name in c("quartiles","bands")) {
  m <- i25_read_text(file.path(first,"site",paste0(name,".csv")))
  i <- if(name=="bands") 4L else 1L
  stopifnot(identical(m$basis,rep(rep(c("person_median","reading"),each=i),3)),
    identical(m$period,rep(c("overall","2023","2024"),each=2*i)),
    identical(m$denominator_n,rep(c("100","280","60","140","60","140"),each=i)),
    identical(m$denominator,ifelse(m$basis=="reading","valid_readings","people_with_valid_readings")),
    all(m$quantile_method=="nearest_rank_ceiling_np"),all(m$result_scope=="valid_uncensored"),
    !any(names(m) %in% c("q1","median","q3","iqr","iqr_lower","iqr_upper")))
  if(name=="quartiles") stopifnot(identical(m$median_band,rep(c("B2","B3"),3)),
    identical(m$nearest_rank_iqr_upper,c("20",rep("50",5))),
    all(m$nearest_rank_iqr_lower=="0"))
}
fails(i25_pilot_verify(file.path(first,"site"),x$manifest_sha256,x$run_id,"stale"))
fails(i25_pilot_rebuild(first,dir("wrong"),strrep("0",64)))
read <- function(p,name)i25_read_text(file.path(p,"review",name))
sheet <- read(first,"review-items.csv")
decision <- read(first,"decisions.csv")
stopifnot(nrow(sheet)==10,any(sheet$relation=="local_group" & sheet$reason=="specimen_conflict"),
          sum(sheet$check=="quality sample")==5,nrow(read(first,"pending.csv"))==14)
defs <- i25_read_text(file.path(first,"site","definitions.csv"))
stopifnot(nrow(defs)==0,length(original$tables[[1]]$claims)==0,nrow(read(first,"build-history.csv"))==0)
decision$decision <- ifelse(sheet$check=="quality sample","accept","defer")
decision$reason <- "FICTIONAL_PRIVATE_REVIEW"
write <- function()i25_sheet(decision,file.path(first,"review","decisions.csv"))
write()
y <- i25_pilot_rebuild(first,second,receipt(first))
catalog <- verify(second,y)
defs <- i25_read_text(file.path(second,"site","definitions.csv"))
stopifnot(nrow(defs)==6,defs$label[defs$code=="F01234"]=="Moss signal",
  all(defs$observation=="not_collected"),length(catalog$tables[[1]]$claims)==6)
stopifnot(identical(catalog$parent_build,x$build_id),y$build_id!=x$build_id,
          !identical(catalog$mapping_revision,original$mapping_revision),
          nrow(read(second,"review-items.csv"))==3,
          !any(read(second,"review-items.csv")$decision_id %in% sheet$decision_id),
          nrow(read(second,"build-history.csv"))==6,nrow(read(second,"pending.csv"))==8)
remaining <- read(second,"decisions.csv")
remaining$decision <- "defer"
remaining$reason <- "FICTIONAL_PRIVATE_REVIEW"
i25_sheet(remaining,file.path(second,"review","decisions.csv"))
z <- i25_pilot_rebuild(second,third,receipt(second))
stopifnot(nrow(read(third,"build-history.csv"))==12,verify(third,z)$parent_build==y$build_id,
          nrow(read(third,"review-items.csv"))==0,nrow(read(third,"pending.csv"))==8)
for(file in list.files(file.path(third,"site"),full.names=TRUE))
  stopifnot(!any(grepl("FICTIONAL_PRIVATE_REVIEW|Amber series|specimen_conflict|decision_id|critique_a",
                         readLines(file,warn=FALSE))))
# A separate negative branch of this synthetic experiment. Do not edit the first site.
decision$decision[sheet$relation=="display_label"] <- "accept";write()
approved <- dir("approved")
a <- i25_pilot_rebuild(first,approved,receipt(first))
changed <- verify(approved,a)
stopifnot(changed$mapping_revision!=original$mapping_revision,
  any(i25_read_text(file.path(approved,"site","definitions.csv"))$label=="Sky signal (blue)"),
  identical(i25_sha(file.path(approved,"site","code_inventory.csv")),i25_sha(file.path(first,"site","code_inventory.csv"))))
decision$decision[which(sheet$check=="quality sample")[1]] <- "reject";write()
err <- dir("error")
e <- i25_pilot_rebuild(first,err,receipt(first))
stopifnot(verify(err,e)$tables[[1]]$rows==0,
          nrow(read(err,"affected-builds.csv"))==0,
          identical(verify(first,x),original))
cat("\n",file=file.path(third,"site","bands.csv"),append=TRUE)
fails(verify(third,z))
cat("PASS I25 pilot immutable builds, verification, sampling reuse and suspension\n")
