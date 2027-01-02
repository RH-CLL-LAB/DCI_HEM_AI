source("R/i25_terminology.R",encoding="UTF-8")
source("R/i25_reference_pack.R",encoding="UTF-8")
expect_error <- function(expr) stopifnot(inherits(try(force(expr),silent=TRUE),"try-error"))
pack <- i25_open_definitions()
ed <- pack$manifest$editions
lab <- function(code,day=NULL) pack$lookup("IFCC-NPU",ed[["IFCC-NPU"]],code,day)
path <- function(code,day=NULL) pack$lookup("DK-PATO",ed[["DK-PATO"]],code,day)
d <- i25_read_text("config/i25-reference/definitions.csv")
# Run all identifiers and every pathology period boundary through the public API.
n <- d[d$system=="IFCC-NPU",]
p <- d[d$system=="DK-PATO",]
check <- function(x,expected) {
  stopifnot(identical(x$code,expected$code), identical(x$label,expected$label),
            identical(x$full,expected$full), identical(x$unit,expected$unit),
            identical(x$reason,expected$reason),all(x$observation=="not_collected"),
            all((x$state=="defined")== (expected$disposition=="display")),
            all(x$local_mapping=="unapproved"))
}
actual <- lab(n$code)
check(actual,n)
check(path(p$code,p$start),p)
check(path(p$code,p$end),p)
stopifnot(sum(actual$warning=="context_required")==902L,
          sum(actual$warning=="literal_short_identifier")==3L,
          sum(actual$state=="held")==30L,sum(p$disposition=="hold")==679L,
          sum(n$start=="")==384L, length(unique(p$code))==18651L,
          all(path(unique(p$code))$state=="date_required"))
sorted <- p[order(p$code,p$start,method="radix"),]
a <- head(sorted,-1L); b <- tail(sorted,-1L)
gap <- as.Date(a$end)+1
g <- a$code==b$code & gap<as.Date(b$start)
stopifnot(sum(g)==18,all(path(a$code[g],format(gap[g]))$state=="outside_interval"))
# Public examples checked with LabTerm and the SDS short-name guide.
stopifnot(identical(lab(c("NPU03899","NPU19763"))$unit,c("pmol/L","\u00b5g/L")),
          all(lab(c("NPU63013","NPU26944"))$state==c("retired_in_labterm","held")),
          lab("NPU26944")$reason=="definition_changed",
          !nzchar(lab("NPU63013")$label),lab("NPU03899","2027-01-02")$state=="snapshot_only",
          length(unique(lab(c("NPU3300","NPU03300"))$source_row))==2L,
          all(lab(c("npu03899"," NPU03899","NPU03899 ","DNK00000","F01051"))$state=="unresolved"),
          path("FE14K0","2027-01-01")$state=="held",
          path("F01051","1939-12-31")$state=="outside_interval",
          path("F01051","2500-01-02")$state=="outside_interval")
expect_error(pack$lookup("SNOMED-CT",ed[["DK-PATO"]],"F01051"))
expect_error(pack$lookup("IFCC-NPU","wrong","NPU03899"))
expect_error(path("F01051","2026-02-29"))
expect_error(lab(3899))
expect_error(path(c("F01051","F01051"),c("2020-01-01","2020-01-01","2020-01-01")))
tmp <- tempfile()
to <- file.path(tmp,"config","i25-reference")
dir.create(to,recursive=TRUE)
files <- file.path("config/i25-reference",c("manifest.json","definitions.csv"))
stopifnot(all(file.copy(files,to)))
cat("\n",file=file.path(to,"definitions.csv"),append=TRUE)
expect_error(i25_open_definitions(tmp))
cat(" ",file=file.path(to,"manifest.json"),append=TRUE)
expect_error(i25_open_definitions(tmp))
cat("All IFCC identifiers and both endpoints of every pathology interval verified.\n")
