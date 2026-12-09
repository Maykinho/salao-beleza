const API = "";
const BRL = v => "R$ " + Number(v || 0).toFixed(2).replace(".", ",");
let usuario = JSON.parse(localStorage.getItem("espacoBelezaUsuario") || "null");

async function api(path, opts) {
  const r = await fetch(API + path, opts ? { ...opts, headers: { "Content-Type": "application/json", ...(opts.headers || {}) } } : undefined);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.erro || ("Erro HTTP " + r.status));
  return data;
}
const $ = id => document.getElementById(id);

function mostrarAuth() { $("auth").classList.toggle("hidden"); $("auth").scrollIntoView({ behavior: "smooth" }); }
function sair() { usuario = null; localStorage.removeItem("espacoBelezaUsuario"); atualizarUsuario(); }
function atualizarUsuario() {
  $("usuarioLogado").textContent = usuario ? `Olá, ${usuario.nome} 👋` : "Visitante — faça login ou cadastre-se";
  $("btnSair").classList.toggle("hidden", !usuario);
  if (usuario) { $("agNome").value = usuario.nome; $("agTelefone").value = usuario.telefone || ""; $("avNome").value = usuario.nome; }
}

async function carregar() {
  try {
    const [resumo, servicos, agendamentos, clientes, cupons, avaliacoes, fidelidade] = await Promise.all([
      api("/api/resumo"), api("/api/servicos"), api("/api/agendamentos"),
      api("/api/clientes"), api("/api/cupons"), api("/api/avaliacoes"), api("/api/fidelidade"),
    ]);
    $("rHoje").textContent = resumo.agendamentos_hoje;
    $("rTotal").textContent = resumo.agendamentos_total;
    $("rClientes").textContent = resumo.clientes_total;
    $("rReceita").textContent = BRL(resumo.receita_estimada);
    $("rAvaliacao").textContent = resumo.avaliacoes_total ? `${resumo.avaliacao_media} (${resumo.avaliacoes_total})` : "—";
    const prox = resumo.proximo_agendamento;
    if (prox) {
      $("lembrete").classList.remove("hidden");
      $("lembrete").innerHTML = `🔔 <strong>Lembrete:</strong> próximo agendamento — <strong>${prox.servico_nome}</strong> para <strong>${prox.cliente_nome}</strong> em <strong>${prox.data} às ${prox.hora}</strong>.`;
    } else { $("lembrete").classList.add("hidden"); }

    $("destaques").innerHTML = servicos.filter(s => s.destaque).map(cardServico).join("") || "<p>Nenhum destaque.</p>";
    $("listaServicos").innerHTML = servicos.map(cardServico).join("");
    $("agServico").innerHTML = servicos.map(s => `<option value="${s.id}">${s.nome} — ${BRL(s.preco)} (${s.duracao_min} min)</option>`).join("");

    $("listaAgendamentos").innerHTML = agendamentos.filter(a => a.status === "agendado").map(a => `
      <li><span><strong>${a.servico_nome}</strong> — ${a.cliente_nome}<br>
      ${a.data} às ${a.hora} • ${a.cupom_codigo ? `cupom ${a.cupom_codigo} (-${a.desconto_pct}%) • ` : ""}${BRL(a.preco_final ?? a.servico_preco)}</span>
      <span><button class="btn" onclick="concluirAg(${a.id})">Concluir</button>
      <button class="btn" onclick="cancelarAg(${a.id})">Cancelar</button></span></li>`).join("") || "<li>Nenhum agendamento ativo.</li>";

    $("listaClientes").innerHTML = clientes.map(c => `<li><span><strong>${c.nome}</strong>${c.email ? ` — ${c.email}` : ""}</span><span>${c.telefone || ""}</span></li>`).join("") || "<li>Nenhuma cliente ainda.</li>";
    $("listaCupons").innerHTML = cupons.filter(c => c.ativo).map(c => `<li><span><strong>${c.codigo}</strong> — ${c.desconto_pct}% off</span><span>válido até ${c.validade}</span></li>`).join("") || "<li>Nenhum cupom ativo.</li>";
    $("listaAvaliacoes").innerHTML = avaliacoes.avaliacoes.slice(0, 5).map(a => `<p>⭐ ${"★".repeat(a.nota)}${"☆".repeat(5 - a.nota)} — <strong>${a.cliente_nome}</strong>${a.comentario ? `: ${a.comentario}` : ""}</p>`).join("") || "<p class='muted'>Ainda sem avaliações.</p>";
    $("listaFidelidade").innerHTML = fidelidade.map(f => `<li><span><strong>${f.nome}</strong> — ${f.atendimentos} atendimento(s)</span><span>${f.beneficio_disponivel ? "🎁 Benefício disponível: 20% off!" : `faltam ${f.faltam_para_beneficio} para o benefício`}</span></li>`).join("") || "<li>Nenhuma cliente ainda.</li>";
  } catch (e) { console.error(e); }
}
function cardServico(s) {
  return `<div class="servico"><span class="tag">${s.categoria || "Geral"}</span>${s.destaque ? '<span class="tag">✨ destaque</span>' : ""}
    <h3>${s.nome}</h3><p class="muted">${s.descricao || ""}</p>
    <p><span class="preco">${BRL(s.preco)}</span> • ${s.duracao_min} min</p></div>`;
}
async function concluirAg(id) { await api(`/api/agendamentos/${id}/concluir`, { method: "POST", body: "{}" }); carregar(); }
async function cancelarAg(id) { if (confirm("Cancelar este agendamento?")) { await api(`/api/agendamentos/${id}`, { method: "DELETE" }); carregar(); } }

$("formAgendamento").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    const ag = await api("/api/agendamentos", { method: "POST", body: JSON.stringify({
      servico_id: Number($("agServico").value), cliente_nome: $("agNome").value,
      telefone: $("agTelefone").value, data: $("agData").value, hora: $("agHora").value,
      cupom_codigo: $("agCupom").value, cliente_id: usuario ? usuario.id : undefined }) });
    $("msgAgendamento").textContent = `✅ Agendado! ${ag.servico_nome} — ${ag.data} às ${ag.hora} — ${BRL(ag.preco_final)}${ag.desconto_pct ? ` (desconto de ${ag.desconto_pct}% aplicado)` : ""}`;
    carregar();
  } catch (err) { $("msgAgendamento").textContent = "❌ " + err.message; }
});
$("formCupom").addEventListener("submit", async e => {
  e.preventDefault();
  try { await api("/api/cupons", { method: "POST", body: JSON.stringify({ codigo: $("cupomCodigo").value, desconto_pct: Number($("cupomPct").value), validade: $("cupomValidade").value }) }); carregar(); }
  catch (err) { alert(err.message); }
});
$("formAvaliacao").addEventListener("submit", async e => {
  e.preventDefault();
  try { await api("/api/avaliacoes", { method: "POST", body: JSON.stringify({ cliente_nome: $("avNome").value, nota: Number($("avNota").value), comentario: $("avComentario").value }) }); carregar(); }
  catch (err) { alert(err.message); }
});
$("formServico").addEventListener("submit", async e => {
  e.preventDefault();
  try { await api("/api/servicos", { method: "POST", body: JSON.stringify({ nome: $("svNome").value, preco: Number($("svPreco").value), duracao_min: Number($("svDuracao").value), categoria: $("svCategoria").value }) }); e.target.reset(); carregar(); }
  catch (err) { alert(err.message); }
});
$("formCadastro").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    const c = await api("/api/auth/cadastro", { method: "POST", body: JSON.stringify({ nome: $("cdNome").value, telefone: $("cdTelefone").value, email: $("cdEmail").value, senha: $("cdSenha").value }) });
    usuario = c; localStorage.setItem("espacoBelezaUsuario", JSON.stringify(c)); atualizarUsuario();
    $("msgCadastro").textContent = "✅ Conta criada! Bem-vinda, " + c.nome;
    carregar();
  } catch (err) { $("msgCadastro").textContent = "❌ " + err.message; }
});
$("formLogin").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    const r = await api("/api/auth/login", { method: "POST", body: JSON.stringify({ login: $("lgLogin").value, senha: $("lgSenha").value }) });
    usuario = r.cliente; localStorage.setItem("espacoBelezaUsuario", JSON.stringify(usuario)); atualizarUsuario();
    $("msgLogin").textContent = "✅ Login feito! Olá, " + usuario.nome;
    carregar();
  } catch (err) { $("msgLogin").textContent = "❌ " + err.message; }
});

atualizarUsuario();
carregar();
