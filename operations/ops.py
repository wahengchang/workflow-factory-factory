"""Local, single-writer feedback inbox. Python 3.9+. No commands run in downstream repos."""
import argparse, datetime, hashlib, json, os, re, sys, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / ".local"
REG = HOME / "registry.json"
BOX = HOME / "inbox.json"
PHASES = "interview spec agree framework factory workflow trial accept production".split()
TAGS = "correction friction workaround success request confirmation".split()
NEXT = {"observed":["hold","local","domain","proposed"],
        "hold":["observed","local","domain","proposed"],
        "proposed":["hold","reproduced"],"reproduced":["hold","tested"],
        "tested":["hold","released"],"released":["verified","hold"],
        "local":["observed"],"domain":["observed"],"verified":["observed"]}

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def ident(s):
    require(isinstance(s,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",s),"Invalid ID")
    return s

def clock():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def save(path, data):
    require(not path.is_symlink(),"Local symlink refused")
    t = path.with_name(".temp-"+uuid.uuid4().hex)
    t.write_text(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf8")
    os.replace(t,path)

def read(path, fallback=None):
    require(not path.is_symlink(),"Symlink refused")
    if fallback is not None and not path.exists():
        return fallback
    return json.loads(path.read_text(encoding="utf8"))

def below(root,*names):
    p=root
    for x in names:
        p=p/x
        require(not p.is_symlink(),"Symlink refused")
    require(p.resolve().is_relative_to(root),"Outside registered scope")
    return p

def get_root(config):
    p=Path(config["root"])
    require(p.is_absolute() and p.resolve()==p and p.is_dir(),"Project unavailable or path changed")
    ident(p.name)
    require(p.parent.name=="work" and read(below(p,"state.json"))["project"]==p.name,
            "Expected work/<project> and matching state.json")
    return p

def rows(p):
    if not p.exists():
        return
    with p.open(encoding="utf8") as f:
        for i,line in enumerate(f,1):
            if not line.strip():
                continue
            v=json.loads(line)
            require(isinstance(v,dict),"Expected JSON object")
            yield i,v

def collect(alias,config):
    p=get_root(config)
    # Only categorical fields cross this boundary. No approver text, prompts, scores or paths.
    for i,e in rows(below(p,"events.jsonl")):
        if e.get("action") in ("advance","reopen"):
            stage=e["stage"]
            require(stage in PHASES,"Unknown stage")
            kind="reopen" if e["action"]=="reopen" else "advance"
            yield ("event-"+str(i),kind,stage)
    folder=below(p,"learning","notes")
    if not folder.exists():
        return
    require(folder.is_dir(),"Expected learning/notes directory")
    for path in sorted(folder.iterdir()):
        if not path.name.endswith(".json"):
            continue
        ref=ident(path.stem)
        data=read(below(folder,path.name))
        require(data["kind"] in TAGS and data["stage"] in PHASES and data["ref"]==ref,
                "Invalid observation")
        require(re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+",data["version"]),"Bad version")
        dt=datetime.datetime.fromisoformat(data["at"])
        require(dt.tzinfo is not None,"Missing timezone")
        yield ("note-"+ref,data["kind"],data["stage"],ident(data["key"]),data["version"],dt.astimezone(datetime.timezone.utc).isoformat())

def add(box,alias,version,ref,kind,stage,topic=None,reported=None,recorded=None):
    def key(*a):
        return hashlib.sha256(json.dumps(a).encode()).hexdigest()[:16]
    # A registered alias is permanent. Re-scans do not re-label old observations after upgrades.
    uid=key(alias,ref,kind,stage)
    old=box["events"].get(uid)
    if old:
        return 0
    box["events"][uid]=dict(project=alias,observed_version=reported or version,source=ref,
                            kind=kind,stage=stage,recorded=recorded,first_seen=clock())
    if kind in TAGS:
        fid="F-"+key(topic,stage)
        item=box["findings"].setdefault(fid,dict(kind=kind,topic=topic,stage=stage,status="observed",
                                                   evidence=[],history=[]))
        item["evidence"].append(uid)
        if kind not in ("confirmation","success") and item["status"] in ("verified","released","tested","local","domain"):
            item["history"].append(dict(at=clock(),to="observed",reason="new-evidence"))
            item["status"]="observed"
    return 1

def summary(box):
    results=[]
    for fid,f in sorted(box["findings"].items()):
        ev=[box["events"][u] for u in f["evidence"]]
        results.append(dict(id=fid,key=f["topic"],kinds=sorted({e["kind"] for e in ev}),stage=f["stage"],status=f["status"],
                            projects=sorted({e["project"] for e in ev}),observations=len(ev)))
    return results

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sp=ap.add_subparsers(dest="cmd",required=True)
    p=sp.add_parser("register")
    p.add_argument("alias",type=ident)
    p.add_argument("path",type=Path)
    p.add_argument("version")
    p=sp.add_parser("disable")
    p.add_argument("alias",type=ident)
    sp.add_parser("scan")
    sp.add_parser("list")
    p=sp.add_parser("show")
    p.add_argument("id",type=ident)
    p=sp.add_parser("move")
    p.add_argument("id",type=ident)
    p.add_argument("target",choices=NEXT)
    p.add_argument("proof",type=ident,help="Local evidence file stem, without .md")
    args=ap.parse_args()
    os.umask(0o077)
    require(not HOME.is_symlink(),"Refuse linked .local")
    HOME.mkdir(exist_ok=True)
    reg=read(REG,{})
    box=read(BOX,{"events":{},"findings":{}})
    if args.cmd=="register":
        require(re.fullmatch(r"\d+\.\d+\.\d+|unknown",args.version),"Use x.y.z or unknown")
        cfg=dict(root=str(args.path.resolve()),version=args.version,enabled=True)
        get_root(cfg)
        for name,entry in reg.items():
            require((name==args.alias)==(cfg["root"]==entry["root"]),"Cannot reuse alias or root")
        reg[args.alias]=cfg
        save(REG,reg)
        return dict(registered=args.alias,version=args.version)
    if args.cmd=="disable":
        reg[args.alias]["enabled"]=False
        save(REG,reg)
        return dict(disabled=args.alias)
    if args.cmd=="list":
        return summary(box)
    if args.cmd=="scan":
        count=0
        errors={}
        for name,cfg in reg.items():
            if not cfg["enabled"]:
                continue
            try:
                events=list(collect(name,cfg))
                for event in events:
                    count+=add(box,name,cfg["version"],*event)
            except (OSError,ValueError,KeyError,TypeError) as e:
                errors[name]=type(e).__name__
        save(BOX,box)
        report=dict(new=count,errors=errors,findings=summary(box))
        if errors:
            print(json.dumps(report,ensure_ascii=False))
            sys.exit(2)
        return report
    f=box["findings"][args.id]
    if args.cmd=="show":
        return dict(finding=f,observations=[box["events"][u] for u in f["evidence"]])
    require(args.target in NEXT[f["status"]],"State transition denied")
    if args.target=="verified":
        last=f["history"][-1]
        evidence=[box["events"][u] for u in f["evidence"][last["seen"]:]]
        require(any(e["kind"]=="confirmation" and e["recorded"]>last["at"] and e["observed_version"]==last["release"] for e in evidence),
                "Need a new matching-version confirmation after release")
    proof=below(HOME,"proof",args.proof+".md")
    require(proof.is_file() and proof.read_text(encoding="utf8").strip(),"Missing proof .local/proof/<id>.md")
    release=(ROOT/"VERSION").read_text().strip() if args.target=="released" else None
    if release is not None:
        require(re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+",release)
                and release==(ROOT/"factory-factory/VERSION").read_text().strip(),"Invalid or mismatched release version")
    f["history"].append(dict(at=clock(),to=args.target,proof=args.proof,seen=len(f["evidence"]),release=release,
                              digest=hashlib.sha256(proof.read_bytes()).hexdigest()))
    f["status"]=args.target
    save(BOX,box)
    return dict(id=args.id,status=args.target)

if __name__=="__main__":
    try:
        from fcntl import flock,LOCK_EX,LOCK_NB
        with Path(__file__).open() as lock:
            flock(lock,LOCK_EX|LOCK_NB)
            print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,OSError,TypeError,ImportError) as exc:
        print("STOP",type(exc).__name__,str(exc)[:160],file=sys.stderr)
        sys.exit(1)
