"""Compare every public field in R and in all browser partitions with the pinned export."""
import argparse
import csv
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from build_reader import PIN, READER, bucket
from compile_reference import OUT, RUN, LAB, HEADER, need, read_json, read_csv, sha


def run(rscript):
    meta=read_json(OUT/"manifest.json")
    need(sha(OUT/"manifest.json")==PIN and sha(OUT/"definitions.csv")==meta["csv_sha256"],"Wrong pack")
    index=read_json(READER/"manifest.json")
    need(index["pack"]==PIN and index["max_exact"]<=524288,"Wrong site or route budget")
    files={p.relative_to(READER).as_posix() for p in READER.rglob("*") if p.is_file()}
    need(files==set(index["files"])|{"manifest.json"},"Unexpected reader assets")
    browser={}
    for rel,digest in index["files"].items():
        p=READER/rel
        need(not p.is_symlink() and sha(p)==digest,"Changed offline asset")
        if not rel.startswith("data/"):
            continue
        tag=p.stem
        s=p.read_text(encoding="utf-8")
        prefix='receive("'+tag+'",'
        need(s.startswith(prefix) and s.endswith(");"),"Bad partition wrapper")
        for record in json.loads(s[len(prefix):-2]):
            need(tag[1:]==str(bucket(record[1])),"Misrouted reference key")
            key=(tag[0],record[0])
            need(key not in browser,"Duplicate browser row")
            browser[key]=record
    with tempfile.TemporaryDirectory(prefix="i25-rt-") as tmp:
        path=Path(tmp)/"rt.csv"
        command='''source("R/i25_terminology.R",encoding="UTF-8")
source("R/i25_reference_pack.R",encoding="UTF-8")
r <- i25_open_definitions()
d <- i25_read_text("config/i25-reference/definitions.csv")
one <- function(s){
  z <- d[d$system==s,]
  q <- r$lookup(s,r$manifest$editions[[s]],z$code,if(s=="DK-PATO")z$start else NULL)
  stopifnot(all(q$state==ifelse(z$disposition=="display","defined","held")))
  fields <- c("system","edition","code","label","full","axis","unit","context","reason")
  z[fields] <- q[fields]
  z
}
x <- rbind(one("IFCC-NPU"),one("DK-PATO"))
write.csv(x,commandArgs(TRUE)[1],row.names=FALSE,fileEncoding="UTF-8",na="")
'''
        job=Path(tmp)/"roundtrip.R"
        job.write_text(command,encoding="utf-8")
        subprocess.run([rscript,"--vanilla",str(job),str(path)],cwd=RUN,check=True)
        total=0
        for expected,actual in zip(read_csv(OUT/"definitions.csv"),read_csv(path),strict=True):
            need(expected==actual,"R encoding or lookup mismatch")
            key=("n" if expected["system"]==LAB else "p",expected["source_row"])
            need(browser.pop(key)==[expected[f] for f in HEADER[2:]],"Browser definition mismatch")
            total+=1
        need(total==meta["rows"] and not browser,"Incomplete reader coverage")
    print("R and reader exact field parity verified for",total,"reference rows")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--rscript",default="Rscript")
    run(ap.parse_args().rscript)
