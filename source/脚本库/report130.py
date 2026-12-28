"""Read only. Emit one row per rule and separate diagnostic evidence."""
from pathlib import Path
import argparse,json,re,collections,unicodedata,html
from docx import Document
from deep_review import sha,audit as deep
from audit_docx import audit
from check_pdf import audit as pages
from safe_candidate import toc,need,norm
root=Path(__file__).resolve().parents[1]
def read(f):return json.loads(f.read_text('utf-8-sig'))
def write(f,obj):f.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
def keywords(lines,emit):
 for parent,label in [('A06','关键词'),('A09','Key words')]:
  hits=[(i,s) for i,s in lines if re.match('^'+label+r'(?=[:：\s]|$)',s)]
  if len(hits)!=1:continue
  i,s=hits[0];rest=s[len(label):].lstrip();colon=rest.startswith((':','：'))
  def add(n,value,more=''):
   emit(parent+'-%02d'%n,value,dict(paragraph=i,text=s,note=more),'关键词文本')
  add(4,colon)
  if not colon or not rest[1:].strip():continue
  text=rest[1:].strip()
  add(12,not unicodedata.category(text[-1]).startswith('P'))
  tokens=[s.strip() for s in re.split('[;；]',text)]
  if len(tokens)<2 or not all(tokens) or re.search('[、，,]',text):
   add(11,None,'分隔方式或词内标点需核对');continue
  add(11,True)
  add(10,True if 3<=len(tokens)<=5 else None,'建议3至5项，识别到%d项'%len(tokens))
def report(file,pdf=None):
 file=Path(file);need(file.suffix.lower()=='.docx','请先只读转换为 DOCX 副本')
 hashes={str(f):sha(f) for f in [file,pdf] if f}
 rules=root/'规则库/V1.1.1/原子规则.json'
 atoms=read(rules)['rules']
 rows={a['id']:dict(id=a['id'],criterion=a['criterion'],scope=a['applies'],level=a['level'],source=a['source'],method='人工',status='待核',evidence=None) for a in atoms}
 need(len(rows)==len(atoms)==742,'rule inventory mismatch')
 def emit(key,ok,proof,method):
  rows[key].update(status={True:'通过',False:'不通过',None:'待核'}[ok],evidence=proof,method=method)
 d=Document(file)
 reg=root/'回归测试库/R1.0/cases.json'
 skip=any(c['skip_correspondence'] and hashes[str(file)] in [z['sha256'] for z in [c['source']]+[c[k]['docx'] for k in ['working','delivered'] if c[k]]] for c in read(reg))
 findings=audit(file,skip)['findings'];info=deep(file)
 fields=[('top_margin',25),('bottom_margin',25),('left_margin',30),('right_margin',25),('header_distance',15),('footer_distance',17.5)]
 def measure(key,attrs,tol):
  proof=[];flags=[]
  for i,sec in enumerate(d.sections,1):
   vals=[getattr(sec,k) for k,_ in attrs]
   actual=[x.mm if x is not None else None for x in vals]
   proof.append(dict(section=i,actual_mm=actual,expected_mm=[y for _,y in attrs],tolerance_mm=tol))
   flags.extend(None if x is None else abs(x-y)<=tol for x,(_,y) in zip(actual,attrs))
  emit(key,False if False in flags else True if flags and None not in flags else None,proof,'分节属性')
 measure('F02-03',[('page_width',210),('page_height',297)],1)
 for j,field in enumerate(fields,1):measure('F03-%02d'%j,[field],0.6)
 lines=[]
 for i,par in enumerate(d.paragraphs,1):
  s=par.text.strip()
  if norm(s)=='目录':break
  if s:lines.append((i,s))
 keywords(lines,emit)
 for key,group in [('B04-02','B04'),('B07-01','B07'),('D03-06','D03'),('C03-02','表'),('C07-02','图')]:
  hits=[j for j in findings if (j['rule']==group and (group!='D03' or '引用' in j['message'])) or (group in ['表','图'] and '缺少' in j['message'] and j['evidence']['caption'][0]==group)]
  emit(key,None,hits or '无确定结论','辅助')
 if skip:rows['D03-06'].update(status='不适用',evidence='已登记文件摘要对应的单篇豁免')
 layout=None
 if pdf:
  a=pages(pdf);layout=dict(start=a['start'],end=a['end'],issues=a['issues'],pdf_hash=hashes[str(pdf)])
  if a['start']:
   front=norm(''.join(s for p in a['pages'][:a['start']-1] for s in p['lines']))
   titles=info['identity']['titles']
   matched=bool(titles and norm(titles[0][1]) in front and '目录' in front)
   layout['title_match_only']=matched
   if matched:
    layout['toc']=toc(d.element.body,a)
    body=a['pages'][a['start']-1:a['end']]
    for key,reason in [('F05-04','sequence'),('F05-06','offset'),('F07-06','sequence')]:
     selected=body[:1] if key=='F07-06' else body
     evidence=[dict(page=t['page'],numbers=t['numbers'],target=t['target']) for t in selected]
     suspect=any(len(t['numbers'])!=1 for t in selected) or any(reason in j['reason'] and j['page'] in {t['page'] for t in selected} for j in a['issues'])
     emit(key,None,dict(suspect=suspect,observed=evidence),'PDF辅助')
 need(all(sha(Path(k))==h for k,h in hashes.items()),'input drift')
 return dict(inputs=hashes,rule_hash=sha(rules),script_hash=sha(Path(__file__)),counts=dict(collections.Counter(r['status'] for r in rows.values())),methods=dict(collections.Counter(r['method'] for r in rows.values())),items=list(rows.values()),diagnostics=dict(identity=info['identity'],mixed=[x for x in info['fonts'] if x['mixed']],findings=findings,pagination=layout))
def save(a,out):
 out.mkdir(parents=True,exist_ok=False)
 write(out/'audit.json',a)
 esc=lambda s:html.escape(str(s))
 text=['<!doctype html><meta charset=utf-8><title>论文格式逐项审核</title><style>body{font:16px system-ui;margin:4%;color:#183143}table{border-collapse:collapse;width:100%}td,th{padding:9px;border-bottom:1px solid #ccc;text-align:left;vertical-align:top}th{background:#174762;color:white;position:sticky;top:0}details{max-width:36em;overflow-wrap:anywhere}tr[data-s="不通过"]{background:#ffe3dd}button{padding:8px 16px}</style><h1>论文格式逐项审核 · V1.3</h1>',esc(a.get('registered_sources',{}).get('docx',{}).get('path',next(iter(a['inputs'])))),'<p>742 项。通过仅限列明的检测范围，容差为工程设置。待核项须人工确认，PDF 需另核是否同版。完整证据见 audit.json。</p>']
 diag=a['diagnostics'];pg=diag['pagination']
 text.append('<h2>优先复核</h2>')
 def show(title,items):
  if items:text.append('<details><summary>'+esc(title)+' · '+str(len(items))+'</summary><ul>'+''.join('<li>'+esc(json.dumps(x,ensure_ascii=False))+'</li>' for x in items)+'</ul></details>')
 show('身份、题名与页眉',diag['identity']['review'])
 if pg and pg.get('title_match_only'):
  show('页码定位',pg['issues'])
  show('目录定位',[r for r in pg['toc'] if r['status']!='ok'])
 else:text.append('<p>未提供可匹配的 PDF，分页结论待核。</p>')
 show('结构与标点提示',diag['findings'])
 show('同类字符混用字体线索',diag['mixed'])
 text.append('<h2>逐项依据</h2>')
 for k,n in [('全部',742),*a['counts'].items()]:text.append('<button onclick="filterRows(this.dataset.s)" data-s="'+k+'">'+k+' '+str(n)+'</button>')
 text.append('<table><thead><tr><th>编号</th><th>要求及依据</th><th>方式</th><th>状态</th><th>证据</th></tr></thead><tbody>')
 for r in a['items']:
  evidence='<details><summary>展开</summary>'+esc(json.dumps(r['evidence'],ensure_ascii=False))+'</details>' if r['evidence'] else '未检测'
  text.append('<tr data-s="'+r['status']+'"><td>'+r['id']+'</td><td>'+esc(r['criterion'])+'<br><small>'+esc(r['level']+' · '+r['scope']+' · '+' '.join(r['source']))+'</small></td><td>'+r['method']+'</td><td>'+r['status']+'</td><td>'+evidence+'</td></tr>')
 text.append('</tbody></table><script>function filterRows(s){for(const row of document.querySelectorAll("tbody tr"))row.hidden=s!="全部"&&row.dataset.s!=s}</script>')
 (out/'audit.html').write_text(''.join(text),encoding='utf8')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('file',type=Path);p.add_argument('--pdf',type=Path);p.add_argument('--out',required=True,type=Path)
 a=p.parse_args();result=report(a.file,a.pdf);save(result,a.out);print(json.dumps(result['counts'],ensure_ascii=False))
