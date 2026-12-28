"""Read-only structural observations for the school template."""
from collections import Counter, defaultdict
import re
from docx.oxml.ns import qn

LABELS = ('所属学院','专业','班级','学号','姓名','指导教师单位','指导教师姓名','指导教师职称','完成日期')
SECTION = re.compile(r'^([一二三四五六七八九十]+)、\s*([^\t。；]{1,48})$')
HAN = re.compile(r'[\u3400-\u9fff]')
TERM = re.compile(r'[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*')

def compact(text):
    return ''.join(text.split())

def cover_fields(document):
    """Two distinct OOXML cells in a recognised cover table."""
    if not document.tables:
        return {}
    rows = defaultdict(list)
    for number, row in enumerate(document.tables[0].rows, 1):
        cells = list({cell._tc: cell for cell in row.cells}.values())
        if len(cells) != 2:
            continue
        label = compact(cells[0].text)
        if label in LABELS:
            value = compact(cells[1].text)
            has_value = bool(value.strip('：:_＿-')) and value not in LABELS
            rows[label].append(dict(row=number, filled=has_value))
    if not {'姓名','学号'} <= rows.keys() or len(rows) < 5:
        return {}
    results = {}
    for index,label in enumerate(LABELS,1):
        matches = rows[label]
        passed = len(matches) == 1 and matches[0]['filled']
        results[f'A02-{index:02d}'] = ('通过' if passed else '待核',
            dict(table=1, label=label, matches=matches, scope='可识别的标签与非空值，身份事实需人工核对'))
    return results

def reference_numbers(document):
    lines = document.paragraphs
    starts = [i for i,p in enumerate(lines) if compact(p.text)=='参考文献']
    if len(starts)!=1:
        return {},{}
    refs = []
    for i in range(starts[0]+1,len(lines)):
        p = lines[i]
        text = p.text.strip()
        if compact(text) in ('致谢','附录','注释','诚信保证书') or re.fullmatch(r'附录\s*[A-Z一二三\d]',text):
            break
        if not text:
            continue
        match = re.match(r'^[\[［(（]([^\]］)）]{1,8})[\]］)）]',text)
        protected = any(p._p.find('.//'+qn('w:'+k)) is not None for k in ('numPr','fldChar','instrText'))
        refs.append(dict(paragraph=i+1, token=match[0] if match and not protected else None, ordinal=match[1] if match and not protected else None))
    if not refs:
        return {},{}
    result = {}
    for key,pattern,field in [('D03-02',r'\[.*\]','token'),('D03-03',r'[0-9]+','ordinal')]:
        uncertain=[r['paragraph'] for r in refs if r[field] is None]
        bad=[r for r in refs if r[field] is not None and not re.fullmatch(pattern,r[field])]
        result[key]=('待核' if uncertain or bad else '通过',dict(recognised=len(refs)-len(uncertain),unresolved=uncertain,examples=bad[:16] or refs[:1]))
    numbers=[int(r['ordinal']) for r in refs if r['ordinal'] and re.fullmatch('[0-9]+',r['ordinal'])]
    summary=dict(duplicates=[n for n,c in Counter(numbers).items() if c>1],numbered=len(numbers),paragraphs=len(refs))
    if len(numbers)==len(refs):
        summary['sequence_discrepancies']=[r['paragraph'] for expected,(r,n) in enumerate(zip(refs,numbers),1) if n!=expected]
    return result,summary

def chapter_counts(document):
    """Report two counts only if the chapter boundaries are unique and ordered."""
    paragraphs=document.paragraphs
    heads=defaultdict(list)
    for index,p in enumerate(paragraphs):
        text=p.text.strip()
        m=SECTION.fullmatch(text)
        if m and not re.search(r'[.…·]{2,}|\d$',text):
            heads[m[1]].append(index)
    if any(len(heads[n])!=1 for n in '三四五六'):
        return dict(status='待核',reason='第三至第六章边界未唯一识别')
    indices=[heads[n][0] for n in '三四五六']
    if indices!=sorted(indices):
        return dict(status='待核',reason='章序不一致')
    totals=[]
    for n,a,b in zip('三四五',indices,indices[1:]):
        fragments=[]
        for p in paragraphs[a+1:b]:
            t=p.text.strip()
            if not t or re.match(r'^(?:[（(][一二三四五六七八九十]+[）)]|\d+[.．]\s*[^\d]|(?:图|表|Figure|Table)\s*\d+[.．]\d+|注[：:]|来源[：:]|图源[：:]|资料来源[：:])',t):
                continue
            fragments.append(t)
        text='\n'.join(fragments)
        han=len(HAN.findall(text))
        totals.append(dict(chapter=n,start_paragraph=a+1,end_paragraph=b,han=han,han_and_terms=han+len(TERM.findall(text))))
    return dict(status='统计',chapters=totals,han=sum(x['han'] for x in totals),han_and_terms=sum(x['han_and_terms'] for x in totals),scope='仅计主文档普通段落；按已识别格式排除标题、题注与来源说明，表格与脚注未计。两种口径分别为汉字数、汉字加英文或数字词数。')

def enrich(document,data):
    results=cover_fields(document)
    ref,summary=reference_numbers(document)
    results.update(ref)
    lookup={item['id']:item for item in data['items']}
    for key,(status,proof) in results.items():
        lookup[key].update(status=status,evidence=proof,method='已识别封面与文献段落')
    data['chapter_counts']=chapter_counts(document)
    data['reference_numbering']=summary
