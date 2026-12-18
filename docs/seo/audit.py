"""Run from the root of a generated site: python docs/seo/audit.py > report.csv"""
import csv, json, re, sys, gzip
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
from xml.etree import ElementTree as ET
from lxml import html

root='https://mehdinejadrasouli.com'
nodes=ET.parse('sitemap.xml').getroot()
urls=[n.findtext('{*}loc') for n in nodes]
assert len(set(urls))==len(urls)
assert 'Sitemap: '+root+'/sitemap.xml' in Path('robots.txt').read_text()
rows=[]
edges={}
alts={}
for u,n in zip(urls,nodes):
    path=u[len(root):]
    fa=path.startswith('/fa/')
    lang='fa' if fa else 'en'
    f=Path(path.strip('/'))/'index.html'
    raw=f.read_bytes()
    h=html.fromstring(raw.decode())
    def attr(q): return h.xpath(q)
    def one(q): return ' '.join(attr(q)).strip()
    def meta(k): return one('//meta[@name="'+k+'" or @property="'+k+'"]/@content')
    title=one('//title/text()')
    desc=meta('description')
    problems=[]
    def test(ok,key):
        if not ok: problems.append(key)
    test(title and len(attr('//title'))==1,'title')
    test(desc and len(attr('//meta[@name="description"]'))==1,'desc')
    test(attr('//link[@rel="canonical"]/@href')==[u],'canonical')
    test('noindex' not in meta('robots').lower(),'noindex')
    test(h.get('lang')==lang and h.get('dir')==('rtl' if fa else 'ltr'),'locale')
    test(len(attr('//h1'))==1,'h1')
    alts[u]={a.get('hreflang'):a.get('href') for a in attr('//link[@hreflang]')}
    test(alts[u]=={a.get('hreflang'):a.get('href') for a in n if a.get('hreflang')} and alts[u].get(lang)==u,'alternate')
    test(meta('og:url')==u,'ogURL')
    for prefix in ['og:','twitter:']:
        test(meta(prefix+'title')==title and meta(prefix+'description')==desc,prefix+'copy')
        test(meta(prefix+'image').startswith('https://'),prefix+'image')
    data=[json.loads(s) for s in attr('//script[@type="application/ld+json"]/text()')]
    ids=[d['@id'] for d in data if '@id' in d]
    test(len(ids)==len(set(ids)),'duplicateID')
    test(root+'/#person' in ids,'person')
    for d in data:
        typ=d.get('@type')
        if typ in ['Article','ProfilePage','Service']:
            key={'Article':'author','ProfilePage':'mainEntity','Service':'provider'}[typ]
            test(d.get(key,{}).get('@id')==root+'/#person',key)
        if typ=='BreadcrumbList': test(d['itemListElement'][-1].get('item')==u,'crumb')
    imgs=attr('//img')
    weak=[i.get('src') for i in imgs if i.get('aria-hidden')!='true' and not (i.get('alt') or '').strip() or re.search(r'^(image|photo|عکس|تصویر|IMG_.*)$|\.(jpg|webp|png)$',i.get('alt',''),re.I)]
    test(not weak,'alt')
    links=attr('//a/@href')
    edges[u]={urljoin(u,a).split('#')[0].split('?')[0] for a in links}
    missing=set()
    for a in links+attr('//*[@src]/@src|//link/@href|//source/@srcset|//img/@srcset')+[meta('og:image'),meta('twitter:image')]:
        for v in a.split(',') if ' ' in a and not a.startswith('data:') else [a]:
            if not v.strip(): continue
            t=urlsplit(urljoin(u,v.strip().split()[0]))
            if t.netloc=='mehdinejadrasouli.com' and not Path(unquote(t.path).lstrip('/') or '.').exists(): missing.add(t.path)
    test(not missing,'missing')
    body=attr('//main//a/@href')
    services=sorted({a.split('/')[-2] for a in body if re.search('/(executive-coaching|organizational-coaching|strategic-hr-advisory)/$',a)})
    rows.append(dict(url=u,file=str(f),issues=problems,title=title,description=desc,h1=' '.join(x.text_content().strip() for x in attr('//h1')),images=len(imgs),weak=' '.join(weak),unsized=sum(not(i.get('width') and i.get('height')) for i in imgs),lazy=sum(i.get('loading')=='lazy' for i in imgs),missing=' '.join(sorted(missing)),schema=' '.join(str(d.get('@type')) for d in data),mainServices=' '.join(services),links=len(links),external=len(set(a for a in links if a.startswith('https:') and not a.startswith(root))),html=len(raw),gzip=len(gzip.compress(raw)),incoming=0))
for r in rows:
    u=r['url']
    r['incoming']=sum(u in e for v,e in edges.items() if v!=u)
    if not r['incoming']: r['issues'].append('orphan')
    if any(alts.get(a)!=alts[u] for a in alts[u].values()): r['issues'].append('reciprocal')
    for k in ['title','description']:
        if sum(x[k]==r[k] for x in rows)>1: r['issues'].append('dup'+k)
print(Counter(i for r in rows for i in r['issues']),{k:sum(r[k] for r in rows) for k in ['html','gzip','images','unsized','lazy']},file=sys.stderr)
w=csv.DictWriter(sys.stdout,fieldnames=rows[0],lineterminator='\n')
w.writeheader()
for r in rows:
    r['issues']=' '.join(r['issues'])
    w.writerow(r)
