"""AWE executor. Prompt on stdin. Step 1.3 is deterministic; others call the claude CLI with all tools off."""
import hashlib, json, os, random, re, subprocess, sys, tempfile, time, unicodedata
from pathlib import Path

MODEL = os.environ.get('ARTICLE_WORKFLOW_MODEL', 'sonnet')
SYSTEM = 'You are one step of a text-processing pipeline. Do exactly what the prompt asks and output only the requested text.'
JSON_STEPS = {'1.1', '1.2', '2.2', '3.3'}

def parse(text):
    a, b = text.find('{'), text.rfind('}')
    if a < 0 or b < a: raise ValueError('no JSON object')
    return json.loads(text[a:b + 1], strict=False)

def call(prompt, label, log):
    cmd = ['claude', '-p', '--model', MODEL, '--tools', '', '--strict-mcp-config', '--setting-sources', '',
           '--no-session-persistence', '--output-format', 'json', '--system-prompt', SYSTEM]
    with tempfile.TemporaryDirectory() as cwd:
        started = time.time()
        r = subprocess.run(cmd, input=prompt, cwd=cwd, capture_output=True, text=True, timeout=600)
    if r.returncode: raise RuntimeError('claude failed: ' + (r.stderr or r.stdout)[-500:])
    d = json.loads(r.stdout)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('a') as f:
        f.write(json.dumps(dict(step=label, seconds=round(time.time() - started, 1), usd=d.get('total_cost_usd'),
                                usage={k: d.get('usage', {}).get(k) for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens')},
                                turns=d.get('num_turns'), models=list(d.get('modelUsage', {})))) + '\n')
    if d.get('is_error'): raise RuntimeError('claude error: ' + str(d.get('result'))[:300])
    return d['result']

def norm(s):
    s = unicodedata.normalize('NFKC', s)
    s = s.translate(str.maketrans({'’': "'", '‘': "'", '“': '"', '”': '"', '—': '-', '–': '-'}))
    return ' '.join(re.sub(r'[`*_]', '', s).split()).lower()

def verify_ledger(ledger, sources):
    """Keep only claims whose quote really is at the stated locator."""
    blocks = {s['id']: s['blocks'] for s in sources}
    good, dropped = [], []
    for c in ledger.get('claims', []):
        source = c.get('source')
        block = c.get('block')
        if isinstance(source, str) and isinstance(block, str) and block.startswith(source + ':'):
            c = {**c, 'block': block.split(':', 1)[1]}
        text = blocks.get(source, {}).get(c.get('block'))
        q = str(c.get('quote', ''))
        (good if text and norm(q) and norm(q) in norm(text) and re.fullmatch(r'C\d+', str(c.get('id'))) else dropped).append(c)
    return dict(claims=good, dropped=dropped)

def route(c, requested, valid_ids):
    """A requested item with no answering claim forces a narrowed topic."""
    answered = {str(i.get('item')) for i in c.get('items', []) if set(i.get('answered_by', [])) & valid_ids}
    missing = [str(x) for x in requested or [] if str(x) not in answered]
    if not requested:
        return dict(c, narrowed=True, note=c.get('note') or '無法確認需求各項是否都有依據', missing_items=[])
    if missing:
        return dict(c, narrowed=True, note='素材不足以直接回答：' + '、'.join(missing), missing_items=missing)
    return dict(c, missing_items=[])

def select(candidates, valid_ids, rule, seed):
    order = list(candidates.get('candidates', []))
    random.Random(seed).shuffle(order)
    passing = []
    for c in order:
        core = [x for x in c.get('core_claims', []) if x in valid_ids]
        if c.get('answerable') is True and core:
            passing.append(route(dict(c, core_claims=core), candidates.get('requested_items'), valid_ids))
    if not passing: chosen = None
    elif rule == 'B': chosen = max(passing, key=lambda c: (c.get('evidence_strength', 0), c.get('reader_use', 0)))
    else: chosen = passing[0]
    return dict(rule=rule, order=[c.get('id') for c in order], passing=[c['id'] for c in passing],
                selected=chosen, gaps=candidates.get('gaps', []))

def main():
    prompt = sys.stdin.read()
    step = os.environ.get('AWE_STEP', '')
    state = Path('.state'); log = state / 'usage.jsonl'
    if step == '1.3':
        rule = re.search(r'^RULE: (\w)', prompt, re.M).group(1)
        ledger_text, cand_text = prompt.split('===LEDGER===')[1].split('===CANDIDATES===')
        ids = {c['id'] for c in parse(ledger_text)['claims']}
        seed = hashlib.sha256((state / 'sources.json').read_bytes()).hexdigest()
        print(json.dumps(select(parse(cand_text), ids, rule, seed), ensure_ascii=False))
        return
    for attempt in (1, 2):
        text = call(prompt, step, log)
        if step not in JSON_STEPS: break
        try:
            data = parse(text); break
        except ValueError:
            if attempt == 2: raise
    if step == '1.1':
        text = json.dumps(verify_ledger(data, json.loads((state / 'sources.json').read_text())), ensure_ascii=False)
    if step == '3.3':
        checked = verify_ledger(dict(claims=data.get('new_claims', [])), json.loads((state / 'sources.json').read_text()))
        data['new_claims'] = checked['claims']
        text = json.dumps(data, ensure_ascii=False)
    print(text)

if __name__ == '__main__':
    main()
