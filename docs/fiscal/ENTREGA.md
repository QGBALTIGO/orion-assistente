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
| Comunicação oficial | Geração local de XML de consulta de status e de chave para os quatro modelos | Validação XSD offline. A emissão e a homologação externa seguem bloqueadas |
| Autorização NF-e/NFC-e, eventos, DANFE, QR, contingência e filas | Em desenvolvimento | Exigir perfis reais revisados, certificado e credenciamento do emitente, reconciliação e validação de cada operação |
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
