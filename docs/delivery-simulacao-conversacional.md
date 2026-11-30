# Simulação do atendente de delivery

A campanha usa clientes sintéticos para conversar com `app.delivery_whatsapp.answer`. Duas empresas são criadas pelos serviços de cadastro da Orion, cada uma com 19 SKUs, preços próprios, uma chave Pix manual fictícia, vasilhame retornável e dois entregadores com veículos e limites de carga diferentes. A primeira trabalha com retirada. A segunda também aceita entrega e tem bairros com taxa, área excluída, mínimo regional e janelas de agendamento. O cadastro desses recursos é verificado ao preparar a campanha. O resultado de cada cenário identifica quais recursos ele realmente utilizou.

## Reprodução em PostgreSQL local

Com Python 3.12, PostgreSQL 16 e Redis disponíveis, a partir da raiz do repositório:

```bash
python -m pip install -c requirements.lock '.[test]'
scripts/run_delivery_lab.sh python -m scripts.simulate_delivery_conversations --output-dir /tmp/orion-delivery-campanha
```

O comando inicializa e remove o ambiente descartável. Para usar uma instância descartável que você já administra, configure-a manualmente. As três roles devem apontar para a mesma porta e a mesma base PostgreSQL de testes em loopback. Os nomes aceitos são `orion_dialogue_qa`, `orion_test` e `barber_saas_e2e`. O exemplo abaixo supõe uma instância PostgreSQL 16 descartável já iniciada e uma conexão administrativa local já configurada. O script de criação de roles é executado uma vez por instância nova.

```bash
python -m pip install -c requirements.lock '.[test]'

createdb orion_dialogue_qa
psql -d orion_dialogue_qa -v ON_ERROR_STOP=1 -v db_name=orion_dialogue_qa \
  -v runtime_password=local-runtime -v migrator_password=local-migrator \
  -v support_password=local-support -f infra/postgres/init/001-roles.sql

export APP_DATABASE_URL=postgresql+asyncpg://app_runtime:local-runtime@127.0.0.1:5432/orion_dialogue_qa
export MIGRATION_DATABASE_URL=postgresql+psycopg://app_migrator:local-migrator@127.0.0.1:5432/orion_dialogue_qa
export SUPPORT_DATABASE_URL=postgresql+asyncpg://app_support:local-support@127.0.0.1:5432/orion_dialogue_qa
export SUPPORT_API_TOKEN=synthetic-delivery-simulation-local-only
python -m alembic upgrade 0119_delivery_invite_email
python -m alembic -n fleet upgrade 0001_delivery_fleet
python -m scripts.simulate_delivery_conversations --output-dir /tmp/orion-delivery-campanha
```

As fixtures geram chaves locais para as assinaturas e para os campos criptografados. Os contatos sintéticos nunca recebem mensagens externas. O simulador executa cada cenário dentro de um savepoint próprio e o desfaz após observar o banco. A fixture de integração remove as empresas e contas geradas. Para selecionar uma nova amostragem reprodutível, informe `--seed`. Use `--text-limit` e `--per-family` para uma execução menor, de preferência em outro diretório.

## Evidência e critérios

- Os casos de uma mensagem combinam sete produtos, dezesseis maneiras de fazer um pedido, quatro quantidades, catorze perguntas sobre preço ou disponibilidade e duas empresas. As mensagens são diferentes em texto e têm uma intenção e um item esperados. O resultado traz a contagem de mensagens distintas que a campanha efetivamente executou.
- Os compradores adaptativos leem a pergunta visível e respondem conforme o objetivo sorteado. Podem esclarecer um tamanho, corrigir o carrinho, recusar retirada, insistir em entrega ou recusar a troca de galão. Também conferem preço, quantidade, endereço, modalidade, taxa e pagamento antes de confirmar. Os cenários de condição alterada mudam o estoque, preço, área ou abertura da loja no intervalo entre resumo e confirmação.
- O avaliador compara os pedidos, detalhes, linhas, reservas, planos de devolução, CRM e situação do Pix no PostgreSQL com a intenção do comprador. Observadores registram a execução e o resultado das chamadas de negócio, preservando a chamada original. Quando o cliente recusa, cancela ou as condições mudam, o avaliador cobra ausência de pedido e reserva.
- `summary.json` contém totais por família, SHA-256 do código da campanha, versão do PostgreSQL, distribuição das falhas e latências por mensagem. `conversations.jsonl` traz entrada, respostas completas, operações observadas, estado esperado e real e motivo das falhas. O comando termina com erro se qualquer cenário falhar.
- O relógio cobre o manipulador e suas consultas locais ao banco durante cada turno, em um único processo. Tempos de WhatsApp, Redis, geração por modelo, transcrição, interface, carga simultânea e latência percebida pelo cliente exigem suas próprias medições. A semântica da segurança observada na conversa também não substitui as provas de isolamento das políticas de banco.

## Revisão de conversas

```bash
python -m scripts.review_delivery_transcripts /tmp/orion-delivery-campanha/conversations.jsonl \
  --output /tmp/orion-delivery-campanha/amostra-cega.json
python -m scripts.review_delivery_transcripts /tmp/orion-delivery-campanha/conversations.jsonl \
  --ratings /tmp/orion-delivery-campanha/avaliacao.json \
  --output /tmp/orion-delivery-campanha/resultado-semantico.json
```

O primeiro comando separa dois diálogos de cada família por ordenação determinística com um salt independente da geração das conversas. Cada diálogo inclui o objetivo inicial, todas as respostas ao cliente, as operações e as mudanças no banco. O avaliador recebe a amostra sem os rótulos de aprovação da campanha. O arquivo de avaliação deve conter `source_sha256` igual ao da amostra, o nome do `reviewer` e uma lista `ratings`. Cada entrada dessa lista tem `id`, uma justificativa concreta em `evidence` e `dimensions`, um objeto com as 16 chaves e critérios definidos em `dimension_rubric` na amostra.

Os valores aceitos são `pass`, `fail`, `n/a` (ausência da situação), `human` (julgamento humano pendente) e `pending` (evidência insuficiente para a dimensão). Uma falha em qualquer dimensão observável reprova a conversa. Uma dimensão observável pendente deixa a conversa pendente. O resultado traz o numerador e o denominador para a amostra inteira e as contagens de cada dimensão. Satisfação exige opinião humana e aparece separadamente. O relatório identifica quem avaliou e a impressão digital exata do conjunto lido.
