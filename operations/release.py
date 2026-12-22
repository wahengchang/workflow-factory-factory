"""Build a clean downstream distribution or report a three-way update plan. Never apply."""
import hashlib, json, sys, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"factory-factory"
MANIFEST=".factory-manifest.json"

def check_path(n):
    p=Path(n)
    if not p.parts or p.is_absolute() or p.as_posix()!=n or ".." in p.parts or "\\" in n:
        raise ValueError("invalid distribution path")
    if n in (".gitignore","background/放資料在這裡.md"):
        return
    if any(part.startswith(".") or part.casefold() in ("work","background") for part in p.parts):
        raise ValueError("distribution scope refused")

def listing():
    files=json.loads((ROOT/"operations/distribution.json").read_text(encoding="utf8"))
    if len(set(files))!=len(files):
        raise ValueError("duplicate distribution path")
    for n in files:
        check_path(n)
    return files

def checksum(root,n):
    p=root
    for part in Path(n).parts:
        p=p/part
        if p.is_symlink():
            raise ValueError("linked file refused")
    if not p.resolve().is_relative_to(root) or (p.exists() and not p.is_file()):
        raise ValueError("expected regular distribution file")
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None

def run():
    if len(sys.argv)!=3 or sys.argv[1] not in ("pack","plan"):
        raise ValueError("release.py pack NEW.zip | plan DOWNSTREAM/factory-factory")
    target=Path(sys.argv[2]).resolve()
    if (ROOT/'VERSION').read_text().strip() != (BASE/'VERSION').read_text().strip():
        raise ValueError('Version mismatch')
    files=listing()
    new={n:checksum(BASE,n) for n in files}
    if not all(new.values()):
        raise ValueError("missing source")
    ver=(ROOT/'VERSION').read_text().strip()
    if sys.argv[1]=="pack":
        if target.suffix!=".zip":
            raise ValueError("expected .zip")
        with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as z:
            for n in files:
                z.write(BASE/n,"factory-factory/"+n)
            z.writestr("factory-factory/"+MANIFEST,json.dumps(dict(version=ver,files=new),ensure_ascii=False,indent=2))
        print("pack",ver,len(files),"files + manifest")
        return
    path=target/MANIFEST
    if not path.is_file() or path.is_symlink():
        raise ValueError("no trusted base manifest; manual comparison only")
    prior=json.loads(path.read_text(encoding="utf8"))
    old=prior["files"]
    out={"from":prior["version"],"to":ver,"changes":{}}
    for n in sorted(set(old)|set(new)):
        check_path(n)
        a,b,c=old.get(n),checksum(target,n),new.get(n)
        if b==c:continue
        if a==c:kind="keep-local"
        elif a==b:kind="review-upstream"
        else:kind="conflict"
        out["changes"][n]=kind
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=="__main__":
    try:run()
    except (OSError,ValueError,TypeError,KeyError) as e:
        print("STOP",e,file=sys.stderr)
        sys.exit(1)
