"""Exercise maintenance while the downstream projects are still at interview."""
import json, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

SOURCE=Path(__file__).resolve().parents[1]
def call(script,*args,bad=False):
    proc=subprocess.run([sys.executable,"-B",str(script),*map(str,args)],capture_output=True,text=True)
    if bad!=(proc.returncode!=0) or "Traceback" in proc.stderr:
        raise AssertionError((args,proc.returncode,proc.stderr,proc.stdout))
    return proc.stdout
def ops(*args):
    return json.loads(call(op,*args))
def entry(k,ref,kind="correction"):
    script=k/"factory.py"
    draft=Path(call(script,"note","demo",ref).strip())
    call(script,"record","demo",ref,bad=True)
    data=json.loads(draft.read_text())
    data.update(key="audience-already-specified",kind=kind,observed="PRIVATE_CONTENT_8371",
                decision="訪談先讀背景",result="未再重問",scope="L2",next_test="換一份已寫受眾的背景")
    draft.write_text(json.dumps(data,ensure_ascii=False))
    call(script,"record","demo",ref)
    call(script,"record","demo",ref,bad=True)
def move(state,bad=False):
    proof=work/".local/proof"/(state+".md")
    proof.parent.mkdir(exist_ok=True)
    proof.write_text("synthetic test "+state)
    call(op,"move",fid,state,state,bad=bad)
def tree(p):
    return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob("*") if x.is_file()}

with tempfile.TemporaryDirectory(prefix="建置回饋 ") as tmp:
    root=Path(tmp)
    work=root/"S"
    for d in ["factory-factory","operations"]:
        shutil.copytree(SOURCE/d,work/d,ignore=shutil.ignore_patterns(".local","work","__pycache__"))
    shutil.copyfile(SOURCE/"VERSION",work/"VERSION")
    op=work/"operations/ops.py"
    release=work/"operations/release.py"
    out=root/"base.zip"
    # Generate A and B from a simulated earlier upstream revision.
    ver=(work/"VERSION").read_text().strip()
    (work/"factory-factory/VERSION").write_text("0.9.9")
    (work/"VERSION").write_text("0.9.9")
    (work/"factory-factory/background/private.txt").write_text("SECRET")
    call(release,"pack",out)
    call(release,"pack",out,bad=True)
    A,B=[root/n/"factory-factory" for n in ("video","article")]
    for k in (A,B):
        with zipfile.ZipFile(out) as z:z.extractall(k.parent)
        assert not (k/"background/private.txt").exists()
        call(k/"factory.py","init","demo")
        entry(k,"n01")
        ops("register",k.parent.name,k/"work/demo","0.9.9")
    before=tree(A)
    r=ops("scan")
    assert len(r["findings"])==1 and r["findings"][0]["observations"]==2
    fid=r["findings"][0]["id"]
    assert ops("scan")["new"]==0 and tree(A)==before
    assert "PRIVATE_CONTENT_8371" not in (work/".local/inbox.json").read_text()
    print("PASS 2 unfinished projects, redaction, read-only scan, grouping and rescan")
    move("verified",True)
    call(op,"move",fid,"proposed","missing",bad=True)
    for step in ("proposed","reproduced","tested"):move(step)
    (work/"factory-factory/VERSION").write_text(ver)
    (work/"VERSION").write_text(ver)
    (work/"factory-factory/00-interview/PROMPT.md").write_text("test upstream revision")
    assert json.loads(call(release,"plan",A))["changes"]["00-interview/PROMPT.md"]=="review-upstream"
    (A/"00-interview/PROMPT.md").write_text("downstream customization")
    assert json.loads(call(release,"plan",A))["changes"]["00-interview/PROMPT.md"]=="conflict"
    move("released")
    move("verified",True)
    entry(B,"n02","confirmation")
    ops("scan")
    move("verified",True)
    print("PASS approval evidence gate, release pending, wrong-version confirmation and update conflict")
    C=root/"next/factory-factory"
    call(release,"pack",root/"next.zip")
    with zipfile.ZipFile(root/"next.zip") as z:z.extractall(C.parent)
    call(C/"factory.py","init","demo")
    ops("register","next",C/"work/demo",ver)
    entry(C,"n03","confirmation")
    ops("scan")
    move("verified")
    entry(C,"n04","friction")
    ops("scan")
    assert ops("show",fid)["finding"]["status"]=="observed"
    ops("disable","next")
    entry(C,"n05","friction")
    assert ops("scan")["new"]==0
    (A/"work/demo/learning/notes/not-safe.json").symlink_to(B/"work/demo/state.json")
    call(op,"scan",bad=True)
    print("PASS new-project follow-up, reopening, disable and symlink refusal. No AI assertions.")
