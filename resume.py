"""The owner's resume: turns an uploaded file into text for the AI. The file itself isn't kept."""
import io
import os
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

RESUME = Path(__file__).with_name("resume.local.md")  # private: ignored by git
MAX_FILE = 5_000_000   # bytes
MAX_TEXT = 15000       # characters sent to the AI
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"                                   # email
                     r"|(?<![\w/])(?:\+\d|\(?0\d)[\d ()-]{6,}\d"                   # phone
                     r"|(?:https?://)?(?:[\w-]+\.)?(?:linkedin|github)\.com/\S*", re.I)  # profiles, which often hold the name


def read(data):
    """A PDF, Word (.docx) or plain text file -> its text. Raises ValueError if it can't be read."""
    try:
        if data.startswith(b"%PDF"):
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages[:10])
        elif data.startswith(b"PK"):
            text = _word(data)
        else:
            text = data.decode()
    except Exception:  # a broken file can fail in many ways
        raise ValueError("Can't read that file. Use a PDF, .docx or text file") from None
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(" ".join(line.split()) for line in text.splitlines())).strip()
    if len(text) < 100:
        raise ValueError("There's almost no text in that file. A scanned PDF won't work")
    return without_contact(text)[:MAX_TEXT]


def _word(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.getinfo("word/document.xml").file_size > MAX_FILE:
            raise ValueError("too big")
        page = ElementTree.fromstring(z.read("word/document.xml"))
    space = {WORD + "tab": " ", WORD + "br": "\n"}
    return "\n".join("".join(t.text or "" if t.tag == WORD + "t" else space.get(t.tag, "") for t in p.iter()) for p in page.iter(WORD + "p"))


def without_contact(text):
    """Without the email, phone, profile links, or a first line that looks like a name. The owner checks the rest before saving."""
    first, _, rest = text.partition("\n")
    if len(first.split()) <= 4 and not re.search(r"[\d:@]", first):
        text = rest
    lines = []
    for line in text.splitlines():
        cut = CONTACT.sub("", line)
        lines.append(cut if cut == line else re.sub(r"\s*[|·•]\s*(?=[|·•]|$)|^\s*[|·•]\s*", "", cut).strip(" |·•"))  # and the dividers left behind
    return "\n".join(lines).strip()


def get():
    return RESUME.read_text() if RESUME.exists() else ""


def save(text):
    """"" removes it."""
    if not text.strip():
        return RESUME.unlink(missing_ok=True)
    RESUME.write_text(text.strip() + "\n")
    RESUME.chmod(0o600)
    if os.getuid() == 0:  # Docker runs as root: hand the file to whoever owns the folder
        folder = RESUME.parent.stat()
        os.chown(RESUME, folder.st_uid, folder.st_gid)
