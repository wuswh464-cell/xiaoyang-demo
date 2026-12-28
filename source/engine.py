from pathlib import Path
import sys,io,json,re,copy,collections,hashlib
from zipfile import ZipFile
from lxml import etree as ET
from docx import Document
from docx.oxml.ns import qn
import pymupdf
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'脚本库'))
from report130 import report
from safe_candidate import norm,nodes,txt,guard
from check_pdf import audit as paginate
from deep_review import sha
RULES=json.loads((ROOT/'规则库/V1.1.1/原子规则.json').read_text('utf8'))['rules']
DOC='word/document.xml'
def require(cond,message):
 if not cond: raise ValueError(message)
def validate(path):
 with ZipFile(path) as z:
  names=z.namelist()
  require(DOC in names and len(set(names))==len(names)<5000,'请选择标准 DOCX 文件')
  require(sum(x.file_size for x in z.infolist())<350*1024**2 and z.getinfo(DOC).file_size<20*1024**2,'文档解压后过大，请压缩图片')
  require(not any('vbaproject' in n.lower() or 'signatures' in n for n in names),'不处理含宏或数字签名的文件')
  for n in names:
   if n.endswith(('.xml','.rels')):
    raw=z.read(n)
    require(b'<!DOCTYPE' not in raw and b'<!ENTITY' not in raw,'文档含不支持的 XML 声明')
def pdf_toc(pages,start):
 rows=[]
 for page in list(pages)[:start-1]:
  links=page.get_links()
  for block in page.get_text('dict',flags=0)['blocks']:
   for line in block.get('lines',[]):
    s=''.join(t['text'] for t in line['spans']).strip()
    m=re.fullmatch(r'(.+?)\s*[.·…．]{3,}\s*(\d+)',s)
    if not m:continue
    y=(line['bbox'][1]+line['bbox'][3])/2
    hits={x['page']+1 for x in links if x.get('page',-1)>=0 and x['from'].y0<=y<=x['from'].y1}
    rows.append((m[1].strip(),int(m[2]),next(iter(hits)) if len(hits)==1 else None))
 return rows
def compare_toc(cache,visible,start):
 rows=[]
 aligned=len(cache)==len(visible) and all(norm(a['title'])==norm(t[0]) for a,t in zip(cache,visible))
 for i,entry in enumerate(cache):
  title,num,link=visible[i] if aligned else (entry['title'],None,None)
  actual=entry.get('actual')
  state='待核'
  if num and actual:
   if num!=actual:state='页码不符'
   elif link and link!=actual+start-1:state='跳转不符'
   elif entry.get('display')!=num:state='仅缓存不同'
   else:state='页码一致'
  rows.append(dict(title=title,cache=entry.get('display'),visible=num,actual=actual,link=link,status=state,link_status=('无法核对跳转' if not link or not actual else '跳转一致' if link==actual+start-1 else '跳转不符')))
 return rows
def pair_check(doc,pdf):
 def clean(text):return ''.join(re.findall('[一-龥0-9a-zA-Z]',text))
 with pymupdf.open(pdf) as f:
  text=clean(''.join(t.get_text() for t in f))
 anchors=0;unmatched=[];zeros=[]
 for i,para in enumerate(doc.paragraphs,1):
  s=clean(re.sub(r'\[[0-9,，～–\- ]+\]','',para.text))
  if any(re.search(r'\bREF\b',n.text or '',re.I) for n in nodes(para._p,'instrText')):
   for token in re.finditer(r'\[[1-9][0-9]*\]',para.text):
    part=clean(para.text[:token.start()])[-16:]
    if len(part)==16 and part+'0' in text:zeros.append([i,part,token.group()])
  if len(s)<40:continue
  anchors+=1
  if s in text:continue
  # Allow inserted running headers across page breaks, but not missing letters.
  at=0
  while at<len(s):
   left=at;lo=at;hi=len(s)
   while lo<hi:
    mid=(lo+hi+1)//2
    if s[left:mid] in text:lo=mid
    else:hi=mid-1
   if lo==len(s):at=lo;break
   if lo-left<6:break
   at=lo
  if at!=len(s):unmatched.append([i,s[max(0,left-12):left+18]])
 return dict(zero_references=zeros,checked=anchors,missing=unmatched,compatible=anchors>=5 and not unmatched)
def analyze(file,pdf=None):
 validate(file)
 if pdf:
  with pymupdf.open(pdf) as doc:
   require(doc.is_pdf and not doc.needs_pass and 0<len(doc)<=200,'请提供 200 页以内的未加密 PDF')
 pairing=pair_check(Document(file),pdf) if pdf else None
 rejected=bool(pairing and not pairing['compatible'])
 supplied=pdf
 if rejected:pdf=None
 data=report(file,pdf);data['inputs']={Path(k).suffix:v for k,v in data['inputs'].items()}
 if rejected:data['inputs']['.pdf']=sha(supplied)
 data['pairing']=pairing
 data['version']='1.3.2'
 diag=data['diagnostics'];layout=diag.get('pagination')
 doc=Document(file)
 items={r['id']:r for r in data['items']}
 for rule in RULES:items[rule['id']]['basis']=rule['excerpt']
 alerts=[];actions={};rows=[];nums=[]
 def issue(title,where,why,key=None):
  alerts.append(dict(title=title,where=where,why=why,action=key))
 def update(key,status,detail):
  items[key].update(status=status,evidence=detail,method='版面核对')
 if rejected:issue('PDF 与 Word 的长段文字未能对应','暂停分页判断','请重新导出同版 PDF。需要核对的 Word 段落 '+str(pairing['missing'][:3]) if pairing['missing'] else '可核对的长段落不足 5 段。')
 if pairing and pairing['zero_references']:
  issue('PDF 引用位置疑似显示为 0','请检查交叉引用域','Word 缓存有编号，但导出时出现 0。请核对第 '+ '、'.join(str(i[0]) for i in pairing['zero_references'][:8])+' 段。')
 for x in diag['identity']['review']:issue('身份或题名需核对',str(x[0]),' · '.join(map(str,x[1:])))
 for x in diag['findings']:
  if x['rule'] not in ('F02','F03'):issue(x['message'],x['rule'],json.dumps(x['evidence'],ensure_ascii=False))
 if pdf and (not layout or not layout.get('title_match_only')):issue('PDF 无法与论文匹配','分页待核','请使用本次 Word 导出的同版 PDF，并确认目录及正文标题可识别。')
 if layout and layout.get('title_match_only'):
  a=paginate(pdf);start=a['start']
  with pymupdf.open(pdf) as z:
   rows=compare_toc(layout['toc'],pdf_toc(z,start),start)
   from pages import audit_running
   checks,data['running']=audit_running(z,a,diag['identity'])
   for code,values in checks.items():
    misses=[x for x in values if not x['ok']]
    update(code,'待核' if misses else '通过',dict(checked=len(values),examples=misses or values[:1]))
    if misses:issue(items[code]['criterion'],code+' · '+str(len(misses))+' 页','请复核 PDF 物理页 '+ '、'.join(str(x['page']) for x in misses[:8])+'。首处读数 '+str(misses[0]['actual'])+'。')
   gap=[x['page'] for x in a['pages'][:start-1] if x['blank']]
   if gap:issue('正文前有疑似空白页','分页衔接','物理页 '+str(gap)+' 未检出文字或图形，请查看分页符和分节符。')
   last=z[-1]
   if '诚信保证书' in norm(last.get_text()):
    for block in last.get_text('dict',flags=0)['blocks']:
     for line in block.get('lines',[]):
      s=''.join(t['text'] for t in line['spans'])
      if re.fullmatch(r'\d{4}年\d{1,2}月\d{1,2}日',norm(s)) and any(re.search(r'\d',t['text']) and 'timesnewroman' not in t['font'].lower() for t in line['spans']):
       issue('保证书日期数字字体','PDF 末页','检测到非 Times New Roman 数字。仅调整日期的西文字体，保留年月日数值。','date')
  for x in a['pages'][start-1:a['end']]:
   vals=x['numbers'];one=vals[0] if len(vals)==1 else None
   nums.append(dict(page=x['page'],expected=x['page']-start+1,number=one['value'] if one else None,mm=round((one['x']-x['target'])*25.4/72,3) if one else None))
  offs=[x for x in nums if x['mm'] is not None and abs(x['mm'])>4*25.4/72]
  bad=[x for x in nums if x['number']!=x['expected']]
  if offs:issue('页码偏离版心',str(len(offs))+' 页','最大偏移 %.2f 毫米。检查页脚段落继承的首行和左右缩进。'%max(abs(x['mm']) for x in offs),'footer')
  if bad:issue('页码缺失、重复或不连续','PDF','请核对物理页 '+', '.join(str(x['page']) for x in bad))
  update('F05-06','待核' if offs or bad else '通过',dict(tolerance_pt=4,offsets=offs,missing=bad))
  update('F05-04','待核' if bad else '通过',dict(start=start,end=a['end'],exceptions=bad))
  if rows:
   inconsistent=[x for x in rows if x['status'] in ['页码不符','跳转不符','待核']]
   unavailable=[r for r in rows if r['link_status']=='无法核对跳转']
   if unavailable:issue('目录跳转待核',str(len(unavailable))+' 条','PDF 中缺少可定位的链接或正文页，请人工核对跳转。')
   if inconsistent:issue('目录有待核条目',str(len(inconsistent))+' 条','对照正文实页与导出页码，无法唯一匹配的标题需人工核实。')
   update('A10-07','待核' if inconsistent else '通过',rows)
   layout['toc']=rows
   diag['pagination']['issues']=a['issues']
 data.update(alerts=alerts,toc=rows,footers=nums)
 suggestions=patch(file,set(),data)
 for key,label,count in suggestions:
  if key in ['date','footer'] or key.startswith('style_'):continue
  issue(label,str(count)+' 处','只修改匹配的独立文字，保留原有段落和格式。',key)
 data['options']=suggestions
 for x in alerts:
  if x['action'] not in [i[0] for i in suggestions]:x['action']=None
 if any(x[0]=='dot' for x in suggestions):update('A11-05','待核','目录三级序号存在全角点')
 from styles import scan
 checks,groups=scan(doc)
 from front import scan_front
 front,frontgroups=scan_front(doc)
 checks.update(front);groups.update(frontgroups)
 data['styles']=checks;data['groups']=groups
 for code,record in checks.items():
  status='待核' if record['unknown'] or record['failed'] else '通过'
  if record['failed']:
   item=record['examples'][0]
   issue(items[code]['criterion'],code+' · '+str(record['failed'])+' 处',('封面日期栏' if isinstance(item['paragraph'],str) else '第 '+str(item['paragraph'])+' 段')+'「'+item['text']+'」  读取 '+str(item['actual'])+'，预期 '+str(item['expected'])+'。依据 '+item['origin']+'。','style_'+code if 'style_'+code in [k[0] for k in suggestions] else None)
  items[code].update(status=status,method='已识别段落 · 样式声明',evidence=record)
 from detectors132 import enrich
 enrich(doc,data)
 data['counts']=dict(collections.Counter(r['status'] for r in data['items']))
 data['methods']=dict(collections.Counter(r['method'] for r in data['items']))
 return data

def patch(file,selected,data):
 raw=file.read_bytes()
 counts=collections.Counter();changes={}
 labels={'dot':'目录三级序号改用半角句点','abstract':'摘要中“调研研究表明”精简为“调研表明”','date':'保证书日期数字改用 Times New Roman','footer':'清除正文居中页码的段落缩进'}
 def take(k):
  counts[k]+=1
  return k in selected
 def xml(root):return ET.tostring(root,encoding='UTF-8',xml_declaration=True,standalone=True)
 with ZipFile(io.BytesIO(raw)) as z:
  settings=ET.fromstring(z.read('word/settings.xml')) if 'word/settings.xml' in z.namelist() else None
  if settings is not None and any(n.get(qn('w:enforcement'),'0') in ('1','true','on') for n in nodes(settings,'documentProtection')):
   require(not selected,'受保护的文档只支持只读审核')
   return []
  from styles import collect_changes,apply_style
  document=Document(file)
  root=document._element;pars=nodes(root,'p')
  candidates=collect_changes(document)
  for code,jobs in candidates.items():
   counts[code]=len(jobs)
   rule=next(a for a in RULES if a['id']==code[6:])
   labels[code]=rule['criterion']+'（段落 '+', '.join(map(str,sorted(set(j[4] for j in jobs))[:5]))+'）'
  for code in selected:
   if code in candidates:
    for job in candidates[code]:apply_style(job)
  if nodes(root,'ins') or nodes(root,'del'):
   require(not selected,'请先处理修订记录')
   return []
  mode='';possible={x.get('action') for x in data['alerts']}
  for par in pars:
   if any(n.tag in {qn('w:'+k) for k in ('tbl','drawing','pict','txbxContent')} for n in par.iterancestors()):continue
   if any(nodes(par,k) for k in ('drawing','pict','object')):continue
   s=txt(par).strip();compact=norm(s)
   if compact=='摘要':mode='abstract'
   elif compact.startswith('关键词'):mode=''
   elif compact=='目录':mode='toc'
   elif mode=='toc' and re.match('^一、',s) and not s[-1].isdigit():mode=''
   elif '诚信保证书' in compact and len(s)<55 and not s[-1].isdigit():mode='date'
   if mode=='abstract':
    for n in nodes(par,'t'):
     if '调研研究表明' in (n.text or '') and take('abstract'):n.text=n.text.replace('调研研究表明','调研表明')
   if mode=='toc' and re.match(r'^\d{1,2}．[^\d]',s) and re.search(r'\d+$',s) and (nodes(par,'tab') or any('PAGEREF' in (n.text or '') for n in nodes(par,'instrText'))):
    for n in nodes(par,'t'):
     if '．' in (n.text or ''):
      if take('dot'):n.text=n.text.replace('．','.',1)
      break
   if mode=='date' and 'date' in possible and re.fullmatch(r'\d{4}年\d{1,2}月\d{1,2}日',compact):
    if take('date'):
     for run in nodes(par,'r'):
      if not re.search(r'\d',txt(run)):continue
      pr=run.find(qn('w:rPr'))
      if pr is None:pr=ET.Element(qn('w:rPr'));run.insert(0,pr)
      fonts=pr.find(qn('w:rFonts'))
      if fonts is None:fonts=ET.Element(qn('w:rFonts'));pr.insert(0,fonts)
      if fonts.get(qn('w:ascii'))=='宋体' and not fonts.get(qn('w:eastAsia')):fonts.set(qn('w:eastAsia'),'宋体')
      for key in ['ascii','hAnsi']:
       fonts.attrib.pop(qn('w:'+key+'Theme'),None);fonts.set(qn('w:'+key),'Times New Roman')
      fonts.set(qn('w:hint'),'default')
  if selected & {'date','abstract','dot'} or selected.intersection(candidates):changes[DOC]=xml(root)
  if 'footer' in possible:
   rels={n.get('Id'):n.get('Target') for n in ET.fromstring(z.read('word/_rels/document.xml.rels'))}
   secs=nodes(root,'sectPr');refs=nodes(root,'footerReference')
   for i,sec in enumerate(secs):
    if i==0:continue
    for ref in nodes(sec,'footerReference'):
     rid=ref.get(qn('r:id'));part=rels.get(rid,'');kind=ref.get(qn('w:type'))
     if kind not in ('default','even') or not re.fullmatch(r'footer\d+\.xml',part):continue
     if sum(r.get(qn('r:id'))==rid for r in refs)!=1 or list(rels.values()).count(part)!=1:continue
     if i+1<len(secs) and not any(n.get(qn('w:type'))==kind for n in nodes(secs[i+1],'footerReference')):continue
     name='word/'+part;e=ET.fromstring(z.read(name))
     if len(nodes(e,'p'))!=1 or any(nodes(e,k) for k in ['drawing','pict','txbxContent','object','fldSimple','tab']):continue
     if [x.get(qn('w:fldCharType')) for x in nodes(e,'fldChar')]!=['begin','separate','end']:continue
     if [n.text.strip().upper() for n in nodes(e,'instrText')]!=['PAGE'] or not txt(e).strip().isdigit():continue
     pr=nodes(e,'p')[0].find(qn('w:pPr'))
     if pr is None or not any(n.get(qn('w:val'))=='center' for n in nodes(pr,'jc')):continue
     ind=pr.find(qn('w:ind'))
     if ind is not None and all(ind.get(qn('w:'+k))=='0' for k in ['left','right','firstLine','firstLineChars']):continue
     if take('footer'):
      if ind is None:ind=ET.Element(qn('w:ind'));pr.insert(pr.index(pr.find(qn('w:jc'))),ind)
      ind.attrib.clear()
      for k in ['left','right','firstLine','firstLineChars']:ind.set(qn('w:'+k),'0')
      changes[name]=xml(e)
  if not selected:return [[k,labels[k],v] for k,v in counts.items()]
  require(selected<=set(counts) and changes,'没有可安全处理的选项')
  buf=io.BytesIO()
  with ZipFile(buf,'w') as out:
   for item in z.infolist():out.writestr(copy.copy(item),changes.get(item.filename,z.read(item)))
  from structural import verify_structure
  verify_structure(raw,buf.getvalue(),selected,changes)
  guard(raw,buf.getvalue(),changes)
  Document(io.BytesIO(buf.getvalue()))
  return buf.getvalue()
