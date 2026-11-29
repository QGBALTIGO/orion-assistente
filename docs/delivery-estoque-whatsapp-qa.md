# Estoque do atendente de Delivery

Em 29/11/2026, a distribuidora de testes recusava uma água de 20 L. O diagnóstico em produção encontrou 10 unidades físicas, uma reserva e a validade da última contagem vencida. A consulta anterior devolvia a mesma resposta para uma contagem vencida, estoque esgotado e quantidade acima do saldo.

## Cálculo e operação

O cadastro com saldo inicial e a contagem absoluta no painel de Delivery iniciam o controle de saldo pela Orion. Entradas, saídas, reservas, liberações, entregas e devoluções atualizam o mesmo registro por variação e empresa. O instante e a validade da contagem ficam preservados. O saldo disponível corresponde à quantidade em mãos menos as reservas. Observações externas mantêm a validade informada. A API de observações rejeita o identificador reservado ao estoque gerenciado.

Uma variação antiga pode ingressar nesse controle mediante contagem em **Produtos e estoque**. A contagem respeita as reservas existentes. A equipe registra na Orion os movimentos de estoque, inclusive as saídas por outros canais. A loja, o atendente, o pedido e o relatório utilizam o mesmo critério.

## Qualificação da distribuidora de testes

O comando `python -m scripts.qualify_delivery_test_store --apply` localiza exclusivamente a loja despublicada **Distribuidora Orion - Ambiente de Testes**, dentre os estabelecimentos autorizados para Delivery. A operação usa a conexão da aplicação com isolamento por empresa. Ela conserva o saldo da água de teste preexistente, cadastra seis produtos com chaves idempotentes e executa as conversas. Sem o argumento, o comando verifica o catálogo já cadastrado. A confirmação e a reserva dos pedidos de prova são revertidas dentro de uma transação. O ensaio chama o atendente e o checkout da aplicação diretamente. A entrega ao aparelho depende do provedor.

A regressão em PostgreSQL cobre a contagem com cinco dias, origem externa, reserva prévia, pedido misto, estoque zero, correção de quantidade, escolha do volume, confirmação repetida, isolamento e repetição do cadastro. O ensaio de interface verifica o saldo de um item gerenciado e vencimento de uma contagem externa em Chromium e WebKit.

## Publicação e reversão

A imagem é construída sobre o digest verificado do serviço ativo. O pipeline concilia os arquivos tocados, testa a imagem com PostgreSQL e Redis, inicia a API e verifica a saúde por HTTP antes de publicar. A execução operacional do catálogo é pontual e transacional. O estado da implantação e o resultado no ambiente da distribuidora ficam no registro da entrega no GitHub.

A reversão usa o digest anterior da API e mantém o comando original de migrações do Railway. A alteração utiliza as tabelas atuais. O aplicativo anterior continua lendo a janela de 24 horas. As seis amostras podem ser arquivadas individualmente no painel, preservando seu histórico.
