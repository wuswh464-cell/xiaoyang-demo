"""Read-only checks. Font results are OOXML declarations, not rendered glyphs."""
from pathlib import Path
from zipfile import ZipFile
import re,json,hashlib,collections,posixpath,unicodedata,argparse
from docx import Document
from docx.oxml.ns import qn
from lxml import etree as E
def sha(f):
 with open(f,'rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def version(f,manifest):
 digest=sha(f)
 hits=[x for x in manifest if Path(x['path']).resolve()==Path(f).resolve() and x['sha256'].lower()==digest]
 if len(hits)!=1 or hits[0]['role'] not in ('original','backup','working','repaired','delivered'):raise ValueError('unknown or ambiguous version')
 return hits[0]
def norm(t):return re.sub(r'\s+','',unicodedata.normalize('NFKC',t))
def identity(d,z):
 lines=[(i,norm(t.text)) for i,t in enumerate(d.paragraphs,1)]
 titles=[(i,t) for i,t in lines[:25] if re.match('^[“"《].{1,80}设计',t) and '班' not in t]
 decl=[(i,m[1]) for i,t in lines[-40:] if (m:=re.search(r'毕业论文(?:\(设计\))?《([^》]+)》',t))]
 info={}
 if d.tables:
  for row in d.tables[0].rows:
   vals=[norm(c.text) for c in row.cells if norm(c.text)]
   if vals and vals[0] in ['姓名','学号','班级','专业']:info[vals[0]]=vals[-1]
 issues=[]
 for place,items in [('cover',titles[:1]),('abstract',titles[1:2]),('declaration',decl)]:
  if not items:issues.append([place,'unknown'])
  for i,t in items:
   if titles and t!=titles[0][1]:issues.append([place,i,t,titles[0][1]])
 name=info.get('姓名');sid=info.get('学号')
 if not name or not sid:issues.append(['cover identity','unknown'])
 for i,t in lines[:25]+lines[-20:]:
  match=re.search(r'级\d+班([\u4e00-\u9fff]{2,5})$',t) or re.search(r'(?:承诺者|学生姓名)(?:\(签名\))?:([\u4e00-\u9fff]{2,5})$',t)
  if match and name and match[1]!=name:issues.append(['name',i,match[1],name])
  for n in re.findall(r'学号:?(\d{9,15})',t):
   if sid and n!=sid:issues.append(['id',i,n,sid])
 headers={k:''.join(n.text or '' for n in E.fromstring(z.read(k)).iter(qn('w:t'))) for k in z.namelist() if re.fullmatch('word/header[0-9]+.xml',k)}
 linked={};trace=[]
 for i,s in enumerate(d.sections,1):
  explicit={n.get(qn('w:type')):'word/'+d.part.rels[n.get(qn('r:id'))].target_ref for n in s._sectPr.findall(qn('w:headerReference'))}
  linked.update(explicit)
  for kind in ['first','even','default']:
   trace.append([i,kind,linked.get(kind),kind not in explicit])
 for k,t in headers.items():
  s=norm(t)
  if not s or re.fullmatch(r'广西民族师范学院本科生?毕业论文\(设计\)',s):continue
  if not name or name not in s or ('设计' in s and titles and titles[0][1] not in s) or any(n!=sid for n in re.findall(r'\d{9,15}',s)):issues.append(['header',k,t])
 return dict(cover=info,titles=titles,declaration=decl,headers=headers,sections=trace,review=issues)
def fonts(d):
 styles={n.get(qn('w:styleId')):n for n in d.styles.element.findall(qn('w:style'))}
 default=next((k for k,n in styles.items() if n.get(qn('w:type'))=='paragraph' and n.get(qn('w:default'))=='1'),None)
 def sub(n,k):return n.find(qn('w:'+k)) if n is not None else None
 def val(n,k):
  a=sub(n,k);return a.get(qn('w:val')) if a is not None else None
 def chain(k):
  seen=set()
  while k in styles and k not in seen:
   seen.add(k);yield sub(styles[k],'rPr'),k;k=val(styles[k],'basedOn')
 base=sub(sub(sub(d.styles.element,'docDefaults'),'rPrDefault'),'rPr')
 results=[]
 for i,p in enumerate(d.element.body.iter(qn('w:p')),1):
  ps=val(sub(p,'pPr'),'pStyle') or default
  counter=collections.Counter()
  for run in p.iter(qn('w:r')):
   txt=''.join(n.text or '' for n in run.findall(qn('w:t')))
   rp=sub(run,'rPr')
   levels=[(rp,'run'),*chain(val(rp,'rStyle')),*chain(ps),(base,'defaults')]
   for k,num in collections.Counter('eastAsia' if '\u3000'<=c<='\u9fff' or '\uff00'<=c<='\uffef' else 'ascii' if c.isascii() else 'hAnsi' for c in txt if not c.isspace()).items():
    font='unknown';src='review'
    for n,src in levels:
     rf=sub(n,'rFonts')
     if rf is None:continue
     if rf.get(qn('w:'+k+'Theme')):font='theme-review';break
     if rf.get(qn('w:'+k)):font=rf.get(qn('w:'+k));break
    counter[k,font,src]+=num
  if counter:results.append(dict(p=i,counts=[[*key,num] for key,num in counter.items()],mixed=[k for k in ['ascii','eastAsia','hAnsi'] if len({f for a,f,_ in counter if a==k})>1]))
 return results
def images(z):
 refs=collections.Counter()
 for k in z.namelist():
  if not k.startswith('word/') or not k.endswith('.xml'):continue
  base=posixpath.dirname(k);rels=base+'/_rels/'+posixpath.basename(k)+'.rels'
  links={n.get('Id'):n.get('Target') for n in E.fromstring(z.read(rels))} if rels in z.namelist() else {}
  raw=z.read(k)
  if b'blip' not in raw and b'imagedata' not in raw:continue
  for n in E.fromstring(raw).iter():
   if E.QName(n).localname not in ['blip','imagedata','svgBlip']:continue
   for a,rid in n.attrib.items():
    if E.QName(a).localname not in ['embed','link','id']:continue
    target=posixpath.normpath(posixpath.join(base,links.get(rid,'MISSING'))).lstrip('/')
    refs[k+'|'+(hashlib.sha256(z.read(target)).hexdigest() if target in z.namelist() else 'review:'+target)]+=1
 return refs
def audit(f):
 d=Document(f)
 with ZipFile(f) as z:return dict(identity=identity(d,z),fonts=fonts(d),images=images(z))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('file');p.add_argument('--manifest',type=Path)
 a=p.parse_args();record=version(a.file,json.loads(a.manifest.read_text('utf-8-sig'))) if a.manifest else None
 print(json.dumps(dict(version=record,**audit(a.file)),ensure_ascii=False))
