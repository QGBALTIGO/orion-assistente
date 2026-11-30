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

### Pendências de aceite e publicação

Ainda faltam o fechamento da campanha expandida, a cobertura multimodal, a operação de entrega completa, a revisão independente de experiência, as verificações visuais e a qualificação do candidato. A aprovação exige as taxas e os limites descritos no briefing, incluindo 95% na avaliação de experiência e 95% na avaliação visual. Este registro acompanha as contagens e os resultados de cada execução.

A ordem de implantação, após aprovação, é validar a ponte compatível com as duas versões do texto, validar a API, verificar o sistema publicado e repetir as consultas com a Astra. O ambiente público usa versões fixadas por digest, preservadas para retorno à versão anterior.
