# MouraoShop: PDV + ERP para loja de informática

Projeto acadêmico open source sob a licença MIT.

Sistema de frente de caixa e gestão para uma loja de peças de computador com assistência técnica.
Feito em **Python (Flask)** com banco **SQLite**, roda localmente no navegador.

## Como rodar

1. Instale o Python 3.10 ou mais novo (no Windows, marque "Add Python to PATH" na instalação).
2. No terminal, dentro desta pasta:
   ```
   pip install -r requirements.txt
   python app.py
   ```
   No Windows também dá para dar dois cliques em `iniciar.bat`.
3. Abra no navegador. Cada site tem o seu próprio endereço IP:
   - Loja dos compradores: http://127.0.0.1:5000
   - Área do vendedor: http://127.0.0.2:5000
   - Administração: http://127.0.0.3:5000

   Cada endereço só abre o seu site (os outros caminhos dão "Página não encontrada") e tem login próprio.
   Os endereços ficam no começo do `app.py`, em `SITES`. Se o computador não aceitar IPs 127.0.0.x diferentes,
   o sistema usa automaticamente as portas 5000, 5001 e 5002 no 127.0.0.1 e avisa no terminal.

Na primeira execução o banco `mouraoshop.db` é criado com 34 produtos reais, vendas dos últimos 7 dias e ordens de serviço.
Para zerar tudo e recriar os dados de exemplo: `python database.py`

## Usuários de teste

| Usuário  | Senha    | Perfil        | Acesso                                           |
|----------|----------|---------------|--------------------------------------------------|
| admin    | admin123 | Administrador | Tudo                                             |
| vendedor | vend123  | Vendedor      | Caixa, PDV, montador, orçamentos, garantia       |
| tecnico  | tec123   | Técnico       | Ordens de serviço e garantia (na área do vendedor) |

Cliente de demonstração (site): CPF 529.982.247-25, senha cliente123

## Funcionalidades

**PDV:** abertura e fechamento de caixa com conferência (esperado x contado), sangria e suprimento; busca por nome, código de barras ou número de série; serial obrigatório para processadores, placas-mãe, placas de vídeo e SSDs; desconto com limite por perfil (vendedor até 10%); pagamento dividido entre dinheiro (com troco), PIX, débito e crédito em até 12x; comprovante com serial e fim da garantia de cada item; atalhos F2, F4 e F9.

**Loja (site do cliente):** vitrine com banner de ofertas girando, preços "de/por" com % de desconto, categorias, busca, página de produto carrinho e checkout: o cliente escolhe retirada ou entrega e paga com PIX ou cartão em até 12x (pagamento simulado; use o cartão de teste 4111 1111 1111 1111). A venda entra direto no sistema, baixa o estoque, separa os números de série e aparece no admin marcada como "Site", onde o admin atualiza o andamento (separando, pronto/enviado, entregue). Promoções são definidas pelo admin no campo "Preço de" do produto.

**Fotos dos produtos:** envie pela Administração (Produtos > Editar > Foto do produto) ou coloque vários arquivos de uma vez em `static/fotos/` usando o código de barras como nome (ex.: `7891000000219.jpg`). Sem foto, o site mostra uma ilustração.

**Montador de PC:** valida soquete do processador x placa-mãe, DDR4 x DDR5 e potência da fonte (consumo estimado + 30% de folga) e leva o PC montado direto para o pagamento.

**ERP:** cadastro de produtos com margem calculada; entrada de mercadoria com registro de seriais; fornecedores; alerta de estoque baixo; ordens de serviço com status, peças baixadas do estoque e mão de obra; consulta de garantia pelo serial; painel com faturamento, ticket médio, mais vendidos e gráfico semanal.

## Diferenciais da loja

**Monte pra mim:** o cliente informa o orçamento e o uso (jogos, edição de vídeo, estudo/escritório) e, se quiser, os jogos e a resolução do monitor. O sistema testa todas as combinações compatíveis em estoque (milhares, em cerca de 1 ms), escolhe a melhor para o uso, explica por que escolheu cada peça e avisa quando gastar mais não melhoraria nada.

**Roda ou não roda?:** no montador e no Monte pra mim, estimativa de qualidade gráfica e fluidez em 10 jogos populares, nas resoluções Full HD, Quad HD e 4K, indicando qual peça limita o desempenho. Baseado nas notas de desempenho de cada processador e placa de vídeo (editáveis no admin).

**Passaporte do PC:** toda venda com processador e placa-mãe vira um PC com passaporte (código MS-XXXXXX). A página pública mostra as peças originais com números de série, a contagem regressiva de cada garantia, o histórico de consertos e o que o PC roda, sem nenhum dado pessoal do dono. Tem QR code e etiqueta para imprimir e colar no gabinete. Ao abrir uma OS para um PC da loja, o conserto entra no passaporte.

## Estrutura

```
app.py          rotas e regras de negócio
database.py     tabelas (13) e dados de exemplo
templates/      telas HTML (Jinja2)
static/         CSS e o JavaScript do PDV
```

## Roteiro sugerido para a apresentação

1. Entrar como **vendedor** e abrir o caixa com R$ 200.
2. Em Montar PC, escolher um Ryzen AM4 com placa AM5 e mostrar o bloqueio; corrigir e clicar em "Salvar e vender agora".
3. No PDV, mostrar os seriais, dividir o pagamento (PIX + dinheiro com troco) e finalizar.
4. Copiar um serial do comprovante e consultar em "Consultar garantia".
5. Fechar o caixa informando um valor diferente para mostrar a conferência.
6. Entrar como **admin** e mostrar o painel e o estoque atualizados.


## Licença e créditos

O código, as telas, o CSS e as ilustrações das peças (desenhadas em SVG) são distribuídos sob a **licença MIT** (veja o arquivo `LICENSE`): qualquer pessoa pode usar, estudar, modificar e redistribuir, mantendo o aviso de copyright.

**Fotos dos produtos (`static/fotos/`):** são imagens de terceiros, pertencentes às respectivas fabricantes e lojas, incluídas apenas para fins acadêmicos e de demonstração. Elas **não** são cobertas pela licença MIT e não podem ser reutilizadas com base nela. Se você for dono de alguma dessas imagens e quiser que ela seja removida, abra uma *issue* no repositório. Sem as fotos, o sistema mostra ilustrações próprias (essas, sim, sob a licença MIT).

**Marcas e nomes de produtos** (AMD, Intel, NVIDIA, Kingston, Corsair etc.) pertencem aos seus donos e aparecem só como dados de exemplo.

**Dados de exemplo:** todos os nomes, CPFs e vendas do banco de demonstração são fictícios. O CPF 529.982.247-25 é um número de teste muito usado em exemplos.

**Pagamentos:** PIX e cartão são simulados. Nenhuma cobrança real é feita.

### Bibliotecas usadas (todas open source)

| Biblioteca | Licença | Uso |
|---|---|---|
| [Flask](https://flask.palletsprojects.com/) | BSD-3-Clause | Servidor web e rotas |
| [Werkzeug](https://werkzeug.palletsprojects.com/) / [Jinja2](https://jinja.palletsprojects.com/) | BSD-3-Clause | Servidor e templates (vêm com o Flask) |
| [qrcode](https://github.com/lincolnloop/python-qrcode) | BSD | QR code do Passaporte do PC |
| SQLite (via Python) | Domínio público | Banco de dados |

## Segurança

A chave que protege os logins é gerada no primeiro uso e salva no arquivo `.chave_secreta`, que não vai para o repositório. Em um servidor, prefira definir a variável de ambiente `MOURAOSHOP_SECRET`. As senhas de demonstração (admin123, vend123, tec123, cliente123) servem só para testes: troque-as antes de qualquer uso real.
