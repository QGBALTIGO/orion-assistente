# Revisão de publicação do atendimento de Delivery

O [PR 414](https://github.com/QGBALTIGO/orion-assistente/pull/414) reúne a versão comercial do gás de cozinha, a homologação do PR 411 e as correções da revisão de 30/11/2026. O [relatório anterior](RELATORIO-IA-DISTRIBUICAO-20261129.md) preserva as transcrições de troco, retirada e vasilhame, bem como o custo parcial de CPU, o conjunto de áudio e a auditoria do estoque.

## Produção verificada em 30/11/2026

A API e a ponte do WhatsApp usam as imagens qualificadas a partir do commit `69e6c3952570a7a2773cc652c00a5475aa7d941e`. O painel da Vercel também foi publicado. A venda de gás de cozinha segue disponível conforme catálogo, estoque, modalidade e regras da loja. O lojista habilita os produtos em **Produtos → Disponível para a Loja rápida** e seleciona a vitrine em **Minha loja**.

| Serviço | Deployment em produção | Verificação |
|---|---|---|
| API · Railway | `3d34e02d-525a-4808-89dd-cece3787403d` | `SUCCESS` às 10:15:54 UTC. Três processos concluíram a inicialização. O verificador encontrou o esquema do banco na revisão esperada. |
| Ponte WhatsApp · Railway | `44f5449b-4e78-413e-a2dc-920dc1f10ff0` | `SUCCESS` às 10:19:13 UTC. O runtime registrou “dispositivo conectado” às 10:19:40 UTC. |
| Painel · Vercel | `dpl_GDTttwkK8eVbCYvDZkKTQYXefNdt` | `READY`. O painel e o rastreio abriram em Chromium. Na bateria de publicação, 25/27 expectativas HTTP passaram. As duas divergências foram `HEAD` no painel e no rastreio, que retornam 405 também na origem. Os dois caminhos respondem por `GET`. |

As nove verificações públicas de `GET /health`, `GET /painel` e `GET /panel-assets/orion-delivery-orders.js` retornaram HTTP 200 no domínio principal, no alias público da Vercel e na origem do Railway. O arquivo do painel teve o mesmo SHA-256 nos três destinos, `bde485e68b8323fe8c9bf1345dd4a676ae7902ea7cde7d837467a459760be611`, e contém o indicador de revisão de mensagem atrasada. Depois da troca da ponte, a saúde foi verificada novamente no domínio principal e na origem. O recorte HTTP da API no Railway teve dez registros entre 10:17:49 e 10:20:50 UTC, sem 5xx. [Painel da Orion](https://orionagenda.pro/painel)

Na retomada, tanto a ponte anterior quanto a atual registraram cinco conflitos HTTP 409 na adoção da sessão principal. Em ambas, o log seguinte registrou uma conexão de dispositivo. A versão atual levou dez segundos da última tentativa até esse registro. Depois da reconexão, `GET /health/central` no domínio da Orion e diretamente no Railway devolveu HTTP 200 com `status=ok`, `legacy_ready=true` e `session_preserved=true`. Essa rota consulta o estado protegido da ponte e confirmou que a sessão principal estava pronta e preservada. Não há recibo de uma conversa completa em um aparelho físico da distribuidora.

### Evidência da imagem publicada

| Grupo | Resultado |
|---|---|
| Imagem final da API, PostgreSQL 16 e Redis | 1.410 testes aprovados, zero falhas, zero pulados |
| Imagem final da ponte | 198 testes aprovados, zero falhas, zero pulados |
| Interface do atendente | Job aprovado em Chromium e WebKit |
| Interpretação textual | 702/702 casos do corpus |
| Conversas completas | 816/816, com 4.331 turnos em duas empresas fictícias |
| Recuperação de falhas | 100/100, vinte pedidos esperados conferidos no banco |
| Mensagens atrasadas após a confirmação | 37 testes do lote específico, incluindo retransmissão, reserva, endereço, opt-out e controle humano |

O CI comparou a imagem local testada à imagem baixada novamente do registro por digest. O transporte de laboratório usa confirmação simulada. As contagens de grupos e campanhas se sobrepõem. [Qualificação das duas imagens](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46376697296) · [XML, TAP, transcrições, métricas e manifestos de arquivos](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46376697296/artifacts/15356692989)

### Concorrência no ambiente isolado da imagem final

| Clientes simultâneos | Entradas/s | Primeira resposta p50 / p95 / p99 (ms) | Conversa completa p50 / p95 / p99 (ms) | Pedidos gravados / tentativas | Erros |
|---:|---:|---|---|---:|---:|
| 20 | 67,40 | 339,26 / 379,70 / 389,89 | 855,77 / 1.100,41 / 1.102,25 | 6/6 | 0 |
| 50 | 69,52 | 777,08 / 867,61 / 933,29 | 2.169,73 / 2.877,45 / 2.888,49 | 18/18 | 0 |
| 100 | 73,31 | 1.260,39 / 1.484,75 / 1.527,30 | 3.970,59 / 5.383,14 / 5.401,02 | 36/36 | 0 |

As cinco rodadas (1, 5, 20, 50 e 100 clientes) concluíram 176 conversas, processaram 697 entradas e gravaram os 62 pedidos esperados. Foram reconhecidas 238 duplicatas e reconciliadas 17 confirmações perdidas. A rodada de 100 usou um executor com quatro CPUs. O processo da aplicação consumiu 5,327 segundos de CPU e chegou a 228,33 MiB de memória residente. A amostragem do PostgreSQL chegou a 17 conexões, com 13 aguardando bloqueio. O custo total por conversa em produção, a capacidade a partir de 200 clientes nesta imagem e a latência do operador de WhatsApp continuam sem medição.

### Decisões e limites da publicação

- O fluxo de troco aceita “Sim, pra 100”. Para um pedido de R$ 11,90 o valor devolvido é R$ 88,10. A recusa de retirada é lembrada e a modalidade disponível é reconsultada. As transcrições completas e o estado dos pedidos estão no [relatório de regressão](RELATORIO-IA-DISTRIBUICAO-20261129.md).
- A loja recebe para revisão a correção de endereço ou o cancelamento que chega fora de ordem depois da confirmação. O texto original fica cifrado e disponível por 30 dias para consulta autorizada. O caso reproduzido preservou o endereço confirmado, a taxa e a reserva, com um único aviso após retransmissão.
- A transcrição é optativa por dispositivo. Ações comerciais propostas por áudio exigem confirmação escrita. No melhor dos três modelos avaliados, 140/216 áudios sintéticos preservaram intenção, negação e números. O provedor comercial, fotos reais, localização ao vivo no aparelho e o índice de 95% de qualidade semântica no atendimento real seguem pendentes. A homologação dedicada do Railway estava sem recursos disponíveis.
- Dos 34 workflows da revisão no GitHub, nove passaram e 25 falharam. Os 33 disparados por pull request tiveram as mesmas conclusões da revisão de comparação `8b1a27e`. O job adicional da qualificação do Delivery passou. Nos workflows de financeiro e confiabilidade do WhatsApp, os mesmos oito e três testes, respectivamente, falharam nas duas revisões. A revisão do painel de barbearia também reproduziu, em ambas, a confirmação indevida ao editar o e-mail de um profissional sem convite.
- O Ruff e a compilação passaram nos 68 arquivos Python alterados. A sintaxe passou nos 13 JavaScripts revisados. O wheel foi construído e os 41 arquivos alterados nele foram confrontados. Na aplicação Python permanecem 27 diagnósticos de tipos herdados, contra 40 na comparação. Os scripts de avaliação e os testes acrescentaram 16 e 52 diagnósticos Python e dez diagnósticos em fixtures JavaScript. A aprovação do produto inteiro segue em aberto.
- O código está no [PR 414](https://github.com/QGBALTIGO/orion-assistente/pull/414). Os [arquivos modificados e diferenças por arquivo](https://github.com/QGBALTIGO/orion-assistente/pull/414/files) estão disponíveis no PR. Os manifestos no artefato identificam os 31 arquivos da API e os cinco da ponte examinados nas imagens finais. Os dois serviços publicados estão fixados por digest. O registro desta publicação é uma alteração documental posterior ao commit das imagens.

### Imagens e reversão

| Serviço | Imagem em execução (SHA-256) | Versão imediatamente anterior (SHA-256) |
|---|---|---|
| `ghcr.io/qgbaltigo/orion-assistente-api` | `d4f14e315c4a34a49816d36b448b12f5f328c62cf81c15aff2240f8adceb9800` | `121f48cd09cb2a2dd923eef5edf3e826bc3f842f5ea6c4e1553ceb131dc34386` |
| `ghcr.io/qgbaltigo/orion-assistente-qr-bridge` | `9ce3a2eb3b5d1f715400631210c971731a74861b2591a967c677291b26382592` | `4580a86c16bb345fa4a25c937d9e025ad4359b871a5b09b416dd6c7d539d7c10` |

Para reverter o conjunto, restaurar no Railway a ponte `22996fba-2746-46ab-b030-221b0f2cb4de` e depois a API `9105124f-cf97-43c1-a904-757cd5b1d810`, ou reaplicar as imagens anteriores por digest. Conferir inicialização, conexão de dispositivo, saúde e rotas públicas. Na Vercel, a fachada anterior é `dpl_8cc6aJpYfM37r1zWtzVMjeCLUj5z`. Esta publicação dispensou migração e alteração dos saldos de clientes.

## Falhas reproduzidas nesta revisão

| Entrada ou situação | Comportamento encontrado | Verificação da correção |
|---|---|---|
| “Quero um gelo de 13 kg” em loja com gelo de 5 kg e P13 | Gelo e botijão entravam juntos no carrinho. O peso era um sinônimo global de gás. | O pedido fica sem itens novos e a resposta informa a variação indisponível. |
| “Botijão vazio P13”, “P13 vazio”, “só o casco P13”, “só um regulador P13” | O nome do modelo podia fazer o atendente lançar uma recarga. | O intérprete distingue casco, acessório, combo e recarga. |
| “Quero um P13 mas não o P45”, duas opções unidas por “ou” | O carrinho podia registrar um item recusado ou ambas as alternativas. | A recusa elimina a opção correspondente. Uma escolha em aberto aguarda a decisão do cliente. |
| Segunda transcrição reconhecida como “sim” ou “não” depois de um áudio | Uma segunda interpretação pelo mesmo reconhecedor podia modificar o rascunho. | Uma ação proposta por áudio precisa de confirmação escrita. Uma pergunta de preço consulta o catálogo sem adicionar itens. |
| Transcrição de recusa de marketing com a Central ligada | A frase reconhecida alterava o registro de consentimento antes da confirmação do cliente. | O resultado do reconhecimento pertence ao evento de áudio original. O teste confere o registro antes e depois da confirmação escrita em PostgreSQL. |
| Inicialização com os módulos reais de produção | A importação de agendamento carregava a vitrine e fechava um ciclo no módulo de assinaturas. | O cálculo de horários carrega a dependência no momento de uso. A API inicia dentro da imagem que contém também os demais nichos. |
| Acesso ao painel pelo endereço alternativo da Vercel | O redirecionamento de /panel para /painel acabava em 404. O domínio principal da Orion funcionava. | As rotas da fachada agora alcançam painel, loja e rastreio com os controles de método e origem. |

## Áudio e conversa

As 648 transcrições de três modelos locais vêm de 216 gravações sintéticas por modelo. O melhor preservou intenção, negação e números em 140/216. A aplicação das transcrições no atendimento resultou em 472 pedidos de confirmação, 3 esclarecimentos, 88 encaminhamentos e 85 consultas de preço. As 944 respostas de “sim” ou “não” por voz às propostas pendentes preservaram essas propostas. O teste de integração usou Ogg/Opus, FFmpeg, PostgreSQL e uma resposta controlada da transcrição. A qualidade acústica do fornecedor comercial e a experiência no aparelho continuam sem medição nesta revisão.

A amostra de 34 conversas do ciclo anterior foi relida. Das 34, 18 terminaram em pedido e 16 terminaram sem pedido, de acordo com o consentimento nos casos examinados. Os quatro pedidos por Pix manual permaneceram pendentes. A amostra e as verificações determinísticas não estimam, por si sós, a satisfação dos clientes em produção.

## Reprodução

```sh
python -m pip install -c requirements.lock -e '.[test]'
npm ci --prefix qr-bridge
npm ci --prefix ui-tests
scripts/run_delivery_lab.sh python -m pytest -q tests/unit/test_delivery_cooking_gas.py tests/unit/test_delivery_cash_change.py tests/unit/test_delivery_receiving_dialogue.py tests/unit/test_delivery_voice_authority.py tests/integration/test_delivery_wa_stock_postgres.py tests/integration/test_delivery_media_postgres.py -k 'not offline'
scripts/run_delivery_lab.sh python -m scripts.simulate_delivery_conversations --output-dir /tmp/orion-simulacao
node --test qr-bridge/test/*.test.mjs ui-tests/delivery-catalog.test.mjs ui-tests/subscription-devices.test.mjs
python -m pytest -q tests/test_vercel_orion_routes.py
```

A esteira `.github/workflows/delivery-dialogue-release.yml` monta a API e a ponte sobre as imagens imutáveis em execução antes da revisão, preserva alterações de outros nichos e confronta os arquivos e os identificadores dos contêineres. Os testes da API usam banco e Redis do job. O teste da ponte usa um par simulado com a rede desligada. As tabelas de pedidos, estoque, consentimento e financeiro fazem parte dos testes de integração.
