# Delivery e Distribuição

## Referência e escopo observado

Em 27/11/2026, a conta autenticada do FazPedidoPro permitiu observar o Dashboard, pedidos, venda rápida, catálogo, histórico de estoque, equipe, vasilhames, venda a prazo, despesas, pagamentos, relatórios e todas as seções da configuração da Loja rápida. Acionei os modelos de água e gás no formulário. Na loja pública, as opções de água com e sem troca estavam indisponíveis. Uma unidade do item disponível pôde entrar no carrinho e o incremento seguinte ficou bloqueado. Abri a revisão do pedido, alternei o pagamento e fechei a simulação. A Venda rápida também chegou ao resumo, depois da seleção de cliente avulso, produto, vasilhames, pagamento e entrega. Nenhum pedido, ajuste, envio ou configuração foi gravado na conta. Despacho, cobrança e conclusão de entrega têm referência na documentação e seguem sem observação de uma transação completa no FazPedidoPro. [Painel](https://fazpedido.pro/app) · [Vitrine de referência](https://fazpedido.pro/c/distribuidora-kayky) · [FAQ oficial](https://fazpedido.pro/faq/)

O pacote REA 6.4.0 foi localizado no cache do npm. A instalação isolada ficou bloqueada por dependências ausentes no cache e pela indisponibilidade do registro. A evidência de interface veio da sessão autorizada no navegador. [REA](https://github.com/morluto/rea)

| Área | Evidência da referência | Implementação na Orion |
| --- | --- | --- |
| Dashboard e pedidos | Listas, data, indicadores e busca observados. A FAQ descreve criação, cancelamento, rastro de atividades e mensagens iniciadas pelo operador. | Dashboard por dia e fuso do negócio, recebimentos registrados, fila de entrega e estoque baixo. Pedidos com busca, filtros e histórico. Venda rápida de balcão, retirada e entrega. |
| Catálogo e estoque | Busca, status, categoria, cadastro e ajustes observados. Os modelos são acionáveis antes de salvar. A FAQ descreve indisponibilidade sem saldo e visibilidade independente na loja. | Página de cadastro e edição, modelos, marca, foto própria ou imagem da biblioteca. Campos de SKU, tipo de preço e variação ficam em Campos avançados. Disponibilidade por canal conferida no servidor. Entrada, saída, contagem, reserva, liberação, baixa e devolução com histórico. O saldo iniciado ou recontado em Produtos e estoque acompanha os movimentos e as reservas da Orion. Observações externas e contagens antigas ainda não convertidas exigem confirmação após sua validade, de até 24 horas. |
| Clientes | Cadastro e busca observados. A FAQ descreve histórico de compras, endereço e vasilhames. | Cadastro rápido e prevenção de duplicidade por telefone na mesma empresa. Pedido vinculado ao CRM, cópia do último endereço de uma entrega concluída sob confirmação e relatório de vendas por cliente. |
| Cobertura e entregas | Fila vazia e configurações de cobertura observadas. A FAQ descreve cliente ausente, reagendamento, recebimento e entrega. | Taxa por cidade, UF e bairro, exclusões, janelas e antecedência de agendamento. Cadastro e seleção manual de entregador. O pedido em rota pode voltar à fila após confirmar o retorno dos itens. Ausência e reagendamento ficam no histórico. |
| Vasilhames | Cadastro e histórico disponíveis, sem empréstimos registrados na conta observada. A FAQ descreve troca, vazios recebidos e saldo por cliente. | Estoque separado de vazios, saldo em comodato por cliente e histórico. O operador confirma troca e empréstimo ligados aos itens do pedido na conclusão. Uma devolução recompõe estoque e desfaz as movimentações que ainda podem ser revertidas, com validação de saldo. |
| Recebimentos e venda a prazo | Filtros de cobrança observados. A FAQ confirma baixas parciais e saldo remanescente. | Recebimentos em dinheiro, cartão ou Pix informados e confirmados pelo operador. Venda a prazo exige cliente e vencimento e permite baixas parciais ou integral. Cada baixa registra um lançamento financeiro. Devolução integral encerra o saldo a receber e registra estorno do que foi efetivamente recebido, quando confirmado pelo operador. |
| Financeiro e relatórios | Despesas, pagamentos e abas de relatórios observados. A FAQ descreve rastreabilidade. | Despesas e lançamentos usam o Financeiro existente, conforme a permissão da empresa. Relatórios de vendas, produtos, clientes, posição e movimentações de estoque, contas a receber e vasilhames. Cada CSV usa os mesmos filtros da tela e exporta o conjunto completo do recorte. |
| Loja rápida | Identificação, cor, dias e horários, pagamento, cobertura, endereço, visual da vitrine, vasilhames, avisos e lista de produtos observados. O checkout exibe identificação, entrega ou retirada, pagamento e um resumo do total. | Gestão de marca, horários, feriados, pedido mínimo, previsão, opções de pagamento e ordem dos produtos. Prévia autenticada, indicador de publicação e pausa de pedidos independentes. Carrinho com estoque, seleção de horário de entrega, confirmação de troca, troco e observação. A confirmação reserva o estoque. A equipe conclui o pedido, confirma o recebimento, movimenta os vasilhames e vincula o cliente. |
| Funcionários | Lista de equipe e convite observados. A FAQ documenta login de equipe e permissões. | Reutilização das contas e permissões do painel. Cadastro de entregadores para atribuição manual. Operação externa por aplicativo de entregador ainda não está incluída. |

## Portas de publicação e segurança

- A área do painel requer uma conta pessoal vinculada à empresa de Delivery. A lista de empresas de avaliação é definida em `ORION_DELIVERY_PREVIEW_TENANTS`. A ausência da empresa na lista desabilita os módulos para ela.
- A vitrine começa desativada. Exige o mesmo tenant em `ORION_DELIVERY_PUBLIC_TENANTS`, publicação explícita no painel e catálogo revisado. Só são publicados itens ativos com preço fixo autorizados. O modo entrega exige política de cobertura. A loja aplica validação de acesso, limites de uso e orçamento assinado antes de reservar o estoque. O código de acompanhamento é entregue ao comprador e a resposta de acompanhamento não inclui dados pessoais.
- A loja restringe categorias e exclui os itens regulados identificados na revisão do catálogo. No tipo Gás e Água, a categoria pública admitida é água. A ativação de GLP requer análise separada das condições de revenda e distribuição. [Revenda de GLP](https://www.gov.br/anp/pt-br/assuntos/distribuicao-e-revenda/revendedor/glp) · [Distribuição de GLP](https://www.gov.br/anp/pt-br/assuntos/distribuicao-e-revenda/distribuidor/glp)
- O checkout público depende da chave de assinatura do site e do limitador de acesso. Mudanças de preço ou da revisão do catálogo exigem nova conferência. A exposição de cada loja é independente da publicação da imagem no Railway.
- Pendências de produto incluem múltiplos endereços por cliente, integração Pix com provedor e pagamento antecipado, WhatsApp transacional, alertas de cobrança, parcelamento programado, aplicativo do entregador, roteirização automática, rastreamento por localização, entrega recorrente e fidelização. Pagamento parcial registrado e escolha de Pix como preferência já existem.

## Interface

O painel de Barbearia define os padrões de navegação, formulários, botões e diálogos compartilhados em `app/static/orion-suite.js`, estilos em `app/static/orion-suite.css` e máscaras em `app/static/orion-fields.js`. Delivery reaproveita os componentes e os temas. A loja tem recursos próprios e mantém a identidade visual da Orion.

## Matriz de revisão

| Recurso | Evidência e regras | Estado e verificação na Orion |
| --- | --- | --- |
| [Cadastro de produto](https://fazpedido.pro/app/produtos) | Formulário dedicado com nome, categoria, preço, custo, unidade, código, estoques mínimo e inicial, ativação, vitrine e modelos Água 20L e Gás 13kg. | Página separada. Os modelos preenchem identificação, unidade e imagem. O usuário define preço e saldo. Campos avançados ficam recolhidos. A suíte verifica preenchimento, gravação, edição e retorno à lista. |
| Imagens de produto | O seletor observado tem 15 imagens: Garrafão 20L, Gás P13, Gás P45, Fardo, Água pequena, Garrafa 2L, Bebidas, Gelo, Lata, Mangueira, Mercearia, Registro, Carvão, Descartáveis e Outros. Os termos do serviço não concedem licença de reutilização dos recursos. [Termos](https://fazpedido.pro/termos/) | 16 imagens originais, incluindo garrafão 10 L, no diretório `app/static/delivery-products`. WebP de 224 × 224 com transparência. Fotos próprias usam o armazenamento de mídia existente. O backend valida a empresa proprietária e resolve o caminho da imagem para catálogo, pedido, vitrine e prévia. |
| Modalidades e troca | A vitrine de referência apresenta água com e sem troca como ofertas separadas. O estoque reduz as opções disponíveis no carrinho. | Variações com preços separados. A variação com troca vincula um tipo de vasilhame e exige um vazio por unidade. A equipe confirma o movimento físico na conclusão. Venda interna, entrega, retirada e uso na vitrine têm controles independentes. |
| [Configuração da Loja rápida](https://fazpedido.pro/app/loja-rapida) | Link, catálogo, horários e pausa são controles distintos. Observadas também previsão, Pix manual, bairro, raio, ponto geográfico e preferências de vasilhames. | Link público e ações de publicação dependem da autorização de loja. A prévia autenticada usa a vitrine e o catálogo reais sem envio de pedido. Configuração agrupa marca, horário e dias especiais, atendimento, cobrança no recebimento e exibição. Cobertura por bairro e horários de entrega usam Logística. A busca por CEP auxilia o preenchimento e mantém a verificação de cobertura. Raio geográfico, cupons e Pix antecipado ainda pendentes. |
| Pedido da loja | Adição ao carrinho e revisão testadas na referência. O pedido exige identificação e pagamento. | Checkout por código privado. Conferência do preço, estoque, disponibilidade por modalidade, área, pedido mínimo, troco e troca antes da confirmação. Idempotência e limite de pedidos simultâneos testados no PostgreSQL. O pedido de visitante é vinculado ao CRM quando a equipe confirma a conclusão. |
| Clientes e Financeiro | Menu de Clientes observado e documentação descreve histórico, recorrência, cobrança e pagamentos. | A liberação de avaliação de Delivery inclui Clientes e Financeiro básico para empresas ativas autorizadas. Cadastro, relatórios, contas a receber e histórico compartilham o tenant. Endereços múltiplos e importação ainda pendentes. |
| [Rastro de atividades](https://fazpedido.pro/app/relatorios) | Aba observada em Relatórios e a FAQ descreve a rastreabilidade de cada pedido. | Relatório por período, área e referência, com eventos de pedidos, produtos, estoque e recipientes. A visualização e o CSV usam os mesmos filtros. |
| [Despesas](https://fazpedido.pro/app/despesas), pagamentos e equipe | Despesa pede descrição, valor e data, além de categoria, status, pagamento e observação. Consulta por intervalo, categoria e status com CSV. Recebimentos são agrupados por método. Convite de equipe pede nome, e-mail e permissões granulares. | Financeiro e permissões da Orion reaproveitados. O acerto do entregador, fechamento de caixa por turno e permissões específicas de coletor ainda precisam de fluxo próprio. |
| [Cobrança a prazo](https://fazpedido.pro/app/venda-a-prazo) | O formulário observado oferece chave Pix, modelo de mensagem, prévia e variáveis de cliente, saldo e atraso. A lista vazia permite filtrar atraso. | A Orion registra saldo, vencimento, baixas parciais e estorno. O modelo de cobrança e os envios pelo WhatsApp ainda precisam de configuração e integração autorizada. |
| Fornecedores, compras e integrações | Fornecedores e compras dedicados não apareceram no menu observado. Integrações de pagamento e mensagens não foram acionadas. | Estoque registra entradas de compra. Cadastro de fornecedor, compras com conta a pagar, aplicativo do entregador, impressão, automações, Pix dinâmico e WhatsApp transacional seguem pendentes de implementação ou credenciais aplicáveis. |

### Dimensões observadas na biblioteca de referência

As 15 imagens são servidas em WebP pelo próprio domínio do FazPedidoPro. As dimensões são as naturais, lidas no formulário autenticado. A origem autoral e uma licença de redistribuição não foram identificadas. A Orion usa um conjunto original de imagens com fundo transparente.

| Imagem | Dimensões | Imagem | Dimensões |
| --- | ---: | --- | ---: |
| Garrafão 20 L | 640 × 1142 | Gás P13 | 469 × 667 |
| Gás P45 | 235 × 652 | Fardo de água | 640 × 467 |
| Água pequena | 243 × 655 | Garrafa 2 L | 253 × 682 |
| Bebidas | 467 × 654 | Gelo | 525 × 649 |
| Lata | 359 × 652 | Mangueira de gás | 652 × 398 |
| Mercearia | 655 × 650 | Registro de gás | 649 × 495 |
| Carvão | 450 × 660 | Descartáveis | 634 × 650 |
| Outros | 608 × 655 | | |

## Banco de dados e homologação

| Migrações | Alterações |
| --- | --- |
| `0099` a `0101` | Detalhes de catálogo com RLS, pedidos e reservas, fila de despacho, taxa e endereço associados ao pedido. |
| `0102` a `0104` | Estoque de vazios, empréstimos, venda a prazo e vínculo da devolução com o estorno financeiro. |
| `0105` a `0108` | Política de cobertura, janelas e entregadores, vitrine opt-in e pedidos públicos, movimentações de vasilhames ligadas ao pedido e baixa parcial de contas a receber. |
| `0109` a `0110` | Perfil de produto com RLS, controles por modalidade, vínculo de troca, ordenação de vitrine, instrução de troco e observação do cliente. Aplicação aditiva a partir da versão de avaliação existente. |

O workflow `delivery-review.yml` roda o painel com PostgreSQL e Redis isolados, autenticação e dados sintéticos. A revisão anterior gerou capturas em nove larguras e nos modos claro, escuro e sistema. A execução correspondente ao código publicado deve ser conferida antes de aprovar a implantação. [Homologação do painel](https://github.com/QGBALTIGO/orion-assistente/actions/workflows/delivery-review.yml)

O projeto separado de homologação foi criado no Railway, onde o plano gratuito bloqueou a criação do primeiro serviço. O workflow `delivery-release.yml` prepara uma imagem com as mudanças de Delivery sobre a base de produção fixada, ensaia a cadeia de migrações e a compatibilidade de retorno à imagem anterior com o banco avançado, e publica a imagem com digest no GHCR. O workflow não executa o deploy do Railway. A validação da implantação requer conferir os logs de backup e migração, a saúde do serviço e a visibilidade das rotas apenas para as empresas autorizadas. [Workflow de publicação](https://github.com/QGBALTIGO/orion-assistente/actions/workflows/delivery-release.yml)

## Publicação de avaliação

Revisão publicada em 27/11/2026 no ambiente autorizado da empresa Test. A publicação registrou a revisão `0110_delivery_checkout_options`. A avaliação foi confirmada no Chrome, com o cadastro, a Loja rápida, a prévia privada, o Rastro de atividades e a consulta real de CEP no formulário de entrega. A vitrine pública da empresa segue despublicada. A homologação da imagem publicada aprovou 59 testes Python e 151 de interface, incluindo Chromium, PostgreSQL e Redis. [Testes e capturas](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46036443784) · [Imagem de publicação](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46036446567)
