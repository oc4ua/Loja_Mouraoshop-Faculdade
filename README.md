# MouraoShop: PDV + ERP para loja de informática

**Sistema de frente de caixa e gestão feito para lojas de peças de computador com assistência técnica.** Controla número de série e garantia em cada venda, confere o caixa, baixa o estoque em tempo real e integra a loja física com uma loja online.

Projeto acadêmico open source (licença MIT), feito em **Python (Flask)** com banco **SQLite**.

## Acesse online

O sistema está publicado e tem três portais, cada um com seu próprio login:

| Portal | Endereço | Login de demonstração |
|---|---|---|
| **Vendedor (PDV)** | https://mouraoshop.pythonanywhere.com/vendedor | `vendedor` / `vend123` · técnico: `tecnico` / `tec123` |
| **Administração** | https://mouraoshop.pythonanywhere.com/admin | `admin` / `admin123` |
| **Loja online (cliente)** | https://mouraoshop.pythonanywhere.com | CPF `529.982.247-25` / `cliente123` |

> Ambiente de demonstração: os dados são fictícios, os pagamentos são simulados e o banco pode ser zerado a qualquer momento.

## O problema

Uma loja de informática tem necessidades que um PDV genérico não atende:

- **Garantia sem controle:** cada peça tem número de série e prazo de garantia próprios. Sem registro, a loja não consegue provar se uma peça foi vendida por ela nem quando.
- **Caixa que não fecha:** no fim do dia, o dinheiro da gaveta não bate e não há como saber onde está a diferença.
- **Estoque desatualizado:** vende-se peça que já acabou ou monta-se um PC com peças incompatíveis.
- **Assistência desorganizada:** o técnico não sabe o que o cliente comprou, e o cliente não sabe em que pé está o conserto.

## Quem é beneficiado

- **Dono da loja:** vê faturamento, estoque e conferência de caixa em tempo real.
- **Vendedor:** vende rápido, sem erro de troco e com limite de desconto automático.
- **Técnico:** abre a ordem de serviço já sabendo o que o cliente comprou e se está na garantia.
- **Cliente:** recebe comprovante com a garantia de cada peça e acompanha compras e consertos pelo site.

## Funcionalidades

### PDV (portal do vendedor)
- Abertura e fechamento de caixa com conferência automática (valor esperado x contado), sangria e suprimento.
- Busca de produto por nome, código de barras ou número de série.
- **Número de série obrigatório** para processadores, placas-mãe, placas de vídeo e SSDs, ligado à venda.
- Desconto com limite por perfil (vendedor até 10%).
- Pagamento dividido entre dinheiro (com troco calculado), PIX, débito e crédito em até 12x.
- Identificação do cliente por CPF, com preenchimento automático para quem tem conta.
- Comprovante com o número de série e a data de fim da garantia de cada item.
- Consulta de garantia pelo número de série.
- Ordens de serviço: ao digitar o CPF, aparecem as compras do cliente para escolher com um clique; peças usadas saem do estoque; o cliente acompanha o andamento pelo site.
- Atalhos de teclado: `F2` buscar, `F4` pagamento, `F9` finalizar.

### Administração (ERP)
- Painel com faturamento do dia, vendas no site, ticket médio, gráfico da semana, mais vendidos e alerta de estoque baixo.
- Cadastro de produtos com margem calculada, foto, preço promocional e especificações técnicas.
- Entrada de mercadoria com registro dos números de série; fornecedores.
- Relatórios de vendas (loja física e site), fechamentos de caixa, ordens de serviço e clientes.
- Acompanhamento dos pedidos do site (separando, pronto/enviado, entregue).

### Loja online (portal do cliente)
- Vitrine com banner de ofertas, categorias, busca, página de produto e carrinho.
- Checkout com retirada na loja ou entrega, pagamento por PIX ou cartão em até 12x (simulado). A venda entra direto no sistema, baixa o estoque e separa os números de série.
- Minha conta: compras, garantias, pedidos e consertos em andamento.

### Diferenciais
- **Monte pra mim:** o cliente informa o orçamento e o uso (jogos, edição, escritório) e o sistema testa todas as combinações compatíveis em estoque, escolhe a melhor e explica por que escolheu cada peça.
- **Roda ou não roda?:** estimativa de desempenho em 10 jogos populares (Full HD, Quad HD e 4K), indicando qual peça limita o PC.
- **Passaporte do PC:** todo PC montado ganha uma página pública com as peças originais, números de série, garantias e histórico de consertos, sem dados pessoais do dono, com QR code para colar no gabinete.
- **Montador com verificação de compatibilidade:** soquete do processador, tipo de memória (DDR4/DDR5) e potência da fonte.

## Arquitetura

Aplicação web cliente-servidor organizada no padrão MVC:

| Camada | Onde fica | O que faz |
|---|---|---|
| Model (dados) | `database.py`, `mouraoshop.db` | 15 tabelas em SQLite: produtos, seriais, vendas, pagamentos, caixas, ordens de serviço, clientes e outras |
| View (telas) | `templates/`, `static/` | HTML com Jinja2, CSS e JavaScript |
| Controller (regras) | `app.py` | Rotas e regras de negócio: estoque, troco, desconto, compatibilidade, garantia |

Os três portais são o mesmo sistema e o mesmo banco: uma venda no site aparece na hora no admin, e uma OS aberta pelo técnico aparece na conta do cliente.

**Segurança:** senhas guardadas com hash; do cartão ficam só a bandeira e os 4 últimos dígitos; cada perfil acessa apenas o seu portal, com verificação no servidor; regras como estoque, desconto e CPF são validadas no servidor.

## Rodar no próprio computador

1. Instale o Python 3.10 ou mais novo (no Windows, marque "Add Python to PATH").
2. Na pasta do projeto:
   ```
   pip install -r requirements.txt
   python app.py
   ```
   No Windows, também dá para dar dois cliques em `iniciar.bat`.
3. No computador, cada portal tem seu próprio endereço IP local:
   - Loja: http://127.0.0.1:5000
   - Vendedor: http://127.0.0.2:5000
   - Administração: http://127.0.0.3:5000

   Se o sistema não aceitar IPs diferentes, ele usa as portas 5000, 5001 e 5002 e avisa no terminal.

Na primeira execução, o banco `mouraoshop.db` é criado com 42 produtos reais, vendas dos últimos dias e ordens de serviço. Para zerar e recriar os dados de exemplo: `python database.py`.

## Publicar de graça (PythonAnywhere)

Na hospedagem, os três portais ficam no mesmo endereço, separados pelo caminho: `/`, `/vendedor` e `/admin`.

1. Crie uma conta gratuita em https://www.pythonanywhere.com.
2. Em **Consoles › Bash**:
   ```
   git clone https://github.com/oc4ua/mouraoshop.git
   cd mouraoshop
   python3 -m pip install --user -r requirements.txt
   ```
3. Em **Web › Add a new web app**, escolha **Manual configuration** e a mesma versão do Python do console.
4. No **WSGI configuration file**, deixe só:
   ```python
   import sys
   sys.path.insert(0, "/home/SEU-USUARIO/mouraoshop")
   from wsgi import application
   ```
5. Em **Static files**: URL `/static/`, diretório `/home/SEU-USUARIO/mouraoshop/static`.
6. Clique em **Reload**.

Para atualizar depois: envie as mudanças para o GitHub, rode `git pull` no Bash e clique em **Reload**. No plano gratuito, renove o site uma vez por mês no botão **Run until 1 month from today**.

## Estrutura

```
app.py          rotas e regras de negócio
database.py     tabelas e dados de exemplo
wsgi.py         ponto de entrada para hospedagem
templates/      telas (Jinja2)
static/         CSS, JavaScript e fotos dos produtos
```

## Tecnologias (todas open source)

| Biblioteca | Licença | Uso |
|---|---|---|
| [Flask](https://flask.palletsprojects.com/) (com Werkzeug e Jinja2) | BSD-3-Clause | Servidor web, rotas e telas |
| [qrcode](https://github.com/lincolnloop/python-qrcode) | BSD | QR code do Passaporte do PC |
| SQLite (via Python) | Domínio público | Banco de dados |

## Licença e créditos

O código, as telas, o CSS e as ilustrações das peças (em SVG) estão sob a **licença MIT** (arquivo `LICENSE`).

**Fotos dos produtos (`static/fotos/`):** imagens de terceiros, pertencentes às fabricantes e lojas, incluídas apenas para fins acadêmicos. Elas **não** são cobertas pela licença MIT. Se você for dono de alguma delas e quiser a remoção, abra uma *issue*.

**Marcas e produtos** (AMD, Intel, NVIDIA, Kingston, Corsair e outras) pertencem aos seus donos e aparecem como dados de exemplo. Os nomes, CPFs e vendas do banco de demonstração são fictícios.

A chave que protege os logins é gerada no primeiro uso, no arquivo `.chave_secreta`, que não vai para o repositório. Em servidor, prefira a variável de ambiente `MOURAOSHOP_SECRET`.
