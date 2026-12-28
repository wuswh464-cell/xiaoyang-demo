"""Candidate-only changes. Re-export in Word and compare PDF before delivery."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
from docx.oxml.ns import qn
import copy,argparse,hashlib,json,re,unicodedata,io
from check_pdf import audit
def need(ok,msg):
 if not ok:raise ValueError(msg)
def nodes(e,k):return list(e.iter(qn('w:'+k)))
def txt(e):return ''.join(n.text or '' for n in nodes(e,'t'))
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s)).replace('。','.')
def toc(root,pdf):
 need(pdf['start'],'unknown body')
 index={}
 for pg in pdf['pages'][pdf['start']-1:pdf['end']]:
  for t in pg['lines']:index.setdefault(norm(t),[]).append((pg['page'],t))
 rows=[];active=False;parent=None
 for i,p in enumerate(nodes(root,'p'),1):
  s=''.join(n.text or '' if n.tag==qn('w:t') else '\t' for n in p.iter() if n.tag in (qn('w:t'),qn('w:tab')) and not any(a.tag==qn('w:pPr') for a in n.iterancestors())).strip()
  if norm(s)=='目录':active=True;continue
  if not active or not s:continue
  match=re.fullmatch(r'(.+?)(?:\t+|[.…．·]{2,}|\s{2,})\s*(\d+)',s)
  if not match:
   if re.match('^一[、.]',s):break
   rows.append(dict(paragraph=i,title=s,status='review'));continue
  title,n=match.groups()
  hits=index.get(norm(title),[])
  level=1 if re.match('^[一二三四五六七八九十]+、',norm(title)) else 2 if norm(title).startswith('(') else 3
  if level==1:parent=title
  if len(hits)>1 and level>1 and parent:
   bounds=[(pg['page'],norm(t)) for pg in pdf['pages'][pdf['start']-1:pdf['end']] for t in pg['lines'] if re.match('^[一二三四五六七八九十]+、',norm(t))]
   starts=[j for j,(_,t) in enumerate(bounds) if t==norm(parent)]
   if len(starts)==1:
    j=starts[0];lo=bounds[j][0];hi=bounds[j+1][0] if j+1<len(bounds) else pdf['end']+1
    if not any(a==hi for a,_ in hits):hits=[h for h in hits if lo<=h[0]<hi]
  actual=hits[0][0]-pdf['start']+1 if len(hits)==1 else None
  rows.append(dict(paragraph=i,title=title,level=level,parent=parent,display=int(n),matches=hits,actual=actual,status='review' if not actual else 'ok' if actual==int(n) else 'wrong'))
 return rows
def pure(e):
 allowed=set('ftr p pPr pStyle jc r pict shapetype stroke path shape fill textbox txbxContent fldChar instrText t wrap tabs tab rPr rFonts sz szCs lang b bCs color spacing ind'.split())
 alts=e.xpath('//*[local-name()="AlternateContent"]')
 if alts:
  need(len(alts)==1 and len(alts[0])==2 and len(nodes(e,'txbxContent'))==2,'alternative shape')
  choice,fallback=alts[0]
  need(E.QName(choice).localname=='Choice' and E.QName(fallback).localname=='Fallback' and len(nodes(choice,'txbxContent'))==len(nodes(fallback,'txbxContent'))==1 and txt(choice)==txt(fallback),'alternative mismatch')
  need(all(E.QName(n).localname in allowed.union('Choice drawing anchor simplePos positionH align positionV posOffset extent effectExtent wrapNone docPr cNvGraphicFramePr graphic graphicData wsp cNvSpPr spPr xfrm off ext prstGeom avLst noFill ln txbx bodyPr spAutoFit'.split()) for n in choice.iter()),'complex choice')
  need(len(nodes(choice,'instrText'))==1 and nodes(choice,'instrText')[0].text==nodes(fallback,'instrText')[0].text and len(nodes(choice,'fldChar'))==3 and len(nodes(choice,'t'))==1 and len(choice.xpath('.//*[local-name()="drawing"]'))==1,'alternate field')
  need(not any('relationships' in k for n in e.iter() for k in n.attrib),'linked alternate')
  alts[0].getparent().replace(alts[0],fallback)
  allowed.update(['Fallback','lock','imagedata'])
  need(all(not any(n.attrib.values()) for n in e.xpath('//*[local-name()="imagedata"]')),'image data')
 need(all(E.QName(n).localname in allowed for n in e.iter()),'complex footer')
 need(len(nodes(e,'txbxContent'))==1 and len(e.xpath('//*[local-name()="shape"]'))==1,'not single textbox')
 box=nodes(e,'txbxContent')[0]
 need(len(nodes(e,'instrText'))==1 and re.fullmatch(r'\s*PAGE(?:\s+\\\*\s+MERGEFORMAT)?\s*',nodes(e,'instrText')[0].text or '',re.I),'not PAGE')
 need([n.get(qn('w:fldCharType')) for n in nodes(e,'fldChar')]==['begin','separate','end'] and len(nodes(box,'fldChar'))==3 and nodes(box,'instrText') and txt(e)==txt(box) and len(nodes(e,'t'))==1 and re.fullmatch('[0-9]+',txt(box)),'non-page contents')
 need(not any('relationships' in k for n in e.iter() for k in n.attrib),'linked object')
def footer(root,z,section):
 secs=nodes(root,'sectPr')
 need(1<=section<=len(secs),'bad section')
 rels={n.get('Id'):n.get('Target') for n in E.fromstring(z.read('word/_rels/document.xml.rels'))}
 out={}
 for ref in nodes(secs[section-1],'footerReference'):
  kind=ref.get(qn('w:type'));rid=ref.get(qn('r:id'))
  if kind not in ('default','even'):continue
  part=rels[rid]
  need(re.fullmatch('footer[0-9]+[.]xml',part) and list(rels.values()).count(part)==1 and sum(n.get(qn('r:id'))==rid for n in nodes(root,'footerReference'))==1,'shared footer')
  if section<len(secs):need(any(n.get(qn('w:type'))==kind for n in nodes(secs[section],'footerReference')),'inherited by next section')
  key='word/'+part
  need('word/_rels/'+part+'.rels' not in z.namelist(),'footer relationships')
  e=E.fromstring(z.read(key));pure(e)
  out[key]=('<w:ftr xmlns:w="'+e.nsmap['w']+'"><w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:fldSimple w:instr=" PAGE "><w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/><w:sz w:val="18"/></w:rPr><w:t>'+txt(e)+'</w:t></w:r></w:fldSimple></w:p></w:ftr>').encode()
 need(out,'no independent footer')
 return out
def guard(original,output,changes):
 with ZipFile(io.BytesIO(original)) as a,ZipFile(io.BytesIO(output)) as b:
  key='word/document.xml'
  need(a.namelist()==b.namelist() and all(b.read(n)==(changes[n] if n in changes else a.read(n)) for n in a.namelist()),'unexpected package change')
  for tag in ['sectPr','instrText','fldChar','drawing','pict','tbl']:
   def fingerprints(z):return [E.tostring(n,method='c14n') for n in nodes(E.fromstring(z.read(key)),tag)]
   need(fingerprints(a)==fingerprints(b),'protected '+tag)
def verify_render(before_pdf,after_pdf):
 a,b=audit(before_pdf),audit(after_pdf)
 need(a['start'] and (a['start'],a['end'])==(b['start'],b['end']),'boundary drift')
 need([p['lines'] for p in a['pages']]==[p['lines'] for p in b['pages']],'text or page drift')
 need(not b['issues'],'pagination review')
 return dict(start=b['start'],end=b['end'],pages=len(b['pages']))
def candidate(file,section=None,pdf=None,paragraph=None,output=None):
 src=Path(file).read_bytes()
 with ZipFile(io.BytesIO(src)) as z:
  names=z.namelist();key='word/document.xml'
  need(len(names)==len(set(names)) and not any('signatures' in n or 'vbaProject' in n for n in names),'unsupported package')
  root=E.fromstring(z.read(key));count=len(nodes(root,'sectPr'))
  if section:
   changes=footer(root,z,section);detail=list(changes)
  else:
   render=audit(pdf);detail=toc(root,render);changes={}
   if paragraph:
    row=next((a for a in detail if a['paragraph']==paragraph),None)
    need(row and row['status']=='wrong','no unique discrepancy')
    front=norm(''.join(t for pg in render['pages'][:render['start']-1] for t in pg['lines']))
    need('目录' in front and all(norm(x['title']) in front for x in detail if x.get('level')==1) and norm(row['title']) in front,'PDF contents mismatch')
    need(len({x['title'] for x in detail if x.get('level')==1})>=2,'insufficient cross-check')
    par=nodes(root,'p')[paragraph-1];n=nodes(par,'t')[-1]
    need(n.text.strip()==str(row['display']) and not nodes(par,'del') and not nodes(par,'ins'),'not isolated page result')
    n.text=n.text.replace(str(row['display']),str(row['actual']))
    changes[key]=E.tostring(root,encoding='UTF-8',xml_declaration=True)
  result=dict(sections=count,detail=detail,source=hashlib.sha256(src).hexdigest())
  if output:
   need(changes and Path(output).suffix.lower()=='.docx','need explicit correction and new docx')
   buf=io.BytesIO()
   with ZipFile(buf,'w') as dst:
    for item in z.infolist():dst.writestr(copy.copy(item),changes.get(item.filename,z.read(item)))
   with ZipFile(buf) as check:
    need(check.namelist()==names and all(check.read(k)==(changes[k] if k in changes else z.read(k)) for k in names),'unexpected package change')
    need(len(nodes(E.fromstring(check.read(key)),'sectPr'))==count,'section loss')
   guard(src,buf.getvalue(),changes)
   need(Path(file).read_bytes()==src,'source drift')
   with open(output,'xb') as f:f.write(buf.getvalue())
   result.update(candidate=hashlib.sha256(buf.getvalue()).hexdigest(),requires_render=True)
  return result
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('file')
 g=p.add_mutually_exclusive_group(required=True)
 g.add_argument('--section',type=int);g.add_argument('--pdf')
 g.add_argument('--verify-footer',metavar='AFTER_PDF')
 p.add_argument('--paragraph',type=int);p.add_argument('--output')
 args=vars(p.parse_args());after=args.pop('verify_footer')
 print(json.dumps(verify_render(args['file'],after) if after else candidate(**args),ensure_ascii=False,indent=2))
