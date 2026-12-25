#!/usr/bin/env python3
"""Confere um .m3dapp com o validador do próprio OS e com regras extras de integração, segurança e uso offline.
Terminal: python3 verificador.py pacote.m3dapp [--estrito]"""
import ast, hashlib, io, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, zipfile
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AQUI, "vendor"))
import m3d_packages as PK
RESERVADOS = {"www", "api", "admin", "hub", "console", "mail", "smtp", "ftp", "ns1", "ns2", "login", "pay", "static"}
SEGREDO = re.compile(r"sk-ant-[\w-]{20,}|sk_(?:live|test)_\w{16,}|\bsk-[A-Za-z0-9]{32,}|AKIA[0-9A-Z]{16}|AIza[\w-]{35}|gh[pousr]_\w{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|APP_USR-[\w-]{30,}")
PERIGO = {"subprocess", "ctypes", "socket", "multiprocessing", "pickle", "marshal", "shutil", "importlib", "pty", "signal", "resource"}

def pelo_os(caminho, sha):
    """Roda m3d_packages.stage, a mesma função que o servidor usa no envio, com banco e pasta temporários."""
    t = tempfile.mkdtemp(prefix="estaleiro-"); velho = os.environ.pop("M3D_SVC_DIR", None)
    try:
        c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row; c.execute("CREATE TABLE apps(id TEXT PRIMARY KEY, name TEXT, icon TEXT, kinds TEXT, description TEXT)")
        S = type("S", (), {"DB": os.path.join(t, "m3d.db")}); return PK.stage(S, c, caminho, sha)
    finally:
        if velho is not None: os.environ["M3D_SVC_DIR"] = velho
        shutil.rmtree(t, ignore_errors=True)
def arquivos(b):
    """Conteúdo do pacote, com os mesmos nomes normalizados que o OS usa."""
    f, p = tempfile.mkstemp(); os.close(f)
    try:
        open(p, "wb").write(b); out = {}
        for n, _, tam, rd in PK.read_archive(p):
            if tam <= 4 << 20:
                with rd() as x: out[n] = x.read()
        return out
    finally: os.remove(p)
def js_ok(codigo):
    """Confere a sintaxe com o node, sem executar. None: node ausente."""
    if not shutil.which("node"): return None
    f, p = tempfile.mkstemp(suffix=".js"); os.close(f)
    try:
        open(p, "w", encoding="utf-8").write(codigo); r = subprocess.run(["node", "--check", p], capture_output=True, text=True, timeout=20)
        if not r.returncode: return ""
        linhas = [l for l in r.stderr.splitlines() if l.strip()]; return next((l for l in linhas if "Error" in l), "erro de sintaxe")[:200]
    except (OSError, subprocess.TimeoutExpired): return None
    finally: os.remove(p)

def verificar(b, estrito=False):
    """Devolve {ok, sha256, manifesto, erros, avisos, itens:[{item, situacao, detalhe}]}. estrito: código gerado aqui, avisos de segurança viram erro."""
    sha = hashlib.sha256(b).hexdigest(); r = {"ok": False, "sha256": sha, "bytes": len(b), "manifesto": None, "erros": [], "avisos": [], "itens": []}
    E, W = r["erros"].append, r["avisos"].append; grave = E if estrito else W
    item = lambda n, s, d="": r["itens"].append({"item": n, "situacao": s, "detalhe": d})
    f, p = tempfile.mkstemp(); os.close(f)
    try:
        open(p, "wb").write(b); pv = pelo_os(p, sha)
    except Exception as x:
        E(str(x) if isinstance(x, ValueError) else "arquivo corrompido ou ilegível"); item("Aceito pelo OS", "falha", r["erros"][0]); return r
    finally: os.remove(p)
    m = r["manifesto"] = pv["manifest"]; r["avisos"] += pv["warnings"]; F = arquivos(b); T = {n: x.decode("utf-8", "replace") for n, x in F.items() if re.search(r"\.(html?|css|m?js|py|json|md|txt|ya?ml|env|sh|ts)$|Dockerfile$|/\.env[^/]*$", n)}
    r["arquivos"] = pv["files"]; item("Aceito pelo OS", "ok", f"{pv['files']} arquivo(s), {len(b) // 1024 + 1} KB")
    for n, t in T.items():
        if SEGREDO.search(t): E(f"possível segredo em {n}: tire a chave do pacote")
    for n in F:
        if os.path.basename(n).startswith(".env") and not n.endswith(("example", "sample")): E(f"{n} não deve ir no pacote")
        if n.endswith((".pem", ".key", ".p8", ".p12")): E(f"{n} parece uma chave privada")
    item("Sem segredos no pacote", "falha" if r["erros"] else "ok"); h = m.get("hub") or {}; t = m["type"]
    if (h.get("subdomain") or m["id"]) in RESERVADOS: E("o subdomínio é reservado pelo hub")
    tela = {"client": m.get("web"), "module": m.get("ui") or "ui/index.html"}.get(t); html = T.get(tela, "") if tela else T.get("app/static/index.html", "")
    if t == "client" and not m.get("web"): W("client sem web: aparece no catálogo, mas não abre no painel"); item("Tela", "falha", "sem web")
    if html: _tela(html, t, E, W, grave, item, estrito)
    if t == "service": _servico(m, T, E, W, grave, item, estrito)
    if t == "module": item("Loja", "não se aplica", "módulos aparecem só no console")
    else: item("Loja", "ok" if h.get("tagline") and h.get("category") else "atenção", "bloco hub com frase e categoria" if h.get("tagline") and h.get("category") else "sem frase ou categoria; complete na liberação")
    r["ok"] = not r["erros"]; r["avisos"] = list(dict.fromkeys(r["avisos"])); return r

def _tela(html, t, E, W, grave, item, estrito):
    base = [n for n, ok in (("title", re.search(r"<title[^>]*>[^<]+", html, re.I)), ("viewport", re.search(r"name=[\"']?viewport", html, re.I)), ("lang", re.search(r"<html[^>]*\blang=", html, re.I))) if not ok]
    if base: grave("faltam na página: " + ", ".join(base))
    item("Página completa", "atenção" if base else "ok", ", ".join(base))
    codigo = "\n;\n".join(x for a, x in re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.I | re.S) if not re.search(r"\bsrc=|type=[\"']?(?:application|text/(?!javascript)|importmap|module)", a, re.I))
    ex = js_ok(codigo) if codigo.strip() else ""
    if ex: E("erro no JavaScript da página: " + ex)
    fora = sorted(set(re.findall(r"<(?:script|link|img|iframe|video|audio|source)\b[^>]*?\b(?:src|href)=[\"']((?:https?:)?//[^\"']+)", html, re.I) + re.findall(r"(?:@import\s+[\"']?|url\([\"']?)((?:https?:)?//[^\"')\s]+)", html)))
    if fora: grave("recursos de fora do pacote (não abrem offline): " + ", ".join(fora[:4]))
    if re.search(r"\bfetch\(\s*[\"'`]https?://", codigo): W("a tela chama um endereço externo: exige internet")
    item("Abre sem internet", "atenção" if fora else "ok", f"{len(fora)} recurso(s) externo(s)" if fora else "")
    if re.search(r"\beval\(|new Function\(|document\.write\(", codigo): grave("uso de eval, new Function ou document.write")
    if t == "client":
        ruins = [n for n, x in (("IndexedDB", r"\bindexedDB\b"), ("cookies", r"document\.cookie"), ("service worker", r"serviceWorker")) if re.search(x, codigo)]
        if ruins: grave("não funciona na estação: " + ", ".join(ruins))
        usa = re.findall(r"\bm3d\.(balance|charge|getData|setData|me)\s*\(", codigo); sem = sorted({u for u in usa if not re.search(r"m3d\??\.%s(?!\s*\()|m3d\.%s\?\.|[\"']%s[\"']\s+in\s" % (u, u, u), codigo)})
        if sem: grave("m3d." + ", m3d.".join(sem) + " só existe(m) no painel: teste antes de chamar (if (window.m3d && m3d.%s))" % sem[0])
        item("Funciona na estação e no painel", "atenção" if ruins or sem else "ok"); item("Dados do usuário", "ok" if re.search(r"localStorage|m3d\??\.(getData|setData)", codigo) else "atenção", "" if re.search(r"localStorage|m3d\??\.(getData|setData)", codigo) else "o app não guarda nada")
        item("Carteira TM3D", "ok" if "charge" in usa else "não usa")
    if t == "module" and re.search(r"\bfetch\(|XMLHttpRequest|WebSocket", codigo): grave("módulos do console não têm acesso à rede")

def _servico(m, T, E, W, grave, item, estrito):
    rt = m["runtime"]; cfg = m[rt]; porta = cfg.get("port") or cfg.get("ports")
    if not porta: W("serviço sem porta: roda, mas não tem tela no painel")
    item("Porta declarada", "ok" if porta else "atenção", str(porta or "")); tudo = "\n".join(x for n, x in T.items() if n.endswith((".py", ".js", ".mjs", ".ts")) and "node_modules/" not in n); sdk = "app/m3d_sdk.py" in T
    if rt != "docker": W(f"O runtime {rt} roda com o usuário do servidor, sem isolamento. Revise o código ou use docker.")
    if rt == "docker" and cfg.get("data"): W("docker com data: o contêiner pode não ter permissão de gravar em /data, porque a pasta pertence ao usuário do servidor. Teste antes de publicar.")
    item("Isolamento", "ok" if rt == "docker" else "atenção", "contêiner sem privilégios" if rt == "docker" else "sem isolamento")
    if porta and tudo and not re.search(r"\bPORT\b", tudo): W("o código não lê a variável PORT; confira se ele escuta na porta do manifesto")
    saude = "/health" in tudo; item("Rota /health", "ok" if saude else "atenção", "" if saude else "não encontrada")
    ident = bool(re.search(r"app/v1/|m3d_sdk", tudo)); so = bool(re.search(r"x-m3d-user", tudo, re.I)) and not ident
    if so: grave("o app confia em X-M3D-User sem validar X-M3D-Token na API do hub")
    item("Identidade do usuário", "ok" if ident else "atenção", "token validado no hub" if ident else "confia no cabeçalho" if so else "não usa a identidade do hub")
    item("Carteira TM3D", "ok" if re.search(r"app/v1/charge|[\"'/]charge[\"']|\.cobrar\(", tudo.replace(T.get("app/m3d_sdk.py", ""), "") if sdk else tudo) else "não usa")
    for n, x in T.items():
        if n.endswith(".py"):
            try: a = ast.parse(x)
            except SyntaxError as e: E(f"erro de sintaxe em {n}, linha {e.lineno}: {e.msg}"); continue
            if n in ("app/m3d_sdk.py", "app/server.py") and sdk: continue
            if estrito: _python(n, a, E, m)
        elif n.endswith((".js", ".mjs")) and "/node_modules/" not in n and n.startswith("app/static/"):
            e = js_ok(x)
            if e: E(f"erro no JavaScript de {n}: {e}")
def _python(n, a, E, m):
    """Regras para código gerado: só biblioteca padrão, sem processos, sem execução dinâmica."""
    std = getattr(sys, "stdlib_module_names", None); rotas = set()
    for x in ast.walk(a):
        nomes = [i.name.split(".")[0] for i in x.names] if isinstance(x, ast.Import) else [(x.module or "").split(".")[0]] if isinstance(x, ast.ImportFrom) else []
        for k in nomes:
            if k in PERIGO: E(f"{n}: import {k} não é permitido em código gerado")
            elif std and k not in std and k != "m3d_sdk": E(f"{n}: {k} não é da biblioteca padrão")
        if isinstance(x, ast.ImportFrom) and x.module == "m3d_sdk" and any(i.name == "banco" for i in x.names) and m["runtime"] == "docker": E(f"{n}: banco() exige dados compartilhados (runtime process)")
        if isinstance(x, ast.Call):
            c = x.func
            if isinstance(c, ast.Name) and c.id in ("eval", "exec", "compile", "__import__", "open"): E(f"{n}, linha {x.lineno}: {c.id}() não é permitido em código gerado")
            if isinstance(c, ast.Attribute) and isinstance(c.value, ast.Name) and c.value.id == "os" and c.attr not in ("getenv",): E(f"{n}, linha {x.lineno}: os.{c.attr}() não é permitido em código gerado")
            if isinstance(c, ast.Name) and c.id == "rota" and len(x.args) == 2 and all(isinstance(y, ast.Constant) for y in x.args): rotas.add(tuple(y.value for y in x.args))
    if n == "app/app.py":
        if not rotas: E("app/app.py não registra nenhuma rota com @rota(metodo, caminho)")
        for me, c in rotas:
            if me not in ("GET", "POST", "PUT", "DELETE") or not str(c).startswith("/api/"): E(f"rota inválida {me} {c}: use GET, POST, PUT ou DELETE e caminho /api/...")

if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(a) != 1: sys.exit(__doc__)
    r = verificar(open(a[0], "rb").read(), "--estrito" in sys.argv)
    print(("✔ aceito" if r["ok"] else "✖ recusado") + "  sha256 " + r["sha256"])
    for i in r["itens"]: print(f"  {'✔' if i['situacao'] == 'ok' else '✖' if i['situacao'] == 'falha' else '·'} {i['item']}: {i['situacao']} {i['detalhe']}")
    for x in r["erros"]: print("  ERRO ", x)
    for x in r["avisos"]: print("  aviso", x)
    sys.exit(0 if r["ok"] else 1)
