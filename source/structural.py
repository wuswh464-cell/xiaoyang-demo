"""Keep the original XML structure and text unless selected actions authorize a difference."""
import io
from zipfile import ZipFile
from lxml import etree
from docx.oxml.ns import qn
from copy import deepcopy

def verify_structure(before,after,selected,targets):
    with ZipFile(io.BytesIO(before)) as old, ZipFile(io.BytesIO(after)) as new:
        if old.namelist()!=new.namelist():
            raise ValueError('部件清单发生变化')
        for part in old.namelist():
            original,updated=old.read(part),new.read(part)
            if original==updated:
                continue
            if part not in targets:
                raise ValueError('未授权的部件变化')
            left,right=map(etree.fromstring,(original,updated))
            # Strip only authorized property attributes, preserving every other element.
            allowed={}
            if part.startswith('word/footer') and 'footer' in selected:
                allowed={'ind':{'firstLine','firstLineChars','left','right','hanging','hangingChars','leftChars','rightChars'}}
            elif part=='word/document.xml':
                for action in selected:
                    if action=='date':allowed.setdefault('rFonts',set()).update(('ascii','hAnsi','asciiTheme','hAnsiTheme','eastAsia','hint'))
                    if action.startswith('style_'):
                        for tag,attrs in {'jc':['val'],'ind':['firstLine','firstLineChars','hanging','hangingChars'],'spacing':['line','lineRule'],'rFonts':['ascii','asciiTheme','eastAsia','eastAsiaTheme'],'sz':['val'],'b':['val']}.items():
                            allowed.setdefault(tag,set()).update(attrs)
            else:
                raise ValueError('未授权的 XML 部件')
            old_text=list(left.iter(qn('w:t')))
            new_text=list(right.iter(qn('w:t')))
            if len(old_text)!=len(new_text):raise ValueError('文字节点数变化')
            for a,b in zip(old_text,new_text):
                if a.text==b.text:continue
                options=[]
                if 'abstract' in selected:options.append((a.text or '').replace('调研研究表明','调研表明'))
                if selected & {'dot','style_B04-02'}:options.append((a.text or '').replace('．','.',1))
                if b.text not in options:raise ValueError('未授权文字变化')
                b.text=a.text
            for tree in (left,right):
                for tag,attrs in allowed.items():
                    for node in list(tree.iter(qn('w:'+tag))):
                        for name in attrs:node.attrib.pop(qn('w:'+name),None)
                        if not node.attrib and not len(node):node.getparent().remove(node)
                for tag in ('rPr','pPr'):
                    for node in list(tree.iter(qn('w:'+tag))):
                        if not len(node) and not node.attrib:node.getparent().remove(node)
            if etree.tostring(left,method='c14n')!=etree.tostring(right,method='c14n'):
                raise ValueError('检测到修复范围以外的结构变化')
