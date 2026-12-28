"""Check visible PDF headers and page numbers, independent of Word style names."""
import re,collections
from safe_candidate import norm
def audit_running(doc,layout,identity):
 name=identity['cover'].get('姓名','')
 title=identity['titles'][0][1] if identity['titles'] else ''
 checks=collections.defaultdict(list)
 evidence=[]
 for row in layout['pages'][layout['start']-1:layout['end']]:
  i=row['page'];page=doc[i-1]
  head=[];foot=[]
  for block in page.get_text('dict',flags=0)['blocks']:
   for line in block.get('lines',[]):
    for s in line['spans']:
     if not s['text'].strip():continue
     box=s['bbox']
     if (box[1]+box[3])/2<66:head.append(s)
     if box[3]>=page.rect.height-25*72/25.4 and s['text'].strip().isdigit():foot.append(s)
  head.sort(key=lambda s:s['bbox'][0])
  text=''.join(s['text'] for s in head).strip()
  number=i-layout['start']+1
  def add(code,match,actual):
   checks[code].append(dict(page=i,ok=bool(match),actual=actual))
  def sizes(items):
   return sorted(set(round(s['size'],2) for s in items))
  def fonts(items):
   return sorted(set(s['font'].split('+')[-1] for s in items))
  add('F04-01',text,text)
  add('F04-02',head and all(abs(pt-9)<.15 for pt in sizes(head)),sizes(head))
  add('F04-03',head and all(f in ('SimSun','宋体','SimSun-ExtB') for f in fonts(head)),fonts(head))
  offset=round((head[0]['bbox'][0]+head[-1]['bbox'][2])/2-row['target'],2) if head else None
  add('F04-04',head and abs(offset)<=4,offset)
  if number%2:add('F04-05',norm(text)==norm('广西民族师范学院本科生毕业论文（设计）'),text)
  elif name:
   add('F04-06',norm(text).startswith(norm(name)),text)
   add('F04-07',re.match(re.escape(name)+r'(?: {4}|　　)\S',text),text)
   if title:add('F04-08',norm(text)==norm(name+title),text)
  single=len(row['numbers'])==1 and bool(foot)
  add('F05-01',single and all(abs(pt-9)<.15 for pt in sizes(foot)),sizes(foot))
  add('F05-02',single and all(f.startswith('TimesNewRoman') for f in fonts(foot)),fonts(foot))
  add('F05-03',single,[s['text'].strip() for s in foot])
  add('F05-05',single,[round(s['bbox'][3],2) for s in foot])
  evidence.append(dict(page=i,logical=number,header=text,offset=offset,font=fonts(head),size=sizes(head),footer_font=fonts(foot),footer_size=sizes(foot)))
 for row in layout['pages'][:layout['start']-1]:
  i=row['page'];lines=[norm(t) for t in row['lines']]
  if i==1 and any('本科毕业论文' in t for t in lines):key='F07-02'
  elif '摘要' in lines:key='F07-03'
  elif 'Abstract' in lines:key='F07-04'
  elif '目录' in lines or (i>4 and any(re.search(r'[.·…]{3,}\d+$',s) for s in lines)):key='F07-05'
  else:continue
  checks[key].append(dict(page=i,ok=not row['numbers'],actual=row['numbers']))
 return checks,evidence
