# Atendimento de Delivery e Distribuição • homologação de 29 de novembro de 2026

O PR 411 reúne as mudanças sobre a branch de estoque e catálogo do PR 409. A versão candidata permanece em homologação. A automação “Homologação do atendimento Delivery” gera evidências da árvore Git que recebeu e testa com duas empresas descartáveis. A publicação das imagens de produção depende da aprovação dos critérios da missão.

## Incidentes reproduzidos

| Situação | Causa confirmada | Evidência da correção |
|---|---|---|
| “De 10 litros” → “Não, entrega pra mim” → “Já falei que não” | A escolha do tamanho retornava à etapa de modalidade. A pergunta fixa sobre retirada reaparecia mesmo depois da recusa. | O estado grava a recusa e consulta as modalidades atuais da loja e dos itens. Se houver entrega, pede o destino. Se apenas a retirada estiver disponível, explica a limitação e deixa o pedido em aberto. |
| “Dinheiro” → “Sim, pra 100” | O extrator aceitava um valor isolado e algumas expressões iniciadas por “troco”. O marcador afirmativo invalidava a resposta. “Na verdade, pra 50” também podia ser consumido como edição genérica do carrinho. | O contexto de troco aceita a nota declarada. Em uma compra sintética de R$ 11,90, o resumo mostrou R$ 100,00 entregues e R$ 88,10 de troco. Um reenvio da confirmação deixou um pedido, uma reserva e o financeiro em aberto. |
| Dinheiro desativado entre a pergunta, o resumo e a confirmação | A modalidade de pagamento anterior permanecia no rascunho mesmo depois da atualização da loja. | O resumo perde a validade, os itens são preservados e a Orion oferece as modalidades atuais. O cliente recebe outro resumo antes de confirmar. |
| Loja no limite durante a confirmação | A trava de capacidade preservava o banco, mas o atendente dava uma resposta genérica e sugeria refazer os itens. | O carrinho passa a aguardar vaga. Ao pedir para rever o resumo, o cliente consulta o limite atualizado. Quando houver vaga, recebe um novo resumo e pode confirmar. |
| Observação de estoque antiga e reservas concorrentes | O saldo gerido pela Orion era confundido com observação externa vencida. Uma reserva de outro cliente invalidava uma assinatura mesmo havendo saldo para ambos. | O estoque gerido usa o saldo e as reservas registrados. No checkout, a disponibilidade é revalidada dentro da transação. |
| Dados recebidos em vários formatos | A ponte e o broker tratavam anexos e localização de maneiras diferentes. O conteúdo de um arquivo podia não chegar ao fluxo adequado. | A ponte carrega o tipo da mensagem. O broker verifica empresa, contato e permissão. A leitura de um comprovante mantém a necessidade de conferência. Em localização móvel, pede o ponto fixo. |

## Como reproduzir

Com Python 3.12, PostgreSQL 16, Redis, FFmpeg, Tesseract com idioma português e Node 24:

```sh
python -m pip install -c requirements.lock '.[test]'
npm ci --prefix qr-bridge
npm ci --prefix ui-tests
scripts/run_delivery_lab.sh python -m pytest -q tests/unit/test_delivery_cash_change.py tests/integration/test_delivery_change_dialogue_postgres.py
scripts/run_delivery_lab.sh python -m scripts.simulate_delivery_conversations --output-dir /tmp/orion-conversas
python -m scripts.review_delivery_transcripts /tmp/orion-conversas/conversations.jsonl --output /tmp/amostra-cega.json
ORION_DELIVERY_LOAD_REPORT=/tmp/carga.json ORION_DELIVERY_LOAD_CLIENTS=1,5,20,50,100,200,500,1000 scripts/run_delivery_lab.sh python -m pytest -q tests/integration/test_delivery_broker_load.py
ORION_DELIVERY_RECOVERY_REPORT=/tmp/recuperacao.json ORION_DELIVERY_OUTAGE_REPORT=/tmp/indisponibilidade.json scripts/run_delivery_lab.sh python -m pytest -q tests/integration/test_delivery_broker_recovery_matrix.py tests/integration/test_delivery_broker_service_outages.py
node --test qr-bridge/test/*.test.mjs
```

O procedimento de simulação explica a composição das empresas, as 17 famílias de diálogo, as asserções e a revisão independente. O parâmetro `ORION_DELIVERY_CASH_EVIDENCE_DIR` grava as transcrições sintéticas do troco e o resultado do banco. As rotinas de carga exercitam o broker HTTP, PostgreSQL e Redis com confirmação do provedor simulada. O reconhecimento de fala tem avaliação própria, com transcrição integral e rótulos comerciais.

## Critérios em aberto

O reconhecimento de negação, número e endereço por voz ainda apresenta erros em arquivos sintéticos. O recebimento em aparelho físico e a satisfação por revisão humana precisam de observação. A versão da ponte e da API deve ser qualificada em conjunto. A execução na infraestrutura local e a compilação de imagens no GitHub permitem continuar a auditoria quando a cota de provisionamento da Railway bloqueia um serviço independente.

A API valida a aprovação de uma modalidade do catálogo em cada empresa, mantém o Pix manual aguardando conferência e registra uma confirmação por pedido. O estado e os efeitos de envio distinguem empresa, dispositivo, geração e contato. O operador pode pausar o atendente na empresa e o histórico da Central preserva a transferência. Diante de regressão após uma futura promoção, pausar o atendente piloto e restaurar os digests compatíveis da API e da ponte da liberação anterior. Preservar os pedidos e reconciliar os envios já aceitos antes de reativar. Consultar o histórico efetivo de deploy imediatamente antes da promoção.

## Reenvio de confirmação e consultas independentes

Os casos `conversation-1065` e `conversation-1068` da amostra independente foram repetidos no broker autenticado, um com dinheiro e outro com Pix manual. Um reenvio do mesmo evento gera zero novos efeitos. Uma segunda mensagem distinta de confirmação reconhece o pedido existente. A terceira confirmação consecutiva gera zero novos efeitos. O teste confere no banco o destinatário do pedido, o valor, a forma de pagamento, a reserva e a contagem dos recibos aceitos. Para exportar a transcrição do teste e esses resultados, defina `ORION_DELIVERY_REPLAY_EVIDENCE_DIR` ao executar `tests/integration/test_delivery_replay_broker.py`. A verificação usa um receptor de teste.

A suíte do painel passou a testar o início do expediente no Dashboard do entregador, de onde o recurso é acessado no produto. A verificação do pedido no painel usa o mesmo roteador autenticado e as mesmas dependências montadas na aplicação real.

## Capacidade comercial no teste de carga

As empresas fictícias aceitam até 300 pedidos em andamento cada uma. Na rodada progressiva, cada compra anterior continua aberta. O relatório registra confirmações tentadas, pedidos registrados e carrinhos adiados pela lotação. Um verificador independente compara essas quantidades com o limite persistido de cada empresa e com os pedidos, pagamentos e reservas no PostgreSQL. Rodar apenas o nível de 1.000 clientes em um laboratório novo mede a mesma rajada com as duas lojas inicialmente livres.
