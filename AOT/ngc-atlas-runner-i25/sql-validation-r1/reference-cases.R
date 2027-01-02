# Run only through validate-reference.mjs. The verified R API emits one
# deterministic digest and count per public-reference probe set, never labels.
options(warn=2, warnPartialMatchDollar=TRUE)
root <- "../runner-r1"
for(module in c("i25_terminology","i25_reference_pack","i25_resolved","i25_project"))
  source(file.path(root,"R",paste0(module,".R")),encoding="UTF-8")
api <- i25_open_project(root)
file <- file.path(root,"config","i25-project","definitions.csv")
stopifnot(i25_project_pin()=="55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae",
          i25_sha(file)==api$manifest$csv_sha256,
          api$manifest$csv_sha256=="069f80721588a79ccf25e32f2207527de85687f39fd30be4fd273aa8345d4703")
d <- i25_read_text(file)
stopifnot(i25_sha(file)==api$manifest$csv_sha256)
lab <- "IFCC-NPU"
path <- "DK-PATO"
lookup <- function(system,code,day=NULL)
  api$lookup(system,api$manifest$editions[[system]],code,day)
fields <- c("system","edition","code","state","reason","source_row","start","end","label","full",
            "axis","unit","context","warning","observation","local_mapping","notice")
emit <- function(name,probe,x,state=NULL) {
  stopifnot(identical(names(x),fields),nrow(x)==length(probe),!anyDuplicated(probe),
            !anyNA(x),all(x$observation=="not_collected"),all(x$local_mapping=="unapproved"))
  if(!is.null(state)) stopifnot(all(x$state==state))
  probe <- as.integer(probe)
  snapshot <- data.frame(probe,x,check.names=FALSE)
  stopifnot(all(vapply(snapshot,function(col)!any(grepl("[\t\r\n]",col)),logical(1))))
  canonical <- do.call(paste,c(unname(as.list(snapshot)),list(sep="\t")))
  raw <- charToRaw(enc2utf8(paste(canonical[order(probe)],collapse="\n")))
  sum <- digest::digest(raw,algo="sha256",serialize=FALSE)
  cat(name,"\t",length(probe),"\t",sum,"\n",sep="")
}

n <- d[d$system==lab,]
p <- d[d$system==path,]
emit("npu",n$source_row,lookup(lab,n$code),"defined")
emit("npu_dated",n$source_row,lookup(lab,n$code,"2024-01-01"),"snapshot_only")
emit("first",p$source_row,lookup(path,p$code,p$start),"defined")
emit("last",p$source_row,lookup(path,p$code,p$end),"defined")
by_id <- p[order(as.integer(p$source_row)),]
by_id <- by_id[!duplicated(by_id$code),]
emit("missing_day",by_id$source_row,lookup(path,by_id$code),"date_required")
sorted <- p[order(p$code,p$start,method="radix"),]
before <- head(sorted,-1L)
after <- tail(sorted,-1L)
lo <- as.Date(before$end)+1
hi <- as.Date(after$start)-1
g <- before$code==after$code & lo<=hi
stopifnot(sum(g)==18L)
emit("gap_first",before$source_row[g],lookup(path,before$code[g],format(lo[g])),"outside_interval")
emit("gap_last",before$source_row[g],lookup(path,before$code[g],format(hi[g])),"outside_interval")
extra_n <- c("NPU3300","NPU03300","NPU6031","NPU06031","NPU3856","NPU03856",
             "NPU63013","npu03899","NPU03899 "," NPU03899","FE14K0","NPU000000")
extra_p <- c("FE14K0","FE13M0","NPU03899","fe14k0","FE14K0 "," FE13M0","F01051","F01051","M48820")
days <- c(rep("2027-01-01",6),"1939-12-31","2500-01-02","1980-12-18")
checks <- rbind(lookup(lab,extra_n),lookup(path,extra_p,days))
stopifnot(all(checks$state==c(rep("defined",6),"retired_in_labterm",rep("unresolved",5),
                             "defined","defined",rep("unresolved",4),rep("outside_interval",3))))
emit("exact",seq_len(nrow(checks)),checks)

# Unsupported request contracts throw in R. The SQL counterpart must mark
# each row invalid without returning a definition.
reject <- function(...) stopifnot(inherits(try(api$lookup(...),silent=TRUE),"try-error"))
reject(lab,"wrong","NPU03899")
reject(path,"wrong","FE14K0","2027-01-01")
reject("SNOMED-CT",api$manifest$editions[[path]],"FE14K0","2027-01-01")
reject("SDS",api$manifest$editions[[path]],"FE13M0","2027-01-01")
reject(lab,api$manifest$editions[[lab]],"")
reject(path,api$manifest$editions[[path]],"FE14K0","2026-02-29")
cat("invalid\t6\trejected\n")
