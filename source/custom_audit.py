"""已确认自定义规则的首批执行器。仅处理所有分节的页面尺寸与上下边距。"""
import hashlib
from docx import Document
from engine import validate
from rule_protocol import validate_package, package_digest, evaluate, EXECUTABLE_PAGE_PROPERTIES
from standards import _load

PROPERTIES = {
    "page.widthMm": "page_width", "page.heightMm": "page_height",
    "page.marginTopMm": "top_margin", "page.marginBottomMm": "bottom_margin",
}


def audit(path, package):
    validate_package(package)
    if not package["rules"]:
        raise ValueError("请先确认至少一条页面规则")
    cache = _load()
    for rule in package["rules"]:
        if rule["property"] not in EXECUTABLE_PAGE_PROPERTIES or rule["operator"] != "equals":
            raise ValueError("当前自定义审核只支持页面尺寸和上下边距的等于判断")
        source = rule["source"]
        if not isinstance(source, dict):
            raise ValueError("规则来源无效")
        record = cache.get("extract-v2:" + str(source.get("sha256", "")))
        if not record or not any(x["line"] == source.get("line") and x["text"] == source.get("text") for x in record["candidateClauses"]):
            raise ValueError("规则来源不属于本机已提取的标准文件")
        value = rule["expected"]
        if not isinstance(value, (float, int)) or isinstance(value, bool) or not 0 < value < 1000:
            raise ValueError("页面要求数值无效")
    doc = Document(path)
    findings = []
    for rule in package["rules"]:
        for index, section in enumerate(doc.sections, 1):
            length = getattr(section, PROPERTIES[rule["property"]])
            actual = round(length.mm, 2) if length is not None else None
            expected = float(rule["expected"])
            if actual is None:
                state = "REVIEW"
            else:
                state = "PASS" if abs(actual - expected) <= 0.2 else "FAIL"
            findings.append({"ruleId": rule["id"], "section": index,
                             "property": rule["property"], "actualMm": actual,
                             "expectedMm": expected, "status": state,
                             "source": rule["source"]})
    return {"kind": "custom-page-audit", "packageHash": package_digest(package),
            "inputHash": hashlib.sha256(path.read_bytes()).hexdigest(),
            "scope": "仅核对已确认的页面尺寸与上下边距，逐分节检查",
            "findings": findings}
