"""Estaleiro - base: banco, configuração, papéis, auditoria e tarefas em segundo plano. Só biblioteca padrão."""
import contextlib, json, os, re, secrets, sqlite3, threading, time, traceback

DADOS = os.environ.get("M3D_APP_DATA") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dados")
os.makedirs(os.path.join(DADOS, "pacotes"), mode=0o700, exist_ok=True)
BANCO = os.path.join(DADOS, "estaleiro.db")
PAPEIS = ("visitante", "autor", "gestor")
SEGREDOS = ("claude_chave", "shark_senha")          # nunca voltam para o navegador
HUB_URL = os.environ.get("M3D_APP_URL_HUB", "").rstrip("/")

class Erro(Exception):
    def __init__(s, msg, codigo=400): super().__init__(msg); s.codigo = codigo
def exigir(ok, msg, codigo=400):
    if not ok: raise Erro(msg, codigo)

@contextlib.contextmanager
def db():
    c = sqlite3.connect(BANCO, timeout=20); c.row_factory = sqlite3.Row
    try:
        with c: yield c
    finally: c.close()

def iniciar():
    novo = not os.path.exists(BANCO)
    if novo: os.close(os.open(BANCO, os.O_CREAT | os.O_WRONLY, 0o600))      # guarda chaves: só o dono lê
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS papeis(usuario TEXT PRIMARY KEY, papel TEXT);
        CREATE TABLE IF NOT EXISTS projetos(id TEXT PRIMARY KEY, dono TEXT, nome TEXT, dados TEXT, criado REAL, atualizado REAL);
        CREATE TABLE IF NOT EXISTS pacotes(id TEXT PRIMARY KEY, projeto TEXT, dono TEXT, espec TEXT, estado_os TEXT DEFAULT '', versao_os TEXT DEFAULT '', loja TEXT DEFAULT '{}', criado REAL);
        CREATE TABLE IF NOT EXISTS versoes(id TEXT PRIMARY KEY, pacote TEXT, versao TEXT, estado TEXT, origem TEXT, sha256 TEXT, manifesto TEXT, relatorio TEXT, fonte TEXT,
            criado REAL, por TEXT, aprovado REAL, aprovado_por TEXT, instalado REAL, UNIQUE(pacote, versao));
        CREATE TABLE IF NOT EXISTS tarefas(id TEXT PRIMARY KEY, projeto TEXT, tipo TEXT, alvo TEXT, usuario TEXT, estado TEXT, mensagem TEXT, uso TEXT, criado REAL, fim REAL);
        CREATE TABLE IF NOT EXISTS auditoria(id INTEGER PRIMARY KEY, ts REAL, usuario TEXT, acao TEXT, alvo TEXT, detalhe TEXT);""")
        c.execute("UPDATE tarefas SET estado='erro', mensagem='interrompida pelo reinício do serviço; rode de novo', fim=? WHERE estado='rodando'", (time.time(),))
    if not conf("ativado"):
        cod = conf("codigo") or secrets.token_hex(5); gravar_conf({"codigo": cod})
        arq = os.environ.get("ESTALEIRO_ARQ_CODIGO")      # em domínio próprio o código vai para um arquivo, não para o registro
        if arq:
            with os.fdopen(os.open(arq, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w") as f: f.write(cod + "\n")
        else: print(f"[estaleiro] CÓDIGO DE ATIVAÇÃO: {cod}  (digite em Ajustes para virar gestor)", flush=True)

PADRAO = {"portfolio_fonte": "https://github.com/LACibermedicina/portifolio", "visita_livre": True, "claude_modelo": "claude-opus-5-6", "claude_modelo_plano": "claude-sonnet-5-6", "claude_url": "https://api.anthropic.com", "claude_versao": "2026-10-21", "claude_esforco": "high", "claude_max": 64000,
          "ia_plano": "auto", "shark_url": "https://shark.m3d.pro", "shark_usuario": "", "os_url": os.environ.get("ESTALEIRO_OS_URL") or ((HUB_URL + "/console") if HUB_URL else ""), "os_ca": os.environ.get("ESTALEIRO_OS_CA", ""),
          "papel_padrao": "visitante", "custo_plano": 0, "custo_escopo": 0, "custo_pacote": 0, "tentativas": 3, "porta_inicial": 9410, "portas_os": []}
def conf(k=None):
    with db() as c:
        if k: r = c.execute("SELECT v FROM config WHERE k=?", (k,)).fetchone(); return json.loads(r[0]) if r else PADRAO.get(k)
        return {**PADRAO, **{r["k"]: json.loads(r["v"]) for r in c.execute("SELECT * FROM config")}}
def gravar_conf(d):
    with db() as c:
        for k, v in d.items(): c.execute("INSERT OR REPLACE INTO config VALUES(?,?)", (k, json.dumps(v)))

def papel(u):
    with db() as c: r = c.execute("SELECT papel FROM papeis WHERE usuario=?", (u,)).fetchone()
    return r[0] if r else conf("papel_padrao")
def pode(u, minimo): return PAPEIS.index(papel(u)) >= PAPEIS.index(minimo)
def auditar(u, acao, alvo="", detalhe=""):
    with db() as c: c.execute("INSERT INTO auditoria(ts,usuario,acao,alvo,detalhe) VALUES(?,?,?,?,?)", (time.time(), u, acao, alvo, str(detalhe)[:500]))

# ---------- projetos ----------
def projeto(i, u=None):
    with db() as c: r = c.execute("SELECT * FROM projetos WHERE id=?", (i,)).fetchone()
    exigir(r and (u is None or r["dono"] == u or papel(u) == "gestor"), "projeto não encontrado", 404)
    return {**dict(r), "dados": json.loads(r["dados"])}
TRAVA = threading.RLock()
def mudar(i, fn):
    """Lê, altera e grava os dados do projeto sem corrida com as tarefas."""
    with TRAVA, db() as c:
        r = c.execute("SELECT * FROM projetos WHERE id=?", (i,)).fetchone(); exigir(r, "projeto não encontrado", 404)
        d = json.loads(r["dados"]); fn(d); nome = str(d.get("nome") or r["nome"])[:80]
        c.execute("UPDATE projetos SET dados=?, nome=?, atualizado=? WHERE id=?", (json.dumps(d, ensure_ascii=False), nome, time.time(), i)); return d
def criar_projeto(u, nome, entrada=None, **extra):
    i = "prj-" + secrets.token_hex(5); d = {"nome": nome[:80] or "Nova ideia", "entrada": {"texto": "", "docs": [], "paginas": [], "links": "", **(entrada or {})}, "plano": None, "plano_ok": None, "escopo": None, "escopo_ok": None, **extra}
    with db() as c: c.execute("INSERT INTO projetos VALUES(?,?,?,?,?,?)", (i, u, d["nome"], json.dumps(d, ensure_ascii=False), time.time(), time.time()))
    auditar(u, "projeto_criado", i, d["nome"]); return i

# ---------- tarefas ----------
def tarefa(tipo, projeto_, alvo, u, fn):
    """Roda fn(avisar) em segundo plano. fn devolve (mensagem final, uso)."""
    i = "t-" + secrets.token_hex(6)
    with TRAVA, db() as c:
        exigir(not c.execute("SELECT 1 FROM tarefas WHERE projeto=? AND tipo=? AND alvo=? AND estado='rodando'", (projeto_, tipo, alvo)).fetchone(), "isto já está sendo gerado", 409)
        exigir(c.execute("SELECT COUNT(*) FROM tarefas WHERE usuario=? AND estado='rodando'", (u,)).fetchone()[0] < 3, "você já tem 3 tarefas em andamento; aguarde uma terminar", 429)
        c.execute("INSERT INTO tarefas VALUES(?,?,?,?,?,'rodando','Começando','{}',?,NULL)", (i, projeto_, tipo, alvo, u, time.time()))
    def por(**k):
        with db() as c: c.execute("UPDATE tarefas SET " + ",".join(x + "=?" for x in k) + " WHERE id=?", (*k.values(), i))
    def rodar():
        try:
            msg, uso = fn(lambda m: por(mensagem=str(m)[:300])); por(estado="ok", mensagem=msg, uso=json.dumps(uso), fim=time.time()); auditar(u, tipo + "_pronto", alvo or projeto_, msg)
        except Erro as e: por(estado="erro", mensagem=str(e)[:900], fim=time.time())
        except Exception as e:
            traceback.print_exc(); por(estado="erro", mensagem="erro interno: " + type(e).__name__, fim=time.time())
    threading.Thread(target=rodar, daemon=True).start(); return i
def ver_tarefa(r): return {**dict(r), "uso": json.loads(r["uso"] or "{}")}

# ---------- conferência de estrutura (JSON Schema, o subconjunto usado aqui) ----------
def conferir(s, v, onde="resposta"):
    t = s.get("type"); ok = {"object": lambda: isinstance(v, dict), "array": lambda: isinstance(v, list), "string": lambda: isinstance(v, str), "number": lambda: isinstance(v, (int, float)) and not isinstance(v, bool),
                             "integer": lambda: isinstance(v, int) and not isinstance(v, bool), "boolean": lambda: isinstance(v, bool)}.get(t, lambda: True)()
    if not ok: return [f"{onde}: esperado {t}"]
    e = []
    if "enum" in s and v not in s["enum"]: e.append(f"{onde}: use um de {', '.join(map(str, s['enum']))}")
    if t == "object":
        for k, x in s.get("properties", {}).items(): e += conferir(x, v[k], f"{onde}.{k}") if k in v else [f"{onde}: falta {k}"] if k in s.get("required", []) else []
    if t == "array":
        for n, x in enumerate(v): e += conferir(s.get("items", {}), x, f"{onde}[{n}]")
    return e
def obj(**p): return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}
def lista(x): return {"type": "array", "items": x}
def um_de(*v): return {"type": "string", "enum": list(v)}
def tx(d=""): return {"type": "string", "description": d} if d else {"type": "string"}
NUM, INT, LOG = {"type": "number"}, {"type": "integer"}, {"type": "boolean"}

def slug(s, n=32):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower(); s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:n].strip("-")
    return s if len(s) > 1 else "app-" + secrets.token_hex(2)
