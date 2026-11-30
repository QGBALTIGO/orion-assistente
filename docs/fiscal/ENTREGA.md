# Orion Fiscal em Mato Grosso do Sul

## Diário de qualificação — 29 de novembro de 2026

A frente de código parte do commit de Relatórios 501c96c1. No início da qualificação, o domínio usava o proxy Vercel para a API da Railway no projeto Orion Gabi. O digest da API começava por 30f9545e, e o do worker por 4b979d2d. Os arquivos de Dashboard, CRM, Pedidos e Relatórios coincidiram com a versão do repositório. O pacote principal de JavaScript e a folha de estilos publicados continham alterações adicionais. A distribuição aplica somente os trechos modificados sobre a imagem anterior identificada por digest.

| Incremento | Implementação | Evidência ou dependência |
| --- | --- | --- |
| Estabelecimento fiscal, modelos habilitados, séries por ambiente e perfis por variação | Implementado | API e PostgreSQL 16 com registros sintéticos, gravação concorrente e isolamento de tenant |
| A1 e assinatura | Importação A1 com reautenticação, identificação de titular e cifra autenticada. Assinatura e verificação XML em processo separado da interface | AC privada de teste e certificados sintéticos. A cadeia ICP-Brasil e as chaves de produção têm de ser provisionadas de forma privada |
| Rascunho de venda | Ligação com pedido de balcão, PDV ou outro canal que use o mesmo pedido Delivery. Congela valores e itens | Oito requisições simultâneas criaram um registro e preservaram estoque e contas |
| Compras e contabilidade | Recepção de NF-e processada, verificação da assinatura do emitente, XSD, destino, chave e protocolo declarado. Original com SHA-256 e exportação ZIP por período | Cinco importações concorrentes preservaram um único original. A confirmação do protocolo pelo autorizador permanece pendente. A conferência comercial foi integrada no incremento de compras |
| Interface | Gestão → Fiscal para proprietários das empresas Delivery habilitadas. Usa navegação, filtros, campos, diálogos e cartões do painel | Chromium e WebKit em 320, 360, 390, 430, 768, 1024 e 1440 px. Ambos os temas. O teste visual usa dados sintéticos e respostas controladas |
| Comunicação oficial | Geração local de XML de consulta de status e de chave para os quatro modelos | Validação XSD offline. A consulta externa depende de A1 legítimo. Há um caminho interno de homologação 55/65 conforme descrito abaixo |
| Homologação interna de NF-e/NFC-e | Implementados assinatura de venda revisada, lote síncrono, consulta da mesma chave após reinício, protocolo vinculado ao digest e DANFE | Exercitados com respostas sintéticas e PostgreSQL. Emissão pública, tributação automática, contingência e eventos oficiais aguardam implementação ou validação |
| CT-e e MDF-e operacionais | Pendentes | Prestação de transporte, cargas, legislação aplicável, eventos, DACTE/DAMDFE e homologação por modelo |
| Distribuição por NSU, manifestação, papéis contábeis, segunda via pelo WhatsApp | Pendentes | Reaproveitar compras idempotentes, identidade dos clientes e o worker privado existente |
| Expansão para outras UFs, PAA e NFS-e | Fora do piloto habilitado | Matriz por UF e homologação específica |

### Implantação e reversão

O fluxo Orion Fiscal MS qualifica uma imagem nova sem tocar no worker, QR, Vercel ou banco de produção. O operador compara o digest ativo à base fixa imediatamente antes de promover a imagem. Se divergir, deve reaplicar e qualificar o incremento sobre a base nova. A migração usa bloqueio exclusivo e backup privado verificado. A chave de liberação do painel é ORION_FISCAL_WORKSPACE_ENABLED e o acesso obedece à lista Delivery existente. A transmissão fiscal real não possui caminho acessível pelo painel nesta versão.

O histórico alembic_fiscal_version mantém o marcador comercial exigido pela API e pelo worker. As revisões 0120_fiscal_workspace e 0121_fiscal_certificates são aditivas. Para reverter a interface, desligar a chave e restaurar a imagem anterior por digest. Não apagar arquivos, envelopes A1 ou dados fiscais. O downgrade das tabelas com dados é bloqueado. Validar saúde da API, Dashboard, Relatórios e disponibilidade do worker antes e depois da troca. O endpoint de saúde pública atesta apenas que a API atende.

Para reproduzir os XSDs, usar os três commits especificados em scripts/package_fiscal_schemas.py. O manifesto de arquivos e as licenças acompanham app/fiscal/resources/schemas.zip. Credenciais tributárias nunca integram as fixtures, o repositório ou as imagens.


### Evidências adicionadas

A API da Orion, o PostgreSQL e o Redis foram iniciados em ambiente isolado, com sessão HTTPS legítima de uma conta sintética. Chromium e WebKit salvaram o cadastro por meio do formulário real e confirmaram sua persistência após recarregar. Esse ensaio encontrou um problema que as respostas controladas do primeiro teste visual não capturavam. O diálogo desabilitava os controles durante o envio. Os editores fiscais passaram a usar a cópia dos campos que a Orion captura antes disso.

O cliente de consulta em homologação limita a comunicação a endereços fiscais predefinidos, usa TLS mútuo e aceita somente respostas compatíveis com a operação, ambiente e schema. O ensaio local empregou uma conexão TLS real com certificado de cliente sintético e uma resposta controlada. A conciliação de protocolo verifica a chave e o digest da NF-e original. Ainda falta testar o serviço fiscal externo com um A1 legítimo. O comando de operador é python -m scripts.fiscal_homologacao --modelo 55 --cnpj CNPJ --a1 CAMINHO_PRIVADO. A senha é solicitada no terminal, com eco desativado.

A prévia A4 de uma NF-e recebida é gerada sob demanda pelo BrazilFiscalReport, em processo com limites de recursos. Cada página informa que a autorização aguarda consulta. O teste lê o PDF com pypdf e verifica item e marca de conferência. Não há compartilhamento automático dessa prévia com o cliente.

### Publicação verificada da primeira versão

O commit 6d6b7df68be7034bb15e390d2efacfd2dd03a1ae passou no workflow [46288032260](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46288032260). A CI registrou 43 testes de backend, 70 verificações de componentes e 40 testes de navegador. A imagem da API promovida foi ghcr.io/qgbaltigo/orion-assistente-api@sha256:7c132c22fe1c3769421cf97929c63d3310dc65cc37eaff304b00fe233cd379cd. O deployment 9422db5c-b0bd-421a-baec-17fbadf8c78b atingiu SUCCESS no ambiente de produção. O pré-deploy confirmou 0119_delivery_invite_email no núcleo e 0121_fiscal_certificates na área fiscal.

No domínio orionagenda.pro, o teste verificou /health 200, /painel 200, a rota fiscal privada 401 sem login e o JavaScript fiscal com o SHA-256 esperado. Os conteúdos de Dashboard, CRM e Relatórios coincidiram byte a byte com a versão anterior. Somente a API mudou. A emissão pela SEFAZ permanece bloqueada. O cofre exige provisionamento de confiança ICP-Brasil e chaves antes de receber certificados de clientes.

### Entrada comercial conferida

A revisão 0122_fiscal_receipts registra o vínculo fiscal com a compra. A equipe confere os itens e confirma o recebimento físico. A Orion compara o CNPJ do fornecedor, unidades, quantidades inteiras, custos em centavos e total da nota com os lançamentos suportados. O estoque e o título aproveitam o fluxo transacional existente de compras. A política de custo mantém o custo de referência do catálogo e preserva o preço realizado na compra. XML de homologação não altera saldos. Quando é necessário ratear frete, tributos ou descontos, ou converter unidade e precisão, a pendência é apresentada antes do lançamento. A consulta do protocolo fiscal permanece independente.

O teste em PostgreSQL executou seis confirmações simultâneas e verificou uma compra, um título e uma única movimentação. Os testes em Chromium e WebKit usaram a sessão autenticada real, o cadastro, o upload do arquivo, a escolha da variação e a confirmação do recebimento. A restauração em banco limpo preservou o hash do XML, a revisão comercial, a revisão fiscal, as políticas de tenant e o bloqueio de leitura do envelope A1 pelo papel da API.

### Publicação verificada da conferência comercial

O commit dd697e00e44ad844992478eefe18342ae0334dee passou no [workflow 46291470144](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46291470144). Foram 44 testes de backend, 70 de componentes e 40 de navegador. O deployment de produção 1cd3f7c8-f369-403f-ab5b-864bbf3adbcf atingiu SUCCESS. Imagem ghcr.io/qgbaltigo/orion-assistente-api@sha256:ad833b1a54ad2b4b4886dbfceb4931d5cc6fc85e54adeb1ed71d240ed2707a56. O pré-deploy confirmou 0122_fiscal_receipts.

### Lote de homologação e recuperação de resposta perdida

A revisão 0123_fiscal_submission cria uma fila transacional e o histórico de evidências. No piloto, o operador autorizado pode preparar uma venda normal de MS no modelo 55 ou 65 com um XML tributário previamente revisado. Antes de reservar o próximo número, o serviço verifica assinatura, A1, estabelecimento, pedido atual, itens, perfil, unidade, preço, quantidade, total, série e ambiente. O banco preserva o XML e a chave originais. Uma falha de rede após o início de uma tentativa deixa o registro em situação incerta. Quem retoma o processamento consulta a mesma chave e confere o digest e o protocolo. Limites de tentativas, intervalos crescentes e revisão manual restringem novas consultas. O executor é acionado pelo comando de operação, sem criar um serviço pago ou expor a transmissão no painel.

Os testes usam certificados e respostas sintéticos. Cinco preparações concorrentes reservaram um número. Quatro operadores concorrentes enviaram o lote uma vez. Depois da perda da resposta, quatro novas execuções recuperaram o protocolo pela consulta da chave original. Uma alteração comercial ou um A1 diferente bloqueiam o envio. Há ensaio de XML processado, QR online v3, DANFE A4 e DANFE NFC-e em 58 mm e 80 mm com leitura do conteúdo e medida do papel. Não houve contato autorizado de um emitente real com o autorizador.

Para operar o piloto fechado, provisionar a cadeia ICP-Brasil confiável, autorizar a empresa na lista interna de homologação, configurar sua série, revisar a operação tributária e usar a subopção preparar ou processar de scripts.fiscal_homologacao. A opção padrão consulta apenas o status. A emissão em produção, contingência offline, eventos e distribuição por NSU continuam sem liberação. Para reverter mais de uma versão até a imagem comercial original, restaurar também o comando de pré-deploy original python -m scripts.backup_and_migrate_delivery. Preservar as tabelas e os backups.

### Publicação verificada do processamento em homologação

O [workflow 46293039945](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46293039945) qualificou c88f7eff35fb377d653823621025333f308e8ecd. A equipe de frota integrou esse commit como pai de 6cc47aec4fdb24dc4aeadc67adcefbdf1ba57bf6. O deployment b194ed23-abf3-4afa-ba9a-9c6830ea94e3 atingiu SUCCESS em produção com a imagem ghcr.io/qgbaltigo/orion-assistente-api@sha256:5e394e718a88c2922c113ba3a341b05fcd8424351a8bb9e32d562fa41d92a287. A revisão OCI, a migração fiscal 0123 e o marcador comercial 0119 foram conferidos. O código JavaScript fiscal servido no domínio tem SHA-256 começando por 84ded48e34148386. O domínio respondeu 200 para a saúde e o painel e 401 para a configuração fiscal sem autenticação. O painel de vendas só apresenta o protocolo de homologação quando os registros fiscais contêm a evidência correspondente.

### Consulta de classificação e memória de cálculo com a Receita

A versão 1.7.3 da calculadora oficial foi compilada com Java 25, banco SQLite V0074 gerado via Flyway e serviços limitados ao loopback em ambiente de teste. A Orion enviou o exemplo do repositório oficial ao executável local. Três itens voltaram com cálculo simulado e memória. O quarto recebeu a inconsistência prevista REG-011. A comparação com a API também verificou uma classificação aceita para NF-e e outra restrita a NFS-e. Para reproduzir, compilar o repositório identificado em scripts/package_fiscal_rtc.py e executar python -m scripts.verify_fiscal_rtc CAMINHO_DO_REPOSITORIO --java java. A prova usa dados públicos de demonstração, inclusive uma data futura. Esse resultado não aprova os produtos ou alíquotas de nenhuma empresa.

O painel permite conferir cClassTrib para IBS/CBS por data e modelo. A consulta usa um recorte local das tabelas oficiais, distribuído com a licença MIT. A consulta pode indicar ausência de enquadramento no catálogo selecionado. A decisão sobre o produto e a operação permanece com o responsável tributário. O comando python -m scripts.fiscal_rtc_simular OPERACAO.json MEMORIA.zip preserva bytes originais, memória, avisos, versões e hashes sem converter os valores financeiros para ponto flutuante. Esse comando exige a calculadora oficial local. A JVM não foi adicionada aos serviços permanentes do Railway. Revisões posteriores devem atualizar tabelas, matriz e testes em conjunto.

### Publicação da classificação tributária e comparação com a versão anterior

A CI [46295750098](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46295750098) aprovou o commit 1bac164a154e2929b858914aeecda60b6f97d022, incluindo 60 verificações no backend, 40 no navegador e o teste contra o programa Java oficial. O deployment 2a8ccee6-1f30-4365-89a1-6a2c82b5c4c7 atingiu SUCCESS em produção. A imagem foi ghcr.io/qgbaltigo/orion-assistente-api@sha256:396aed031d137fe7b93db843a40f25747b7ef105dee0695112c7abae25db226e. O JavaScript público coincidiu com o commit, com SHA-256 iniciando em 7afba73a16fc1713. A configuração fiscal exigiu login e o painel, a saúde, Dashboard, CRM e Relatórios responderam como esperado.

A suíte unitária integral local dessa versão registrou 9.743 aprovações, 111 falhas e um teste pulado. A repetição no commit integrado anterior, 6cc47aec, apresentou exatamente as mesmas 111 falhas, 9.742 aprovações e um teste pulado. Há verificações antigas de identidade, rotas do painel, assinatura e WhatsApp entre os casos que falham. A suíte completa continua com essas pendências. A regressão direcionada adicional passou em 296 casos. O percurso autenticado extenso de catálogo, clientes, recebimentos e relatórios passou depois de adequar os seletores aos controles da interface atual.

### Eventos fiscais de homologação

A revisão 0124_fiscal_sale_event preserva o pedido de evento assinado, a sequência, as consultas, o retorno e o XML processado. O piloto admite cancelamento normal de venda de homologação em NF-e/NFC-e e carta de correção em NF-e. A carta incorpora as condições do texto do XSD. O operador confirma o requisito sobre circulação ou os limites legais da correção e informa o texto em arquivo privado. Campos, séries e certificados são conferidos por emitente. Documentos autorizados permanecem disponíveis em seu formato original. O PDF de uma venda com cancelamento registrado dá lugar ao XML original e ao evento registrado. A baixa de estoque e o financeiro permanecem sujeitos às operações comerciais correspondentes.

No fluxo fechado, preparar-evento reserva a sequência e processar-evento realiza uma única transmissão. Uma resposta perdida conduz à consulta da chave da venda. A Orion exige coincidência de assinatura, tipo de evento, sequência, ambiente, órgão e protocolo antes de exibir o registro confirmado. Um evento recebido sem vínculo com o documento não marca o cancelamento. O escopo atual usa apenas o ambiente 2 e chaves numéricas admitidas pelo leiaute de eventos qualificado. Eventos de substituição e fora do prazo normal exigem implementação e validação específicas. A homologação oficial permanece pendente.

Para reverter a aplicação mantendo uma revisão fiscal aditiva mais nova, apontar a API ao digest imediatamente anterior já qualificado e usar no pré-deploy seu comando de auditoria comercial python -m scripts.backup_and_migrate_delivery --audit. Conferir o estado do esquema fiscal e de frota antes e depois. Repor scripts.fiscal_migrations ao promover uma imagem compatível. Em nenhuma dessas operações rebaixar as tabelas com documentos.

### Condições de liberação por operação

| Frente | Disponibilidade neste piloto | Critério para operar com valor fiscal |
| --- | --- | --- |
| Recebimento de NF-e do fornecedor | XML original e hash, conferência por itens, compra e título, exportação e prévia | Confirmar o protocolo por canal oficial para afirmar autorização. O recebimento físico tem confirmação própria |
| Venda NF-e e NFC-e | Rascunho do pedido, XML tributário revisado, assinatura e comunicação internas de homologação | Emitente habilitado em MS, A1 e cadeia ICP-Brasil privados, cadastro da software house, numeração e operação revisadas, homologação ponta a ponta e liberação por modelo |
| Eventos de venda | Cancelamento normal para 55/65 e CC-e para 55 no executor fechado. Armazena o retorno e concilia após falha | Confirmar homologação com o autorizador estadual, documentação operacional e procedimentos de exceção. Inutilização, cancelamento por substituição e contingência têm critérios próprios |
| CT-e e MDF-e | Consulta de status e situação preparada por modelo. A seleção de CT-e exige serviço de transporte para terceiros | Implementar prestação ou viagem, relações com documentos autorizados, modal rodoviário, renderização de DACTE/DAMDFE e eventos. Homologar separadamente. Frota isolada da emissão |
| Tributação | Classificação oficial por data e modelo, ensaio com a calculadora da Receita e memória. Sem alíquota presumida por nicho | Configurar naturezas e regras aprovadas por regime/operação. Validar ICMS monofásico, IPI, PIS/COFINS, ST, IBS/CBS/IS e exceções pertinentes à empresa |
| WhatsApp e contabilidade | Pedido de origem WhatsApp usa o mesmo rascunho. O proprietário exporta XML recebido | Implementar segunda via autorizada com identificação do cliente, papéis próprios de contador e operador, distribuição por NSU, manifestação e exportação completa por evento |
| Contingência, outras UFs e PAA | Desabilitados | Condições legais e técnicas, prazos e homologação para cada autorizador. Verificar credenciamento próprio no caso de PAA |

A proteção adicional do emissor exige ORION_FISCAL_TECHNICAL_CONTACT_MS na operação privada com os quatro campos de contato da software house. ORION_FISCAL_CSRT_ID_MS_HOMOLOGATION e ORION_FISCAL_CSRT_MS_HOMOLOGATION formam o par opcional, quando provisionado para aquele ambiente. A chave bruta não vai para o XML, para o painel ou para os registros de auditoria. Somente uma venda compatível com o cadastro corporativo pode entrar na fila de homologação.

### Pacote de homologação e verificações de entrega

Na aba Documentos, a ação **Exportar homologação** baixa os XMLs de venda e eventos registrados, os respectivos protocolos e um índice JSON com os hashes SHA-256. O período usa a data em que a Orion arquivou cada confirmação, no fuso da empresa. Um evento posterior pode constar no período mesmo quando a venda foi autorizada antes. O ZIP é privado, auditado e limitado a 31 dias, 250 registros e 12 MiB. O pacote comercial de XMLs recebidos tem seu próprio botão na aba Recebidos.

A janela de detalhes mostra a chave de 44 posições sem cortar dígitos em 320 px. No documento cancelado de homologação, ela identifica a situação e oferece o XML original e o evento correspondente. O teste de navegador mede o conteúdo e a largura do diálogo e confere os destinos de download. No PDF de NFC-e, um decodificador ZXing independente recuperou o endereço esperado do QR v3 em imagens rasterizadas das duas larguras, 58 mm e 80 mm.

No mesmo ambiente de teste limpo, a suíte unitária integral anterior ao Fiscal registrou 9.705 aprovações, 112 falhas e 3 casos pulados. Na revisão 6b36f443, foram 9.749 aprovações, exatamente os mesmos 112 identificadores de falha e 3 casos pulados. A diferença em relação à medição anterior de 111 falhas decorre do ambiente da execução. Isso não constitui homologação fiscal nem aprovação integral da suíte histórica. A restauração do backup de teste recuperou os bytes do XML, as revisões independentes do banco, o isolamento por empresa e as permissões do cofre.

### Consulta de MDF-e não encerrados

A revisão 0125_fiscal_open_mdfe arquiva as solicitações e os retornos da consulta de homologação da SVRS por estabelecimento. O operador usa a ação manifestos-abertos do comando scripts.fiscal_homologacao com modelo 58, empresa e A1 correspondente. A empresa deve ter selecionado MDF-e e estar na lista privada do piloto de MS. O painel apresenta o horário da consulta e, diante de uma resposta válida, a quantidade, as chaves e os protocolos. O histórico permanece independente da entrega dos pedidos.

Antes de acessar o autorizador, a operação reserva a consulta no PostgreSQL. No piloto há um intervalo de uma hora por estabelecimento. Perda de resposta, rejeição e ausência de registros são estados distintos. Em um teste com quatro operadores simultâneos houve uma chamada ao autorizador controlado. Outro teste perdeu a conexão e manteve a quantidade desconhecida. O contrato XSD, o isolamento por empresa e a visualização das chaves no celular também foram exercitados. As chamadas com certificado real e o encerramento de uma viagem seguem pendentes.

A publicação do rastreamento de entregadores e da loja usou a revisão 2ead8865 às 15h17 em MS. O commit de integração fiscal 4dbc96b3 incorpora os dois históricos. O empacotamento fiscal parte da própria imagem de rastreamento, sha256:6a252cd24983b5e510f4860e582f1b8b4372da891086d6399174f390c4d52403.

### Preparação fiscal conferida no pedido e no PDV

O ponto de entrada **Documento fiscal** passou a executar uma conferência somente leitura antes de criar o rascunho. Como balcão, PDV, loja e WhatsApp convergem no pedido comercial da Orion, a mesma conferência identifica o canal, a modalidade e a revisão da venda sem duplicar o fluxo. Ela bloqueia a preparação quando o pedido está em estado incompatível, não possui itens, contém variação sem perfil fiscal revisado, não habilitou o modelo ou não tem série de homologação. A resposta informa cada pendência por modelo; não escolhe tributação, CFOP, CST ou alíquota por inferência.

O rascunho continua idempotente e imutável. Uma nova solicitação para o mesmo modelo e revisão devolve o registro existente, enquanto outra versão ou modelo é recusado. A conferência não movimenta estoque, não cria receita, não reserva numeração e mantém produção desabilitada. A tela móvel mostra somente os modelos prontos e lembra que a tributação da operação ainda exige revisão responsável antes da assinatura.

O pacote desta etapa foi construído sobre a imagem ativa `sha256:d4f14e315c4a34a49816d36b448b12f5f328c62cf81c15aff2240f8adceb9800`, cuja revisão OCI é `69e6c3952570a7a2773cc652c00a5475aa7d941e`. A imagem contém as camadas fiscais anteriores e as mudanças comerciais concorrentes.

A CI [46421355280](https://github.com/QGBALTIGO/orion-assistente/actions/runs/46421355280) qualificou o commit `35b709e9fcc311fc97701a63eb6da3d9853c8596`: 72 verificações no PostgreSQL 16 e backend, 40 verificações em Chromium e WebKit nas larguras e temas da matriz e o ensaio com a Calculadora de Tributos da Receita, versão 1.7.3/tabela V0074. A imagem candidata imutável foi `ghcr.io/qgbaltigo/orion-assistente-api@sha256:2c760f3f1a6c14b77c62aff921cf0a9267e35dc3863103d7fbd928e14a692f88`.

A aplicação antecipada do PR preservou as mudanças concorrentes e gerou a imagem integrada ativa `ghcr.io/qgbaltigo/orion-assistente-api@sha256:907b24a73774f7843f77fe8f9262cd5b8134a10b45e861ce9cb4b2a4a9d0130c`. O deployment Railway `21a2bfcb-8087-4797-a17e-79d7aaa2d949` atingiu `SUCCESS`; o pré-deploy confirmou `core=0119_delivery_invite_email` e `fiscal=0125_fiscal_open_mdfe`, e o healthcheck terminou com sucesso. Em 30/11/2026, a saúde respondeu 200 tanto no domínio Railway quanto em `orionagenda.pro`. O ativo público `/panel-assets/orion-fiscal.js` apresentou SHA-256 `6cfd03efe7786aeee6350a21029d37b0dee49449a1c58fddc9f180d0d0492528`, contém a conferência e a recuperação do rascunho existente, e a rota de conferência devolveu 401 sem sessão, confirmando que está publicada e protegida. O worker permaneceu em `SUCCESS`; a ponte do WhatsApp também permaneceu operacional em sua publicação concorrente.

Essa evidência é de teste interno e publicação do preparo. Não constitui homologação oficial da SEFAZ, não libera produção e não autoriza tributação por inferência.
