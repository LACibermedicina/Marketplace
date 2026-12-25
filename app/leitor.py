"""Texto de documentos enviados (Word, PowerPoint, Excel, HTML e texto). PDF é lido no navegador, como no SHARK."""
import html, io, json, re, zipfile
import xml.etree.ElementTree as ET
from nucleo import exigir
def _xml(z, n):
    exigir(z.getinfo(n).file_size <= 30 << 20, "documento grande demais"); return ET.fromstring(z.read(n))
def _num(n): return [int(x) for x in re.findall(r"\d+", n)]
def ler(nome, b):
    ext = nome.lower().rsplit(".", 1)[-1]
    try:
        if ext in ("docx", "pptx", "xlsx"):
            z = zipfile.ZipFile(io.BytesIO(b)); N = z.namelist(); w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"; a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"; s = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            if ext == "docx": t = "\n".join("".join(x.text or "" if x.tag == w + "t" else "\t" if x.tag == w + "tab" else "" for x in p.iter()) for p in _xml(z, "word/document.xml").iter(w + "p"))
            elif ext == "pptx": t = "\n\n".join(f"[Slide {k + 1}]\n" + "\n".join("".join(x.text or "" for x in p.iter(a + "t")) for p in _xml(z, n).iter(a + "p")) for k, n in enumerate(sorted((n for n in N if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=_num)))
            else:
                ss = ["".join(x.text or "" for x in i.iter(s + "t")) for i in _xml(z, "xl/sharedStrings.xml").iter(s + "si")] if "xl/sharedStrings.xml" in N else []; L = []
                for k, n in enumerate(sorted((n for n in N if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=_num)):
                    L.append(f"[Planilha {k + 1}]")
                    for r in _xml(z, n).iter(s + "row"):
                        c = [(lambda v: ss[int(v)] if x.get("t") == "s" and v else v)(x.findtext(s + "v") or "".join(y.text or "" for y in x.iter(s + "t"))) for x in r.iter(s + "c")]
                        if any(c): L.append(" | ".join(c))
                t = "\n".join(L)
        else:
            exigir(ext in ("txt", "md", "csv", "json", "html", "htm", "tsv", "rtf", "xml", "yaml", "yml"), f"não leio arquivos .{ext}. Use PDF, Word, PowerPoint, Excel, HTML ou texto.")
            try: t = b.decode("utf-8-sig")
            except UnicodeDecodeError: t = b.decode("latin-1")
            if ext in ("html", "htm"): t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", re.sub(r"(?i)</(p|div|h\d|li|tr)>|<br[^>]*>", "\n", t))))
    except (zipfile.BadZipFile, ET.ParseError, KeyError, IndexError, ValueError): exigir(False, f"não consegui ler {nome}: o arquivo parece corrompido")
    t = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{2,}", " ", t)).strip(); exigir(t, f"{nome} não tem texto legível"); return t[:200000]
