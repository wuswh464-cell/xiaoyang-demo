"""Read-only PDF pagination. Coordinates in pt, margins in mm."""
import argparse,json,re,pymupdf
def clean(s):return re.sub(r'\s+','',s)
def audit(file,body_start=None,left=30,right=25,tolerance=4,body_end=None):
 pages=[]
 with pymupdf.open(file) as doc:
  for i,p in enumerate(doc,1):
   W,H=p.rect.width,p.rect.height
   lines=[]
   for block in p.get_text('rawdict',flags=pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES)['blocks']:
    for line in block.get('lines',[]):
     glyphs=[c for span in line['spans'] for c in span['chars']]
     t=''.join(c['c'] for c in glyphs).strip()
     box=line['bbox']
     if t.isdigit():
      ink=[c['bbox'] for c in glyphs if not c['c'].isspace()]
      box=(min(c[0] for c in ink),min(c[1] for c in ink),max(c[2] for c in ink),max(c[3] for c in ink))
     lines.append((t,box))
   nums=[];body=[];header=False
   for t,box in lines:
    y=(box[1]+box[3])/2
    if y<70 and '本科生毕业论文' in clean(t): header=True;continue
    if box[3]>=H-25*72/25.4 and re.fullmatch('[0-9]{1,5}',t):
     nums.append(dict(value=int(t),bbox=box,x=(box[0]+box[2])/2))
    elif t:body.append(t)
   target=(W+(left-right)*72/25.4)/2
   pages.append(dict(page=i,header=header,lines=body,numbers=nums,target=target,blank=not body and not nums and not p.get_image_info() and not p.get_drawings()))
 hits=[x['page'] for x in pages if any(re.match(r'^一[、.．][^\d].*',clean(t)) and not re.search(r'\d$',clean(t)) for t in x['lines'][:3]) and (x['header'] or [a['value'] for a in x['numbers']]==[1]) and not any(clean(t)=='目录' for t in x['lines'])]
 start=body_start if body_start is not None else hits[0] if len(hits)==1 else None
 end=body_end if body_end is not None else len(pages)
 if start and 1<=start<=len(pages) and body_end is None:
  for x in pages[start:]:
   if re.match(r'^(?:广西民族师范学院)?(?:本科生?毕业论文[（(]设计[）)])?诚信保证书',clean(''.join(x['lines'][:3]))):
    end=x['page']-1;break
  while end>=start and pages[end-1]['blank']:end-=1
 issues=[]
 if not start or not 1<=start<=end<=len(pages):
  return dict(start=None,end=None,anchors=hits,issues=[dict(reason='review-boundaries')],pages=pages)
 for x in pages[:end]:
  nums=x['numbers'];i=x['page'];expected=i-start+1
  why=[]
  if i<start:
   if nums:why.append('front-number')
  elif len(nums)!=1:why.append('missing' if not nums else 'multiple')
  else:
   if nums[0]['value']!=expected:why.append('sequence')
   if abs(nums[0]['x']-x['target'])>tolerance:why.append('offset')
  if why:issues.append(dict(page=i,reason=why,expected=max(expected,0),actual=nums,target=x['target']))
 return dict(start=start,end=end,anchors=hits,issues=issues,pages=pages)
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('file')
 for k,v in [('body-start',None),('body-end',None),('left',30),('right',25),('tolerance',4)]:p.add_argument('--'+k,type=int if v is None else float,default=v)
 print(json.dumps(audit(**vars(p.parse_args())),ensure_ascii=False,indent=2))
