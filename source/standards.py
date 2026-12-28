"""本机标准文件登记和保守提取。上传材料不会自动成为可执行规则。"""
import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

from docx import Document
import pymupdf

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / "标准缓存.json"
MAX_BYTES = 25 * 1024 * 1024
MAX_TEXT = 500_000


def _load():
    if not CACHE.exists():
        return {}
    data = json.loads(CACHE.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _save(data):
    temp = CACHE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(CACHE)


def inspect(name, raw):
    """返回可追溯的候选条款，绝不把它们算作已确认格式规则。"""
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("标准文件必须小于 25 MB")
    suffix = Path(name).suffix.lower()
    if suffix not in (".docx", ".pdf"):
        raise ValueError("标准文件目前支持 DOCX 和 PDF")
    digest = hashlib.sha256(raw).hexdigest()
    cache = _load()
    key = "extract-v2:" + digest
    if key in cache:
        return {**cache[key], "name": name, "cached": True}
    if suffix == ".docx":
        with ZipFile(io.BytesIO(raw)) as archive:
            members = archive.infolist()
            if len(members) > 5000 or sum(x.file_size for x in members) > 150 * 1024 * 1024:
                raise ValueError("标准文件解压后过大")
            if any("vbaProject" in x.filename or x.filename.endswith(".bin") for x in members):
                raise ValueError("标准文件包含不支持的嵌入内容")
        doc = Document(io.BytesIO(raw))
        lines = [p.text.strip() for p in doc.paragraphs]
        for table in doc.tables:
            lines.extend(" ".join(c.text.strip() for c in row.cells) for row in table.rows)
    else:
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            if doc.needs_pass or len(doc) > 200:
                raise ValueError("标准 PDF 已加密或超过 200 页")
            lines = [line.strip() for page in doc for line in page.get_text().splitlines()]
    text = "\n".join(lines)
    if len(text) > MAX_TEXT:
        raise ValueError("标准文件文字过多")
    cue = re.compile(r"字体|字号|行距|边距|页面尺寸|页宽|页高|缩进|摘要|目录|参考文献|页码|题注|字数|封面|装订|纸张")
    clauses = [{"line": i, "text": line[:300]} for i, line in enumerate(lines, 1) if cue.search(line)][:200]
    record = {"sha256": digest, "type": suffix, "candidateClauses": clauses,
              "confirmedRules": 0, "status": "待确认", "extractorVersion": "extract-v2"}
    cache[key] = record
    _save(cache)
    return {**record, "name": name, "cached": False}
