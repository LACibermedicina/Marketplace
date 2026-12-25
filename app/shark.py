"""Integração com o SHARK (shark.m3d.pro) pela API que ele já tem: Basic auth, /api/board, /api/projects, /api/ler-links e /api/ai."""
import base64, json, time, urllib.error, urllib.request
from urllib.parse import quote, urlsplit
from nucleo import Erro, conf, exigir

def ligado(): return bool(conf("shark_usuario") and conf("shark_senha"))
def _req(m, p, corpo=None, tempo=60, cru=False):
    exigir(ligado(), "conecte o SHARK em Ajustes (usuário com papel editor)")
    u = str(conf("shark_url")).rstrip("/"); cred = base64.b64encode(f"{conf('shark_usuario')}:{conf('shark_senha')}".encode()).decode()
    r = urllib.request.Request(u + p, method=m, data=json.dumps(corpo).encode() if corpo is not None else None, headers={"Authorization": "Basic " + cred, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=tempo) as x: b = x.read(40 << 20)
    except urllib.error.HTTPError as e:
        try: d = json.load(e).get("error", "")
        except ValueError: d = ""
        raise Erro({401: "o SHARK recusou o usuário ou a senha", 403: "o usuário do SHARK é só leitor; use um editor"}.get(e.code, f"o SHARK respondeu {e.code} {d}"), 502)
    except OSError as e: raise Erro(f"sem conexão com o SHARK ({getattr(e, 'reason', e)})", 502)
    if cru: return b.decode("utf-8", "replace")
    try: return json.loads(b)
    except ValueError: raise Erro("o endereço configurado não respondeu como o SHARK", 502)

def eu(): return _req("GET", "/api/me", tempo=15)
def ia(sistema, mensagens):
    t = _req("POST", "/api/ai", {"system": sistema, "messages": mensagens, "tier": "complex", "json": True}, 600, True)
    if "\x00ERR:" in t: raise Erro("a IA do SHARK falhou: " + t.split("\x00ERR:", 1)[1][:300], 502)
    return t
def ler_links(urls):
    ps = _req("POST", "/api/ler-links", {"urls": urls[:5], "seguir": True}, 180)["paginas"]
    return [{"url": p.get("url", ""), "titulo": str(p.get("titulo") or "")[:200], "texto": str(p.get("texto") or "")[:20000], "erro": p.get("erro")} for p in ps]
def itens():
    """Empresas, projetos, ideias (hub) e estudos de mercado, numa lista só."""
    b = _req("GET", "/api/board"); out = []
    for c in b.get("companies") or []: out.append({"ref": "c:" + str(c.get("id")), "tipo": "Empresa", "nome": c.get("name"), "resumo": _res(c)})
    for p in b.get("projects") or []: out.append({"ref": "p:" + str(p.get("id")), "tipo": "Ideia" if p.get("kind") == "idea" else "Projeto", "nome": p.get("name"), "resumo": _res(p)})
    for e in _req("GET", "/api/projects"): out.append({"ref": "e:" + str(e.get("id")), "tipo": "Estudo", "nome": e.get("nome"), "resumo": str((e.get("perfil") or {}).get("resumo") or e.get("prompt") or "")[:220]})
    return out
def _res(o): return str((o.get("profile") or {}).get("resumo") or o.get("sum") or "")[:220]

ROT = {"resumo": "Resumo", "escopo": "Escopo", "objetivo": "Objetivo", "missao": "Missão", "visao": "Visão", "proposta_valor": "Proposta de valor", "publico": "Público-alvo", "modelo_negocio": "Modelo de negócio", "diferenciais": "Diferenciais", "estagio": "Estágio"}
def texto_item(o, empresa=None):
    """Item do hub (empresa, projeto ou ideia) em texto: perfil, tese, notas, fatos com fonte, riscos e marcos."""
    L = [f"# {o.get('name') or 'Item do SHARK'}"] + [f"{r}: {o['profile'][k]}" for k, r in ROT.items() if (o.get("profile") or {}).get(k)]
    if o.get("sum"): L.append("Resumo: " + str(o["sum"]))
    if o.get("th"): L.append("Tese: " + str(o["th"]))
    if o.get("budget"): L.append(f"Orçamento: R$ {o['budget']} milhões")
    L += [f"{n.get('l') or 'Nota'}: {n.get('v')}" for n in o.get("notes") or [] if isinstance(n, dict)]
    f = o.get("facts") or []
    if f: L.append("\n## Fatos (categoria, dado, fonte)")
    L += [f"- [{x.get('categoria', 'outros')}] {x.get('rotulo') or x.get('campo')}: {x.get('valor')}" + (f" ({x['fonte']})" if x.get("fonte") else "") for x in f if isinstance(x, dict)]
    for k, t in (("rk", "Riscos"), ("ms", "Marcos")):
        if o.get(k): L.append(f"\n## {t}"); L += [f"- {x.get('d', '')} {x.get('x', '')}".strip() for x in o[k] if isinstance(x, dict)]
    if empresa: L.append("\n## Empresa ligada\n" + texto_item(empresa))
    return "\n".join(L)[:40000]
def texto_estudo(e):
    p = e.get("perfil") or {}; L = [f"# {e.get('nome')}", str(e.get("prompt") or "")] + [f"{k}: {v}" for k, v in p.items() if v and isinstance(v, str)] + ["\n## Dossiê\n" + str(e.get("dossie"))] * bool(e.get("dossie"))
    L += [f"\n## Módulo {k}\n{v}" for k, v in (e.get("out") or {}).items() if isinstance(v, str)]
    return "\n".join(L)[:60000]
def abrir(ref):
    t, i = ref.split(":", 1)
    if t == "e": e = _req("GET", "/api/projects/" + quote(i, safe="")); return {"nome": e.get("nome") or "Estudo do SHARK", "texto": texto_estudo(e), "links": str(e.get("links") or "")}
    b = _req("GET", "/api/board"); L = b.get("companies" if t == "c" else "projects") or []; o = next((x for x in L if str(x.get("id")) == i), None); exigir(o, "item não encontrado no SHARK", 404)
    emp = next((c for c in b.get("companies") or [] if o.get("companyId") and c.get("id") == o["companyId"]), None) if t == "p" else None
    return {"nome": o.get("name") or "Item do SHARK", "texto": texto_item(o, emp), "links": "\n".join((o.get("src") or {}).get("urls") or [])}
def arquivo(j):
    """Arquivo .shark exportado pelo hub (format shark, version 1)."""
    exigir(isinstance(j, dict) and j.get("format") == "shark", "este não é um arquivo .shark")
    partes = [texto_estudo(j["estudo"])] if isinstance(j.get("estudo"), dict) else []; h = j.get("hub") or {}
    partes += [texto_item(x) for x in (h.get("companies") or []) + (h.get("projects") or [])]
    return {"nome": (j.get("estudo") or {}).get("nome") or "Importado do SHARK", "texto": "\n\n".join(partes)[:80000], "links": str((j.get("estudo") or {}).get("links") or "")}

def enviar(pid, d, extra):
    """Grava o plano como estudo de mercado do SHARK e devolve o endereço para abrir."""
    import plano as PL
    i = d.get("shark_estudo") or "est-" + pid; est = PL.para_estudo(i, d, extra)
    try: velho = _req("GET", "/api/projects/" + quote(i, safe=""))
    except Erro: velho = None
    if velho:      # mantém o que foi trabalhado lá: módulos que o Estaleiro não produz, conversa e datas
        est = {**velho, **est, "created": velho.get("created", est["created"]), "out": {**(velho.get("out") or {}), **est["out"]}, "chat": velho.get("chat") or []}
    _req("PUT", "/api/projects/" + quote(i, safe=""), est); return i, str(conf("shark_url")).rstrip("/") + "/estudo.html?abrir=" + quote(i, safe="")
