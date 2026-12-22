import sys, json, html
from pathlib import Path
action,path,out=sys.argv[1:]
p=json.loads(Path(path).read_text(encoding='utf-8'))
title=p.get("title","")
ok=isinstance(title,str) and 1<=len(title.strip())<=10
result={"errors":[] if ok else ["H1"]}
if action=="render" and ok:
    svg="""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1350" width="1080" height="1350">
    <rect width="1080" height="1350" fill="#102b38"/>
    <g stroke="#62dec4" fill="none" stroke-width="4">
    <circle cx="740" cy="510" r="430"/><circle cx="740" cy="510" r="340"/><circle cx="740" cy="510" r="250"/></g>
    <path d="M85 820 L720 195 L470 820 Z" fill="#ffce71"/>
    <g font-family="sans-serif" fill="white"><text x="85" y="125" font-size="29" letter-spacing="6">FIELD NOTES    /    01</text>
    <text x="80" y="1080" font-size="82" font-weight="bold">"""+html.escape(title.strip())+"""</text>
    <path d="M85 1145 H995" stroke="#62dec4" stroke-width="3"/><text x="85" y="1225" font-size="30">觀察筆記</text></g></svg>"""
    (Path(out)/'poster.svg').write_text(svg,encoding='utf-8')
    result['artifact']='poster.svg'
print(json.dumps(result))
