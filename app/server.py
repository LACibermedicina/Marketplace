#!/usr/bin/env python3
"""Estaleiro - da ideia ao app publicado no OS.m3d.pro. Servidor HTTP e regras de acesso.
No OS: instale o .m3dapp. No computador: python3 server.py --local [usuario] (só 127.0.0.1, sem hub)."""
import hashlib, io, json, os, re, sys, threading, time, traceback, urllib.error, urllib.request, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [AQUI, os.path.join(AQUI, "vendor")]
LOCAL = (sys.argv[sys.argv.index("--local") + 1:] + ["voce"])[0] if "--local" in sys.argv else None
import nucleo as N, ia, shark, osm3d, plano as PL, gerador as G, verificador as V, leitor
DOMINIO = os.environ.get("ESTALEIRO_DOMINIO", "").lower()      # vazio: roda atrás do hub do OS
import catalogo as CT, conta, portfolio as PF, publico as PB
from nucleo import Erro, auditar, conf, db, exigir, mudar, papel, projeto
API, CHAVE, APP = os.environ.get("M3D_HUB_API", ""), os.environ.get("M3D_APP_KEY", ""), os.environ.get("M3D_APP_ID", "estaleiro"); VISTOS, TR, ERROS = {}, threading.Lock(), {}

# ---------- identidade e carteira ----------
def hub(token, p, m="GET", corpo=None):
    if LOCAL: return {"user": LOCAL, "balance": 0, "spend_limit": 0, "spent_30d": 0}
    if DOMINIO: return conta.eu(token)
    r = urllib.request.Request(API + "/app/v1/" + p, method=m, data=json.dumps(corpo).encode() if corpo is not None else None, headers={"Authorization": "Bearer " + CHAVE, "X-M3D-App": APP, "X-M3D-Token": token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=10) as x: return json.load(x)
    except urllib.error.HTTPError as e:
        try: d = json.load(e).get("error", "")
        except ValueError: d = ""
        raise Erro("hub: " + str(d or e.code), e.code)
    except OSError: raise Erro("o hub não respondeu", 502)
def quem(token):
    if LOCAL: return LOCAL
    if DOMINIO: return conta.quem(token)
    exigir(token, "abra o Estaleiro pelo painel do OS", 401)
    with TR:
        v = VISTOS.get(token)
        if v and v[1] > time.time(): return v[0]
        if len(VISTOS) > 2000: VISTOS.clear()
    u = hub(token, "me")["user"]
    with TR: VISTOS[token] = (u, time.time() + 30)
    return u

class Ped:
    """Um pedido: método, partes do caminho, consulta, usuário e corpo."""
    def __init__(s, h, m, P, q, u, t): s.h, s.m, s.P, s.q, s.u, s.t, s.papel = h, m, P, q, u, t, papel(u)
    def bruto(s, mx=30 << 20):
        n = int(s.h.headers.get("Content-Length") or 0); exigir(n <= mx, f"arquivo acima de {mx >> 20} MB", 413); return s.h.rfile.read(n)
    def js(s):
        try: j = json.loads(s.bruto(8 << 20) or b"{}")
        except ValueError: raise Erro("JSON inválido")
        exigir(isinstance(j, dict), "JSON inválido"); return j
    def precisa(s, minimo): exigir(N.pode(s.u, minimo), {"autor": "seu acesso é de visitante: peça a um gestor para liberar a criação", "gestor": "só um gestor pode fazer isso"}[minimo], 403)
    def custo(s, chave, motivo, tid):
        """Confere o saldo antes e cobra só depois de entregar. Gestor não paga."""
        n = int(conf(chave) or 0)
        if s.papel == "gestor" or LOCAL or n <= 0: return lambda: None
        me = hub(s.t, "me"); exigir(me["balance"] >= n, f"isto custa {n} TM3D e seu saldo é {me['balance']}", 402); exigir(me["spent_30d"] + n <= me["spend_limit"], f"isto custa {n} TM3D e passa do limite mensal do Estaleiro; ajuste na carteira", 402)
        def cobrar():
            try: hub(s.t, "charge", "POST", {"amount": n, "memo": motivo[:120], "key": tid})
            except Erro as e: auditar(s.u, "cobranca_falhou", tid, e)
        return cobrar

def limpo(p):
    d = p["dados"]; return {"id": p["id"], "dono": p["dono"], "nome": p["nome"], "criado": p["criado"], "atualizado": p["atualizado"], **d, "etapa": etapa(d)}
def etapa(d): return 1 if not d.get("plano") else 2 if not d.get("plano_ok") else 3 if not d.get("escopo_ok") else 4
def versao(vid):
    with db() as c: v = c.execute("SELECT * FROM versoes WHERE id=?", (vid,)).fetchone(); p = c.execute("SELECT * FROM pacotes WHERE id=?", (v["pacote"],)).fetchone() if v else None
    exigir(v, "versão não encontrada", 404); return dict(v), dict(p)
def ver_ok(r, vid):
    v, p = versao(vid); exigir(p["dono"] == r.u or r.papel == "gestor", "versão não encontrada", 404); return v, p
def zip_de(v):
    b = open(G.arquivo(v["id"]), "rb").read(); exigir(hashlib.sha256(b).hexdigest() == v["sha256"], "o arquivo guardado foi alterado; gere de novo", 409); return b
def resumo_v(v): return {k: v[k] for k in ("id", "versao", "estado", "origem", "sha256", "criado", "por", "aprovado", "aprovado_por", "instalado")} | {"editavel": bool(v["fonte"])}
def pacotes(cond="1=1", par=()):
    with db() as c:
        out = []
        for p in c.execute(f"SELECT * FROM pacotes WHERE {cond} ORDER BY criado DESC", par).fetchall():
            vs = c.execute("SELECT * FROM versoes WHERE pacote=? ORDER BY criado DESC", (p["id"],)).fetchall(); e = json.loads(p["espec"])
            out.append({"id": p["id"], "projeto": p["projeto"], "dono": p["dono"], "nome": e["name"], "icone": e["icon"], "descricao": e["description"], "tipo": e["type"], "runtime": e.get("runtime", ""), "categoria": e["hub"]["category"], "chamada": e["hub"]["tagline"], "estado_os": p["estado_os"], "versao_os": p["versao_os"], "loja": json.loads(p["loja"]), "versoes": [resumo_v(v) for v in vs]})
        return out

# ---------- rotas ----------
R = []
def rota(m, molde, minimo="visitante"):
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", molde) + "$")
    def f(fn): R.append((m, rx, minimo, fn)); return fn
    return f

@rota("GET", "/api/eu")
def _(r):
    me = hub(r.t, "me"); c = conf()
    return {"usuario": r.u, "papel": r.papel, "saldo": me["balance"], "local": bool(LOCAL), "dominio": DOMINIO, "ativado": bool(c.get("ativado")), "claude": ia.tem_claude(), "shark": shark.ligado(), "shark_url": c["shark_url"], "os_url": bool(c["os_url"]), "os": osm3d.aberta(r.u), "hub_url": N.HUB_URL, "custos": {k: c["custo_" + k] for k in ("plano", "escopo", "pacote")}, "ia_plano": "claude" if c["ia_plano"] == "claude" or c["ia_plano"] == "auto" and not shark.ligado() else "shark"}
@rota("POST", "/api/ativar")
def _(r):
    """O código só aparece no log do serviço, que o administrador do OS lê no console."""
    import hmac
    exigir(not conf("ativado"), "o Estaleiro já foi ativado; peça acesso a um gestor", 409)
    with TR: ERROS[r.u] = ERROS.get(r.u, 0) + 1; exigir(sum(ERROS.values()) <= 30, "tentativas demais; reinicie o serviço no console", 429)
    exigir(hmac.compare_digest(str(r.js().get("codigo", "")).strip().encode(), str(conf("codigo")).encode()), "código incorreto", 403)
    with db() as c: c.execute("INSERT OR REPLACE INTO papeis VALUES(?,'gestor')", (r.u,))
    N.gravar_conf({"ativado": True, "codigo": ""}); auditar(r.u, "ativado")
    try: os.remove(os.environ.get("ESTALEIRO_ARQ_CODIGO") or "")
    except OSError: pass
    return {"ok": True}

@rota("GET", "/api/projetos")
def _(r):
    with db() as c: L = c.execute("SELECT * FROM projetos" + ("" if r.papel == "gestor" else " WHERE dono=?") + " ORDER BY atualizado DESC", () if r.papel == "gestor" else (r.u,)).fetchall()
    out = []
    for p in L: d = json.loads(p["dados"]); out.append({"id": p["id"], "nome": p["nome"], "dono": p["dono"], "atualizado": p["atualizado"], "etapa": etapa(d), "resumo": (d.get("plano") or {}).get("resumo") or d["entrada"]["texto"][:220], "pacotes": len((d.get("escopo") or {}).get("pacotes", []))})
    return out
@rota("POST", "/api/projetos")
def _(r):
    b = r.js(); t = str(b.get("texto") or "").strip()[:30000]; nome = str(b.get("nome") or "").strip()[:80]
    if r.papel == "visitante":
        with db() as c: exigir(c.execute("SELECT COUNT(*) FROM projetos WHERE dono=?", (r.u,)).fetchone()[0] < 5, "visitantes podem ter até 5 ideias", 429)
    if b.get("shark"): r.precisa("autor"); x = shark.abrir(str(b["shark"])); return {"id": N.criar_projeto(r.u, x["nome"], {"docs": [{"nome": "SHARK: " + x["nome"], "texto": x["texto"]}], "links": x["links"]}, origem="SHARK", **({"shark_estudo": str(b["shark"])[2:]} if str(b["shark"]).startswith("e:") else {}))}
    exigir(t or nome, "escreva o nome ou a ideia"); return {"id": N.criar_projeto(r.u, nome or " ".join(re.split(r"[.\n!?]", t)[0].split()[:8]), {"texto": t})}
@rota("GET", "/api/projetos/{i}")
def _(r, i):
    p = limpo(projeto(i, r.u))
    with db() as c: p["tarefas"] = [N.ver_tarefa(t) for t in c.execute("SELECT * FROM tarefas WHERE projeto=? ORDER BY criado DESC LIMIT 12", (i,))]
    p["feitos"] = pacotes("projeto=?", (i,)); return p
@rota("DELETE", "/api/projetos/{i}")
def _(r, i):
    p = projeto(i, r.u)
    with db() as c:
        exigir(not c.execute("SELECT 1 FROM pacotes WHERE projeto=? AND estado_os<>''", (i,)).fetchone(), "este projeto tem app instalado no OS; desinstale no console antes de excluir", 409); vs = [x[0] for x in c.execute("SELECT v.id FROM versoes v JOIN pacotes p ON p.id=v.pacote WHERE p.projeto=?", (i,))]
        c.execute("DELETE FROM versoes WHERE pacote IN (SELECT id FROM pacotes WHERE projeto=?)", (i,)); c.execute("DELETE FROM pacotes WHERE projeto=?", (i,)); c.execute("DELETE FROM tarefas WHERE projeto=?", (i,)); c.execute("DELETE FROM projetos WHERE id=?", (i,))
    for v in vs:
        try: os.remove(G.arquivo(v))
        except OSError: pass
    auditar(r.u, "projeto_excluido", i, p["nome"]); return {"ok": True}
@rota("POST", "/api/projetos/{i}/entrada")
def _(r, i):
    projeto(i, r.u); b = r.js()
    def f(d):
        for k, mx in (("texto", 30000), ("links", 3000), ("respostas", 10000)):
            if k in b: d["entrada"][k] = str(b[k])[:mx]
        if b.get("nome"): d["nome"] = str(b["nome"]).strip()[:80] or d["nome"]
        if isinstance(b.get("tirar"), str): d["entrada"]["docs"] = [x for x in d["entrada"]["docs"] if x["nome"] != b["tirar"]]
    mudar(i, f); return {"ok": True}
@rota("POST", "/api/projetos/{i}/docs")
def _(r, i):
    """Corpo: o arquivo. Com texto=1, o corpo já é o texto extraído (PDF lido no navegador)."""
    projeto(i, r.u); nome = os.path.basename(r.q.get("nome", "documento.txt"))[:120]; b = r.bruto(25 << 20); t = b.decode("utf-8", "replace")[:200000].strip() if r.q.get("texto") == "1" else None; links = ""
    if t is None and nome.lower().endswith(".shark"):
        try: x = shark.arquivo(json.loads(b))
        except ValueError: raise Erro("arquivo .shark inválido")
        t, links = x["texto"], x["links"]
    t = leitor.ler(nome, b) if t is None else t; exigir(t, f"{nome} não tem texto legível (documento escaneado?)")
    def f(d):
        e = d["entrada"]; e["docs"] = [x for x in e["docs"] if x["nome"] != nome] + [{"nome": nome, "texto": t}]; exigir(len(e["docs"]) <= 10 and sum(len(x["texto"]) for x in e["docs"]) <= 600000, "documentos demais neste projeto (até 10, 600 mil caracteres)")
        if links and not e.get("links"): e["links"] = links
    mudar(i, f); return {"ok": True, "caracteres": len(t)}
@rota("POST", "/api/projetos/{i}/links", "autor")
def _(r, i):
    projeto(i, r.u); L = [x for x in re.split(r"[\s,]+", str(r.js().get("links", ""))) if x]; exigir(L, "cole ao menos um link"); ps = shark.ler_links(L)
    mudar(i, lambda d: d["entrada"].update(links="\n".join(L), paginas=ps)); return {"paginas": [{k: p[k] for k in ("url", "titulo", "erro")} for p in ps]}
@rota("POST", "/api/projetos/{i}/plano", "autor")
def _(r, i):
    p = projeto(i, r.u); pesq = r.js().get("pesquisar") is True; exigir(not pesq or ia.tem_claude(), "a pesquisa na web usa a Claude API; cadastre a chave em Ajustes"); cob = r.custo("custo_plano", "Plano de negócios: " + p["nome"], "pl-" + os.urandom(8).hex())
    def fn(av):
        uso = {}; pl = PL.gerar(p["dados"], pesq, av, uso); mudar(i, lambda d: d.update(plano=pl, plano_ok=None, nome=pl["nome"][:80] or d["nome"])); cob(); return "Plano pronto para revisão", uso
    return {"tarefa": N.tarefa("plano", i, "", r.u, fn)}
@rota("POST", "/api/projetos/{i}/plano/salvar", "autor")
def _(r, i):
    projeto(i, r.u); novo = r.js().get("plano"); exigir(isinstance(novo, dict), "plano inválido"); pl = PL.arrumar({k: v for k, v in novo.items() if k in PL.PLANO["properties"] or k in ("fontes_web", "via")}); velho = (projeto(i)["dados"].get("plano") or {}).get("financeiro", {}); nome = dict(investimento="Investimento inicial", novos_mes1="Clientes novos no mês 1", crescimento_mes_pct="Crescimento ao mês (%)", cancelamento_pct="Cancelamento ao mês (%)", ticket_mensal="Receita por cliente ao mês (R$)", custo_variavel_pct="Custo variável (%)", custo_fixo_mensal="Custo fixo ao mês (R$)")
    for k, n in nome.items():      # a tabela de origem acompanha o que foi mudado à mão
        if k in velho and velho[k] != pl["financeiro"][k]: t = n + " (ajustado)"; L = pl["financeiro"]["premissas"]; pl["financeiro"]["premissas"] = [{"item": t, "valor": f"{pl['financeiro'][k]:g}" if pl["financeiro"][k] < 1e6 else str(round(pl["financeiro"][k])), "origem": "fonte", "fonte": f"{r.u}, no lugar de {velho[k]:g}"}] + [x for x in L if x["item"] != t]
    pl = PL.arrumar(pl); mudar(i, lambda d: d.update(plano=pl, plano_ok=None, nome=pl["nome"][:80] or d["nome"])); return {"plano": pl}
@rota("POST", "/api/projetos/{i}/plano/aprovar", "autor")
def _(r, i):
    exigir(projeto(i, r.u)["dados"].get("plano"), "gere o plano antes", 409); mudar(i, lambda d: d.update(plano_ok={"por": r.u, "em": time.time()})); auditar(r.u, "plano_aprovado", i); return {"ok": True}
@rota("GET", "/api/projetos/{i}/plano.md")
def _(r, i):
    p = projeto(i, r.u); exigir(p["dados"].get("plano"), "gere o plano antes", 409); return Arq(PL.markdown(p["dados"]["plano"]).encode(), "text/markdown; charset=utf-8", G.slug(p["nome"], 60) + "-plano.md")
@rota("POST", "/api/projetos/{i}/shark", "autor")
def _(r, i):
    p = projeto(i, r.u); exigir(p["dados"].get("plano"), "gere o plano antes", 409); fe = [{"nome": x["nome"], "versao": x["versoes"][0]["versao"], "estado": x["versoes"][0]["estado"]} for x in pacotes("projeto=?", (i,)) if x["versoes"]]
    e, url = shark.enviar(i, p["dados"], fe); mudar(i, lambda d: d.update(shark_estudo=e, shark_url=url)); auditar(r.u, "enviado_ao_shark", i, e); return {"url": url}
@rota("POST", "/api/projetos/{i}/escopo", "autor")
def _(r, i):
    p = projeto(i, r.u); exigir(p["dados"].get("plano_ok"), "aprove o plano antes de definir o escopo", 409); cob = r.custo("custo_escopo", "Escopo: " + p["nome"], "es-" + os.urandom(8).hex())
    def fn(av): uso = {}; e = G.escopo(p["dados"], av, uso); mudar(i, lambda d: d.update(escopo=e, escopo_ok=None)); cob(); return f"Escopo com {len(e['pacotes'])} pacote(s)", uso
    return {"tarefa": N.tarefa("escopo", i, "", r.u, fn)}
@rota("POST", "/api/projetos/{i}/escopo/salvar", "autor")
def _(r, i): projeto(i, r.u); e = r.js().get("escopo"); exigir(isinstance(e, dict), "escopo inválido"); e = G.arrumar_escopo(e); mudar(i, lambda d: d.update(escopo=e, escopo_ok=None)); return {"escopo": e}
@rota("POST", "/api/projetos/{i}/escopo/aprovar", "autor")
def _(r, i):
    d = projeto(i, r.u)["dados"]; exigir(d.get("escopo"), "defina o escopo antes", 409)
    for p in d["escopo"]["pacotes"]: G.dono_ok(p["id"], r.u, r.papel, i)
    mudar(i, lambda d: d.update(escopo_ok={"por": r.u, "em": time.time()})); auditar(r.u, "escopo_aprovado", i); return {"ok": True}
@rota("POST", "/api/projetos/{i}/gerar/{pid}", "autor")
def _(r, i, pid):
    p = projeto(i, r.u); d = p["dados"]; exigir(d.get("escopo_ok"), "aprove o escopo antes de gerar", 409); e = next((x for x in d["escopo"]["pacotes"] if x["id"] == pid), None); exigir(e, "pacote fora do escopo", 404); instr = str(r.js().get("instrucoes") or "").strip()[:8000]; G.dono_ok(pid, r.u, r.papel, i)
    with db() as c: u = c.execute("SELECT fonte FROM versoes WHERE pacote=? AND fonte<>'' ORDER BY criado DESC LIMIT 1", (pid,)).fetchone()
    antes = json.loads(u[0]) if u and instr else None; ctx = json.dumps({k: d["plano"][k] for k in ("resumo", "problema", "solucao", "perfil")}, ensure_ascii=False); return {"tarefa": programar(r, i, e, instr, antes, ctx)}
def programar(r, proj, e, instr, antes, ctx):
    cob = r.custo("custo_pacote", "Pacote: " + e["name"], "pk-" + os.urandom(8).hex())
    def fn(av):
        uso = {}; z, rel, f, v = G.gerar(e, instr, antes, ctx, av, uso); G.guardar(e, z, rel, f, v, r.u, "alterado pelo Claude" if antes else "gerado pelo Claude", proj)
        if rel["ok"]: cob(); return f"{e['name']} {v} passou na conferência", uso
        return f"{e['name']} {v} saiu com {len(rel['erros'])} erro(s); veja o relatório e peça a correção", uso
    return N.tarefa("pacote", proj or e["id"], e["id"], r.u, fn)
@rota("GET", "/api/tarefas/{i}")
def _(r, i):
    with db() as c: t = c.execute("SELECT * FROM tarefas WHERE id=?", (i,)).fetchone()
    exigir(t and (t["usuario"] == r.u or r.papel == "gestor"), "tarefa não encontrada", 404); return N.ver_tarefa(t)
@rota("GET", "/api/shark/itens", "autor")
def _(r): return shark.itens()

@rota("GET", "/api/pacotes")
def _(r): return pacotes(*(() if r.papel == "gestor" else ("dono=?", (r.u,))))
@rota("POST", "/api/importar", "autor")
def _(r):
    meta = {k: r.q.get(k, "") for k in ("id", "name", "icon", "description", "category", "tagline", "porta")}; meta["kinds"] = [k for k in r.q.get("kinds", "").split(",") if k]; exigir(not meta["porta"] or meta["porta"].isdigit(), "porta interna inválida")
    if not meta["name"]: meta["name"] = os.path.splitext(os.path.basename(r.q.get("arquivo", "app")))[0]
    e, z, rel, fonte, v, orig = G.importar(r.bruto(), r.q.get("arquivo", ""), meta); G.dono_ok(e["id"], r.u, r.papel)
    with db() as c: exigir(not c.execute("SELECT 1 FROM versoes WHERE pacote=? AND versao=?", (e["id"], v)).fetchone(), f"a versão {v} de {e['id']} já existe; aumente version no manifesto", 409)
    return {"versao": G.guardar(e, z, rel, fonte, v, r.u, orig), "pacote": e["id"], "origem": orig}
@rota("GET", "/api/versoes/{v}")
def _(r, v):
    x, p = ver_ok(r, v); F = V.arquivos(open(G.arquivo(v), "rb").read())
    return resumo_v(x) | {"pacote": p["id"], "projeto": p["projeto"], "espec": json.loads(p["espec"]), "manifesto": json.loads(x["manifesto"]), "relatorio": json.loads(x["relatorio"]), "loja": json.loads(p["loja"]), "estado_os": p["estado_os"], "versao_os": p["versao_os"], "arquivos": [{"nome": n, "bytes": len(b), "texto": b.decode("utf-8", "replace")[:300000] if len(b) < 2 << 20 and b"\0" not in b[:4000] else None} for n, b in sorted(F.items())[:200]]}
@rota("GET", "/api/versoes/{v}/baixar", "autor")
def _(r, v): x, p = ver_ok(r, v); return Arq(zip_de(x), "application/zip", f"{p['id']}-{x['versao']}.m3dapp")
PONTE = """<script>(function(){var S={},R=%s;var L={getItem:function(k){return Object.prototype.hasOwnProperty.call(S,k)?S[k]:null},setItem:function(k,v){S[k]=String(v)},removeItem:function(k){delete S[k]},clear:function(){S={}},key:function(i){return Object.keys(S)[i]||null},get length(){return Object.keys(S).length}};
Object.defineProperty(window,"localStorage",{value:L,configurable:true});window.m3d={user:"previa",kind:"desktop",id:"previa",mode:"online"};if(R)window.fetch=function(){return Promise.resolve(new Response(JSON.stringify({error:"Prévia: as rotas do servidor só funcionam depois de instalar."}),{status:503,headers:{"Content-Type":"application/json"}}))}})()</script>"""
@rota("GET", "/api/versoes/{v}/previa")
def _(r, v): return previa(*ver_ok(r, v))
def previa(x, p):
    m = json.loads(x["manifesto"]); F = V.arquivos(zip_de(x)); t = m["type"]
    if t == "service":
        exigir("app/static/index.html" in F, "este serviço não tem tela estática para mostrar; instale para ver", 404); g = lambda n: F.get("app/static/" + n, b"").decode("utf-8", "replace"); html = G.unico({"html": g("index.html"), "css": g("style.css"), "js": g("app.js")}, json.loads(p["espec"]))[0].decode()
    else: html = F.get(m.get("web") or m.get("ui") or "ui/index.html", b"").decode("utf-8", "replace")
    exigir(html, "este app não tem tela", 404); k = re.search(r"<head[^>]*>", html, re.I) or re.search(r"<html[^>]*>", html, re.I); k = k.end() if k else 0
    return Arq((html[:k] + PONTE % ("true" if t == "service" else "false") + html[k:]).encode(), "text/html; charset=utf-8", None, "sandbox allow-scripts allow-forms allow-modals; default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob: data:; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:")
@rota("POST", "/api/versoes/{v}/alterar", "autor")
def _(r, v):
    x, p = ver_ok(r, v); exigir(x["fonte"], "este pacote não tem código que o Claude possa alterar por aqui", 409); t = str(r.js().get("instrucoes") or "").strip()[:8000]; exigir(t, "diga o que mudar"); return {"tarefa": programar(r, p["projeto"], json.loads(p["espec"]), t, json.loads(x["fonte"]), "Pacote já existente.")}
@rota("POST", "/api/versoes/{v}/refazer", "autor")
def _(r, v):
    x, p = ver_ok(r, v); e, z, rel, f, ver, o = G.refazer(x, json.loads(p["espec"]), r.u, r.js().get("runtime")); return {"versao": G.guardar(e, z, rel, f, ver, r.u, o, p["projeto"])}

# ---------- liberação ----------
def marcar(v, **k):
    with db() as c: c.execute("UPDATE versoes SET " + ",".join(x + "=?" for x in k) + " WHERE id=?", (*k.values(), v))
@rota("POST", "/api/versoes/{v}/aprovar", "gestor")
def _(r, v):
    x, p = versao(v); exigir(x["estado"] == "validada", "só uma versão validada pode ser aprovada", 409); b = zip_de(x); rel = V.verificar(b); exigir(rel["ok"], "a conferência atual reprova este pacote: " + "; ".join(rel["erros"][:3]), 409)
    marcar(v, estado="aprovada", aprovado=time.time(), aprovado_por=r.u); auditar(r.u, "versao_aprovada", p["id"], f"{x['versao']} sha256={x['sha256'][:12]}"); return {"ok": True}
@rota("POST", "/api/versoes/{v}/recusar", "gestor")
def _(r, v):
    x, p = versao(v); exigir(x["estado"] in ("validada", "aprovada"), "esta versão não está em análise", 409); m = str(r.js().get("motivo") or "").strip()[:300]; exigir(m, "diga o motivo"); marcar(v, estado="recusada", aprovado=None, aprovado_por=None); auditar(r.u, "versao_recusada", p["id"], f"{x['versao']}: {m}"); return {"ok": True}
@rota("POST", "/api/versoes/{v}/instalar", "gestor")
def _(r, v):
    x, p = versao(v); exigir(x["estado"] in ("aprovada", "instalada", "substituida"), "aprove a versão antes de instalar", 409)
    s = osm3d.instalar(r.u, zip_de(x), x["sha256"], json.loads(x["manifesto"]), bool(p["estado_os"]), r.js().get("substituir") is True)
    with db() as c:
        c.execute("UPDATE versoes SET estado='substituida' WHERE pacote=? AND estado='instalada'", (p["id"],)); c.execute("UPDATE versoes SET estado='instalada', instalado=? WHERE id=?", (time.time(), v)); c.execute("UPDATE pacotes SET estado_os='instalado', versao_os=? WHERE id=?", (x["versao"], p["id"]))
    auditar(r.u, "instalado_no_os", p["id"], f"{x['versao']} {s['estado']}"); return s
@rota("POST", "/api/pacotes/{i}/publicar", "gestor")
def _(r, i):
    with db() as c: p = c.execute("SELECT * FROM pacotes WHERE id=?", (i,)).fetchone()
    exigir(p, "pacote não encontrado", 404); exigir(p["estado_os"], "instale uma versão antes de publicar", 409); b = r.js(); campos = {k: b[k] for k in ("subdomain", "price", "billing", "category", "tagline", "visibility", "status", "spend_default") if k in b}; us = [str(u) for u in b.get("usuarios") or []][:200]
    res = osm3d.publicar(r.u, i, campos, us); loja = {**json.loads(p["loja"]), **campos, "url": res.get("url")}
    with db() as c: c.execute("UPDATE pacotes SET loja=? WHERE id=?", (json.dumps(loja), i))
    auditar(r.u, "loja_atualizada", i, f"{loja.get('status')} {loja.get('visibility')} {loja.get('price', 0)} TM3D"); return res
@rota("POST", "/api/externo", "gestor")
def _(r):
    b = r.js(); i = G.slug(b.get("id") or b.get("name") or ""); exigir(str(b.get("upstream", "")).startswith(("https://", "http://")), "informe o endereço do app (https://...)"); c_ = {"name": str(b.get("name") or i)[:40], "icon": str(b.get("icon") or "🌐")[:8], "description": str(b.get("description") or "")[:200], "upstream": b["upstream"], "subdomain": i, "status": "draft", "visibility": "restricted"}
    s = osm3d.publicar(r.u, i, c_); auditar(r.u, "externo_registrado", i, b["upstream"]); return {**s, "id": i}
@rota("POST", "/api/os/entrar", "gestor")
def _(r): b = r.js(); s = osm3d.entrar(r.u, str(b.get("usuario", "")), str(b.get("senha", "")), str(b.get("codigo", ""))); auditar(r.u, "sessao_os_aberta", str(b.get("usuario", ""))); return s
@rota("POST", "/api/os/sair", "gestor")
def _(r): osm3d.sair(r.u); return {"ok": True}
@rota("GET", "/api/os", "gestor")
def _(r):
    s = osm3d.estado(r.u); vivos = {x["id"]: x for x in s["itens"]}
    with db() as c:      # o console é a fonte da verdade: reflete desinstalações e mudanças feitas lá
        for p in c.execute("SELECT * FROM pacotes WHERE estado_os<>''").fetchall():
            o = vivos.get(p["id"]); l = s["loja"].get(p["id"])
            if not o: c.execute("UPDATE pacotes SET estado_os='', versao_os='', loja='{}' WHERE id=?", (p["id"],)); c.execute("UPDATE versoes SET estado='substituida' WHERE pacote=? AND estado='instalada'", (p["id"],))
            elif l: c.execute("UPDATE pacotes SET versao_os=?, loja=? WHERE id=?", (o["versao"], json.dumps({**json.loads(p["loja"]), **{k: l[k] for k in ("status", "visibility", "price", "billing", "subdomain", "url")}}), p["id"]))
    return s
@rota("POST", "/api/os/{i}/{verbo}", "gestor")
def _(r, i, verbo): x = osm3d.acao(r.u, i, verbo); auditar(r.u, "os_" + verbo, i); return x
@rota("GET", "/api/os/{i}/logs", "gestor")
def _(r, i): return {"log": osm3d.logs(r.u, i)}

# ---------- marketplace ----------
@rota("GET", "/api/vitrine")
def _(r):
    ap = [{k: p[k] for k in ("id", "nome", "icone", "descricao", "tipo", "categoria", "chamada", "versao_os")} | {"preco": p["loja"].get("price", 0), "cobranca": p["loja"].get("billing", "free"), "publico": p["loja"].get("visibility") == "public", "meu": p["dono"] == r.u, "copiar": any(v["editavel"] for v in p["versoes"]) and (p["dono"] == r.u or r.papel == "gestor")} for p in pacotes("estado_os<>''") if p["loja"].get("status") == "published" and (p["loja"].get("visibility") == "public" or p["dono"] == r.u or r.papel == "gestor")]
    return {"apps": ap, "portfolio": [{k: x[k] for k in ("id", "nome", "icone", "area", "descricao", "url", "situacao")} | {"quadro": bool((r.papel == "gestor" or x.get("publico", True)) and PB.quadro(x))} for x in PF.listar() if x.get("loja") and not x.get("fora_lista") and x["situacao"] != "instalado"], "bases": [{"id": k, "tipo": t, "nome": n, "icone": ic, "descricao": d, "categoria": c} for k, (t, n, ic, d, c) in G.BASES.items()]}
@rota("POST", "/api/vitrine/{i}/copiar", "autor")
def _(r, i):
    """Cria um pacote seu a partir de uma base pronta ou de um app seu já publicado."""
    b = r.js(); nome = str(b.get("nome") or "").strip()[:60]; exigir(nome, "dê um nome ao novo app")
    if i in G.BASES: e, f = G.base(i)
    else:
        with db() as c: p = c.execute("SELECT * FROM pacotes WHERE id=?", (i,)).fetchone(); v = c.execute("SELECT fonte FROM versoes WHERE pacote=? AND fonte<>'' ORDER BY criado DESC LIMIT 1", (i,)).fetchone()
        exigir(p and v and (p["dono"] == r.u or r.papel == "gestor"), "este app não pode ser copiado", 404); e, f = json.loads(p["espec"]), json.loads(v[0])
    e = {**e, "id": G.slug(b.get("id") or nome), "name": nome}; exigir(e["id"] not in V.RESERVADOS, "este id é reservado; escolha outro nome"); G.dono_ok(e["id"], r.u, r.papel)
    ver = G.proxima(e["id"]); z = G.montar(e, f, ver, G.porta(e["id"]) if e["type"] == "service" else None); rel = V.verificar(z, True); return {"versao": G.guardar(e, z, rel, f, ver, r.u, "cópia de " + i), "pacote": e["id"]}
@rota("GET", "/api/contrato")
def _(r): return {"md": G.CONTRATO, "prompt": PROMPT}
@rota("GET", "/api/contrato/{n}")
def _(r, n): exigir(n in ("PACOTE-M3DAPP.md", "m3dapp.schema.json"), "não encontrado", 404); return Arq(G.ler("contrato", n).encode(), "application/json; charset=utf-8" if n.endswith("json") else "text/markdown; charset=utf-8", n)
PROMPT = """Crie um app para o OS.m3d.pro que será importado como pacote .m3dapp.

O que o app deve fazer:
[descreva aqui: para quem é, telas, dados que guarda, o que é cobrado]

Entregue um arquivo .m3dapp (um .zip com essa extensão) que siga exatamente o contrato abaixo. Antes de entregar, percorra a lista de conferência da seção 8 e corrija o que faltar. Entregue código final, sem TODO, sem dados falsos apresentados como reais e sem CDN.

""" + G.CONTRATO

# ---------- portfólio ----------
@rota("GET", "/api/portfolio")
def _(r):
    if r.papel == "gestor":
        with db() as c: M = {m["id"]: m["estado"] for m in c.execute("SELECT id, estado FROM materiais")}
        return [{**x, "publico": x.get("publico", x.get("loja", True)), "material": M.get(x["id"], ""), "quadro": bool(PB.quadro(x, True)), "docs": PB.docs(x), "docs_rascunho": PB.docs(x, True)} for x in PF.listar()]
    return [x if r.papel == "gestor" else {k: x[k] for k in ("id", "nome", "icone", "area", "descricao", "url", "situacao", "loja", "pacote")} | {"quadro": bool(x.get("publico", x.get("loja", True)) and PB.quadro(x))} for x in PF.listar() if r.papel != "visitante" or x.get("loja")]
@rota("POST", "/api/portfolio", "gestor")
def _(r): return PF.gravar(r.u, r.js())
@rota("DELETE", "/api/portfolio/{i}", "gestor")
def _(r, i): PF.excluir(r.u, i); return {"ok": True}
@rota("POST", "/api/portfolio/acao/{q}", "gestor")
def _(r, q):
    ids = [str(x) for x in r.js().get("ids") or []][:200]
    if q == "conferir": return PF.conferir_rede(r.u)
    if q == "hub": return PF.ao_hub(r.u, ids)
    if q == "shark": return PF.ao_shark(r.u, ids)
    raise Erro("não encontrado", 404)
@rota("POST", "/api/portfolio/{i}/projeto", "autor")
def _(r, i):
    x = PF.um(i); p = PB._projeto_de(x)
    if p and (p["dono"] == r.u or r.papel == "gestor"): return {"id": p["id"]}
    pid = N.criar_projeto(r.u, x["nome"], {"texto": x["descricao"] + (f"\n\nSituação: {x['falta']}" if x.get("falta") else ""), "links": x.get("url") or ""}, origem="portfólio")
    if r.papel == "gestor": PF.ligar(i, pid)
    return {"id": pid}
@rota("POST", "/api/projetos/{i}/portfolio", "gestor")
def _(r, i):
    p = projeto(i, r.u); ja = next((x["id"] for x in PF.listar() if x.get("projeto") == i), None)
    if ja: return {"id": ja}
    pl = p["dados"].get("plano") or {}; x = PF.gravar(r.u, {"nome": p["nome"], "descricao": pl.get("pitch", {}).get("frase") or pl.get("resumo") or p["dados"]["entrada"]["texto"][:300], "area": pl.get("setor", "")[:30], "falta": "Projeto em construção no Estaleiro.", "projeto": i, "pacote": ((p["dados"].get("escopo") or {}).get("pacotes") or [{}])[0].get("id", ""), "publico": False}); return x
@rota("POST", "/api/portfolio/sincronizar", "gestor")
def _(r):
    b = r.js()
    if b.get("voltar") is True: return CT.voltar(r.u)
    if b.get("texto"): L = CT.ler(str(b["texto"])); return CT.conciliar(L, "página colada por " + r.u, r.u)
    x = CT.buscar(r.u); N.gravar_conf({"portfolio_erro": ""}); return x
@rota("GET", "/api/portfolio/situacao", "gestor")
def _(r):
    with db() as c: t = c.execute("SELECT * FROM tarefas WHERE projeto='portfolio' ORDER BY criado DESC LIMIT 1").fetchone()
    return {"tarefa": N.ver_tarefa(t) if t else None, "sinc": CT.situacao(), "links": PB.ver_links(), "publico": bool(DOMINIO or LOCAL)}
@rota("GET", "/api/quadro/{i}")
def _(r, i):
    x = PF.um(i); g = r.papel == "gestor"; exigir(g or x.get("publico", x.get("loja", True)), "app não encontrado no portfólio", 404); q = PB.quadro(x, g); exigir(q, "este app ainda não tem quadro de resumo", 404); return {"html": f"<style>{PB.QCSS}</style>" + PB.html_quadro(x, "", q)}
@rota("POST", "/api/material/preparar", "gestor")
def _(r): b = r.js(); ids = [str(x) for x in b.get("ids") or []][:200]; fn = PB.preparar(ids, b.get("plano") is True, b.get("refazer") is True, str(b.get("instrucoes") or "")[:4000], r.u); return {"tarefa": N.tarefa("material", "portfolio", "", r.u, fn)}
@rota("POST", "/api/material/aprovar", "gestor")
def _(r): b = r.js(); return PB.aprovar(r.u, [str(x) for x in b.get("ids") or []], b.get("sim") is not False)
@rota("GET", "/api/material/{i}", "gestor")
def _(r, i): x = PF.um(i); m = PB.material(i); p = PB._projeto_de(x); return {"app": x, "material": m, "quadro": PB.quadro(x, True), "docs": PB.docs(x), "docs_rascunho": PB.docs(x, True), "plano": {"id": p["id"], "tem": bool(p["dados"].get("plano")), "ok": PB.plano_publico(p)} if p else None}
@rota("POST", "/api/material/{i}", "gestor")
def _(r, i): PB.salvar(r.u, i, r.js()); return {"ok": True}
@rota("GET", "/api/material/{i}/{t}.pdf", "gestor")
def _(r, i, t): return Arq(PB.fazer_pdf(PF.um(i), t, True), "application/pdf")
@rota("POST", "/api/material/{i}/{t}.pdf", "gestor")
def _(r, i, t): PB.enviar_pdf(r.u, i, t, r.bruto(25 << 20)); return {"ok": True}
@rota("POST", "/api/links", "gestor")
def _(r): exigir(DOMINIO or LOCAL, "links sem login só funcionam com o Estaleiro em domínio próprio: dentro do OS, todo acesso passa pelo login do hub", 409); return PB.criar_link(r.u, r.js())
@rota("DELETE", "/api/links/{t}", "gestor")
def _(r, t): PB.apagar_link(r.u, t); return {"ok": True}

# ---------- ajustes ----------
@rota("GET", "/api/ajustes", "gestor")
def _(r):
    c = conf()
    with db() as d: ps = [dict(x) for x in d.execute("SELECT * FROM papeis ORDER BY usuario")]; us = [json.loads(x[0] or "{}") for x in d.execute("SELECT uso FROM tarefas WHERE criado>?", (time.time() - 30 * 86400,))]
    return {"config": {k: c[k] for k in N.PADRAO if k != "portas_os"}, "tem": {k: bool(c.get(k)) for k in N.SEGREDOS}, "ca_sugerida": osm3d.ca_padrao(), "papeis": ps, "uso_30d": {k: sum(u.get(k, 0) for u in us) for k in ("chamadas", "input_tokens", "output_tokens", "cache_read_input_tokens")}}
@rota("POST", "/api/ajustes", "gestor")
def _(r):
    b, g = r.js(), {}; url = lambda v: v == "" or bool(re.match(r"^https://[^\s?#]+$|^http://(127\.0\.0\.1|localhost)(:\d+)?(/[^\s?#]*)?$", v))
    for k, v in b.items():
        if k in ("shark_url", "os_url", "claude_url"): v = str(v).strip().rstrip("/"); exigir(url(v), f"{k}: use https:// (http só em 127.0.0.1)"); g[k] = v or N.PADRAO[k]
        elif k in N.SEGREDOS:
            if v is None: g[k] = ""
            elif str(v).strip(): g[k] = str(v).strip()
            if k == "claude_chave" and k in g: g["claude_auto"] = False
        elif k in ("custo_plano", "custo_escopo", "custo_pacote", "claude_max", "tentativas", "porta_inicial"):
            a, z = {"claude_max": (4000, 128000), "tentativas": (1, 5), "porta_inicial": (1024, 60000)}.get(k, (0, 10**6)); exigir(isinstance(v, int) and not isinstance(v, bool) and a <= v <= z, f"{k}: use um inteiro de {a} a {z}"); exigir(not (DOMINIO and k.startswith("custo_") and v), "a cobrança em TM3D só funciona com o Estaleiro instalado dentro do OS"); g[k] = v
        elif k == "papel_padrao": exigir(v in ("visitante", "autor"), "papel padrão inválido"); g[k] = v
        elif k == "portfolio_fonte": v = str(v).strip().rstrip("/"); exigir(re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", v), "use o endereço do repositório: https://github.com/dono/nome"); g[k] = v
        elif k == "visita_livre": exigir(isinstance(v, bool), "valor inválido"); g[k] = v
        elif k == "ia_plano": exigir(v in ("auto", "shark", "claude"), "opção inválida"); g[k] = v
        elif k == "claude_esforco": exigir(v in ("low", "medium", "high", "xhigh", "max"), "esforço inválido"); g[k] = v
        elif k in ("claude_modelo", "claude_modelo_plano", "claude_versao", "shark_usuario", "os_ca"): exigir("\n" not in str(v), "valor inválido"); g[k] = str(v).strip()[:200] or N.PADRAO[k]
        else: raise Erro("ajuste desconhecido: " + k)
    if "os_url" in g and g["os_url"] != conf("os_url"): osm3d.sair(r.u)
    N.gravar_conf(g); auditar(r.u, "ajustes", "", ", ".join(g)); return {"ok": True}
@rota("POST", "/api/ajustes/testar/{q}", "gestor")
def _(r, q):
    if q == "shark": e = shark.eu(); exigir(e.get("role") in ("admin", "editor"), "este usuário do SHARK é só leitor; troque o papel para editor", 409); return {"mensagem": f"Conectado ao SHARK como {e['user']} ({e['role']})"}
    if q == "claude": o, _c = ia.claude("Responda no formato pedido.", [{"role": "user", "content": "Diga ok."}], N.obj(ok=N.LOG), conf("claude_modelo")); return {"mensagem": f"Claude API respondeu com {conf('claude_modelo')}"}
    raise Erro("não encontrado", 404)
@rota("POST", "/api/papeis", "gestor")
def _(r):
    b = r.js(); u, p = str(b.get("usuario", "")).strip()[:64], b.get("papel"); exigir(u and p in N.PAPEIS + ("",), "informe o usuário e o papel"); exigir(u != r.u or p == "gestor", "você não pode tirar o próprio acesso de gestor")
    with db() as c: c.execute("INSERT OR REPLACE INTO papeis VALUES(?,?)", (u, p)) if p else c.execute("DELETE FROM papeis WHERE usuario=?", (u,))
    auditar(r.u, "papel", u, p or "padrão"); return {"ok": True}
@rota("GET", "/api/auditoria", "gestor")
def _(r):
    with db() as c: return [dict(x) for x in c.execute("SELECT * FROM auditoria ORDER BY id DESC LIMIT 200")]

# ---------- HTTP ----------
class Arq:
    def __init__(s, b, tipo, nome=None, csp=None): s.b, s.tipo, s.nome, s.csp, s.abre = b, tipo, nome, csp, None
CSP = "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-src 'self'; worker-src 'self'; form-action 'none'; base-uri 'none'"
class H(BaseHTTPRequestHandler):
    timeout = 120; biscoito = ""; server_version = "estaleiro"; sys_version = ""
    def log_message(s, *a): pass
    def sai(s, cod, x):
        if not isinstance(x, Arq): x = Arq(json.dumps(x, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        s.send_response(cod)
        for k, v in (("Content-Type", x.tipo), ("Content-Length", len(x.b)), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"), ("Content-Security-Policy", (x.csp or "default-src 'none'") + (("; frame-ancestors 'self'" if x.csp and x.csp.startswith("sandbox") else "; frame-ancestors 'none'") if DOMINIO else "")), *((("Strict-Transport-Security", "max-age=31536000"),) if DOMINIO else ()), *((("Set-Cookie", s.biscoito),) if s.biscoito else ())): s.send_header(k, str(v))
        if x.abre: s.send_header("Content-Disposition", f"inline; filename=\"{x.abre}\""); s.send_header("X-Robots-Tag", "noindex")
        if x.nome: s.send_header("Content-Disposition", f"attachment; filename=\"{x.nome}\"")
        s.end_headers()
        if s.command != "HEAD": s.wfile.write(x.b)
    def vai(s):
        u = urlsplit(s.path); m = "GET" if s.command == "HEAD" else s.command; s.close_connection = True
        try:
            if u.path == "/health": return s.sai(200, {"ok": True})
            if LOCAL: exigir(re.match(r"^(127\.0\.0\.1|localhost)(:\d+)?$", s.headers.get("Host", "")) and (m == "GET" or s.headers.get("Origin", "http://" + s.headers.get("Host", "")) == "http://" + s.headers.get("Host", "")), "origem não permitida", 403)
            if m == "GET" and u.path in ("/vendor/pdf.min.js", "/vendor/pdf.worker.min.js"): return s.sai(200, Arq(open(os.path.join(AQUI, "static", os.path.basename(u.path)), "rb").read(), "text/javascript; charset=utf-8"))
            if (DOMINIO or LOCAL) and m == "GET" and u.path.split("/")[1] in ("v", "visitante"):      # visitantes, sem login
                exigir(LOCAL or s.headers.get("Host", "").lower() == DOMINIO, "endereço não reconhecido", 421); k, x, nome = PB.abrir(u.path)
                if k == "html": return s.sai(200, Arq(x.encode(), "text/html; charset=utf-8", None, PB.CSP))
                if k == "previa": return s.sai(200, previa(*versao(x["id"])))
                a = Arq(x, "application/pdf"); a.abre = nome; return s.sai(200, a)
            t = s.headers.get("X-M3D-Token", "")
            if DOMINIO:
                exigir(s.headers.get("Host", "").lower() == DOMINIO, "endereço não reconhecido", 421); exigir(m == "GET" or s.headers.get("Origin") == "https://" + DOMINIO, "origem não permitida", 403)
                t = next((k.split("=", 1)[1] for k in s.headers.get("Cookie", "").split("; ") if k.startswith("__Host-estaleiro=")), ""); bk = "__Host-estaleiro=%s; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=%d"
                if m == "POST" and u.path == "/entrar":
                    b = Ped(s, m, None, {}, "", "").js(); novo, us = conta.entrar(str(b.get("usuario", "")).strip(), str(b.get("senha", "")), s.headers.get("X-Real-IP", "") or s.client_address[0]); auditar(us, "entrou"); s.biscoito = bk % (novo, conta.DURA); return s.sai(200, {"ok": True})
                if m == "POST" and u.path in ("/primeiro", "/senha"):
                    b = Ped(s, m, None, {}, "", "").js(); ip = s.headers.get("X-Real-IP", "") or s.client_address[0]
                    novo, _u = conta.primeiro(b.get("t", ""), str(b.get("senha", "")), ip) if u.path == "/primeiro" else conta.trocar_senha(conta.quem(t), str(b.get("atual", "")), str(b.get("senha", "")), ip); s.biscoito = bk % (novo, conta.DURA); return s.sai(200, {"ok": True})
                if m == "POST" and u.path == "/sair": conta.sair(t); s.biscoito = bk % ("", 0); return s.sai(200, {"ok": True})
                if m == "GET" and u.path == "/":
                    try: conta.quem(t)
                    except Erro as e:
                        if e.codigo != 401: raise
                        h = open(os.path.join(AQUI, "static", "entrar.html"), encoding="utf-8").read(); h = h if conf("visita_livre") else re.sub(r"<!--VISITA-->.*?<!--/VISITA-->", "", h, flags=re.S)
                        return s.sai(200, Arq(h.replace("{{HUB}}", N.HUB_URL).encode(), "text/html; charset=utf-8", None, CSP))
            us = quem(t)
            if m == "GET" and u.path == "/": return s.sai(200, Arq(open(os.path.join(AQUI, "static", "index.html"), "rb").read(), "text/html; charset=utf-8", None, CSP))
            for me, rx, minimo, fn in R:
                k = rx.match(u.path) if me == m else None
                if k:
                    r = Ped(s, m, None, {a: b[0] for a, b in parse_qs(u.query).items()}, us, t)
                    if minimo != "visitante": r.precisa(minimo)
                    return s.sai(200, fn(r, **{a: unquote(b) for a, b in k.groupdict().items()}))
            raise Erro("não encontrado", 404)
        except Erro as e: s.sai(e.codigo, Arq(f'<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Estaleiro</title><p>{e}</p>'.encode(), "text/html; charset=utf-8") if u.path == "/" or u.path.split("/")[1] in ("v", "visitante") else {"error": str(e)})
        except ValueError as e: s.sai(400, {"error": str(e)[:300]})
        except (BrokenPipeError, ConnectionResetError, TimeoutError): pass
        except Exception: traceback.print_exc(); s.sai(500, {"error": "erro interno; veja os logs do Estaleiro"})
    do_GET = do_POST = do_DELETE = do_HEAD = vai
if __name__ == "__main__":
    N.iniciar(); PF.iniciar(); CT.iniciar(); PB.iniciar(); conta.iniciar()
    if LOCAL:
        with db() as c: c.execute("INSERT OR REPLACE INTO papeis VALUES(?,'gestor')", (LOCAL,))
        N.gravar_conf({"ativado": True}); print(f"Estaleiro em http://127.0.0.1:{os.environ.get('PORT', 9400)} (modo local, usuário {LOCAL})", flush=True)
    elif DOMINIO: exigir(conta.HUB.port and N.HUB_URL, "ESTALEIRO_HUB e M3D_APP_URL_HUB são obrigatórias com domínio próprio"); print(f"Estaleiro em https://{DOMINIO} (porta interna {os.environ.get('PORT')})", flush=True)
    else: exigir(API and CHAVE, "M3D_HUB_API e M3D_APP_KEY ausentes: instale pelo OS ou use --local")
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", 9400))), H).serve_forever()
