# Revisão de publicação do atendimento de Delivery

O [PR 414](https://github.com/QGBALTIGO/orion-assistente/pull/414) reúne a versão comercial do gás de cozinha, a homologação do PR 411 e as correções da revisão de 30/11/2026. O [relatório anterior](RELATORIO-IA-DISTRIBUICAO-20261129.md) preserva as transcrições de troco, retirada e vasilhame, bem como o custo parcial de CPU, o conjunto de áudio e a auditoria do estoque.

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
