"""Read-only export by a dedicated Word instance, on explicit user choice."""
from pathlib import Path
import sys,os,subprocess,re
from zipfile import ZipFile
from lxml import etree as E
def export(src):
 if sys.platform!='win32':raise ValueError('自动排版仅支持已安装 Word 的 Windows 电脑，请手动附上 PDF。')
 with ZipFile(src) as z:
  for name in z.namelist():
   if name.startswith(('word/embeddings/','word/activeX/')):raise ValueError('文档含嵌入对象，请手动附上 PDF。')
   if name.endswith('.rels'):
    for rel in E.fromstring(z.read(name)):
     if rel.get('TargetMode')=='External' and not rel.get('Type','').endswith('/hyperlink'):
      raise ValueError('文档存在外链图片或外部模板，请在 Word 确认后手动附上 PDF。')
   elif name.startswith('word/') and name.endswith('.xml') and b'instr' in z.read(name):
    fields=''.join(n.text or '' for n in E.fromstring(z.read(name)).iter() if isinstance(n.tag,str) and n.tag.endswith('}instrText'))
    if re.search(r'\b(?:DDE(?:AUTO)?|INCLUDE(?:TEXT|PICTURE)?|LINK|DATABASE)\b',fields,re.I):raise ValueError('存在需人工确认的外部域，请手动附上 PDF。')
 return invoke(src,'.pdf')
def legacy(src):
 if sys.platform!='win32':raise ValueError('转换需要本机 Word。')
 import pythoncom
 pythoncom.CoInitialize()
 try:
  store=pythoncom.StgOpenStorage(str(src.resolve()),None,16)
  try:
   names={r[0] for r in store.EnumElements()}
   allowed={'Data','WordDocument','0Table','1Table','\x01CompObj','\x05SummaryInformation','\x05DocumentSummaryInformation'}
   if not names<=allowed or 'WordDocument' not in names or not names&{'0Table','1Table'}:
    raise ValueError('旧稿包含宏、嵌入对象或无法确认的内容，请在 Word 检查后另存为 DOCX。')
   stream=store.OpenStream('WordDocument',None,16)
   raw=stream.Read(150*1024*1024)
   del stream
   if len(raw)<32 or raw[:2]!=b'\xec\xa5' or int.from_bytes(raw[10:12],'little')&0x8101:raise ValueError('旧稿加密或格式不受支持，请手动另存为 DOCX。')
   for text in [raw.decode('utf-16-le',errors='ignore'),raw.decode('latin1')]:
    if re.search(r'\b(?:DDE(?:AUTO)?|INCLUDE(?:TEXT|PICTURE)?|LINK|DATABASE)\s',text,re.I):
     raise ValueError('旧稿含外部域，请在 Word 核实后另存为 DOCX。')
  finally:del store
 finally:pythoncom.CoUninitialize()
 return invoke(src,'.docx')
def invoke(src,suffix):
 try:
  result=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),str(src.resolve())],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=100,creationflags=subprocess.CREATE_NO_WINDOW)
 except subprocess.TimeoutExpired:raise ValueError('Word 排版超时，请手动导出同版 PDF。')
 if result.returncode or not src.with_suffix(suffix).exists():raise ValueError('Word 导出失败，请确认已安装 Microsoft Word，或直接附上 PDF。')
 return src.with_suffix(suffix)
def render(src):
 import win32com.client
 word=win32com.client.DispatchEx('Word.Application')
 try:
  word.Visible=False;word.DisplayAlerts=0;word.AutomationSecurity=3
  previous_update_links=word.Options.UpdateLinksAtOpen
  try:
   word.Options.UpdateLinksAtOpen=False
   doc=word.Documents.Open(str(src),False,True,False)
   try:
    if src.suffix=='.doc':
     if doc.HasVBProject or doc.InlineShapes.Count>500:raise ValueError('无法转换')
     doc.SaveAs2(FileName=str(src.with_suffix('.docx')),FileFormat=12,AddToRecentFiles=False)
     return
    doc.Repaginate()
    doc.ExportAsFixedFormat(str(src.with_suffix('.pdf')),17)
   finally:doc.Close(0)
  finally:word.Options.UpdateLinksAtOpen=previous_update_links
 finally:word.Quit(0)
if __name__=='__main__':render(Path(sys.argv[1]))
