"""PDF a partir de Markdown simples, só com a biblioteca padrão: capa, sumário, títulos, parágrafos, listas, tabelas, blocos de código e gráfico de barras.
Fontes Helvetica padrão do PDF (não precisam ser embutidas) com acentos do português. Emojis e símbolos sem equivalente são retirados."""
import re, time, zlib
_W = {"H": [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,278,278,355,556,556,889,667,191,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,278,278,584,584,584,556,1015,667,667,722,722,667,611,778,722,278,500,667,556,833,722,778,667,778,722,667,611,722,667,944,667,667,611,278,278,278,469,556,333,556,556,500,556,556,278,556,556,222,222,500,222,833,556,556,556,556,333,500,278,556,500,722,500,500,500,334,260,334,584,350,556,350,222,556,333,1000,556,556,333,1000,667,333,1000,350,611,350,350,222,222,333,333,350,556,1000,333,1000,500,333,944,350,500,667,278,333,556,556,556,556,260,556,333,737,370,556,584,333,737,333,400,584,333,333,333,556,537,278,333,333,365,556,834,834,834,611,667,667,667,667,667,667,1000,722,667,667,667,667,278,278,278,278,722,722,778,778,778,778,778,584,778,722,722,722,722,667,667,611,556,556,556,556,556,556,889,500,556,556,556,556,278,278,278,278,556,556,556,556,556,556,556,584,611,556,556,556,556,500,556,500],
      "B": [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,278,333,474,556,556,889,722,238,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,333,333,584,584,584,611,975,722,722,722,722,667,611,778,722,278,556,722,611,833,722,778,667,778,722,667,611,722,667,944,667,667,611,333,278,333,584,556,333,556,611,556,611,556,333,611,611,278,278,556,278,889,611,611,611,611,389,556,333,611,556,778,556,556,500,389,280,389,584,350,556,350,278,556,500,1000,556,556,333,1000,667,333,1000,350,611,350,350,278,278,500,500,350,556,1000,333,1000,556,333,944,350,500,667,278,333,556,556,556,556,280,556,333,737,370,556,584,333,737,333,400,584,333,333,333,611,556,278,333,333,365,556,834,834,834,611,722,722,722,722,722,722,1000,722,667,667,667,667,278,278,278,278,722,722,778,778,778,778,778,584,778,722,722,722,722,667,667,611,556,556,556,556,556,556,889,556,556,556,556,556,278,278,278,278,611,611,611,611,611,611,611,584,611,611,611,611,611,556,611,556]}
L, A, MX, MT, MB = 595, 842, 56, 64, 62; UTIL = L - 2 * MX
_TROCA = str.maketrans({"→": "->", "≥": ">=", "≤": "<=", "✔": "-", "✓": "-", "•": "-", "\u00a0": " ", "\u202f": " ", "−": "-", "≈": "~", "³": "3", "²": "2"})
def _t(s): return str(s).translate(_TROCA).encode("cp1252", "ignore").decode("cp1252")
def larg(s, tam, f="H"): return sum(_W[f][b] for b in s.encode("cp1252", "ignore")) * tam / 1000
def _esc(s): return s.encode("cp1252", "ignore").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)").replace(b"\r", b" ")
def _cor(h): return " ".join("%.3f" % (int(h[i:i + 2], 16) / 255) for i in (1, 3, 5))
def _inline(s):
    """**negrito**, `código` e [texto](endereço) em pedaços (texto, fonte)."""
    s = _t(re.sub(r"\[([^\]]+)\]\((https?:[^)\s]+)\)", lambda m: m[1] if m[1] == m[2] else f"{m[1]} ({m[2]})", s)).replace("`", ""); out = []
    for n, p in enumerate(re.split(r"\*\*", s)):
        if p: out.append((re.sub(r"(?<!\w)[*_]([^*_]+)[*_](?!\w)", r"\1", p), "B" if n % 2 else "H"))
    return out
def _linhas(peda, tam, w):
    """Quebra em linhas; cada linha é uma lista de (x, texto, fonte)."""
    out, atual, x = [], [], 0.0; esp = larg(" ", tam); fim = " "
    for txt, f in peda:
        cola = bool(atual) and not fim.isspace() and not txt[0].isspace(); fim = txt[-1]      # pontuação colada ao trecho em negrito
        for p in txt.split():
            if cola: x -= esp; cola = False
            while larg(p, tam, f) > w:      # palavra maior que a linha (endereços): corta
                k = max(1, next((i for i in range(len(p), 0, -1) if larg(p[:i], tam, f) <= w), 1))
                if atual: out.append(atual); atual, x = [], 0.0
                out.append([(0, p[:k], f)]); p = p[k:]
            c = larg(p, tam, f)
            if atual and x + c > w: out.append(atual); atual, x = [], 0.0
            atual.append((x, p, f)); x += c + esp
    return out + ([atual] if atual else []) or [[]]

class Doc:
    def __init__(s, cor): s.pag, s.cor, s.ops, s.y, s.titulos = [], cor, None, 0, []
    def nova(s): s.ops = []; s.pag.append(s.ops); s.y = A - MT
    def cabe(s, h):
        if s.ops is None or s.y - h < MB: s.nova(); return True
    def texto(s, x, y, t, tam, f="H", cor="#1f2540"): s.ops.append(b"BT /%s %.2f Tf %s rg %.2f %.2f Td (%s) Tj ET" % (f.encode(), tam, _cor(cor).encode(), x, y, _esc(_t(t))))
    def caixa(s, x, y, w, h, cor): s.ops.append(b"%s rg %.2f %.2f %.2f %.2f re f" % (_cor(cor).encode(), x, y, w, h))
    def par(s, md, tam=10.5, x=0, cor="#1f2540", depois=6, ent=1.45, marca=None):
        for n, l in enumerate(_linhas(_inline(md), tam, UTIL - x)):
            s.cabe(tam * ent); s.y -= tam * ent
            if marca and n == 0: s.texto(MX + x - 13, s.y, marca, tam, "B", s.cor)
            for dx, t, f in l: s.texto(MX + x + dx, s.y, t, tam, f, cor)
        s.y -= depois
    def titulo(s, t, n):
        tam = {1: 19, 2: 14, 3: 11.5}[n]; t = _t(re.sub(r"[*`]", "", t)).strip(); s.cabe(tam * 2 + {1: 140, 2: 104, 3: 74}[n])      # não deixa título sozinho no fim da página
        if s.y < A - MT - 2: s.y -= {1: 16, 2: 12, 3: 7}[n]
        for l in _linhas([(t, "B")], tam, UTIL): s.y -= tam * 1.2; s.texto(MX, s.y, " ".join(p for _, p, _ in l), tam, "B", s.cor if n < 3 else "#1f2540")
        s.y -= 6 if n < 3 else 3
        if n < 3: s.titulos.append((n, t, len(s.pag)))
    def tabela(s, R):
        n = max(map(len, R)); R = [r + [""] * (n - len(r)) for r in R]; tam = 9 if n < 5 else 8.2; pad = 5
        ideal = [min(230, max(larg(_t(re.sub(r"[*`]", "", r[c])), tam, "B") for r in R) + 2 * pad) for c in range(n)]; mn = [max(34, max(max((larg(_t(p), tam, "B") for p in re.sub(r"[*`]", "", r[c]).split()), default=0) for r in R) + 2 * pad) for c in range(n)]; mn = [min(m, UTIL / n * 1.6) for m in mn]
        sobra = UTIL - sum(mn); q = [max(0, i - m) for i, m in zip(ideal, mn)]; W = [m + (sobra * a / sum(q) if sum(q) else sobra / n) for m, a in zip(mn, q)] if sobra > 0 else [UTIL * m / sum(mn) for m in mn]
        numero = lambda t: re.fullmatch(r"-?(R\$ ?)?-?[\d.,]+%?", t.strip()); NUM = [c > 0 and len(R) > 1 and all(numero(r[c]) or not r[c].strip() for r in R[1:]) for c in range(n)]
        def linha(r, cab=False):
            C = [_linhas([(t, "B" if cab else f) for t, f in _inline(c)], tam, w - 2 * pad) for c, w in zip(r, W)]; h = min(max(map(len, C)) * tam * 1.35 + 2 * pad, A - MT - MB - 30)
            if s.y - h < MB:
                s.nova()
                if not cab: linha(R[0], True)
            if cab: s.caixa(MX, s.y - h, UTIL, h, "#eceff7")
            x = MX
            for k, (ls, w) in enumerate(zip(C, W)):
                num = NUM[k]
                for i, l in enumerate(ls):
                    y = s.y - pad - tam * (1 + i * 1.35)
                    if y < s.y - h: break
                    d = w - 2 * pad - sum(larg(p, tam, f) for _, p, f in l) - larg(" ", tam) * max(0, len(l) - 1) if num else 0
                    for dx, t, f in l: s.texto(x + pad + dx + d, y, t, tam, f)
                x += w
            s.y -= h; s.ops.append(b"0.80 0.83 0.90 RG 0.5 w %.2f %.2f m %.2f %.2f l S" % (MX, s.y, MX + UTIL, s.y))
        s.cabe(60); s.y -= 4; linha(R[0], True); [linha(r) for r in R[1:]]; s.y -= 10
    def barras(s, V, legenda):
        """Barras mensais; negativas em laranja."""
        h = 130; s.cabe(h + 34); a, b = min(0, *V), max(0, *V); e = (h - 14) / ((b - a) or 1); z = s.y - 10 - b * e; w = (UTIL - 58) / len(V)
        for i, v in enumerate(V): s.caixa(MX + 58 + i * w + .8, z + min(0, v * e), w - 1.6, max(.8, abs(v * e)), "#b4530f" if v < 0 else s.cor)
        fm = lambda v: (f"{v / 1e6:.1f} mi" if abs(v) >= 1e6 else f"{v / 1e3:.0f} mil" if abs(v) >= 1e3 else f"{v:.0f}").replace(".", ",")
        for v in {a, 0, b}:
            if v == 0 or abs(v * e) > 12: t = fm(v); s.texto(MX + 52 - larg(t, 8), z + v * e - 3, t, 8, cor="#59618a")
        s.y -= h; s.texto(MX + 58, s.y - 6, "mes 1".replace("mes", "mês"), 8, cor="#59618a"); t = f"mês {len(V)}"; s.texto(MX + UTIL - larg(t, 8), s.y - 6, t, 8, cor="#59618a"); s.y -= 14; s.par(legenda, 8.5, cor="#59618a")
    def markdown(s, md, graficos=None):
        B = md.replace("\r", "").split("\n"); i = 0
        while i < len(B):
            l = B[i].rstrip(); m = re.match(r"^(#{1,6})\s+(.*)", l); k = re.match(r"^(\s*)([-*]|\d+[.)])\s+(.*)", l)
            if l.startswith("```"):
                i += 1; s.y -= 2
                while i < len(B) and not B[i].startswith("```"):
                    t = _t(B[i].replace("\t", "  ")); mx = 92
                    for p in [t[j:j + mx] for j in range(0, len(t), mx)] or [""]: s.cabe(12); s.y -= 11.5; s.caixa(MX, s.y - 3, UTIL, 11.6, "#f2f4fa"); s.ops.append(b"BT /C 8.5 Tf 0.12 0.15 0.25 rg %.2f %.2f Td (%s) Tj ET" % (MX + 6, s.y, _esc(p)))
                    i += 1
                s.y -= 10
            elif m: s.titulo(m[2], min(3, len(m[1])))
            elif l.startswith("|"):
                R = []
                while i < len(B) and B[i].lstrip().startswith("|"):
                    c = [x.strip() for x in B[i].strip().strip("|").split("|")]
                    if not all(re.fullmatch(r":?-{2,}:?|", x) for x in c): R.append(c)
                    i += 1
                i -= 1
                if R: s.tabela(R)
            elif k: num = k[2][0].isdigit(); s.par(re.sub(r"^\[[ x]\]\s*", "", k[3]), x=18 + min(2, len(k[1]) // 2) * 14, depois=3, marca=re.sub(r"\D", "", k[2]) + "." if num else "-")
            elif l.startswith(">"): s.par(l.lstrip("> "), cor="#59618a", x=10)
            elif graficos and l.strip() in graficos: s.barras(*graficos[l.strip()])
            elif l.strip() and not re.fullmatch(r"[-=*_]{3,}|<[^>]+>", l.strip()):
                t = [l.strip()]
                while i + 1 < len(B) and B[i + 1].strip() and not re.match(r"^\s*(#|\||>|```|[-*]\s|\d+[.)]\s|\{)", B[i + 1]): i += 1; t.append(B[i].strip())
                s.par(re.sub(r"<[^>]+>", "", " ".join(t)))
            i += 1

def gerar(app, tipo, frase, md, cor="#1b1f4b", rodape="", graficos=None):
    d = Doc(cor); d.markdown(md, graficos); corpo, tit = d.pag, d.titulos
    if d.ops is None: d.nova(); corpo = d.pag
    capa = Doc(cor); capa.nova(); capa.caixa(0, A * .42, L, A * .58, cor); y = A - 210
    for l in _linhas([(_t(app), "B")], 38, UTIL): capa.texto(MX, y, " ".join(p for _, p, _ in l), 38, "B", "#ffffff"); y -= 44
    capa.texto(MX, y - 4, tipo, 18, "H", "#ffffff"); capa.y = A * .42 - 30; capa.par(frase, 13, ent=1.5); capa.y = 96; capa.par(rodape + (" " if rodape else "") + "Gerado em " + time.strftime("%d/%m/%Y") + ".", 9, cor="#59618a")
    sm, itens = Doc(cor), [t for t in tit if t[0] < 3]
    if len(itens) > 60: itens = [t for t in itens if t[0] == 1] or itens[:60]
    def sumario(des):
        sm.pag, sm.ops, sm.titulos = [], None, []
        if len(itens) < 4: return
        sm.titulo("Sumário", 1)
        for n, t, p in itens:
            sm.cabe(18); sm.y -= 17; num = str(p + des); w = UTIL - 34 - (n - 1) * 14
            while larg(t, 10.5, "H") > w: t = t[:-2]
            sm.texto(MX + (n - 1) * 14, sm.y, t, 10.5, "B" if n == 1 else "H"); sm.texto(MX + UTIL - larg(num, 10.5), sm.y, num, 10.5)
    sumario(0); sumario(1 + len(sm.pag)); P = capa.pag + sm.pag + corpo; N = len(P)
    for i, ops in enumerate(P[1:], 2):
        d.ops = ops; d.texto(MX, 34, f"{app} · {tipo}", 8.5, cor="#59618a"); t = f"{i} de {N}"; d.texto(MX + UTIL - larg(t, 8.5), 34, t, 8.5, cor="#59618a")
    O = [b"<< /Type /Catalog /Pages 2 0 R /Lang (pt-BR) >>", b"<< /Type /Pages /Count %d /Kids [%s] >>" % (N, b" ".join(b"%d 0 R" % (7 + 2 * i) for i in range(N)))]
    O += [b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % f for f in (b"Helvetica", b"Helvetica-Bold", b"Courier")] + [b"<< /Title <%s> /Producer (Estaleiro) >>" % ("\ufeff" + f"{app}: {tipo}").encode("utf-16-be").hex().encode()]
    for i, ops in enumerate(P):
        c = zlib.compress(b"\n".join(ops)); O += [b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << /Font << /H 3 0 R /B 4 0 R /C 5 0 R >> >> /Contents %d 0 R >>" % (L, A, 8 + 2 * i), b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (len(c), c)]
    out, pos = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    for n, o in enumerate(O, 1): pos.append(len(out)); out += b"%d 0 obj\n%s\nendobj\n" % (n, o)
    x = len(out); out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(O) + 1) + b"".join(b"%010d 00000 n \n" % p for p in pos) + b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%EOF\n" % (len(O) + 1, x); return bytes(out)
