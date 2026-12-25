#!/usr/bin/env python3
"""Usado pelo instalador da VPS: recebe as conexões pela entrada padrão (JSON) e grava nos Ajustes. Nunca imprime segredos.
Só preenche o que está vazio ou o que ele mesmo gravou antes; o que a pessoa mudou nos Ajustes fica como está."""
import json, sys
import nucleo as N
N.iniciar(); d = json.load(sys.stdin); c = N.conf(); feito = []
if d.get("claude_chave") and (not c.get("claude_chave") or (c.get("claude_auto") and c["claude_chave"] != d["claude_chave"])): N.gravar_conf({"claude_chave": d["claude_chave"], "claude_auto": True}); feito.append("Claude")
if d.get("shark_senha") and not c.get("shark_senha"): N.gravar_conf({"shark_usuario": d["shark_usuario"], "shark_senha": d["shark_senha"], **({"shark_url": d["shark_url"]} if d.get("shark_url") else {})}); feito.append("SHARK")
if feito: N.auditar("instalador", "autoconfigurado", "", ", ".join(feito))
c = N.conf(); r = {"claude": bool(c.get("claude_chave")), "shark": bool(c.get("shark_senha")), "ativado": bool(c.get("ativado"))}
if "--testar" in sys.argv:
    import ia, shark
    for k, f in (("claude", lambda: ia.claude("Responda no formato pedido.", [{"role": "user", "content": "Diga ok."}], N.obj(ok=N.LOG), c["claude_modelo"])), ("shark", shark.eu)):
        if r[k]:
            try: f(); r[k + "_teste"] = "ok"
            except N.Erro as e: r[k + "_teste"] = str(e)[:160]
print(json.dumps(r, ensure_ascii=False))
