# Referências e decisões do piloto fiscal de MS

Consulta de 29 de novembro de 2026. Versão de schema, implantação no autorizador e credenciamento do estabelecimento são controles independentes. O avanço de uma etapa exige evidência para aquele modelo, ambiente e UF.

## Matriz de compatibilidade

| UF e modelo | Autorizador investigado | Leiaute do pacote local | Evidência local | Homologação oficial e produção Orion |
| --- | --- | --- | --- | --- |
| MS · NF-e 55 | SEFAZ MS | 4.00 · PL_010h | Consulta e lote síncrono, assinatura de venda, NF-e processada sintética, DANFE A4 e recuperação de protocolo | Pendentes |
| MS · NFC-e 65 | SEFAZ MS, domínio próprio da NFC-e | 4.00 · PL_010h | Consulta e lote síncrono, QR online v3 e DANFE em 58/80 mm, com certificado sintético | Pendentes. Verificar o serviço estadual, consulta do QR e credenciamento do emitente |
| MS · CT-e 57 | SEFAZ MS | 4.00 · PL_CTe_400_RTC | XML de status e consulta | Pendentes. O pacote mantido pela comunidade requer comparação com os pacotes recentes do portal |
| MS · MDF-e 58 | SVRS | 3.00 · PL_MDFe_300b | XML de status e consulta | Pendentes. Vincular viagem e documentos, validar frota própria, contratada e eventos |
| Outras UFs | Definir por modelo e serviços na UF | Sem versão homologada pela Orion | Nenhuma transmissão autorizada | Desabilitadas |

A NT 2025.002 v1.53 aparece no portal NF-e. O portal CT-e já apresenta schemas da NT 2026.005. O catálogo oficial de classificação tributária tem versões próprias. Cada atualização requer comparação do pacote, casos de teste por data de vigência e verificação da data de implantação em cada ambiente. Arquivar os XMLs e o pacote usado à época. [NF-e](https://dfe-portal.svrs.rs.gov.br/NFe/Documentos) · [CT-e](https://dfe-portal.svrs.rs.gov.br/CTe/Documentos) · [MDF-e](https://dfe-portal.svrs.rs.gov.br/MDFE/Documentos) · [Conformidade Fácil](https://dfe-portal.svrs.rs.gov.br/Cff/Documentos)

O portal estadual reúne os fluxos de credenciamento. Registrar habilitação, ambiente, credenciais aplicáveis e estabelecimento separadamente. Para MDF-e a SEFAZ MS indica credenciamento NF-e ou CT-e. Antes da liberação devem ser confrontadas a operação interestadual ou intermunicipal, a prestação a terceiros e as dispensas aplicáveis. Entregar um único pedido não encerra uma viagem. [SEFAZ MS](https://www.sefaz.ms.gov.br/documentos-fiscais-eletronicos/) · [MDF-e em MS](https://www.sefaz.ms.gov.br/documentos-fiscais-eletronicos/mdf-e/) · [Serviços nacionais de NFC-e](https://dfe-portal.svrs.rs.gov.br/NFCE/Servicos)

## Tributação e transporte

O algoritmo alfanumérico do CNPJ mantém dois dígitos verificadores, com conversão do caractere pelo valor ASCII menos 48 e módulo 11. A identificação fiscal usa a forma canônica. Chave de acesso, CNPJ do emitente, destino e ambiente são conferidos separadamente na entrada. [Receita Federal](https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/acoes-e-programas/programas-e-atividades/cnpj-alfanumerico)

A reforma exige regras por data, natureza, regime e situação do item. A Receita disponibiliza a Calculadora de Tributos em modo offline com API interna e memória de cálculo. A versão observada na plataforma APR é de produção restrita. Avaliar execução privada do componente MIT, com entrada, resposta, versão, referências e testes de arredondamento por operação. Uma vinculação de perfil no catálogo ainda exige validação tributária. [Calculadora offline](https://piloto-cbs.tributos.gov.br/servico/calculadora-consumo/calculadora/calculadora-offline) · [Publicação da Receita](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/novembro/receita-federal-publica-primeiro-codigo-fonte-aberto-no-github-e-amplia-transparencia-da-reforma-tributaria)

GLP e GLGN exigem análise da incidência monofásica e das informações do combustível conforme o papel na cadeia. Cadastro do vasilhame e venda do conteúdo são fatos comerciais distintos. Mapear saída, retorno, devolução e remessa com o contador. Água e acessórios precisam de enquadramento próprio por item e operação. Não há alíquota padrão pré-aprovada na Orion. [Legislação de MS](https://aacpdappls.net.ms.gov.br/appls/legislacao/serc/legato.nsf/7382b3a89b695e7a04256b1f00725c1e/1da3f07acadda4c804258927004cd1b7) · [Documentação e tabelas NF-e](https://dfe-portal.svrs.rs.gov.br/NFe/Documentos)

O CIOT, o RNTRC e o vale-pedágio têm condições próprias. Identificar o contratante, transportador remunerado, veículo, percurso e documentos vinculados. Registrar a revisão das hipóteses aplicáveis antes de colocar campos obrigatórios na operação real. O credenciamento do PAA e o registro dos usuários no portal exigem atos específicos. A Orion não foi credenciada como PAA. A Nota Fiscal Fácil tem seus próprios emissores e regimes. [ANTT — CIOT](https://www.gov.br/antt/pt-br/assuntos/cargas/ciot-para-todos-1/codigo-identificador-da-operacao-de-transporte-ciot/) · [Vale-pedágio](https://www.gov.br/antt/pt-br/assuntos/cargas/vale-pedagio-obrigatorio/perguntas-frequentes-vpo) · [Credenciamento PAA](https://dfe-portal.svrs.rs.gov.br/DFE/Noticias/2961) · [Nota Fiscal Fácil](https://dfe-portal.svrs.rs.gov.br/NFF)

## Ferramentas e operação

| Tecnologia | Decisão técnica | Critério para ampliar uso |
| --- | --- | --- |
| NFePHP sped-nfe, sped-cte e sped-mdfe | Aproveitar os XSDs em commits rastreáveis. Licenças acompanham o pacote. As bibliotecas PHP e seus domínios de autorização evoluem separadamente | Validar pacote e WSDL do autorizador, exigências RTC, limites de lote e eventos |
| NFePHP sped-da | Alternativa de geração de documentos auxiliares em PHP com extensão DOM, GD, mbstring e bibliotecas de códigos de barras | Avaliar fidelidade térmica e A4 para os modelos e versões ativas |
| BrazilFiscalReport | Alternativa Python. Distribuição consultada 1.4.0, LGPL v3, acessível sem serviço externo. Prova local do DANFE 55 | Conferir PDF e campos contra a versão oficial antes de entregar saídas como autorizadas |
| ACBr / ACBrLib | Bibliotecas nativas integráveis a um processo Linux. Compilação, dependências, licenças dos módulos e distribuição de binários exigem validação própria | Medir memória e atualização de schemas se houver necessidade de substituir o adaptador |
| PyNFe | Alternativa Python LGPL. A descrição do projeto não comprova os quatro documentos e seus eventos atuais em MS | Validar cobertura por operação com casos reais de homologação |
| lxml / libxml2, cryptography e OpenSSL | XSD local sem rede, assinaturas com validação da referência, A1 protegido e cadeia ICP-Brasil administrada pela operação | Validar atualizações e revogação com acervo e credenciais legítimos |

[NFePHP — NF-e](https://github.com/nfephp-org/sped-nfe) · [CT-e](https://github.com/nfephp-org/sped-cte) · [MDF-e](https://github.com/nfephp-org/sped-mdfe) · [Auxiliares](https://github.com/nfephp-org/sped-da) · [BrazilFiscalReport](https://github.com/Engenere/BrazilFiscalReport) · [ACBrLib](https://acbr.sourceforge.io/ACBrLib/BemVindo.html) · [PyNFe](https://github.com/TadaSoftware/PyNFe) · [Cadeias ICP-Brasil](https://www.gov.br/iti/pt-br/assuntos/repositorio/certificados-das-acs-da-icp-brasil-arquivo-unico-compactado)

Os fluxos públicos de Bling, Olist, Omie, Conta Azul, vhsys e MarketUP identificam o fornecedor, associam itens, conferem quantidades e conciliam compras e títulos. A recepção fiscal preserva o original e identifica pendências. O lançamento financeiro e a contagem de estoque exigem uma operação comercial idempotente e auditável. A documentação de contingência da TecnoSpeed e as soluções de revenda servem de referência de fluxo comercial. O enquadramento legal e as hipóteses de contingência devem vir dos portais oficiais. [Bling](https://ajuda.bling.com.br/hc/pt-br/articles/360036460513-Como-importar-o-XML-de-nota-de-entrada) · [Olist](https://ajuda.olist.com/pt_BR/tipos-de-documentos-fiscais-e-suas-operacoes/notas-de-entrada) · [Omie](https://ajuda.omie.com.br/pt-BR/articles/1429543-associando-a-nf-e-do-fornecedor-com-um-pedido-de-compra) · [Conta Azul](https://ajuda.contaazul.com/hc/pt-br/articles/45313145363085-Compras-por-que-a-entrada-da-nota-n%C3%A3o-atualizou-o-estoque) · [vhsys](https://ajuda.vhsys.com.br/categorias/compras/entrada-de-mercadoria-importar-xml?asdcd=1747717390392) · [MarketUP](https://suporte.marketup.com/hc/pt-br/articles/203706505-FISCAL-Como-importar-uma-Nota-Fiscal-em-XML-de-Compra) · [TecnoSpeed](https://atendimento.tecnospeed.com.br/hc/pt-br/articles/22531993196567-Conting%C3%AAncias-por-Documento-e-Produto) · [NotaGás](https://www.notagas.com.br/)

## Capacidade e custo incremental

A primeira versão reaproveita a API e o PostgreSQL do Railway. Armazena o original de entrada no banco, limitado a 512 KiB por XML. O arquivo contábil é criado sob demanda com limite por exportação. Monitorar o volume de PostgreSQL antes de ampliar o piloto. A medição de 24 horas do serviço API antes da mudança apontou média de 0,022 vCPU e 0,519 GB de memória, com picos de 0,154 vCPU e 0,991 GB. Essa medição não prevê o custo de um worker emissor.

Cenário de dimensionamento, em GB decimais, para 300 documentos de 30 kB por empresa por mês. Supõe uma cópia principal e uma de backup, sem compactação. O acumulado de 60 meses é hipótese de capacidade e deve ser ajustado à obrigação de guarda aplicável. A coluna do bucket é um cenário de migração futura e considera o preço de US$ 0,015 por GB-mês e arredondamento do uso agregado previsto pelo provedor.

| Empresas | Documentos/mês | Dados gerados/mês | Duas cópias após 60 meses | Bucket/mês nesse volume |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 3.000 | 0,09 GB | 10,8 GB | US$ 0,17 |
| 100 | 30.000 | 0,90 GB | 108 GB | US$ 1,62 |
| 1.000 | 300.000 | 9,00 GB | 1.080 GB | US$ 16,20 |

A 1.000 documentos por empresa por mês, multiplicar a volumetria por 3,33. O cálculo exclui índices, eventos, bases de cálculo, WAL e múltiplos backups. Um processo que de fato consuma 0,05 vCPU e 0,15 GB médios acrescentaria aproximadamente US$ 2,50/mês nos preços de uso publicados. Cada GB de volume persistente soma US$ 0,15/mês antes de outros encargos. Certificados A1, segurança das chaves e manutenção legal têm orçamento próprio. O tráfego da API ao bucket pode gerar cobrança de saída. Nenhum serviço comercial ou novo recurso foi contratado nesta etapa. [Preços do Railway](https://docs.railway.com/pricing) · [Buckets](https://docs.railway.com/storage-buckets/billing)

O incremento RTC utiliza o código MIT do [repositório oficial da Receita Federal](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular/tree/0d4b073da96db8d015e50736d1552bbc7623224e). O pacote local contém 156 vínculos distintos de classificação, documento e vigência para os modelos 55, 65 e 57. A imagem da API incorpora apenas o catálogo comprimido, a licença e o cliente. O processo Java foi usado localmente na prova e na qualificação. A memória gerada identifica a versão do aplicativo e da base retornadas pela calculadora. Emissão real, enquadramento de GLP e integrações contábeis continuam exigindo validação própria.

O fluxo de eventos usa o serviço de recepção de eventos da SEFAZ MS, com XSD específico por modelo e evento. Foram consultados o [MOC do Portal Nacional](https://www.nfe.fazenda.gov.br/portal/exibirArquivo.aspx?AspxAutoDetectCookieSupport=1&conteudo=LrBx7WT9PuA%3D), a [orientação estadual para a NFC-e](https://www.sefaz.ms.gov.br/futura-mudanca-no-prazo-para-cancelamento-da-nfc-e-e-novo-evento-de-cancelamento-por-substituicao-da-nfc-e/) e a [orientação de cancelamento normal da NF-e](https://www.sefaz.ms.gov.br/prazo-para-cancelamento-de-nf-e-sera-de-24-horas-a-partir-de-2-de-janeiro-de-2012/). O relógio de cancelamento do piloto parte da data e hora da autorização original. O recibo do lote sozinho não permite declarar um evento registrado.

### Responsável técnico, CSC e GLP

A identificação da software house para o grupo infRespTec vem da operação da Orion, por ambiente, sem campos editáveis pelo comerciante. Os comunicados estaduais localizados exigem o CNPJ e o contato do desenvolvedor. O primeiro também distingue os campos de CSRT. Quando a operação configurar idCSRT e CSRT de homologação, a Orion calcula o hash previsto na NT sobre o segredo e a chave daquela venda. O cadastro comercial continua independente. Antes de liberar produção, conferir novamente o credenciamento e qualquer alteração da regra estadual. [Comunicado de MS](https://www.sefaz.ms.gov.br/obrigatoriedade-de-identificacao-do-responsavel-tecnico-2/) · [Campos do grupo ZD](https://www.sefaz.ms.gov.br/obrigatoriedade-de-identificacao-do-responsavel-tecnico/) · [NT 2018.005](https://www.nfe.fazenda.gov.br/portal/exibirArquivo.aspx?AspxAutoDetectCookieSupport=1&conteudo=URRwWd0zp2U%3D)

A NT 2025.001 apresenta o novo QR e as regras distintas do cenário offline. O piloto implementa apenas o QR online v3 de pessoa jurídica em homologação de MS. A presença de um caminho v3 não comprova dispensa geral de CSC para versões, UFs e modalidades diferentes. A autorização para comércio de GLP pode ser consultada na ANP. O código ANP do combustível e a autorização do revendedor identificam elementos distintos. Quando o perfil da variação especifica ANP, CEST, GTIN, unidade tributável ou origem, o XML revisado é comparado ao cadastro antes da reserva da série. A incidência por operação, a composição do combustível e o tratamento do vasilhame continuam sujeitos a enquadramento tributário. [NT do QR](https://www.nfe.fazenda.gov.br/Portal/exibirArquivo.aspx?AspxAutoDetectCookieSupport=1&conteudo=NvuzQGYd6E8%3D) · [Consulta de revendas](https://www.gov.br/anp/pt-br/assuntos/distribuicao-e-revenda/revendedor/consulta-revenda-glp-web)

### Ensaio local de capacidade da calculadora

O executável oficial 1.7.3, base V0074, foi aquecido antes das medições. Foram quatro requisições simultâneas no loopback, em uma JVM com heap máximo de 384 MiB. Cada requisição processou os quatro itens do exemplo oficial. Em todas as respostas, o quarto item apresentou a inconsistência intencional REG-011. Estes números descrevem apenas o conjunto de dados e o equipamento de teste. Eles não dimensionam o autorizador externo.

| Operações | Itens | Tempo total | Percentil 95 por operação |
| ---: | ---: | ---: | ---: |
| 10 | 40 | 0,10 s | 48,3 ms |
| 100 | 400 | 0,55 s | 34,8 ms |
| 1.000 | 4.000 | 2,84 s | 20,1 ms |

O pico residente do processo filho foi de aproximadamente 569 MiB. O JAR tem aproximadamente 88 MiB. Uma instância residente com recursos equivalentes teria custo de memória e CPU próprio. O caminho publicado consulta classificações localmente e não ativa esse custo fixo no Railway.

O portal da SVRS lista MDFeConsNaoEnc v3.00 em homologação. O MOC associa 111 à localização de manifestos abertos e 112 à pesquisa sem manifestos encontrados. A operação fechada da Orion consulta apenas o CNPJ comprovado pelo A1, valida os XMLs de pedido e resposta e confere o emitente de cada chave. Consulta e encerramento são operações independentes. [Serviços MDF-e da SVRS](https://dfe-portal.svrs.rs.gov.br/MDFE/Servicos) · [MOC MDF-e, projeto SPED](https://sped.rfb.gov.br/estatico/8A/16CC5375F0AC1A0B7666221FC2116325133C01/MOC_MDFe_VisaoGeral_v3.00a.pdf)
