"""Rendered PDF comparison. Coordinates are points in PDF page space."""
import hashlib,re,collections,base64,math
import pymupdf as fitz
from PIL import Image,ImageChops,ImageDraw
def validate_pdf(doc):
 if not doc.is_pdf or doc.needs_pass or not 0<len(doc)<=200:raise ValueError('请输入不超过 200 页的未加密 PDF')
 if any(min(p.rect.width,p.rect.height)<80 or max(p.rect.width,p.rect.height)>1800 for p in doc):raise ValueError('PDF 页面尺寸超出论文范围')
def lines(page):
 for block in page.get_text('dict',flags=0)['blocks']:
  for line in block.get('lines',[]):
   text=''.join(sp['text'] for sp in line['spans']).strip()
   if text:yield text,line['bbox']
def tight(s):return re.sub(r'\s+','',s)
def image_stats(page):
 return collections.Counter((x['digest'].hex(),tuple(round(n,1) for n in x['bbox'])) for x in page.get_image_info(hashes=True))
def rendered(page,scale=1):
 pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
 return Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
def bounds(a,b):
 if a.size!=b.size:return (0,0,b.width,b.height)
 return ImageChops.difference(a,b).getbbox()
def linkset(page):
 return sorted((x['page'],tuple(round(n) for n in x['from'])) for x in page.get_links() if x.get('page',-1)>=0)
def difference(before,after,chosen):
 with fitz.open(before) as a,fitz.open(after) as b:
  validate_pdf(a);validate_pdf(b)
  result={'before':len(a),'after':len(b),'changes':[],'review':[]}
  if len(a)!=len(b):result['review'].append('页数由 %d 变为 %d'%(len(a),len(b)))
  for i,(left,right) in enumerate(zip(a,b),1):
   tags=[];reasons=[]
   l=list(lines(left));r=list(lines(right))
   t,u=[tight(''.join(s for s,_ in x)) for x in (l,r)]
   intended=t
   if 'abstract' in chosen:intended=intended.replace('调研研究表明','调研表明')
   if 'dot' in chosen:
    intended=re.sub(r'(\d)．',r'\1.',intended);u=re.sub(r'(\d)．',r'\1.',u)
    # Tab leaders are drawn with varying numbers of dots.
    intended=re.sub(r'[.·…]{3,}','…',intended);u=re.sub(r'[.·…]{3,}','…',u)
   if intended!=u:reasons.append('文本内容或跨页位置变化')
   if left.rect!=right.rect:reasons.append('纸张大小变化')
   if image_stats(left)!=image_stats(right):reasons.append('图片内容或坐标变化')
   if [x[0] for x in linkset(left)]!=[x[0] for x in linkset(right)]:reasons.append('链接目标变化')
   box=bounds(rendered(left),rendered(right))
   if not box and not reasons:continue
   if box:
    if box[1]>=left.rect.height-72 and 'footer' in chosen:tags.append('页脚')
    elif 'abstract' in chosen and '调研研究表明' in t:tags.append('摘要')
    elif 'dot' in chosen and any(re.match(r'^\d+．',s) for s,_ in l):tags.append('目录标点')
    elif 'date' in chosen and '诚信保证书' in t:tags.append('日期字体')
    else:reasons.append('存在额外版面变化')
   if reasons:result['review'].append('第%d页 · '%i+'、'.join(reasons))
   result['changes'].append(dict(page=i,rect=box,expected=tags,review=reasons))
  return result
def preview(pdf,index,rect=None):
 with fitz.open(pdf) as d:
  validate_pdf(d)
  if not 1<=index<=len(d):raise ValueError('页码超出范围')
  p=d[index-1]
  if rect:
   x,y,r,b=map(float,rect)
   clip=fitz.Rect(x-50,y-36,r+50,b+36)&p.rect
   if clip.is_empty:raise ValueError('无效坐标')
  else:clip=p.rect
  scale=min(3,900/clip.width,1300/clip.height)
  return p.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=clip,alpha=False).tobytes('png')
