source("R/i25_terminology.R",encoding="UTF-8")
source("R/i25_field_rules.R",encoding="UTF-8")
source("R/i25_reference_pack.R",encoding="UTF-8")
source("R/i25_resolved.R",encoding="UTF-8")
source("R/i25_project.R",encoding="UTF-8")
source("R/i25_reference_bindings.R",encoding="UTF-8")
schemas <- list("FICT-A"=c("npu_code","snomed_code","npu_missing","free_text","other",
                            "unmarked","wrong","double","medication_code"),
                "FICT-B"="npu_code")
selected <- c("FICT-A","FICT-C")
day <- "2027-01-02"
found <- i25_plan_reference_fields(schemas,selected,day)
stopifnot(all(found$reference_status=="unbound"),all(!found$collection_authorised),
          "FICT-C" %in% found$source,!"FICT-B" %in% found$source)
r <- data.frame(source="FICT-A",field=c("npu_code","snomed_code","other","wrong","double",
    "double","unmarked","absent","medication_code"), role=c("laboratory","pathology","procedure",
    "pathology","laboratory","pathology","pathology","laboratory","medication"),
    system=c("IFCC-NPU","DK-PATO","DK-PATO","DK-PATO","IFCC-NPU","DK-PATO","DK-PATO",
             "IFCC-NPU","FICT-MED"),edition="patoSnoMed-2027-01",start="2027-01-01",
    end="2027-01-31",authority="Fictional test only",review="approved",stringsAsFactors=FALSE)
r$edition[r$system=="IFCC-NPU"] <- "ifcc-retrieved-2027-01-02"
r$edition[r$field=="wrong"] <- "other"
plan <- function(pin=i25_hash(r),pack=i25_reference_digest())
  i25_plan_reference_fields(schemas,selected,day,r,pin,pack)
p <- plan()
stopifnot(identical(p,plan(pack=i25_resolved_pin())))
stopifnot(identical(p,plan(pack=i25_project_pin())))
get_state <- function(key) p$reference_status[p$field==key]
stopifnot(all(!p$collection_authorised),all(p$observation=="not_collected"),
          identical(get_state("npu_code"),"current_definition_only"),
          identical(get_state("snomed_code"),"requires_event_date"),
          identical(get_state("unmarked"),"requires_event_date"),
          identical(get_state("absent"),"unbound"),
          identical(get_state("other"),"incompatible_role"),
          identical(get_state("medication_code"),"unsupported_system"),
          identical(get_state("wrong"),"wrong_edition"),
          identical(get_state("double"),rep("ambiguous_role",2)),
          inherits(try(plan("unapproved"),silent=TRUE),"try-error"),
          inherits(try(plan(pack="unapproved"),silent=TRUE),"try-error"))
cat("PASS metadata-only reference readiness, source scope, exact edition and no collection\n")
