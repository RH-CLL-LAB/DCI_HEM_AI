for(m in c("i25_terminology","i25_review_fixture","i25_codes"))
  source(paste0("R/",m,".R"))
fixture <- i25_code_fixture()
csv <- tempfile(fileext=".csv")
utils::write.csv(fixture$rows,csv,row.names=FALSE,fileEncoding="UTF-8")
rows <- i25_read_text(csv)
inv <- i25_collect_codes(rows,fixture$rule,i25_fictional_review()$ref,i25_code_release())$researcher$inventory
stopifnot(identical(inv,i25_code_pilot(i25_code_release())$researcher$inventory))
python <- Sys.which(c("python","python3"))
python <- unname(python[nzchar(python)])
if(!length(python)) stop("Python required for the SQLite comparison")
result <- system2(python[1],c("-I","tests/compare-i25-codes.py",shQuote(csv)),stdout=TRUE)
stopifnot(is.null(attr(result,"status")))
expected <- inv[c("code","records","people","record_denominator","person_denominator")]
actual <- read.csv(text=result,header=FALSE,col.names=names(expected))
stopifnot(isTRUE(all.equal(expected,actual)))
pair <- i25_code_pilot(i25_code_release())$researcher
stopifnot(pair$combined$people==300,pair$combined$records==1000,
          all(pair$coverage$distinct_denominator==2),all(pair$coverage$well_formed_records==1000),
          sum(pair$coverage$distinct_codes)==2,all(pair$coverage$distinct_codes[5:6]==1))
fixtures <- list("FICT-COUNTS"=fixture,"FICT-SECOND"=i25_code_fixture(TRUE))
selected <- c("FICT-SECOND","FICT-COUNTS")
results <- i25_code_collection(selected,fixtures,i25_code_release())
stopifnot(length(results$by_field)==2,all(selected %in% results$discovery$source),
          nrow(results$discovery)==2,all(results$discovery$status=="screened_synthetic"))
unknown <- i25_code_collection(c(selected,"FICT-MISSING"),fixtures,i25_code_release())
stopifnot(identical(unknown$discovery$status,"withheld"),length(unknown$by_field)==0L)
fixtures[[2]]$rule$complete <- FALSE
blocked <- i25_code_collection(selected,fixtures,i25_code_release())
stopifnot(identical(blocked,i25_code_collection(selected,fixtures,NULL)),
          identical(blocked,list(discovery=data.frame(status="withheld"),by_field=list())))
stopifnot(identical(i25_code_collection("FICT-SECOND",fixtures),blocked))
cat("PASS typed R, CSV and independent SQLite code inventory including overlap\n")
