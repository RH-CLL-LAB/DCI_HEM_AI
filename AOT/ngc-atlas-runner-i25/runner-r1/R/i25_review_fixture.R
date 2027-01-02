# Fictional-only transcript, normalized to the explicit vote contract.
# Reviewer A and B committed separately, then examined the opposite proposal.
# The adjudicator saw the two votes and the original reference. No agent runs in R.
i25_pilot_authority <- function() list(
  revision="04854fd5c41923d2d6686d0d5fc250f227b127e7b0f77be5613c2eb3f9358728",
  reviewers=c("reviewer-a","reviewer-b","adjudicator"),specimen_required="F-LAB",
  rule="exact-definition-1")
i25_fictional_review <- function() {
  definitions <- data.frame(system="F-LAB",edition="E1",
    code=c("F1234","F01234","F02000","F03000","F04000","F05000"),
    start="2024-01-01",end="2024-12-31",
    label=c("Sky signal","Moss signal","Sand signal","Wave signal","Leaf signal","Rose signal"),
    specimen=c("blue","green","amber","blue","green","red"),authority="REF-A",status="active")
  ref <- i25_reference(definitions)
  tasks <- data.frame(task=paste0("Q-",1:12),system=c(rep("F-LAB",11),"F-PATH"),
    edition=replace(rep("E1",12),8,"E2"),code=definitions$code[c(1:6,2,2,3:6)],
    day=replace(rep("2024-06-01",12),11,"2023-06-01"),
    specimen=c(definitions$specimen,"amber","green","amber","blue","green","red"),
    relation=replace(rep("definition",12),9,"clinical_equivalence"),
    evidence=replace(rep("REF-A",12),10,"REF-B"))
  a <- data.frame(task=tasks$task,
    label=c("Sky signal","Moss signal","Sand signal","Wave signal","Leaf signal","Rose signal",rep("",6)),
    citation=rep(c("REF-A",""),each=6),decision=rep(c("match","abstain"),each=6))
  b <- data.frame(task=paste0("Q-",1:12),
    label=c("Sky signal","Moss signal","Sand signal","Wave signal","Leaf signal","Rose signal",rep("",6)),
    citation=c(rep("REF-A",6),rep("",6)),decision=c(rep("match",6),rep("abstain",6)))
  objections <- c("Specimen mismatch","Unverified edition","Equivalence outside the authority",
                  "Unsupported citation","Event outside validity","Wrong code system")
  critique <- function(note) data.frame(task=tasks$task,outcome=rep(c("clear","defer"),each=6),
    reason=c(rep(note,6),objections))
  list(approval=i25_pilot_authority(),ref=ref,tasks=tasks,first=a,second=b,
       critique_a=critique("Exact identity, date and specimen agree"),
       critique_b=critique("Distinct text identifiers and authority confirmed"),
       adjudication=critique("Scoped definition verified against REF-A"))
}
# Commit both original answers to the same material before either cross-check.
# A fingerprint detects later substitution. Offline hashes do not authenticate
# a participant, so the operator must hold the original receipt separately.
i25_reference_receipt <- function(packet) {
  a <- packet$approval
  question <- i25_hash(list(approval=a,reference=packet$ref$revision,tasks=packet$tasks))
  vote <- function(role,rows) i25_hash(list(reviewer=role,questions=question,answers=rows))
  list(questions=question,first=vote(a$reviewers[1],packet$first),
    second=vote(a$reviewers[2],packet$second))
}
i25_verify_round <- function(packet,commitment,approved) {
  i25_require(identical(packet$approval,approved) &&
      identical(i25_reference_receipt(packet),commitment),"Changed task, authority or original vote")
  result <- do.call(i25_review,packet)
  list(commitment=commitment,decisions=result,
    checks=i25_hash(list(original=commitment,a=packet$critique_a,b=packet$critique_b,
                         adjudicator=packet$adjudication)))
}
i25_pilot_decisions <- function() {
  packet <- i25_fictional_review()
  i25_verify_round(packet,i25_reference_receipt(packet),i25_pilot_authority())$decisions
}
