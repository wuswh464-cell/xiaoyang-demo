"""Resolve declared Word properties by script. Unknown themes stay undecided."""
import re,collections
from docx.oxml.ns import qn
def node(n,name):
 return n.find(qn('w:'+name)) if n is not None else None
def attr(n,key='val'):
 return n.get(qn('w:'+key)) if n is not None else None
def number(s):
 try:return int(s)
 except (TypeError,ValueError):return None
def wordfont(s):
 return {'SimSun':'宋体','SimHei':'黑体','LiSu':'隶书','TimesNewRomanPSMT':'Times New Roman'}.get(s,s)
def on(s):return s not in ('0','false','off')
def value(levels,tag,key='val'):
 for props,origin in levels:
  x=attr(node(props,tag),key)
  if x is not None:return x,origin
 return None,'缺少声明'
class Styles:
 def __init__(self,d):
  root=d.styles.element
  self.styles={attr(n,'styleId'):n for n in root.findall(qn('w:style'))}
  self.default=next((k for k,n in self.styles.items() if attr(n,'type')=='paragraph' and attr(n,'default')=='1'),None)
  self.defaults=node(root,'docDefaults')
 def chain(self,key,tag):
  seen=set()
  while key in self.styles and key not in seen:
   seen.add(key);n=self.styles[key]
   yield node(n,tag),attr(node(n,'name')) or key
   key=attr(node(n,'basedOn'))
 def levels(self,p,r=None):
  pp=node(p,'pPr');key=attr(node(pp,'pStyle')) or self.default
  tag='pPr' if r is None else 'rPr'
  if r is None:yield pp,'段落'
  else:
   rp=node(r,'rPr')
   yield rp,'直接格式'
   yield from self.chain(attr(node(rp,'rStyle')),tag)
  yield from self.chain(key,tag)
  yield node(node(self.defaults,tag+'Default'),tag),'文档默认'
def font(levels,script):
 for props,src in levels:
  fonts=node(props,'rFonts')
  if attr(fonts,script+'Theme'):return None,'主题字体'
  if attr(fonts,script):return wordfont(attr(fonts,script)),src
 return None,'未指定'
def bold(levels):
 explicit=node(levels[0][0],'b')
 if explicit is not None:return on(attr(explicit)),'直接格式'
 result=False;origins=[]
 for p,src in reversed(levels[1:]):
  b=node(p,'b')
  if b is not None and on(attr(b)):
   result=not result;origins.append(src)
 return result,' / '.join(origins) or '默认'
def para_kind(text,mode,level):
 if text in ('摘要','Abstract','目录'):return {'摘要':'A05','Abstract':'A08','目录':'A10'}[text]
 if mode!='body':return ''
 if re.match(r'^(图|表|Figure|Table)\s*\d+\.\d+',text,re.I) and not re.search('[。！？；]',text) and not re.match(r'^[图表]\s*\d+\.\d+\s*(显示了|为|所示|表明|中|可见)',text):
  return 'C07' if re.match('图|Figure',text,re.I) else 'C03'
 if len(text)<55 and not re.search('[。！？；]',text):
  if re.match('^[一二三四五六七八九十]+、',text):return 'B02'
  if re.match('^[（(][一二三四五六七八九十]+[）)]',text):return 'B03'
  if re.match(r'^\d+[.．]\s*[^\s\d]',text) and (level=='2' or len(text)<30):return 'B04'
 if len(text)>=25 and not text.startswith(('注：','来源','图源','图片来源','表格来源','数据来源','图示','资料来源','Figure','Table')):return 'B06'
 return ''
def scan(d,collect=None):
 resolver=Styles(d);data=collections.defaultdict(list);group=collections.Counter()
 mode='front'
 for idx,paragraph in enumerate(d.paragraphs,1):
  p=paragraph._p;s=paragraph.text.strip()
  if not s:continue
  pp=list(resolver.levels(p))
  if re.sub(r'\s+','',s)=='目录':mode='toc'
  if mode!='body' and re.match('^一、',s) and '\t' not in s and not re.search(r'\d+$',s) and len(s)<55:mode='body'
  if mode=='body' and re.sub(r'\s+','',s) in ['参考文献','致谢','附录']:mode='back'
  kind=para_kind(s,mode,value(pp,'outlineLvl')[0])
  if not kind:continue
  group[kind]+=1
  current=None
  def log(code,got,expected,origin,sample='',tolerance=0):
   if got is None:ok=None
   elif tolerance:ok=abs(got-expected)<=tolerance
   else:ok=got==expected
   if ok is False and collect is not None:collect(code,idx,p,current,s,got,expected)
   data[code].append(dict(paragraph=idx,text=s[:46],sample=sample[:24],actual=got,expected=expected,origin=origin,ok=ok))
  center={'B02':7,'A05':5,'A08':4,'A10':5,'C03':10,'C07':7}
  if kind in center:
   v,src=value(pp,'jc');log('%s-%02d'%(kind,center[kind]),v or 'left','center',src)
  if kind in ('B02','B03','B04','A05','A08'):
   base={'A05':6,'A08':6,'B04':6}.get(kind,5)
   for offset,k in enumerate(['beforeLines','afterLines']):
    v,src=value(pp,'spacing',k);v=number(v)
    log('%s-%02d'%(kind,base+offset),v/100 if v is not None else None,0.5,src)
  if kind in ('B03','B04','B06'):
   v=None;src='未指定'
   for props,origin in pp:
    ind=node(props,'ind')
    if ind is None:continue
    x=number(attr(ind,'firstLineChars'));y=number(attr(ind,'firstLine'))
    if any(attr(ind,k) for k in ('hanging','hangingChars')):break
    if x is not None or y is not None:
     v=x/100 if x is not None else y/240;src=origin+(' · 字符' if x is not None else ' · 按小四换算');break
   log({'B03':'B03-07','B04':'B04-08','B06':'B06-03'}[kind],v,2,src,tolerance=.04)
  if kind=='B04':log('B04-02',re.match(r'^\d+([.．])',s)[1],'.','标题序号')
  if kind=='B06':
   line,origin=value(pp,'spacing','line')
   rule=value(pp,'spacing','lineRule')[0]
   log('F03-07',number(line)/240 if number(line) and rule in (None,'auto') else None,1.5,origin)
  if kind in ('C03','C07') and s.startswith(('图','表')):
   m=re.match(r'^[图表]\s*\d+\.\d+(\s*)',s)
   if m:log('C07-14' if kind=='C07' else 'C03-06',m[1],' ','题注间隔')
  for run in p.iter(qn('w:r')):
   t=''.join(x.text or '' for x in run.findall(qn('w:t')))
   if not t.strip():continue
   current=run
   rp=list(resolver.levels(p,run))
   if value(rp,'vertAlign')[0] in ('superscript','subscript'):continue
   size,origin=value(rp,'sz');size=number(size);size=size/2 if size else None
   weight,wsrc=bold(rp)
   cn=bool(re.search('[一-鿿]',t));latin=bool(re.search('[A-Za-z0-9]',t))
   if not cn and not latin:continue
   def check(key,want,what,source):
    if key:log('%s-%02d'%(kind,key),what,want,source,t)
   if kind in ('C03','C07'):
    if cn:
     start=11 if kind=='C03' else 8
     check(start,'宋体',*font(rp,'eastAsia'));check(start+1,12,size,origin);check(start+2,True,weight,wsrc)
    if latin:
     start=14 if kind=='C03' else 11 if s.startswith('Figure') else 15
     check(start,'Times New Roman',*font(rp,'ascii'));check(start+1,12,size,origin);check(start+2,True,weight,wsrc)
   else:
    style={'B02':(2,3,4,12,'宋体'),'B03':(2,3,4,12,'宋体'),'B04':(3,4,5,12,'宋体'),'B06':(1,2,0,12,'宋体'),'A05':(2,3,4,14,'黑体'),'A08':(3,2,5,14,'Times New Roman'),'A10':(3,4,0,16,'黑体')}[kind]
    sz,fn,bd,pt,family=style
    check(sz,pt,size,origin);check(bd,kind!='A08',weight,wsrc)
    if cn or kind=='A08':check(fn,family,*font(rp,'ascii' if kind=='A08' else 'eastAsia'))
    if kind=='B06':
     if re.search('[0-9]',t):check(4,'Times New Roman',*font(rp,'ascii'))
     if re.search('[a-zA-Z]',t):check(5,'Times New Roman',*font(rp,'ascii'))
 summary={}
 for key,tests in data.items():
  failed=[v for v in tests if v['ok'] is False];uncertain=[v for v in tests if v['ok'] is None]
  summary[key]=dict(checked=len(tests),paragraphs=len({v['paragraph'] for v in tests}),failed=len(failed),unknown=len(uncertain),examples=(failed+uncertain)[:20] or tests[:1])
 return summary,dict(group)

# Only direct text in ordinary paragraphs is eligible. Never rewrite an entire paragraph.
from lxml import etree as ET
def collect_changes(d):
 candidates=collections.defaultdict(list)
 def add(code,index,p,run,text,got,want):
  if any(p.find('.//'+qn('w:'+k)) is not None for k in ('fldChar','instrText','fldSimple','drawing','pict','object','ins','del','hyperlink','numPr','sectPr','sdt','oMath')):return
  if run is not None and run.getparent() is not p:return
  if code=='B04-02':
   if not re.match(r'^\d+．[^\d]',text):return
   change='bullet'
  elif want=='center':change='align'
  elif code in ('B06-03','B03-07','B04-08'):change='indent'
  elif code=='F03-07':change='line'
  elif run is not None and want in ('Times New Roman','黑体','宋体'):change='font'
  elif run is not None and isinstance(want,bool):change='bold'
  elif run is not None and want in (12,14,16):change='size'
  else:return
  candidates['style_'+code].append((p,run,change,want,index,text[:60],got))
 scan(d,add)
 return candidates
def apply_style(job):
 p,run,action,want,index,text,old=job
 if action=='bullet':
  for t in p.iter(qn('w:t')):
   if '．' in (t.text or ''):
    t.text=t.text.replace('．','.',1);return
 elif action in ('align','indent','line'):
  pr=p.get_or_add_pPr()
  if action=='align':pr.get_or_add_jc().set(qn('w:val'),'center')
  if action=='indent':
   ind=pr.get_or_add_ind()
   for k in ('hanging','hangingChars'):ind.attrib.pop(qn('w:'+k),None)
   ind.set(qn('w:firstLineChars'),'200');ind.set(qn('w:firstLine'),'480')
  if action=='line':
   sp=pr.get_or_add_spacing();sp.set(qn('w:line'),'360');sp.set(qn('w:lineRule'),'auto')
 else:
  pr=run.get_or_add_rPr()
  if action=='font':
   fonts=pr.get_or_add_rFonts()
   for script in (['ascii'] if want=='Times New Roman' else ['eastAsia']):
    fonts.attrib.pop(qn('w:'+script+'Theme'),None);fonts.set(qn('w:'+script),want)
  elif action=='size':pr.get_or_add_sz().set(qn('w:val'),str(want*2))
  elif action=='bold':pr.get_or_add_b().set(qn('w:val'),'1' if want else '0')