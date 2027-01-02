source("R/i25_terminology.R",encoding="UTF-8")
source("R/i25_field_rules.R",encoding="UTF-8")
fails <- function(x)stopifnot(inherits(try(force(x),silent=TRUE),"try-error"))
s <- c("candidate_code","classification","batchid","batch_name_id","snomed_code","valid_atc",
       "NPUCode","npukode","labCode","analysisCodeDate","npu_dato","date_of_code","ATCCode",
       "ICD10Code","drugCodeName","ATC_Snomed_Code","procedure_code","sksKode","snomedtekst")
x <- i25_discover_fields(list(A=s),"A")
stopifnot(identical(x,i25_discover_fields(list(A=rev(s)),"A")),
          all(x$status=="unassessed"),
          all(c("candidate_code","classification","snomed_code","valid_atc","ICD10Code","sksKode") %in% x$field),
          !any(c("batchid","batch_name_id","analysisCodeDate","date_of_code","npu_dato","drugCodeName") %in% x$field),
          all(x$role[match(c("NPUCode","npukode","labCode"),x$field)]=="laboratory"),
          x$role[match("ATC_Snomed_Code",x$field)]=="candidate",
          x$role[match("ATCCode",x$field)]=="medication")
fails(i25_discover_fields(list("code"),"A"))
fails(i25_discover_fields(list(A=matrix("code")),"A"))
fails(i25_discover_fields(list(A=c("code"," ")),"A"))
r <- data.frame(source="A",field="labCode",role="laboratory",system="FICT-LAB",edition="E1",
                start="2024-01-01",end="2024-12-31",authority="Fictional only",review="approved")
contract <- i25_field_rules(r,i25_hash(r))
fails(i25_bind_fields(list(A=s),"A",contract,NA_character_))
names(contract)[1] <- "rules_old"
fails(i25_bind_fields(list(A=s),"A",contract,"2024-01-01"))
r$system <- " SDS "
fails(i25_field_rules(r,i25_hash(r)))
cat("PASS conservative code-name discovery and exact field contracts\n")
