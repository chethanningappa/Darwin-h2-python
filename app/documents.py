"""Read claim documents (.txt, .pdf, .docx) and pull out labelled claim details.

Scanned pages are read with Tesseract when it is installed. A person must confirm every value. Document text is only searched for labels; it is never followed
as instructions. Without Tesseract, scans are handed to a person.
"""
import hashlib, io, re, zipfile
from collections import defaultdict
import pandas as pd
from .agents import Result, execute
from .core import COLS, OPTIONAL, REQUIRED

MAX_BYTES, MAX_PAGES, MAX_TEXT = 10_000_000, 50, 500_000
TYPES = ['txt', 'pdf', 'docx']
_ID = r'([A-Za-z0-9][A-Za-z0-9_/-]*)'
_DATE = r'(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})'
_REF = r'\s*(?:id|no\.?|number|code|ref(?:erence)?)\s*[:#=\-|]*\s*'
LABELS = {
    'claim_id': r'\bclaim' + _REF + _ID,
    'claimant_id': r'\b(?:claimant|patient|member|insured)' + _REF + _ID,
    'provider_id': r'\b(?:provider|hospital|clinic)' + _REF + _ID,
    'doctor_id': r'\b(?:doctor|physician|surgeon)' + _REF + _ID,
    'witness_id': r'\bwitness' + _REF + _ID,
    'amount': r'\b(?:claim(?:ed)? amount|total amount|amount claimed|grand total|net payable|total bill)\s*[:=|]*\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)',
    'claim_date': r'\b(?:claim date|date of claim)\s*[:=|]*\s*' + _DATE,
    'policy_start_date': r'\b(?:policy start(?: date)?|policy inception(?: date)?|policy from)\s*[:=|]*\s*' + _DATE,
    'diagnosis_code': r'\b(?:diagnosis|icd(?:-10)?)\s*(?:code)?\s*[:=|]+\s*([A-Z]\d[\w.]*)',
    'procedure_code': r'\bprocedure\s*(?:code)?\s*[:=|]+\s*([A-Za-z]*\d[\w.-]*)'}


def read_scan(raw, page):
    """Return the text of one scanned page, or '' if the scan tools are missing or fail."""
    try:
        import pytesseract
        from pdf2image import convert_from_bytes
        image = convert_from_bytes(raw, dpi=200, first_page=page, last_page=page, timeout=60)[0]
        text = pytesseract.image_to_string(image, timeout=60)
        return re.sub(r'(?<!\w)[|1l]D(?=\s*[:#=])', 'ID', text)  # Scans often turn the label "ID" into "|D".
    except Exception:
        return ''


def read_text(name, raw):
    """Return (text, pages, scanned) or raise ValueError with a message a person can act on."""
    kind = name.rsplit('.', 1)[-1].lower()
    if kind not in TYPES:
        raise ValueError('Use a .txt, .pdf or .docx file')
    if len(raw) > MAX_BYTES:
        raise ValueError('The file is over 10 MB')
    pages, scanned = 1, False
    try:
        if kind == 'txt':
            text = raw.decode('utf-8-sig')
        elif kind == 'pdf':
            from pypdf import PdfReader
            pdf = PdfReader(io.BytesIO(raw))
            if pdf.is_encrypted:
                raise ValueError('The PDF is password protected')
            pages = len(pdf.pages)
            if pages > MAX_PAGES:
                raise ValueError(f'The PDF has over {MAX_PAGES} pages')
            parts = [p.extract_text() or '' for p in pdf.pages]
            for i, part in enumerate(parts):
                if not part.strip():
                    parts[i], scanned = read_scan(raw, i + 1), True
            if any(not p.strip() for p in parts):
                raise ValueError('Some pages are scans that could not be read')
            text = '\n'.join(parts)
        else:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if sum(i.file_size for i in z.infolist()) > 100_000_000:
                    raise ValueError('The Word file is too large once opened')
            from docx import Document
            doc = Document(io.BytesIO(raw))
            text = '\n'.join([p.text for p in doc.paragraphs] + [' : '.join(c.text for c in r.cells) for t in doc.tables for r in t.rows])
    except ValueError as error:
        if isinstance(error, UnicodeDecodeError):
            raise ValueError('The text file is not UTF-8') from None
        raise
    except Exception as error:
        raise ValueError(f'The {kind} file is damaged or cannot be read') from error
    if not text.strip():
        raise ValueError('There is no readable text in the file')
    if len(text) > MAX_TEXT:
        raise ValueError('The document has too much text')
    return text, pages, scanned


def to_date(text):
    text = ' '.join(text.split())
    for f in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%d %b %Y', '%d %B %Y'):
        value = pd.to_datetime(text, format=f, errors='coerce')
        if pd.notna(value):
            return value.date().isoformat()
    return ''


def extract(text):
    """Return (values, problems). A label with two different values is left blank for a person."""
    found = defaultdict(list)
    for field, pattern in LABELS.items():
        for match in re.finditer(pattern, text, re.I):
            value = match[1].strip().rstrip('.,')
            if field == 'amount':
                value = str(float(value.replace(',', ''))) if value.replace(',', '') else ''
            elif field.endswith('_date'):
                value = to_date(value)
            if value and value not in found[field]:
                found[field].append(value)
    names = {f: f.replace('_', ' ') for f in LABELS}
    problems = [f"Different values for {names[f]}: {', '.join(v)}" for f, v in found.items() if len(v) > 1]
    problems += [f'Missing {names[f]}' for f in REQUIRED if not found[f]]
    return {f: found[f][0] if len(found[f]) == 1 else '' for f in COLS + OPTIONAL}, problems


def compare(values, claims):
    """List differences between a document and the claim with the same ID."""
    row = claims[claims.claim_id == values['claim_id']] if claims is not None else pd.DataFrame()
    if row.empty:
        return None
    row, out = row.iloc[0], []
    for field in COLS[1:] + OPTIONAL:
        if not values[field] or field not in row or pd.isna(row[field]):
            continue
        if field == 'amount':
            same, shown = abs(float(values[field]) - row[field]) < .01, f'{row[field]:.2f}'
        else:
            shown = row[field].date().isoformat() if field.endswith('_date') else str(row[field])
            same = values[field] == shown
        if not same:
            out.append({'field': field.replace('_', ' '), 'document': values[field], 'claim data': shown})
    return out


def run(name, raw, claims, user):
    info = {'file_sha256': hashlib.sha256(raw).hexdigest(), 'type': name.rsplit('.', 1)[-1].lower()[:10]}

    def work():
        try:
            text, pages, scanned = read_text(name, raw)
        except ValueError as error:
            return Result('stopped', reason=str(error), hand_to='a person, to read it')
        values, problems = extract(text)
        if scanned:
            problems.insert(0, 'Read from a scan: check every letter and number')
        differences = compare(values, claims)
        return Result('done', {'values': values, 'problems': problems, 'differences': differences,
                               'log': {'pages': pages, 'scanned': scanned, 'claim_in_document': values['claim_id'], 'problems': len(problems), 'differences': len(differences or [])}},
                      hand_to='the investigator, to confirm the values')
    return execute('Documents', 'read document', user, work, detail=info)
