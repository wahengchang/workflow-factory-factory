"""Offline test fixtures, never user approvals or actual preference data."""
import json,sys,tempfile,shutil,subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
src=Path(__file__).resolve().parent
def write(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(d if isinstance(d,str) else json.dumps(d,ensure_ascii=False,indent=2),encoding="utf8")
def do(cmd,*args,bad=False):
    res=subprocess.run([sys.executable,'-B','factory.py',cmd,name,*args],cwd=root,text=True,capture_output=True)
    if bool(res.returncode)!=bad or 'Traceback' in res.stderr:raise AssertionError((cmd,args,res.stdout,res.stderr))
    return res.stdout
def build():
    do('init')
    do('init',bad=True)
    do('advance',bad=True)
    write(P/'brief.json',dict(domain=name,goal='測試內容輸出',audience='一般讀者',new_input='題材',deliverable=suffix,existing_tools=[],limits=[],sources=[],unknowns=[],assumptions=[]))
    do('advance')
    s=dict(success='依題材生成'+suffix,artifact_suffix=suffix,hard=[dict(id="H1",rule="標題去頭尾空白後有 1–10 字" if poster else "2–4 個非空步驟",how_to_check='engine.validate')],quality=[dict(id='Q1',criterion='切題',poor='無關',acceptable='明確指向題目',excellent='一眼看出用途',basis='測試用途',minimum=3)],trial_topic='看懂雲朵',holdout_topic='辨認風向',budget='本機零模型')
    write(P/'spec.json',s)
    write(P/'research.md','僅為控制器單元測試。')
    do('advance')
    do('advance',bad=True)
    do('approve','accept','錯誤閘口',bad=True)
    do('approve','agree','TEST FIXTURE')
    F=P/'l1/framework'
    shutil.copy(src/'examples'/name/'engine.py',F)
    write(F/'PLAN.md','title string'+('' if poster else ' and steps array'))
    cases={'ok':plan('範例'),'bad':dict(title='') if poster else dict(title='範例',steps=['一']),'edge':plan('1234567890') if poster else dict(title='範例',steps=['一','二'])}
    for k,v in cases.items():write(F/(k+'.json'),v)
    write(F/'framework.json',dict(engine='test',strategy='build',versions='1',evidence='selftest fixture',modules=[dict(id="M1",actions=['render'],input='plan',output=suffix,state='file',limits="H1")],cases=[dict(rule="H1",passed="ok.json",failed="bad.json",edge="edge.json",edge_expected="pass")]))
    write(F/'bad.json',cases['ok'])
    do('advance',bad=True)
    write(F/'bad.json',cases['bad'])
    do('advance')
    write(P/'l1/DOMAIN.md','合成控制器樣例')
    write(P/'l1/GENERATE.md','僅供測試，不作為實際生成器')
    do('advance')
    write(P/'l0/workflow.json',dict(name=name,purpose="test",stages=[dict(id="wf1",input="topic",output="plan",instruction="step.md",module_ids=["M1"],rule_ids=["H1"],on_failure="retry")],sample_basis=["fixture"],variant="A"))
    write(P/'l0/step.md','依照題目撰寫。')
    write(P/'lab/domain-eval.md','測試評分介面')
    write(P/'transfer.json',dict(status='pending',second_sample_basis='無',expected_difference='未測',evidence_or_gap='無第二組真實樣本'))
    do('advance')
    write(P/'l0/step.md','changed')
    do('status',bad=True)
    write(P/'l0/step.md','依照題目撰寫。')
def plan(topic):
    return {"title":topic} if poster else {"title":topic,"steps":["選定觀察點","連續記錄三次","比較前後變化"]}
def run(r,topic,fail=False):
    d=P/'runs'/r
    do('new',r)
    write(d/'input.json',dict(topic=topic,info="測試",assets=[]))
    write(d/'checkpoints/wf1.json',plan(topic))
    write(d/'plan.json',{"title":""})
    do('render',r,bad=True)
    write(d/'plan.json',plan(topic))
    path=Path(do('render',r).strip())
    assert topic in path.read_text(encoding='utf8')
    if poster:ET.parse(path)
    do('finish',r,bad=True)
    write(d/'review.json',dict(judge="固定測試值",mode='agent',scores=[dict(id='Q1',score=1 if fail else 3,evidence="僅測試閘口")],limitations=["沒有實際審美評審"],cost_note="無模型"))
    do('finish',r,bad=fail)
    return path
with tempfile.TemporaryDirectory(prefix='FF 測試 ') as temp:
    root=Path(temp)/"kit"
    shutil.copytree(src,root,ignore=shutil.ignore_patterns('work','background','.git','__pycache__'))
    for name in ("poster","article"):
        P=root/'work'/name
        poster=name=='poster'
        suffix='.svg' if poster else '.md'
        build()
        a=run('sample','看懂雲朵')
        run('hold','辨認風向')
        run('loss','看懂雲朵',True)
        do('compare','sample','hold',bad=True)
        do('compare','sample','loss')
        do('feedback','sample','loss','tie')
        write(P/'trials.json',dict(trial='loss',holdout='hold'))
        do('advance',bad=True)
        write(P/'trials.json',dict(trial='sample',holdout='hold'))
        do('advance')
        old=a.read_bytes()
        a.write_text('altered')
        do('approve','accept','TEST FIXTURE',bad=True)
        a.write_bytes(old)
        do('approve','accept','TEST FIXTURE')
        run('fresh','觀察落葉')
        do('derive',name+'B')
        assert not (root/'work'/(name+'B')/'l0/workflow.json').exists()
        oldP,oldname=P,name
        name=oldname+'B'
        P=root/'work'/name
        do('status')
        write(P/'samples.md','第二批測試資料，只試流程')
        write(P/'l0/workflow.json',dict(name=name,purpose="Variant test",stages=[dict(id="wf1",input="new input",output="plan",instruction="other.md",module_ids=["M1"],rule_ids=["H1"],on_failure="retry")],sample_basis=["fixture two"],variant="B"))
        write(P/'l0/other.md','以問句規劃。')
        write(P/'lab/domain-eval.md','另一套測試評分介面')
        shutil.copy(oldP/'transfer.json',P)
        do('advance')
        run('variant','觀察植物')
        name,P=oldname,oldP
        do('status')
        do('reopen','workflow')
        do('advance')
        print('PASS',name,'initialization / gates / negative tests / render / review / compare / integrity / production / derive / reopen')
print('PASS offline fixtures only. No AI or external service was called.')
