"""SDK dos serviços gerados pelo Estaleiro. Só biblioteca padrão. NÃO edite: é igual em todos os pacotes.

Cuida do que o OS exige: porta, /health, identidade conferida pelo hub, carteira TM3D, cofre de dados e arquivos da interface."""
import json, mimetypes, os, sqlite3, sys, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

API, CHAVE, APP = os.environ.get("M3D_HUB_API", ""), os.environ.get("M3D_APP_KEY", ""), os.environ.get("M3D_APP_ID", "app")
PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static"); ROTAS = {}; _VISTOS, _TR = {}, threading.Lock()

class Falha(Exception):
    """Interrompe o pedido com uma mensagem para o usuário: raise Falha("texto", 400)."""
    def __init__(s, msg, codigo=400): super().__init__(msg); s.codigo = codigo
def rota(metodo, caminho):
    """@rota("POST", "/api/itens"): registra uma função que recebe Pedido e devolve algo que vira JSON."""
    def f(fn): ROTAS[(metodo, caminho)] = fn; return fn
    return f
def _hub(token, caminho, metodo="GET", corpo=None):
    r = urllib.request.Request(API + "/app/v1/" + caminho, method=metodo, data=json.dumps(corpo).encode() if corpo is not None else None,
        headers={"Authorization": "Bearer " + CHAVE, "X-M3D-App": APP, "X-M3D-Token": token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=10) as x: return json.load(x)
    except urllib.error.HTTPError as e:
        try: m = json.load(e).get("error", "erro no hub")
        except ValueError: m = "erro no hub"
        raise Falha(m, e.code)
    except OSError: raise Falha("o hub não respondeu", 502)
def banco():
    """SQLite do app, comum a todos os usuários. Exige "dados_compartilhados" (runtime process)."""
    c = sqlite3.connect(os.path.join(os.environ.get("M3D_APP_DATA", "."), "app.db"), timeout=15); c.row_factory = sqlite3.Row; return c

class Pedido:
    """usuario, corpo (dict do JSON enviado) e consulta (dict da query string)."""
    def __init__(s, usuario, token, corpo, consulta): s.usuario, s._t, s.corpo, s.consulta = usuario, token, corpo, consulta
    def saldo(s): return _hub(s._t, "me")["balance"]
    def cobrar(s, creditos, motivo, chave):
        """Cobra TM3D. `chave` (8 a 80 caracteres) identifica a compra: a mesma chave nunca cobra duas vezes. Devolve True na 1ª vez."""
        return not _hub(s._t, "charge", "POST", {"amount": int(creditos), "memo": str(motivo)[:120], "key": str(chave)})["repetida"]
    def dados(s): return _hub(s._t, "data")["data"]
    def gravar(s, d): _hub(s._t, "data", "PUT", {"data": d})
def _quem(token):
    if not token: raise Falha("abra este app pelo painel do hub", 401)
    with _TR:
        v = _VISTOS.get(token)
        if v and v[1] > time.time(): return v[0]
        if len(_VISTOS) > 2000: _VISTOS.clear()
    u = _hub(token, "me")["user"]
    with _TR: _VISTOS[token] = (u, time.time() + 30)
    return u

class _H(BaseHTTPRequestHandler):
    timeout = 60
    def log_message(s, *a): pass
    def _sai(s, cod, b, tipo="application/json; charset=utf-8"):
        if not isinstance(b, bytes): b = json.dumps(b, ensure_ascii=False).encode()
        s.send_response(cod); s.send_header("Content-Type", tipo); s.send_header("Content-Length", str(len(b))); s.send_header("Cache-Control", "no-store"); s.send_header("X-Content-Type-Options", "nosniff"); s.end_headers()
        if s.command != "HEAD": s.wfile.write(b)
    def _vai(s):
        u = urlsplit(s.path)
        if u.path == "/health": return s._sai(200, {"ok": True})
        try:
            t = s.headers.get("X-M3D-Token", ""); quem = _quem(t); fn = ROTAS.get((s.command, u.path))
            if fn:
                n = int(s.headers.get("Content-Length") or 0)
                if n > 5 << 20: raise Falha("conteúdo grande demais", 413)
                try: c = json.loads(s.rfile.read(n) or b"{}")
                except ValueError: raise Falha("JSON inválido")
                if not isinstance(c, dict): raise Falha("JSON inválido")
                return s._sai(200, fn(Pedido(quem, t, c, {k: v[0] for k, v in parse_qs(u.query).items()})))
            if s.command not in ("GET", "HEAD"): raise Falha("não encontrado", 404)
            f = os.path.realpath(os.path.join(PASTA, "index.html" if u.path == "/" else u.path.lstrip("/")))
            if not f.startswith(os.path.realpath(PASTA) + os.sep) or not os.path.isfile(f): raise Falha("não encontrado", 404)
            with open(f, "rb") as x: return s._sai(200, x.read(), (mimetypes.guess_type(f)[0] or "application/octet-stream") + ("; charset=utf-8" if f.endswith((".html", ".css", ".js")) else ""))
        except Falha as e: s._sai(e.codigo, {"error": str(e)})
        except Exception as e: print("erro:", type(e).__name__, e, file=sys.stderr, flush=True); s._sai(500, {"error": "erro interno"})
    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _vai
def servir(): ThreadingHTTPServer((os.environ.get("BIND", "127.0.0.1"), int(os.environ["PORT"])), _H).serve_forever()
