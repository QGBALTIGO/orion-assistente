# Respostas do WhatsApp no Delivery

Em 29/11/2026, em Mato Grosso do Sul, a ponte recebeu mensagens privadas às 16h03 e 16h04. O registro das 16h04 apontou a conferência do destinatário antes do envio. O registro da versão anterior identificava a etapa e não especificava qual campo havia falhado.

## Endereço e recuperação

A ponte confirma o telefone em uma consulta nova ao WhatsApp. Quando a consulta omite o identificador privado (LID), uma mensagem direta recém-decriptada pode comprovar a associação com o telefone. A evidência pertence à mesma sessão, expira em cinco minutos e perde a validade se aparecer uma associação conflitante. A verificação da conta e dos aparelhos vinculados ocorre antes do envio. A Orion conserva os dados da sessão durante a recuperação.

O identificador da própria conta pode vir com o sufixo do aparelho, sem ele ou ausente. No último caso a ponte consulta o número da própria conta. O pacote da ponte corrige a composição do endereço no Baileys 6.7.24. A instalação recusa uma versão ou implementação diferente até que o trecho seja revisado.

O painel informa a última falha e mantém o estado do vínculo em separado. Uma nova resposta aceita pelo transporte para o contato da última falha libera o alerta. O registro de saúde fica cifrado junto à sessão. O sucesso de um autodiagnóstico ou de outra conversa preserva o alerta. Ao receber uma rejeição ou perder a confirmação depois do início da transmissão, a ponte conserva as regras existentes de recibo e repetição. A leitura da tela e o reinício do serviço não disparam reenvio em massa.

## Publicação e acompanhamento

A integração contínua constrói a API e a ponte a partir dos digests de produção indicados no workflow. Alterações simultâneas são preservadas por mesclagem de três vias. Conflitos interrompem a construção. A versão do SDK é conferida no build e o mesmo adaptador é exercitado com sessões criptográficas sintéticas.

Para conferir a publicação, compare os digests da API e da ponte no Railway com os pacotes validados. No primeiro vínculo restaurado a ponte registra o evento `recipient_routing_ready` com a revisão e o formato dos identificadores. `preparation_degraded` registra apenas uma categoria de diagnóstico, além dos identificadores técnicos do canal. `preparation_recovered` sinaliza uma nova resposta aceita pela ponte. A confirmação de entrega exige o recibo correspondente. Nenhum desses registros contém o telefone ou o conteúdo da conversa.

O rollback consiste em reaplicar a cada serviço afetado o seu digest anterior à publicação. As estruturas do PostgreSQL e os dados do WhatsApp são compatíveis entre as duas versões.

## Evidências internas

Os testes locais de 29/11/2026 passaram em 1.423 casos da ponte, 37 casos da interface de dispositivos, 18 casos da API de saúde e cinco cenários de integração com PostgreSQL e Redis. O teste de navegador executou 44 cenários no Chromium e no WebKit, incluindo sete larguras entre 320 e 1.440 px nos dois temas. Os dados e destinatários desses testes eram sintéticos. O primeiro build do painel encontrou incompatibilidade entre a versão fixada do Playwright e o novo runner Ubuntu 26.04. O workflow passou a usar Ubuntu 24.04.
