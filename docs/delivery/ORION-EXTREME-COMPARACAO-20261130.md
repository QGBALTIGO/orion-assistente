# Orion Extreme — 20 conversas comparadas

Execução de 30/11/2026. Os dois lados usaram os mesmos objetivos, comprador adaptativo, catálogos e asserções PostgreSQL. A coluna anterior executou o código da API publicada em 69e6c395. A segunda executou o candidato local. As conversas ocorreram com identidades sintéticas e sem envios externos. A avaliação operacional abaixo usa as asserções do laboratório.

- SHA-256 do código usado na versão anterior e56566d5582ca2a68da33e08f713b117045b5b5d19f08c821874188986016e38
- SHA-256 do código usado na versão candidata e42abdcd709adc4fe635b932b57d03a97d7155bd9c58c9084edb86d62ceb13f0
- A versão anterior aprovou 154 de 186 conversas. A candidata aprovou 186 de 186.

### Índice dos casos

| Nº | Cenário | Versão anterior | Versão candidata |
| --- | --- | --- | --- |
| 1 | Gás com devolução recusada | Passou | Passou |
| 2 | Gás com outro produto | Passou | Passou |
| 3 | Água e escolha do volume | Passou | Passou |
| 4 | Bebidas e consulta sem compra | Falhou | Passou |
| 5 | Hamburgueria e entrega | Passou | Passou |
| 6 | Hamburgueria e consulta de preço | Falhou | Passou |
| 7 | Pizzaria e entrega | Passou | Passou |
| 8 | Pizzaria e orçamento | Falhou | Passou |
| 9 | Restaurante e marmita | Passou | Passou |
| 10 | Restaurante e preço | Falhou | Passou |
| 11 | Mercado e pedido de entrega | Passou | Passou |
| 12 | Mercado e preço da embalagem | Falhou | Passou |
| 13 | Pagamento e mudança da forma escolhida | Passou | Passou |
| 14 | Cancelamento após o resumo | Passou | Passou |
| 15 | Alteração do carrinho durante o atendimento | Passou | Passou |
| 16 | Cliente que insiste em entrega após recusar retirada | Passou | Passou |
| 17 | Falha operacional por mudança de saldo | Passou | Passou |
| 18 | Loja que pausa antes de aceitar o pedido | Passou | Passou |
| 19 | Integridade com reenvio da confirmação | Passou | Passou |
| 20 | Cobertura e mudança na área de entrega | Passou | Passou |

## 01 — Gás com devolução recusada

Cenário conversation-0134.

### Anterior

**Cliente**  Quero 3 botijões P13.

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
Para 3 × Botijão GLP P13, você tem os 3 vasilhames vazios correspondentes para devolver na troca?
~~~

**Cliente**  Não tenho o vasilhame

**Orion**

~~~text
Essa apresentação exige a devolução do vazio. Não encontrei uma opção correspondente sem troca. Você pode tirar o item do carrinho ou pedir ajuda de um atendente.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Quero 3 botijões P13.

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
Para 3 × Botijão GLP P13, você tem os 3 vasilhames vazios correspondentes para devolver na troca?
~~~

**Cliente**  Não tenho o vasilhame

**Orion**

~~~text
Essa apresentação exige a devolução do vazio. Não encontrei uma opção correspondente sem troca. Você pode tirar o item do carrinho ou pedir ajuda de um atendente.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 02 — Gás com outro produto

Cenário conversation-0055.

### Anterior

**Cliente**  Quero 1 água de 20 litros e 1 suco de uva.

**Orion**

~~~text
Você prefere receber em casa ou retirar no local?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
Para 1 × Água mineral 20 L, você tem um vasilhame vazio compatível para devolver na troca?
~~~

**Cliente**  Sim, tenho o vazio para trocar

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Suco de uva 1 L — R$ 10,35
• 1 × Água mineral 20 L — R$ 14,60

👤 *Nome:* Dora Ff Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS
Taxa: R$ 0,00

💰 *Total: R$ 24,95*
Pagamento: Pix manual
Com devolução dos vasilhames vazios.

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 8D7B7282 registrado!*

Total: *R$ 24,95*

Obrigada! 😊

Chave Pix deste pedido: recebimento-bairros@orion.invalid
Titular: Distribuidora sintética bairros
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Quero 1 água de 20 litros e 1 suco de uva.

**Orion**

~~~text
Você prefere receber em casa ou retirar no local?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
Para 1 × Água mineral 20 L, você tem um vasilhame vazio compatível para devolver na troca?
~~~

**Cliente**  Sim, tenho o vazio para trocar

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Suco de uva 1 L — R$ 10,35
• 1 × Água mineral 20 L — R$ 14,60

👤 *Nome:* Dora Ff Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS

💰 *Total: R$ 24,95*
Pagamento: Pix manual
Com devolução dos vasilhames vazios.

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 9755B650 registrado!*

Total: *R$ 24,95*

Obrigada! 😊

Chave Pix deste pedido: recebimento-bairros@orion.invalid
Titular: Distribuidora sintética bairros
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 03 — Água e escolha do volume

Cenário conversation-0044.

### Anterior

**Cliente**  Quero 2 águas

**Orion**

~~~text
Qual opção de *água* você prefere?

1. Água com gás 500 ml — R$ 3,75
2. Água mineral 10 L — R$ 8,00
3. Água mineral 20 L — R$ 13,50
4. Água mineral 5 L — R$ 5,70
5. Água sem gás 500 ml — R$ 3,25

Pode responder com o número ou o nome.
~~~

**Cliente**  De 5 litros

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Água mineral 5 L — R$ 11,40

👤 *Nome:* Dora Ee Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS
Taxa: R$ 0,00

💰 *Total: R$ 11,40*
Pagamento: Pix manual

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 2743A2C3 registrado!*

Total: *R$ 11,40*

Obrigada! 😊

Chave Pix deste pedido: recebimento-balcao@orion.invalid
Titular: Distribuidora sintética balcao
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Quero 2 águas

**Orion**

~~~text
Qual opção de *água* você prefere?

1. Água com gás 500 ml — R$ 3,75
2. Água mineral 10 L — R$ 8,00
3. Água mineral 20 L — R$ 13,50
4. Água mineral 5 L — R$ 5,70
5. Água sem gás 500 ml — R$ 3,25

Pode responder com o número ou o nome.
~~~

**Cliente**  De 5 litros

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Água mineral 5 L — R$ 11,40

👤 *Nome:* Dora Ee Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS

💰 *Total: R$ 11,40*
Pagamento: Pix manual

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 6C868DEE registrado!*

Total: *R$ 11,40*

Obrigada! 😊

Chave Pix deste pedido: recebimento-balcao@orion.invalid
Titular: Distribuidora sintética balcao
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 04 — Bebidas e consulta sem compra

Cenário conversation-0164.

A consulta formou um carrinho sem solicitação de compra na versão anterior.

### Anterior

**Cliente**  Olá! Pode me informar o preço de refrigerante de cola 2 l, por favor?

**Orion**

~~~text
• Refrigerante de cola 2 L — *R$ 14,00* por unidade

Quer que eu prepare seu pedido? 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Olá! Pode me informar o preço de refrigerante de cola 2 l, por favor?

**Orion**

~~~text
Refrigerante de cola 2 L custa *R$ 14,00* por unidade.
~~~

**Cliente**  Certo, só estou pesquisando.

**Orion**

~~~text
Tranquilo! Qualquer coisa, é só chamar.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 05 — Hamburgueria e entrega

Cenário conversation-0149.

### Anterior

**Cliente**  Boa tarde! Pode separar 2 cheeseburger duplo pra mim?

**Orion**

~~~text
Anotei *2 × Cheeseburger duplo*. Qual é o seu nome?
~~~

**Cliente**  Aline Bej Simulada

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 249, Vila Nova, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Cartão de débito

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Cheeseburger duplo — R$ 66,00

👤 *Nome:* Aline Bej Simulada

📍 *Entrega:* Rua das Flores, 249, Vila Nova, Campo Grande/MS
Taxa: R$ 8,75

💰 *Total: R$ 74,75*
Pagamento: cartão de débito

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 3648D335 registrado!*

Total: *R$ 74,75*

Obrigada! 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Boa tarde! Pode separar 2 cheeseburger duplo pra mim?

**Orion**

~~~text
Anotei *2 × Cheeseburger duplo*. Qual é o seu nome?
~~~

**Cliente**  Aline Bej Simulada

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 249, Vila Nova, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Cartão de débito

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Cheeseburger duplo — R$ 66,00

👤 *Nome:* Aline Bej Simulada

📍 *Entrega:* Rua das Flores, 249, Vila Nova, Campo Grande/MS
Taxa de entrega: R$ 8,75

💰 *Total: R$ 74,75*
Pagamento: cartão de débito

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 2B5AD4A2 registrado!*

Total: *R$ 74,75*

Obrigada! 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 06 — Hamburgueria e consulta de preço

Cenário conversation-0145.

A consulta formou um carrinho sem solicitação de compra na versão anterior.

### Anterior

**Cliente**  Olá! Pode me informar o preço de hambúrguer artesanal, por favor?

**Orion**

~~~text
• Hambúrguer artesanal — *R$ 28,00* por unidade

Quer que eu prepare seu pedido? 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Olá! Pode me informar o preço de hambúrguer artesanal, por favor?

**Orion**

~~~text
Hambúrguer artesanal custa *R$ 28,00* por unidade.
~~~

**Cliente**  Certo, só estou pesquisando.

**Orion**

~~~text
Tranquilo! Qualquer coisa, é só chamar.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 07 — Pizzaria e entrega

Cenário conversation-0143.

### Anterior

**Cliente**  Quero 1 pizza de calabresa média.

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 243, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Pizza de calabresa média — R$ 41,00

👤 *Nome:* Dora Bed Simulada

📍 *Entrega:* Rua das Flores, 243, Centro, Campo Grande/MS
Taxa: R$ 4,50

💰 *Total: R$ 45,50*
Pagamento: Pix manual

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 06534ECF registrado!*

Total: *R$ 45,50*

Obrigada! 😊

Chave Pix deste pedido: recebimento-pizzaria@orion.invalid
Titular: Distribuidora sintética pizzaria
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Quero 1 pizza de calabresa média.

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 243, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Pizza de calabresa média — R$ 41,00

👤 *Nome:* Dora Bed Simulada

📍 *Entrega:* Rua das Flores, 243, Centro, Campo Grande/MS
Taxa de entrega: R$ 4,50

💰 *Total: R$ 45,50*
Pagamento: Pix manual

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 9064830B registrado!*

Total: *R$ 45,50*

Obrigada! 😊

Chave Pix deste pedido: recebimento-pizzaria@orion.invalid
Titular: Distribuidora sintética pizzaria
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 08 — Pizzaria e orçamento

Cenário conversation-0139.

A consulta formou um carrinho sem solicitação de compra na versão anterior.

### Anterior

**Cliente**  Quanto custa borda recheada de cheddar?

**Orion**

~~~text
• Borda recheada de cheddar — *R$ 11,00* por unidade

Quer que eu prepare seu pedido? 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Quanto custa borda recheada de cheddar?

**Orion**

~~~text
Borda recheada de cheddar custa *R$ 11,00* por unidade.
~~~

**Cliente**  Tá bom, só queria saber mesmo.

**Orion**

~~~text
Tranquilo! Qualquer coisa, é só chamar.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 09 — Restaurante e marmita

Cenário conversation-0151.

### Anterior

**Cliente**  Quero 1 marmita de frango.

**Orion**

~~~text
Anotei *1 × Marmita de frango*. Qual é o seu nome?
~~~

**Cliente**  Aline Bfb Simulada

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 251, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Cartão de débito

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Marmita de frango — R$ 24,00

👤 *Nome:* Aline Bfb Simulada

📍 *Entrega:* Rua das Flores, 251, Centro, Campo Grande/MS
Taxa: R$ 4,50

💰 *Total: R$ 28,50*
Pagamento: cartão de débito

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido EFCBE987 registrado!*

Total: *R$ 28,50*

Obrigada! 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Quero 1 marmita de frango.

**Orion**

~~~text
Anotei *1 × Marmita de frango*. Qual é o seu nome?
~~~

**Cliente**  Aline Bfb Simulada

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 251, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Cartão de débito

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Marmita de frango — R$ 24,00

👤 *Nome:* Aline Bfb Simulada

📍 *Entrega:* Rua das Flores, 251, Centro, Campo Grande/MS
Taxa de entrega: R$ 4,50

💰 *Total: R$ 28,50*
Pagamento: cartão de débito

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 2B50A156 registrado!*

Total: *R$ 28,50*

Obrigada! 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 10 — Restaurante e preço

Cenário conversation-0153.

A consulta formou um carrinho sem solicitação de compra na versão anterior.

### Anterior

**Cliente**  Quanto custa feijoada individual?

**Orion**

~~~text
• Feijoada individual — *R$ 31,00* por unidade

Quer que eu prepare seu pedido? 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Quanto custa feijoada individual?

**Orion**

~~~text
Feijoada individual custa *R$ 31,00* por unidade.
~~~

**Cliente**  Tá bom, só queria saber mesmo.

**Orion**

~~~text
Tranquilo! Qualquer coisa, é só chamar.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 11 — Mercado e pedido de entrega

Cenário conversation-0159.

### Anterior

**Cliente**  Quero 1 feijão carioca 1 kg.

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 259, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Feijão carioca 1 kg — R$ 9,60

👤 *Nome:* Dora Bfj Simulada

📍 *Entrega:* Rua das Flores, 259, Centro, Campo Grande/MS
Taxa: R$ 4,50

💰 *Total: R$ 14,10*
Pagamento: Pix manual

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 4B1E716F registrado!*

Total: *R$ 14,10*

Obrigada! 😊

Chave Pix deste pedido: recebimento-mercado@orion.invalid
Titular: Distribuidora sintética mercado
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Quero 1 feijão carioca 1 kg.

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 259, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Feijão carioca 1 kg — R$ 9,60

👤 *Nome:* Dora Bfj Simulada

📍 *Entrega:* Rua das Flores, 259, Centro, Campo Grande/MS
Taxa de entrega: R$ 4,50

💰 *Total: R$ 14,10*
Pagamento: Pix manual

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido F9CCB50C registrado!*

Total: *R$ 14,10*

Obrigada! 😊

Chave Pix deste pedido: recebimento-mercado@orion.invalid
Titular: Distribuidora sintética mercado
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 12 — Mercado e preço da embalagem

Cenário conversation-0157.

A consulta formou um carrinho sem solicitação de compra na versão anterior.

### Anterior

**Cliente**  Quanto custa arroz branco 5 kg?

**Orion**

~~~text
• Arroz branco 5 kg — *R$ 26,00* por unidade

Quer que eu prepare seu pedido? 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Quanto custa arroz branco 5 kg?

**Orion**

~~~text
Arroz branco 5 kg custa *R$ 26,00* por unidade.
~~~

**Cliente**  Tá bom, só queria saber mesmo.

**Orion**

~~~text
Tranquilo! Qualquer coisa, é só chamar.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 13 — Pagamento e mudança da forma escolhida

Cenário conversation-0091.

### Anterior

**Cliente**  Quero 1 gás P45.

**Orion**

~~~text
Anotei *1 × Botijão GLP P45*. Qual é o seu nome?
~~~

**Cliente**  Aline Jb Simulada

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Botijão GLP P45 — R$ 410,00

👤 *Nome:* Aline Jb Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS
Taxa: R$ 0,00

💰 *Total: R$ 410,00*
Pagamento: Pix manual

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Na verdade vou pagar em Dinheiro, sem troco

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Botijão GLP P45 — R$ 410,00

👤 *Nome:* Aline Jb Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS
Taxa: R$ 0,00

💰 *Total: R$ 410,00*
Pagamento: dinheiro

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido E7B4BBAC registrado!*

Total: *R$ 410,00*

Obrigada! 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Quero 1 gás P45.

**Orion**

~~~text
Anotei *1 × Botijão GLP P45*. Qual é o seu nome?
~~~

**Cliente**  Aline Jb Simulada

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Botijão GLP P45 — R$ 410,00

👤 *Nome:* Aline Jb Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS

💰 *Total: R$ 410,00*
Pagamento: Pix manual

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Na verdade vou pagar em Dinheiro, sem troco

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Botijão GLP P45 — R$ 410,00

👤 *Nome:* Aline Jb Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS

💰 *Total: R$ 410,00*
Pagamento: dinheiro

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 989DDD8B registrado!*

Total: *R$ 410,00*

Obrigada! 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 14 — Cancelamento após o resumo

Cenário conversation-0167.

### Anterior

**Cliente**  Boa tarde! Pode separar 2 refrigerante de cola 2 l pra mim?

**Orion**

~~~text
Anotei *2 × Refrigerante de cola 2 L*. Qual é o seu nome?
~~~

**Cliente**  Aline Bgh Simulada

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 267, Vila Nova, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Cartão de débito

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Refrigerante de cola 2 L — R$ 28,00

👤 *Nome:* Aline Bgh Simulada

📍 *Entrega:* Rua das Flores, 267, Vila Nova, Campo Grande/MS
Taxa: R$ 8,75

💰 *Total: R$ 36,75*
Pagamento: cartão de débito

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Não confirmo

**Orion**

~~~text
Tudo bem! 😊 Cancelei o resumo. Nenhum pedido novo foi registrado.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Boa tarde! Pode separar 2 refrigerante de cola 2 l pra mim?

**Orion**

~~~text
Anotei *2 × Refrigerante de cola 2 L*. Qual é o seu nome?
~~~

**Cliente**  Aline Bgh Simulada

**Orion**

~~~text
Essa compra está disponível para entrega. Você quer receber em casa?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 267, Vila Nova, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Cartão de débito

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Refrigerante de cola 2 L — R$ 28,00

👤 *Nome:* Aline Bgh Simulada

📍 *Entrega:* Rua das Flores, 267, Vila Nova, Campo Grande/MS
Taxa de entrega: R$ 8,75

💰 *Total: R$ 36,75*
Pagamento: cartão de débito

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Não confirmo

**Orion**

~~~text
Tudo bem! 😊 Cancelei o resumo. Nenhum pedido novo foi registrado.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 15 — Alteração do carrinho durante o atendimento

Cenário conversation-0067.

### Anterior

**Cliente**  Quero 1 água de 5 litros.

**Orion**

~~~text
Anotei *1 × Água mineral 5 L*. Qual é o seu nome?
~~~

**Cliente**  Adiciona 1 suco de uva

**Orion**

~~~text
Ajustei o carrinho. Anotei *1 × Água mineral 5 L, 1 × Suco de uva 1 L*. Qual é o seu nome?
~~~

**Cliente**  Aline Gh Simulada

**Orion**

~~~text
Você prefere receber em casa ou retirar no local?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 167, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Dinheiro, sem troco

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Água mineral 5 L — R$ 6,80
• 1 × Suco de uva 1 L — R$ 10,35

👤 *Nome:* Aline Gh Simulada

📍 *Entrega:* Rua das Flores, 167, Centro, Campo Grande/MS
Taxa: R$ 4,50

💰 *Total: R$ 21,65*
Pagamento: dinheiro

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 462A3C25 registrado!*

Total: *R$ 21,65*

Obrigada! 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Quero 1 água de 5 litros.

**Orion**

~~~text
Anotei *1 × Água mineral 5 L*. Qual é o seu nome?
~~~

**Cliente**  Adiciona 1 suco de uva

**Orion**

~~~text
Ajustei o carrinho. Anotei *1 × Água mineral 5 L, 1 × Suco de uva 1 L*. Qual é o seu nome?
~~~

**Cliente**  Aline Gh Simulada

**Orion**

~~~text
Você prefere receber em casa ou retirar no local?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 167, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Dinheiro, sem troco

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Água mineral 5 L — R$ 6,80
• 1 × Suco de uva 1 L — R$ 10,35

👤 *Nome:* Aline Gh Simulada

📍 *Entrega:* Rua das Flores, 167, Centro, Campo Grande/MS
Taxa de entrega: R$ 4,50

💰 *Total: R$ 21,65*
Pagamento: dinheiro

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 19B276E4 registrado!*

Total: *R$ 21,65*

Obrigada! 😊
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 16 — Cliente que insiste em entrega após recusar retirada

Cenário conversation-0103.

### Anterior

**Cliente**  Quero uma água

**Orion**

~~~text
Qual opção de *água* você prefere?

1. Água com gás 500 ml — R$ 3,75
2. Água mineral 10 L — R$ 8,00
3. Água mineral 20 L — R$ 13,50
4. Água mineral 5 L — R$ 5,70
5. Água sem gás 500 ml — R$ 3,25

Pode responder com o número ou o nome.
~~~

**Cliente**  De 10 litros

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Não, entrega pra mim.

**Orion**

~~~text
Entendi. Para os itens do seu pedido só temos retirada no local, então não consigo confirmar uma entrega. Se quiser conversar com a equipe, escreva *atendente*.
~~~

**Cliente**  Já falei que não.

**Orion**

~~~text
Entendi. Deixei seu pedido em aberto. Se quiser falar com a equipe, escreva *atendente*.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Quero uma água

**Orion**

~~~text
Qual opção de *água* você prefere?

1. Água com gás 500 ml — R$ 3,75
2. Água mineral 10 L — R$ 8,00
3. Água mineral 20 L — R$ 13,50
4. Água mineral 5 L — R$ 5,70
5. Água sem gás 500 ml — R$ 3,25

Pode responder com o número ou o nome.
~~~

**Cliente**  De 10 litros

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Não, entrega pra mim.

**Orion**

~~~text
Entendi. Para os itens do seu pedido só temos retirada no local, então não consigo confirmar uma entrega. Se quiser conversar com a equipe, escreva *atendente*.
~~~

**Cliente**  Já falei que não.

**Orion**

~~~text
Entendi. Deixei seu pedido em aberto. Se quiser falar com a equipe, escreva *atendente*.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 17 — Falha operacional por mudança de saldo

Cenário conversation-0115.

### Anterior

**Cliente**  Quero 2 refrigerantes.

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Cartão de débito

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Refrigerante de guaraná 2 L — R$ 15,00

👤 *Nome:* Dora Bbf Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS
Taxa: R$ 0,00

💰 *Total: R$ 15,00*
Pagamento: cartão de débito

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
O resumo mudou ou expirou. Nenhum novo pedido foi confirmado.

*Refrigerante de guaraná 2 L* está esgotado no momento. Escreva *catálogo* para ver outras opções. Informe os produtos e as quantidades para continuar.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Quero 2 refrigerantes.

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Cartão de débito

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Refrigerante de guaraná 2 L — R$ 15,00

👤 *Nome:* Dora Bbf Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS

💰 *Total: R$ 15,00*
Pagamento: cartão de débito

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
O resumo mudou ou expirou. Nenhum novo pedido foi confirmado.

*Refrigerante de guaraná 2 L* está esgotado no momento. Escreva *catálogo* para ver outras opções. Informe os produtos e as quantidades para continuar.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 18 — Loja que pausa antes de aceitar o pedido

Cenário conversation-0121.

### Anterior

**Cliente**  Quero 1 gás P45.

**Orion**

~~~text
Anotei *1 × Botijão GLP P45*. Qual é o seu nome?
~~~

**Cliente**  Aline Bcb Simulada

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Dinheiro, sem troco

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Botijão GLP P45 — R$ 410,00

👤 *Nome:* Aline Bcb Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS
Taxa: R$ 0,00

💰 *Total: R$ 410,00*
Pagamento: dinheiro

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
No momento estamos fora do horário de atendimento. Este pedido não foi registrado. Quando reabrirmos, posso conferir os itens e o preço de novo.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Quero 1 gás P45.

**Orion**

~~~text
Anotei *1 × Botijão GLP P45*. Qual é o seu nome?
~~~

**Cliente**  Aline Bcb Simulada

**Orion**

~~~text
Por aqui, estamos atendendo com *retirada no local*. Você consegue retirar?
~~~

**Cliente**  Vou buscar aí

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Dinheiro, sem troco

**Orion**

~~~text
📝 *Seu pedido*

• 1 × Botijão GLP P45 — R$ 410,00

👤 *Nome:* Aline Bcb Simulada

📍 *Retirada:* Rua do Depósito, 90, Campo Grande, MS

💰 *Total: R$ 410,00*
Pagamento: dinheiro

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
No momento estamos fora do horário de atendimento. Este pedido não foi registrado. Quando reabrirmos, posso conferir os itens e o preço de novo.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

## 19 — Integridade com reenvio da confirmação

Cenário conversation-0097.

### Anterior

**Cliente**  Quero 2 refrigerantes.

**Orion**

~~~text
Você prefere receber em casa ou retirar no local?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 197, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Refrigerante de guaraná 2 L — R$ 17,20

👤 *Nome:* Dora Jh Simulada

📍 *Entrega:* Rua das Flores, 197, Centro, Campo Grande/MS
Taxa: R$ 4,50

💰 *Total: R$ 21,70*
Pagamento: Pix manual

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 29C5785B registrado!*

Total: *R$ 21,70*

Obrigada! 😊

Chave Pix deste pedido: recebimento-bairros@orion.invalid
Titular: Distribuidora sintética bairros
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido 29C5785B registrado!*

Total: *R$ 21,70*

Obrigada! 😊

Chave Pix deste pedido: recebimento-bairros@orion.invalid
Titular: Distribuidora sintética bairros
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

### Candidata

**Cliente**  Quero 2 refrigerantes.

**Orion**

~~~text
Você prefere receber em casa ou retirar no local?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 197, Centro, Campo Grande, MS

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Pix

**Orion**

~~~text
📝 *Seu pedido*

• 2 × Refrigerante de guaraná 2 L — R$ 17,20

👤 *Nome:* Dora Jh Simulada

📍 *Entrega:* Rua das Flores, 197, Centro, Campo Grande/MS
Taxa de entrega: R$ 4,50

💰 *Total: R$ 21,70*
Pagamento: Pix manual

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido B6C58D57 registrado!*

Total: *R$ 21,70*

Obrigada! 😊

Chave Pix deste pedido: recebimento-bairros@orion.invalid
Titular: Distribuidora sintética bairros
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
✅ *Pedido B6C58D57 registrado!*

Total: *R$ 21,70*

Obrigada! 😊

Chave Pix deste pedido: recebimento-bairros@orion.invalid
Titular: Distribuidora sintética bairros
Confira o destinatário antes de pagar. A loja verifica o crédito no extrato.
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 1.

## 20 — Cobertura e mudança na área de entrega

Cenário conversation-0127.

### Anterior

**Cliente**  Quero 3 águas de 20 litros.

**Orion**

~~~text
Anotei *3 × Água mineral 20 L*. Qual é o seu nome?
~~~

**Cliente**  Aline Bch Simulada

**Orion**

~~~text
Você prefere receber em casa ou retirar no local?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 227, Centro, Campo Grande, MS

**Orion**

~~~text
Para 3 × Água mineral 20 L, você tem os 3 vasilhames vazios correspondentes para devolver na troca?
~~~

**Cliente**  Sim, tenho os 3 vazios para trocar

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Dinheiro, sem troco

**Orion**

~~~text
📝 *Seu pedido*

• 3 × Água mineral 20 L — R$ 43,80

👤 *Nome:* Aline Bch Simulada

📍 *Entrega:* Rua das Flores, 227, Centro, Campo Grande/MS
Taxa: R$ 4,50

💰 *Total: R$ 48,30*
Pagamento: dinheiro
Com devolução dos vasilhames vazios.

Está tudo certinho? 😊
Responda *CONFIRMO* para registrar o pedido ou *NÃO* para cancelar o resumo.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
Esse bairro fica fora da nossa área de entrega. Quer usar outro endereço para este pedido?
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

### Candidata

**Cliente**  Quero 3 águas de 20 litros.

**Orion**

~~~text
Anotei *3 × Água mineral 20 L*. Qual é o seu nome?
~~~

**Cliente**  Aline Bch Simulada

**Orion**

~~~text
Você prefere receber em casa ou retirar no local?
~~~

**Cliente**  Entrega em casa

**Orion**

~~~text
Para onde vai a entrega? Pode começar pela rua e o número.
~~~

**Cliente**  Rua das Flores, 227, Centro, Campo Grande, MS

**Orion**

~~~text
Para 3 × Água mineral 20 L, você tem os 3 vasilhames vazios correspondentes para devolver na troca?
~~~

**Cliente**  Sim, tenho os 3 vazios para trocar

**Orion**

~~~text
💳 Como prefere pagar?

• Dinheiro
• Pix manual
• Cartão de débito
~~~

**Cliente**  Dinheiro, sem troco

**Orion**

~~~text
📝 *Seu pedido*

• 3 × Água mineral 20 L — R$ 43,80

👤 *Nome:* Aline Bch Simulada

📍 *Entrega:* Rua das Flores, 227, Centro, Campo Grande/MS
Taxa de entrega: R$ 4,50

💰 *Total: R$ 48,30*
Pagamento: dinheiro
Com devolução dos vasilhames vazios.

Está tudo certo com o pedido?
Para confirmar, pode dizer *sim* ou *pode confirmar*. Se quiser mudar algo ou cancelar, é só me dizer.
~~~

**Cliente**  Confirmo

**Orion**

~~~text
Esse bairro fica fora da nossa área de entrega. Quer usar outro endereço para este pedido?
~~~

Pedidos observados ao fim do cenário, antes da reversão do teste: 0.

O áudio, a localização e a renderização nativa do WhatsApp são avaliados em fluxos próprios. Esta comparação registra as conversas de texto reproduzidas nas duas revisões.
