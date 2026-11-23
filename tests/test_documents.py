import io
import unittest
import zipfile
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from documents import extract_document, DocumentError


def pdf_bytes(text='Alpha beta gamma delta'):
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(('BT /F1 12 Tf 40 740 Td (' + text + ') Tj ET').encode())
    page[NameObject('/Contents')] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


class ExtractionTests(unittest.TestCase):
    def test_unicode_offsets_remain_in_original_text(self):
        doc = extract_document('text.txt', 'Café ＡＢＣ Straße'.encode())
        self.assertEqual([t.normalized for t in doc.tokens], ['café', 'abc', 'strasse'])
        self.assertEqual([doc.pages[t.page][t.start:t.end] for t in doc.tokens], ['Café', 'ＡＢＣ', 'Straße'])

    def test_docx_paragraphs(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            z.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>First paragraph</w:t></w:r></w:p><w:p><w:r><w:t>Second paragraph</w:t></w:r></w:p></w:body></w:document>')
        self.assertEqual(extract_document('a.docx', out.getvalue()).pages, ['First paragraph\nSecond paragraph'])

    def test_pdf_extracts_text(self):
        self.assertIn('Alpha beta gamma delta', extract_document('a.pdf', pdf_bytes()).pages[0])

    def test_docx_tabs_and_linebreaks_preserve_word_boundaries(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            z.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>one</w:t><w:tab/><w:t>two</w:t><w:br/><w:t>three</w:t></w:r></w:p></w:body></w:document>')
        self.assertEqual([t.normalized for t in extract_document('a.docx',out.getvalue()).tokens], ['one','two','three'])

    def test_bad_files_are_not_zero_score_documents(self):
        for name, data in [('a.txt', b'  '), ('a.pdf', b'bad'), ('a.docx', b'bad'), ('a.exe', b'abc'), ('a.txt', b'\xff')]:
            with self.subTest(name=name), self.assertRaises(DocumentError):
                extract_document(name, data)

    def test_scanned_pdf_needs_ocr(self):
        writer = PdfWriter(); writer.add_blank_page(width=100, height=100)
        out = io.BytesIO(); writer.write(out)
        with self.assertRaisesRegex(DocumentError, 'OCR'):
            extract_document('scan.pdf', out.getvalue())

    def test_docx_rejects_entity_declarations(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            z.writestr('word/document.xml', '<!DOCTYPE x [<!ENTITY x "oops">]><document>&x;</document>')
        with self.assertRaises(DocumentError):
            extract_document('a.docx', out.getvalue())
