"""Portfólio: os apps do grupo, no ar ou em preparação, ligados à loja, ao hub do OS e ao SHARK."""
import concurrent.futures, http.client, json, os, re, socket, ssl, ipaddress, time, unicodedata
from urllib.parse import urlsplit
import osm3d, shark
from nucleo import DADOS, Erro, auditar, conf, db, exigir, slug
AQUI = os.path.dirname(os.path.abspath(__file__)); CAMPOS = {"nome": 60, "icone": 8, "area": 30, "descricao": 400, "url": 200, "codigo": 200, "pacote": 32, "falta": 400, "prototipo": 300, "projeto": 40}
def iniciar():
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS portfolio(id TEXT PRIMARY KEY, dados TEXT, rede TEXT DEFAULT '{}', ordem INTEGER)")
        if not c.execute("SELECT 1 FROM config WHERE k='portfolio_semente'").fetchone():      # só na 1ª vez: o que for excluído não volta
            for n, x in enumerate(json.load(open(os.path.join(AQUI, "portfolio.json"), encoding="utf-8"))): c.execute("INSERT OR IGNORE INTO portfolio VALUES(?,?,'{}',?)", (x["id"], json.dumps(x, ensure_ascii=False), n))
            c.execute("INSERT INTO config VALUES('portfolio_semente','true')"); c.execute("INSERT OR IGNORE INTO config VALUES('portfolio_lote','2')")
        if not c.execute("SELECT 1 FROM config WHERE k='portfolio_lote'").fetchone():      # instalação antiga: entram os apps novos e mudam só os campos que ninguém editou
            S = json.load(open(os.path.join(AQUI, "portfolio.json"), encoding="utf-8")); V = json.load(open(os.path.join(AQUI, "portfolio-antes.json"), encoding="utf-8")); n = c.execute("SELECT COALESCE(MAX(ordem),0) FROM portfolio").fetchone()[0]
            for x in S:
                if x.get("lote") == 2: n += 1; c.execute("INSERT OR IGNORE INTO portfolio VALUES(?,?,'{}',?)", (x["id"], json.dumps(x, ensure_ascii=False), n))
                r = c.execute("SELECT dados FROM portfolio WHERE id=?", (x["id"],)).fetchone() if x["id"] in V else None
                if r: d = json.loads(r[0]); d.update({k: x[k] for k, a in V[x["id"]].items() if d.get(k, "") == a}); c.execute("UPDATE portfolio SET dados=?, rede='{}' WHERE id=?", (json.dumps(d, ensure_ascii=False), x["id"]))
            c.execute("INSERT INTO config VALUES('portfolio_lote','2')")
def listar():
    with db() as c:
        P = {r["id"]: r for r in c.execute("SELECT id, estado_os, loja FROM pacotes").fetchall()}; out = []
        for r in c.execute("SELECT * FROM portfolio ORDER BY ordem, id").fetchall():
            d, p = json.loads(r["dados"]), None; p = P.get(d.get("pacote") or r["id"]); pub = bool(p and p["estado_os"] and json.loads(p["loja"]).get("status") == "published")
            out.append({**d, "id": r["id"], "rede": json.loads(r["rede"]), "situacao": "instalado" if pub else "no_ar" if d.get("url") else "pacote" if d.get("pacote") else "preparar"})
        return out
def um(i): x = next((x for x in listar() if x["id"] == i), None); exigir(x, "app não encontrado no portfólio", 404); return x
def gravar(u, b):
    d = {k: str(b.get(k) or "").strip()[:n] for k, n in CAMPOS.items()}; exigir(d["nome"], "informe o nome"); i = str(b.get("id") or "") or slug(d["nome"]); exigir(re.fullmatch(r"[a-z0-9][a-z0-9-]{1,31}", i), "identificador inválido")
    for k in ("url", "codigo", "prototipo"): exigir(not d[k] or re.fullmatch(r"https://[^\s\"'<>]+", d[k]), f"{dict(url='endereço', codigo='código', prototipo='protótipo')[k]}: use https://")
    d |= {"icone": d["icone"] or "🧩", "area": d["area"] or "Outros", "loja": b.get("loja") is not False, "publico": b.get("publico") is not False, "privado": b.get("privado") is True}
    with db() as c:
        r = c.execute("SELECT ordem FROM portfolio WHERE id=?", (i,)).fetchone(); exigir(b.get("id") or not r, "já existe um app com esse nome", 409); n = r[0] if r else c.execute("SELECT COALESCE(MAX(ordem),0)+1 FROM portfolio").fetchone()[0]
        c.execute("INSERT OR REPLACE INTO portfolio VALUES(?,?,'{}',?)", (i, json.dumps({"id": i, **d}, ensure_ascii=False), n))
    auditar(u, "portfolio_salvo", i, d["nome"]); return {"id": i}
def ligar(i, pid):
    """Liga o app a um projeto do Estaleiro (é dele que vem o plano de negócios)."""
    with db() as c: r = c.execute("SELECT dados FROM portfolio WHERE id=?", (i,)).fetchone(); c.execute("UPDATE portfolio SET dados=? WHERE id=?", (json.dumps({**json.loads(r[0]), "projeto": pid}, ensure_ascii=False), i))
def excluir(u, i):
    x = um(i)
    with db() as c: c.execute("DELETE FROM portfolio WHERE id=?", (i,))
    auditar(u, "portfolio_excluido", i, x["nome"])
def _bate(url):
    """GET sem seguir redirecionamento e só em endereço público. Qualquer resposta abaixo de 500 conta como no ar."""
    u = urlsplit(url)
    try:
        ip = socket.getaddrinfo(u.hostname, u.port or 443, type=socket.SOCK_STREAM)[0][4][0]
        if not ipaddress.ip_address(ip).is_global: return {"ok": False, "motivo": "endereço interno"}
        x = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=10, context=ssl.create_default_context())
        try: x.request("GET", u.path or "/", headers={"User-Agent": "Estaleiro/1.1", "Accept": "text/html"}); s = x.getresponse().status
        finally: x.close()
        return {"ok": s < 500 and s != 404, "motivo": f"respondeu {s}"}
    except socket.gaierror: return {"ok": False, "motivo": "endereço não existe no DNS"}
    except ssl.SSLError: return {"ok": False, "motivo": "certificado HTTPS com problema"}
    except (OSError, ValueError, http.client.HTTPException): return {"ok": False, "motivo": "não respondeu"}
def conferir_rede(u):
    L = [x for x in listar() if x.get("url")]
    with concurrent.futures.ThreadPoolExecutor(8) as ex: R = list(ex.map(lambda x: _bate(x["url"]), L))
    with db() as c:
        for x, r in zip(L, R): c.execute("UPDATE portfolio SET rede=? WHERE id=?", (json.dumps({**r, "em": time.time()}, ensure_ascii=False), x["id"]))
    auditar(u, "portfolio_conferido", "", f"{sum(r['ok'] for r in R)} de {len(R)} no ar"); return {"no_ar": sum(r["ok"] for r in R), "total": len(R)}
def _escolha(ids): L = [x for x in listar() if x["id"] in set(ids)]; exigir(L, "escolha ao menos um app"); return L
def ao_hub(u, ids):
    """Registra no hub os apps que já rodam em endereço próprio. Entram como rascunho restrito; nada é publicado aqui."""
    st = osm3d.estado(u); dom = urlsplit(st["hub"].get("url") or "").hostname or ""; fim = {"registrados": [], "pulados": []}
    for x in _escolha(ids):
        h = urlsplit(x.get("url") or "").hostname
        m = "não tem endereço próprio" if not h else "é o próprio OS" if h == dom or h.endswith("." + dom) else "já está no hub" if x["id"] in st["loja"] or x["id"] in {i["id"] for i in st["itens"]} else ""
        if not m:
            try: osm3d.publicar(u, x["id"], {"name": x["nome"][:40], "icon": x["icone"], "description": x["descricao"][:200], "upstream": x["url"], "subdomain": x["id"], "category": x["area"][:30], "tagline": _frase(x["descricao"], 120), "status": "draft", "visibility": "restricted"}); fim["registrados"].append(x["nome"]); continue
            except Erro as e: m = str(e)
        fim["pulados"].append({"nome": x["nome"], "motivo": m})
    auditar(u, "portfolio_no_hub", "", ", ".join(fim["registrados"])); return fim
def _frase(t, n):
    f = re.split(r"(?<=[.:])\s", t)[0].rstrip(":"); return f if len(f) <= n else f[:n - 1].rsplit(" ", 1)[0] + "…"
def ao_shark(u, ids):
    """Acrescenta os apps ao portfólio do SHARK. Guarda antes uma cópia do quadro e não altera o que já existe lá."""
    q = shark._req("GET", "/api/board"); exigir(isinstance(q.get("projects"), list), "o SHARK devolveu um quadro em formato inesperado", 502); L = _escolha(ids)
    f = os.path.join(DADOS, "shark-antes-%d.json" % time.time())
    with os.fdopen(os.open(f, os.O_CREAT | os.O_WRONLY, 0o600), "w") as s: json.dump(q, s, ensure_ascii=False)
    tem = {str(p.get("id")) for p in q["projects"]}; nomes = {str(p.get("name", "")).strip().lower() for p in q["projects"]}; t = time.localtime(); mes = lambda k: "%04d-%02d" % ((t.tm_year * 12 + t.tm_mon - 1 + k) // 12, (t.tm_year * 12 + t.tm_mon - 1 + k) % 12 + 1); cs = q.setdefault("companies", []); novos = []
    for x in L:
        if "port-" + x["id"] in tem or x["nome"].lower() in nomes: continue
        no_ar = x["situacao"] in ("no_ar", "instalado"); fato = lambda c, r, v: {"campo": "nota", "categoria": c, "rotulo": r, "valor": v, "alvos": ["projeto"], "origem": "referencia", "fonte": "Portfólio do Estaleiro", "conf": .9}
        novos.append({"id": "port-" + x["id"], "kind": "project", "companyId": None, "name": x["nome"], "pil": 4, "owner": "", "start": mes(0), "end": mes(11), "budget": 0, "spent": 0, "roi": 0, "ret": 0, "risk": 50, "ready": 60 if no_ar else 30, "comp": 50, "reg": 1, "vpl": "", "pay": "", "phase": None, "sum": x["descricao"], "th": "", "rk": [{"c": 0, "x": x["falta"]}] if x.get("falta") else [], "ms": [], "sector": x["area"], "region": "Brasil",
                      "facts": [fato("identidade", "Área", x["area"])] + ([fato("produto", "Endereço", x["url"])] if x.get("url") else []) + ([fato("tecnologia", "Código", x["codigo"])] if x.get("codigo") else []) + [fato("identidade", "Números financeiros", "ainda não informados: orçamento, ROI e risco estão com valores neutros")], "profile": {"resumo": x["descricao"], "estagio": "Protótipo/MVP" if not no_ar else ""}, "src": {"urls": [x["url"]] if x.get("url") else []}, "ava": {"hue": sum(map(ord, x["id"])) * 37 % 360, "shape": len(x["id"]) % 3}, "lang": "pt", "tr": {}})
    if novos:
        if len(cs) == 1:      # com uma só empresa cadastrada, os apps entram nela; com várias, quem decide é a pessoa
            for n in novos: n["companyId"] = cs[0].get("id")
        q["projects"] += novos; q["updated"] = max(int(time.time() * 1000), int(q.get("updated") or 0) + 1)      # sem data nova, o navegador do SHARK regrava a cópia antiga por cima
        shark._req("PUT", "/api/board", q)
    auditar(u, "portfolio_no_shark", "", f"{len(novos)} novos"); return {"novos": len(novos), "ja_estavam": len(L) - len(novos)}
