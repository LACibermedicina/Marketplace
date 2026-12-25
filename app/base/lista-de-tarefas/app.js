const $ = id => document.getElementById(id);
let tarefas = [];
try { tarefas = JSON.parse(localStorage.getItem("tarefas") || "[]"); } catch { tarefas = []; }
function salvar() { localStorage.setItem("tarefas", JSON.stringify(tarefas)); mostrar(); }
function mostrar() {
  const abertas = tarefas.filter(t => !t.feita).length;
  $("resumo").textContent = tarefas.length ? `${abertas} de ${tarefas.length} em aberto` : "Nada por aqui. Escreva a primeira tarefa.";
  $("lista").replaceChildren(...tarefas.map((t, i) => {
    const li = document.createElement("li"), rotulo = document.createElement("label"), marca = document.createElement("input"), texto = document.createElement("span"), tirar = document.createElement("button");
    marca.type = "checkbox"; marca.checked = t.feita; marca.onchange = () => { t.feita = marca.checked; salvar(); };
    texto.textContent = t.texto; texto.className = t.feita ? "feita" : ""; tirar.textContent = "Excluir"; tirar.setAttribute("aria-label", "Excluir " + t.texto);
    tirar.onclick = () => { tarefas.splice(i, 1); salvar(); $("texto").focus(); };
    rotulo.append(marca, texto); li.append(rotulo, tirar); return li;
  }));
}
$("nova").onsubmit = e => { e.preventDefault(); const texto = $("texto").value.trim(); if (!texto) return; tarefas.unshift({ texto, feita: false }); $("texto").value = ""; salvar(); };
mostrar();
