# Synthetic inputs only; exercise the unchanged single73 source entry and offline CLI.
source('tests/helper.R');source_test_runtime();source('tests/registry-v2-fixture.R')
root<-normalizePath('.',winslash='/')
compact_test <- identical(Sys.getenv("DALYCARE_COMPACT_VALIDATION"),"TRUE")
capture_dir <- file.path(root,Sys.getenv('DALYCARE_SYNTHETIC_WORK','.artifact-temp/E1-single73-synthetic'))
if(compact_test) {
  stopifnot(!file.exists(capture_dir),
    grepl("^\\.artifact-temp/[a-zA-Z0-9_-]+$",Sys.getenv("DALYCARE_SYNTHETIC_WORK")))
}
work <- if(compact_test) tempfile("i25-fixture-") else capture_dir
dir.create(work,recursive=TRUE,showWarnings=FALSE)
registry_v2_test_setup(root)
people<-1:20
damyda<-data.frame(patientid=people,Reg_Haemoglobin=rep(c(1,11,21,31),each=5),Reg_Creatinin_mikmoll=seq(60,79),Reg_Hoejde=rep(c(160,170,180,190),each=5),Reg_Vaegt=rep(c(60,70,80,90),each=5),Reg_Knogleforandringer=c(rep('1',4),rep('0',16)),event_date=rep(c('2024-01-01','2025-01-01'),each=10),Region=rep(c('Capital','Zealand'),each=10))
lyfo<-data.frame(patientid=people,Beh_ErDerForetagetKemo=rep(c('Y','N'),each=10),Beh_Kemoterapiregime1='CHOP',Reg_Stadium=NA_character_,IPI='SYNTHETIC_UNRECOGNISED',event_date=rep(c('2024-01-01','2025-01-01'),each=10),Region=rep(c('Capital','Zealand'),each=10))
lyfo<-rbind(lyfo,transform(lyfo,Beh_Kemoterapiregime1='bendamustin'))
cll<-data.frame(unreviewed_subject=people,Reg_BinetStadium='A',Reg_Leukocyttal=seq(20,39))
# All names below are reviewed controlled vocabulary; synthetic observations only.
vital_names<-c('Puls','SpO2','BT systolisk','BT diastolisk','Resp','Resp frekvens','Saturation','Temp','Ilt l/min','EWS total','V\u00e6gt','H\u00f8jde')
vital_n<-20L*length(vital_names)
vitals<-data.frame(subject=seq_len(vital_n+1L),displayname=c(rep(vital_names,each=20),'SYNTHETIC_PRIVATE_DESCRIPTOR'),meas_value=as.character(seq_len(vital_n+1L)),meas_value_clean=as.character(seq_len(vital_n+1L)),numericvalue=seq_len(vital_n+1L),recorded_time=c(rep(c('2024-01-01T12:00:00Z','2025-01-01T12:00:00Z'),each=vital_n/2),'invalid'),Region=c(rep(c('Capital','Zealand'),each=vital_n/2),'SYNTHETIC_PRIVATE_REGION'))
patient<-data.frame(patientid=people,bmi=seq(20,39),height_in_cm=seq(160,179),weight_in_kg=seq(60,79),unreviewed_measurement=seq(1,20))
labs<-data.frame(patientid=people,analysiscode=rep(c('NPU04998','NPU01370'),each=10),value=seq(1,20),samplingdate=rep(c('2024-01-01','2025-01-01'),each=10))
inputs<-list(RKKP_DaMyDa=damyda,RKKP_LYFO=lyfo,RKKP_CLL=cll,SP_VitaleVaerdier=vitals,SP_PatientInfo=patient,SP_Laboratorieproever=labs)
full_map <- identical(Sys.getenv('DALYCARE_TEST_MAP_73'),'TRUE')
histology <- c('Reg_WHOHistologikode1','Reg_WHOHistologikode2','Rec_WHOHistologikode')
if (!full_map) for (field in histology) inputs$RKKP_LYFO[[field]] <- NA_character_
if (full_map) {
  # Only reuse table and domain labels. Never use live connection or query settings.
  plan <- read.delim(file.path(root,'config/source-map.dalycare73.tsv'),stringsAsFactors=FALSE)
  stopifnot(nrow(plan)==73L,!anyDuplicated(plan$table_name),all(grepl('^[A-Za-z0-9_]+$',plan$table_name)))
  inputs$SP_AlleProvesvar <- inputs$SP_Laboratorieproever
  for(n in plan$table_name) if(is.null(inputs[[n]])) {
    inputs[[n]] <- data.frame(synthetic_sequence=seq_len(20L),synthetic_flag=rep(0:1,10L))
  }
  inputs <- inputs[plan$table_name]
}
for(name in names(inputs))write.csv(inputs[[name]],file.path(work,paste0(name,'.csv')),row.names=FALSE,na='')
keys<-data.frame(table_name=c('RKKP_DaMyDa','RKKP_LYFO','SP_VitaleVaerdier','SP_PatientInfo','SP_Laboratorieproever'),person_key=c('patientid','patientid','subject','patientid','patientid'),reviewed=TRUE);write.csv(keys,file.path(work,'keys.csv'),row.names=FALSE)
map<-data.frame(table_name=names(inputs),source_type='file',source=file.path(work,paste0(names(inputs),'.csv')),priority=seq_along(inputs),profile_mode='full',domain=if(full_map)plan$domain else c('RKKP','RKKP','RKKP','SP','SP','SP'),subdomain=if(full_map)plan$subdomain else c('DaMyDa','LYFO','CLL','Vitals','Patient information','Laboratory'),atlas_role='synthetic_validation')
stopifnot(all(map$source_type=='file'),all(file.exists(map$source)))
write.table(map,file.path(work,'sources.tsv'),sep='\t',quote=FALSE,row.names=FALSE)
Sys.setenv(DALYCARE_SYNTHETIC_VALIDATION='TRUE',DALYCARE_REGISTRY_PERSON_KEYS_FILE=file.path(work,'keys.csv'),DALYCARE_ATLAS_SOURCE_MAP=file.path(work,'sources.tsv'),DALYCARE_ATLAS_OUTPUT_ROOT=file.path(work,'runs'),DALYCARE_ATLAS_MODE='report')
Sys.unsetenv('DALYCARE_ATLAS_SOURCE_ONLY')
# Permit only this invocation and these freshly constructed fictional files.
sha <- function(p)digest::digest(file=p,algo="sha256")
path <- file.path(work,"sources.tsv")
fixture <- list(path=path,digest=sha(path),files=setNames(
  vapply(map$source,sha,character(1),USE.NAMES=FALSE),map$table_name))
old_fixture <- options(dalycare.i25.generated_fixture=fixture)
timing<-system.time(tryCatch(
  sys.source(file.path(root,'RUN_DALYCARE_ATLAS_73_SOURCE.R'),envir=new.env(parent=.GlobalEnv)),
  finally=options(old_fixture)))
if(isTRUE(dalycare_atlas_failed))stop('Synthetic single73 fixture did not publish')
run<-dalycare_atlas_result$run_dir
collection_build_id <- NULL
check_workspace <- function(phase) {
  path <- file.path(run,'site')
  entry <- jsonlite::fromJSON(sub(';\\s*$', '', sub('^.*? = ', '', readLines(file.path(path,'DALYCARE_entry.js'),encoding='UTF-8'))))
  manifest <- jsonlite::fromJSON(file.path(path,'public-manifest.json'))
  directory <- jsonlite::fromJSON(sub(';\\s*$', '',sub('^.*? = ', '',readLines(file.path(path,'DALYCARE_directory.js'),encoding='UTF-8'))))
  stopifnot(isTRUE(directory$synthetic_validation),setequal(directory$sources$table_name,map$table_name),
            all(directory$sources$load_status=='ok'),identical(entry$outcomes$collection,'complete'))
  stopifnot(isTRUE(entry$synthetic_validation),identical(entry$build_id,manifest$build_id),
            identical(entry$outcomes,manifest$outcomes))
  resources <- c('atlas-entry.js','atlas-workspace.js','atlas-workspace.css','atlas-evidence.js',
                 'atlas-topic.js','atlas-reader.js','atlas-shell.js','atlas-shell.css','atlas-topic.css')
  source(file.path(root,"scripts/verify_metadata.R"),local=TRUE)
  metadata <- verify_atlas_metadata(path,root)
  stopifnot(identical(metadata$runner_release,'I25'), identical(metadata$schema_version,'2.1.0'),
            identical(metadata$evidence$person_medians,'not_collected'),
            is.null(metadata$evaluation),isTRUE(verify_atlas_review(path,root)),
            identical(entry$build_origin,metadata$build_origin),
            identical(entry$parent_build_id,metadata$parent_build_id))
  if(phase=='collection') {
    stopifnot(entry$build_origin=='collection',is.null(entry$parent_build_id))
    collection_build_id <<- metadata$build_id
  } else stopifnot(entry$build_origin=='offline_rebuild',identical(entry$parent_build_id,collection_build_id))
  guide <- paste(readLines(file.path(path,'metadata/index.html'),encoding='UTF-8'),collapse='')
  stopifnot(all(vapply(c('Open hash manifest','verify_atlas_metadata(site)','effective_action',
                         metadata$build_origin,'Parent build'),grepl,logical(1),x=guide,fixed=TRUE)))
  if (!full_map) {
    codes <- Filter(function(m) identical(m$source_name,'RKKP_LYFO') && m$raw_column %in% histology,
                    metadata$dictionary$mappings)
    stopifnot(length(codes)==3L, setequal(vapply(codes, function(m) m$raw_column, character(1)),histology),
              all(vapply(codes,function(m) identical(m$clinical_concept_id,'lymphoma_subtype_code'),logical(1))))
  }
  stopifnot(isTRUE(metadata$synthetic_validation),identical(metadata$build_id,entry$build_id),
    identical(metadata$run_id,entry$run_id),!metadata$governance$training_allowed,
    length(metadata$registry$policies)==1L, length(metadata$registry$assessments)==217L,
    sum(vapply(metadata$dictionary$mappings,function(m)!is.null(m$raw_descriptor),logical(1)))==36L,
    all(vapply(metadata$dictionary$mappings,function(m)m$state=="resolved",logical(1))),
    sum(vapply(metadata$registry$assessments,function(a)a$evidence_scope=="assessed_counts_only",logical(1)))==2L)
  archive <- file.path(run,'site.zip')
  stopifnot(file.exists(archive),all(resources %in% manifest$files$path),
            all(resources %in% unzip(archive,list=TRUE)$Name),
            !any(grepl('reviewer/|questions.json|answer-key.json',unzip(archive,list=TRUE)$Name)))
  for(name in resources)stopifnot(identical(unname(tools::md5sum(file.path(path,name))),
                                    unname(tools::md5sum(file.path(root,'inst/templates',name)))))
  stopifnot(any(grepl('atlas-workspace.js',readLines(file.path(path,'DALYCARE_atlas.html'),encoding='UTF-8'),fixed=TRUE)))
  if(phase=='collection') {
    stopifnot(file.copy(archive,file.path(work,'collected-site.zip'),overwrite=TRUE))
    # Tamper only with a disposable copy of the validated fictional site.
    scratch <- tempfile()
    dir.create(scratch)
    unzip(archive,exdir=scratch)
    forged <- file.path(scratch,'downloads','column_profiles.csv')
    stopifnot(file.exists(forged))
    cat("changed",file=forged,append=TRUE)
    stopifnot(inherits(try(verify_atlas_metadata(scratch,root),silent=TRUE),'try-error'))
    message('Rejected deliberately changed synthetic CSV')
  }
  message('Checked synthetic workspace after ',phase,' · ',manifest$state)
}
check_workspace('collection')
registry<-read_public_table(file.path(run,'site'),'registry_field_summaries')
stopifnot(any(vapply(registry,function(r)identical(r$summary_status,'published')&&identical(r$summary_kind,'numeric'),logical(1)))||any(vapply(registry,function(r)!is.null(r$approximate_mean),logical(1))))
stopifnot(any(vapply(registry,function(r)identical(r$summary_status,'published')&&nzchar(r$category_counts_json %||% ''),logical(1))))
vital_semantics<-read_public_table(file.path(run,'site'),'semantic_dictionary')
current_vitals<-Filter(function(r)identical(r$source_name,'SP_VitaleVaerdier')&&identical(r$evidence_file,'current panel: vital_descriptors')&&nzchar(r$raw_descriptor %||% ''),vital_semantics)
stopifnot(setequal(vapply(current_vitals,function(r)r$raw_descriptor,character(1)),vital_names),length(current_vitals)==length(vital_names)*3L)
before<-read_public_table(file.path(run,'site'),'column_profiles')
rebuild<-system.time({status<-system2(file.path(R.home('bin'),if(.Platform$OS.type=='windows')'Rscript.exe' else 'Rscript'),shQuote(c(file.path(root,'scripts/rebuild_atlas_from_outputs.R'),run,root)),stdout=file.path(work,'offline-rebuild.log'),stderr=file.path(work,'offline-rebuild.log'));stopifnot(status==0L)})
stopifnot(identical(before,read_public_table(file.path(run,'site'),'column_profiles')))
check_workspace('offline rebuild')
if(compact_test) {
  # Discard intermediate synthetic data in the R session temp directory.
  # Retain the two complete offline archives under distinct, new names.
  stopifnot(!file.exists(capture_dir),dir.create(capture_dir,recursive=TRUE))
  subdir <- file.path(capture_dir,"runs",basename(run))
  stopifnot(dir.create(subdir,recursive=TRUE))
  for(pair in list(c(file.path(work,"collected-site.zip"),capture_dir),
                   c(file.path(run,"site.zip"),subdir))) {
    to <- file.path(pair[2],basename(pair[1]))
    stopifnot(file.copy(pair[1],to,overwrite=FALSE),
      identical(atlas_public_hash(pair[1]),atlas_public_hash(to)))
  }
}
writeLines(c(paste('run',normalizePath(run,winslash='/')),paste('single73_seconds',timing[['elapsed']]),paste('offline_seconds',rebuild[['elapsed']]),'Fixture limits: database query-failed and live NGC behavior are covered separately; these file-backed synthetic sources do not fabricate query failure.'),file.path(work,'result.txt'))
cat('PASS actual single73 synthetic producer and unchanged offline rebuild: ',run,'\n')
