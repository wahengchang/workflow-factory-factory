#!/usr/bin/env python3
"""Agent-led project state and deterministic checks. Python 3.9+, no dependencies."""
import sys, re, json, subprocess, os, hashlib, shutil, uuid
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
STEPS = dict(interview="00-interview/PROMPT.md", spec="01-spec/PROMPT.md",
             agree="GATES.md", framework="02-framework/PROMPT.md",
             factory="03-workflow-factory/FACTORY.md", workflow="03-workflow-factory/WORKFLOW.md",
             trial="04-lab/TRIAL.md", accept="GATES.md", production="PRODUCE.md")
ORDER = list(STEPS)
FILES = {"interview":["brief.json"],"spec":["spec.json","research.md"],
         "framework":["l1/framework"],"factory":["l1/GENERATE.md","l1/DOMAIN.md"],
         "workflow":["l0","transfer.json"],"trial":["trials.json"]}
HELP = """python3 factory.py COMMAND PROJECT [args]
  init | status | check | advance
  note PROJECT REF | record PROJECT REF
  approve PROJECT agree|accept 'user reply'
  reopen PROJECT interview|spec|framework|factory|workflow|trial
  derive PROJECT NEW_ID
  new PROJECT RUN
  render PROJECT RUN
  finish PROJECT RUN
  compare PROJECT RUN_A RUN_B
  feedback PROJECT RUN_A RUN_B A|B|tie|neither|skip [note]
  validate PROJECT SCHEMA relative/path.json"""
def need(ok,why):
    if not ok: raise ValueError(why)
def ident(v):
    need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',v),'ID 只用英數、-、_，最長 64')
    return v
def read(p):
    return json.loads(p.read_text(encoding="utf-8"),parse_constant=lambda v:need(False,'Invalid number '+v))
def write(p,obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp=p.with_name('.tmp-'+uuid.uuid4().hex)
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding="utf-8")
    tmp.replace(p)
def now():return datetime.now(timezone.utc).isoformat()
def rel(base,name):
    p=Path(name)
    need(name and not p.is_absolute() and '..' not in p.parts and (base/p).resolve().is_relative_to(base.resolve()),'不合法的專案路徑 '+str(name))
    return base/p
def append(p,data):
    with p.open('a',encoding='utf8') as f:f.write(json.dumps(dict(at=now(),**data),ensure_ascii=False)+'\n')
def verify(data,sch,key):
    t=sch['type']
    need(type(data) is {'object':dict,'string':str,'array':list,'integer':int}[t],key+' 應為 '+t)
    if t=='object':
        need(set(data)==set(sch['required']),key+' 欄位缺漏或多出 '+str(sorted(set(data)^set(sch['required']))))
        for k,v in sch['properties'].items(): verify(data[k],v,key+'.'+k)
    elif t=='array':
        need(len(data)>=sch['minItems'],key+' 項目不足')
        for i,v in enumerate(data):verify(v,sch['items'],key+'['+str(i)+']')
    elif t=='integer':need(sch['minimum']<=data<=sch['maximum'],key+' 數值越界')
    else:
        need(data.strip() and '<<' not in data and ('enum' not in sch or data in sch['enum']),key+' 未填寫或選項不符')
def checked(p,name):
    v=read(p)
    verify(v,read(ROOT/'contracts'/(ident(name)+'.schema.json')),name)
    return v
def unique(rows,field='id'):
    ids=[ident(x[field]) for x in rows]
    need(len(set(ids))==len(ids),'重複 ID '+str(ids))
    return set(ids)
def file(p):
    need(p.is_file() and p.stat().st_size>0 and not p.is_symlink(),'需要非空檔案 '+str(p))
    return p
def doc(p):
    s=file(p).read_text(encoding='utf8')
    need(s.strip() and '<<' not in s,'未完成 '+str(p))
def digest(paths):
    h=hashlib.sha256()
    for p in paths:
        need(p.exists() and not p.is_symlink(),'找不到或不支援連結 '+str(p))
        for f in (sorted(p.rglob('*')) if p.is_dir() else [p]):
            need(not f.is_symlink(),'不支援連結 '+str(f))
            if not f.is_file() or '__pycache__' in f.parts:continue
            h.update(str(f.relative_to(P)).encode()+b'\0')
            with f.open('rb') as src:
                for block in iter(lambda:src.read(1048576),b''):h.update(block)
    return h.hexdigest()
def stamp(stage):
    paths=[P/f for f in FILES[stage]]
    if stage=='workflow':
        paths.append(P/'lab/domain-eval.md')
        if (P/'samples.md').exists():paths.append(P/'samples.md')
        if read(P/'transfer.json')['status']=='verified':paths.append(P/'transfer')
    return digest(paths)
def sealed():
    for stage,value in S['sealed'].items():
        need(stamp(stage)==value,stage+' 已變動。還原已鎖定版本或使用 reopen '+stage)
def config():
    return {k:v for k,v in S['sealed'].items() if k!='trial'}
def tell():
    print(json.dumps(dict(project=P.name,phase=S['phase'],read=STEPS[S['phase']],work=str(P)),ensure_ascii=False))
def store(event):
    write(P/'state.json',S)
    append(P/'events.jsonl',event)
    tell()
def move(note=None):
    stage=S['phase']
    if stage in FILES:S['sealed'][stage]=stamp(stage)
    if note:S['approvals'][stage]=dict(user_reply=note,at=now())
    S['phase']=ORDER[ORDER.index(stage)+1]
    store(dict(action='advance',stage=stage,to=S['phase'],note=note,seals=S['sealed']))
def spec():return checked(P/'spec.json','spec')
def call_engine(action,plan,out):
    file(plan)
    read(plan)
    out.mkdir(parents=True,exist_ok=False)
    script=file(P/'l1/framework/engine.py')
    r=subprocess.run([sys.executable,'-B',str(script),action,str(plan.resolve()),str(out.resolve())],
                     cwd=str(script.parent),capture_output=True,text=True,timeout=300)
    (out/'engine.log').write_text(r.stderr,encoding='utf8')
    need(r.returncode==0,'引擎錯誤，請查 '+str(out/'engine.log'))
    result=json.loads(r.stdout)
    errors=result['errors']
    need(type(errors)==list and all(type(e)==str for e in errors),'errors 需為 ID 陣列')
    need(set(errors)<=unique(spec()['hard']),'未知 hard ID '+str(errors))
    write(out/'engine-result.json',result)
    return result
def test_engine():
    folder=P/'l1/framework'
    fw=checked(folder/'framework.json','framework')
    unique(fw['modules'])
    doc(folder/'PLAN.md')
    ids=unique(spec()['hard'])
    need(unique(fw['cases'],'rule')==ids,'每個硬規則都需要測試')
    dest=P/'checks'/uuid.uuid4().hex
    for row in fw['cases']:
        for kind in ['passed','failed','edge']:
            expected=kind=='failed' or (kind=='edge' and row['edge_expected']=='fail')
            res=call_engine('validate',rel(folder,row[kind]),dest/(row['rule']+'-'+kind))
            need(set(res['errors'])==({row['rule']} if expected else set()),'測試未通過 '+row['rule']+' '+kind+' '+str(res))
    print('PASS framework',3*len(ids),'cases')
def review(run):
    r=checked(run/'review.json','review')
    q={x['id']:x['minimum'] for x in spec()['quality']}
    need(unique(r['scores'])==set(q),'評分項目必須完全符合 spec')
    return {x['id']:x['score'] for x in r['scores']},q
def runcheck(run):
    m=read(run/'render.json')
    need(config()==m['config'],'不同版本，請建立新 run')
    need(m['source']==digest([run/x for x in ['input.json','plan.json','checkpoints']]),'輸入或中間檔已變動，請重新 render')
    artifact=file(rel(run,m['artifact']))
    need(digest([artifact])==m['digest'],'成品已被更動')
    return m
def finished(r):
    run=P/'runs'/ident(r)
    f=read(run/'finish.json')
    runcheck(run)
    need(f['report']==digest([run/'review.json',run/'render.json']),'評分或成品紀錄已變動')
    return f
def trials():
    t=read(P/'trials.json')
    need(t['trial']!=t['holdout'],'需要兩個不同的 run')
    for key in ('trial','holdout'):
        r=t[key]
        need(finished(r)['pass'],r+' 未達門檻')
        need(checked(P/'runs'/r/'input.json','input')['topic']==spec()[key+'_topic'],r+' 題目不符')
def check(stage):
    if stage=='interview':checked(P/'brief.json','brief')
    elif stage=='spec':
        s=spec()
        need(unique(s['hard']).isdisjoint(unique(s['quality'])),'硬規則與評分 ID 不可相同')
        need(s['trial_topic'].strip()!=s['holdout_topic'].strip(),'試跑與保留題需不同')
        need(re.fullmatch(r'\.[a-zA-Z0-9]+',s['artifact_suffix']),'例如 .svg 或 .md')
        doc(P/'research.md')
    elif stage=='framework':test_engine()
    elif stage=='factory':
        for n in FILES[stage]:doc(P/n)
    elif stage=='workflow':
        w=checked(P/'l0/workflow.json','workflow')
        unique(w['stages'])
        doc(P/'lab/domain-eval.md')
        if S.get("parent"):doc(P/'samples.md')
        fw=checked(P/'l1/framework/framework.json','framework')
        for s in w['stages']:
            doc(rel(P/'l0',s['instruction']))
            need(set(s['module_ids'])<=unique(fw['modules']),'未知模組 ID')
            need(set(s['rule_ids'])<=unique(spec()['hard'])|unique(spec()['quality']),'未知規則 ID')
        tr=checked(P/'transfer.json','transfer')
        if tr['status']=='verified':
            other=checked(P/'transfer/workflow.json','workflow')
            need(other['stages']!=w['stages'] and other['sample_basis']!=w['sample_basis'],'第二種工作流需有不同樣本與步驟')
            for st in other['stages']:doc(rel(P/'transfer',st['instruction']))
        else:print('NOTICE L1 跨樣本重用尚未驗證')
    elif stage=='trial':trials()
    else:need(False,'此階段不可 advance，請讀 '+STEPS[stage])
def learn(cmd, ref):
    name=ident(ref)+'.json'
    draft=rel(P,'learning/drafts/'+name)
    final=rel(P,'learning/notes/'+name)
    need(not final.exists(),'已封存，請勿重複記錄')
    if cmd=='note':
        if not draft.exists():
            data=read(ROOT/'templates/lesson.json')
            data.update(stage=S['phase'],version=(ROOT/'VERSION').read_text().strip())
            write(draft,data)
        print(draft)
        return
    data=checked(draft,'lesson')
    ident(data['key'])
    need(data['stage'] in STEPS and re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+',data['version']),'invalid stage/version')
    if data['kind']=='confirmation':
        need(data['version']==(ROOT/'VERSION').read_text().strip(),'確認版本與目前套件不符，請用目前版本重測並另建紀錄')
    write(final,dict(**data,ref=ref,at=now()))
    draft.unlink()
    print(final)

def operate(cmd,args):
    phase=S['phase']
    if cmd in ('note','record'):
        ref,=args
        return learn(cmd,ref)
    if cmd=='reopen':
        dest,=args
        need(dest in FILES and ORDER.index(dest)<ORDER.index(phase),'只能重新開啟已完成的工作階段')
        snap=P/'history'/uuid.uuid4().hex
        snap.mkdir(parents=True)
        for name in ['lab/domain-eval.md','samples.md','state.json','brief.json','spec.json','research.md','l1','l0','transfer.json','transfer','trials.json']:
            source=P/name
            if source.is_dir():shutil.copytree(source,snap/name,symlinks=True)
            elif source.is_file():
                (snap/name).parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(source,snap/name)
        for k in ORDER[ORDER.index(dest):]:
            S['sealed'].pop(k,None)
            S['approvals'].pop(k,None)
        S['phase']=dest
        store(dict(action='reopen',stage=dest,backup=str(snap)))
        return
    sealed()
    if cmd=='status':tell();return
    if cmd=='derive':
        need(phase=='production','需要已驗收的 L1')
        other,=args
        target=P.parent/ident(other)
        target.mkdir()
        for n in ['brief.json','spec.json','research.md']:
            shutil.copyfile(P/n,target/n)
        shutil.copytree(P/'l1',target/'l1')
        for d in ['checks','l0','history','lab','runs']:(target/d).mkdir()
        state=dict(project=other,phase='workflow',parent=P.name,
                   sealed={k:v for k,v in S['sealed'].items() if k in ['interview','spec','framework','factory']},
                   approvals={'agree':S['approvals']['agree']})
        write(target/'state.json',state)
        append(target/'events.jsonl',dict(action='derive',parent=P.name))
        print('承接同一範圍 L1，填入新樣本清單 samples.md，再讀 03-workflow-factory/WORKFLOW.md',target)
        return
    if cmd=='validate':
        schema,path=args
        checked(rel(P,path),schema);print('PASS',path);return
    if cmd=='approve':
        gate,remark=args
        need(gate in ['agree','accept'] and gate==phase and remark.strip(),'確認階段不符或缺少確認原文')
        if phase=='accept':trials()
        move(remark);return
    if cmd in ['check','advance']:
        check(phase)
        sealed()
        if cmd=='advance':move()
        else:print('PASS',phase)
        return
    need(phase in ('trial','production','accept'),'請先完成工作流建立')
    if cmd in ('compare','feedback'):
        a,b=args[:2]
        need(a!=b,'比較兩個不同 run')
        for r in (a,b):ident(r)
        x,y=[P/'runs'/r for r in (a,b)]
        need(read(x/'input.json')==read(y/'input.json'),'A/B 須使用相同輸入')
        for u in (x,y):
            m=read(u/'render.json')
            need(m['source']==digest([u/n for n in ['input.json','plan.json','checkpoints']]),'實驗輸入已變動')
            need(digest([file(rel(u,m['artifact']))])==m['digest'],'實驗成品已變動')
        if cmd=='feedback':
            value=args[2]
            need(value in ['A','B','tie','neither','skip'],'不支援的選項')
            for u in (x,y):file(u/'render.json')
            append(P/'feedback.jsonl',dict(a=a,b=b,choice=value,note=' '.join(args[3:])))
            return
        l,r=[read(u/'finish.json') for u in (x,y)]
        need(l['spec']==r['spec'],'評分規格不同，不可比較')
        for u,f in [(x,l),(y,r)]:
            need(f['report']==digest([u/'review.json',u/'render.json']),'報告內容已改動')
        print(json.dumps({'A':l,'B':r,'delta_B_minus_A':{k:r['scores'][k]-v for k,v in l['scores'].items()}},ensure_ascii=False,indent=2));return
    rid,=args
    run=P/'runs'/ident(rid)
    if cmd=='new':
        need(phase!='accept','驗收中，請先處理驗收')
        run.mkdir()
        (run/'checkpoints').mkdir()
        shutil.copyfile(ROOT/'templates/input.json',run/'input.json')
        print(run);return
    need(not (run/'finish.json').exists(),'此 run 已結束，請使用新 ID')
    checked(run/'input.json','input')
    if cmd=='render':
        plan=run/'plan.json'
        need(read(plan) is not None,'請填寫 plan')
        for step in checked(P/'l0/workflow.json','workflow')['stages']:
            file(run/'checkpoints'/(ident(step['id'])+'.json'))
            read(run/'checkpoints'/(step['id']+'.json'))
        src=digest([run/x for x in ['input.json','plan.json','checkpoints']])
        attempt=run/'attempts'/uuid.uuid4().hex
        (run/'render.json').unlink(missing_ok=True)
        for action in ('validate','render'):
            out=attempt/action
            res=call_engine(action,plan,out)
            need(not res['errors'],'硬規則失敗 '+str(res['errors'])+' '+str(out))
        art=file(rel(out,res['artifact']))
        need(art.suffix==spec()['artifact_suffix'],'交付副檔名不符')
        sealed()
        meta=dict(artifact=str(art.relative_to(run)),digest=digest([art]),config=config(),source=src,at=now())
        write(run/'render.json',meta)
        if (run/'review.json').exists():(run/'review.json').replace(attempt/'previous-review.json')
        shutil.copyfile(ROOT/'templates/review.json',run/'review.json')
        print(art);return
    if cmd=='finish':
        m=runcheck(run)
        values,mins=review(run)
        f={'pass':all(v>=mins[k] for k,v in values.items()),'scores':values,'spec':config()['spec'],'at':now(),
           'artifact':m['artifact'],'report':digest([run/'review.json',run/'render.json'])}
        write(run/'finish.json',f)
        print(json.dumps(f,ensure_ascii=False))
        need(f['pass'],'未達分數門檻，已保留紀錄。請修正並開新 run');return
    raise ValueError(HELP)
def main():
    global P,S
    if len(sys.argv)<3:
        print(HELP);return
    cmd,name,*args=sys.argv[1:]
    P=ROOT/'work'/ident(name)
    need(not P.is_symlink() and not P.parent.is_symlink(),'work 和專案目錄不可是連結')
    if cmd=='init':
        P.mkdir(parents=True)
        for d in ['l1/framework/cases','l0/stages','runs','lab','checks','history']:(P/d).mkdir(parents=True)
        S=dict(project=name,phase='interview',sealed={},approvals={})
        store(dict(action='init'))
        return
    S=read(P/'state.json')
    need(S['project']==name,'PROJECT ID 不符')
    operate(cmd,args)
if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,OSError,TypeError,IndexError,subprocess.TimeoutExpired) as e:
        print('STOP:',e,file=sys.stderr)
        sys.exit(1)
