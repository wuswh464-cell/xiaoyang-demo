"""Read-only DOCX structure checks. Findings are leads, not a full format verdict.

Derived from useful ideas in 二龙's ac_refcheck.py, ac_cite_check.py,
ac_std_audit.py and ac_extra_checks.py; rewritten without fixed files/pages.
Usage: py -X utf8 audit_docx.py FILE.docx [--output report.json]
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from docx.oxml.ns import qn


def text_of(p):
    return "".join(t.text or "" for t in p.iter(qn("w:t"))).strip()


def in_table(p):
    return any(a.tag == qn("w:tbl") for a in p.iterancestors())


def citations(text):
    numbers = set()
    for inner in re.findall(r"\[([\d,\s\-–]+)\]", text):
        for part in re.split(r"[,，\s]+", inner):
            if not part:
                continue
            m = re.fullmatch(r"(\d+)[-–](\d+)", part)
            if m:
                a, b = map(int, m.groups())
                if 0 < a <= b <= a + 100:
                    numbers.update(range(a, b + 1))
            elif part.isdigit():
                numbers.add(int(part))
    return numbers


def quote_review(value):
    # Remove unambiguous English pairs and book titles before checking Chinese.
    s=re.sub(r'《[^》]*》|"[^"\u4e00-\u9fff\n]*"', '',value)
    if not re.search(r'[\u4e00-\u9fff]',s):return False
    s=re.sub(r"'[^'一-鿿]*'",'',s)
    depth=0
    for c in s:
        if c=='“':depth+=1
        if c=='”':depth-=1
        if depth<0:return True
    return depth!=0 or '"' in s or bool(re.search("'[^']*[一-鿿][^']*'",s))

def audit(path,skip_correspondence=False):
    document = Document(path)
    with ZipFile(path) as archive:
        root = document.element.body
        pars = [(p, text_of(p)) for p in root.iter(qn("w:p")) if not in_table(p)]
        media = [n for n in archive.namelist() if not n.endswith("/") and n.startswith("word/media/")]
    findings = []

    def flag(rule, message, evidence=None, level="review"):
        findings.append({"rule": rule, "level": level, "message": message, "evidence": evidence})

    def mm(x):return None if x is None else x.mm
    for i, section in enumerate(document.sections, 1):
        size = (mm(section.page_width), mm(section.page_height))
        if None in size:
            flag("F02","纸张属性缺失",{"section":i})
        elif not (abs(size[0] - 210) <= 1 and abs(size[1] - 297) <= 1):
            flag("F02", "纸张不是 A4", {"section": i, "mm": size}, "fail")
        values = {"top": mm(section.top_margin), "bottom": mm(section.bottom_margin),
                  "left": mm(section.left_margin), "right": mm(section.right_margin),
                  "header": mm(section.header_distance), "footer": mm(section.footer_distance)}
        expect = {"top": 25, "bottom": 25, "left": 30, "right": 25,
                  "header": 15, "footer": 17.5}
        for key, actual in values.items():
            if actual is None:
                flag("F03",f"第 {i} 节 {key} 属性缺失",{"section":i,"key":key})
            elif abs(actual - expect[key]) > 0.6:
                flag("F03", f"第 {i} 节 {key} 距离偏离标准", {"section":i,"key":key,"actual_mm": round(actual, 2), "expected_mm": expect[key]}, "fail")

    caption_re = re.compile(r"^(图|表|Figure|Table)\s*(\d+\.\d+)(?!\d)")
    captions = {}
    body = []
    refs = []
    zone = "front"
    toc_titles = []
    in_toc=False
    for i, (p, value) in enumerate(pars, 1):
        if value == "参考文献":
            zone = "refs"
        elif value in ("致谢", "附录", "诚信保证书"):
            zone = "tail"
        if not value:
            continue
        if re.sub(r'\s+','',value)=='目录':in_toc=True
        if in_toc and re.match('^一[、.]',value) and not value[-1].isdigit():in_toc=False
        style = p.pPr.pStyle.val if p.pPr is not None and p.pPr.pStyle is not None else ""
        if style.upper().startswith("TOC") or re.search(r'[.…·]{3,}\s*\d+$',value) or (in_toc and next(p.iter(qn('w:tab')),None) is not None and re.search(r'\d+$',value)):
            toc_titles.append(value)
            continue
        cap = caption_re.match(value)
        if cap and not re.match(r'^\s*(?:显示(?!屏|器|面板)|展示了|表明|所示|为|可见|中|是|说明了|反映|给出|shows?\b|illustrates?\b)',value[cap.end():],re.I) and not re.search(r'[。！？；]',value[cap.end():]):
            key = (cap[1], cap[2])
            captions.setdefault(key, []).append(i)
        elif zone != "refs":
            body.append(value)
        if zone == "refs":
            ref = re.match(r"^\s*[\[［](\d+)[\]］]", value)
            if ref:
                refs.append(int(ref[1]))
        if re.match(r"^\d+[．。]\s*[^\s\d]", value) and len(value) < 45 and zone != "refs":
            flag("B04", "疑似三级标题使用全角句点", {"paragraph": i, "text": value[:70]})
        if zone != "refs" and quote_review(value):
            flag("B07", "中文引号疑似直引号或未配对", {"paragraph": i, "text": value[:100]})

    for key, positions in captions.items():
        if len(positions) > 1:
            flag("C03/C07", "图表编号重复", {"caption": key, "paragraphs": positions})
        other = ("Figure" if key[0] == "图" else "Table", key[1]) if key[0] in ("图", "表") else None
        if other and other not in captions:
            flag("C03/C07", "中文图表题缺少匹配的英文题", {"caption": key})
    # Figure/table mentions are not a blanket requirement in the authoritative
    # format files. Do not report their absence as a format deviation.
    if refs:
        expected = list(range(1, len(refs) + 1))
        if refs != expected:
            flag("D03", "参考文献序号不连续或重复", {"found": refs[:100]}, "fail")
        if not skip_correspondence:
            cited = citations("\n".join(body))
            missing = sorted(cited - set(refs))
            if missing:
                flag("D03", "正文引用编号在文献表中未找到", {"numbers": missing}, "fail")
            uncited = sorted(set(refs) - cited)
            if uncited:
                flag("D03", "文献表条目可能未在正文引用", {"numbers": uncited})
    
    return {"file": str(path), "method": "read-only OOXML / python-docx",
            "scope": "仅检查明确可解析的结构；字体有效值、实际分页、图像来源、纸本装订须另查",
            "inventory": {"sections": len(document.sections), "paragraphs": len(pars),
                          "tables": len(document.tables), "media_files": len(media),
                          "captions": dict(Counter(k[0] for k in captions)),
                          "reference_entries": len(refs), "toc_entries_detected": len(toc_titles)},
            "findings": findings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--skip-correspondence",action="store_true")
    args = parser.parse_args()
    result = audit(args.file,args.skip_correspondence)
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output)
