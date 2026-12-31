"""S8 input: turn step outputs into plan.json with deterministic status routing."""
import re
from engine import incomplete, source_negatives

def reader_text(s):
    """Remove pipeline identifiers from reader-facing explanations."""
    s = re.sub(r'(?:原文段落\s*|出自\s*)?(?<![A-Za-z0-9])(?:S\d+|IN):[PL]\d+', '來源某段', s)
    s = re.sub(r'\[\s*C[\d#]+(?:\s*[,、，]\s*C\d+)*\s*\]|(?<![A-Za-z0-9])C\d{1,3}(?![A-Za-z0-9\'’])', '', s)
    s = s.replace('台帳', '依據清單').replace('主張 ID', '依據編號').replace('主張ID', '依據編號')
    return ' '.join(s.split())

def base(sources, **kw):
    plan = dict(title='', body='', artifacts=[], claims=[], sources=sources, status='limited', reasons=[],
                quality_basis='auto_self_review', quality={}, answerable=False, narrowed=False,
                unresolved=[], execution_failed=False)
    plan.update(kw); return plan

def source_notes(sources):
    out = []
    for s in sources:
        if s['status'] != 'ok': out.append(f'直接連結無法讀取，依賴它的主張已略去：{s["url"]}')
        elif s.get('truncated'): out.append(f'來源擷取不完整（只取得 {len(s["blocks"])}／{s.get("total_blocks") or "?"} 段），本次取得的內容以外可能還有相關資訊：{s["url"]}')
    return out

def finish_reasons(sources, reasons):
    out = []
    for r in reasons:
        url = re.search(r'https?://\S+$', r)
        r = r if url else reader_text(r)
        if incomplete(sources) and source_negatives(r): r = '就本次取得的內容而言：' + r.replace('。', '，').replace('；', '，')
        out.append(r)
    return out

def assemble(sources, ledger, selection, final, checker_failed=False):
    chosen = selection.get('selected')
    if not chosen:
        lines = ['素材與可讀取的直接連結不足以回答任何核心問題，本文不下結論。', '', '## 已嘗試', '']
        lines += [f'- {s["url"] or "輸入素材"}：{"已讀取" if s["status"] == "ok" else "讀取失敗"}' for s in sources]
        lines += ['', '## 缺口', ''] + [f'- {g}' for g in finish_reasons(sources, selection.get('gaps') or ['缺少可讀的核心內容'])]
        return base(sources, title='無法回答：素材不足', body='\n'.join(lines), status='blocked',
                    reasons=['沒有可答的核心問題'] + source_notes(sources))
    quality = {k: v['verdict'] for k, v in final['quality'].items()}
    reasons = source_notes(sources)
    if chosen.get('narrowed'): reasons.append('題目已縮小：' + (chosen.get('note') or chosen['question']))
    label = dict(focus='選題聚焦', structure='結構', usability='可用性', artifact_use='配件用途')
    for k in label:
        v = final['quality'].get(k, {'verdict': 'uncertain', 'reason': '未判定'})
        quality[k] = v['verdict']
        if v['verdict'] != 'met': reasons.append(f'品質{"未達" if v["verdict"] == "unmet" else "不確定"}（{label[k]}）：{v.get("reason", "")}')
    unresolved = [str(x) for x in final.get('unresolved_fact_issues', [])]
    reasons += ['查核未解決：' + x for x in unresolved]
    reasons += ['素材缺口：' + str(g) for g in final.get('core_gaps', [])]
    if checker_failed: reasons.append('查核步驟失敗'); unresolved.append('checker_failed')
    arts = [dict(name=f'artifact-{i}.md', content=a['content']) for i, a in enumerate(final.get('artifacts', []), 1)]
    known = {c['id'] for c in ledger['claims']}
    added = [c for c in final.get('new_claims', []) if c.get('id') not in known]
    return base(sources, title=final['title'], body=final['body'], artifacts=arts, claims=ledger['claims'] + added,
                status='limited' if reasons else 'ready', reasons=finish_reasons(sources, reasons),
                quality=quality, answerable=True, narrowed=bool(chosen.get('narrowed')),
                unresolved=unresolved + [str(g) for g in final.get('core_gaps', [])])

def execution_failed(sources, why):
    return base(sources, title='本次執行未完成', body='本次未完成產稿。可從另存的執行紀錄查看失敗步驟。',
                reasons=['execution_failed：' + reader_text(why)[:200]] + source_notes(sources), execution_failed=True, answerable=False)
