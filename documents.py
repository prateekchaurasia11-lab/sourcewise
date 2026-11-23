"""Extract original text and stable token coordinates without saving uploads."""
from dataclasses import dataclass, field
import io
from pathlib import PurePath
import unicodedata
import time
import zipfile
import xml.etree.ElementTree as ET

from pypdf import PdfReader
from normalization import matching_view

MAX_FILE = 10 * 1024 * 1024
MAX_TEXT = 600_000


class DocumentError(ValueError):
    pass


@dataclass
class Token:
    normalized: str
    page: int
    start: int
    end: int


@dataclass
class Document:
    name: str
    pages: list[str]
    tokens: list[Token]
    breaks: set[int] = field(default_factory=set)


def extract_document(name: str, data: bytes, deadline=None) -> Document:
    if deadline is not None and time.monotonic()>=deadline:
        raise DocumentError('Scan time budget reached during extraction. No score was calculated.')
    name = name.replace('\\', '/').split('/')[-1][:180] or 'Untitled'
    extension = PurePath(name).suffix.lower()
    if not data or len(data) > MAX_FILE:
        raise DocumentError(f'{name}: file must be nonempty and at most 10 MiB.')
    try:
        if extension == '.txt':
            pages = [data.decode('utf-8-sig')]
        elif extension == '.docx':
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if sum(i.file_size for i in archive.infolist()) > 30 * 1024 * 1024:
                    raise DocumentError(f'{name}: expanded DOCX exceeds 30 MiB.')
                xml = archive.read('word/document.xml')
                if b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():
                    raise DocumentError(f'{name}: unsafe XML declarations.')
                root = ET.fromstring(xml)
                ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
                pages = ['\n'.join(''.join((node.text or '') if node.tag == ns+'t' else
                                         '\t' if node.tag == ns+'tab' else '\n' if node.tag in (ns+'br', ns+'cr') else ''
                                         for node in p.iter()) for p in root.iter(ns + 'p'))]
        elif extension == '.pdf':
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise DocumentError(f'{name}: unlock the PDF before uploading.')
            if len(reader.pages) > 300:
                raise DocumentError(f'{name}: maximum 300 PDF pages.')
            pages = []
            for page in reader.pages:
                if deadline is not None and time.monotonic()>=deadline:
                    raise DocumentError('Scan time budget reached during extraction. No score was calculated.')
                pages.append(page.extract_text() or '')
                if sum(map(len, pages)) > MAX_TEXT:
                    raise DocumentError(f'{name}: extracted text exceeds 600,000 characters.')
        else:
            raise DocumentError(f'{name}: use PDF, DOCX or UTF-8 TXT.')
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError(f'{name}: could not read this file. Check its format and export it again.') from exc
    if sum(map(len, pages)) > MAX_TEXT:
        raise DocumentError(f'{name}: extracted text exceeds 600,000 characters.')
    tokens = []
    for p, original in enumerate(pages):
        try:
            text, starts, ends = matching_view(original, deadline=deadline)
        except TimeoutError as exc:
            raise DocumentError('Scan time budget reached during normalization. No score was calculated.') from exc
        i = 0
        while i < len(text):
            if deadline is not None and i % 256 == 0 and time.monotonic()>=deadline:
                raise DocumentError('Scan time budget reached during extraction. No score was calculated.')
            if not (text[i].isalnum() or text[i] == '_'):
                i += 1
                continue
            start = i
            i += 1
            while i < len(text):
                char = text[i]
                if char.isalnum() or char == '_' or unicodedata.category(char).startswith('M'):
                    i += 1
                elif char in "'’-" and i+1 < len(text) and text[i+1].isalnum():
                    i += 1
                else:
                    break
            tokens.append(Token(unicodedata.normalize('NFKC', text[start:i]).casefold(), p, starts[start], ends[i - 1]))
    if not tokens:
        raise DocumentError(f'{name}: no readable words. Scanned PDFs need OCR first.')
    if len(tokens) > 100_000:
        raise DocumentError(f'{name}: maximum 100,000 extracted words.')
    return Document(name, pages, tokens)
