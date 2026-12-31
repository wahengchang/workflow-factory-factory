"""H1-H5 validator and renderer. Usage: engine.py validate|render PLAN_JSON OUT_DIR"""
import hashlib
import json
import re
import unicodedata
from pathlib import Path

CITE = re.compile(r'\[(C\d+(?:\s*[,、，]\s*C\d+)*)\]')
URL = re.compile(r'(?:https?|ftp)://[^\s)\]>"\'`，。、；：！？（）《》【】「」『』]+')
LINK = re.compile(r'\]\(\s*([^)\s]+)[^)]*\)')
WAIT = re.compile(r'請(?:先)?(?:回覆|告訴我|跟我說|讓我知道|回傳給我)|等你(?:確認|回覆)|你(?:希望|想要)我[^。\n]{0,30}嗎|需要我[^。\n]{0,30}嗎|let me know|would you like me to|reply with', re.I)
ACTIVE = re.compile(r'<\s*(script|iframe|form|object|embed|img)\b|!\[[^\]]*\]\(\s*https?:', re.I)

# "the source does not say X" statements, unsafe when capture is incomplete
NEGATIVE = re.compile(r'(?:來源|原文|官方|該文|該頁|這篇|文件|文章|指引|作者|資料(?!庫|夾|表|型|格式))[^。！？；\n]{0,40}?(?:沒有|並未|未曾|不曾|沒|未)(?:再)?(?:提|涵蓋|說明|提供|討論|交代|給|寫|列出|包含|描述|回答)'
                      r'|(?:沒有|缺乏|毫無|無)(?:任何)?(?:外部)?依據|(?:source|article|document|docs|page)[^.\n]{0,40}?(?:does not|doesn\'t|never)\s+(?:say|mention|cover|describe|explain|provide)', re.I)
SCOPED = re.compile(r'本次擷取|本次取得|擷取不完整|未能讀取|讀取失敗|無法讀取')
INTERNAL = re.compile(r'台帳|主張\s*ID|\[C#\]|(?<![A-Za-z0-9])(?:S\d+|IN):[PL]\d+')

def incomplete(sources):
    return any(s['status'] != 'ok' or s.get('truncated') for s in sources)

def source_negatives(text):
    return [x.strip() for x in re.split(r'[。！？；\n]', text) if NEGATIVE.search(x) and not SCOPED.search(x)]

def norm(s):
    s = unicodedata.normalize('NFKC', s)
    s = s.translate(str.maketrans({'’': "'", '‘': "'", '“': '"', '”': '"', '—': '-', '–': '-'}))
    return ' '.join(re.sub(r'[`*_]', '', s).split()).lower()

def cited(text):
    return [c.strip() for m in CITE.finditer(text) for c in re.split(r'[,、，]', m.group(1))]

def unquoted(text):
    """Prose only: drop fenced code, block quotes, inline code and quoted spans."""
    text = re.sub(r'(?s)```.*?```', ' ', text)
    text = '\n'.join(l for l in text.split('\n') if not l.lstrip().startswith('>'))
    return re.sub(r'`[^`\n]*`|「[^」\n]*」|"[^"\n]*"', ' ', text)

def documents(plan):
    return [plan['body']] + [a['content'] for a in plan['artifacts']]

def check(plan):
    errors, details = [], []
    def fail(rule, why):
        if rule not in errors: errors.append(rule)
        details.append(rule + ': ' + why)
    sources = {s['id']: s for s in plan['sources']}
    claims = {c['id']: c for c in plan['claims']}
    docs = documents(plan)
    used = [c for d in docs for c in cited(d)]
    status = plan['status']
    # H1: every cited claim exists and its quote is found at its locator
    for cid in sorted(set(used)):
        c = claims.get(cid)
        if not c: fail('H1', f'cited {cid} is not in the ledger'); continue
        block = sources.get(c.get('source'), {}).get('blocks', {}).get(c.get('block'))
        if block is None: fail('H1', f'{cid} locator {c.get("source")}:{c.get("block")} does not exist')
        elif not norm(c.get('quote', '')) or norm(c['quote']) not in norm(block): fail('H1', f'{cid} quote not at locator')
    if status != 'blocked' and not plan.get('execution_failed') and not used:
        fail('H1', 'article has conclusions but cites no claim')
    if incomplete(plan['sources']):
        for d in docs + plan['reasons']:
            for x in source_negatives(unquoted(d)): fail('H1', 'claims a source lacks information although capture is incomplete: ' + x[:80])
    for d in docs + plan['reasons'] + [plan['title']]:
        m = INTERNAL.search(re.sub(r'(?s)```.*?```', ' ', d))
        if m and not any(m.group(0) in b for s in plan['sources'] for b in s['blocks'].values()): fail('H5', 'internal pipeline reference shown to the reader: ' + m.group(0))
    # H2: only the input and its direct links
    allowed = {s['url'].rstrip('/') for s in plan['sources'] if s.get('url')}
    for d in docs + plan['reasons'] + [plan['title']]:
        for u in URL.findall(d):
            if u.rstrip('/.,:;').rstrip('/') not in allowed: fail('H2', 'URL outside direct sources: ' + u)
    # H3: numbered artifacts, linked from the article, no broken or orphan links
    names = [a['name'] for a in plan['artifacts']]
    if names != [f'artifact-{i}.md' for i in range(1, len(names) + 1)]: fail('H3', 'artifact names must be artifact-1.md, artifact-2.md ... ' + str(names))
    targets = [t.split('#')[0].removeprefix('./') for t in LINK.findall(plan['body'])]
    for n in names:
        if n not in targets: fail('H3', 'orphan artifact ' + n)
    for d in docs:
        for t in LINK.findall(d):
            local = t.split('#')[0].removeprefix('./')
            if local and not URL.match(t) and local not in names + ['article.md']: fail('H3', 'broken relative link ' + t)
    if any(not a['content'].strip() for a in plan['artifacts']): fail('H3', 'empty artifact')
    # H4: status fields complete and consistent with routing
    reasons = plan['reasons']
    if status not in ('ready', 'limited', 'blocked'): fail('H4', 'unknown status')
    if plan.get('quality_basis') not in ('auto_self_review', 'human_calibrated'): fail('H4', 'quality_basis missing')
    if status != 'ready' and not reasons: fail('H4', 'reasons required')
    if status == 'ready' and reasons: fail('H4', 'ready must not carry reasons')
    answerable = plan['answerable']
    if not answerable and not plan.get('execution_failed') and status != 'blocked': fail('H4', 'no answerable core must be blocked')
    if answerable and status == 'blocked': fail('H4', 'answerable core must not be blocked')
    if status == 'blocked' and (plan['artifacts'] or used): fail('H4', 'blocked must not state conclusions')
    degraded = (plan.get('narrowed') or plan.get('execution_failed') or incomplete(plan['sources'])
                or any(v != 'met' for v in plan['quality'].values()) or plan.get('unresolved'))
    if status == 'ready' and (degraded or not plan['quality']): fail('H4', 'ready while degraded or unjudged')
    if plan.get('execution_failed') and (status != 'limited' or used): fail('H4', 'execution failure is limited with no claims')
    # H5: static, never waits for the reader
    for d in docs + plan['reasons'] + [plan['title']]:
        if ACTIVE.search(d) or re.search(r'<\s*/?\s*[a-z][a-z0-9-]*(?:\s[^>]*|/?)>', unquoted(d), re.I):
            fail('H5', 'HTML or remote-loading content')
        if '<<' in unquoted(d): fail('H5', 'unfilled placeholder')
        m = WAIT.search(unquoted(d))
        if m: fail('H5', 'asks the reader and waits: ' + m.group(0))
    if not plan['title'].strip() or not plan['body'].strip(): fail('H5', 'empty article')
    return errors, details

def render(plan, out):
    hashes = []
    for a in plan['artifacts']:
        data = (a['content'].rstrip() + '\n').encode('utf8')
        (out / a['name']).write_bytes(data)
        hashes.append((a['name'], hashlib.sha256(data).hexdigest()))
    q = lambda v: json.dumps(v, ensure_ascii=False)
    head = ['---', f'status: {plan["status"]}', 'reasons: ' + q(plan['reasons']), f'quality_basis: {plan["quality_basis"]}']
    head += ['artifacts:' + ('' if hashes else ' []')] + [f'  - {{path: {n}, sha256: "{h}"}}' for n, h in hashes] + ['---', '']
    body = [f'# {plan["title"]}', '']
    if plan['reasons']:
        body += ['> **本文缺口與未達項**'] + ['> - ' + r for r in plan['reasons']] + ['']
    body += [plan['body'].strip(), '']
    claims = {c['id']: c for c in plan['claims']}
    used = sorted({c for d in documents(plan) for c in cited(d)}, key=lambda x: int(x[1:]))
    urls = {s['id']: s.get('url') for s in plan['sources']}
    if used:
        body += ['## 依據', '']
        for c in used:
            r = claims[c]
            where = '輸入素材' if r['source'] == 'IN' else urls[r['source']]
            body.append(f'- [{c}] {where}（{r["block"]}）')
        body.append('')
    (out / 'article.md').write_text('\n'.join(head + body), encoding='utf8')
    for n, h in hashes:  # check the files actually written
        if hashlib.sha256((out / n).read_bytes()).hexdigest() != h: raise SystemExit('artifact hash mismatch')
