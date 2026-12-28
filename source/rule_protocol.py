"""跨学校规则包的最小安全协议。只解释已登记的比较操作。"""
from hashlib import sha256
import json

OPERATORS = {"equals", "in", "greater_equal", "less_equal", "between", "exists"}
PROPERTIES = {"font.eastAsia", "font.ascii", "font.sizePt", "paragraph.lineSpacing",
              "paragraph.firstLineChars", "page.widthMm", "page.heightMm",
              "page.marginTopMm", "page.marginBottomMm", "text.wordCount", "object.exists"}
TARGETS = {"BODY", "COVER", "ABSTRACT_CN", "ABSTRACT_EN", "TOC",
           "HEADING_1", "HEADING_2", "HEADING_3", "FIGURE_CAPTION",
           "TABLE_CAPTION", "REFERENCE", "CHAPTER_GROUP"}
EXECUTABLE_PAGE_PROPERTIES = {"page.widthMm", "page.heightMm", "page.marginTopMm", "page.marginBottomMm"}


def validate_package(package):
    if not isinstance(package, dict) or package.get("schema") != "xiaoyang-rules-1":
        raise ValueError("规则包协议版本无效")
    identity = package.get("identity")
    if not isinstance(identity, dict) or not all(isinstance(v, str) and len(v) < 200 for v in identity.values()):
        raise ValueError("规则包身份字段无效")
    rules = package.get("rules")
    if not isinstance(rules, list) or len(rules) > 5000:
        raise ValueError("规则条数无效")
    seen = set()
    for rule in rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str) or rule["id"] in seen:
            raise ValueError("规则编号无效或重复")
        seen.add(rule["id"])
        if rule.get("target") not in TARGETS or rule.get("property") not in PROPERTIES or rule.get("operator") not in OPERATORS:
            raise ValueError("规则引用了未知检测能力")
        if rule.get("status") != "confirmed" or not rule.get("source"):
            raise ValueError("规则尚未确认或缺少来源")
        if rule["property"] in EXECUTABLE_PAGE_PROPERTIES and rule["target"] != "BODY":
            raise ValueError("页面规则目标无效")
        expected = rule.get("expected")
        if rule["operator"] in {"in", "between"}:
            if not isinstance(expected, list) or not 1 <= len(expected) <= 20 or (rule["operator"] == "between" and len(expected) != 2):
                raise ValueError("规则期望值无效")
        elif not isinstance(expected, (str, int, float, bool)):
            raise ValueError("规则期望值无效")
    return True


def package_digest(package):
    validate_package(package)
    return sha256(json.dumps(package, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


def evaluate(actual, rule):
    """实际属性缺失一律待核，不按通过处理。"""
    if actual is None:
        return "REVIEW"
    expected = rule["expected"]
    operator = rule["operator"]
    try:
        verdict = {"equals": lambda: actual == expected,
                   "in": lambda: actual in expected,
                   "greater_equal": lambda: actual >= expected,
                   "less_equal": lambda: actual <= expected,
                   "between": lambda: len(expected) == 2 and expected[0] <= actual <= expected[1],
                   "exists": lambda: bool(actual) == bool(expected)}[operator]()
    except (TypeError, KeyError):
        return "REVIEW"
    return "PASS" if verdict else "FAIL"
