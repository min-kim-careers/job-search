"""The owner's resume: the Word file they gave, and a copy of it reworded for one job. Python's own library is enough, as a Word file is zipped XML. Only reading a PDF needs a package.
Everything above the first heading (name, contact details) stays on this computer: it is never in what the AI gets. Nor are contact details lower down, as in a resume with a side column."""
import hashlib
import io
import re
import resource
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from xml.dom import minidom
from xml.parsers.expat import ExpatError
from xml.sax.saxutils import escape

FILE = Path(__file__).with_name("resume.local.docx")  # private, ignored by git
PART = "word/document.xml"


def _open(data):
    doc = minidom.parseString(zipfile.ZipFile(io.BytesIO(data)).read(PART))
    return doc, [n for n in doc.getElementsByTagName("w:body")[0].childNodes if n.nodeName == "w:p"]


def _texts(p):
    return [t for t in p.getElementsByTagName("w:t") if t.firstChild]


def _text(p):
    return "".join(n.firstChild.data if n.nodeName == "w:t" and n.firstChild else "\t" if n.nodeName == "w:tab" and n.parentNode.nodeName == "w:r" else "" for n in p.getElementsByTagName("*")).strip()


CONTACT = re.compile(r"\S@\S+\.\w|(\+\d|\(?\b0\d)[\d ()-]{6,}\d|linkedin\.com/in/", re.I)


def lines(data):
    """What is under the headings: [{"n": its place in the file, "kind", "text"}]. Kinds that can change: summary, bullet, skills (its items) and project (its place)."""
    found, section = [], ""
    for n, p in enumerate(_open(data)[1]):
        text, style = _text(p), "".join(s.getAttribute("w:val") for s in p.getElementsByTagName("w:pStyle"))
        if not text:
            continue
        heading = style.startswith("Heading")
        if heading and not section and not HEADING.fullmatch(text.rstrip(":")) and not any(map(_text, _open(data)[1][:n])):
            continue  # the first line is the name, even if it's styled as a heading
        section = text.lower() if heading else section
        if not section or re.match("contact|personal details", section) or CONTACT.search(text):
            continue
        if heading:
            kind = "heading"
        elif p.getElementsByTagName("w:numPr") or style.startswith("ListBullet"):
            kind = "other" if p.getElementsByTagName("w:hyperlink") else "bullet"
        elif re.search("summary|profile|about", section):
            kind = "summary"
        elif "skill" in section and re.search(r"[\t:]", text) and _texts(p)[-1].firstChild.data.count(",") > 1:
            kind = "skills"
        else:
            kind = "project" if "project" in section else "other"
        found.append({"n": n, "kind": kind, "text": text})
    return found


def items(line):
    """A skills line without its label: ["Python", "Java"]."""
    return [i.strip() for i in re.split(r"[\t:]", line["text"])[-1].split(",")]


HEADING = re.compile(r"((professional|career|personal|executive) )?(summary|profile)|about( me)?|((work|professional|relevant) )?(experience|history)|employment( history)?|((personal|key|selected|software) )?projects"
                     r"|education( (and|&) .{0,30})?|((technical|key|core) )?skills( (and|&) .{0,30})?|certifications?|certificates|awards|volunteering|languages|interests|referees|references|contact( details| information| me)?|personal details", re.I)
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml"


def from_text(text):
    """Pasted text -> a plain Word file. Headings are known by their usual names, and lines that were wrapped are joined again."""
    found, section = [], ""
    for raw in re.sub(r"[^\t\n -\uffff]|[\ufffe\uffff]", "", text.replace("\r", "")).split("\n"):
        line = raw.strip()
        marked = re.match(r"[•●▪◦‣·*–-]\s*(?=\S)", line)
        if not line:
            continue
        if HEADING.fullmatch(line.rstrip(":")):
            section = line.lower()
            found.append(["Heading1", line.rstrip(":").capitalize() if line.isupper() else line.rstrip(":")])
        elif marked:
            found.append(["ListBullet", line[marked.end():]])
        elif found and found[-1][0] == "ListBullet" and not re.search(r"[.!?]$", found[-1][1]) and (line[0].islower() or len(found[-1][1]) > 75):
            found[-1][1] += " " + line
        elif re.search("experience|history|employment|project", section) and len(line) > 50 and line.endswith("."):  # a bullet whose dot wasn't copied
            found.append(["ListBullet", line])
        else:
            found.append(["" if found else "Title", line])
    if not section:
        raise ValueError("Couldn't find headings like Experience or Skills in that. Paste the whole resume")
    body = "".join(f'<w:p><w:pPr><w:pStyle w:val="{style or "Normal"}"/></w:pPr>' + "<w:r><w:tab/></w:r>".join(f'<w:r><w:t xml:space="preserve">{escape(bit)}</w:t></w:r>' for bit in line.split("\t")) + "</w:p>" for style, line in found)
    font = '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
    style = lambda name, para, run: f'<w:style w:type="paragraph" w:styleId="{name.replace(" ", "")}"><w:name w:val="{name}"/><w:pPr>{para}</w:pPr><w:rPr>{font}{run}</w:rPr></w:style>'
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            + "".join(f'<Override PartName="/word/{part}.xml" ContentType="{TYPE}.{kind}+xml"/>' for part, kind in (("document", "document.main"), ("styles", "styles"), ("numbering", "numbering"))) + "</Types>",
        "_rels/.rels": f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="{REL}/officeDocument" Target="{PART}"/></Relationships>',
        "word/_rels/document.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="{part}" Type="{REL}/{part}" Target="{part}.xml"/>' for part in ("styles", "numbering")) + "</Relationships>",
        "word/styles.xml": f'<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr>{font}<w:sz w:val="20"/><w:lang w:val="en-AU"/></w:rPr></w:rPrDefault></w:docDefaults>'
            + style("Normal", '<w:spacing w:after="20"/>', "") + style("Title", '<w:spacing w:after="40"/>', '<w:b/><w:sz w:val="36"/>')
            + style("Heading 1", '<w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="808080"/></w:pBdr><w:spacing w:before="120" w:after="40"/><w:outlineLvl w:val="0"/>', '<w:b/><w:sz w:val="24"/>')
            + style("List Bullet", '<w:numPr><w:numId w:val="1"/></w:numPr><w:spacing w:after="0"/>', "") + "</w:styles>",
        "word/numbering.xml": f'<w:numbering {W}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="284" w:hanging="227"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>',
        PART: f'<w:document {W}><w:body>{body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="720" w:right="1000" w:bottom="720" w:left="1000" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr></w:body></w:document>'}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new_file:
        for name, xml in files.items():
            new_file.writestr(name, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + xml)
    return out.getvalue()


def from_pdf(data):
    """The text in a PDF, for the owner to check before it's saved. It's read in a separate process with limits and no keys, as a broken PDF can use up all the memory or never finish."""
    help_ = "Choose a Word file or paste the text instead"
    try:
        done = subprocess.run([sys.executable, __file__], input=data, capture_output=True, timeout=30, env={})
    except subprocess.TimeoutExpired:
        raise ValueError(f"That PDF took too long to read. {help_}") from None
    if done.returncode == 3:
        raise ValueError(f"That PDF has a password. {help_}")
    if done.returncode:
        raise ValueError(f"Couldn't read that PDF. {help_}")
    text = tidy(done.stdout.decode())
    if len(re.findall(r"\w", text)) < 100:
        raise ValueError(f"There's no text in that PDF, so it's probably a scan or a picture. {help_}")
    if len(text) > 30000:
        raise ValueError(f"That PDF is too long to be a resume. {help_}")
    return text


def tidy(text):
    """Text from a PDF with its bullets as • and its wrapped lines joined again."""
    for was, now in {"\uf0b7": "•", "\uf0a7": "•", "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u00a0": " ", "\u200b": ""}.items():
        text = text.replace(was, now)
    text = re.sub(r"(?m)^[ \t]*[•●▪◦‣]\s*", "• ", text)  # some PDFs have the dot on its own line
    found = []
    rows = [" ".join(row.split()) for row in text.split("\n")]
    wide = max(map(len, rows)) * 0.7
    was = ""  # the row before, as it was in the PDF
    for row in rows:
        if not row or re.fullmatch(r"(page )?\d{1,2}( (of|/) \d{1,2})?", row, re.I):
            continue
        starts = re.match(r"•|[\w &/]{2,30}:", row) or HEADING.fullmatch(row)
        if found and not starts and len(was) > wide and not re.search(r"[.!?:]$|(\d{4}|present|current)\)?$", was, re.I):
            found[-1] += " " + row
        else:
            found.append(row)
        was = row
    if not any(row.startswith("•") for row in found):  # some PDFs draw their dots, so they aren't in the text
        section = ""
        for n, row in enumerate(found):
            section = row.lower() if HEADING.fullmatch(row) else section
            if re.search("experience|history|employment|project", section) and row.endswith("."):
                found[n] = "• " + row
    return "\n".join(found)


def read(data):
    """A resume, as a Word file or its text -> (the Word file, its text for the AI, without the name and contact details). Saves nothing."""
    if data[:5] == b"%PDF-":
        raise ValueError("That's a PDF. Read its text first (POST /api/cv/pdf), check it, then save the text")
    if data[:2] != b"PK":
        try:
            data = from_text(data.decode())
        except UnicodeDecodeError:
            raise ValueError("That isn't a Word file (.docx). You can paste the text instead") from None
    try:
        found, top = lines(data), [_text(p) for p in _open(data)[1][:6]]
    except (zipfile.BadZipFile, KeyError, IndexError, ExpatError):
        raise ValueError("That isn't a Word file (.docx). You can paste the text instead") from None
    if sum(line["kind"] == "bullet" for line in found) < 3:
        raise ValueError("Couldn't read that resume. It needs headings like Experience, and bullet points (•) under the jobs")
    rights = [bit.strip() for text in top for bit in re.split(r"[|·•\t]", text) if re.fullmatch(r"\s*[A-Za-z ]{0,25}(citizen|permanent resident)\s*", bit, re.I)][:1]
    return data, "\n".join(rights + [("• " if line["kind"] == "bullet" else "") + line["text"].replace("\t", " ") for line in found])


def save(data):
    """Keep this as the resume: a Word file, or its text. Returns its text for the AI."""
    data, text = read(data)
    FILE.touch(0o600)  # it has contact details
    FILE.write_bytes(data)
    return text


def key(data):
    return hashlib.sha256(data).hexdigest()[:16]


def order(found, projects, first):
    """New places for whole projects, and for the lines under each job. Only what moves: [[n, ...], ...]"""
    blocks, runs, inside = {}, [], None
    for line in found:
        if line["kind"] in ("project", "heading"):
            inside = line["n"] if line["kind"] == "project" else None
        if inside is not None:
            blocks.setdefault(inside, []).append(line["n"])
        elif line["kind"] == "bullet":
            if runs and runs[-1][-1] == line["n"] - 1:
                runs[-1].append(line["n"])
            else:
                runs.append([line["n"]])
    place = {n: i for i, n in reversed(list(enumerate(first)))}
    moves = [new for run in runs if (new := sorted(run, key=lambda n: place.get(n, 99))) != run]
    if sorted(projects) == sorted(blocks) and projects != list(blocks):
        moves.append([n for p in projects for n in blocks[p]])
    return moves


def build(made):
    """The Word file with the changes in it. made: what judge.cv() returned."""
    data = FILE.read_bytes() if FILE.exists() else b""
    if key(data) != made["file"]:
        raise ValueError("Your resume has changed since then. Write it again")
    doc, paragraphs = _open(data)
    kinds = {line["n"]: line["kind"] for line in lines(data)}
    for n, text in made["text"].items():
        first, *rest = _texts(paragraphs[int(n)])[-1 if kinds[int(n)] == "skills" else 0:]
        label = re.match(r"(.*[\t:])?\s*", first.firstChild.data)[0] if kinds[int(n)] == "skills" else ""
        first.setAttribute("xml:space", "preserve")
        first.firstChild.data = label + text
        for t in rest:
            t.firstChild.data = ""
    for new in made["order"]:
        body, after = paragraphs[new[0]].parentNode, paragraphs[max(new)].nextSibling
        for n in new:
            body.insertBefore(paragraphs[n], after)  # takes it out of its old place too
    return _packed(data, doc)


def _packed(data, doc):
    """The Word file again, with this as its text."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new_file:
        for entry in old.infolist():
            new_file.writestr(entry, doc.toxml(encoding="UTF-8", standalone=True) if entry.filename == PART else old.read(entry.filename))
    return out.getvalue()


def letter(text):
    """A cover letter as a Word file that matches the resume: the same top part and font, then the letter."""
    data = FILE.read_bytes()
    doc, paragraphs = _open(data)
    start = next(line["n"] for line in lines(data) if line["kind"] == "heading")
    model = next(line["n"] for line in sorted(lines(data), key=lambda line: line["kind"] != "summary") if line["kind"] in ("summary", "bullet"))  # ordinary writing, not a bold job title
    plain = next((r for r in paragraphs[model].getElementsByTagName("w:rPr") if r.parentNode.nodeName == "w:r"), None)
    body = paragraphs[start].parentNode
    end = next((n for n in body.childNodes if n.nodeName == "w:sectPr"), None)
    for n in list(body.childNodes)[list(body.childNodes).index(paragraphs[start]):]:
        if n is not end:
            body.removeChild(n)

    def make(tag, parent, **attributes):
        node = doc.createElement(tag)
        for key_, value in attributes.items():
            node.setAttribute("w:" + key_, value)
        return parent.appendChild(node)
    said = [" ".join(p.split()) for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    for n, part in enumerate([*said, "Thanks,", name()]):
        p = doc.createElement("w:p")
        body.insertBefore(p, end)
        make("w:spacing", make("w:pPr", p), before="240" if n == 0 else "0", after="0" if part == "Thanks," else "160", line="276", lineRule="auto")
        run = make("w:r", p)
        if plain:
            run.appendChild(plain.cloneNode(True))
        make("w:t", run).appendChild(doc.createTextNode(part))
    return _packed(data, doc)


def pdf(data):
    """The Word file as a PDF, made by the pdf container. Raises OSError if it isn't running."""
    edge = "--cv-file-edge"
    body = f'--{edge}\r\nContent-Disposition: form-data; name="files"; filename="file.docx"\r\n\r\n'.encode() + data + f"\r\n--{edge}--\r\n".encode()
    request = urllib.request.Request("http://pdf:3000/forms/libreoffice/convert", body, {"Content-Type": f"multipart/form-data; boundary={edge}"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.read()


def name():
    """The top line of the resume, for the file's name."""
    return re.sub(r"[^\w' -]", "", _text(_open(FILE.read_bytes())[1][0]))[:60] or "My"


if __name__ == "__main__":  # from_pdf() runs this: a PDF in, its text out
    resource.setrlimit(resource.RLIMIT_AS, (1_000_000_000, 1_000_000_000))
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    from pypdf import PdfReader
    pdf_ = PdfReader(io.BytesIO(sys.stdin.buffer.read()))
    if pdf_.is_encrypted and not pdf_.decrypt(""):
        sys.exit(3)
    sys.stdout.buffer.write("\n".join(page.extract_text() for page in pdf_.pages).encode("utf-8", "ignore"))
