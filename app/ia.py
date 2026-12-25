"""Clientes de IA: Claude API (direto) e a IA do SHARK (POST /api/ai, com o failsafe de provedores que ele já tem)."""
import json, re, urllib.error, urllib.request
from nucleo import Erro, conf, conferir, exigir

def _http(url, corpo, cab, tempo):
    r = urllib.request.Request(url, data=json.dumps(corpo).encode(), headers={"Content-Type": "application/json", **cab})
    try: return urllib.request.urlopen(r, timeout=tempo)
    except urllib.error.HTTPError as e:
        t = e.read(4000).decode("utf-8", "replace")
        try: j = json.loads(t).get("error", t); t = j.get("message", t) if isinstance(j, dict) else j
        except ValueError: pass
        dica = {401: " Confira a chave ou a senha em Ajustes.", 403: " O usuário não tem permissão.", 429: " Limite de uso atingido; tente em alguns minutos.", 529: " Serviço sobrecarregado; tente em alguns minutos."}.get(e.code, "")
        raise Erro(f"a IA respondeu {e.code}: {str(t)[:300]}.{dica}", 502)
    except OSError as e: raise Erro(f"sem conexão com a IA ({getattr(e, 'reason', e)})", 502)

def tem_claude(): return bool(conf("claude_chave"))
def _cab(): return {"x-api-key": conf("claude_chave"), "anthropic-version": conf("claude_versao")}

def claude(sistema, mensagens, esquema, modelo=None, avisar=None, uso=None):
    """Chamada em streaming com saída estruturada. Devolve (objeto, texto cru)."""
    exigir(tem_claude(), "cadastre a chave da Claude API em Ajustes")
    corpo = {"model": modelo or conf("claude_modelo"), "max_tokens": int(conf("claude_max")), "stream": True, "messages": mensagens,
             "system": [{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
             "output_config": {"effort": conf("claude_esforco"), "format": {"type": "json_schema", "schema": esquema}}}
    txt, fim, visto, completo = [], None, 0, False; uso = uso if uso is not None else {}
    r = _http(conf("claude_url") + "/v1/messages", corpo, _cab(), 300)
    try:
        with r:
            for ln in r:
                if not ln.startswith(b"data:"): continue
                try: j = json.loads(ln[5:])
                except ValueError: continue
                t = j.get("type")
                if t == "message_start": _somar(uso, j["message"].get("usage", {}), True)
                elif t == "content_block_delta" and j["delta"].get("type") == "text_delta":
                    txt.append(j["delta"]["text"]); visto += len(j["delta"]["text"])
                    if avisar and visto > 3000: visto = 0; avisar(f"Claude escrevendo: {sum(map(len, txt)) // 1024} KB")
                elif t == "message_delta": fim = j["delta"].get("stop_reason") or fim; _somar(uso, j.get("usage", {}), False)
                elif t == "message_stop": completo = True
                elif t == "error": raise Erro("a Claude API interrompeu a resposta: " + str(j.get("error", {}).get("message", ""))[:200], 502)
    except OSError: raise Erro("a conexão com a Claude API caiu no meio da resposta; tente de novo", 502)
    exigir(completo, "a resposta da Claude API veio incompleta; tente de novo", 502)
    if fim != "end_turn":
        raise Erro({"max_tokens": "a resposta passou do limite de tamanho. Reduza o escopo do pacote ou aumente o limite em Ajustes.", "refusal": "o Claude recusou este pedido. Reveja a descrição do projeto.",
                    "model_context_window_exceeded": "o material enviado é grande demais. Remova documentos.", "schema_enforcement_failed": "a resposta saiu fora do formato; tente de novo."}.get(fim, f"resposta encerrada antes da hora ({fim})"), 502)
    cru = "".join(txt)
    try: return json.loads(cru), cru
    except ValueError: raise Erro("a resposta da Claude API não é um JSON válido; tente de novo", 502)
def _somar(uso, u, entrada):
    if entrada:
        for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"): uso[k] = uso.get(k, 0) + (u.get(k) or 0)
        uso["chamadas"] = uso.get("chamadas", 0) + 1
    else: uso["output_tokens"] = uso.get("output_tokens", 0) + (u.get("output_tokens") or 0)

def pesquisar(pergunta, uso, avisar=None):
    """Pesquisa na web pela ferramenta da Claude API. Devolve (texto, [{titulo, url}])."""
    msgs = [{"role": "user", "content": pergunta}]; texto, fontes = [], {}
    for _ in range(4):
        if avisar: avisar("Claude pesquisando na web")
        with _http(conf("claude_url") + "/v1/messages", {"model": conf("claude_modelo_plano"), "max_tokens": 12000, "messages": msgs, "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}]}, _cab(), 600) as r: j = json.load(r)
        _somar(uso, j.get("usage", {}), True); _somar(uso, j.get("usage", {}), False)
        for b in j.get("content", []):
            if b.get("type") == "text":
                texto.append(b["text"])
                for c in b.get("citations") or []:
                    if c.get("url"): fontes[c["url"]] = c.get("title") or c["url"]
        if j.get("stop_reason") != "pause_turn": break
        msgs = msgs[:1] + [{"role": "assistant", "content": (msgs[1]["content"] if len(msgs) > 1 else []) + j["content"]}]
    return "".join(texto), [{"titulo": t, "url": u} for u, t in fontes.items()][:25]

def ler_json(t):
    t = re.sub(r"^\s*```(?:json)?|```\s*$", "", t.strip()); a, b = t.find("{"), t.rfind("}")
    try: return json.loads(t[a:b + 1])
    except ValueError: raise Erro("a IA não devolveu um JSON válido", 502)
def pelo_shark(sistema, mensagens, esquema, uso=None):
    """Mesma tarefa pela IA do SHARK. O esquema vai no texto, e a resposta é conferida aqui."""
    import shark
    msgs = list(mensagens); sis = sistema + "\n\nResponda SOMENTE com um JSON válido que siga exatamente este JSON Schema:\n" + json.dumps(esquema, ensure_ascii=False)
    for n in range(2):
        t = shark.ia(sis, msgs)
        if uso is not None: uso["chamadas"] = uso.get("chamadas", 0) + 1; uso["via"] = "SHARK"
        try: o = ler_json(t); e = conferir(esquema, o)
        except Erro as x: o, e = None, [str(x)]
        if not e: return o, t
        msgs += [{"role": "assistant", "content": t[:60000] or "(vazio)"}, {"role": "user", "content": "Corrija e devolva o JSON completo. Problemas: " + "; ".join(e[:12])}]
    raise Erro("a IA do SHARK não seguiu o formato pedido: " + "; ".join(e[:4]), 502)
