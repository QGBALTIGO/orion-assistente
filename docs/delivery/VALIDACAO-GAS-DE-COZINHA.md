# Venda de gás de cozinha na Orion

Em 29 de novembro de 2026, o serviço de produção publicou a correção do catálogo de gás da Loja rápida e do atendimento pelo WhatsApp. A homologação geral do atendimento segue no PR 411. O PR 413 contém a alteração que chegou à produção.

## O que bloqueava a venda

A vitrine do nicho de gás e água aceitava somente a categoria de água. O catálogo do atendente barrava palavras como “botijão” e referências ao P13 antes de interpretar o pedido. O cliente podia encontrar uma recusa mesmo quando a distribuidora havia liberado o produto na Loja rápida.

A vitrine passou a exibir a categoria Gás de cozinha. O atendente usa o cadastro do produto, a descrição da variação e o modelo do ERP para interpretar o tamanho e a quantidade. O pedido depende do preço cadastrado, da disponibilidade e das modalidades oferecidas pela loja. A confirmação revalida os dados e reserva estoque. Água com gás e acessórios têm identificação própria. O fluxo de emergência continua atendendo mensagens de vazamento.

No painel, a opção **Produtos → Disponível para a Loja rápida** permite oferecer a variação pelo atendente. Para expor o produto na vitrine pública, o lojista seleciona a variação em **Minha loja** e publica a vitrine. O cadastro antigo chamado “Gás” com o modelo P13 também é reconhecido.

## Versão em produção

| Verificação | Evidência |
|---|---|
| Código publicado | `00e2948286b7700e173b64197d929e76e804120c` no [PR 413](https://github.com/QGBALTIGO/orion-assistente/pull/413) |
| Qualificação da imagem | [Execução 46333677792](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46333677792), 105 testes aprovados dentro da imagem, dois casos de navegador desmarcados nessa etapa |
| Imagem em execução | `ghcr.io/qgbaltigo/orion-assistente-api@sha256:121f48cd09cb2a2dd923eef5edf3e826bc3f842f5ea6c4e1553ceb131dc34386` |
| Implantação | Railway, serviço da API em produção, `9105124f-cf97-43c1-a904-757cd5b1d810`, estado `SUCCESS` |
| Consulta posterior | `https://orionagenda.pro/health` retornou `{"status":"ok"}`. Os scripts públicos da loja e do painel serviram a categoria “Gás de cozinha”. A mesma leitura foi confirmada no domínio do Railway. |
| Reversão | Imagem anterior da API `sha256:6f9408b3745da2fdd828ffb4fd030220e53608b33c5faa510b9eae2eb74edfcc`, implantação `3c38981a-31d8-4853-b7b7-d1d142ca9aa0`. A publicação não exigiu alteração de esquema. |

## Operações verificadas com dados sintéticos

A suíte específica passou em 89 de 89 verificações locais. Foram exercitados o carrinho da loja no Chromium, o checkout com PostgreSQL e Redis e o atendimento do broker com transporte controlado. Os conjuntos locais e de imagem têm testes em comum.

- Na vitrine, a compra de dois P13 numa área com frete de R$ 4,50 exigiu a troca dos vasilhames. O reenvio da confirmação manteve um pedido e baixou o disponível de cinco para três. A indisponibilidade de estoque impediu uma compra subsequente que excedia o saldo.
- Pelo atendente, o comprador sintético pediu um P13 e depois corrigiu para dois. O teste persistiu um pedido com a quantidade corrigida e duas unidades reservadas. A repetição da confirmação preservou o resultado. O pagamento permaneceu aguardando conferência.
- A regressão inclui a pergunta de preço e o pedido misto com água, a grafia “gaz”, os tamanhos ausentes do catálogo e os pedidos de água com gás ou de acessórios sem compra de um botijão adicional.

## Campanha ampliada de homologação

Ao incluir gás na campanha anterior, sete conversas expuseram uma segunda barreira durante alterações de um carrinho. O fluxo de edição agora consulta a mesma permissão de catálogo usada no início da conversa. Outro teste mantém o carrinho em orçamento quando o cliente pergunta “Tem desconto? Posso retirar?”.

| Grupo | Resultado observado no laboratório |
|---|---|
| Suíte de Delivery com dependências locais | 1.627 aprovados, 9 avisos |
| Interpretação de texto | 702 de 702, incluindo 78 casos P13 e 78 P45 |
| Conversas completas com asserções de banco | 816 de 816, incluindo 96 com P13 e 80 com P45 |
| Carga com 100 clientes concorrentes | Primeira resposta p50 de 1.255,38 ms, p95 de 1.467,08 ms e p99 de 1.510,26 ms. O sistema registrou 36 pedidos, zero erros e zero adiamentos nessa rodada. |

A carga usou transporte controlado e serviços internos isolados. Os números medem essa infraestrutura. O tempo no aparelho do comprador e o custo de modelos ou mensagens cobradas em produção seguem sem medição. A revisão humana final e o reconhecimento confiável de números e negações em todos os áudios continuam como critérios abertos para a promoção do conjunto completo do PR 411. A consulta em produção foi de leitura. O telefone fornecido não recebeu mensagens de teste.

## Reprodução

Em um ambiente descartável com as dependências da suíte, os comandos abaixo usam o laboratório PostgreSQL e Redis do repositório.

```sh
scripts/run_delivery_lab.sh python -m pytest -q tests/unit/test_delivery_cooking_gas.py tests/integration/test_delivery_wa_stock_postgres.py
scripts/run_delivery_lab.sh python -m pytest -q tests/unit/test_delivery_receiving_dialogue.py tests/integration/test_delivery_change_dialogue_postgres.py
ORION_DELIVERY_BROWSER_TEST=1 scripts/run_delivery_lab.sh python -m pytest -q tests/integration/test_delivery_storefront_postgres.py
scripts/run_delivery_lab.sh python -m scripts.simulate_delivery_conversations --output-dir /tmp/orion-conversas
python -m scripts.review_delivery_transcripts /tmp/orion-conversas/conversations.jsonl --output /tmp/orion-amostra.json
ORION_DELIVERY_LOAD_CLIENTS=1,5,20,50,100 ORION_DELIVERY_LOAD_REPORT=/tmp/orion-carga.json scripts/run_delivery_lab.sh python -m pytest -q tests/integration/test_delivery_broker_load.py
```

O simulador grava os turnos completos em `conversations.jsonl`, com ações e estado final. O [relatório de auditoria](../delivery-auditoria-conversacional.md) descreve o incidente dos 10 litros, o troco de R$ 100, os primeiros testes de reconhecimento de voz e os critérios de promoção. A [descrição do simulador](../delivery-simulacao-conversacional.md) explica a amostragem para revisão independente.

## Revisão dos vasilhames e da voz

A execução do [laboratório com o catálogo ampliado](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46348114010) gerou 702 resultados de texto e 816 conversas. Na amostra independente de 34 conversas, o caso `conversation-1492` ofereceu um P45 para quem havia pedido um P13 e estava sem o casco. A lista de opções comparava apenas a categoria e o produto. Outro caminho aceitava uma declaração como “Tenho um casco P45” ao perguntar sobre a troca de um P13.

A candidata passou a conferir o modelo oferecido pela loja, o modelo declarado pelo cliente e o conteúdo do carrinho. Uma opção sem troca exige o mesmo modelo, disponibilidade e modalidade. Menus antigos também são revalidados antes de substituir o produto. O cliente pode escolher explicitamente outro produto como uma nova alteração de carrinho. O primeiro teste isolado falhou em nove casos. Com as correções, as 14 regressões de vasilhame passaram, incluindo cascos P13 e P45, galões de água, quantidades, carrinhos mistos e opções salvas anteriormente.

A primeira comparação de vozes usou 216 entradas de áudio diferentes (duas vozes, seis frases, 18 condições por frase). Com os mesmos arquivos, o modelo base preservou as afirmações comerciais em 77 de 216 e o modelo small em 111 de 216. Esses valores foram calculados diretamente dos 432 registros de transcrição. Alguns áudios trocaram “entrega” por “entrada” e “paguei” por “apaguei”. O relatório dessa primeira execução tinha uma contagem esperada de 54 arquivos por voz; os dados produzidos continham 108. A avaliação seguinte verifica cada par de frase e condição, inclui o modelo medium e registra se a Orion pediu confirmação, esclarecimento ou encaminhou a consulta. [Primeira comparação de voz](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46349500367)
