# Metadata-only rehearsal for integrating the verified pack with I25 field rules.
# Neither discovery nor binding opens a data source. No values are selected here.
i25_plan_reference_fields <- function(schemas, selected, day, rules=NULL, rules_pin=NULL,
                                      pack_pin=NULL, root=".") {
  found <- i25_discover_fields(schemas,selected)
  finish <- function(fields,state) {
    fields$reference_status <- state
    fields$collection_authorised <- FALSE
    fields$observation <- "not_collected"
    fields
  }
  if(is.null(rules)) return(finish(found,"unbound"))
  pack <- if(identical(pack_pin,i25_reference_digest())) {
    i25_open_definitions(root)
  } else if(exists("i25_project_pin",mode="function") && identical(pack_pin,i25_project_pin())) {
    i25_open_project(root)
  } else {
    i25_require(exists("i25_resolved_pin",mode="function") && identical(pack_pin,i25_resolved_pin()),
                "Expected an independently pinned reference pack")
    i25_open_resolved(root)
  }
  contract <- i25_field_rules(rules,rules_pin)
  fields <- i25_bind_fields(schemas,selected,contract,day)
  valid <- rules[rules$source %in% selected & rules$start<=day & rules$end>=day,,drop=FALSE]
  states <- rep("unbound",nrow(fields))
  for(i in which(fields$status=="bound_requires_collection_approval")) {
    matches <- which(valid$source==fields$source[i] & valid$field==fields$field[i])
    states[i] <- "ambiguous_role"
    if(length(matches)!=1L) next
    r <- valid[matches,]
    states[i] <- "unsupported_system"
    if(!r$system %in% names(pack$manifest$editions)) next
    states[i] <- "wrong_edition"
    if(!identical(r$edition,pack$manifest$editions[[r$system]])) next
    required_role <- switch(r$system,"IFCC-NPU"="laboratory","DK-PATO"="pathology")
    states[i] <- "incompatible_role"
    if(!identical(required_role,r$role)) next
    states[i] <- if(r$system=="IFCC-NPU") "current_definition_only" else "requires_event_date"
  }
  finish(fields,states)
}
