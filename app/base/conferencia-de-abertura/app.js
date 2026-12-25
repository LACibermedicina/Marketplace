const ITENS = ["Ver os alertas das últimas 24 horas em Segurança", "Conferir CPU, memória e erros em Desempenho", "Confirmar que todos os serviços estão em execução em Apps e módulos", "Resolver pedidos de crédito pendentes", "Verificar o livro-razão em Créditos TM3D", "Conferir se há backup de hoje na VPS"];
const lista = document.getElementById("itens"), estado = document.getElementById("estado");
function contar() { const n = lista.querySelectorAll("input:checked").length; estado.textContent = n === ITENS.length ? "Tudo conferido." : `${n} de ${ITENS.length} conferidos`; }
lista.append(...ITENS.map(t => { const li = document.createElement("li"), l = document.createElement("label"), i = document.createElement("input"); i.type = "checkbox"; i.onchange = contar; l.append(i, " " + t); li.append(l); return li; }));
document.getElementById("limpar").onclick = () => { lista.querySelectorAll("input").forEach(i => { i.checked = false; }); contar(); };
contar();
