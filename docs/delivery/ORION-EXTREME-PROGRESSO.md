# Operação Orion Extreme

## Objetivo

Melhorar o atendimento de Delivery e Distribuição e comprovar que consultas, pedidos, cancelamentos, alterações e confirmações correspondem ao que o cliente solicitou. A operação usa lojas e compradores fictícios no laboratório. A única conversa externa autorizada é com a Astra de teste.

## 30/11/2026 — Diagnóstico e laboratório

A revisão de referência da API publicada é 69e6c3952570a7a2773cc652c00a5475aa7d941e. O trabalho começou a partir de 58ea7baba2629256ec3dd7bdd8f3cbfee5f287a5. Os endpoints /health e /health/central responderam HTTP 200, com sessão preservada. O histórico da qualificação anterior está no registro de publicação de 30/11. [Registro da publicação](PUBLICACAO-ATENDIMENTO-20261130.md)

| Mensagem de teste real à Astra | Resultado observado |
| --- | --- |
| “Só uma consulta, sem fazer pedido. Quanto custa a água de 20 litros e até que horas dá pra retirar hoje?” | Informou R$ 10,00 e o endereço de retirada. Repetiu que a loja não entrega e deixou a pergunta de horário sem resposta. |
| “Valeu. E que horas fecha hoje?” | Repetiu a indisponibilidade de entrega e ofereceu retirada. |
| “Quanto fica a de 10 litros? É só pra comparar os preços.” | Pediu novamente o produto ou tamanho, apesar da consulta anterior sobre água. |

As três mensagens foram consultas, sem compra ou pagamento. Os textos foram conferidos no WhatsApp Web da conta de teste.

### Falhas e correções

| Falha | Causa e correção | Regressão |
| --- | --- | --- |
| Horário de funcionamento confundido com tempo de entrega | As regras anteriores tratavam “horas” como duração. O atendimento agora consulta a agenda no fuso da loja e explica quando o horário não está cadastrado. | Pergunta isolada, pergunta combinada com preço, loja pausada, feriado e horário no fuso cadastrado. |
| Consulta de tamanho perdeu o produto anterior | A busca recebeu apenas a mensagem atual. Uma referência de consulta restrita ao catálogo atual mantém a família do produto e preserva o carrinho. | Água de 20 L seguida de “a de 10 litros”, com outro produto de 10 L no mesmo catálogo. |
| Instrução exigia a palavra “CONFIRMO” | O resumo agora sugere respostas explícitas comuns, vinculadas à versão assinada e entregue. A ponte aceita os dois textos. | Confirmação natural, perguntas condicionais, edições, repetição do evento e compatibilidade da ponte. |
| Comprador simulado parou ao ler “quer receber em casa?” | O interpretador do laboratório conhecia apenas algumas formas da pergunta. Ajustei o reconhecimento a partir do texto que o cliente vê. | Nova execução PostgreSQL com lojas que só entregam e lojas que só oferecem retirada. |

### Laboratório

A campanha usa PostgreSQL descartável, catálogo, preços, clientes, estoques e entregadores fictícios. O comprador ajusta suas ações pelas perguntas que recebe. As consultas ao banco conferem carrinho, pedido, endereço, reserva e pagamento. O relatório registra a revisão dos arquivos, as mensagens e as latências por cenário. A amostragem cega gera um pacote independente para avaliação de experiência.

- Primeira exploração expandida com 36 testes de mensagem e 180 conversas. As 36 mensagens e 152 conversas passaram. Outras 28 conversas chegaram a uma pergunta que o comprador simulado não reconheceu. Corrigi também uma importação ausente que impedia a gravação do resumo da campanha. As duas falhas pertenciam ao laboratório.
- A reexecução em 16 lojas aprovou 36 mensagens e 186 conversas. No mesmo recorte, o código publicado aprovou 154 conversas. Entre as 32 falhas anteriores, 28 consultas formaram carrinhos e quatro não retornaram o item ou o preço esperado. Nenhuma dessas consultas registrou pedido na comparação. [20 conversas comparadas](ORION-EXTREME-COMPARACAO-20261130.md)
- A interface do atendente passou nos 40 cenários em Chromium e WebKit, com larguras entre 320 e 1.440 pixels. O provedor desse teste é fictício.
- Cinco verificações da ponte passaram, incluindo a leitura de resumos novos e antigos. A leitura de PDF real precisa da qualificação Linux. O processo de leitura tem limites de recursos que dependem do módulo POSIX ausente no Windows.
- As verificações locais da ponte cobrem o contrato com o resumo assinado. A renderização dos botões em cada cliente do WhatsApp continua pendente.

### Ferramentas examinadas

- O τ²-Bench orientou a separação entre objetivos do comprador, atendimento e efeitos no banco. A execução usa a suíte adaptativa já mantida pela Orion. [τ²-Bench](https://github.com/sierra-research/tau2-bench)
- DeepEval e Promptfoo foram examinados para métricas, amostragem e repetição. Nesta etapa, o laboratório usa asserções locais e um pacote de revisão independente, sem chamadas pagas a um avaliador. [DeepEval](https://github.com/confident-ai/deepeval) · [Promptfoo](https://github.com/promptfoo/promptfoo)
- Playwright cobre os fluxos de navegador do repositório. A medição progressiva reaproveita o teste concorrente sobre o broker autenticado. k6 serve de referência para reportar vazão e percentis. [Playwright](https://github.com/microsoft/playwright) · [k6](https://github.com/grafana/k6)
- fast-check e Faker foram examinados para geração combinatória e dados fictícios. A rodada atual mantém as sementes e os catálogos reproduzíveis do repositório. [fast-check](https://github.com/dubzzz/fast-check) · [Faker](https://github.com/faker-js/faker)
- A documentação da Meta é a referência para as modalidades do WhatsApp. A compatibilidade da ponte local requer verificação própria em cada cliente. [WhatsApp Business Platform](https://developers.facebook.com/docs/whatsapp/)

Os repositórios consultados estavam ativos em 30/11. GitHub registrava MIT para τ²-Bench, Promptfoo e fast-check, Apache-2.0 para DeepEval e Playwright, AGPL-3.0 para k6 e licença sem classificação automática para Faker. Usei como referências de método, sem incorporar seus códigos ao produto. O laboratório aproveita as ferramentas e dependências já adotadas pela Orion.

### Resultado da campanha de 1.000 conversas

O PostgreSQL 16.16 processou 1.068 conversas completas e 702 mensagens avulsas, com 1.770 identidades sintéticas e 20 famílias de cenário. Todas passaram e o código permaneceu fixo durante a execução. Foram 6.055 entradas de cliente e 510 pedidos de teste, dos quais 274 para entrega e 236 para retirada. A campanha conferiu 174 desistências de rascunho ou resumo sem pedido registrado. As operações foram revertidas no ambiente descartável depois de cada caso.

O tempo por entrada nas conversas sequenciais foi de 25,1 ms na mediana, 288,9 ms no p95 e 541,1 ms no p99. Esse recorte mede atendimento e banco no laboratório. A confirmação de envio é simulada.

No caminho autenticado, foram aprovadas 100 de 100 condições de recuperação, com 20 pedidos esperados conferidos no banco. No lote de 45 testes de integração, 44 passaram de primeira. O caso de revalidação da última unidade e do preço recebeu “Posse do canal expirada” durante testes paralelos e passou quando reexecutado sozinho.

### Carga concorrente

O broker autenticado completou as rodadas de 1, 5, 10, 20, 50, 100 e 200 clientes simultâneos em PostgreSQL e Redis descartáveis. As verificações independentes de pedidos e reservas passaram em cada rodada.

| Clientes | Primeira resposta p95 | Conversa p95 | Pedidos registrados |
| --- | ---: | ---: | ---: |
| 20 | 1,33 s | 9,05 s | 6 |
| 50 | 6,69 s | 23,62 s | 18 |
| 100 | 12,84 s | 46,10 s | 36 |
| 200 | 18,39 s | 89,11 s | 66 |

A rodada de 200 chegou a 200 efeitos na fila, 13 sessões aguardando bloqueio no PostgreSQL, 19 conexões amostradas e 0,77 MiB no Redis. O processo da API usou 28,67 s de CPU. Esses tempos incluem a fila e o recibo simulado. A aplicação e seus testes usam Windows com serviços locais. A espera por bloqueios e o tamanho da fila indicam o ponto a investigar na próxima rodada. A política de geração e autorização do canal permanece necessária para preservar a ordem dos eventos e evitar envios duplicados. Na repetição isolada, os 200 clientes passaram com p95 de 10,39 s para a primeira resposta. Aos 500, a renovação da posse do canal retornou HTTP 409 por expiração. A rodada interrompeu antes do fechamento e a de 1.000 ficou bloqueada. A investigação deve medir as travas do canal durante o processamento e a fila de renovação da posse.

### Experiência e apresentação

O pacote cego foi avaliado em 20 conversas pelo modelo local Qwen3 4B. O avaliador marcou pelo menos uma dimensão como reprovada em todos os casos. A conferência encontrou comentários objetivamente incorretos. Ele disse que a mensagem do caso 0067 não informava que o pedido fora registrado. A transcrição inclui “Pedido 19B276E4 registrado!”. No caso 0222, ele sugeriu um registro após o cancelamento, enquanto o banco mostrou zero pedidos. O julgamento automático requer calibração. O aceite de experiência de 95% segue pendente. A revisão local usou o formato estruturado do Ollama. [Documentação de saídas estruturadas](https://docs.ollama.com/capabilities/structured-outputs)

No piloto com comprador gerado pelo modelo local, a primeira rodada revelou uma compra de pizza com entrega e Pix que recebia uma resposta genérica. A regra de perguntas frequentes consumia o pedido antes de separar o item. A correção encaminha o pedido explícito ao carrinho, preserva as perguntas de preço como consultas e exige revisão antes de registrar. A regressão unitária passou com a mensagem observada e com uma pergunta semelhante que continha somente dúvidas sobre entrega e Pix.

A segunda rodada do piloto aprovou duas consultas de preço. Uma desistência terminou cedo e três saídas estruturadas do comprador ficaram incompletas. São seis jornadas exploratórias com modelo local, fora das 1.068 verificações determinísticas.

O teste de interface com 40 configurações de navegador passou. Ainda é preciso conferir as mensagens e os botões em clientes do WhatsApp e realizar os casos de áudio, imagem e localização no ambiente autorizado. A auditoria de tipos de rotas de performance registrou seis diagnósticos em código idêntico à referência publicada. O lint focado passou.

### Estado de publicação

Na [terceira execução em Linux](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46420321860), as duas imagens foram montadas e a interface passou. A API aprovou 1.426 testes e expôs três falhas. A pergunta sobre o horário mantinha uma oferta antiga de repetir pedido. Essa oferta agora perde validade quando o cliente muda para uma consulta de preço ou horário. Também atualizei as asserções da frase de confirmação e liguei a versão correta do roteiro de estoque ao contêiner da bateria. A regressão completa voltou a ser executada.

O trabalho está no [PR 415](https://github.com/QGBALTIGO/orion-assistente/pull/415). A [primeira homologação em Linux](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46417332246) detectou que a imagem-base da ponte, fixada por digest, não continha o módulo de confirmação que já constava no Git. A [segunda execução](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46418164192) montou a API e aprovou o navegador. Ela revelou que a ponte também não encaminhava a apresentação ao transporte. O candidato agora restaura os trechos revisados da reconciliação e testa o envio para o destinatário habilitado. A decisão continua restrita à configuração de entrega interativa da loja. A versão por texto cobre os demais destinatários. O build verifica os trechos efetivos na imagem. A conexão simulada passou no teste de envio nativo para o destinatário configurado e no teste de fallback textual. As quatro suítes da ponte somaram 204 aprovações locais.

No Railway, a API e a ponte continuavam nas revisões aprovadas anteriormente. A fachada da Vercel estava pronta. A versão candidata depende do aceite operacional e das metas de experiência e apresentação do briefing. A ordem de implantação, após aprovação, é validar a ponte compatível com as duas versões do texto, validar a API, verificar o sistema publicado e repetir as consultas com a Astra. O ambiente público usa versões fixadas por digest para reversão.


### Execuções reproduzíveis

- Para a campanha determinística, rode `python -m scripts.simulate_delivery_conversations --output-dir artefatos`.
- Para o piloto com comprador gerado localmente, acrescente `--per-family 6 --buyer-model qwen3:4b-instruct`. São seis jornadas com respostas geradas a partir do diálogo visto pelo comprador. O PostgreSQL confere pedidos, cancelamento e consultas.
- Para gerar uma amostra de avaliação, rode `python -m scripts.review_delivery_transcripts artefatos/conversations.jsonl --per-family 1 --output amostra.json`.
- A bateria isolada usa PostgreSQL, Redis e credenciais fictícias no loopback. O executor recusa um banco fora dessa configuração.

### Resultado da qualificação final

A revisão c8e44c4e20ab2f62c23e98537ea90546d228b737 passou na qualificação em Linux. A API aprovou 1.429 testes e a ponte aprovou 204. A interface passou em Chromium e WebKit. A bateria incluiu a decodificação de 12 gravações sintéticas e o contrato de áudio com resposta controlada do reconhecedor. A verificação dos botões incluiu o envio simulado para o destinatário habilitado. [Execução final](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46421568647) · [Manifestos, testes, conversas e métricas](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46421568647/artifacts/15380207546)

As imagens qualificadas foram gravadas no registro com os digests da API 5c327a826c9b97cba2bb5fee0197ec9a0384c5606fd058c0576acba60b744107 e da ponte f0353aa6d51bf6613530b7ff1b5ad54aa54ccfbad031eaf0ef4a228c8c22ce91. A produção segue nas imagens verificadas no diagnóstico. O aceite de experiência, a capacidade a partir de 500 clientes simultâneos e a validação real de dispositivos continuam pendentes. O controle do navegador foi interrompido após as três consultas com a Astra.

Os três casos que falharam na execução anterior também foram revalidados no ambiente local. O reteste mais longo usou a renovação normal do canal pelo dispositivo simulado. PostgreSQL e Redis do laboratório foram encerrados e os relatórios foram preservados.

### Correção da renovação na carga de 500 clientes

A reprodução em PostgreSQL falhou com HTTP 409 na renovação da posse do canal. Na rodada anterior de 200 clientes, treze conexões chegaram a esperar por bloqueios. As transações do mesmo canal agora aguardam sua vez antes de ocupar uma conexão. O limite global deixa espaço para renovar a posse quando o pool tem mais de uma conexão. As verificações de posse e os bloqueios do banco continuam válidos entre processos.

| Clientes | Conversas concluídas | Pedidos conferidos | Renovação p95 | Primeira resposta p95 | Conversa p95 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 200 | 200 | 66 | 362 ms | 21,49 s | 91,36 s |
| 500 | 500 | 168 | 336 ms | 53,78 s | 228,98 s |

Com 500 clientes em dois canais, o ensaio registrou cinco conexões e uma espera por bloqueio nos picos amostrados, sem erros de processamento. Os resultados incluem recibos de envio simulados e conferência independente de pedidos e reservas no banco descartável. O ensaio com duas filas por canal terminou a carga mais cedo e aumentou a espera pela primeira resposta. Mantive uma fila por canal, com o menor p95 de primeira resposta entre as duas correções. A qualificação das imagens passou a exigir também as rodadas de 200 e 500 clientes.

No WhatsApp Web, a Astra respondeu a uma consulta nova de preço e horário com o preço de R$ 10,00 e o local fictício de retirada. A resposta deixou o horário em aberto. Em outro teste, a Astra apresentou o resumo de uma unidade com pagamento em dinheiro e utilizou as opções de confirmação e cancelamento por texto. Após receber “NÃO”, confirmou o cancelamento e informou que nenhum pedido havia sido registrado. O teste atingiu a versão publicada. O cliente Web não anexou os arquivos sintéticos, e os botões nativos da revisão candidata seguem sem verificação no WhatsApp.

O Railway recusou criar o serviço de teste pelo limite do plano. A prévia da loja usa um banco local e catálogo fictício. A API de produção possui uma publicação fiscal pendente no mesmo serviço, verificada no Railway. A revisão de Delivery permanece no PR 415 durante a homologação.
