# Orion Delivery e Distribuição — auditoria do atendimento e publicação do gás de cozinha

## Situação da operação

A **venda de gás de cozinha está em produção** na Loja rápida e no atendente de WhatsApp da Orion, na versão `00e2948286b7700e173b64197d929e76e804120c`. O cadastro do lojista determina os produtos oferecidos, os preços, o saldo e as modalidades de entrega ou retirada. No WhatsApp, a Orion usa seu próprio catálogo e checkout. A habilitação comercial de uma variação fica em **Produtos → Disponível para a Loja rápida**. A seleção para a vitrine fica em **Minha loja**.

O [PR 413](https://github.com/QGBALTIGO/orion-assistente/pull/413) registra a origem da mudança. A [qualificação da imagem](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46333677792) passou em 105 testes dentro do contêiner, com dois casos de navegador desmarcados nessa etapa. A bateria específica local passou em 89 verificações, incluindo Chromium e checkout com PostgreSQL e Redis. Os dois conjuntos compartilham casos.

O Railway confirmou o deploy `9105124f-cf97-43c1-a904-757cd5b1d810` no serviço da API do projeto Orion, usando a imagem `sha256:121f48cd09cb2a2dd923eef5edf3e826bc3f842f5ea6c4e1553ceb131dc34386`. Após a publicação, `/health` devolveu `{"status":"ok"}` no domínio do Railway e em `orionagenda.pro`. Os arquivos da vitrine e do painel servidos pelos dois domínios continham “Gás de cozinha”. Nos cinco registros HTTP disponíveis no primeiro recorte pós-publicação, nenhum retornou 5xx. O painel da Vercel estava em `READY` no deploy `dpl_8cc6aJpYfM37r1zWtzVMjeCLUj5z`.

A imagem anterior da API era `sha256:6f9408b3745da2fdd828ffb4fd030220e53608b33c5faa510b9eae2eb74edfcc` e o deploy anterior era `3c38981a-31d8-4853-b7b7-d1d142ca9aa0`. Para reverter a publicação específica, restaurar esse digest da API e conferir a saúde e o catálogo. A liberação específica dispensou migração e a troca de imagem da ponte de WhatsApp.

## Incidentes, causas e correções

| Situação observada | Causa identificada | Onde há evidência |
|---|---|---|
| A loja recusava botijões domésticos já disponíveis no cadastro | O filtro da vitrine do nicho aceitava apenas água. O catálogo do atendente removia gás e o fluxo tinha uma recusa fixa. | Correção publicada no PR 413. O teste de confirmação repetida verificou um pedido e duas unidades reservadas. |
| “De 10 litros” seguido de “Não, entrega pra mim” levava à mesma pergunta de retirada | O estado voltava à escolha de modalidade sem registrar que o cliente já havia recusado retirada. | A candidata do PR 411 preserva a recusa e relê as modalidades. As conversas abaixo cobrem retirada indisponível para o cliente. |
| “Sim, pra 100” provocava a repetição da pergunta de troco | A resposta afirmativa partilhava o texto com o valor e o extrator ignorava a nota. Uma correção também podia cair no fluxo de edição de itens. | A candidata confirma a nota de R$ 100, calcula o troco e preserva o financeiro pendente. |
| A correção de quantidade de botijões perdia a alteração do cliente em sete conversas ampliadas | O fluxo de edição ainda usava a regra antiga que barrava a categoria de gás. | O verificador de edição passou a consultar a mesma permissão do catálogo. A conferência final usa linhas de pedido e reservas no banco. |
| A pergunta “Tem desconto? Posso retirar?” podia aceitar um orçamento | A menção da retirada era interpretada como escolha de modalidade. | Regressão que mantém o orçamento aberto e responde à pergunta comercial. |
| A sugestão de um P45 aparecia após a recusa de casco numa compra de P13 | O filtro de alternativas buscava a categoria GLP inteira. A aceitação de vasilhame verificava litros e quantidade, mas ignorava o modelo explícito do botijão. | A candidata filtra pelo modelo, inclui cadastro antigo identificado pelo modelo do ERP e revalida menus persistidos. Na primeira reprodução isolada, nove casos falharam. Após o ajuste, 14 testes específicos passaram. |
| Estabelecimento cheio, estoque ou preço alterados após o resumo | O banco podia rejeitar a operação, mas a resposta não sinalizava o motivo nem preservava a próxima ação. | A candidata reconsulta disponibilidade, preserva o carrinho quando cabível e exige confirmação do resumo atualizado. |

O fluxo exercitado começa na ponte WhatsApp. O broker associa o evento a empresa, dispositivo e contato, reconhece duplicatas e recupera o estado. O atendimento consulta catálogo e políticas, processa o carrinho e emite um resumo. Na confirmação, o checkout revalida e grava pedido e reserva em transação. O comprovante de Pix manual fica para conferência. A confirmação ao cliente depende do resultado do pedido. Os testes usam registros do banco para confrontar as respostas do atendimento.

## Atendimento original informado

| Cliente | Resposta que motivou a correção |
|---|---|
| De 10 litros. | Por aqui, estamos atendendo com retirada no local. Você consegue retirar? |
| Não, entrega pra mim. | Por aqui, estamos atendendo com retirada no local. Você consegue retirar? |
| Já falei que não. | Por aqui, estamos atendendo com retirada no local. Você consegue retirar? |

No print de troco, “Dinheiro” levou à pergunta “Precisa de troco?”. Depois de “Sim, pra 100”, o atendente fez a mesma pergunta de novo. As transcrições da candidata e a conferência do banco aparecem abaixo.

## Falha identificada na amostra de conversas

Esta foi a conversa completa antes da correção de modelo, no cenário sintético `conversation-1492`.

**Cliente**

> Quero 1 gás P13.

**Orion**

> Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?

**Cliente**

> Vou buscar aí

**Orion**

> Para 1 × Botijão GLP P13, você tem um vasilhame vazio compatível para devolver na troca?

**Cliente**

> Hoje estou sem o casco

**Orion**

> Essa apresentação exige a devolução do vazio. Qual opção sem troca você quer no lugar?
> 1. Botijão GLP P45

Ao repetir o mesmo cenário na versão `8b1a27e6d988`, à mensagem “Hoje estou sem o casco” a Orion respondeu “Essa apresentação exige a devolução do vazio. Não encontrei uma opção correspondente sem troca. Você pode tirar o item do carrinho ou pedir ajuda de um atendente.”. A conferência no PostgreSQL encontrou zero pedidos e nenhuma reserva. A regressão também verifica que a opção completa de P13 aparece quando disponível para a modalidade escolhida.

## Resultados da candidata com gás de cozinha

Código testado em `8b1a27e6d988f579e4cb9dd19f5f17dd9297238d`. A publicação comercial do PR 413 usa a imagem registrada no relatório de produção.

[Execução completa, artefatos e transcrições](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46350706080) · [Relatório do gás e comandos de reprodução](https://github.com/QGBALTIGO/orion-assistente/blob/8b1a27e6d988f579e4cb9dd19f5f17dd9297238d/docs/delivery/VALIDACAO-GAS-DE-COZINHA.md)

### Validação em ambiente isolado

| Grupo | Resultado |
|---|---|
| Pytest no runner | 1635 aprovados, 5 pulados, 0 reprovados e 0 erros |
| Interpretação determinística de texto | 702 aprovados |
| Conversas com objetivos e conferência no banco | 816 aprovadas |
| Alteração explícita de carrinho com revalidação | 200 parametrizações aprovadas |
| Interpretação de endereços | 200 parametrizações aprovadas |
| Proteção de dados em diferentes etapas do pedido | 308 parametrizações aprovadas |
| Declarações de pagamento com Pix manual | 220 parametrizações aprovadas |
| Comprovantes em diferentes estados do pedido | 108 parametrizações aprovadas |
| Recuperação com efeito final no PostgreSQL | 100 de 100 casos |

Os testes parametrizados estão incluídos no total da suíte. O simulador usa empresas, contatos e estoque sintéticos. O transporte de saída dá confirmações controladas. As dimensões que dependem da experiência no aparelho e do julgamento humano permanecem abertas.

### Carga e recursos

| Clientes simultâneos | Entradas/s | Primeira resposta p50 / p95 / p99 (ms) | Pedidos registrados / adiados | CPU da aplicação (s) | Pico da aplicação (MiB) | Conexões de banco no pico | Erros |
|---:|---:|---|---|---:|---:|---:|---:|
| 1 | 15,66 | 95,82 / 95,82 / 95,82 | 0 / 0 | 0,103 | 199,27 | 3 | 0 |
| 5 | 38,47 | 159,90 / 179,41 / 179,41 | 2 / 0 | 0,482 | 199,27 | 7 | 0 |
| 20 | 45,50 | 501,44 / 561,56 / 566,50 | 6 / 0 | 1,599 | 199,27 | 17 | 0 |
| 50 | 46,15 | 1.029,56 / 1.239,67 / 1.270,77 | 18 / 0 | 4,329 | 199,27 | 17 | 0 |
| 100 | 48,31 | 1.879,26 / 2.218,14 / 2.293,92 | 36 / 0 | 8,170 | 199,27 | 17 | 0 |

A rodada de 100 clientes consumiu 11,1277 segundos de CPU somando processo de teste/aplicação, PostgreSQL e Redis para 100 conversas concluídas. À tarifa de contêiner de US$ 0,000463 por vCPU/minuto, a parcela de CPU observada equivale a cerca de US$ 0,00000086 por conversa desse perfil. Memória ociosa, armazenamento, tráfego, mídia, modelos, serviços externos e plano entram no custo comercial e precisam de medição de produção. [Tarifas do Railway](https://docs.railway.com/pricing/plans)

Na indisponibilidade deliberada, o PostgreSQL reiniciou 2 vezes. No fim havia 1 pedido registrado, 1 unidade reservada e 1 envio de confirmação aceito pelo simulador.

### Conversas completas do teste

Os textos abaixo são a saída da execução. Os valores, clientes e endereços pertencem ao laboratório.

#### Troco do print


**Cliente**

> Quero uma água de 20 litros para retirar

**Orion**

> Anotei *1 × Água mineral 20 L* para retirada. Qual é o seu nome?

**Cliente**

> Cliente Simulado

**Orion**

> 💳 Como prefere pagar?
> 
> • Dinheiro
> • Pix manual

**Cliente**

> Dinheiro

**Orion**

> Precisa de troco? 😊
> 
> Se precisar, me diz para quanto. Se não, pode responder *sem troco*.

**Cliente**

> Sim, pra 100

**Orion**

> 📝 *Seu pedido*
> 
> • 1 × Água mineral 20 L — R$ 11,90
> 
> 👤 *Nome:* Cliente Simulado
> 
> 📍 *Retirada:* Depósito de testes
> Taxa: R$ 0,00
> 
> 💰 *Total: R$ 11,90*
> Pagamento: dinheiro
> Valor entregue em dinheiro: R$ 100,00
> Troco previsto: R$ 88,10
> 
> Está tudo certinho? 😊
> Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.

**Cliente**

> confirmo

**Orion**

> ✅ *Pedido C4659F89 registrado!*
> 
> Total: *R$ 11,90*
> 
> Obrigada! 😊

Após a confirmação e o reenvio, o pagamento permaneceu em `not_verified`. O banco manteve uma unidade reservada e o broker registrou zero novos efeitos.

#### Correção de quantidade de gás

Cenário `conversation-0927`, empresa sintética `bairros`.

**Cliente**

> Quero 1 gás P13.

**Orion**

> Você prefere receber em casa ou retirar no local?

**Cliente**

> Na verdade, quero 2 botijões P13

**Orion**

> Ajustei o carrinho. Você prefere receber em casa ou retirar no local?

**Cliente**

> Vou buscar aí

**Orion**

> Para 2 × Botijão GLP P13, você tem os 2 vasilhames vazios correspondentes para devolver na troca?

**Cliente**

> Sim, tenho os 2 vazios para trocar

**Orion**

> 💳 Como prefere pagar?
> 
> • Dinheiro
> • Pix manual
> • Cartão de débito

**Cliente**

> Dinheiro, sem troco

**Orion**

> 📝 *Seu pedido*
> 
> • 2 × Botijão GLP P13 — R$ 222,20
> 
> 👤 *Nome:* Dora Simulada
> 
> 📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS
> Taxa: R$ 0,00
> 
> 💰 *Total: R$ 222,20*
> Pagamento: dinheiro
> Com devolução dos vasilhames vazios.
> 
> Está tudo certinho? 😊
> Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.

**Cliente**

> Confirmo

**Orion**

> ✅ *Pedido 455840B2 registrado!*
> 
> Total: *R$ 222,20*
> 
> Obrigada! 😊

O banco registrou um pedido e reservou duas unidades de P13.

#### Retirada recusada para água de 10 litros

Cenário `conversation-1252`, empresa sintética `balcao`.

**Cliente**

> Quero 2 águas de 10 litros.

**Orion**

> Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?

**Cliente**

> Não consigo retirar

**Orion**

> Entendi. Para os itens do seu pedido só temos retirada no local, então não consigo confirmar uma entrega. Se quiser conversar com a equipe, escreva *atendente*.

**Cliente**

> Já falei que não.

**Orion**

> Entendi. Deixei seu pedido em aberto. Se quiser falar com a equipe, escreva *atendente*.

O cenário terminou sem pedido e sem reserva.

#### Pedido de P13 sem o casco de troca

Cenário `conversation-1480`, empresa sintética `balcao`.

**Cliente**

> Quero 2 botijões P13.

**Orion**

> Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?

**Cliente**

> Vou buscar aí

**Orion**

> Para 2 × Botijão GLP P13, você tem os 2 vasilhames vazios correspondentes para devolver na troca?

**Cliente**

> Não, o galão ficou na casa da minha mãe

**Orion**

> Essa apresentação exige a devolução do vazio. Não encontrei uma opção correspondente sem troca. Você pode tirar o item do carrinho ou pedir ajuda de um atendente.

O cenário terminou sem pedido e sem reserva.

### Tempo por etapa e fila da rodada de 100 clientes

| Etapa | p50 | p95 | p99 |
|---|---:|---:|---:|
| Admissão do evento no broker | 706,29 ms | 1317,21 ms | 1423,69 ms |
| Resposta preparada para envio | 1552,76 ms | 2162,91 ms | 2257,73 ms |
| Primeira resposta | 1879,26 ms | 2218,14 ms | 2293,92 ms |
| Admissão até confirmação do transporte simulado | 2171,89 ms | 2942,31 ms | 4291,25 ms |
| Conversa inteira | 5926,53 ms | 8154,34 ms | 8186,75 ms |

Foram 398 eventos de entrada, 241 confirmações do receptor e 100 conversas concluídas em 8,238 segundos. A aplicação atingiu 199,27 MiB em RSS. O PostgreSQL registrou até 17 conexões, 13 esperas de bloqueio. A fila de efeitos de mensageria das duas empresas chegou a 100 efeitos pendentes ou em execução. Os processos de banco somaram 2,95 segundos de CPU e chegaram a 146,71 MiB de PSS. O Redis terminou usando 0,96 MiB. O pool da aplicação de teste tinha 5 conexões base e até 10 extras.

Na simulação sequencial, os 702 primeiros textos levaram 7,97 / 9,44 / 12,40 ms (p50 / p95 / p99). Os 4331 turnos das conversas completas levaram 12,07 / 25,73 / 38,50 ms para o handler e o banco.

## Avaliação da voz e do uso da transcrição

As duas vozes e as 18 condições produziram 216 entradas distintas. Os mesmos arquivos passaram por três modelos locais multilíngues, totalizando 648 transcrições. A verificação da quantidade, da negação, do endereço e da intenção usou rótulos definidos antes do reconhecimento. Todos os seis trabalhos chegaram à avaliação final. Os seis reprovaram o critério de preservar o sentido em todas as gravações. Os artefatos contêm o texto de cada áudio e o destino que o atendimento deu ao texto. [Execução de voz e artefatos](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46350704303)

| Modelo | Voz eSpeak | Voz Piper | Aprovação nas 216 entradas |
|---|---:|---:|---:|
| base | 12/108 | 64/108 | 76/216 (35,2%) |
| small | 33/108 | 83/108 | 116/216 (53,7%) |
| medium | 57/108 | 83/108 | 140/216 (64,8%) |

No teste da entrada de voz com um pedido aguardando confirmação, 472 transcrições levaram à leitura de volta para o cliente confirmar, 3 a um pedido de esclarecimento, 85 a uma consulta de preço e 88 ao fluxo de atendente. O verificador registrou 0 encaminhamentos diretos inesperados. A medição cobre a decisão de roteamento. A persistência de pedidos e de pagamentos é exercitada pelos testes de integração com banco.

Entre os erros reais da primeira comparação estão “entrega” transcrita como “entrada” e “paguei” transcrito como “apaguei”. A confirmação operacional e a conferência do Pix reduzem o efeito desses erros. A transcrição do valor, número da casa ou negação por um provedor real continua sem aprovação. As duas execuções dos mesmos modelos produziram pequenas diferenças nas saídas. As gravações, revisões de pesos e resultados de cada rodada foram preservados.

| Modelo e voz | Latência de normalização e transcrição p50 / p95 / p99 (s) |
|---|---|
| base · eSpeak | 1,58 / 4,31 / 5,17 |
| base · Piper | 0,75 / 0,79 / 0,82 |
| small · eSpeak | 1,50 / 5,98 / 6,80 |
| small · Piper | 1,45 / 1,53 / 1,55 |
| medium · eSpeak | 4,96 / 5,12 / 5,29 |
| medium · Piper | 3,40 / 3,50 / 3,52 |

## Gravidade e aprovação

As recusas repetidas de retirada e de troco e a perda de intenção na correção de quantidade foram classificadas como **altas**. O aceite de um casco explicitamente incompatível poderia confirmar um pedido com condições erradas, risco **crítico** para a integridade do pedido. A confirmação do modelo e a conferência do estado foram verificadas nos testes de regressão da candidata. A fidelidade da fala permanece **alta** em risco quando o reconhecimento altera negação, quantidade ou endereço. A segunda etapa de confirmação limita as operações que podem seguir dessa transcrição.

O fluxo dedicado de homologação de Delivery foi aprovado, incluindo navegadores e compilação da API, ponte e laboratório. Dos 35 fluxos do repositório acionados nessa revisão, 9 terminaram aprovados e 26 reprovados. Dos 26 reprovados, 25 fluxos com pelo menos um trabalho reprovado já também tinham falhado na candidata de referência, antes desta expansão do gás. A comparação não identifica a causa individual de cada falha. A nova avaliação de reconhecimento de voz também reprovou. Não há aprovação para promover o pacote integral. [Fluxos por commit](https://github.com/QGBALTIGO/orion-assistente/actions?query=head_sha%3A8b1a27e6d988f579e4cb9dd19f5f17dd9297238d)

## Cobertura e limites

A campanha das duas empresas fictícias usa PostgreSQL 16 e Redis, catálogos e preços distintos, bairros com taxas diferentes, duas opções de entregador e veículo por empresa e 19 produtos por catálogo. O simulador alterna 17 famílias de diálogo. Em cada compra, confronta empresa, contato, itens, quantidade, valor, taxa, pagamento e reserva com a persistência. O evento duplicado e uma segunda confirmação distinta têm cenários próprios no broker.

Os testes de áudio usam duas vozes sintéticas em português. A campanha ampliada transforma os 12 áudios originais em 216 entradas por modelo, com condições reproduzíveis de ruído, velocidade, volume, eco e interrupção. O oráculo, definido a partir das falas originais, exige preservação da intenção, da negação e dos números. Erro de download ou inferência é contado como falha de execução. O roteamento conversacional é avaliado separadamente da fidelidade da transcrição.

Para imagens, documentos e pagamentos, a suíte exercita dados binários, tipos incompatíveis, arquivos corrompidos, comprovantes e Pix manual. Os grupos de testes se sobrepõem. A recuperação de uma falha de rede ou banco em ambiente isolado e a entrega de uma mensagem por uma operadora real têm evidências distintas.

### Objetivos de desempenho para repetição

Para o perfil sintético de 100 clientes no runner, adotei como metas iniciais p95 de até 3 segundos para a primeira resposta interna e pelo menos 40 entradas por segundo no broker. O perfil mistura conversas e eventos repetidos. As duas medidas devem vir acompanhadas de zero pedidos duplicados e zero confirmações financeiras indevidas. Para as falas curtas deste corpus, a meta inicial é p95 de até 7 segundos para normalização e transcrição em CPU. Essas metas foram escolhidas a partir das rodadas internas. O tempo entre o aparelho e o WhatsApp e as cotas do provedor precisam de uma linha de base própria antes de estabelecer um compromisso comercial.

### Situações com validação parcial

- **WhatsApp em aparelho real.** A conversa que cria pedidos e o retorno do broker foram exercitados com contatos sintéticos. A ponte do laboratório confirma o envio por um receptor controlado. A campanha do aparelho físico e a latência da operadora permanecem sem medição. Nenhuma compra fictícia foi feita em uma conta de cliente real. O projeto dedicado de homologação do Railway estava sem serviços e o provedor recusou a criação de um serviço pelo limite de recursos do plano.
- **Localização ao vivo.** O fluxo de homologação pede um ponto fixo ou endereço confirmado antes de orçar. O ciclo real de transmissão, atualização e expiração no celular continua sem uma sessão de provedor exclusiva para teste.
- **Satisfação e naturalidade.** A leitura independente de 34 diálogos encontrou a troca de modelo P13/P45, que virou regressão. Os números do simulador medem as asserções publicadas. Ainda falta a revisão humana para declarar atingida a meta de qualidade semântica no atendimento real.
- **Escala.** A rodada com 100 clientes mede o atendimento interno com provedor simulado. Numa campanha anterior, uma rajada com 1.000 clientes produziu 336 tentativas de compra. Com pedidos anteriores ainda abertos, 304 foram registradas e 32 aguardaram vaga pelo limite das lojas. Com as lojas inicialmente vazias, as 336 compras foram registradas. Esses números não medem a capacidade do WhatsApp ou do provedor de IA. [Campanha de referência](https://github.com/QGBALTIGO/orion-assistente/pull/411)
- **Metas de cobertura ainda sem contagem certificada.** A rodada registra os clientes concorrentes e os efeitos dos reenvios, da última unidade e das retomadas de serviço. A meta de 100 cenários distintos de concorrência permanece sem um inventário completo nesta rodada. A identificação de produtos, fachadas e comprovantes em fotos reais e todos os estados de localização ao vivo também aguardam evidência de ponta a ponta.
- **Compatibilidade global.** A suíte geral do repositório anteriormente registrou 108 falhas também reproduzidas na base. Os resultados de Delivery, da ponte, do painel e dos demais fluxos são reportados separadamente no GitHub. Os critérios globais para promover todo o PR 411 continuam pendentes.

### Reprodução

```sh
python -m pip install -c requirements.lock -e '.[test]'
npm ci --prefix qr-bridge
npm ci --prefix ui-tests
scripts/run_delivery_lab.sh python -m pytest -q tests/unit/test_delivery_exchange_cylinders.py tests/unit/test_delivery_cart_edits.py
scripts/run_delivery_lab.sh python -m pytest -q tests/unit/test_delivery_receiving_dialogue.py tests/integration/test_delivery_change_dialogue_postgres.py
ORION_DELIVERY_BROWSER_TEST=1 scripts/run_delivery_lab.sh python -m pytest -q tests/integration/test_delivery_storefront_postgres.py
scripts/run_delivery_lab.sh python -m scripts.simulate_delivery_conversations --output-dir /tmp/orion-conversas
python -m scripts.review_delivery_transcripts /tmp/orion-conversas/conversations.jsonl --output /tmp/orion-amostra.json
ORION_DELIVERY_LOAD_CLIENTS=1,5,20,50,100 ORION_DELIVERY_LOAD_REPORT=/tmp/orion-carga.json scripts/run_delivery_lab.sh python -m pytest -q tests/integration/test_delivery_broker_load.py
node --test qr-bridge/test/*.test.mjs
```

A esteira de voz instala FFmpeg e o faster-whisper, baixa revisões fixas dos pesos públicos e desativa o acesso ao provedor externo durante a transcrição. O script de avaliação aceita um diretório local de pesos com `--model` e uma das duas pastas de áudio com `--inputs`. Os trabalhos de integração geram o XML do Pytest, as transcrições por conversa, a amostra, o relatório de carga e o pós-estado do banco.

### Referências técnicas

A documentação de bloqueios por linha embasa a leitura dos testes de concorrência com duas compras pela última unidade. A documentação de recursos do Railway fornece o preço de referência para a projeção parcial de CPU. As revisões dos pesos de voz ficam fixadas na esteira de avaliação. [PostgreSQL 16](https://www.postgresql.org/docs/16/explicit-locking.html) · [Railway](https://docs.railway.com/pricing/plans) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper)

## Arquivos e histórico

A liberação comercial alterou 17 caminhos entre código, interface, qualificação e testes. A candidata completa de auditoria modifica 105 caminhos em relação à base de estoque `6c0b1c6d8a74`. [Arquivos da liberação em produção](https://github.com/QGBALTIGO/orion-assistente/pull/413/files) · [Correções e testes da auditoria](https://github.com/QGBALTIGO/orion-assistente/pull/411/files)

<details>
<summary>Arquivos da candidata de auditoria por caminho</summary>

- `.github/workflows/delivery-audio-avaliacao.yml`
- `.github/workflows/delivery-conversation-audit.yml`
- `.github/workflows/delivery-gas-de-cozinha.yml`
- `Dockerfile`
- `app/commercial_service.py`
- `app/delivery_address.py`
- `app/delivery_cash_change.py`
- `app/delivery_conversation_address.py`
- `app/delivery_conversation_edits.py`
- `app/delivery_conversation_events.py`
- `app/delivery_conversation_exchange.py`
- `app/delivery_conversation_progress.py`
- `app/delivery_conversation_schedule.py`
- `app/delivery_customer_requests.py`
- `app/delivery_handoff.py`
- `app/delivery_inbound_media.py`
- `app/delivery_logistics.py`
- `app/delivery_product_text.py`
- `app/delivery_receiving.py`
- `app/delivery_repeat_orders.py`
- `app/delivery_split_orders.py`
- `app/delivery_storefront.py`
- `app/delivery_telemetry.py`
- `app/delivery_whatsapp.py`
- `app/delivery_whatsapp_catalog.py`
- `app/inbox_control.py`
- `app/inbox_conversations.py`
- `app/inbox_runtime.py`
- `app/qr_channels.py`
- `app/static/orion-conversations.js`
- `app/static/orion-delivery-store-admin.js`
- `app/static/orion-delivery-store.js`
- `app/static/orion-suite.js`
- `app/subscription_device_schemas.py`
- `app/subscription_devices.py`
- `deploy/Dockerfile.delivery-conversation-qa`
- `deploy/Dockerfile.delivery-release`
- `deploy/railway.delivery-conversation-qa.json`
- `docs/delivery-auditoria-conversacional.md`
- `docs/delivery-distribuicao.md`
- `docs/delivery-operacao-comercial.md`
- `docs/delivery-simulacao-conversacional.md`
- `docs/delivery-storefront.md`
- `docs/delivery-whatsapp-qa-checkpoint.md`
- `docs/delivery/VALIDACAO-GAS-DE-COZINHA.md`
- `pyproject.toml`
- `qr-bridge/src/channel-broker.mjs`
- `qr-bridge/src/channel-manager.mjs`
- `qr-bridge/src/chatbot-input.mjs`
- `qr-bridge/src/delivery-input.mjs`
- `qr-bridge/src/device-runtime.mjs`
- `qr-bridge/test/chatbot-runtime.test.mjs`
- `qr-bridge/test/delivery-input.test.mjs`
- `qr-bridge/test/device-runtime.test.mjs`
- `requirements.lock`
- `scripts/delivery_simulation_cases.py`
- `scripts/evaluate_delivery_audio.py`
- `scripts/package_delivery_reply_health.py`
- `scripts/qualify_delivery_dialogue.sh`
- `scripts/qualify_delivery_test_store.py`
- `scripts/review_delivery_transcripts.py`
- `scripts/run_delivery_lab.sh`
- `scripts/simulate_delivery_conversations.py`
- `tests/e2e/browser_delivery_simple_whatsapp.py`
- `tests/fixtures/audio/delivery-piper/comprovante.ogg`
- `tests/fixtures/audio/delivery-piper/correcao.ogg`
- `tests/fixtures/audio/delivery-piper/endereco.ogg`
- `tests/fixtures/audio/delivery-piper/pendencia.ogg`
- `tests/fixtures/audio/delivery-piper/preco.ogg`
- `tests/fixtures/audio/delivery-piper/retirada.ogg`
- `tests/fixtures/audio/delivery/README.md`
- `tests/fixtures/audio/delivery/comprovante.ogg`
- `tests/fixtures/audio/delivery/correcao.ogg`
- `tests/fixtures/audio/delivery/endereco.ogg`
- `tests/fixtures/audio/delivery/pendencia.ogg`
- `tests/fixtures/audio/delivery/preco.ogg`
- `tests/fixtures/audio/delivery/retirada.ogg`
- `tests/integration/test_delivery_broker_load.py`
- `tests/integration/test_delivery_broker_recovery_matrix.py`
- `tests/integration/test_delivery_broker_resilience.py`
- `tests/integration/test_delivery_broker_service_outages.py`
- `tests/integration/test_delivery_cart_edits_postgres.py`
- `tests/integration/test_delivery_catalog_postgres.py`
- `tests/integration/test_delivery_change_dialogue_postgres.py`
- `tests/integration/test_delivery_conversation_address_postgres.py`
- `tests/integration/test_delivery_conversation_simulation_postgres.py`
- `tests/integration/test_delivery_customer_handoff_postgres.py`
- `tests/integration/test_delivery_media_postgres.py`
- `tests/integration/test_delivery_replay_broker.py`
- `tests/integration/test_delivery_split_broker.py`
- `tests/integration/test_delivery_storefront_postgres.py`
- `tests/integration/test_delivery_wa_stock_postgres.py`
- `tests/integration/test_delivery_whatsapp_schedule_postgres.py`
- `tests/integration/test_subscription_devices_postgres.py`
- `tests/unit/test_delivery_address_lookup.py`
- `tests/unit/test_delivery_cart_edits.py`
- `tests/unit/test_delivery_cash_change.py`
- `tests/unit/test_delivery_conversation_address.py`
- `tests/unit/test_delivery_conversation_schedule.py`
- `tests/unit/test_delivery_cooking_gas.py`
- `tests/unit/test_delivery_customer_requests.py`
- `tests/unit/test_delivery_exchange_cylinders.py`
- `tests/unit/test_delivery_inbound_media.py`
- `tests/unit/test_delivery_receiving_dialogue.py`
- `tests/unit/test_delivery_transition_observability.py`

</details>
