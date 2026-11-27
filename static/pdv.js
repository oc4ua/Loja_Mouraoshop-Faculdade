// Frente de caixa da MouraoShop
const $ = (id) => document.getElementById(id);
const brl = (v) => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const NOMES_FORMA = { dinheiro: 'Dinheiro', pix: 'PIX', debito: 'Débito', credito: 'Crédito' };

const estado = { itens: [], pagamentos: [], forma: 'dinheiro', ultimaBusca: [] };

// ---------- busca
let timer;
$('busca').addEventListener('input', () => {
  clearTimeout(timer);
  timer = setTimeout(() => buscar($('busca').value.trim()), 200);
});
$('busca').addEventListener('keydown', async (e) => {
  if (e.key === 'Enter') {
    e.preventDefault();
    const q = $('busca').value.trim();
    if (!q) return;
    const r = await buscar(q);
    if (r.serial) { adicionar(r.produtos[0], r.serial); limparBusca(); return; }
    const exato = r.produtos.find((p) => p.codigo === q);
    if (exato || r.produtos.length === 1) { adicionar(exato || r.produtos[0]); limparBusca(); return; }
    const primeiro = $('resultados').querySelector('button');
    if (primeiro) primeiro.focus();
  } else if (e.key === 'ArrowDown') {
    const primeiro = $('resultados').querySelector('button');
    if (primeiro) { e.preventDefault(); primeiro.focus(); }
  }
});
$('resultados').addEventListener('keydown', (e) => {
  if (e.key === 'ArrowDown' && e.target.nextElementSibling) { e.preventDefault(); e.target.nextElementSibling.focus(); }
  if (e.key === 'ArrowUp') { e.preventDefault(); (e.target.previousElementSibling || $('busca')).focus(); }
});

async function buscar(q) {
  if (!q) { $('resultados').hidden = true; return { produtos: [] }; }
  const resp = await fetch(window.PDV.base + '/api/produtos?q=' + encodeURIComponent(q));
  const dados = await resp.json();
  estado.ultimaBusca = dados.produtos;
  const box = $('resultados');
  box.innerHTML = '';
  if (!dados.produtos.length) {
    box.innerHTML = '<p class="vazio">Nada encontrado para essa busca.</p>';
  }
  dados.produtos.forEach((p) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'resultado';
    const est = p.estoque > 0 ? `${p.estoque} em estoque` : 'sem estoque';
    b.innerHTML = `<span><strong>${p.nome}</strong> <span class="mini">${p.marca || ''}</span>
      <div class="mini">${p.categoria} · ${est}${p.tem_serial ? ' · controla serial' : ''}${dados.serial ? ' · serial ' + dados.serial : ''}</div></span>
      <span class="preco">${brl(p.preco_venda)}</span>`;
    b.onclick = () => { adicionar(p, dados.serial); limparBusca(); };
    box.appendChild(b);
  });
  box.hidden = false;
  return dados;
}

function limparBusca() {
  $('busca').value = '';
  $('resultados').hidden = true;
  $('busca').focus();
}

// ---------- carrinho
function seriaisUsados(produtoId, exceto) {
  return estado.itens.filter((i) => i.produto.id === produtoId && i !== exceto).map((i) => i.serial);
}

function adicionar(p, serial = null, quantidade = 1) {
  if (p.tem_serial) {
    const livres = p.seriais.filter((s) => !seriaisUsados(p.id).includes(s));
    if (!livres.length) { alert(`Não há mais unidades disponíveis de ${p.nome}.`); return; }
    if (serial && !livres.includes(serial)) { alert(`O serial ${serial} já está nesta venda.`); return; }
    for (let n = 0; n < quantidade; n++) {
      const restantes = p.seriais.filter((s) => !seriaisUsados(p.id).includes(s));
      if (!restantes.length) break;
      estado.itens.push({ produto: p, quantidade: 1, serial: n === 0 && serial ? serial : restantes[0] });
    }
  } else {
    const existente = estado.itens.find((i) => i.produto.id === p.id);
    const atual = existente ? existente.quantidade : 0;
    if (atual + quantidade > p.estoque) { alert(`Estoque insuficiente de ${p.nome}. Disponível: ${p.estoque}.`); return; }
    if (existente) existente.quantidade += quantidade;
    else estado.itens.push({ produto: p, quantidade, serial: null });
  }
  render();
}

function render() {
  const tbody = $('itens');
  tbody.innerHTML = '';
  estado.itens.forEach((item, idx) => {
    const p = item.produto;
    const tr = document.createElement('tr');
    let controle;
    if (p.tem_serial) {
      const opcoes = p.seriais.filter((s) => s === item.serial || !seriaisUsados(p.id, item).includes(s));
      controle = `<select data-idx="${idx}" class="sel-serial" aria-label="Número de série">${opcoes.map((s) =>
        `<option ${s === item.serial ? 'selected' : ''}>${s}</option>`).join('')}</select>
        <div class="mini">garantia ${p.garantia_meses} meses</div>`;
    } else {
      controle = `<input type="number" min="1" max="${p.estoque}" value="${item.quantidade}" data-idx="${idx}" class="qtd" aria-label="Quantidade">`;
    }
    tr.innerHTML = `<td><strong>${p.nome}</strong><div class="mini">${p.marca || ''} · ${p.categoria}</div></td>
      <td>${controle}</td>
      <td class="num">${brl(p.preco_venda)}</td>
      <td class="num">${brl(p.preco_venda * item.quantidade)}</td>
      <td><button type="button" class="btn perigo peq" data-rm="${idx}" aria-label="Remover ${p.nome}">Remover</button></td>`;
    tbody.appendChild(tr);
  });
  $('carrinho-vazio').hidden = estado.itens.length > 0;

  tbody.querySelectorAll('.qtd').forEach((inp) => inp.onchange = () => {
    const item = estado.itens[inp.dataset.idx];
    let q = parseInt(inp.value) || 1;
    if (q > item.produto.estoque) { alert(`Disponível: ${item.produto.estoque}.`); q = item.produto.estoque; }
    item.quantidade = Math.max(1, q);
    render();
  });
  tbody.querySelectorAll('.sel-serial').forEach((sel) => sel.onchange = () => {
    estado.itens[sel.dataset.idx].serial = sel.value;
    render();
  });
  tbody.querySelectorAll('[data-rm]').forEach((b) => b.onclick = () => {
    estado.itens.splice(b.dataset.rm, 1);
    render();
  });
  atualizarTotais();
}

// ---------- totais e pagamento
function totais() {
  const subtotal = estado.itens.reduce((s, i) => s + i.produto.preco_venda * i.quantidade, 0);
  const dv = parseFloat($('desconto').value) || 0;
  let desconto = $('desconto-tipo').value === 'percent' ? subtotal * dv / 100 : dv;
  desconto = Math.round(desconto * 100) / 100;
  const total = Math.max(0, Math.round((subtotal - desconto) * 100) / 100);
  const pago = estado.pagamentos.reduce((s, p) => s + p.valor, 0);
  const restante = Math.round((total - pago) * 100) / 100;
  return { subtotal, desconto, total, pago, restante };
}

function atualizarTotais() {
  const t = totais();
  const limite = t.subtotal * window.PDV.descontoMax / 100;
  const descontoInvalido = t.desconto > limite + 0.001;
  $('subtotal').textContent = brl(t.subtotal);
  $('desconto-valor').textContent = '− ' + brl(t.desconto);
  $('desconto').style.borderColor = descontoInvalido ? 'var(--erro)' : '';
  $('total').textContent = brl(t.total);
  if (t.restante > 0) {
    $('rotulo-restante').textContent = 'Falta pagar';
    $('restante').textContent = brl(t.restante);
  } else {
    $('rotulo-restante').textContent = 'Troco';
    $('restante').textContent = brl(-t.restante);
  }
  if (document.activeElement !== $('pag-valor')) $('pag-valor').value = t.restante > 0 ? t.restante.toFixed(2) : '';
  $('lista-pag').innerHTML = estado.pagamentos.map((p, i) =>
    `<div><span>${NOMES_FORMA[p.forma]}${p.forma === 'credito' ? ` em ${p.parcelas}x de ${brl(p.valor / p.parcelas)}` : ''}</span>
     <span>${brl(p.valor)} <button type="button" class="btn perigo peq" data-rmpag="${i}" aria-label="Remover pagamento">×</button></span></div>`).join('');
  $('lista-pag').querySelectorAll('[data-rmpag]').forEach((b) => b.onclick = () => {
    estado.pagamentos.splice(b.dataset.rmpag, 1);
    atualizarTotais();
  });
  $('finalizar').disabled = !estado.itens.length || t.restante > 0.001 || descontoInvalido;
}

document.querySelectorAll('.formas button').forEach((b) => b.onclick = () => {
  document.querySelectorAll('.formas button').forEach((x) => x.classList.remove('ativo'));
  b.classList.add('ativo');
  estado.forma = b.dataset.forma;
  $('parcelas-box').hidden = estado.forma !== 'credito';
  $('pag-valor').focus();
  $('pag-valor').select();
});

function adicionarPagamento() {
  const t = totais();
  const valor = Math.round((parseFloat($('pag-valor').value) || 0) * 100) / 100;
  if (valor <= 0) return;
  if (t.restante <= 0) { alert('A venda já está paga.'); return; }
  if (estado.forma !== 'dinheiro' && valor > t.restante + 0.001) {
    alert(`PIX e cartão não geram troco. O máximo nessa forma é ${brl(t.restante)}.`);
    return;
  }
  estado.pagamentos.push({ forma: estado.forma, valor, parcelas: estado.forma === 'credito' ? parseInt($('parcelas').value) : 1 });
  $('pag-valor').blur();
  atualizarTotais();
}
$('add-pag').onclick = adicionarPagamento;
$('pag-valor').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); adicionarPagamento(); } });
$('desconto').oninput = atualizarTotais;
$('desconto-tipo').onchange = atualizarTotais;

// ---------- finalizar
async function finalizar() {
  if ($('finalizar').disabled) return;
  $('finalizar').disabled = true;
  const t = totais();
  const corpo = {
    itens: estado.itens.map((i) => ({ produto_id: i.produto.id, quantidade: i.quantidade, serial: i.serial })),
    pagamentos: estado.pagamentos,
    desconto: { tipo: $('desconto-tipo').value, valor: parseFloat($('desconto').value) || 0 },
    cliente_nome: $('cliente-nome').value,
    cliente_doc: $('cliente-doc').value,
    orcamento_id: window.PDV.orcamentoId || null,
  };
  const resp = await fetch(window.PDV.base + '/api/vendas', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) });
  const dados = await resp.json();
  if (!resp.ok) { alert(dados.erro); atualizarTotais(); return; }
  window.location = `${window.PDV.base}/vendas/${dados.venda_id}?nova=1`;
}
$('finalizar').onclick = finalizar;

// ---------- atalhos
document.addEventListener('keydown', (e) => {
  if (e.key === 'F2') { e.preventDefault(); $('busca').focus(); }
  if (e.key === 'F4') { e.preventDefault(); $('pag-valor').focus(); $('pag-valor').select(); }
  if (e.key === 'F9') { e.preventDefault(); finalizar(); }
  if (e.key === 'Escape') limparBusca();
});

// ---------- carregar orçamento do montador
(async () => {
  if (!window.PDV.orcamentoId) return;
  const resp = await fetch(window.PDV.base + '/api/orcamentos/' + window.PDV.orcamentoId);
  if (!resp.ok) return;
  const dados = await resp.json();
  dados.itens.forEach((p) => adicionar(p, null, p.quantidade));
  if (dados.cliente_nome) $('cliente-nome').value = dados.cliente_nome;
  if (dados.cliente_doc) $('cliente-doc').value = dados.cliente_doc;
})();

// ---------- CPF: preenche o nome se o cliente tem conta no site
$('cliente-doc').addEventListener('blur', async () => {
  const cpf = $('cliente-doc').value.replace(/\D/g, '');
  if (cpf.length !== 11) return;
  const r = await (await fetch(window.PDV.base + '/api/clientes?cpf=' + cpf)).json();
  if (r.cliente && !$('cliente-nome').value) $('cliente-nome').value = r.cliente.nome;
});

render();
