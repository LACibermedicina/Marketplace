const $ = id => document.getElementById(id);
let chave = crypto.randomUUID(), eu = "";
async function api(metodo, caminho, corpo) {
  const r = await fetch(caminho, { method: metodo, headers: { "Content-Type": "application/json" }, body: corpo ? JSON.stringify(corpo) : undefined });
  const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || "O mural não respondeu. Tente de novo."); return j;
}
async function carregar() {
  const j = await api("GET", "/api/recados"); eu = j.usuario;
  $("saldo").textContent = `Saldo: ${j.saldo} TM3D`; $("preco").textContent = `Destacar no topo (${j.preco} TM3D)`;
  if (!j.recados.length) { $("recados").textContent = "Nenhum recado ainda. Escreva o primeiro."; return; }
  $("recados").replaceChildren(...j.recados.map(x => {
    const a = document.createElement("article"), p = document.createElement("p"), f = document.createElement("footer"), q = document.createElement("span");
    p.textContent = x.texto; q.textContent = `${x.autor}, ${new Date(x.ts * 1000).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}`; if (x.destaque) a.className = "destaque"; f.append(q);
    if (x.autor === eu) { const b = document.createElement("button"); b.textContent = "Excluir"; b.onclick = () => fazer(b, async () => { await api("DELETE", "/api/recados?id=" + x.id); await carregar(); }); f.append(b); }
    a.append(p, f); return a;
  }));
}
async function fazer(botao, fn) { botao.disabled = true; $("aviso").textContent = ""; try { await fn(); } catch (e) { $("aviso").textContent = e.message; } finally { botao.disabled = false; } }
$("novo").onsubmit = e => { e.preventDefault(); fazer(e.submitter || $("novo").querySelector("button"), async () => {
  await api("POST", "/api/recados", { texto: $("texto").value, destaque: $("destaque").checked, chave });
  chave = crypto.randomUUID(); $("novo").reset(); await carregar(); $("aviso").textContent = "Recado publicado."; if (parent !== window) parent.postMessage({ m3d: 1, type: "balance" }, "*");
}); };
carregar().catch(e => { $("aviso").textContent = e.message; });
