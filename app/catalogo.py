"""Sincroniza o portfólio do Estaleiro com a página "Projetos de apps M3D" (repositório portifolio), que é quem manda na lista.

Da página vêm: quais apps existem, ordem, nome, área, descrição, endereço, código, ícone e a marca Novo.
São só do Estaleiro: pacote, pendência, projeto, visibilidade, protótipo, quadro e materiais.
O que o gestor mudou à mão num campo da página é mantido e aparece como diferença."""
import html, json, os, re, threading, time, unicodedata, urllib.error, urllib.request
from html.parser import HTMLParser
import portfolio as PF
from nucleo import Erro, auditar, conf, db, exigir, gravar_conf, slug
AQUI = os.path.dirname(os.path.abspath(__file__)); FOTO = 1798685700      # quando app/portfolio.json foi tirado da página
K = ("nome", "area", "descricao", "url", "codigo"); TRAVA = threading.Lock(); AREAS = ("Saúde e clínica", "Formação médica", "Aprendizagem", "Música e mídia", "Negócios e comunidade", "Engenharia e sistemas")
N = lambda s: re.sub(r"[^a-z0-9³]", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower() or s.lower())
_json = lambda f: json.load(open(os.path.join(AQUI, f), encoding="utf-8"))
FORMAS = {"rect", "path", "circle", "ellipse", "g", "line", "polygon"}; ATR = {"class", "d", "x", "y", "cx", "cy", "r", "rx", "ry", "width", "height", "x1", "y1", "x2", "y2", "points", "transform", "opacity", "fill", "stroke", "stroke-width"}
class _Pagina(HTMLParser):
    def __init__(s): super().__init__(); s.area = s.t = ""; s.apps = []; s.a = None; s.em = ""; s.svg = None; s.href = ""
    def handle_starttag(s, t, at):
        d = dict(at)
        if t == "li": s.a = {"nome": "", "area": s.area, "descricao": "", "url": "", "codigo": "", "pagina": "", "svg": "", "novo": False}
        elif t == "svg" and s.a is not None: s.svg = []
        elif s.svg is not None:
            if t in FORMAS: s.svg.append(f"<{t}" + "".join(f' {k}="{v}"' for k, v in at if k in ATR and v and re.fullmatch(r"[\w\s.,#()%+-]{1,1500}", v)) + ">" + ("" if t == "g" else f"</{t}>"))
        elif t in ("h2", "h3", "p", "mark"): s.em = "x" if t == "p" and "class" in d else t
        elif t == "a" and s.a is not None: s.href = d.get("href") or ""; s.em = "a"
    handle_startendtag = lambda s, t, at: s.handle_starttag(t, at)
    def handle_endtag(s, t):
        if t == "svg" and s.svg is not None and s.a is not None: s.a["svg"] = "".join(s.svg)[:4000]; s.svg = None
        elif t == "g" and s.svg is not None: s.svg.append("</g>")
        elif t == "mark": s.em = "h3"
        elif t == "li" and s.a: s.apps.append(s.a); s.a = None
        elif t in ("h2", "h3", "p", "a"): s.em = ""
    def handle_data(s, x):
        if s.em == "h2": s.area = x.strip()
        elif s.a is None or not x.strip(): return
        elif s.em == "h3": s.a["nome"] += x
        elif s.em == "p": s.a["descricao"] += x
        elif s.em == "mark": s.a["novo"] = True
        elif s.em == "a": _link(s.a, x.strip(), s.href)
def _link(a, rotulo, u):
    if not re.fullmatch(r"https://[^\s\"'<>]+", u): return
    if u.startswith(("https://claude.ai/", "https://claude.com/")): a["pagina"] = u
    elif u.startswith("https://github.com/"): a["codigo"] = u.rstrip("/")
    else: a["url"] = u.rstrip("/")
MES = r"(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez) \d{4}"
def _texto(t):
    """Texto copiado da página, com ou sem os endereços."""
    L = [l.strip() for l in t.replace("\r", "").split("\n") if l.strip()]; out, area, a, fim = [], "", None, True
    for n, l in enumerate(L):
        prox = L[n + 1] if n + 1 < len(L) else ""; md = re.fullmatch(r"\[([^\]]*)\]\((\S+)\)", l)
        if re.fullmatch(r"\d+ apps?", prox): area, a, fim = l, None, True; continue
        if not area or re.fullmatch(r"\d+ apps?", l): continue
        if l.startswith("Como a lista foi montada"): break
        if re.fullmatch(MES, l, re.I): fim = True; continue
        elo = md or l in ("Código", "Abrir no Claude") or (not fim and a and a["descricao"] and re.fullmatch(r"[\w-]+(\.[\w-]+)+", l))
        if elo and a:
            if md: _link(a, md[1], md[2])
            elif l == "Código": a["codigo"] = a["codigo"] or None      # copiado sem os endereços: não se sabe qual é
            elif elo is not True: _link(a, l, "https://" + l)
            a["_e"] = True; continue
        if fim or a is None or a.get("_e"): a = {"nome": re.sub(r"\s+Novo$", "", l), "area": area, "descricao": "", "url": "", "codigo": "", "pagina": "", "svg": "", "novo": bool(re.search(r"\sNovo$", l))}; out.append(a); fim = False
        else: a["descricao"] = (a["descricao"] + " " + l).strip()
    return [{k: v for k, v in x.items() if k != "_e"} for x in out if x["descricao"]]
def ler(t):
    if "<li" in t and "<h3" in t: p = _Pagina(); p.feed(t[:3_000_000]); L = p.apps
    else: L = _texto(t[:400_000])
    for x in L: x["nome"] = " ".join(x["nome"].split())[:60]; x["descricao"] = " ".join(x["descricao"].split())[:400]; x["area"] = x["area"][:30]
    L = [x for x in L if x["nome"] and x["area"]]; exigir(len(L) >= 5, "não reconheci a lista de apps: cole o texto inteiro da página do portfólio ou o HTML dela"); return L

def _achar(s, R, usados):
    """App já cadastrado que corresponde ao da página: pelo id, nome, endereço ou, se só um usar, pelo código."""
    L = [r for r in R if r["id"] not in usados]
    for f in (lambda r: s.get("id") == r["id"], lambda r: N(r["nome"]) == N(s["nome"]) or N(r.get("fonte", {}).get("nome", "")) == N(s["nome"]), lambda r: s["url"] and r.get("url") == s["url"], lambda r: s.get("pagina") and r.get("pagina") == s["pagina"]):
        r = next((r for r in L if f(r)), None)
        if r: return r
    C = [r for r in L if s["codigo"] and r.get("codigo") == s["codigo"]]; return C[0] if len(C) == 1 and not C[0].get("fonte") else None
def conciliar(L, origem, u="sistema", em=None):
    ANT = _json("portfolio-antes.json"); FOTOS = {x["id"]: x for x in _json("portfolio.json")}; r = {"novos": [], "mudaram": [], "mantidos": [], "sairam": [], "fora": []}
    with TRAVA, db() as c:
        R = [{**json.loads(x["dados"]), "id": x["id"]} for x in c.execute("SELECT id, dados FROM portfolio")]; fora = set(json.loads((c.execute("SELECT v FROM config WHERE k='portfolio_fora'").fetchone() or ["[]"])[0])); usados = set(); daqui = [x for x in R if x.get("fonte")]
        exigir(len(L) * 2 >= len(daqui), f"a página trouxe só {len(L)} apps e aqui há {len(daqui)}: parece incompleta, então nada mudou")
        for n, s in enumerate(L):
            x = _achar(s, R, usados)
            if not x:
                f = _achar(s, list(FOTOS.values()), usados); i = s.get("id") or (f["id"] if f else slug(s["nome"])[:32].strip("-")); usados.add(i)
                if i in fora: r["fora"].append(s["nome"]); continue
                if any(y["id"] == i for y in R): i = f"{i[:28]}-{n}"
                x = {**{k: (f or {}).get(k, v) for k, v in (("icone", "🧩"), ("pacote", ""), ("falta", ""), ("privado", False))}, "loja": True, "publico": True, "id": i, **{k: s[k] or "" for k in K}}; r["novos"].append(s["nome"])
                if s["url"]: x["falta"] = ""
            else:
                usados.add(x["id"]); f = x.get("fonte"); b = {k: [f.get(k) or ""] for k in f} if f else ANT.get(x["id"]); mudou = False      # b: valores que a página já teve (não foram digitados aqui)
                for k in K + tuple(k for k in ("falta",) if k in s):
                    if s[k] is None or k == "codigo" and x.get("privado"): continue
                    v, a = s[k], x.get(k) or ""
                    if v == a: continue
                    if (b and a in b.get(k, [""])) or (not b and not a): x[k] = v; mudou = True
                    else: r["mantidos"].append(f"{s['nome']}: {dict(nome='nome', area='área', descricao='descrição', url='endereço', codigo='código', falta='pendência')[k]}")
                if mudou: r["mudaram"].append(s["nome"])
                if mudou and s["url"] and x.get("url") == s["url"] and "falta" not in s and b and "" in b.get("url", [""]): x["falta"] = ""
            x["fonte"] = {k: s[k] if s[k] is not None else (x.get("fonte") or {}).get(k, x.get(k) or "") for k in K} | {"falta": s.get("falta", (x.get("fonte") or {}).get("falta", x.get("falta") or ""))}; x["novo"] = bool(s.get("novo")); x.pop("fora_lista", None)
            for k in ("svg", "pagina"):
                if s.get(k): x[k] = s[k]
            c.execute("INSERT INTO portfolio(id,dados,ordem) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET dados=excluded.dados, ordem=excluded.ordem", (x["id"], json.dumps(x, ensure_ascii=False), n))
        for m, x in enumerate(y for y in R if y["id"] not in usados):
            if x.get("fonte") or x["id"] in ANT:
                if not x.get("fora_lista"): r["sairam"].append(x["nome"])
                x["fora_lista"] = True
            c.execute("UPDATE portfolio SET dados=?, ordem=? WHERE id=?", (json.dumps(x, ensure_ascii=False), len(L) + m, x["id"]))
        e = {"em": em or time.time(), "origem": origem, "apps": len(L), "mantidos": r["mantidos"][:60], "fora": r["fora"]}; c.execute("INSERT OR REPLACE INTO config VALUES('portfolio_sinc',?)", (json.dumps(e, ensure_ascii=False),))
    if any(r[k] for k in ("novos", "mudaram", "sairam")): auditar(u, "portfolio_sincronizado", "", f"{len(L)} apps na página; {len(r['novos'])} novos, {len(r['mudaram'])} atualizados, {len(r['sairam'])} saíram")
    return {**r, "apps": len(L)}
def _baixa(u, n=3_000_000):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Estaleiro", "Accept": "*/*"}), timeout=20) as r: return r.read(n).decode("utf-8", "replace")
API, CRU = os.environ.get("PORTFOLIO_API", "https://api.github.com"), os.environ.get("PORTFOLIO_CRU", "https://raw.githubusercontent.com")
def buscar(u="sistema"):
    """Lê a página no repositório do portfólio: acha sozinho o arquivo HTML que tem a lista."""
    m = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?", conf("portfolio_fonte") or ""); exigir(m, "a fonte do portfólio precisa ser um repositório do GitHub")
    A, M, falha = ["publico/index.html", "index.html", "public/index.html", "site/index.html", "docs/index.html"], [], ""
    try: A = sorted((a["path"] for a in json.loads(_baixa(f"{API}/repos/{m[1]}/git/trees/HEAD?recursive=1"))["tree"] if a["type"] == "blob" and re.fullmatch(r"[\w./-]+\.html?", a["path"]) and a.get("size", 0) < 3_000_000), key=lambda p: (not p.endswith("index.html"), p.count("/"), p))[:8] or A
    except (OSError, ValueError, KeyError, TypeError): pass      # sem a API (limite por hora, por exemplo), tenta os lugares de costume
    for p in A:
        try: M.append(ler(_baixa(f"{CRU}/{m[1]}/HEAD/{p}")))
        except urllib.error.HTTPError as e: falha = falha or ("o repositório do portfólio ainda está vazio, ou não é público" if e.code == 404 else f"o GitHub respondeu {e.code}")
        except Erro: falha = "o repositório do portfólio não tem uma página com a lista de apps"
        except (OSError, ValueError): falha = "não consegui ler o repositório do portfólio agora"
    if not M: raise Erro(falha, 502)
    return conciliar(max(M, key=len), conf("portfolio_fonte"), u)
def _tenta():
    try: buscar(); gravar_conf({"portfolio_erro": ""})
    except Erro as e: gravar_conf({"portfolio_erro": str(e)})
def iniciar(sozinho=True):
    with db() as c:
        velho = c.execute("SELECT 1 FROM config WHERE k='portfolio_semente'").fetchone(); s = json.loads((c.execute("SELECT v FROM config WHERE k='portfolio_sinc'").fetchone() or ["null"])[0])
        if velho and not s:      # o que já tinha sido excluído aqui continua fora
            tem = {x[0] for x in c.execute("SELECT id FROM portfolio")}; c.execute("INSERT OR REPLACE INTO config VALUES('portfolio_fora',?)", (json.dumps([i for i, a in _json("portfolio-antes.json").items() if a["na_1a_lista"] and i not in tem]),))
        c.execute("INSERT OR REPLACE INTO config VALUES('portfolio_semente','true')")
    if not s or s["em"] < FOTO: conciliar(_json("portfolio.json"), "lista que veio com o Estaleiro", em=FOTO)
    if sozinho and os.environ.get("PORTFOLIO_AUTO", "1") != "0":
        def roda():
            time.sleep(20)
            while True: _tenta(); time.sleep(6 * 3600)
        threading.Thread(target=roda, daemon=True).start()
def situacao():
    s = conf("portfolio_sinc") or {}; return {**s, "fonte": conf("portfolio_fonte"), "erro": conf("portfolio_erro") or ""}
def voltar(u):
    gravar_conf({"portfolio_fora": []})
    try: return buscar(u)
    except Erro: return conciliar(_json("portfolio.json"), "lista que veio com o Estaleiro", u, max(FOTO, (conf("portfolio_sinc") or {}).get("em", 0)))
