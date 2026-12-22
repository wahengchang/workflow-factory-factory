import sys,json
from pathlib import Path
action,path,out=sys.argv[1:]
p=json.loads(Path(path).read_text(encoding='utf-8'))
items=p.get("steps",[])
ok=isinstance(items,list) and 2<=len(items)<=4 and all(isinstance(x,str) and x.strip() for x in items)
res={"errors":[] if ok else ["H1"]}
if action=='render' and ok:
    body="# "+p["title"]+"\n\n"+"\n".join(str(i)+". "+s for i,s in enumerate(items,1))+"\n"
    (Path(out)/"note.md").write_text(body,encoding='utf-8')
    res['artifact']='note.md'
print(json.dumps(res))
