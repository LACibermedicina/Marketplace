"""Cliente do console do OS.m3d.pro. A sessão (senha + 2FA do administrador) fica só na memória e vence com a do console."""
import http.client, json, os, ssl, threading, time
from urllib.parse import quote, urlsplit
from nucleo import DADOS, Erro, conf, exigir, gravar_conf

SES, TR = {}, threading.Lock()      # usuário do Estaleiro -> (sessão, administrador, vence)
def ca_padrao():
    p = os.path.abspath(os.path.join(DADOS, "..", "..", "..", "pki", "ca.crt")); return p if os.path.isfile(p) else ""      # <dados do OS>/services/data/estaleiro -> <dados do OS>/pki
def _req(m, p, corpo=None, sessao=None, tempo=60):
    base = urlsplit(str(conf("os_url")).rstrip("/")); exigir(base.scheme in ("http", "https") and base.hostname, "informe o endereço do console do OS em Ajustes")
    exigir(base.scheme == "https" or base.hostname in ("127.0.0.1", "localhost"), "o console do OS precisa de https (http só em 127.0.0.1)")
    if base.scheme == "https":
        ctx = ssl.create_default_context(); ca = conf("os_ca") or ca_padrao()
        if ca:
            try: ctx.load_verify_locations(ca)
            except (OSError, ssl.SSLError): raise Erro("não consegui ler o certificado da CA informado em Ajustes")
        x = http.client.HTTPSConnection(base.hostname, base.port or 443, timeout=tempo, context=ctx)
    else: x = http.client.HTTPConnection(base.hostname, base.port or 80, timeout=tempo)
    h = {"Authorization": "Bearer " + sessao} if sessao else {}
    if corpo is not None and not isinstance(corpo, bytes): corpo = json.dumps(corpo).encode(); h["Content-Type"] = "application/json"
    try: x.request(m, base.path + p, corpo, h); r = x.getresponse(); b = r.read(8 << 20)
    except ssl.SSLCertVerificationError: raise Erro("o certificado do console não é reconhecido; informe o ca.crt do OS em Ajustes", 502)
    except (OSError, http.client.HTTPException) as e: raise Erro(f"sem conexão com o console do OS ({e})", 502)
    finally: x.close()
    try: j = json.loads(b)
    except ValueError: raise Erro(f"o endereço do console respondeu {r.status}, mas não como o OS", 502)
    if r.status >= 400: raise Erro("OS: " + str(j.get("error", r.status) if isinstance(j, dict) else r.status), 401 if r.status == 401 and not sessao else 409 if r.status == 401 else 502 if r.status >= 500 else 400)
    return j

def entrar(u, admin, senha, otp):
    j = _req("POST", "/admin/login", {"user": admin, "password": senha, "otp": otp}); exigir(j.get("session"), "este administrador ainda precisa concluir o primeiro acesso no console do OS")
    with TR: SES[u] = (j["session"], admin, time.time() + 1700)
    try: st = estado(u)
    except Erro:
        sair(u); raise
    gravar_conf({"portas_os": sorted({p for x in st["itens"] for p in x["portas"]})}); return st
def sair(u):
    with TR: SES.pop(u, None)
def sessao(u):
    with TR: s = SES.get(u)
    if not s or s[2] < time.time(): sair(u); raise Erro("entre no console do OS para liberar (senha e código 2FA)", 409)
    return s[0]
def aberta(u):
    with TR: s = SES.get(u)
    return {"admin": s[1], "vence": s[2]} if s and s[2] > time.time() else None
def _portas(p):
    if isinstance(p, int): return [p]
    return [int(x.split(":")[0]) for x in p or [] if isinstance(x, str) and x.split(":")[0].isdigit()] if isinstance(p, list) else []
def estado(u):
    s = sessao(u); k = _req("GET", "/admin/packages", sessao=s); h = _req("GET", "/admin/hub", sessao=s); loja = {a["id"]: a for a in h.get("apps", [])}
    it = [{"id": x["id"], "nome": x["name"], "versao": x["version"], "tipo": x["type"], "runtime": x["runtime"], "icone": x.get("icon"), "situacao": x["status"], "portas": _portas(x.get("ports"))} for x in k["itens"]]
    return {"ativado": k["ativado"], "docker": k["docker"], "pm2": k["pm2"], "max_mb": k["max_mb"], "itens": it, "hub": h.get("config", {}),
            "loja": {i: {q: a.get(q) for q in ("status", "visibility", "price", "billing", "subdomain", "url", "revenue", "upstream", "name", "icon")} | {"instalados": len(a.get("installed", []))} for i, a in loja.items()}, "usuarios": [w["user"] for w in h.get("wallets", [])]}

def instalar(u, zipb, sha, m, nosso, substituir):
    """Envia, confere a prévia do servidor contra o que foi aprovado e só então confirma."""
    st = estado(u); exigir(st["ativado"], "a instalação de apps está desativada no OS (M3D_ALLOW_APP_INSTALL=1)")
    eu = {p for p in _portas((m.get("process") or m.get("pm2") or {}).get("port") or (m.get("docker") or {}).get("ports"))}
    for x in st["itens"]: exigir(x["id"] == m["id"] or not eu & set(x["portas"]), f"a porta {min(eu, default='')} já é usada por {x['nome']} no OS. Use Refazer com outra porta.", 409)
    if m.get("runtime") == "docker": exigir(st["docker"], "o Docker não está instalado no servidor do OS. Refaça o pacote com o runtime process ou instale o Docker.", 409)
    if m.get("runtime") == "pm2": exigir(st["pm2"], "o PM2 não está instalado no servidor do OS", 409)
    s = sessao(u); pv = _req("POST", "/admin/packages", zipb, s, 300)
    exigir(pv["sha256"] == sha and pv["manifest"] == m, "o OS recebeu um conteúdo diferente do aprovado; nada foi instalado", 409)
    exigir(not pv["replaces"] or nosso or substituir, f"já existe no OS um app com o id {m['id']} que não saiu do Estaleiro", 409)
    r = _req("POST", f"/admin/packages/{pv['token']}/install", {"start": m["type"] == "service"}, s, 660)
    return {"estado": r.get("estado", "instalado"), "avisos": pv.get("warnings", [])}
def publicar(u, i, campos, usuarios=()):
    s = sessao(u); r = _req("POST", "/admin/hub/apps", {"id": i, **campos}, s)
    for n in usuarios: _req("POST", f"/admin/hub/apps/{quote(i, safe='')}/user", {"user": n, "allow": True}, s)
    return r
def acao(u, i, verbo):
    exigir(verbo in ("start", "stop", "restart"), "ação inválida"); return _req("POST", f"/admin/packages/{quote(i, safe='')}/{verbo}", {}, sessao(u), 660)
def logs(u, i): return _req("GET", f"/admin/packages/{quote(i, safe='')}/logs", sessao=sessao(u)).get("log", "")
