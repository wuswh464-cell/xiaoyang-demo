"""Read-only front matter checks. No cell or identity edits."""
from styles import Styles,value,font,bold,number
import collections,re
def compact(s):return re.sub(r'\s+','',s)
def scan_front(doc):
 style=Styles(doc);data=collections.defaultdict(list);groups=collections.Counter()
 def test(key,where,para,token,actual,expected,origin):
  if not key:return
  groups[key[:3]]+=1
  data[key].append(dict(paragraph=where,text=para.text[:48],sample=token[:24],actual=actual,expected=expected,origin=origin,ok=None if actual is None else actual==expected))
 def measure(para,where,family,pt,fn,sz,center=None,weight=None,latin=None):
  if center:
   v,src=value(list(style.levels(para._p)),'jc')
   test(center,where,para,'居中',v or 'left','center',src)
  for r in para.runs:
   t=r.text.strip()
   if not t:continue
   rp=list(style.levels(para._p,r._r))
   if family=='Times New Roman' and re.search('[a-zA-Z0-9]',t):
    f,src=font(rp,'ascii');test(fn,where,para,t,f,family,src)
   elif re.search('[一-龥]',t):
    f,src=font(rp,'eastAsia');test(fn,where,para,t,f,family,src)
   if latin and re.search('[0-9]',t):
    f,src=font(rp,'ascii');test(latin,where,para,t,f,'Times New Roman',src)
   size,src=value(rp,'sz');n=number(size)
   test(sz,where,para,t,n/2 if n else None,pt,src)
   if weight:
    b,src=bold(rp);test(weight,where,para,t,b,True,src)
 lines=[(i,par,compact(par.text)) for i,par in enumerate(doc.paragraphs[:60],1) if compact(par.text)]
 if len(lines)>=3 and lines[0][2]=='本科毕业论文（设计）':
  for (i,para,s),spec in zip(lines,[('隶书',26,'A01-02','A01-03'),('隶书',22,'A01-04','A01-05'),('Times New Roman',14,'A01-07','A01-08')]):
   if spec[1]==22 and not re.search('[一-龥]',s) or spec[1]==14 and not re.search('[A-Za-z]',s):continue
   measure(para,i,*spec)
 for j,(i,para,s) in enumerate(lines):
  if j<3 or s not in ('摘要','Abstract'):continue
  (i1,title,_),(i2,author,_),(i3,mentor,mentor_text)=lines[j-3:j]
  if s=='摘要' and mentor_text.startswith('指导教师'):
   measure(title,i1,'黑体',16,'A04-02','A04-01','A04-03')
   measure(author,i2,'宋体',12,'A04-09','A04-08','A04-13')
   measure(mentor,i3,'宋体',12,'A04-12','A04-11','A04-14')
  if s=='Abstract' and re.match('Supervisor|Tutor|Advisor',mentor_text,re.I):
   measure(title,i1,'Times New Roman',16,'A07-02','A07-01','A07-03')
   measure(author,i2,'Times New Roman',12,'A07-09','A07-08','A07-10')
   measure(mentor,i3,'Times New Roman',12,'A07-16','A07-15','A07-17')
 if doc.tables:
  for row in doc.tables[0].rows:
   cells=list({c._tc:c for c in row.cells}.values())
   if len(cells)!=2 or compact(cells[0].text)!='完成日期':continue
   for col,cell in enumerate(cells):
    for para in cell.paragraphs:
     measure(para,'封面日期栏','楷体_GB2312',15,'A03-02' if col else 'A03-01','A03-04',weight='A03-05',latin='A03-03')
 out={}
 for key,rows in data.items():
  bad=[r for r in rows if r['ok'] is False];unknown=[r for r in rows if r['ok'] is None]
  out[key]=dict(checked=len(rows),paragraphs=len({r['paragraph'] for r in rows}),failed=len(bad),unknown=len(unknown),examples=(bad+unknown)[:20] or rows[:1])
 return out,dict(groups)
