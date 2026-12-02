/* Orion management suite — framework-free, authenticated, tenant-scoped.
 * Integration: OrionSuite.mount({request(path, method='GET', data), user:{role,name,email},
 * tenants:[{id,name,slug,timezone,role}], tenantId, openLegacy(page), onRouteChange(page),
 * businessContextReady?, businessContextError?, logout()?}); sync after the account's business is verified.
 * Existing panel sections and IDs remain in the DOM. request must handle 204 as null.
 * Data lives on the server. No demonstration records, stored tokens, or third-party analytics.
 */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const paths = {
    deliveryPause:'M9 5H5v14h4zM19 5h-4v14h4z',
    deliveryReceipt:'M5 3l2 2 2-2 3 2 3-2 2 2 2-2v18l-2-2-2 2-3-2-3 2-2-2-2 2V3ZM8 9h8M8 13h8M8 17h5',
    deliveryTruck:'M3 5h12v13H9M3 5v13h2M15 9h4l3 4v5h-2M15 18h1M9 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0ZM20 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z',
    deliveryVessel:'M9 3h6v3H9zM9 6v1l-2 2a4 4 0 0 0-2 3v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7a4 4 0 0 0-2-3l-2-2V6M5 13h14M5 17h14',
    deliveryStorefront:'M3 9l2-5h14l2 5v2a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0V9ZM3 9h18M5 14v7h14v-7M9 21v-5h6v5',
    deliveryDeferred:'M13 21H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h9l5 5v3M14 3v5h5M8 9h3M8 13h4M8 17h2M22 17a5 5 0 1 1-10 0 5 5 0 0 1 10 0ZM17 14v3l2 1',
    deliveryRoute:'M8 18h7a3.5 3.5 0 0 0 0-7H9a2.5 2.5 0 0 1 0-5h7M8 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM22 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
    menu:'M4 6h16M4 12h16M4 18h16', close:'m6 6 12 12M6 18 18 6',
    chevron:'m9 5 7 7-7 7', left:'m15 5-7 7 7 7', down:'m6 9 6 6 6-6',
    arrow:'M5 12h14m-5-5 5 5-5 5', external:'M15 3h6v6m0-6-9 9M9 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-4',
    dashboard:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
    home:'m3 10 9-7 9 7v10H3V10Zm6 10v-7h6v7',user:'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 21v-2a8 8 0 0 1 16 0v2',
    calendar:'M8 2v4m8-4v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z',
    calendarPlus:'M8 2v4m8-4v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm7 9v6m-3-3h6',
    repeat:'M17 2l4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 0 1-3 3H3',
    users:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
    userPlus:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M20 8v6m-3-3h6',
    scissors:'m14 14 7 7M21 3l-8 8M7.5 7.5l9 9',
    prosthesis:'M5 9 3.5 6.6a2 2 0 0 1 2.8-2.7l2.3 1.4 2.2-2a1.8 1.8 0 0 1 2.4 0l2.2 2 2.3-1.4a2 2 0 0 1 2.8 2.7L19 9l-.8 5H5.8L5 9Zm3 5v4.5L12 21l4-2.5V14M8 17h8',
    tooth:'M12 5C7 2 3 4 3 9c0 4 2 8 3.2 10.2.8 1.7 2.3 1.7 3 .1l2.1-5c.4-.8 1.1-.8 1.5 0l2 5c.7 1.6 2.2 1.6 3-.1C19 17 21 13 21 9c0-5-4-7-9-4Z',
    wallet:'M20 8V5a2 2 0 0 0-2-2H6a3 3 0 0 0 0 6h14v12H6a3 3 0 0 1-3-3V6m17 7h-4a2 2 0 0 0 0 4h4',
    chart:'M3 3v18h18M7 14l4-4 4 3 6-8',
    sparkles:'m12 3 2.8 6.2L21 12l-6.2 2.8L12 21l-2.8-6.2L3 12l6.2-2.8ZM20 2v4m-2-2h4',
    globe:'M2 12h20M12 2c3 3.5 4 7 4 10s-1 6.5-4 10c-3-3.5-4-7-4-10s1-6.5 4-10',
    gift:'M20 12v9H4v-9M2 7h20v5H2zM12 7v14m0-14H7.5A2.5 2.5 0 1 1 10 4.5L12 7Zm0 0h4.5A2.5 2.5 0 1 0 14 4.5L12 7Z',
    layers:'m12 3 9 5-9 5-9-5 9-5ZM3 12l9 5 9-5M3 17l9 5 9-5',
    bot:'M12 3v3.5M8 7h8a5 5 0 0 1 5 5v4a5 5 0 0 1-5 5H9l-4 2v-4.1A5 5 0 0 1 3 15V12a5 5 0 0 1 5-5ZM9 13h.01M15 13h.01M9 17c1.7 1.1 4.3 1.1 6 0',
    credit:'M2 8h20M4 3h16a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM6 16h3',
    settings:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm-2-6h4l1 3 3 1 3-1 2 4-2 2v3l2 2-2 4-3-1-3 1-1 3h-4l-1-3-3-1-3 1-2-4 2-2v-3l-2-2 2-4 3 1 3-1 1-3Z',
    phone:'M6 2h12v20H6zM10 5h4M11 19h2',
    chat:'M6 3h12a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3H8l-5 3V6a3 3 0 0 1 3-3ZM8 8h8M8 12h5',
    box:'m3 7 9-4 9 4-9 4-9-4Zm0 0v10l9 4 9-4V7M12 11v10M7.5 5l9 4',
    rocket:'M4 15 2 22l7-2M14 3c3-1 6-1 8-1 0 2 0 5-1 8l-9 9-7-7 9-9ZM5 12H2l3-7h7m0 14v3l7-3v-7',
    check:'m5 12 4 4L19 6', clock:'M12 6v6l4 2', search:'m21 21-4.3-4.3',
    bell:'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9ZM10 21h4',
    sun:'M12 2v2m0 16v2M2 12h2m16 0h2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42',
    moon:'M20.5 14.3A9 9 0 0 1 9.7 3.5 9 9 0 1 0 20.5 14.3Z',
    monitor:'M3 3h18v14H3zM8 21h8M12 17v4',
    list:'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
    plus:'M12 5v14M5 12h14', minus:'M5 12h14', edit:'m16 3 5 5L8 21H3v-5L16 3Zm-2 2 5 5',
    eye:'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    trash:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
    block:'m5 5 14 14', info:'M12 11v6M12 7h.01',
    download:'M12 3v12m-5-5 5 5 5-5M4 15v6h16v-6', upload:'M12 17V3m-5 5 5-5 5 5M4 15v6h16v-6',
    copy:'M9 9h12v12H9zM15 9V3H3v12h6',
    book:'M12 5c-3-2-6-2-10-2v16c4 0 7 0 10 2 3-2 6-2 10-2V3c-4 0-7 0-10 2Zm0 0v16',
    help:'M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3m.1 4h.01',
    target:'M12 12 21 3M16 3h5v5', lock:'M6 10h12v12H6zM8 10V6a4 4 0 0 1 8 0v4',
    link:'M10 13a5 5 0 0 0 7 .5l4-4a5 5 0 0 0-7-7l-2 2m2 6a5 5 0 0 0-7-.5l-4 4a5 5 0 0 0 7 7l2-2',
    refresh:'M20 11a8.1 8.1 0 0 0-15.5-2M4 4v5h5M4 13a8.1 8.1 0 0 0 15.5 2M20 20v-5h-5',
    flask:'M9 3h6M10 3v7l-5.4 8.5A2 2 0 0 0 6.3 22h11.4a2 2 0 0 0 1.7-3.5L14 10V3M8 15h8',
    fileCheck:'M5 3h9l5 5v13H5V3Zm9 0v5h5M8 15l3 3 5-5',
    activity:'M2 12h4l3-8 5 16 3-8h5',
    megaphone:'M3 10v4h4l13 5V5L7 10H3Zm4 4 1.8 7H12l-2.1-6',
    calendarClock:'M8 3v3m8-3v3M3 9h18M5 5h14a2 2 0 0 1 2 2v6M5 5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h7M18 15a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm0 2v2l1.5 1',
    broadcast:'M12 12v9M6.7 6.7a7.5 7.5 0 0 0 0 10.6M17.3 6.7a7.5 7.5 0 0 1 0 10.6M3.5 3.5a12 12 0 0 0 0 17M20.5 3.5a12 12 0 0 1 0 17M12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4',
    flame:'M12 22c4.6 0 8-3.4 8-7.7 0-3.2-1.7-5.3-4-7.8-.2 2.4-1.2 3.8-2.5 4.7C13.2 8 11.5 5 8 2c.1 4.1-1.8 6-3.3 8.5-.5 1-.7 2.3-.7 3.8C4 18.6 7.4 22 12 22ZM10 19c-1.4-1.3-1.4-3.1-.2-4.7l2.2-2.3c.2 1.3 1.2 2.1 1.9 3 1 1.5.2 3.6-1.9 4',
    shieldCheck:'m12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6l9-4ZM8 12l3 3 5-6',
    shieldAlert:'m12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6l9-4ZM12 8v5m0 3h.01',
    usersSearch:'M3 20v-1a4 4 0 0 1 4-4h4M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM17 12a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm3 7 2 2',
    badgeUser:'M4 4h16v16H4zM8 9a2 2 0 1 0 4 0 2 2 0 0 0-4 0ZM6.5 16a3.5 3.5 0 0 1 7 0M15 9h3M15 12h3',
    brain:'M12 6a4 4 0 0 0-7 2 3.5 3.5 0 0 0-.5 6A4 4 0 0 0 8 20h1.5A3 3 0 0 0 12 22M12 6a4 4 0 0 1 7 2 3.5 3.5 0 0 1 .5 6A4 4 0 0 1 16 20h-1.5A3 3 0 0 1 12 22V6M8 10v3m8-3v3',
    messages:'M4 4h12a2 2 0 0 1 2 2v9H8l-4 3V6a2 2 0 0 1 2-2ZM10 19h7l3 2V10a2 2 0 0 0-2-2M8 8h6m-6 4h4',
    building:'M4 21V4l8-2 8 2v17M2 21h20M8 7h1m6 0h1M8 11h1m6 0h1M8 15h1m6 0h1M10 21v-4h4v4',
    send:'m22 2-7 20-4-9-9-4 20-7ZM11 13 22 2', mail:'M3 5h18v14H3zM3 5l9 7 9-7', shield:'m12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6l9-4Z',
    more:'M5 12h.01M12 12h.01M19 12h.01', arrowDown:'M12 4v16m-5-5 5 5 5-5', arrowUp:'M12 20V4m-5 5 5-5 5 5',
    instagram:'M7 2h10a5 5 0 0 1 5 5v10a5 5 0 0 1-5 5H7a5 5 0 0 1-5-5V7a5 5 0 0 1 5-5Zm10 5h.01',
    logout:'M9 21H4V3h5m7 14 5-5-5-5M9 12h12',
  };
  const circles={users:'<circle cx="9" cy="7" r="4"/>',userPlus:'<circle cx="9" cy="7" r="4"/>',scissors:'<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/>',clock:'<circle cx="12" cy="12" r="10"/>',search:'<circle cx="10.5" cy="10.5" r="7.5"/>',sun:'<circle cx="12" cy="12" r="4"/>',info:'<circle cx="12" cy="12" r="10"/>',help:'<circle cx="12" cy="12" r="10"/>',globe:'<circle cx="12" cy="12" r="10"/>',block:'<circle cx="12" cy="12" r="10"/>',target:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/>',instagram:'<circle cx="12" cy="12" r="4"/>'};
  const icon = name => '<svg class="os-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'+(circles[name]||'')+'<path d="'+(paths[name]||paths.info)+'"/></svg>';
  const compactDisclosureSummary = label => '<summary><span class="os-detail-toggle-icon" aria-hidden="true">'+icon('plus')+icon('minus')+'</span><span>'+esc(label)+'</span></summary>';
  const dentalViews={
    clinica:{label:'Prontuários',tab:'anamnesis',tabs:['anamnesis','progress','consent','certificate','referral']},
    'planos-odonto':{label:'Planos de tratamento',tab:'treatment'},
    'jornada-odonto':{label:'Jornada do paciente',journey:true},
    'odontograma-odonto':{label:'Odontograma',tab:'odontogram'},
    'periodontia-odonto':{label:'Periodontia',tab:'periodontal'},
    'exames-odonto':{label:'Exames e imagens',tab:'exams',tabs:['exams','exam_note']},
    'orcamentos-odonto':{label:'Orçamentos',tab:'budget'},
    'proteses-odonto':{label:'Prótese e laboratório',prostheses:true},
    'consultorios-odonto':{label:'Consultórios',rooms:true},
    'estoque-odonto':{label:'Estoque',stock:true},
    'convenios-odonto':{label:'Convênios',tab:'insurance',insurance:true}
  };
  const dentalNavigation=[
    ['Gestão',[['dashboard','dashboard'],['agenda','calendar'],['pacientes-odonto','users'],['funcionarios','badgeUser']]],
    ['Odontologia',[['clinica','fileCheck'],['jornada-odonto','activity'],['planos-odonto','layers'],['odontograma-odonto','tooth'],
      ['periodontia-odonto','activity'],['exames-odonto','fileCheck'],['servicos','tooth'],['proteses-odonto','prosthesis']]],
    ['Atendimento',[['inbox','chat'],['site','globe']]],
    ['Financeiro',[['financeiro','wallet'],['orcamentos-odonto','credit'],['convenios-odonto','shield'],['desempenho','chart']]],
    ['Administração',[['consultorios-odonto','building'],['estoque-odonto','box'],['ajustes-odonto','settings']]],
  ];
  const dentalTabRoutes={anamnesis:'clinica',treatment:'planos-odonto',odontogram:'odontograma-odonto',
    periodontal:'periodontia-odonto',exams:'exames-odonto',budget:'orcamentos-odonto',insurance:'convenios-odonto'};
  const routeNames={'verificador-numeros':'Verificador de números WhatsApp','link-whatsapp':'Link e QR do WhatsApp',contatos:'Contatos','grupos-contatos':'Grupos de Contatos',...Object.fromEntries(Object.entries(dentalViews).map(([route,{label}])=>[route,label])),dispositivos:'Dispositivos',chatbot:'Chatbot','testar-chatbot':'Testar Chatbot',templates:'Templates','mensagens-enviadas':'Mensagens Enviadas',diagnosticos:'Diagnósticos',campanhas:'Campanhas',programadas:'Mensagens Programadas',massa:'Mensagem em Massa','enviar-mensagem':'Enviar Mensagem',aquecimento:'Aquecimento','evitar-banimento':'Evitar Banimento','resolver-banimento':'Resolver Banimento','extrator-contatos':'Extrator de contatos de grupos','adicionar-ao-grupo':'Adicionar contatos ao grupo',inbox:'Central de atendimento',dashboard:'Dashboard',perfil:'Perfil',agenda:'Agenda',clientes:'Clientes','pacientes-odonto':'Pacientes','vendas-odonto':'Vendas','ajustes-odonto':'Ajustes da clínica',servicos:'Serviços',funcionarios:'Funcionários',financeiro:'Financeiro',desempenho:'Meu desempenho',marketing:'Marketing IA',site:'Meu site',fidelizacao:'Fidelização',consultor:'Consultor IA',plano:'Plano',configuracoes:'Configurações',novidades:'Novidades',ajuda:'Base de conhecimento',dispositivo:'Conectar WhatsApp',conversas:'Conversas',ai:'Testar atendimento',empresa:'Configurar atendimento',catalogo:'Catálogo e pedidos',cadastros:'Administração do atendimento',member:'Minha conta'};
  const affiliateNavigation=[
    ['Gestão',[['dashboard',routeNames.dashboard,'dashboard'],['afiliados-ofertas','Ofertas','box'],['afiliados-links','Encurtador de links','link']]],
    ['Publicação',[['afiliados-automacoes','Automações','repeat'],['afiliados-fila','Fila e histórico','fileCheck']]],
    ['Configuração',[['afiliados-plataformas','Plataformas','layers'],['afiliados-conexoes','Conexões e destinos','link'],['afiliados-templates','Templates','list']]],
  ];
  const barbershopNavigation=[
    ['Gestão',[['dashboard','dashboard'],['agenda','calendar'],['clientes','users'],['servicos','scissors'],['funcionarios','badgeUser']]],
    ['Atendimento',[['inbox','chat'],['site','globe']]],
    ['Financeiro',[['financeiro','wallet'],['desempenho','chart']]],
    ['Crescimento',[['marketing','sparkles'],['fidelizacao','gift'],['consultor','brain']]],
    ['Administração',[['plano','credit'],['configuracoes','settings']]],
  ];
  const affiliatePages=Object.fromEntries(affiliateNavigation.flatMap(([,items])=>items.map(([route])=>[route,route.replace(/^afiliados-/,'')])));
  const affiliateTitles=Object.fromEntries(affiliateNavigation.flatMap(([,items])=>items.map(([route,label])=>[route,label])));
  const routeAliases=new Map([['acelerar','dashboard']]);
  const deliveryDashboardRoute='dashboard-delivery';
  const deliveryCatalogRoute='produtos-delivery';
  const deliveryOrdersRoute='pedidos-delivery';
  const deliveryDispatchRoute='entregas-delivery';
  const deliveryContainersRoute='vasilhames-delivery';
  const deliveryCreditRoute='vendas-prazo-delivery';
  const deliveryFiscalRoute='fiscal-delivery';
  const deliveryReportRoute='relatorio-delivery';
  const deliveryFleetRoute='frota-delivery';
  const deliveryLogisticsRoute='logistica-delivery';
  const deliveryCouriersRoute='entregadores-delivery';
  const deliveryStoreRoute='loja-delivery';
  const deliveryWhatsAppRoute='whatsapp-delivery';
  routeNames[deliveryCatalogRoute]='Produtos e estoque';
  routeNames[deliveryOrdersRoute]='Pedidos';
  routeNames[deliveryDispatchRoute]='Entregas';
  routeNames[deliveryContainersRoute]='Vasilhames';
  routeNames[deliveryCreditRoute]='Vendas a prazo';
  routeNames[deliveryFiscalRoute]='Fiscal';
  routeNames[deliveryReportRoute]='Relatórios';
  routeNames[deliveryFleetRoute]='Controle de Frota';
  routeNames[deliveryLogisticsRoute]='Logística';
  routeNames[deliveryCouriersRoute]='Entregadores';
  routeNames[deliveryStoreRoute]='Loja rápida';
  routeNames[deliveryWhatsAppRoute]='Conectar WhatsApp';
  routeNames[deliveryDashboardRoute]='Dashboard';
  const deliveryRoutes=[deliveryFiscalRoute,deliveryDashboardRoute,deliveryCatalogRoute,deliveryOrdersRoute,deliveryDispatchRoute,deliveryContainersRoute,deliveryCreditRoute,deliveryReportRoute,deliveryFleetRoute,deliveryLogisticsRoute,deliveryCouriersRoute,deliveryStoreRoute,deliveryWhatsAppRoute];
  const mainNav=[['verificador-numeros','check'],['link-whatsapp','link'],['contatos','users'],['grupos-contatos','list'],['dispositivos','phone'],['chatbot','bot'],['testar-chatbot','flask'],['templates','layers'],['mensagens-enviadas','fileCheck'],['diagnosticos','activity'],['campanhas','megaphone'],['programadas','calendarClock'],['massa','broadcast'],['enviar-mensagem','send'],['aquecimento','flame'],['evitar-banimento','shieldCheck'],['resolver-banimento','shieldAlert'],['extrator-contatos','usersSearch'],['adicionar-ao-grupo','userPlus'],['dashboard','dashboard'],['agenda','calendar'],['clientes','users'],['clinica','tooth'],['pacientes-odonto','users'],['proteses-odonto','prosthesis'],['estoque-odonto','box'],['vendas-odonto','layers'],['ajustes-odonto','settings'],['inbox','chat'],['servicos','scissors'],['funcionarios','badgeUser'],['financeiro','wallet'],['desempenho','chart'],['marketing','sparkles'],['site','globe'],['fidelizacao','gift'],['consultor','brain'],['plano','credit'],['configuracoes','settings']];
  const subscriptionNavigation=[
    ['Gestão',['dashboard']],
    ['WhatsApp',['dispositivos','chatbot','testar-chatbot']],
    ['Mensagens',['enviar-mensagem','massa','programadas','campanhas','templates','mensagens-enviadas']],
    ['Público',['contatos','grupos-contatos']],
    ['Ferramentas',['extrator-contatos','adicionar-ao-grupo','verificador-numeros','link-whatsapp','aquecimento','evitar-banimento','resolver-banimento']],
    ['Administração',['diagnosticos']],
  ];
  const appShortcutChoices=[
    ['dashboard','dashboard',routeNames.dashboard],['agenda','calendar','Agenda'],['servicos','scissors','Serviços'],
    ['hours','clock','Horários'],['clientes','users','Clientes'],['financeiro','wallet','Financeiro'],
    ['inbox','chat','Conversas'],['funcionarios','badgeUser','Equipe'],['desempenho','chart','Desempenho'],
    ['site','globe','Meu site'],['fidelizacao','gift','Fidelização'],
    ['marketing','sparkles','Marketing'],['consultor','brain','Consultor IA'],
    ['chatbot','bot','Chatbot'],['templates','layers','Templates'],
    ['enviar-mensagem','send','Enviar mensagens'],['diagnosticos','activity','Diagnóstico'],
    ['dispositivos','phone','Dispositivos'],['testar-chatbot','flask','Testar chatbot'],
    ['mensagens-enviadas','fileCheck','Mensagens enviadas'],['campanhas','megaphone','Campanhas'],
    ['programadas','calendarClock','Programadas'],['massa','broadcast','Mensagem em massa'],
    ['extrator-contatos','usersSearch','Extrator de contatos'],['adicionar-ao-grupo','userPlus','Adicionar ao grupo'],
    ['verificador-numeros','check','Verificar números'],['link-whatsapp','link','Link do WhatsApp'],
    ['contatos','users','Contatos'],['grupos-contatos','list','Grupos de contatos'],
    ...affiliateNavigation.flatMap(([,items])=>items.filter(([route])=>route!=='dashboard')
      .map(([route,label,symbol])=>[route,symbol,label]))
  ];
  const appDefaultShortcuts=()=>affiliateWorkspace()?['dashboard','afiliados-ofertas','afiliados-automacoes','afiliados-fila']:subscriptionWorkspace()?
    ['chatbot','templates','enviar-mensagem','diagnosticos']:['dashboard','agenda','servicos','hours'];
  const appProfileShortcut=['perfil','user','Perfil'];
  const legacyPages=new Set(['dispositivo','conversas','ai','empresa','catalogo','cadastros','member']);
  // The original Orion operator console is restricted to the authenticated
  // platform administrator. Business owners use the regular workspace.
  const platformAdminOnlyPages=new Set(['conversas','ai','empresa','catalogo','cadastros']);
  const appPages=new Set([...Object.keys(routeNames),...Object.keys(affiliatePages),'afiliados-whatsapp',...routeAliases.keys()]);
  const routeFeatures={'verificador-numeros':'number_check.manage','link-whatsapp':'whatsapp_link.manage',contatos:'audience.manage','grupos-contatos':'audience.manage',dispositivos:'devices.manage',chatbot:'account.manage','testar-chatbot':'chatbot.manage',templates:'templates.manage','mensagens-enviadas':'sent_messages.manage',diagnosticos:'diagnostics.manage',campanhas:'campaigns.manage',programadas:'scheduled_messages.manage',massa:'bulk_messages.manage','enviar-mensagem':'direct_messages.manage',aquecimento:'whatsapp_guidance.view','evitar-banimento':'whatsapp_guidance.view','resolver-banimento':'whatsapp_guidance.view','extrator-contatos':'group_contacts.manage','adicionar-ao-grupo':'group_add.manage',dashboard:'dashboard.basic',agenda:'agenda.manage',clientes:'clients.manage',clinica:'clients.manage','pacientes-odonto':'clients.manage','proteses-odonto':'clients.manage','estoque-odonto':'clients.manage',inbox:'conversations.manual',servicos:'services.manage',funcionarios:'professionals.manage',financeiro:'finance.basic',desempenho:'performance.advanced',marketing:'marketing.ai',site:'site.manage',fidelizacao:'loyalty.manage',consultor:'consultant.ai',configuracoes:'settings.manage'};
  const platformWorkspace=()=>state.bridge.user?.role==='admin'&&!state.bridge.user?.maintenance?.active;
  const subscriptionRoutes=new Set(['dashboard','novidades','ajuda','member']);
  const workspaceProfile=()=>platformWorkspace()?'standard':state.workspaceProfile||tenant()?.workspace_profile||null;
  const subscriptionWorkspace=()=>workspaceProfile()==='subscription_services';
  const affiliateWorkspace=()=>workspaceProfile()==='affiliate';
  const deliveryPreview=()=>state.bridge.user?.role==='member'&&!state.bridge.user?.maintenance?.active&&
    state.entitlements?.delivery_catalog_preview===true;
  const affiliateOwner=()=>state.bridge.user?.role==='member'&&!state.bridge.user?.maintenance?.active&&tenant()?.role==='owner'&&tenant()?.status==='active';
  const affiliatePanelRoute=route=>affiliateWorkspace()&&affiliateOwner()&&Object.hasOwn(affiliatePages,route);
  const affiliateDevices=()=>affiliateWorkspace()&&affiliateOwner()&&permitted('devices.manage');
  // A niche comes from the server's verified entitlement, never from a URL or storage.
  const dentalWorkspace=()=>!platformWorkspace()&&!subscriptionWorkspace()&&state.entitlements?.business_niche==='odontologia';
  function barbershopHomeEligible(){
    const plan=state.entitlements;
    if(!plan||plan.workspace_profile!=='standard'||subscriptionWorkspace())return false;
    // The standard workspace uses App layout eligibility to identify barbershops on legacy responses.
    return plan.business_niche==null?plan.layout_modes?.includes('app')===true:plan.business_niche==='barbearia';
  }
  const homePreviewEnabled=()=>platformWorkspace()||barbershopHomeEligible();
  const dedicatedPatients=()=>dentalWorkspace()&&state.entitlements?.dental_clinical_enabled===true;
  const routeLabel=route=>route==='dashboard'?routeNames.dashboard:route==='afiliados-whatsapp'?'Conectar WhatsApp':affiliateWorkspace()&&affiliateTitles[route]?affiliateTitles[route]:dentalWorkspace()?({clientes:dedicatedPatients()?'Contatos da agenda':'Pacientes',servicos:'Procedimentos',funcionarios:'Profissionais',desempenho:'Relatórios',inbox:'Conversas',site:'Agendamento online'})[route]||routeNames[route]:routeNames[route];
  const fallbackRoute=()=>{
    if(deliveryPreview())return deliveryDashboardRoute;
    return affiliateWorkspace()||subscriptionWorkspace()||dentalWorkspace()&&permitted('dashboard.basic')?'dashboard':'plano';
  };
  const permitted=feature=>!feature||platformWorkspace()||(!affiliateWorkspace()||['account.manage','business.setup','devices.manage'].includes(feature))&&(!subscriptionWorkspace()||['account.manage','business.setup','devices.manage','chatbot.manage','templates.manage','sent_messages.manage','diagnostics.manage','campaigns.manage','scheduled_messages.manage','bulk_messages.manage','direct_messages.manage','whatsapp_guidance.view','group_contacts.manage','group_add.manage','number_check.manage','whatsapp_link.manage','audience.manage'].includes(feature))&&state.entitlements?.permissions?.[feature]===true;
  const routePermitted=route=>{
    if(route===deliveryWhatsAppRoute)return deliveryPreview()&&tenant()?.role==='owner'&&state.bridge.user?.role==='member'&&!state.bridge.user?.maintenance?.active&&permitted('devices.manage');
    if(route===deliveryFiscalRoute)return deliveryPreview()&&writable(true)&&state.entitlements?.fiscal_workspace===true;
    if(route===deliveryFleetRoute)return deliveryPreview()&&permitted('finance.basic');
    if(deliveryRoutes.includes(route))return deliveryPreview();
    if(affiliateWorkspace())return affiliatePanelRoute(route)||route==='afiliados-whatsapp'&&affiliateDevices()||['novidades','ajuda','member'].includes(route)||
      route==='configuracoes'&&permitted('account.manage')||route==='perfil'&&appLayoutEnabled();
    if(route.startsWith('afiliados-'))return false;
    return route==='vendas-odonto'?dentalSettingsAllowed():route==='ajustes-odonto'?dentalWorkspace():(Object.hasOwn(dentalViews,route)||route==='pacientes-odonto')?(dentalWorkspace()&&state.entitlements?.dental_clinical_enabled===true&&state.bridge.user?.role==='member'&&!state.bridge.user?.maintenance?.active&&['owner','editor'].includes(tenant()?.role)&&permitted('clients.manage')):route==='perfil'?appLayoutEnabled():['aquecimento','evitar-banimento','resolver-banimento','extrator-contatos','adicionar-ao-grupo','verificador-numeros','link-whatsapp','contatos','grupos-contatos'].includes(route)?(subscriptionWorkspace()&&tenant()?.role==='owner'&&tenant()?.status==='active'&&permitted(routeFeatures[route])):['dispositivos','chatbot','testar-chatbot','templates','mensagens-enviadas','diagnosticos','campanhas','programadas','massa','enviar-mensagem'].includes(route)?(subscriptionWorkspace()&&permitted(routeFeatures[route])):subscriptionWorkspace()?(route==='configuracoes'?permitted('account.manage'):subscriptionRoutes.has(route)):route==='configuracoes'?(permitted('settings.manage')||permitted('business.setup')||permitted('account.manage')):permitted(routeFeatures[route]);
  };
  const dentalSettingsAllowed=()=>dentalWorkspace()&&state.entitlements?.dental_clinical_enabled===true&&
    state.bridge.user?.role==='member'&&!state.bridge.user?.maintenance?.active&&tenant()?.role==='owner'&&permitted('settings.manage');
  const dentalReceptionEnabled=()=>dedicatedPatients()&&routePermitted('pacientes-odonto');
  const dentalReceptionRequest=(path,method='GET',data)=>request(apiPath('/dental/reception'+path),method,data);
  const settingsTabAllowed=tab=>affiliateWorkspace()?['appearance','account'].includes(tab):['dental-chairs','dental-intake','dental-sales-stages'].includes(tab)?dentalSettingsAllowed():subscriptionWorkspace()?['appearance','account'].includes(tab):tab==='finance'?permitted('finance.basic'):['appearance','account'].includes(tab)||tab==='general'?(tab!=='general'||permitted('business.setup')||permitted('settings.manage')):tab==='ai'?(permitted('marketing.ai')||permitted('consultant.ai')):tab==='whatsapp'?permitted('conversations.manual'):tab==='hours'?permitted('agenda.manage'):tab==='calendar'?permitted('calendar.manage'):tab==='notifications'?permitted('notifications.basic'):tab==='site-requests'?canManageSiteRequests():platformWorkspace();
  const atProfessionalLimit=()=>!platformWorkspace()&&Number.isInteger(state.entitlements?.limits?.max_professionals)&&Number(state.entitlements.limits.active_professionals)>=state.entitlements.limits.max_professionals;
  function featureForPath(path,method='GET',data){
    const suffix=path.split('/management/')[1]||'',resource=path.split('/api/v1/tenants/')[1]?.split('/')[1];
    if(/^plan-|^permissions(?:$|\?)/.test(suffix))return null;
    if(/^(performance)/.test(suffix))return 'performance.advanced';
    if(/^goals/.test(suffix))return 'goals.manage';
    if(/^finance\/(commissions|advances|settlements)/.test(suffix)||/^professionals\/commission-rules/.test(suffix)||/entry_type=commission_payment/.test(suffix))return 'commissions.advanced';
    if(/^finance\/dre/.test(suffix))return 'finance.advanced';
    if(/^finance/.test(suffix))return 'finance.basic';
    if(/^marketing\/(execution|consent|contact-pause|jobs|automations)(?:[/?]|$)/.test(suffix))return 'notifications.basic';
    if(/^marketing/.test(suffix))return 'marketing.campaigns';
    if(/^loyalty/.test(suffix))return 'loyalty.manage';
    if(/^coupons/.test(suffix))return 'coupons.manage';
    if(/^ai\/(consult|consultant)/.test(suffix))return 'consultant.ai';
    if(/^ai\/(campaign|marketing)/.test(suffix))return 'marketing.ai';
    if(/^ai\//.test(suffix))return permitted('marketing.ai')?'marketing.ai':'consultant.ai';
    if(resource==='dental')return 'clients.manage';
    if(/^customers/.test(suffix))return 'clients.manage';
    if(/^dashboard/.test(suffix))return 'dashboard.basic';
    if(/^professionals/.test(suffix)||resource==='professionals')return 'professionals.manage';
    if(/^service/.test(suffix)||['services','professional_services'].includes(resource))return 'services.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/number-check(?:[/?]|$)/.test(path))return 'number_check.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/whatsapp-link(?:[/?]|$)/.test(path))return 'whatsapp_link.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/audience(?:[/?]|$)/.test(path))return 'audience.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/devices(?:[/?]|$)/.test(path))return 'devices.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/group-add(?:[/?]|$)/.test(path))return 'group_add.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/group-contacts(?:[/?]|$)/.test(path))return 'group_contacts.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/direct-messages(?:[/?]|$)/.test(path))return 'direct_messages.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/bulk-messages(?:[/?]|$)/.test(path))return 'bulk_messages.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/scheduled-messages(?:[/?]|$)/.test(path))return 'scheduled_messages.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/campaigns(?:[/?]|$)/.test(path))return 'campaigns.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/diagnostics(?:[/?]|$)/.test(path))return 'diagnostics.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/sent-messages(?:[/?]|$)/.test(path))return 'sent_messages.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/templates(?:[/?]|$)/.test(path))return 'templates.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/chatbot-test(?:[/?]|$)/.test(path))return 'chatbot.manage';
    if(resource==='subscription-whatsapp'&&/\/subscription-whatsapp\/chatbot(?:[/?]|$)/.test(path))return method==='GET'||method==='POST'&&/\/chatbot\/exports$/.test(path)?'account.manage':'chatbot.manage';
    if(resource==='qr-channels')return data?.assistant_enabled===true?'reception.ai':'conversations.manual';
    if(/^inbox/.test(suffix))return 'conversations.manual';
    return null;
  }
  function dialogFeature(type){
    if(state.route==='dashboard'&&homePreviewEnabled()){
      if(type==='customer')return 'clients.manage';
      if(type.startsWith('appointment')||type==='fixed-client')return 'agenda.manage';
    }
    if(type.startsWith('dental-chair')||type==='dental-intake'||type==='dental-sales-stage'||type==='dental-sales-opportunity')return 'settings.manage';
    return /receipt/.test(type)?'finance.basic':type==='business-preferences'?'business.setup':/goal/.test(type)?'goals.manage':/campaign|marketing/.test(type)?'marketing.campaigns':/loyalty/.test(type)?'loyalty.manage':/coupon/.test(type)?'coupons.manage':/settlement|advance|commission/.test(type)?'commissions.advanced':/professional|hours/.test(type)?'professionals.manage':routeFeatures[state.route];
  }
  function applyPermissionDOM(){
    if(!state.mounted)return;
    document.querySelectorAll('[data-os-feature]').forEach(node=>{const allowed=permitted(node.dataset.osFeature);if(!allowed){if(node.dataset.osPlanHidden===undefined)node.dataset.osPlanHidden=String(node.hidden);node.hidden=true;}else if(node.dataset.osPlanHidden!==undefined){node.hidden=node.dataset.osPlanHidden==='true';delete node.dataset.osPlanHidden;}node.querySelectorAll('input,select,textarea,button').forEach(input=>{if(!allowed){if(input.dataset.osPlanDisabled===undefined)input.dataset.osPlanDisabled=String(input.disabled);input.disabled=true;}else if(input.dataset.osPlanDisabled!==undefined){input.disabled=input.dataset.osPlanDisabled==='true';delete input.dataset.osPlanDisabled;}});});
    document.querySelectorAll('[data-os-route]').forEach(node=>{if(!node.closest('#osNav'))node.hidden=!routePermitted(node.dataset.osRoute);});
    const fab=$('osConsultantFab');if(fab)fab.classList.toggle('hidden',!permitted('consultant.ai')||['agenda','inbox'].includes(state.route));
    document.querySelectorAll('[data-qc-assistant]').forEach(node=>{node.hidden=!permitted('reception.ai');});
    document.querySelectorAll('[data-os-action=notifications]').forEach(node=>{node.hidden=!permitted('notifications.basic');});
    const notifications=$('osNotificationsToggle')?.closest('.os-notifications');if(notifications)notifications.hidden=subscriptionWorkspace()||affiliateWorkspace();
    document.querySelectorAll('#osDialog .os-commission-default,#osDialog .os-commission-service-controls,#osDialog [name=commission_mode]').forEach(node=>{
      const area=node.name==='commission_mode'?node.closest('.os-field'):node;if(!area)return;area.hidden=!permitted('commissions.advanced');
      area.querySelectorAll('input,select').forEach(input=>{if(!permitted('commissions.advanced')){if(!input.dataset.osPlanDisabled)input.dataset.osPlanDisabled=String(input.disabled);input.disabled=true;}else if(input.dataset.osPlanDisabled){input.disabled=input.dataset.osPlanDisabled==='true';delete input.dataset.osPlanDisabled;}});
    });
  }
  function armPermissionExpiry(value,epoch,id){
    clearTimeout(state.permissionExpiryTimer);state.permissionExpiryTimer=null;
    const expires=Date.parse(value.valid_until),key=value.revision+'|'+value.valid_until;
    if(value.active!==true||!Number.isFinite(expires)||state.permissionExpiryConsumed===key)return;
    state.permissionExpiryTimer=setTimeout(()=>{
      if(!state.mounted||state.epoch!==epoch||state.tenantId!==id)return;
      if(expires<=Date.now()+50)state.permissionExpiryConsumed=key;
      const refresh=()=>{if(state.mounted&&state.epoch===epoch&&state.tenantId===id)void refreshPermissions({reconcile:true});};
      if(state.permissionPending)void state.permissionPending.then(refresh);else refresh();
    },Math.min(2147483647,Math.max(0,expires-Date.now()+50)));
  }
  async function refreshPermissions({reconcile=false}={}){
    if(platformWorkspace())return true;
    if(!tenant())return false;
    if(state.permissionPending)return state.permissionPending;
    const epoch=state.epoch,id=state.tenantId,read=state.permissionRead=(state.permissionRead||0)+1;
    const pending=(async()=>{
      try{
        const result=await Promise.resolve().then(()=>state.bridge.request(mgmt('/permissions'))),value=result?.effective_plan;
        if(!state.mounted||epoch!==state.epoch||id!==state.tenantId||read!==state.permissionRead)return false;
        if(!value||!value.permissions||typeof value.permissions!=='object'||Array.isArray(value.permissions)||typeof value.revision!=='string')throw Error('Não foi possível confirmar as permissões desta empresa.');
        const previousProfile=workspaceProfile(),nextProfile=['standard','subscription_services','affiliate'].includes(value.workspace_profile)?value.workspace_profile:tenant()?.workspace_profile||previousProfile;
        const profileChanged=previousProfile!==nextProfile,changed=state.entitlements?.revision!==value.revision||profileChanged;
        state.workspaceProfile=nextProfile;state.entitlements=value;state.permissionError='';armPermissionExpiry(value,epoch,id);applyAppLayout();
        if(profileChanged){state.load++;state.data={};state.busy=false;clearTimeout(state.searchTimer);clearTimeout(state.agendaSearchTimer);clearSiteLookups();closeNotifications();closeDialog(true);}
        state.bridge.onWorkspaceProfile?.();
        if(changed){
          state.appShortcutDraft=null;renderSidebar();applyPermissionDOM();
          if(state.dialog&&!permitted(state.dialog.requiredFeature)){state.busy=false;closeDialog(true);toast('Seu plano mudou. Esta ação não está mais disponível.',true);}
          if(reconcile){
            if(!routePermitted(state.route))await open(fallbackRoute(),{force:true,permissionsChecked:true});
            else if(state.route==='configuracoes'&&!settingsTabAllowed(state.filters.settingsTab)){state.filters.settingsTab='account';await open('configuracoes',{force:true,permissionsChecked:true});}
            else if(state.route==='financeiro'&&!permitted(financeFeature(state.filters.financeTab))){state.filters.financeTab='entries';await open('financeiro',{force:true,permissionsChecked:true});}
            else if(!state.dialog&&!document.activeElement?.matches?.('input,select,textarea,[contenteditable=true]'))await open(state.route,{force:true,keepScroll:true,permissionsChecked:true});
            else state.permissionRenderPending=true;
          }
        }
        return true;
      }catch(error){if(epoch===state.epoch&&id===state.tenantId){clearTimeout(state.permissionExpiryTimer);state.permissionExpiryTimer=null;state.entitlements=null;state.permissionError=error.message||'Não foi possível confirmar as permissões.';applyAppLayout();renderSidebar();applyPermissionDOM();if(reconcile){state.busy=false;closeDialog(true);await open(fallbackRoute(),{force:true,permissionsChecked:true});}}return false;}
      finally{if(state.permissionPending===pending)state.permissionPending=null;}
    })();state.permissionPending=pending;return pending;
  }
  const defaultFilters=()=>({dentalSalesQuery:'',dentalSalesStart:'',dentalSalesEnd:'',customerQuery:'',customerStatus:'active',customerRisk:30,customerOffset:0,agendaMode:'list',agendaPeriod:'day',agendaRangeList:false,agendaFocusDay:'',agendaFocusOffset:0,agendaDay:'',agendaTablet:false,agendaProfessional:'',agendaStatus:'all',agendaQuery:'',agendaOffset:0,financeKind:'',financeStatus:'',financeFiltersOpen:false,financeReceivables:false,financeTab:'entries',performancePeriod:'month',performanceDay:'',performanceGroup:'day',performanceTab:'overview',performanceMetric:'revenue_cents',performanceProfessional:'',performancePoint:'',performanceRange:null,staffTab:'professionals',staffStatus:'active',marketingTab:'overview',marketingQueueStatus:'all',loyaltyTab:'ranking',loyaltyOffset:0,couponStatus:'all',periodStart:'',periodEnd:'',settingsTab:'general',accountTab:'profile',appHoursView:'hours',siteRequestStatus:'all',siteRequestIntent:'all',siteRequestQuery:'',siteRequestOffset:0,siteTab:'dashboard',helpQuery:'',helpCategory:'all',helpArticle:'',newsFilter:'all',notificationsUnread:false});
  const state={bridge:{},mounted:false,epoch:0,load:0,route:'dashboard',tenantId:'',layoutMode:'classic',appShortcutDraft:null,data:{},filters:defaultFilters(),dialog:null,busy:false,imageUploading:false,searchTimer:null,drawerTrigger:null,observer:null};
  const rows = value => Array.isArray(value)?value:Array.isArray(value?.items)?value.items:[];
  const number = value => Number.isFinite(Number(value))?Number(value):0;
  const money = value => new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL'}).format(number(value)/100);
  const priceLabel = (value,mode) => (mode==='from'?'A partir de ':'')+money(value);
  const variableItems = value => rows(value).some(item=>item.price_mode_snapshot==='from'||item.price_mode==='from');
  const initials = value => String(value||'O').trim().split(/\s+/).slice(0,2).map(x=>Array.from(x)[0]).join('').toLocaleUpperCase('pt-BR');
  const customerNumber = value => typeof value==='string'&&/\d/.test(value)&&/^[\d\s()+.-]+$/.test(value);
  const customerPlaceholders=new Set(['cliente whatsapp','cliente do whatsapp','contato whatsapp','contato do whatsapp','whatsapp','cliente','contato','sem nome','nome nao informado','desconhecido','unknown','whatsapp customer','whatsapp contact']);
  function customerName(value){
    if(typeof value!=='string'||value.length>1024)return '';
    const name=value.normalize('NFKC').trim().replace(/\s+/gu,' '),pictogram=/[\p{So}\p{Sk}]/u.test(name),controls=pictogram?name.replace(/\u200d/g,''):name;
    if(!name||Array.from(name).length>120||!/[\p{L}\p{So}\p{Sk}]/u.test(name)||/\p{C}/u.test(controls)||/@(?:lid|s\.whatsapp\.net|g\.us)\b/i.test(name))return '';
    return customerPlaceholders.has(name.normalize('NFKD').replace(/\p{M}/gu,'').toLocaleLowerCase('pt-BR'))?'':name;
  }
  function customerDisplayName(customer){
    // A useful manual name always wins; metadata changes only the presentation.
    return customerName(customer.name)||customerName(customer.display_name)||customerName(customer.whatsapp_name)||[customer.phone,customer.display_name,customer.name].map(value=>typeof value==='string'?value.trim():'').find(customerNumber)||'Cliente sem nome';
  }
  function customerAvatar(customer){return customerName(customer.name)||customerName(customer.display_name)||customerName(customer.whatsapp_name)?esc(initials(customerDisplayName(customer))):icon('users');}
  function customerMobileName(customer){
    const name=customerDisplayName(customer);
    return customerNumber(name)?'Cliente sem nome':name;
  }
  function customerWhatsappLink(value){
    if(typeof value!=='string'||!/^[+\d\s().-]+$/.test(value.trim()))return '';
    let normalized;try{normalized=phone(value);}catch{return '';}
    return /^\+55[1-9][0-9]{9,10}$/.test(normalized)?'https://wa.me/'+normalized.slice(1):'';
  }
  const whatsappMark='<svg class="os-whatsapp-mark" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">'+
    '<path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.966-.273-.099-.471-.149-.67.149-.197.297-.767.966-.94 1.164-.173.198-.347.223-.644.075-.297-.149-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.297-.347.446-.52.149-.174.198-.298.298-.496.099-.198.05-.372-.025-.52-.075-.149-.67-1.612-.917-2.207-.242-.579-.487-.5-.67-.51-.173-.009-.372-.01-.57-.01s-.52.074-.792.372c-.272.297-1.04 1.016-1.04 2.48s1.065 2.876 1.213 3.074c.149.198 2.096 3.2 5.077 4.487.709.306 1.262.49 1.693.627.711.226 1.36.194 1.872.118.571-.085 1.758-.719 2.005-1.413.248-.694.248-1.289.174-1.413-.074-.124-.272-.198-.57-.347zM12.004 2C6.488 2 2 6.486 2 12c0 1.763.46 3.486 1.335 5.007L2 22l5.127-1.344A9.94 9.94 0 0 0 12.005 22C17.52 22 22 17.514 22 12S17.52 2 12.004 2zm0 18.31c-1.55 0-3.07-.416-4.396-1.203l-.315-.187-3.035.796.81-2.958-.205-.332A8.282 8.282 0 0 1 3.69 12c0-4.585 3.73-8.316 8.316-8.316 4.586 0 8.316 3.731 8.316 8.316 0 4.586-3.73 8.31-8.316 8.31z"/></svg>';

  const businessAccessError = () => state.bridge.businessContextError||((state.bridge.tenants||[]).length>1?'Sua conta está vinculada a mais de uma empresa. Entre em contato com o suporte para regularizar o vínculo.':'');
  const tenant = () => {const list=state.bridge.tenants||[];return state.bridge.businessContextReady!==false&&!businessAccessError()&&list.length===1&&String(list[0].id)===state.tenantId?list[0]:null;};
  const accountTenantId = () => {const list=state.bridge.tenants||[];return state.bridge.businessContextReady!==false&&!businessAccessError()&&list.length===1?String(list[0].id):'';};
  const zone = () => tenant()?.timezone||'America/Campo_Grande';
  function dateKey(value=new Date()) { try {return new Intl.DateTimeFormat('en-CA',{timeZone:zone(),year:'numeric',month:'2-digit',day:'2-digit'}).format(value);}catch{return value.toISOString().slice(0,10);} }
  const dayDate = day => new Date((day||dateKey())+'T12:00:00Z');
  const shiftDay = (day,count) => {const d=dayDate(day);d.setUTCDate(d.getUTCDate()+count);return d.toISOString().slice(0,10);};
  const dateLabel = (value, opts={}) => new Intl.DateTimeFormat('pt-BR',{timeZone:zone(),...opts}).format(value instanceof Date?value:new Date(value));
  const timeLabel = value => value?dateLabel(value,{hour:'2-digit',minute:'2-digit'}):'—';
  const longDay = day => new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC',weekday:'long',day:'numeric',month:'long'}).format(dayDate(day));
  const fmtDate = value => value?new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC',day:'2-digit',month:'2-digit',year:'numeric'}).format(dayDate(/^\d{4}-\d{2}-\d{2}$/.test(String(value))?String(value):dateKey(new Date(value)))):'—';
  function localISO(day,time) {
    const wall=Date.parse(day+'T'+(time||'00:00')+':00Z');
    let utc=wall;
    for(let i=0;i<3;i++){
      const p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:zone(),year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(new Date(utc)).map(x=>[x.type,x.value]));
      const asUTC=Date.UTC(+p.year,+p.month-1,+p.day,+p.hour,+p.minute,+p.second);
      const correction=wall-asUTC;utc+=correction;if(!correction)break;
    }
    return new Date(utc).toISOString();
  }
  function phone(value){return sharedFields().phoneValue(value)||'';}
  function customerPhoneValue(value){
    const canonical=sharedFields().phoneValue(value,{allowInternational:true});
    if(canonical&&!/^(?:\+55[1-9][0-9]{9,10}|\+5959[0-9]{8})$/.test(canonical))
      throw Error('Informe telefone brasileiro com DDD ou celular paraguaio +595.');
    return canonical;
  }
  const sharedFields=()=>{if(!window.OrionFields)throw Error('Atualize a página para carregar os campos do formulário.');return window.OrionFields;};
  const professionalPhoneDisplay=value=>sharedFields().phoneDisplay(value);
  const professionalPhoneValue=value=>sharedFields().phoneValue(value);
  const cents=(value,options={})=>sharedFields().parseMoney(value,{required:true,min:0,max:1000000000,...options});
  const currencyInput=value=>sharedFields().moneyDisplay(value==null?0:Number(value));
  const currencyInputGrouped=currencyInput;
  function syncServiceDurationPresets(form){
    if(form?.dataset?.osForm!=='service')return;
    const value=String(form.elements.duration_min?.value||'');
    form.querySelectorAll('[data-os-duration]').forEach(button=>{
      button.setAttribute('aria-pressed',String(button.dataset.osDuration===value));
    });
  }
  function writable(ownerOnly=false){if(!tenant())return false;const role=state.bridge.user?.role;if(role==='support'||role==='admin')return true;const access=tenant()?.role;return ownerOnly?access==='owner':['owner','editor'].includes(access);}
  const canManageSiteRequests=()=>['support','admin'].includes(state.bridge.user?.role);
  function apiPath(suffix){if(!tenant())throw Error(businessAccessError()||'Não foi possível confirmar a empresa desta conta.');return '/api/v1/tenants/'+encodeURIComponent(state.tenantId)+suffix;}
  function mgmt(suffix){return apiPath('/management'+suffix);}
  function request(path,method='GET',data,options){if(typeof state.bridge.request!=='function')return Promise.reject(Error('A conexão com sua conta ainda não está pronta.'));if(subscriptionWorkspace()&&path.startsWith('/api/v1/tenants/')&&!path.endsWith('/management/permissions')&&!(path.startsWith('/api/v1/tenants/'+encodeURIComponent(state.tenantId)+'/subscription-whatsapp/')&&['devices.manage','chatbot.manage','templates.manage','sent_messages.manage','diagnostics.manage','campaigns.manage','scheduled_messages.manage','bulk_messages.manage','direct_messages.manage','group_contacts.manage','group_add.manage','number_check.manage','whatsapp_link.manage','audience.manage','account.manage'].includes(featureForPath(path,method,data))))return Promise.reject(Object.assign(Error('Esta função ainda não está disponível para este tipo de negócio.'),{status:403}));if(!permitted(featureForPath(path,method,data)))return Promise.reject(Object.assign(Error('Seu plano não inclui este recurso.'),{status:403}));return state.bridge.request(path,method,data,options).catch(error=>{if(error.status===403&&!platformWorkspace())void refreshPermissions({reconcile:true});throw error;});}
  function context(){return {epoch:state.epoch,tenantId:state.tenantId,load:state.load,route:state.route,accessRevision:state.entitlements?.revision};}
  function current(c){return state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&c.route===state.route&&c.accessRevision===state.entitlements?.revision;}
  function stillAccount(c){return state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.accessRevision===state.entitlements?.revision;}
  const query = obj => {const p=new URLSearchParams();Object.entries(obj).forEach(([k,v])=>{if(v!==''&&v!=null)p.set(k,String(v));});return p.toString();};
  const periodQuery = () => query({start_date:state.filters.periodStart,end_date:state.filters.periodEnd});
  const statusLabels={archived:'Arquivada',paused:'Pausada',approved:'Autorizada',hold:'Reserva',confirmed:'Confirmado',completed:'Atendido',cancelled:'Cancelado',no_show:'Não compareceu',pending:'Pendente',paid:'Pago',available:'Disponível',redeemed:'Usado',expired:'Expirado',draft:'Rascunho',active:'Ativo',inactive:'Inativo'};
  function badge(status,label){const cls=['completed','paid','active','available','redeemed'].includes(status)?'os-success':['cancelled','no_show','expired'].includes(status)?'os-danger':['hold','pending'].includes(status)?'os-warning':'os-neutral';return '<span class="os-badge '+cls+'">'+esc(label||statusLabels[status]||status)+'</span>';}
  const button=(text,action,kind='',symbol='',extra='')=>'<button type="button" class="os-button '+kind+'" data-os-action="'+action+'" '+extra+'>'+(symbol?icon(symbol):'')+esc(text)+'</button>';
  const routeButton=(text,route,kind='',symbol='')=>subscriptionWorkspace()&&!routePermitted(route)?'':'<button type="button" class="os-button '+kind+'" data-os-route="'+route+'">'+(symbol?icon(symbol):'')+esc(text)+'</button>';
  function typedField(type,value,extra,name){
    if(type==='tel'){
      const internationalCustomer=name==='phone'||name==='customer_phone';
      value=sharedFields().phoneDisplay(value,{allowInternational:internationalCustomer});
      extra=extra.replace(/\s*(?:maxlength|placeholder|inputmode)="[^"]*"/g,'')+
        ' data-orion-field="phone"'+(internationalCustomer?' data-orion-international="true" data-orion-phone-scope="br-py"':'')+
        ' inputmode="tel" placeholder="(00) 00000-0000"';
      if(!/autocomplete=/.test(extra))extra+=' autocomplete="tel-national"';
    }else if(type==='email'){
      extra=extra.replace(/\s*placeholder="[^"]*"/g,'')+' data-orion-field="email" inputmode="email" autocapitalize="none" spellcheck="false" placeholder="nome@email.com"';
      if(!/autocomplete=/.test(extra))extra+=' autocomplete="email"';
    }else if(type==='date')extra+=' data-orion-field="date" lang="pt-BR"';
    else if(type==='time'||type==='month'||type==='datetime-local')extra+=' lang="pt-BR"';
    else if(type==='number'&&!/inputmode=/.test(extra))extra+=' inputmode="'+(/step="(?:any|0\.)/.test(extra)?'decimal':'numeric')+'"';
    if(name!=='slug'&&!/data-orion-field=/.test(extra)&&['text','number','url','time','month','datetime-local'].includes(type))extra+=' data-orion-field="native"';
    return {value,extra};
  }
  const field=(label,name,type='text',value='',extra='')=>{
    ({value,extra}=typedField(type,value,extra,name));
    return '<div class="os-field" data-field-wrapper><label for="osField-'+name+'">'+esc(label)+'</label><input id="osField-'+name+'" name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+extra+'></div>';
  };
  const moneyField=(label,name,type='text',value='',extra='')=>field(label,name,'text',value,extra+' data-orion-field="money"'+(/data-field-min=/.test(extra)?'':' data-field-min="0"')+(/data-field-max=/.test(extra)?'':' data-field-max="1000000000"'));

  const brazilianStates=['AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG','PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO'];
  const documentDrafts=new WeakMap(),siteAddressRevisions=new WeakMap();
  function taxDocumentField(b){
    const kind=b.tax_document_kind||'none',enabled=kind!=='none';
    return field(enabled?kind.toUpperCase():'CPF / CNPJ','tax_document','text',b.tax_document||'',
      'data-orion-field="'+(enabled?kind:'cpf')+'" data-document-kind="'+kind+'" data-orion-original-kind="'+esc(kind)+'" data-orion-original="'+esc(b.tax_document||'')+'" '+(enabled?'':'disabled'));
  }
  function setTaxDocumentKind(input,kind){
    const previous=input.dataset.documentKind||'none';
    if(previous!==kind){const drafts=documentDrafts.get(input)||{};drafts[previous]=input.value;input.value=drafts[kind]??'';documentDrafts.set(input,drafts);}
    sharedFields().clearError(input);input.dataset.documentKind=kind;
    input.dataset.orionField=kind==='none'?'cpf':kind;input.disabled=kind==='none';input.required=false;
    input.closest('[data-field-wrapper]').querySelector('label').textContent=kind==='none'?'CPF / CNPJ':kind.toUpperCase();
    sharedFields().refresh(input);
  }
  function markSiteAddressEdit(input){
    const form=input.closest?.('#osSiteForm');if(!form||!['address','neighborhood','city','state'].includes(input.name))return;
    const revisions=siteAddressRevisions.get(form)||{};revisions[input.name]=(revisions[input.name]||0)+1;siteAddressRevisions.set(form,revisions);
  }
  const numericDrafts=new WeakMap();
  function numericAttributes(mode,{min=0,max,scale=2}={}){
    const monetary=['fixed','revenue_cents'].includes(mode);
    return 'data-orion-mode="'+mode+'" data-orion-field="'+(monetary?'money':'decimal')+'" data-field-min="'+min+'" data-field-max="'+(max??(monetary?1000000000:100))+'" data-field-scale="'+scale+'" inputmode="'+(scale===0&&!monetary?'numeric':'decimal')+'"';
  }
  function setNumericMode(input,mode,options={}){
    if(!input)return;
    const previous=input.dataset.orionMode;
    if(previous&&previous!==mode){
      const drafts=numericDrafts.get(input)||{};drafts[previous]=input.value;
      input.value=drafts[mode]??'';numericDrafts.set(input,drafts);
    }
    sharedFields().clearError(input);
    const attrs=numericAttributes(mode,options);
    for(const match of attrs.matchAll(/([\w-]+)="([^"]*)"/g))input.setAttribute(match[1],match[2]);
    input.placeholder=['fixed','revenue_cents'].includes(mode)?'0,00':options.scale===0?'Ex.: 100':'Ex.: 10,5';
    sharedFields().refresh(input);
  }

  /* Keep a real native input for iOS Safari's accessible color sheet. */
  const colorField=(label,name,value,compact=false)=>{
    const hex=cleanColor(value,name==='theme_color'?'#2e7bf6':'#8b5cf6').toUpperCase();
    return '<div class="os-field os-color-field'+(compact?' os-color-compact':'')+'">'+
      '<label class="'+(compact?'os-color-label-hidden':'')+'" for="osField-'+name+'">'+esc(label)+'</label>'+
      '<div class="os-color-control">'+
        '<span class="os-color-wheel" style="--os-selected-color:'+hex+'">'+
          '<span class="os-color-selected" aria-hidden="true"></span>'+
          '<input class="os-color-native" id="osField-'+name+'" type="color" name="'+name+'" value="'+hex+'" aria-label="'+esc(label)+'">'+
        '</span>'+
        (compact?'<span class="os-color-description os-color-custom-caption"><strong>Personalizar</strong><small>Escolher outra cor</small></span>':'<span class="os-color-description"><strong class="os-color-value">'+hex+'</strong><small>Toque para escolher</small></span>')+
      '</div></div>';
  };
  function syncColorPicker(input){
    if(!input?.matches?.('input.os-color-native'))return;
    const box=input.closest('.os-color-field'),hex=cleanColor(input.value).toUpperCase();
    const wheel=box?.querySelector('.os-color-wheel');
    if(wheel)wheel.style.setProperty('--os-selected-color',hex);
    const value=box?.querySelector('.os-color-value');
    if(value)value.textContent=hex;
    const palette=box?.closest('.os-color-presets');
    palette?.querySelectorAll('[data-os-color]').forEach(button=>{
      button.setAttribute('aria-pressed',String(button.dataset.osColor.toUpperCase()===hex));
    });
  }
  const selectField=(label,name,options,value='',extra='')=>'<div class="os-field" data-field-wrapper><label for="osField-'+name+'">'+esc(label)+'</label><select data-orion-field="native" id="osField-'+name+'" name="'+name+'" '+extra+'>'+options.map(([v,t])=>'<option value="'+esc(v)+'"'+(String(v)===String(value)?' selected':'')+'>'+esc(t)+'</option>').join('')+'</select></div>';
  const textField=(label,name,value='',extra='')=>'<div class="os-field" data-field-wrapper><label for="osField-'+name+'">'+esc(label)+'</label><textarea data-orion-field="native" id="osField-'+name+'" name="'+name+'" '+extra+'>'+esc(value)+'</textarea></div>';
  const checkField=(label,name,checked=false,help='')=>'<label class="os-check os-toggle"><span>'+esc(label)+(help?'<br><small>'+esc(help)+'</small>':'')+'</span><input type="checkbox" name="'+name+'" '+(checked?'checked':'')+'></label>';
  const empty=(symbol,title,text,action='')=>'<div class="os-empty"><div class="os-square-icon">'+icon(symbol)+'</div><h3>'+esc(title)+'</h3><p>'+esc(text)+'</p>'+action+'</div>';
  const loading=(text='Carregando…')=>'<div class="os-loading" role="status"><span class="os-spinner" aria-hidden="true"></span>'+esc(text)+'</div>';
  function errorHTML(error){return '<div class="os-notice os-error" role="alert">'+icon('info')+'<p>'+esc(error?.message||'Não foi possível consultar os dados. Tente novamente.')+'</p>'+button('Tentar novamente','reload','os-ghost os-small','refresh')+'</div>';}
  function toast(message,error=false){const r=$('osToastRegion');if(!r)return;const n=document.createElement('div');n.className='os-toast'+(error?' os-error':'');n.innerHTML=icon(error?'info':'check')+'<span>'+esc(message)+'</span>';r.appendChild(n);setTimeout(()=>n.remove(),6000);}
  function title(titleText,subtitle,actions=''){
    const delivery=deliveryPreview()&&state.route!=='dashboard-delivery';
    const symbols={'pedidos-delivery':'deliveryReceipt','entregas-delivery':'deliveryTruck','produtos-delivery':'box',
      'vasilhames-delivery':'deliveryVessel','vendas-prazo-delivery':'deliveryDeferred','relatorio-delivery':'chart','fiscal-delivery':'fileCheck',
      'logistica-delivery':'deliveryRoute','entregadores-delivery':'users','loja-delivery':'deliveryStorefront','whatsapp-delivery':'phone','frota-delivery':'deliveryTruck',
      clientes:'users',financeiro:'wallet',inbox:'chat',configuracoes:'settings'};
    const symbol=delivery?symbols[state.route]:null;
    return '<div class="os-title-row'+(symbol?' os-delivery-title':'')+'"><div>'+
      (symbol?'<span class="os-delivery-kicker">'+icon(symbol)+' Delivery e Distribuição</span>':'')+
      '<h1>'+esc(titleText)+'</h1>'+(subtitle?'<p>'+esc(subtitle)+'</p>':'')+'</div>'+
      (actions?'<div class="os-actions">'+actions+'</div>':'')+'</div>';
  }
  function bodyHTML(html){clearSiteLookups();window.OrionSubscriptionAudience?.unmount();window.OrionSubscriptionNumberCheck?.unmount();window.OrionSubscriptionWhatsappLink?.unmount();window.OrionSubscriptionGroupAdd?.unmount();window.OrionSubscriptionGroupContacts?.unmount();window.OrionSubscriptionDirectMessages?.unmount();window.OrionSubscriptionBulkMessages?.unmount();window.OrionSubscriptionScheduledMessages?.unmount();window.OrionSubscriptionCampaigns?.unmount();window.OrionSubscriptionDiagnostics?.unmount();window.OrionSubscriptionSentMessages?.unmount();window.OrionSubscriptionTemplates?.unmount();window.OrionSubscriptionChatbotTest?.unmount();window.OrionSubscriptionChatbot?.unmount();window.OrionSubscriptionDevices?.unmount();window.OrionSubscriptionDashboard?.unmount();window.OrionChannels?.unmount();window.OrionAutomations?.unmount();window.OrionCommunication?.unmount();window.OrionInbox?.unmount();window.OrionDentalDirectory?.unmount();window.OrionDentalClinic?.unmount?.();const body=$('osPageBody');if(body){body.innerHTML=html;window.OrionFields?.refresh(body);}}
  function pageHTML(html){disposeAffiliate();$('page-suite').innerHTML=html;window.OrionFields?.refresh($('page-suite'));}
  let affiliateAssets, affiliateMounted;
  function disposeAffiliate(){
    affiliateMounted?.controller.unmount();
    affiliateMounted=null;
  }
  function loadAffiliateAssets(){
    if(window.OrionAffiliateWorkspace)return Promise.resolve(window.OrionAffiliateWorkspace);
    if(!affiliateAssets){
      const css=document.createElement('link');
      css.rel='stylesheet';css.href='/api/v1/afiliados-assets/workspace.css?v=affiliate-image-editor-20261126';
      const styled=new Promise((resolve,reject)=>{
        css.onload=resolve;
        css.onerror=()=>reject(Error('O estilo de Afiliados não pôde ser carregado.'));
      });
      document.head.append(css);
      affiliateAssets=Promise.all([import('/api/v1/afiliados-assets/workspace.js?v=affiliate-image-editor-20261126'),styled])
        .then(([workspace])=>workspace).catch(error=>{affiliateAssets=null;css.remove();throw error;});
    }
    return affiliateAssets;
  }
  async function renderAffiliateView(){
    const c=context(),view=affiliatePages[c.route],whatsappAvailable=affiliateDevices();
    let host=$('osAffiliateView');
    if(affiliateMounted&&affiliateMounted.host===host&&affiliateMounted.tenantId===c.tenantId&&
        affiliateMounted.whatsappAvailable===whatsappAvailable&&
        (affiliateMounted.view==='links')===(view==='links')){
      affiliateMounted.controller.setView(view);
      affiliateMounted.view=view;
      return;
    }
    pageHTML('<section id="osAffiliateView" aria-label="Gestão de afiliados">'+loading('Carregando Afiliados…')+'</section>');
    host=$('osAffiliateView');
    try{
      const nativeWorkspace=await loadAffiliateAssets();
      const workspace=view==='links'?await import('/api/v1/afiliados-assets/shortener.js?v=1'):nativeWorkspace;
      if(!current(c)||host!==$('osAffiliateView'))return;
      const controller=workspace.mount({host,tenantId:c.tenantId,view,request,icon,
        open:target=>open(target==='dashboard'?'dashboard':'afiliados-'+target),
        showNotice:toast,whatsappAvailable});
      affiliateMounted={host,controller,tenantId:c.tenantId,whatsappAvailable,view};
    }catch(error){
      if(current(c)&&host===$('osAffiliateView'))host.innerHTML='<section class="os-card"><p class="os-notice os-error" role="alert">Não foi possível abrir Afiliados.</p>'+routeButton('Tentar novamente',c.route,'os-outline','refresh')+'</section>';
    }
  }
  function selectedNav(){
    let active=state.route==='cadastros'?'configuracoes':state.route;
    const channels=active==='configuracoes'&&state.filters.settingsTab==='whatsapp'&&!!document.querySelector('#osNav [data-os-action="managed-whatsapp"]');
    if(dentalWorkspace()){
      if(active==='configuracoes')active=state.filters.settingsTab==='dental-chairs'?'consultorios-odonto':'funcionarios';
      else if(active==='ajustes-odonto')active='funcionarios';
      else if(active==='vendas-odonto')active='orcamentos-odonto';
    }
    document.querySelectorAll('.os-nav-link').forEach(link=>{
      if(channels?link.dataset.osAction==='managed-whatsapp':link.dataset.osRoute===active)link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    });
    updateAppDock();
  }

  function buildShell(){
    const app=$('appView'),sidebar=app.querySelector('.sidebar'),content=app.querySelector('.content');
    app.classList.add('orion-suite-enabled');sidebar.id='osSidebar';
    if(!$('osCollapse'))sidebar.querySelector('.brand').insertAdjacentHTML('beforeend','<button id="osCollapse" class="os-icon-button" type="button" data-os-action="collapse" title="Recolher menu" aria-label="Recolher menu">'+icon('left')+'</button>');
    if(!$('osSidebarContext'))sidebar.querySelector('.brand').insertAdjacentHTML('afterend','<div id="osSidebarContext" class="os-sidebar-context"></div><nav id="osNav" class="os-nav" aria-label="Navegação do Orion"></nav>');
    if(!$('osHeader'))content.insertAdjacentHTML('afterbegin','<header id="osHeader" class="os-header"><button id="osMenu" type="button" class="os-icon-button os-menu-button" data-os-action="menu" aria-label="Abrir menu" aria-controls="osSidebar" aria-expanded="false">'+icon('menu')+'</button><div class="os-mobile-brand"><img src="/brand/orion-brand-'+(document.documentElement.dataset.theme==='dark'?'dark':'light')+'.svg" data-orion-logo alt="Orion" width="104" height="32"></div><span class="os-header-spacer"></span><span id="osHeaderNotice" class="os-header-notice"></span><div class="os-theme"><button id="osThemeToggle" class="os-icon-button" type="button" data-os-action="theme-menu" aria-label="Escolher aparência" aria-expanded="false">'+icon('sun')+'</button><div id="osThemeMenu" class="os-theme-menu hidden" aria-label="Aparência"><button type="button" data-os-theme="light">'+icon('sun')+'Claro</button><button type="button" data-os-theme="dark">'+icon('moon')+'Escuro</button><button type="button" data-os-theme="auto">'+icon('monitor')+'Sistema</button></div></div><div class="os-notifications"><button id="osNotificationsToggle" class="os-icon-button" type="button" data-os-action="notifications" aria-label="Notificações" aria-expanded="false" aria-controls="osNotificationsPanel">'+icon('bell')+'<span id="osNotificationDot" class="os-notification-dot hidden"></span></button><section id="osNotificationsPanel" class="os-notifications-panel hidden" aria-label="Notificações" tabindex="-1"></section></div></header>');
    if(!$('page-suite'))content.insertAdjacentHTML('beforeend','<section id="page-suite" class="page os-main" aria-label="Gestão Orion"></section>');
    if(!$('osScrim'))app.insertAdjacentHTML('beforeend','<button id="osScrim" type="button" class="os-scrim" data-os-action="close-menu" aria-label="Fechar menu"></button><button id="osConsultantFab" class="os-fab" type="button" data-os-route="consultor" aria-label="Abrir Consultor IA"><span>'+icon('bot')+'</span><span class="os-fab-label">Consultor IA</span></button>');
    if(!$('osAppDock'))app.insertAdjacentHTML('beforeend','<nav id="osAppDock" class="os-app-dock" aria-label="Navegação rápida" hidden></nav>');
    if(!$('osDialog'))document.body.insertAdjacentHTML('beforeend','<dialog id="osDialog" class="os-dialog" aria-labelledby="osDialogTitle"></dialog><div id="osToastRegion" class="os-toast-region" aria-live="polite" aria-atomic="false"></div>');
    renderSidebar();applyThemeState();
  }
  function closeNotifications(restoreFocus=false){state.notificationsOpen=false;state.notificationsRead=(state.notificationsRead||0)+1;$('osNotificationsPanel')?.classList.add('hidden');$('osNotificationsToggle')?.setAttribute('aria-expanded','false');if(restoreFocus)$('osNotificationsToggle')?.focus();}
  async function loadNotifications(){
    if(!tenant()){$('osNotificationsPanel').innerHTML=empty('bell','Empresa indisponível','Confirme o acesso à sua empresa para consultar os avisos de agendamento.');return;}
    const c=context(),read=(state.notificationsRead||0)+1;state.notificationsRead=read;$('osNotificationsPanel').innerHTML=loading('Carregando notificações…');
    try{const data=await request(mgmt('/notifications?'+query({unread_only:state.filters.notificationsUnread})));if(!stillAccount(c)||read!==state.notificationsRead||!state.notificationsOpen)return;state.data.notifications=data;renderNotifications();}
    catch(error){if(stillAccount(c)&&read===state.notificationsRead&&state.notificationsOpen)$('osNotificationsPanel').innerHTML='<div class="os-notification-head"><h2>Notificações</h2>'+button('','close-notifications','os-ghost os-small','close','aria-label="Fechar notificações"')+'</div><div class="os-notification-error"><p role="alert">'+esc(error.message)+'</p>'+button('Tentar novamente','refresh-notifications','os-outline os-small','refresh')+'</div>';}
  }
  function renderNotifications(){
    const data=state.data.notifications||{},items=rows(data),unread=items.filter(item=>!item.read_at),labels={confirmed:'Agendamento confirmado',rescheduled:'Agendamento alterado',cancelled:'Agendamento cancelado',completed:'Atendimento concluído',no_show:'Ausência registrada'};
    $('osNotificationsPanel').innerHTML='<div class="os-notification-head"><div><h2>Notificações</h2><p>'+ (unread.length?unread.length+' não lida'+(unread.length>1?'s':''):'Tudo em dia')+'</p></div>'+button('Ler todas','read-notifications','os-ghost os-small','check',data.can_mark_read&&unread.length?'':'disabled')+button('','close-notifications','os-ghost os-small','close','aria-label="Fechar notificações"')+'</div><div class="os-notification-tabs" role="tablist" aria-label="Filtro de notificações">'+[[false,'Todas'],[true,'Não lidas']].map(([value,label])=>'<button type="button" role="tab" aria-selected="'+(state.filters.notificationsUnread===value)+'" data-os-notification-filter="'+value+'">'+label+'</button>').join('')+'</div><div class="os-notification-list">'+(items.length?items.map(item=>'<button type="button" class="os-notification-item '+(!item.read_at?'os-unread':'')+'" data-os-notification="'+esc(item.id)+'"><span class="os-square-icon">'+icon(['completed','confirmed'].includes(item.event)?'check':item.event==='rescheduled'?'refresh':item.event==='cancelled'?'close':'calendar')+'</span><span><strong>'+esc(labels[item.event]||item.event)+'</strong><span>'+esc(item.customer_name)+' · '+esc(item.professional_name)+'</span><small>'+fmtDate(dateKey(new Date(item.happened_at)))+' às '+timeLabel(item.happened_at)+'</small></span></button>').join(''):empty('bell','Sem notificações',deliveryPreview()?'':'Confirmações e alterações de agendamentos aparecerão aqui.'))+'</div>';
    $('osNotificationDot')?.classList.toggle('hidden',!unread.length);
  }
  async function markNotificationsRead(ids){
    if(!state.data.notifications?.can_mark_read||!ids.length)return;const c=context();await request(mgmt('/notifications/read'),'POST',{ids:ids.slice(0,100)});if(!stillAccount(c))return;const now=new Date().toISOString();rows(state.data.notifications).forEach(item=>{if(ids.includes(item.id))item.read_at=now;});if(state.notificationsOpen)await loadNotifications();
  }
  function dentalSetupGroups(){
    const groups=[
      ['Atendimento',[
        ['servicos','tooth','Procedimentos'],
        ['funcionarios','badgeUser','Profissionais e equipe'],
        ['configuracoes','calendar','Horários de atendimento','hours'],
        ['configuracoes','building','Consultórios e cadeiras','dental-chairs'],
        ['configuracoes','fileCheck','Modelos de anamnese','dental-intake'],
        ...(dentalSettingsAllowed()?[['clinica','shield','Acessos ao prontuário','dental-access']]:[])
      ]],
      ['Clínica e conta',[
        ...(dedicatedPatients()&&routePermitted('pacientes-odonto')?[['clientes','users','Contatos da agenda']]:[]),
        ['site','globe','Link de agendamento opcional'],
        ['configuracoes','settings','Preferências da clínica'],
        ['configuracoes','layers','Etapas de vendas','dental-sales-stages'],
        ['plano','credit','Plano da clínica']
      ]]
    ];
    return groups.map(([heading,entries])=>[heading,entries.filter(([route,,,tab])=>
      routePermitted(route)&&(!tab||tab==='dental-access'||settingsTabAllowed(tab)))]).filter(([,entries])=>entries.length);
  }
  function dentalSetupPage(){
    const groups=dentalSetupGroups().map(([heading,entries])=>{
      const items=entries.map(([route,symbol,label,tab])=>
        '<button type="button" class="os-app-profile-item" data-os-route="'+route+'"'+(tab?' data-os-dental-setting="'+tab+'"':'')+'>'+
        '<span class="os-app-profile-item-icon" aria-hidden="true">'+icon(symbol)+'</span><span>'+esc(label)+'</span>'+icon('chevron')+'</button>').join('');
      return '<section class="os-app-profile-group"><h2>'+esc(heading)+'</h2><div class="os-app-profile-items">'+items+'</div></section>';
    });
    return title('Ajustes da clínica','')+'<div id="osPageBody" class="os-app-profile-groups">'+groups.join('')+'</div>';
  }
  // Personal preferences are shared across business niches, not a business setting.
  const accountSections=[
    ['profile','user','Dados pessoais','Nome e e-mail da conta'],
    ['business','building','Dados da empresa','Nome e WhatsApp comercial'],
    ['security','shield','Segurança','Senha e proteção do acesso'],
    ['appearance','sun','Aparência','Tema, layout e atalhos']
  ];
  const personalAccount=()=>state.bridge.user?.role==='member';
  const personalSettingsTab=tab=>['appearance','account'].includes(tab);
  const businessSettingsAvailable=()=>!subscriptionWorkspace()&&!affiliateWorkspace()&&settingsSections.some(([key])=>!personalSettingsTab(key)&&settingsTabAllowed(key));
  const appearanceView=()=>state.route==='member'&&personalAccount()&&state.filters.accountTab==='appearance'||state.route==='configuracoes'&&state.filters.settingsTab==='appearance';
  const appearanceRoot=()=>state.route==='member'&&personalAccount()?$('osMemberAppearance'):$('osPageBody');
  function refreshAppearanceView(){
    if(state.route==='member'&&personalAccount())renderMemberAccount();
    else renderSettings();
  }
  function accountSection(tab){
    if(!personalAccount()||!accountSections.some(([key])=>key===tab))return;
    state.filters.accountTab=tab;
    if(state.route==='member'){renderMemberAccount();document.querySelector('#osMemberAccount [data-os-account-tab="'+tab+'"]')?.focus({preventScroll:true});}
    else void open('member');
  }
  function renderMemberAccount(){
    if(!personalAccount()||state.route!=='member')return;
    const root=$('page-member'),overview=root?.querySelector('.member-overview'),settings=root?.querySelector('.member-settings');
    if(!root||!overview||!settings)return;
    const business=settings.querySelector('#memberBusinessForm')?.closest('.member-settings-card');
    const security=settings.querySelector('#memberPasswordForm')?.closest('.member-settings-card');
    if(!business||!security)return;
    let layout=$('osMemberAccount');
    if(!layout){
      layout=document.createElement('div');layout.id='osMemberAccount';layout.className='os-account-layout os-settings-layout';
      layout.innerHTML='<nav class="os-settings-menu os-account-menu" aria-label="Seções de Minha conta"></nav><section class="os-settings-panel os-account-panel" aria-labelledby="osAccountSectionTitle"><div class="os-account-section-heading"><h2 id="osAccountSectionTitle"></h2><p id="osAccountSectionDescription"></p></div><div id="osAccountSections"></div><div class="os-account-footer">'+button('Sair da conta','logout','os-outline','logout')+'</div></section>';
      overview.before(layout);
      const content=layout.querySelector('#osAccountSections');
      content.append(overview,settings);
      const appearance=document.createElement('div');appearance.id='osMemberAppearance';content.append(appearance);
      overview.classList.add('os-card','os-account-overview');business.classList.add('os-card');security.classList.add('os-card');
      settings.setAttribute('aria-label','Dados da conta e empresa');
      business.querySelector('.member-settings-actions button')?.classList.add('os-button');
      security.querySelector('.member-settings-actions button')?.classList.add('os-button');
      const logo=overview.querySelector('.member-overview-top');if(logo)logo.hidden=true;
    }
    root.classList.add('os-member-account');
    const heading=root.querySelector('#memberWelcome');if(heading)heading.textContent='Minha conta';
    const breadcrumb=root.querySelector('.header .eyebrow');if(breadcrumb)breadcrumb.textContent='Orion / Minha conta';
    const subtitle=root.querySelector('.header .subhead');if(subtitle)subtitle.textContent='Gerencie seus dados, segurança e preferências do painel.';
    const profileHeading=$('memberProfileHeading');if(profileHeading)profileHeading.textContent='Informações pessoais';
    const tab=accountSections.some(([key])=>key===state.filters.accountTab)?state.filters.accountTab:'profile';
    state.filters.accountTab=tab;
    const definition=accountSections.find(([key])=>key===tab);
    $('osAccountSectionTitle').textContent=definition[2];
    $('osAccountSectionDescription').textContent=definition[3];
    const menu=layout.querySelector('.os-account-menu');
    if(!menu.firstElementChild)menu.innerHTML=accountSections.map(([key,symbol,label,description])=>'<button type="button" data-os-account-tab="'+key+'" aria-current="false"><span class="os-settings-icon">'+icon(symbol)+'</span><span><strong>'+label+'</strong><small>'+description+'</small></span></button>').join('');
    menu.querySelectorAll('[data-os-account-tab]').forEach(el=>el.setAttribute('aria-current',String(el.dataset.osAccountTab===tab)));
    overview.hidden=tab!=='profile';
    settings.hidden=tab!=='business'&&tab!=='security';
    business.hidden=tab!=='business';security.hidden=tab!=='security';
    const appearance=$('osMemberAppearance');appearance.hidden=tab!=='appearance';
    if(tab==='appearance')appearance.innerHTML=appearancePanel();else appearance.replaceChildren();
    window.OrionFields?.refresh(layout);
  }

  function renderSidebar(){
    const focused=document.activeElement,previousFocus=focused?.closest?.('#osNav')?{route:focused.dataset.osRoute,action:focused.dataset.osAction}:null;
    const t=tenant(),isAdmin=['support','admin'].includes(state.bridge.user?.role);
    const dental=dentalWorkspace(),subscription=subscriptionWorkspace(),affiliate=affiliateWorkspace();
    const barbershop=!platformWorkspace()&&barbershopHomeEligible();
    const delivery=deliveryPreview();
    const structured=barbershop||dental||subscription||affiliate||delivery;
    $('appView')?.classList.toggle('os-personal-account',personalAccount());
    $('appView')?.classList.toggle('os-dental-workspace',dental);
    $('appView')?.classList.toggle('os-delivery-workspace',delivery);
    $('appView')?.classList.toggle('os-structured-workspace',structured);
    $('osSidebarContext').classList.toggle('os-sidebar-context--subscription',subscription||affiliate);
    $('osSidebarContext').innerHTML='<div class="os-overline">Meu negócio</div><div class="os-tenant-name">'+esc(t?.name||(businessAccessError()?'Acesso pendente':state.bridge.businessContextReady===false?'Conferindo empresa…':'Sua empresa'))+'</div><div class="os-sidebar-badges"><span class="os-badge">'+esc(affiliate?'Afiliados':isAdmin?'Administração':t?.role==='viewer'?'Consulta':t?.role==='editor'?'Equipe':'Minha empresa')+'</span></div>'+(t&&!structured?'<button type="button" class="os-side-site" data-os-route="site">meu site '+icon('external')+'</button>':'');
    const navItem=([route,symbol],extra='',label=routeLabel(route))=>'<button type="button" class="os-nav-link'+extra+'" data-os-route="'+route+'" title="'+esc(label)+'">'+icon(symbol)+'<span>'+esc(label)+'</span></button>';
    const navGroup=(heading,routes,labelFor=routeLabel)=>{
      const items=routes.filter(([route])=>routePermitted(route));
      return items.length?'<div class="os-nav-section">'+esc(heading)+'</div>'+items.map(item=>navItem(item,'',labelFor(item[0]))).join(''):'';
    };
    let nav='';
    if(affiliate){
      for(const [heading,items] of affiliateNavigation)nav+=navGroup(heading,items.map(([route,,symbol])=>[route,symbol]));
    }else if(dental){
      for(const [heading,items] of dentalNavigation)nav+=navGroup(heading,items);
    }else if(subscription){
      const icons=new Map(mainNav);
      for(const [heading,routes] of subscriptionNavigation)nav+=navGroup(heading,routes.map(route=>[route,icons.get(route)]));
    }else if(delivery){
      nav+=navGroup('Gestão',[[deliveryDashboardRoute,'dashboard'],[deliveryOrdersRoute,'deliveryReceipt'],[deliveryDispatchRoute,'deliveryTruck'],[deliveryCouriersRoute,'users'],[deliveryCatalogRoute,'box'],[deliveryContainersRoute,'deliveryVessel'],['clientes','users'],...(routePermitted(deliveryFiscalRoute)?[[deliveryFiscalRoute,'fileCheck']]:[])]);
      nav+=navGroup('Atendimento',[[deliveryStoreRoute,'deliveryStorefront'],[deliveryWhatsAppRoute,'phone'],['inbox','chat']]);
      nav+=navGroup('Financeiro',[[deliveryCreditRoute,'deliveryDeferred'],['financeiro','wallet'],[deliveryFleetRoute,'deliveryTruck'],[deliveryReportRoute,'chart']]);
      nav+=navGroup('Administração',[[deliveryLogisticsRoute,'deliveryRoute'],['configuracoes','settings']]);
    }else if(barbershop){
      for(const [heading,items] of barbershopNavigation)nav+=navGroup(heading,items,route=>routeNames[route]);
    }else{
      if(isAdmin)nav+=navItem(['dispositivo','phone'],' os-nav-connection');
      else if(t&&permitted('conversations.manual'))nav+='<button type="button" class="os-nav-link os-nav-connection" data-os-action="managed-whatsapp" title="Conectar WhatsApp">'+icon('phone')+'<span>Conectar WhatsApp</span></button>';
      nav+=navGroup('Gestão',mainNav);
    }
    if(state.bridge.user?.role==='admin'&&!subscription){
      nav+='<div class="os-nav-section">Atendimento Orion</div>';
      const attendance=[['conversas','messages'],['ai','flask'],['empresa','building'],['catalogo','box']];
      attendance.forEach(item=>{nav+=navItem(item);});
    }
    nav+='<div class="os-nav-section">Ajuda e conta</div>'+[['novidades','bell'],['ajuda','book'],['member','shield']].map(([route,symbol])=>{
      const label=route==='member'&&state.bridge.user?.role==='admin'&&!subscriptionWorkspace()?'Administração de clientes':routeNames[route];
      return '<button type="button" class="os-nav-link os-nav-utility" data-os-route="'+route+'" title="'+esc(label)+'">'+icon(symbol)+'<span>'+esc(label)+'</span></button>';
    }).join('');
    $('osNav').innerHTML=nav;selectedNav();applyPermissionDOM();
    if(previousFocus){const target=previousFocus.route?$('osNav').querySelector('[data-os-route="'+previousFocus.route+'"]'):$('osNav').querySelector('[data-os-action="'+previousFocus.action+'"]');(target||$('osNav').querySelector('[data-os-route="'+fallbackRoute()+'"]'))?.focus({preventScroll:true});}
  }
  function applyThemeState(){const pref=document.documentElement.dataset.themePreference||'auto',effective=document.documentElement.dataset.theme||'light';document.querySelectorAll('[data-os-theme]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.osTheme===pref)));const toggle=$('osThemeToggle');if(toggle)toggle.innerHTML=icon(effective==='dark'?'moon':'sun');document.querySelectorAll('.os-mobile-brand [data-orion-logo]').forEach(i=>i.src='/brand/orion-brand-'+effective+'.svg');}
  function setTheme(preference){const original=document.querySelector('.theme-choice[data-theme-choice="'+preference+'"]');if(original)original.click();else{document.documentElement.dataset.themePreference=preference;document.documentElement.dataset.theme=preference==='auto'?(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'):preference;try{localStorage.setItem('orion-theme',preference);}catch{}}applyThemeState();$('osThemeMenu').classList.add('hidden');$('osThemeToggle').setAttribute('aria-expanded','false');}

  // Navigation is a presentation layer. All booking, finance and access logic stays shared.
  // Authorization is server-derived from the verified business niche.
  const appLayoutEligible=()=>!!tenant()&&!platformWorkspace()&&!dentalWorkspace()&&(!affiliateWorkspace()||affiliateOwner())&&state.entitlements?.layout_modes?.includes('app')===true;
  const appLayoutEnabled=()=>state.layoutMode==='app'&&appLayoutEligible();
  const appLayoutKey=()=>state.tenantId&&(state.bridge.user?.id||state.bridge.user?.email)?
    'orion-navigation-v1:'+state.tenantId+':'+String(state.bridge.user.id||state.bridge.user.email).toLowerCase():null;
  function savedAppLayout(){
    try{const key=appLayoutKey();return key&&localStorage.getItem(key)==='app'?'app':'classic';}
    catch{return 'classic';}
  }
  // Stored locally, scoped to the authenticated account and single company.
  // Only server-authorized routes can ever become interactive shortcuts.
  const appShortcutKey=()=>{
    const key=appLayoutKey(),suffix=(subscriptionWorkspace()||affiliateWorkspace())?':'+workspaceProfile():'';
    return key?'orion-quick-tabs-v1:'+key.slice('orion-navigation-v1:'.length)+suffix:null;
  };
  const appTabAllowed=tab=>tab==='perfil'?appLayoutEnabled():
    tab==='hours'?routePermitted('configuracoes')&&settingsTabAllowed('hours'):
    appShortcutChoices.some(([route])=>route===tab)&&routePermitted(tab);
  function savedAppShortcuts(){
    try{
      const key=appShortcutKey(),raw=key?localStorage.getItem(key):null;
      if(raw===null||raw.length>1024)return null;
      const chosen=JSON.parse(raw);
      if(!Array.isArray(chosen)||chosen.length>4||new Set(chosen).size!==chosen.length||
        chosen.some(route=>typeof route!=='string'||!appShortcutChoices.some(([name])=>name===route)))return null;
      return chosen;
    }catch{return null;}
  }
  function appShortcutSelection(){
    const saved=savedAppShortcuts(),selected=saved===null?appDefaultShortcuts():saved;
    return selected.filter((name,index)=>selected.indexOf(name)===index&&appTabAllowed(name)).slice(0,4);
  }
  function appLayoutTabs(){
    return [...appShortcutSelection().map(route=>appShortcutChoices.find(item=>item[0]===route)),appProfileShortcut];
  }
  function appActiveTab(){
    const route=state.route==='configuracoes'&&state.filters.settingsTab==='hours'?'hours':state.route;
    return appLayoutTabs().some(([tab])=>tab===route)?route:'perfil';
  }
  function updateAppDock(){
    const dock=$('osAppDock');if(!dock||dock.hidden)return;
    const tabs=appLayoutTabs(),signature=tabs.map(([route])=>route).join('|');
    if(dock.dataset.tabSignature!==signature){renderAppDock();return;}
    const active=appActiveTab(),index=tabs.findIndex(([name])=>name===active);
    dock.style.setProperty('--os-app-active',String(Math.max(0,index)));
    dock.style.setProperty('--os-app-offset',(Math.max(0,index)*100)+'%');
    dock.style.setProperty('--os-app-y',(Math.max(0,index)*69)+'px');
    dock.querySelectorAll('[data-os-app-tab]').forEach(button=>{
      if(button.dataset.osAppTab===active)button.setAttribute('aria-current','page');
      else button.removeAttribute('aria-current');
      button.disabled=!appTabAllowed(button.dataset.osAppTab);
    });
  }
  function renderAppDock(){
    const dock=$('osAppDock');if(!dock)return;
    if(!appLayoutEnabled()){dock.hidden=true;dock.replaceChildren();delete dock.dataset.tabSignature;return;}
    const tabs=appLayoutTabs();
    dock.hidden=false;
    dock.dataset.tabSignature=tabs.map(([name])=>name).join('|');
    dock.style.setProperty('--os-app-count',String(tabs.length));
    dock.style.setProperty('--os-app-width',(100/tabs.length)+'%');
    dock.innerHTML='<div class="os-app-dock-rail"><span class="os-app-dock-indicator" aria-hidden="true"></span>'+
      tabs.map(([name,symbol,label])=>'<button type="button" class="os-app-dock-item" data-os-app-tab="'+name+'" aria-label="'+esc(label)+'" title="'+esc(label)+'"'+
        (appTabAllowed(name)?'':' disabled aria-disabled="true"')+'><span class="os-app-dock-symbol">'+icon(symbol)+'</span><span class="os-app-dock-label">'+esc(name==='enviar-mensagem'?'Enviar':label)+'</span></button>').join('')+'</div>';
    updateAppDock();
  }
  function appShortcutDraft(){
    if(!Array.isArray(state.appShortcutDraft)){
      const saved=savedAppShortcuts(),selected=saved===null?appDefaultShortcuts():saved;
      state.appShortcutDraft=selected.filter(name=>appTabAllowed(name)).slice(0,4);
      while(state.appShortcutDraft.length<4)state.appShortcutDraft.push('');
    }
    return state.appShortcutDraft;
  }
  function appShortcutEditor(){
    const draft=appShortcutDraft(),allowed=appShortcutChoices.filter(([name])=>appTabAllowed(name));
    const preview=[...draft.filter(Boolean).map(name=>appShortcutChoices.find(item=>item[0]===name)),appProfileShortcut];
    const fields=Array.from({length:4},(_,index)=>{
      const selected=draft[index]||'',item=appShortcutChoices.find(entry=>entry[0]===selected);
      return '<div class="os-app-shortcut-row"><span class="os-app-shortcut-number">'+(index+1)+'</span>'+
        '<span class="os-app-shortcut-icon" aria-hidden="true">'+icon(item?.[1]||'plus')+'</span>'+
        '<div class="os-app-shortcut-field"><label for="osAppShortcut'+index+'">Atalho '+(index+1)+'</label>'+
        '<select id="osAppShortcut'+index+'" data-os-app-shortcut="'+index+'" aria-label="Escolher atalho '+(index+1)+'">'+
        '<option value=""'+(selected?'':' selected')+'>Nenhum atalho</option>'+
        allowed.map(([name,,label])=>'<option value="'+name+'"'+(name===selected?' selected':'')+'>'+esc(label)+'</option>').join('')+
        '</select></div></div>';
    }).join('');
    return '<section class="os-card os-section-gap os-app-shortcut-settings" aria-labelledby="osAppShortcutsTitle">'+
      '<div class="os-card-header"><div><h2 id="osAppShortcutsTitle">Atalhos do modo Aplicativo</h2>'+
      '<p>Escolha até quatro atalhos. Perfil fica sempre na última posição.</p></div></div>'+
      '<div class="os-app-shortcuts-list">'+fields+
      '<div class="os-app-shortcut-row os-app-shortcut-locked"><span class="os-app-shortcut-number">5</span>'+
      '<span class="os-app-shortcut-icon" aria-hidden="true">'+icon('user')+'</span>'+
      '<div class="os-app-shortcut-fixed-copy"><strong>Perfil</strong><small>Atalho fixo</small></div>'+
      '<span class="os-app-shortcut-lock" aria-label="Não pode ser removido">'+icon('lock')+'</span></div></div>'+
      '<div class="os-app-shortcut-preview"><strong>Prévia da navegação</strong>'+
      '<div class="os-app-shortcut-preview-items" style="--os-preview-count:'+preview.length+'">'+preview.map(([,symbol,label])=>
        '<span class="os-app-shortcut-preview-item">'+icon(symbol)+'<small>'+esc(label==='Enviar mensagens'?'Enviar':label)+'</small></span>').join('')+'</div></div>'+
      '<p class="os-help">Personalização salva somente para esta conta neste dispositivo. As outras funções continuam em Perfil.</p>'+
      '<div class="os-form-actions os-app-shortcut-actions">'+
      button('Restaurar padrão','app-shortcuts-default','os-outline','refresh')+
      button('Salvar atalhos','app-shortcuts-save','','check')+'</div></section>';
  }
  function changeAppShortcut(index,route){
    if(!appLayoutEligible()||!Number.isInteger(index)||index<0||index>=4||
      (route!==''&&!appTabAllowed(route)))return;
    const draft=appShortcutDraft(),previous=draft[index],collision=route?draft.indexOf(route):-1;
    if(previous===route)return;
    if(collision>=0&&collision!==index)draft[collision]=previous;
    draft[index]=route;
    if(appearanceView()){
      refreshAppearanceView();$('osAppShortcut'+index)?.focus({preventScroll:true});
    }
  }
  function saveAppShortcuts(){
    if(!appLayoutEligible()||!appearanceView())return;
    const selected=appShortcutDraft().filter(Boolean);
    if(selected.length>4||new Set(selected).size!==selected.length||selected.some(name=>!appTabAllowed(name))){
      toast('Confira os atalhos antes de salvar.',true);return;
    }
    const key=appShortcutKey();
    if(!key){toast('Não foi possível identificar a conta para salvar os atalhos.',true);return;}
    try{localStorage.setItem(key,JSON.stringify(selected));}
    catch{toast('Não foi possível salvar os atalhos neste dispositivo.',true);return;}
    state.appShortcutDraft=null;
    renderAppDock();refreshAppearanceView();
    appearanceRoot()?.querySelector('[data-os-action=app-shortcuts-save]')?.focus({preventScroll:true});
    toast('Atalhos salvos. A navegação foi atualizada.');
  }
  function applyAppLayout(preference=null){
    const previous=state.layoutMode;
    state.layoutMode=appLayoutEligible()&&(preference||savedAppLayout())==='app'?'app':'classic';
    $('appView')?.classList.toggle('os-layout-app',state.layoutMode==='app');
    const dock=$('osAppDock');
    if(dock){
      if(state.layoutMode!=='app'){dock.hidden=true;dock.replaceChildren();}
      else if(previous!==state.layoutMode||!dock.firstElementChild)renderAppDock();
      else updateAppDock();
    }
    selectedNav();
  }
  function chooseAppLayout(mode){
    if(!appLayoutEligible()||!['classic','app'].includes(mode))return;
    let stored=false;
    try{const key=appLayoutKey();if(key){localStorage.setItem(key,mode);stored=true;}}catch{}
    applyAppLayout(mode);
    if(appearanceView()){
      refreshAppearanceView();
      appearanceRoot()?.querySelector('[data-os-layout="'+mode+'"]')?.focus({preventScroll:true});
    }
    toast('Layout '+(mode==='app'?'Aplicativo':'Clássico')+' ativado.'+(stored?'':' Esta escolha não pôde ser salva neste navegador.'));
  }
  function appProfileView(){
    const isAffiliate=affiliateWorkspace();
    const groups=isAffiliate?[
      ...affiliateNavigation.map(([heading,items])=>[heading,items.map(([route,,symbol])=>[route,symbol])]),
      ['Ajuda e conta',[['novidades','bell'],['ajuda','book'],['member','user']]],
    ]:subscriptionWorkspace()?[
      ['Visão geral',[['dashboard','dashboard']]],
      ['Atendimento e chatbot',[['dispositivos','phone'],['chatbot','bot'],['testar-chatbot','flask'],['templates','layers'],['mensagens-enviadas','fileCheck'],['diagnosticos','activity']]],
      ['Envios e campanhas',[['enviar-mensagem','send'],['programadas','calendarClock'],['campanhas','megaphone'],['massa','broadcast']]],
      ['Ferramentas',[['aquecimento','flame'],['evitar-banimento','shieldCheck'],['resolver-banimento','shieldAlert'],['extrator-contatos','usersSearch'],['adicionar-ao-grupo','userPlus']]],
      ['Ajuda e conta',[['novidades','bell'],['ajuda','book'],['member','user']]]
    ]:[
      ['Agenda e operação',[['dashboard','dashboard'],['agenda','calendar'],['servicos','scissors'],['hours','clock'],['clientes','users'],['funcionarios','badgeUser']]],
      ['Gestão do negócio',[['financeiro','wallet'],['desempenho','chart']]],
      ['Atendimento e relacionamento',[['inbox','chat'],['fidelizacao','gift'],['marketing','sparkles'],['consultor','bot']]],
      ['Site e configurações',[['site','globe'],['configuracoes','settings'],['plano','credit']]],
      ['Ajuda e conta',[['novidades','bell'],['ajuda','book'],['member','user']]]
    ];
    const sections=groups.map(([heading,items],i)=>{
      const allowed=items.filter(([route])=>route==='hours'?appTabAllowed('hours'):routePermitted(route));if(!allowed.length)return '';
      const rows=allowed.map(([route,symbol])=>
        '<button type="button" class="os-app-profile-item" '+(route==='hours'?'data-os-app-tab="hours"':'data-os-route="'+route+'"')+'><span class="os-app-profile-item-icon">'+icon(symbol)+'</span><span>'+esc(route==='hours'?'Horários':isAffiliate?routeLabel(route):routeNames[route])+'</span>'+icon('chevron')+'</button>').join('');
      const appearance=!personalAccount()&&(['Site e configurações','Configurações e conta'].includes(heading)||isAffiliate&&heading==='Configuração')&&settingsTabAllowed('appearance')?
        '<button type="button" class="os-app-profile-item" data-os-app-settings="appearance"><span class="os-app-profile-item-icon">'+icon('sun')+'</span><span>Aparência</span>'+icon('chevron')+'</button>':'';
      const logout=isAffiliate&&heading==='Ajuda e conta'?
        '<button type="button" class="os-app-profile-item" data-os-action="logout"><span class="os-app-profile-item-icon">'+icon('logout')+'</span><span>Sair com segurança</span>'+icon('chevron')+'</button>':'';
      return '<section class="os-app-profile-group" aria-labelledby="osAppProfileGroup'+i+'"><h2 id="osAppProfileGroup'+i+'">'+esc(heading)+'</h2><div class="os-app-profile-items">'+rows+appearance+logout+'</div></section>';
    }).join('');
    return '<div class="os-app-profile-view"><header class="os-app-profile-title"><h1>Perfil</h1><p>Seu negócio e todas as ferramentas do Orion.</p></header>'+
      '<div class="os-app-profile-hero"><span class="os-avatar" aria-hidden="true">'+esc(initials(tenant()?.name||'Orion'))+'</span><div><strong>'+esc(tenant()?.name||'Minha empresa')+'</strong><small>'+esc(state.bridge.user?.name||'Minha conta')+'</small></div></div>'+
      '<div class="os-app-profile-groups">'+sections+'</div></div>';
  }
  function appBlocksView(){
    const professionals=rows(state.data.professionals);
    const blocks=[...rows(state.data.scheduleBlocks).map(item=>({...item,_resource:'schedule_blocks'})),
      ...rows(state.data.timeOff).map(item=>({...item,_resource:'time_off'}))]
      .filter(item=>item.id&&item.starts_at&&item.ends_at)
      .sort((a,b)=>String(a.starts_at).localeCompare(String(b.starts_at))).slice(0,150);
    const header='<div class="os-app-blocks-head"><p class="os-help">Os bloqueios também aparecem na Agenda.</p>'+
      (writable()?button('Novo bloqueio','new-block','','plus'):'')+'</div>';
    if(!blocks.length)return '<section class="os-card">'+header+empty('block','Nenhum bloqueio registrado','Bloqueie um intervalo ou dia inteiro quando necessário.')+'</section>';
    return '<section class="os-card">'+header+'<div class="os-app-blocks-list">'+blocks.map(item=>{
      const professional=professionals.find(person=>person.id===item.professional_id);
      return '<button type="button" class="os-app-profile-item os-app-block-item" data-os-block="'+esc(item.id)+'" data-resource="'+esc(item._resource)+'"><span class="os-app-profile-item-icon">'+icon('block')+'</span><span><strong>'+esc(fmtDate(dateKey(new Date(item.starts_at))))+' · '+esc(timeLabel(item.starts_at))+'–'+esc(timeLabel(item.ends_at))+'</strong><small>'+esc(item.reason||'Horário bloqueado')+(professional?' · '+esc(professional.name):'')+'</small></span>'+icon('chevron')+'</button>';
    }).join('')+'</div></section>';
  }
  function appHoursView(){
    const mode=state.filters.appHoursView==='blocks'?'blocks':'hours';
    return '<section class="os-app-hours-view"><div class="os-app-hours-tabs" role="tablist" aria-label="Horários">'+
      [['hours','Dias de atendimento'],['blocks','Bloqueios']].map(([value,label])=>'<button type="button" role="tab" data-os-app-hours="'+value+'" aria-selected="'+(mode===value)+'">'+label+'</button>').join('')+
      '</div><div class="os-app-hours-panel" role="tabpanel">'+(mode==='blocks'?appBlocksView():settingsHours())+'</div></section>';
  }

  function drawer(open){
    const app=$('appView'),side=$('osSidebar');if(!app||!side)return;
    const wasOpen=app.classList.contains('os-menu-open');
    if(open){
      if(wasOpen)return;
      state.drawerTrigger=document.activeElement;
      app.classList.add('os-menu-open');$('osMenu').setAttribute('aria-expanded','true');
      side.querySelector('button')?.focus();
      return;
    }
    const trigger=state.drawerTrigger;state.drawerTrigger=null;
    if(!wasOpen)return;
    app.classList.remove('os-menu-open');$('osMenu').setAttribute('aria-expanded','false');
    if(trigger?.isConnected)trigger.focus?.({preventScroll:true});
  }
  function resetPeriod(){const today=dateKey(),d=dayDate(today);d.setUTCMonth(d.getUTCMonth()+1,0);state.filters.periodStart=today.slice(0,8)+'01';state.filters.periodEnd=d.toISOString().slice(0,10);state.filters.performancePeriod='month';state.filters.performanceDay=today;}
  function preservePerformancePeriod(nextRoute){
    const f=state.filters;
    if(state.route==='desempenho'&&nextRoute!=='desempenho')f.performanceRange={periodStart:f.periodStart,periodEnd:f.periodEnd,performancePeriod:f.performancePeriod,performanceDay:f.performanceDay};
    if(nextRoute==='desempenho'&&state.route!=='desempenho'){
      if(f.performanceRange)Object.assign(f,f.performanceRange);
      else setPerformancePeriod(f.performancePeriod||'month');
    }
  }
  function legacyOpened(route){disposeAffiliate();stopHomeLive();if(state.mounted&&subscriptionWorkspace()&&!routePermitted(route)){void open(fallbackRoute(),{force:true});return;}if(route==='cadastros'){void open(subscriptionWorkspace()?'dashboard':'configuracoes',{force:true});return;}if(!state.mounted||!legacyPages.has(route))return;if(platformAdminOnlyPages.has(route)&&state.bridge.user?.role!=='admin'){void open('dashboard',{force:true});return;}clearSiteLookups();preservePerformancePeriod(route);state.route=route;state.load++;state.filters.agendaTablet=false;clearInterval(state.clockTimer);$('appView')?.classList.remove('os-tablet-mode');closeNotifications();closeDialog();selectedNav();$('page-suite').classList.add('hidden');$('osConsultantFab')?.classList.add('hidden');drawer(false);document.title=routeLabel(route)+' · Orion';if(route==='member')renderMemberAccount();}
  async function open(route,options={}){
    if(route!=='dashboard')stopHomeLive();
    route=routeAliases.get(route)||route;
    const navigationRead=state.navigationRead=(state.navigationRead||0)+1;state.pendingRoute=route;
    if(route==='cadastros')route=subscriptionWorkspace()?'dashboard':'configuracoes';
    if(!appPages.has(route))route='dashboard';
    // Never open the legacy operator console from a member/support bookmark,
    // stale URL, programmatic link or previous account's navigation state.
    if(platformAdminOnlyPages.has(route)&&state.bridge.user?.role!=='admin')route='dashboard';
    if(state.busy&&!options.force)return;
    // The platform-admin customer directory is account-wide; it must remain
    // reachable even when the operator has no selected business context.
    if(route==='member'&&state.bridge.user?.role==='admin'){
      clearSiteLookups();
      legacyOpened(route);
      state.bridge.openLegacy?.(route);
      return;
    }
    clearSiteLookups();
    window.OrionSubscriptionAudience?.unmount();window.OrionSubscriptionNumberCheck?.unmount();window.OrionSubscriptionWhatsappLink?.unmount();window.OrionSubscriptionGroupAdd?.unmount();window.OrionSubscriptionGroupContacts?.unmount();window.OrionSubscriptionDirectMessages?.unmount();window.OrionSubscriptionBulkMessages?.unmount();window.OrionSubscriptionScheduledMessages?.unmount();window.OrionSubscriptionCampaigns?.unmount();window.OrionSubscriptionDiagnostics?.unmount();window.OrionSubscriptionSentMessages?.unmount();window.OrionSubscriptionTemplates?.unmount();window.OrionSubscriptionChatbotTest?.unmount();window.OrionSubscriptionChatbot?.unmount();window.OrionSubscriptionDevices?.unmount();window.OrionSubscriptionDashboard?.unmount();window.OrionChannels?.unmount();window.OrionAutomations?.unmount();window.OrionCommunication?.unmount();window.OrionInbox?.unmount();window.OrionDentalDirectory?.unmount();window.OrionDentalClinic?.unmount?.();
    if(!tenant()){
      preservePerformancePeriod(route);state.route=route;state.load++;closeNotifications();closeDialog(true);drawer(false);
      document.querySelectorAll('#appView .content>.page').forEach(p=>p.classList.toggle('hidden',p.id!=='page-suite'));$('osConsultantFab')?.classList.add('hidden');selectedNav();
      const error=businessAccessError();
      pageHTML(error?title('Acesso à sua empresa','Confira o vínculo da sua conta.')+'<div class="os-card"><p class="os-notice os-error" role="alert">'+esc(error)+'</p>'+button('Verificar novamente','business-context-retry','os-outline','refresh')+'</div>':state.bridge.businessContextReady===false?loading('Conferindo o acesso à sua empresa…'):title('Sua empresa','Conclua o cadastro do negócio para continuar.')+'<div class="os-card">'+empty('users','Nenhuma empresa vinculada','Esta conta ainda não possui uma empresa disponível.')+'</div>');
      try{const url=new URL(location.href);url.searchParams.delete('empresa');history.replaceState({...window.OrionSubscriptionSentMessages?.navigationState?.(),...window.OrionSubscriptionDiagnostics?.navigationState?.(),...window.OrionSubscriptionGroupAdd?.navigationState?.(),...window.OrionSubscriptionGroupContacts?.navigationState?.(),...window.OrionSubscriptionDirectMessages?.navigationState?.(),...window.OrionSubscriptionBulkMessages?.navigationState?.(),...window.OrionSubscriptionScheduledMessages?.navigationState?.(),...window.OrionSubscriptionCampaigns?.navigationState?.()},'',url.pathname+url.search);}catch{}
      return;
    }
    const permissionEpoch=state.epoch,permissionTenant=state.tenantId;
    if(!options.permissionsChecked&&!platformWorkspace()){
      if(!state.entitlements){
         const pendingHome=subscriptionWorkspace()&&route==='dashboard';
         const placeholder=pendingHome&&window.OrionSubscriptionDashboard?.placeholder?.();
         pageHTML(placeholder?'<div id="osPageBody">'+placeholder+'</div>':
           loading(subscriptionWorkspace()?'Conferindo o acesso à sua empresa…':'Conferindo seu plano e permissões…'));
         $('osConsultantFab')?.classList.add('hidden');
       }
      await refreshPermissions();
      if(!state.mounted||permissionEpoch!==state.epoch||permissionTenant!==state.tenantId||navigationRead!==state.navigationRead)return;
    }
    if(route==='configuracoes'&&personalAccount()&&(personalSettingsTab(state.filters.settingsTab)||!businessSettingsAvailable())){
      state.filters.accountTab=state.filters.settingsTab==='account'?'profile':'appearance';
      state.filters.settingsTab='general';route='member';
    }
    if(deliveryPreview()&&route==='dashboard')route=deliveryDashboardRoute;
    if(!routePermitted(route))route=fallbackRoute();
    if(route!=='enviar-mensagem'){
      try{const url=new URL(location.href);if(state.route==='enviar-mensagem'||url.searchParams.get('aba')==='enviar-mensagem'){url.searchParams.delete('message_id');history.replaceState(history.state,'',url.pathname+url.search);}}catch{}
    }
    if(route!=='massa'){
      try{const url=new URL(location.href);if(state.route==='massa'||url.searchParams.get('aba')==='massa'){for(const key of ['batch_id','view'])url.searchParams.delete(key);history.replaceState(history.state,'',url.pathname+url.search);}}catch{}
    }
    if(route!=='programadas'){
      try{const url=new URL(location.href);if(state.route==='programadas'||url.searchParams.get('aba')==='programadas'){for(const key of ['schedule_id','run_id','view'])url.searchParams.delete(key);history.replaceState(history.state,'',url.pathname+url.search);}}catch{}
    }
    if(route!=='campanhas'){
      try{const url=new URL(location.href);if(state.route==='campanhas'||url.searchParams.get('aba')==='campanhas'){for(const key of ['campaign_id','group_id','view'])url.searchParams.delete(key);history.replaceState(history.state,'',url.pathname+url.search);}}catch{}
    }
    if(route!=='diagnosticos'){
      try{const url=new URL(location.href);if(state.route==='diagnosticos'||url.searchParams.get('aba')==='diagnosticos'){url.searchParams.delete('device_id');history.replaceState(history.state,'',url.pathname+url.search);}}catch{}
    }
    if(route!=='testar-chatbot'){
      try{const url=new URL(location.href);if(state.route==='testar-chatbot'||url.searchParams.get('aba')==='testar-chatbot'){url.searchParams.delete('device_id');url.searchParams.delete('reply_id');history.replaceState(history.state,'',url.pathname+url.search);}}catch{}
    }
    if(legacyPages.has(route)){
      if(route==='dispositivo'&&!['support','admin'].includes(state.bridge.user?.role)){toast('Seu acesso não inclui a operação do WhatsApp.',true);return;}
      if(route==='member'&&['support','admin'].includes(state.bridge.user?.role)){route='configuracoes';}else{legacyOpened(route);state.bridge.openLegacy?.(route);return;}
    }
    state.pendingRoute=null;clearTimeout(state.agendaSearchTimer);preservePerformancePeriod(route);state.route=route;state.load++;if(route!=='agenda')state.filters.agendaTablet=false;closeNotifications();closeDialog();drawer(false);state.bridge.onRouteChange?.(route);$('page-suite').dataset.osCurrentRoute=route;$('osConsultantFab')?.classList.toggle('hidden',!permitted('consultant.ai')||['agenda','inbox'].includes(route));
    document.querySelectorAll('#appView .content>.page').forEach(p=>p.classList.toggle('hidden',p.id!=='page-suite'));
    selectedNav();document.title=routeLabel(route)+' · Orion';
    try{const url=new URL(location.href);url.searchParams.set('aba',route);url.searchParams.delete('empresa');history.replaceState({...window.OrionSubscriptionSentMessages?.navigationState?.(),...window.OrionSubscriptionDiagnostics?.navigationState?.(),...window.OrionSubscriptionGroupAdd?.navigationState?.(),...window.OrionSubscriptionGroupContacts?.navigationState?.(),...window.OrionSubscriptionDirectMessages?.navigationState?.(),...window.OrionSubscriptionBulkMessages?.navigationState?.(),...window.OrionSubscriptionScheduledMessages?.navigationState?.(),...window.OrionSubscriptionCampaigns?.navigationState?.(),orionSuite:route},'',url.pathname+url.search);}catch{}
    if(!options.keepScroll)window.scrollTo({top:0,behavior:'instant'});
    if(affiliatePanelRoute(route)){await renderAffiliateView();return;}
    renderRoute(options);await loadRoute(options);
    if(route==='agenda'&&tenant()){
      const target=new URLSearchParams(location.search).get('agendamento');
      if(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(target||'')){
        const url=new URL(location.href);url.searchParams.delete('agendamento');history.replaceState({},'',url.pathname+url.search);
        await showAppointmentDetail(target);
      }
    }
  }
  function renderRoute(options={}){
    const f=state.filters,can=writable();$('appView').classList.toggle('os-tablet-mode',state.route==='agenda'&&f.agendaTablet);clearInterval(state.clockTimer);
    const readOnly=tenant()&&!can?'<div class="os-notice os-readonly">'+icon('lock')+'<p>Seu acesso a esta empresa é somente para consulta.</p></div>':'';
    if(deliveryPreview()&&state.route==='clientes'&&!['active','inactive','all'].includes(f.customerStatus)){f.customerStatus='active';f.customerOffset=0;}
    let html='';
    if(state.route===deliveryCatalogRoute)html='<div id="osPageBody">'+loading('Carregando o catálogo…')+'</div>';
    if(state.route===deliveryDashboardRoute)html='<div id="osPageBody">'+loading('Carregando o dashboard…')+'</div>';
    if(state.route===deliveryContainersRoute)html='<div id="osPageBody">'+loading('Carregando vasilhames…')+'</div>';
    if(state.route===deliveryCreditRoute)html='<div id="osPageBody">'+loading('Carregando vendas a prazo…')+'</div>';
    if(state.route===deliveryFiscalRoute)html='<div id="osPageBody">'+loading('Carregando documentos fiscais…')+'</div>';
    if(state.route===deliveryReportRoute)html='<div id="osPageBody">'+loading('Carregando o relatório…')+'</div>';
    if(state.route===deliveryFleetRoute)html='<div id="osPageBody">'+loading('Carregando Controle de Frota…')+'</div>';
    if(state.route===deliveryLogisticsRoute)html='<div id="osPageBody">'+loading('Carregando logística…')+'</div>';
    if(state.route===deliveryCouriersRoute)html='<div id="osPageBody">'+loading('Carregando entregadores…')+'</div>';
    if(state.route===deliveryStoreRoute)html='<div id="osPageBody">'+loading('Carregando loja…')+'</div>';
    if([deliveryOrdersRoute,deliveryDispatchRoute].includes(state.route))html='<div id="osPageBody">'+loading('Carregando pedidos…')+'</div>';
    if(state.route==='afiliados-whatsapp')html='<div id="osPageBody">'+routeButton('Voltar a Conexões e destinos','afiliados-conexoes','os-ghost','left')+'<section id="osSubscriptionDevices"></section></div>';
    if(state.route==='dispositivos')html='<div id="osPageBody"><section id="osSubscriptionDevices"></section></div>';
    if(state.route===deliveryWhatsAppRoute)html=title('Conectar WhatsApp','Gerencie a conexão e o atendimento automático dos pedidos.')+
      '<div id="osPageBody"><section id="osDeliveryAssistant" class="os-card os-section-gap">'+loading('Carregando atendente…')+'</section><section id="osSubscriptionDevices"></section></div>';
    if(state.route==='verificador-numeros')html='<div id="osPageBody"><section id="osSubscriptionNumberCheck"></section></div>';
    if(state.route==='link-whatsapp')html='<div id="osPageBody"><section id="osSubscriptionWhatsappLink"></section></div>';
    if(state.route==='contatos')html='<div id="osPageBody"><section id="osSubscriptionAudience"></section></div>';
    if(state.route==='grupos-contatos')html='<div id="osPageBody"><section id="osSubscriptionAudience"></section></div>';
    if(state.route==='adicionar-ao-grupo')html='<div id="osPageBody"><section id="osSubscriptionGroupAdd"></section></div>';
    if(state.route==='extrator-contatos')html='<div id="osPageBody"><section id="osSubscriptionGroupContacts"></section></div>';
    if(state.route==='enviar-mensagem')html='<div id="osPageBody"><section id="osSubscriptionDirectMessages"></section></div>';
    if(state.route==='massa')html='<div id="osPageBody"><section id="osSubscriptionBulkMessages"></section></div>';
    if(state.route==='programadas')html='<div id="osPageBody"><section id="osSubscriptionScheduledMessages"></section></div>';
    else if(state.route==='campanhas')html='<div id="osPageBody"><section id="osSubscriptionCampaigns"></section></div>';
    if(state.route==='diagnosticos')html='<div id="osPageBody"><section id="osSubscriptionDiagnostics"></section></div>';
    if(state.route==='mensagens-enviadas')html='<div id="osPageBody"><section id="osSubscriptionSentMessages"></section></div>';
    if(state.route==='templates')html='<div id="osPageBody"><section id="osSubscriptionTemplates"></section></div>';
    if(state.route==='chatbot')html='<div id="osPageBody"><section id="osSubscriptionChatbot"></section></div>';
    if(state.route==='testar-chatbot')html='<div id="osPageBody"><section id="osSubscriptionChatbotTest"></section></div>';
    if(state.route==='ajustes-odonto')html=dentalSetupPage();
    if(Object.hasOwn(dentalViews,state.route)){
      const chairSettings=state.route==='consultorios-odonto'&&dentalSettingsAllowed()?
        '<button type="button" class="os-button os-outline" data-os-route="configuracoes" data-os-dental-setting="dental-chairs">'+icon('settings')+'Configurar consultórios</button>':'';
      const opportunities=state.route==='orcamentos-odonto'&&routePermitted('vendas-odonto')?
        routeButton('Oportunidades','vendas-odonto','os-outline','layers'):'';
      html=title(options.dentalTeam?'Acessos clínicos':routeLabel(state.route),'',chairSettings+opportunities)+'<div id="osPageBody"><section id="osDentalClinic"></section></div>';
    }
    if(state.route==='pacientes-odonto')html='<div id="osPageBody"><section id="osDentalDirectory"></section></div>';
    if(state.route==='vendas-odonto')html=title('Vendas','',writable()?button('Nova oportunidade','dental-opportunity-new','','plus'):'')+
      dentalSalesSearchForm()+dentalSalesPeriodForm()+'<div id="osPageBody">'+loading('Carregando oportunidades…')+'</div>';
    if(state.route==='inbox')html=title(routeLabel('inbox'),'Acompanhe suas conversas e atendimentos.')+'<div id="osPageBody"><div id="osInboxHost"></div></div>';
    if(state.route==='dashboard'){html=subscriptionWorkspace()?'<div id="osPageBody"><section id="osSubscriptionDashboard">'+(window.OrionSubscriptionDashboard?.placeholder?.()||loading('Preparando seu painel…'))+'</section></div>':'<div id="osPageBody">'+loading('Carregando o resumo do seu negócio…')+'</div>';}
    if(state.route==='perfil'&&appLayoutEnabled())html='<div id="osPageBody">'+appProfileView()+'</div>';
    if(state.route==='agenda')html=agendaFrame(readOnly);
    if(state.route==='clientes'&&deliveryPreview()&&window.OrionDeliveryCRM)html=window.OrionDeliveryCRM.shell({...deliveryCrmView(),filters:f,readOnly});
    else if(state.route==='clientes')html='<div class="os-title-row os-client-heading'+(deliveryPreview()?' os-delivery-title':'')+'"><div>'+
      (deliveryPreview()?'<span class="os-delivery-kicker">'+icon('users')+' Clientes e CRM</span>':'')+'<h1>'+esc(routeLabel('clientes'))+'</h1><p id="osCustomersCount">'+(dedicatedPatients()?'Carregando contatos…':dentalWorkspace()?'Carregando pacientes…':'Carregando clientes…')+'</p></div><div class="os-actions">'+button(dedicatedPatients()?'Novo contato':dentalWorkspace()?'Novo paciente':!deliveryPreview()&&f.customerStatus==='fixed'?'Novo fixo':'Novo cliente',!deliveryPreview()&&!dentalWorkspace()&&f.customerStatus==='fixed'?'new-fixed-client':'new-customer','','plus',can?'':'disabled')+'</div></div>'+readOnly+'<div class="os-search os-client-search">'+icon('search')+'<input id="osCustomerSearch" type="search" placeholder="Buscar por nome ou telefone..." aria-label="Buscar clientes por nome, telefone ou e-mail" value="'+esc(f.customerQuery)+'"></div><div class="os-client-filters"><div class="os-pill-tabs" role="tablist" aria-label="Situação dos clientes">'+(dentalWorkspace()||deliveryPreview()?[['active','Ativos'],['inactive','Inativos']]:[['active','Ativos'],['fixed','Fixos'],['at_risk','Em risco']]).map(([v,label])=>'<button type="button" class="os-pill-tab" role="tab" aria-selected="'+(f.customerStatus===v)+'" data-os-customer-status="'+v+'">'+label+'</button>').join('')+'</div>'+(dentalWorkspace()?'':button('Aniversariantes','customer-birthdays',f.customerStatus==='birthday'?'':'os-outline','gift','aria-pressed="'+(f.customerStatus==='birthday')+'"'))+'<button class="os-icon-button" type="button" data-os-action="export-customers" title="Exportar clientes em CSV" aria-label="Exportar clientes em CSV">'+icon('download')+'</button></div>'+(f.customerStatus==='at_risk'?'<div class="os-client-risk"><span>Sem retornar há mais de</span>'+[30,60,90].map(n=>'<button class="os-button os-small '+(f.customerRisk===n?'':'os-outline')+'" type="button" data-os-customer-risk="'+n+'">'+n+' dias</button>').join('')+'</div>':f.customerStatus==='birthday'?'<p class="os-help" style="margin-bottom:16px">Aniversariantes desta semana, de domingo a sábado.</p>':'')+'<div id="osPageBody">'+loading('Carregando clientes…')+'</div>';
    if(state.route==='servicos')html=title(routeLabel('servicos'),dentalWorkspace()?'Cadastre os procedimentos oferecidos pela clínica, com duração e valores.':'Cadastre, ative e organize os serviços oferecidos pela sua empresa.')+readOnly+'<div id="osPageBody">'+loading('Carregando serviços…')+'</div>';
    if(state.route==='funcionarios'){
      const dental=dentalReceptionEnabled(),tabs=dental?[['professionals','Cadastrados'],...(permitted('settings.manage')?[['permissions','Equipe e permissões']]:[])]:[['professionals','Profissionais'],['permissions','Equipe & Permissões']];
      html=title(routeLabel('funcionarios'),dental?'Cadastre a equipe clínica e organize os horários.':'Gerencie os profissionais, a equipe e as permissões de acesso ao painel.',
        dental&&can?button('Novo profissional','new-professional','','plus'):
          dentalSettingsAllowed()?routeButton('Ajustes da clínica','ajustes-odonto','os-outline','settings'):'')+readOnly+
        '<div class="os-pill-tabs os-staff-tabs" role="tablist" aria-label="'+(dental?'Equipe clínica':'Funcionários')+'">'+tabs.map(([v,l])=>
          '<button type="button" class="os-pill-tab" role="tab" aria-selected="'+(f.staffTab===v)+'" data-os-staff-tab="'+v+'">'+l+'</button>').join('')+
        '</div><div id="osPageBody">'+loading('Carregando profissionais…')+'</div>';
    }
    if(state.route==='financeiro'&&deliveryPreview())html=deliveryFinanceHeading(can)+readOnly+'<div id="osPageBody">'+loading('Carregando movimentações…')+'</div>';
    else if(state.route==='financeiro')html='<div class="os-title-row os-finance-heading">'+
      '<div class="os-finance-title-line"><h1>Financeiro</h1></div>'+
      '<div class="os-actions os-finance-toolbar os-finance-period-row">'+financeMonthPicker()+button('Hoje','finance-today','os-outline os-small')+button('Novo lançamento','new-expense','os-finance-add','plus',can?'':'disabled')+'</div></div>'+
      readOnly+'<div id="osPageBody">'+loading('Carregando movimentações…')+'</div>';
    if(state.route==='desempenho')html='<div class="os-title-row os-finance-heading os-performance-heading"><div class="os-finance-title-line"><h1>'+esc(routeLabel('desempenho'))+'</h1></div><div class="os-actions">'+button('Atualizar','refresh-performance','os-outline os-small','refresh')+'</div></div>'+performancePeriodFilters()+'<div id="osPageBody">'+loading('Calculando o desempenho…')+'</div>';
    if(state.route==='marketing')html=title('Marketing IA','Mensagens automáticas, recuperação de clientes e campanhas em um só lugar')+readOnly+'<div id="osPageBody">'+loading('Carregando campanhas…')+'</div>';
    if(state.route==='site')html=title(dentalWorkspace()?'Agendamento online':'Meu Site',dentalWorkspace()?
      'Link opcional para pacientes. A equipe pode marcar consultas diretamente pela Agenda.':'Acompanhe os acessos e agendamentos da sua página.')+
      readOnly+'<div id="osPageBody">'+loading('Carregando sua página…')+'</div>';
    if(state.route==='fidelizacao')html=title('Fidelização','Programa de pontos, cupons automáticos e ações de retenção para trazer o cliente de volta.')+readOnly+'<div id="osPageBody">'+loading('Carregando o programa de fidelidade…')+'</div>';
    if(state.route==='consultor')html=title('Consultor IA','Encontre oportunidades a partir dos dados do seu negócio.')+'<div id="osPageBody">'+loading('Analisando os dados disponíveis…')+'</div>';
    if(state.route==='plano')html='<div id="osPageBody">'+loading('Consultando os planos do Orion…')+'</div>';
    if(state.route==='configuracoes'){
      const hours=appLayoutEnabled()&&state.filters.settingsTab==='hours';
      const heading=hours?title('Horários','Expediente, pausas e bloqueios dos profissionais.'):
        dentalWorkspace()?title('Ajustes da clínica',''):title('Configurações','Gerencie sua empresa, horários e preferências.');
      html=heading+'<div id="osPageBody">'+loading(hours?'Carregando horários…':'Carregando configurações…')+'</div>';
    }
    if(['ajuda','aquecimento','evitar-banimento','resolver-banimento'].includes(state.route))html='<div id="osPageBody"></div>';
    if(state.route==='novidades')html=title('Novidades','O que você já pode fazer no seu painel Orion.')+'<div id="osPageBody"></div>';
    pageHTML(html);
  }
  function periodFilters(){
    const dates=[['osPeriodStart','start_date','De',state.filters.periodStart],['osPeriodEnd','end_date','Até',state.filters.periodEnd]];
    return '<form id="osPeriodForm" class="os-form">'+
      '<div class="os-form-grid os-period-dates">'+dates.map(([id,name,label,value])=>'<div class="os-field"><label for="'+id+'">'+label+'</label><input id="'+id+'" name="'+name+'" type="date" value="'+esc(value)+'" required></div>').join('')+'</div>'+
      '<div class="os-form-actions">'+button('Este mês','period-month','os-outline','calendar')+'<button type="submit" class="os-button">Aplicar</button></div></form>';
  }
  function deliveryFinanceRange(){
    const f=state.filters,today=dateKey(),month=today.slice(0,7),last=dayDate(month+'-01');last.setUTCMonth(last.getUTCMonth()+1,0);
    const start=f.periodStart,end=f.periodEnd,chosen=f.financeRangeChoice;
    if(chosen?.start===start&&chosen?.end===end)return chosen.type;
    if(start===today&&end===today)return 'today';
    if(start===shiftDay(today,-6)&&end===today)return 'week';
    if(start===shiftDay(today,-29)&&end===today)return '30';
    if(start&&end&&start.endsWith('-01')&&start.slice(0,7)===end.slice(0,7)){
      const d=dayDate(start);d.setUTCMonth(d.getUTCMonth()+1,0);
      if(end===d.toISOString().slice(0,10))return 'month';
    }
    return 'custom';
  }
  function deliveryFinanceHeading(can){
    return '<header class="os-title-row os-delivery-title"><div><span class="os-delivery-kicker">'+icon('wallet')+' Gestão financeira</span><h1>Financeiro</h1><p>Entradas, saídas e movimentações do seu negócio.</p></div><div class="os-actions">'+
      button('Novo lançamento','new-expense','','plus',can?'':'disabled')+'</div></header>';
  }
  function deliveryFinanceSegments(items,selected,action,attribute,label,quick=false){
    return '<div class="'+(quick?'odd-period-quick':'odd-segments')+'" role="group" aria-label="'+esc(label)+'">'+items.map(([key,text])=>
      '<button type="button" data-os-action="'+action+'" '+attribute+'="'+key+'" aria-pressed="'+(selected===key)+'">'+esc(text)+'</button>').join('')+'</div>';
  }
  function deliveryFinancePanel(id,title,caption,content,action='',full=false){
    return '<section class="os-card os-delivery-dashboard-panel" data-delivery-section="'+id+'"'+(full?' data-full-width':'')+' aria-labelledby="osFinanceHeading-'+id+'"><header><div><h2 id="osFinanceHeading-'+id+'">'+esc(title)+'</h2>'+(caption?'<p>'+esc(caption)+'</p>':'')+'</div>'+action+'</header>'+content+'</section>';
  }
  function deliveryFinancePeriod(){
    const f=state.filters,active=deliveryFinanceRange();
    const dateLabel=active==='today'?fmtDate(f.periodStart):fmtDate(f.periodStart)+' – '+fmtDate(f.periodEnd);
    return deliveryFinancePanel('period','Período',dateLabel,
      '<div class="odd-period-form">'+deliveryFinanceSegments([['today','Hoje'],['week','7 dias'],['30','30 dias'],['month','Mês']],active,'finance-range','data-finance-range','Período financeiro',true)+'</div>',
      button('Personalizado','custom-period','os-ghost os-small','calendar','aria-pressed="'+(active==='custom')+'"'));
  }
  function setDeliveryFinanceRange(value){
    const f=state.filters,today=dateKey();if(!['today','week','30','month'].includes(value))return false;
    if(value==='month')setMonth(today.slice(0,7));
    else{f.periodStart=shiftDay(today,value==='today'?0:value==='week'?-6:-29);f.periodEnd=today;}
    f.financeOffset=0;f.financeChartGroup='';f.financeChartIndex=null;f.financeRangeChoice={type:value,start:f.periodStart,end:f.periodEnd};return true;
  }
  function deliveryFinanceAvailable(value){return value!==null&&value!==undefined&&Number.isSafeInteger(Number(value));}
  function deliveryCompactMetric(label,amount,symbol,tone,attribute=''){
    return '<article class="os-card os-delivery-dashboard-metric" data-density="compact" '+attribute+
      ' data-tone="'+esc(tone)+'"><div class="os-delivery-dashboard-metric-label"><span class="os-square-icon">'+icon(symbol)+
      '</span><span>'+esc(label)+'</span></div><strong>'+esc(amount)+'</strong></article>';
  }
  function deliveryFinanceMetrics(s){
    const available=deliveryFinanceAvailable,value=key=>available(s[key])?money(s[key]):'—';
    // Shared Dashboard card, compact when the metric does not need a caption.
    const card=(key,label,amount,symbol,tone)=>deliveryCompactMetric(label,amount,symbol,tone,'data-finance-kpi="'+key+'"');
    const income=number(s.income_cents),balance=number(s.balance_cents);
    const margin=income>0&&available(s.balance_cents)?new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1}).format(balance/income*100)+'%':'—';
    return '<div class="os-delivery-dashboard-metrics" data-finance-metrics aria-label="Indicadores financeiros">'+
      card('income_cents','Entradas',value('income_cents'),'chart','revenue')+
      card('expense_cents','Saídas',value('expense_cents'),'arrowDown','warning')+
      card('balance_cents','Resultado',value('balance_cents'),'wallet',balance<0?'warning':'success')+
      card('pending_income_cents','A receber',value('pending_income_cents'),'clock','primary')+
      card('pending_expense_cents','A pagar',value('pending_expense_cents'),'calendarClock','warning')+
      card('margin','Margem de caixa',margin,'activity','violet')+'</div>';
  }
  function deliveryFinanceChartSeries(aggregate){
    const f=state.filters,s=aggregate.summary||aggregate,start=f.periodStart,end=f.periodEnd;
    const days=Math.round((dayDate(end)-dayDate(start))/86400000)+1;
    if(!Number.isFinite(days)||days<1||days>366)return {series:[],group:'day'};
    const group=['day','week','month'].includes(f.financeChartGroup)?f.financeChartGroup:days<=14?'day':days<=90?'week':'month';
    const buckets=new Map(),dayBucket=day=>group==='month'?day.slice(0,7)+'-01':group==='week'?shiftDay(start,Math.floor((dayDate(day)-dayDate(start))/604800000)*7):day;
    for(let i=0;i<days;i++){const day=shiftDay(start,i),key=dayBucket(day);if(!buckets.has(key))buckets.set(key,{date:day,end:day,income_cents:0,expense_cents:0});else buckets.get(key).end=day;}
    for(const row of rows(aggregate.daily||s.daily)){const day=String(row.date||'');if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||day<start||day>end)continue;const bucket=buckets.get(dayBucket(day));if(bucket){bucket.income_cents+=number(row.income_cents);bucket.expense_cents+=number(row.expense_cents);}}
    return {series:[...buckets.values()],group};
  }
  function deliveryFinanceChartGeometry(series){
    const max=Math.max(100,...series.flatMap(row=>[number(row.income_cents),number(row.expense_cents)])),target=max/3,power=Math.pow(10,Math.floor(Math.log10(target)));
    const unit=([1,2,5,10].find(v=>v*power>=target)||10)*power,ceiling=3*Math.max(100,unit);
    const x=i=>series.length<=1?300:12+i*576/(series.length-1),y=v=>190-Math.max(0,v)/ceiling*178;
    return {ceiling,x,y};
  }
  function deliveryFinancePointLabel(row){return row.date===row.end?fmtDate(row.date):fmtDate(row.date)+' a '+fmtDate(row.end);}
  function deliveryFinanceCashChart(aggregate){
    const {series,group}=deliveryFinanceChartSeries(aggregate),f=state.filters;
    const controls='<div class="odd-chart-controls">'+deliveryFinanceSegments([['day','Dia'],['week','Semana'],['month','Mês']],group,'finance-chart-group','data-finance-group','Agrupamento do fluxo de caixa')+'</div>';
    const hasMovement=series.some(row=>row.income_cents>0||row.expense_cents>0);
    const stats='<div class="os-chart-legend"><span><i style="background:var(--os-primary)"></i>Entradas</span><span><i style="background:var(--os-danger)"></i>Saídas</span></div>';
    if(!hasMovement)return controls+stats+empty('chart','Nenhuma movimentação liquidada','O gráfico será preenchido quando houver entradas ou saídas pagas no período.');
    const {ceiling,x,y}=deliveryFinanceChartGeometry(series);
    const last=series.findLastIndex(row=>row.income_cents>0||row.expense_cents>0);
    const index=Math.min(series.length-1,Math.max(0,Number.isInteger(f.financeChartIndex)?f.financeChartIndex:last)),point=series[index];
    const line=key=>series.map((row,i)=>(i?'L':'M')+x(i).toFixed(2)+' '+y(row[key]).toFixed(2)).join(' ');
    const grid=[0,1,2,3].map(i=>'<line x1="0" x2="600" y1="'+(12+178*i/3)+'" y2="'+(12+178*i/3)+'"/>').join('');
    const compact=new Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:1});
    const axisValue=v=>v<100000?money(v):'R$ '+compact.format(v/100);
    const ticks=[0,1,2,3].map(i=>'<span style="top:'+((12+178*i/3)/202*100)+'%">'+esc(axisValue(Math.round(ceiling*(3-i)/3)))+'</span>').join('');
    const count=Math.min(5,series.length),indexes=[...new Set(Array.from({length:count},(_,i)=>Math.round(i*(series.length-1)/Math.max(1,count-1))))];
    const shortDate=row=>group==='month'?new Intl.DateTimeFormat('pt-BR',{month:'short',timeZone:'UTC'}).format(dayDate(row.date)):row.date.slice(8,10)+'/'+row.date.slice(5,7);
    const position=(key)=>'left:'+x(index)/6+'%;top:'+y(point[key])/202*100+'%';
    return controls+stats+'<div class="odd-chart-readout" id="osFinanceChartDetail" aria-live="polite" aria-atomic="true"><span data-finance-date>'+esc(deliveryFinancePointLabel(point))+'</span><strong data-finance-in>Entradas: '+money(point.income_cents)+'</strong><strong data-finance-out>Saídas: '+money(point.expense_cents)+'</strong><span data-finance-net>Resultado: '+money(point.income_cents-point.expense_cents)+'</span></div>'+
      '<div class="odd-plot"><div class="odd-y-labels" aria-hidden="true">'+ticks+'</div><div class="odd-plot-main"><div class="odd-plot-stage"><svg data-finance-plot data-finance-index="'+index+'" tabindex="0" viewBox="0 0 600 202" preserveAspectRatio="none" role="img" aria-label="Fluxo de caixa. Use as setas para explorar os valores." aria-describedby="osFinanceChartDetail"><g class="odd-plot-grid">'+grid+'</g><path class="odd-plot-line" d="'+line('income_cents')+'"/><path class="odd-plot-line" style="stroke:var(--os-danger)" d="'+line('expense_cents')+'"/><line class="odd-plot-marker" x1="'+x(index)+'" x2="'+x(index)+'" y1="12" y2="190"/></svg>'+
      '<span class="odd-plot-dot" data-finance-dot="income_cents" aria-hidden="true" style="'+position('income_cents')+'"></span><span class="odd-plot-dot" data-finance-dot="expense_cents" aria-hidden="true" style="'+position('expense_cents')+';background:var(--os-danger)"></span></div>'+
      '<div class="odd-chart-axis" aria-hidden="true">'+indexes.map((i,j)=>'<span data-axis-edge="'+(j===0?'first':j===indexes.length-1?'last':'middle')+'" style="left:'+x(i)/6+'%">'+esc(shortDate(series[i]))+'</span>').join('')+'</div></div></div>';
  }
  function bindDeliveryFinanceChart(host,aggregate){
    const plot=host?.querySelector('[data-finance-plot]');if(!plot)return;
    const {series}=deliveryFinanceChartSeries(aggregate),{x,y}=deliveryFinanceChartGeometry(series);
    const update=index=>{
      if(!plot.isConnected||state.route!=='financeiro'||!deliveryPreview()||!series.length||!Number.isFinite(index))return;
      const i=Math.min(series.length-1,Math.max(0,Math.round(index))),row=series[i];
      if(i===Number(plot.dataset.financeIndex))return;
      plot.dataset.financeIndex=String(i);state.filters.financeChartIndex=i;
      const labels={date:deliveryFinancePointLabel(row),in:'Entradas: '+money(row.income_cents),out:'Saídas: '+money(row.expense_cents),net:'Resultado: '+money(row.income_cents-row.expense_cents)};
      for(const [key,label] of Object.entries(labels)){const node=host.querySelector('[data-finance-'+key+']');if(node)node.textContent=label;}
      const marker=plot.querySelector('.odd-plot-marker');if(marker){marker.setAttribute('x1',x(i));marker.setAttribute('x2',x(i));}
      for(const key of ['income_cents','expense_cents']){const dot=host.querySelector('[data-finance-dot="'+key+'"]');if(dot){dot.style.left=x(i)/6+'%';dot.style.top=y(row[key])/202*100+'%';}}
    };
    const pointer=event=>{const rect=plot.getBoundingClientRect();if(!rect.width||!series.length)return;update(((event.clientX-rect.left)/rect.width*600-12)/576*(series.length-1));};
    for(const name of ['pointerdown','pointermove','click'])plot.addEventListener(name,pointer);
    plot.addEventListener('keydown',event=>{const i=Number(plot.dataset.financeIndex),target={ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:series.length-1}[event.key];if(target!==undefined){event.preventDefault();update(target);}});
  }
  function deliveryFinancePaymentMix(s){
    const items=rows(s.by_payment_method).filter(row=>number(row.income_cents)>0).sort((a,b)=>number(b.income_cents)-number(a.income_cents));
    return deliveryFinancePanel('payment','Recebimentos por forma de pagamento','Somente entradas liquidadas',categoryTotals(items.map(row=>({category:paymentLabels[row.payment_method]||row.payment_method||'Não informado',amount_cents:row.income_cents})),'income'));
  }
  function deliveryFinanceCategory(items,kind){
    return categoryTotals(rows(items).filter(x=>number(x[kind+'_cents'])>0).sort((a,b)=>number(b[kind+'_cents'])-number(a[kind+'_cents'])).map(x=>({category:x.category,amount_cents:x[kind+'_cents']})),kind);
  }
  function deliveryFinanceLedger(data,aggregate){
    const f=state.filters,list=rows(data),s=aggregate.summary||aggregate;
    const chart=deliveryFinancePanel('cash','Fluxo de caixa','Movimentações efetivamente pagas e recebidas','<div id="osFinanceCashChart" class="odd-period-form">'+deliveryFinanceCashChart(aggregate)+'</div>','',true);
    const choices=[['all','Todos'],['income','Entradas'],['expense','Saídas'],['pending','Pendentes']];
    const selected=f.financeStatus==='pending'&&!f.financeKind?'pending':!f.financeStatus&&f.financeKind?f.financeKind:!f.financeStatus&&!f.financeKind?'all':'';
    const shortcuts=deliveryFinanceSegments(choices,selected,'finance-quick-filter','data-finance-filter','Tipo de lançamento',true);
    const filters='<div id="osFinanceFilters" class="os-filter-row os-finance-filters'+(f.financeFiltersOpen?'':' hidden')+'"><select id="osFinanceKind" aria-label="Tipo"><option value="">Todos os tipos</option><option value="income"'+(f.financeKind==='income'?' selected':'')+'>Receitas</option><option value="expense"'+(f.financeKind==='expense'?' selected':'')+'>Despesas</option></select><select id="osFinanceStatus" aria-label="Situação"><option value="">Todos os status</option>'+['paid','pending','cancelled'].map(v=>'<option value="'+v+'"'+(f.financeStatus===v?' selected':'')+'>'+statusLabels[v]+'</option>').join('')+'</select>'+
      (routePermitted(deliveryFleetRoute)?'<label class="os-check"><input id="osFinanceFleetOnly" type="checkbox" '+(f.financeFleetOnly?'checked':'')+'> Despesas da frota</label>':'')+
      button('Limpar','finance-clear-filters','os-outline os-small','refresh')+'</div>';
    const ledger=deliveryFinancePanel('ledger','Lançamentos',number(data.total).toLocaleString('pt-BR')+' registro(s) no filtro',
      '<div class="odd-period-form">'+shortcuts+'</div>'+filters+(list.length?financeTable(data):empty('wallet','Nenhum lançamento encontrado','Registre uma entrada ou saída ou altere os filtros.')),
      button('Filtros','finance-filters','os-outline os-small','settings','aria-expanded="'+(f.financeFiltersOpen?'true':'false')+'" aria-controls="osFinanceFilters"'),true);
    const simulated=['pending_income_cents','pending_expense_cents','balance_cents'].every(key=>deliveryFinanceAvailable(s[key]))?number(s.balance_cents)+number(s.pending_income_cents)-number(s.pending_expense_cents):null;
    const pending=Number.isSafeInteger(simulated)?'<div class="odd-period-form"><div class="odd-period-stats"><div class="odd-period-stat" data-finance-pending-impact><span>Resultado se as pendências forem liquidadas</span><strong>'+money(simulated)+'</strong><small>Simulação do período, sem previsão de datas ou saldo inicial.</small></div></div></div>':'';
    const credit=deliveryFinancePanel('credit','Pendências e vendas a prazo','Consulte saldos dos pedidos, vencimentos e recebimentos.',pending,routeButton('Vendas a prazo','vendas-prazo-delivery','os-ghost os-small','chevron'),true);
    return '<div class="os-delivery-dashboard-grid" data-finance-layout>'+chart+credit+ledger+deliveryFinancePaymentMix(s)+
      deliveryFinancePanel('expenses','Despesas por categoria','Maiores saídas pagas',deliveryFinanceCategory(s.by_category,'expense'))+
      deliveryFinancePanel('income','Receitas por categoria','Maiores entradas recebidas',deliveryFinanceCategory(s.by_category,'income'))+'</div>';
  }
  function financeMonthPicker(){const day=state.filters.periodStart||dateKey(),label=new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC',month:'long',year:'numeric'}).format(dayDate(day));return '<div class="os-month-picker">'+button('','finance-prev','os-ghost os-small','left','aria-label="Mês anterior"')+'<label class="os-month-label"><span>'+esc(label)+'</span><input id="osFinanceMonth" type="month" value="'+esc(day.slice(0,7))+'" aria-label="Escolher mês do financeiro"></label>'+button('','finance-next','os-ghost os-small','chevron','aria-label="Próximo mês"')+'</div>';}
  function setMonth(value){const d=dayDate(value+'-01');d.setUTCMonth(d.getUTCMonth()+1,0);state.filters.periodStart=value+'-01';state.filters.periodEnd=d.toISOString().slice(0,10);state.filters.financeOffset=0;}
  function setPerformancePeriod(value){if(!['today','week','month','30','90'].includes(value))return;const today=dateKey();state.filters.performancePoint='';state.filters.performancePeriod=value;state.filters.performanceDay=today;if(value==='month'){resetPeriod();return;}state.filters.periodStart=shiftDay(today,value==='today'?0:value==='week'?-6:value==='30'?-29:-89);state.filters.periodEnd=today;}
  function performanceProfessionalOptions(people=rows(state.data.performance)){
    return '<option value="">Toda a equipe</option>'+people.map(p=>'<option value="'+esc(p.id)+'"'+(state.filters.performanceProfessional===p.id?' selected':'')+'>'+esc(p.name)+(!p.active?' · Inativo':'')+'</option>').join('');
  }
  function performancePeriodFilters(){const f=state.filters;return '<div class="os-filter-row os-performance-periods"><select id="osPerformancePeriod" aria-label="Período do relatório">'+[['today','Hoje'],['week','Últimos 7 dias'],['month','Este mês'],['30','Últimos 30 dias'],['90','Últimos 90 dias'],['custom','Personalizado']].map(([v,l])=>'<option value="'+v+'"'+(f.performancePeriod===v?' selected':'')+'>'+l+'</option>').join('')+'</select><select id="osPerformanceProfessional" aria-label="Profissional do desempenho">'+performanceProfessionalOptions()+'</select>'+button(fmtDate(f.periodStart)+' – '+fmtDate(f.periodEnd),'custom-period','os-outline os-small','calendar')+'</div>';}
  function performanceTabs(essential){return '<div class="os-horizontal-tabs os-finance-tabs os-performance-tabs" role="tablist" aria-label="Relatórios de desempenho">'+[['overview','Visão geral'],['professionals','Profissionais'],...(!essential?[['goals','Metas']]:[])].map(([value,label])=>'<button type="button" class="os-pill-tab" id="osPerformanceTab-'+value+'" role="tab" aria-selected="'+(state.filters.performanceTab===value)+'" aria-controls="osPerformancePanel-'+value+'" tabindex="'+(state.filters.performanceTab===value?'0':'-1')+'" data-os-performance-tab="'+value+'">'+label+'</button>').join('')+'</div>';}
  function selectPerformanceTab(value,focus=false){
    if(!['overview','professionals',...(!essentialPerformance()?['goals']:[])].includes(value))return;
    state.filters.performanceTab=value;
    for(const tab of document.querySelectorAll('[data-os-performance-tab]')){const active=tab.dataset.osPerformanceTab===value;tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1;if(active&&focus)tab.focus({preventScroll:true});}
    for(const panel of document.querySelectorAll('[data-os-performance-panel]')){const hidden=panel.dataset.osPerformancePanel!==value;panel.hidden=hidden;panel.classList.toggle('hidden',hidden);}
  }
  const financeFeature=tab=>tab==='dre'?'finance.advanced':['commissions','advances'].includes(tab)?'commissions.advanced':'finance.basic';
  function financeTabs(){return '<div class="'+(deliveryPreview()?'os-pill-tabs od-tab-strip os-finance-tabs':'os-horizontal-tabs os-finance-tabs')+'" role="tablist" aria-label="Relatórios financeiros">'+[['entries','Lançamentos'],['dre','DRE'],['commissions','Comissões'],['advances','Vales & Pagamentos'],['history','Histórico']].filter(([tab])=>permitted(financeFeature(tab))&&(!deliveryPreview()||['entries','history'].includes(tab))).map(([v,l])=>'<button class="os-pill-tab" type="button" role="tab" data-os-finance-tab="'+v+'" aria-selected="'+(state.filters.financeTab===v)+'">'+l+'</button>').join('')+'</div>';}
  async function loadFinance(c){
    if(deliveryPreview()){
      // Delivery already has basic finance permission. Its ledger must not
      // depend on scheduling staff, commissions or appointment receivables.
      const f=state.filters;
      if(!['entries','history'].includes(f.financeTab))f.financeTab='entries';
      f.financeReceivables=false;
      const history=f.financeTab==='history';
      const [entries,summary]=await Promise.all([
        request(mgmt('/finance?'+query({start_date:f.periodStart,end_date:f.periodEnd,kind:history?'':f.financeKind,status:history?'':f.financeStatus,
          fleet_only:f.financeFleetOnly&&routePermitted(deliveryFleetRoute)?'true':'',limit:100,offset:f.financeOffset||0}))),
        request(mgmt('/finance/summary?'+periodQuery()))
      ]);
      if(!current(c))return;
      Object.assign(state.data,{finance:entries,financeSummary:summary,commissions:{items:[]},dre:{summary:{}},professionals:[],financeAdvances:{items:[]},financePayments:{items:[]},settlements:{items:[]},receiptSummary:{count:0}});
      renderFinance(entries);return;
    }
    if(!permitted(financeFeature(state.filters.financeTab)))state.filters.financeTab='entries';
    const f=state.filters,history=f.financeTab==='history';
    const [entries,summary,commissions,dre,professionals,advances,payments,settlements,receiptSummary]=await Promise.all([request(mgmt('/finance?'+query({start_date:f.periodStart,end_date:f.periodEnd,kind:history?'':f.financeKind,status:history?'':f.financeStatus,receivables:!history&&f.financeReceivables?'true':undefined,limit:100,offset:f.financeOffset||0}))),request(mgmt('/finance/summary?'+periodQuery())),(permitted('commissions.advanced')?request(mgmt('/finance/commissions?'+periodQuery())):Promise.resolve({items:[]})),(permitted('finance.advanced')?request(mgmt('/finance/dre?'+periodQuery())):Promise.resolve({summary:{}})),request(apiPath('/professionals')),(permitted('commissions.advanced')?request(mgmt('/finance/advances?'+periodQuery()+'&status='+(f.advanceStatus||'all')+'&limit=100&offset='+(f.advanceOffset||0))):Promise.resolve({items:[]})),(permitted('commissions.advanced')?request(mgmt('/finance?'+periodQuery()+'&entry_type=commission_payment&limit=100&offset='+(f.paymentOffset||0))):Promise.resolve({items:[]})),(permitted('commissions.advanced')?request(mgmt('/finance/settlements?limit=50&offset='+(f.settlementOffset||0))):Promise.resolve({items:[]})),request(mgmt('/finance/receipts/summary'))]);
    if(!current(c))return;Object.assign(state.data,{finance:entries,financeSummary:summary,commissions,dre,professionals:rows(professionals),financeAdvances:advances,financePayments:payments,settlements,receiptSummary});renderFinance(entries);
  }
  async function loadDentalView(view,c,options){
    if(!window.OrionDentalClinic)throw Error('Módulo clínico indisponível. Atualize o painel.');
    const route=state.route;
    const recordTab=route==='clinica'&&['prosthesis','evolution','document'].includes(options.dentalTab)?options.dentalTab:null;
    await window.OrionDentalClinic.mount({host:$('osDentalClinic'),request,tenantId:state.tenantId,
      accountId:state.bridge.user?.id||state.bridge.user?.account_id||null,
      dedicatedStock:view.stock===true,stockInMenu:true,
      dedicatedProstheses:view.prostheses===true,prosthesesInMenu:true,
      dedicatedRooms:view.rooms===true,journey:view.journey===true,
      insuranceDirectory:view.insurance===true&&dentalSettingsAllowed()&&!options.patientInsurance,
      openPatientInsurance:()=>open('convenios-odonto',{patientInsurance:true}),
      initialTab:recordTab||view.tab,
      visibleTabs:recordTab?[recordTab]:view.tabs||(view.tab?[view.tab]:null),
      openProsthesisPatient:id=>open('clinica',{dentalPatient:id,dentalTab:'prosthesis'}),
      initialPatient:options.dentalPatient,visitsOnly:options.dentalVisitsOnly===true,team:options.dentalTeam===true,
      openJourney:id=>open('jornada-odonto',{dentalPatient:id}),
      openClinicalTopic:(kind,id)=>open(dentalTabRoutes[kind]||'clinica',{dentalPatient:id,patientInsurance:kind==='insurance'}),
      returnToDirectory:()=>open('pacientes-odonto'),
      canAccess:()=>current(c)&&routePermitted(route)});
  }
  async function loadDeliveryAssistant(c){
    const host=$('osDeliveryAssistant'),connection=$('osSubscriptionDevices');
    if(!host||!connection)return;
    const path=apiPath('/subscription-whatsapp/devices/delivery-assistant');
    const valid=()=>current(c)&&state.route===deliveryWhatsAppRoute&&host.isConnected;
    let busy=false,reading=false,readAgain=false,item=null,message='',lastHTML='';
    const pauseIcon='<svg class="os-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5H6v14h3zM18 5h-3v14h3z"/></svg>';
    function paint(){
      if(!valid()||!item)return;
      const count=Math.max(0,Number(item.eligible_products)||0);
      const status=connection.dataset.deliveryConnectionStatus||'loading';
      const pending=connection.dataset.deliveryConnectionPending==='true';
      const attention=connection.dataset.deliveryConnectionAttention==='true';
      const repliesFailed=connection.dataset.deliveryRepliesFailed==='true';
      const linked=(status==='connected'||connection.dataset.deliveryTransportLinked==='true')&&!pending;
      const deviceLabel=!item.device_id?'Não cadastrado':linked?'Conectado':pending?'Conectando':status==='loading'?'Consultando':status==='unavailable'?'A conferir':'Não conectado';
      const ready=item.enabled&&status==='connected'&&linked&&count>0&&!attention;
      const label=ready?'Ativo':!item.device_id?'Não configurado':!item.enabled?'Pausado':repliesFailed?'Falha nas respostas':attention?'Precisa de atenção':!linked?'Aguardando conexão':count===0?'Sem produtos':'Recuperando atendimento';
      const fact=(symbol,name,value,detail)=>'<div class="od-assistant-fact"><span class="od-assistant-icon">'+icon(symbol)+'</span><div><small>'+esc(name)+'</small><strong>'+esc(value)+'</strong>'+(detail?'<span>'+esc(detail)+'</span>':'')+'</div></div>';
      const help=host.querySelector('.od-assistant-help')?.open;
      const html='<header class="od-assistant-header"><div><h2>Atendente virtual</h2><p>Pedidos pelo WhatsApp.</p></div>'+badge(ready?'completed':'pending',label)+'</header>'+
        '<div class="od-assistant-facts">'+fact('phone','WhatsApp',deviceLabel,'')+fact('box','Catálogo',count+' '+(count===1?'produto':'produtos'),'Elegíveis')+fact('wallet','Pix','Manual','Conferência pelo responsável')+'</div>'+
        (!count?'<p class="od-assistant-notice">Em Produtos, marque as variações disponíveis para a Loja rápida. Confira as opções de entrega ou retirada da loja.</p>':'')+
        (item.enabled&&attention&&!repliesFailed?'<p class="od-assistant-notice">Confira o aviso da conexão acima.</p>':item.enabled&&!linked?'<p class="od-assistant-notice">Habilitado. Aguardando o vínculo do WhatsApp para responder.</p>':'')+
        '<div class="od-assistant-actions">'+(item.device_id?'<button type="button" class="os-button '+(item.enabled?'os-outline':'')+'" data-delivery-assistant-toggle aria-label="'+(item.enabled?'Pausar atendente':'Ativar atendente')+'" '+(busy||pending||!item.enabled&&!count?'disabled':'')+'>'+(item.enabled?pauseIcon:icon('check'))+(item.enabled?'Pausar':'Ativar')+'</button>':'')+
        (item.device_id&&(item.audio_available||item.audio_enabled)?'<button type="button" class="os-button os-outline" data-delivery-audio-toggle aria-pressed="'+(item.audio_enabled===true)+'" '+(busy||pending||!item.enabled?'disabled':'')+'>'+(item.audio_enabled?'Desativar leitura de áudios':'Ativar leitura de áudios')+'</button>':'')+
        routeButton('Produtos',deliveryCatalogRoute,'os-outline','box')+routeButton('Pedidos',deliveryOrdersRoute,'os-outline','deliveryReceipt')+'</div>'+
        '<details class="od-assistant-help"><summary>'+icon('info')+'<span>Como funciona</span></summary><p>O atendente consulta os produtos habilitados, o estoque e o frete. O cliente revisa e confirma o pedido. Para falar com uma pessoa, o cliente pode escrever “atendente”.</p></details>'+
        '<div class="od-assistant-feedback" data-delivery-assistant-feedback aria-live="polite">'+esc(message)+'</div>';
      if(html===lastHTML)return;
      const focused=host.contains(document.activeElement)?document.activeElement:null;
      lastHTML=html;host.innerHTML=html;
      if(help)host.querySelector('.od-assistant-help').open=true;
      for(const selector of ['[data-delivery-assistant-toggle]','[data-delivery-audio-toggle]'])if(focused?.matches(selector))host.querySelector(selector+':not(:disabled)')?.focus({preventScroll:true});
    }
    async function read(){
      if(!valid())return;
      if(reading||busy){readAgain=true;return;}
      reading=true;
      try{const next=await request(path);if(valid()){item=next;message='';paint();}}
      catch(ex){if(valid()){if(item){message=ex.message||'Não foi possível atualizar o atendente.';paint();}else{lastHTML='';host.innerHTML='<div class="os-notice os-error" role="alert">'+esc(ex.message||'Não foi possível carregar o atendente.')+'</div><button type="button" class="os-button os-outline" data-assistant-retry>Tentar novamente</button>';}}}
      finally{reading=false;if(readAgain&&valid()){readAgain=false;void read();}}
    }
    connection.addEventListener('orion-delivery-connection-state',event=>{
      paint();const snapshot=event.detail;
      if(snapshot&&snapshot.status!=='loading'&&(!item||item.device_id!==snapshot.deviceId||item.revision!==snapshot.revision))void read();
    });
    host.addEventListener('click',async event=>{
      if(!valid())return;
      if(event.target.closest('[data-assistant-retry]')){await read();return;}
      const toggle=event.target.closest('[data-delivery-assistant-toggle],[data-delivery-audio-toggle]');
      if(!toggle||toggle.disabled||busy||!item)return;
      const before=item;busy=true;message='';paint();
      const audio=toggle.hasAttribute('data-delivery-audio-toggle');
      const update=audio?{enabled:before.enabled,audio_enabled:!before.audio_enabled}:{enabled:!before.enabled};
      try{const saved=await request(path,'PUT',{...update,expected_revision:before.revision});if(valid()){item=saved;toast(audio?(saved.audio_enabled?'Leitura de áudios ativada.':'Leitura de áudios desativada.'):(saved.enabled?'Atendente ativado.':'Atendente pausado.'));}}
      catch(ex){if(valid())message=ex.message||'Não foi possível alterar o atendente.';}
      finally{busy=false;if(valid()){paint();if(readAgain){readAgain=false;void read();}}}
    });
    await read();
  }
  function deliveryView(c,canWrite=writable){
    return {
      host:$('osPageBody'),call:(path,method,data)=>request(apiPath('/delivery'+path),method,data),
      allowed:()=>current(c)&&deliveryPreview(),canWrite,canManagePolicy:()=>writable(true),notify:toast,
      ui:{fiscalEnabled:()=>routePermitted(deliveryFiscalRoute),esc,icon,title,button,field,moneyField,selectField,textField,checkField,empty,loading,badge,money,fmtDate,dateKey,timeLabel,query,brazilianStates,metric,seriesChart,routeButton,requestKey,localISO,imageUploadField},
      openDetails:(heading,content)=>showDialog('delivery-details',heading,content),
      openEditor:(heading,content,submit,message,{label='Salvar',bind}={})=>{
        if(showDialog('delivery-editor',heading,dialogForm('delivery-editor',content,label),
          {deliverySubmit:submit,deliveryMessage:message}))bind?.($('osDialog'));
      },
    };
  }

  function deliveryFleetView(c){
    const shared=deliveryView(c),href=path=>mgmt('/finance/fleet'+path);
    const identity=state.bridge.user?.id||state.bridge.user?.email;
    return {...shared,href,call:(path,method,data)=>request(href(path),method,data),
      preferenceKey:identity&&c.tenantId?'orion-fleet-period-v1:'+c.tenantId+':'+identity:'',
      allowed:()=>current(c)&&routePermitted(deliveryFleetRoute),dialog:()=>$('osDialog'),
      ui:{...shared.ui,categoryTotals,deliveryCompactMetric,deliveryFinancePanel,deliveryFinanceSegments},editExpense:(record,vehicle,maintenance=false)=>
        showFinance('expense',record,{vehicle,maintenance,required:true})};
  }

  function openFromDeliveryDashboard(page,{day='',lowStock=false}={}){
    const destinations={orders:deliveryOrdersRoute,deliveries:deliveryDispatchRoute,credit:deliveryCreditRoute,
      stock:deliveryCatalogRoute,store:deliveryStoreRoute};
    const route=destinations[page];
    if(!route||!routePermitted(route))return;
    if(page==='orders'||page==='deliveries'){
      const key=page==='orders'?'deliveryOrders':'deliveryDispatch';
      Object.assign(state.filters[key]??={},{start:day,end:day,offset:0,search:'',state:'all',channel:'all'});
    }
    if(page==='credit')Object.assign(state.filters.deliveryCredit??={},{offset:0,search:'',state:'pending'});
    if(page==='stock')Object.assign(state.filters.deliveryCatalog??={},{tab:'catalog',offset:0,search:'',category:'',state:'active',low_stock:lowStock});
    return open(route);
  }

  async function loadRoute(options={}){if(affiliatePanelRoute(state.route))return;const c=context();try{
    if(Object.hasOwn(dentalViews,state.route)){await loadDentalView(dentalViews[state.route],c,options);return;}
    switch(state.route){
      case deliveryDashboardRoute:
        await window.OrionDeliveryDashboard.mount({
          ...deliveryView(c),filters:state.filters.deliveryDashboard??={},company:tenant()?.name,
          openPage:openFromDeliveryDashboard,
        });
        break;
      case deliveryFiscalRoute:
        await window.OrionFiscal.mount({...deliveryView(c),filters:state.filters.fiscal??={},
          basePath:apiPath('/delivery/fiscal'),orderId:options.fiscalOrder,variant:options.fiscalVariant});
        break;
      case deliveryReportRoute:
        await window.OrionDeliveryReports.mount({
          host:$('osPageBody'),filters:state.filters.deliveryReport??={},
          call:path=>request(apiPath('/delivery'+path)),exportPath:apiPath('/delivery/reports'),
          allowed:()=>current(c)&&deliveryPreview(),ui:{esc,loading,field,selectField,title,metric,money,fmtDate,dateKey,timeLabel,query,button,icon,empty},
        });
        break;
      case deliveryFleetRoute:
        if(!window.OrionFleetExpenses)throw Error('Atualize o painel para carregar o Controle de Frota.');
        await window.OrionFleetExpenses.mount({...deliveryFleetView(c),filters:state.filters.deliveryFleet??={}});
        break;
      case deliveryCatalogRoute:
      case deliveryOrdersRoute:
      case deliveryContainersRoute:
      case deliveryCreditRoute:
      case deliveryLogisticsRoute:
      case deliveryCouriersRoute:
      case deliveryStoreRoute:
      case deliveryDispatchRoute:{
        const catalog=state.route===deliveryCatalogRoute;
        const deliveryOnly=state.route===deliveryDispatchRoute;
        const creditOnly=state.route===deliveryCreditRoute;
        const containers=state.route===deliveryContainersRoute;
        const couriersOnly=state.route===deliveryCouriersRoute;
        const logistics=state.route===deliveryLogisticsRoute||couriersOnly;
        const store=state.route===deliveryStoreRoute;
        const module=store?window.OrionDeliveryStorefront:logistics?window.OrionDeliveryLogistics:catalog?window.OrionDeliveryCatalog:containers?window.OrionDeliveryContainers:window.OrionDeliveryOrders;
        if(!module)throw Error('Atualize o painel para carregar esta área de Delivery.');
        const key=store?'deliveryStore':couriersOnly?'deliveryCouriers':logistics?'deliveryLogistics':catalog?'deliveryCatalog':containers?'deliveryContainers':creditOnly?'deliveryCredit':deliveryOnly?'deliveryDispatch':'deliveryOrders';
        await module.mount({
          ...deliveryView(c,store?()=>writable(true):writable),filters:state.filters[key]??={},deliveryOnly,creditOnly,couriersOnly,
        });
        break;
      }
      case 'vendas-odonto':await loadDentalOpportunities(c);break;
      case 'pacientes-odonto':
        if(!window.OrionDentalReception)throw Error('Cadastro de pacientes indisponível.');
        await window.OrionDentalReception.mountDirectory({
          host:$('osDentalDirectory'),call:dentalReceptionRequest,clinicalAccess:()=>request(apiPath('/dental/access')),
          canAccess:()=>current(c)&&routePermitted('pacientes-odonto'),canWrite:writable,startNew:options.newDentalPatient===true,
          initialPatient:options.dentalPatient,
          openAccess:()=>open('clinica',{dentalTeam:true}),
          openVisits:id=>open('jornada-odonto',{dentalPatient:id}),
          openRecords:id=>open('clinica',{dentalPatient:id}),
          openClinical:(tab,id)=>open(dentalTabRoutes[tab]||(tab==='exams'?'exames-odonto':'clinica'),{dentalPatient:id,dentalTab:tab}),
          openAppointment:routePermitted('agenda')?id=>showAppointmentDetail(id):null,
          newAppointment:routePermitted('agenda')?patient=>showDentalAppointment({patient}):null
        });
        break;
      case 'verificador-numeros':if(!window.OrionSubscriptionNumberCheck)throw Error('Não foi possível abrir esta função. Atualize o painel.');await window.OrionSubscriptionNumberCheck.mount({host:$('osSubscriptionNumberCheck'),request,tenantId:state.tenantId,canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='verificador-numeros'&&routePermitted('verificador-numeros')});break;
      case 'link-whatsapp':if(!window.OrionSubscriptionWhatsappLink)throw Error('Não foi possível abrir esta função. Atualize o painel.');await window.OrionSubscriptionWhatsappLink.mount({host:$('osSubscriptionWhatsappLink'),request,tenantId:state.tenantId,canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='link-whatsapp'&&routePermitted('link-whatsapp')});break;
      case 'contatos':if(!window.OrionSubscriptionAudience)throw Error('Não foi possível abrir esta função. Atualize o painel.');await window.OrionSubscriptionAudience.mount({host:$('osSubscriptionAudience'),request,tenantId:state.tenantId,view:'contacts',initialGroupId:state.filters.audienceGroupId||'',openContacts:groupId=>{state.filters.audienceGroupId=groupId;void open('contatos');},canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='contatos'&&routePermitted('contatos')});break;
      case 'grupos-contatos':if(!window.OrionSubscriptionAudience)throw Error('Não foi possível abrir esta função. Atualize o painel.');await window.OrionSubscriptionAudience.mount({host:$('osSubscriptionAudience'),request,tenantId:state.tenantId,view:'groups',initialGroupId:'',openContacts:groupId=>{state.filters.audienceGroupId=groupId;void open('contatos');},canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='grupos-contatos'&&routePermitted('grupos-contatos')});break;
      case 'adicionar-ao-grupo':if(!window.OrionSubscriptionGroupAdd)throw Error('Não foi possível abrir Adicionar contatos ao grupo. Atualize o painel.');await window.OrionSubscriptionGroupAdd.mount({host:$('osSubscriptionGroupAdd'),request,tenantId:state.tenantId,accountKey:state.bridge.user?.email?state.bridge.user.email+'|'+state.bridge.user.role:null,canWrite:()=>writable(),canOpenDevices:()=>routePermitted('dispositivos'),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='adicionar-ao-grupo'&&routePermitted('adicionar-ao-grupo')});break;
      case 'extrator-contatos':if(!window.OrionSubscriptionGroupContacts)throw Error('Não foi possível abrir o Extrator de contatos de grupos. Atualize o painel.');await window.OrionSubscriptionGroupContacts.mount({host:$('osSubscriptionGroupContacts'),request,tenantId:state.tenantId,accountKey:state.bridge.user?.email?state.bridge.user.email+'|'+state.bridge.user.role:null,canWrite:()=>writable(),canOpenDevices:()=>routePermitted('dispositivos'),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='extrator-contatos'&&routePermitted('extrator-contatos')});break;
      case 'enviar-mensagem':if(!window.OrionSubscriptionDirectMessages)throw Error('Não foi possível abrir Enviar Mensagem. Atualize o painel.');await window.OrionSubscriptionDirectMessages.mount({host:$('osSubscriptionDirectMessages'),request,tenantId:state.tenantId,accountKey:state.bridge.user?.email?state.bridge.user.email+'|'+state.bridge.user.role:null,canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='enviar-mensagem'&&routePermitted('enviar-mensagem')});break;
      case 'massa':if(!window.OrionSubscriptionBulkMessages)throw Error('Não foi possível abrir Mensagem em Massa. Atualize o painel.');await window.OrionSubscriptionBulkMessages.mount({host:$('osSubscriptionBulkMessages'),request,tenantId:state.tenantId,accountKey:state.bridge.user?.email?state.bridge.user.email+'|'+state.bridge.user.role:null,canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='massa'&&routePermitted('massa')});break;
      case 'programadas':if(!window.OrionSubscriptionScheduledMessages)throw Error('Não foi possível abrir Mensagens Programadas. Atualize o painel.');await window.OrionSubscriptionScheduledMessages.mount({host:$('osSubscriptionScheduledMessages'),request,tenantId:state.tenantId,accountKey:state.bridge.user?.email?state.bridge.user.email+'|'+state.bridge.user.role:null,canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='programadas'&&routePermitted('programadas')});break;
      case 'campanhas':if(!window.OrionSubscriptionCampaigns)throw Error('Não foi possível abrir Campanhas. Atualize o painel.');await window.OrionSubscriptionCampaigns.mount({host:$('osSubscriptionCampaigns'),request,tenantId:state.tenantId,accountKey:state.bridge.user?.email?state.bridge.user.email+'|'+state.bridge.user.role:null,canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='campanhas'&&routePermitted('campanhas')});break;
      case 'diagnosticos':if(!window.OrionSubscriptionDiagnostics)throw Error('Não foi possível abrir Diagnósticos. Atualize o painel.');await window.OrionSubscriptionDiagnostics.mount({host:$('osSubscriptionDiagnostics'),request,tenantId:state.tenantId,accountKey:state.bridge.user?.email?state.bridge.user.email+'|'+state.bridge.user.role:null,canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='diagnosticos'&&routePermitted('diagnosticos')});break;
      case 'mensagens-enviadas':if(!window.OrionSubscriptionSentMessages)throw Error('Não foi possível abrir Mensagens Enviadas. Atualize o painel.');await window.OrionSubscriptionSentMessages.mount({host:$('osSubscriptionSentMessages'),request,tenantId:state.tenantId,accountKey:state.bridge.user?.email?state.bridge.user.email+'|'+state.bridge.user.role:null,canWrite:()=>writable(),canAccess:()=>state.mounted&&c.epoch===state.epoch&&c.tenantId===state.tenantId&&c.load===state.load&&state.route==='mensagens-enviadas'&&routePermitted('mensagens-enviadas')});break;
      case 'templates':if(!window.OrionSubscriptionTemplates)throw Error('Não foi possível abrir Templates. Atualize o painel.');await window.OrionSubscriptionTemplates.mount({host:$('osSubscriptionTemplates'),request,tenantId:state.tenantId});break;
      case 'chatbot':if(!window.OrionSubscriptionChatbot)throw Error('Não foi possível abrir Chatbot. Atualize o painel.');await window.OrionSubscriptionChatbot.mount({host:$('osSubscriptionChatbot'),request,tenantId:state.tenantId,openTester:({deviceId,ruleId})=>{
        if(!current(c)||!routePermitted('testar-chatbot')||!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(ruleId||''))return;
        const url=new URL(location.href);url.searchParams.set('reply_id',ruleId);
        if(deviceId)url.searchParams.set('device_id',deviceId);else url.searchParams.delete('device_id');
        history.replaceState(history.state,'',url.pathname+url.search);void open('testar-chatbot');
      }});break;
      case 'testar-chatbot':{
        if(!window.OrionSubscriptionChatbotTest)throw Error('Não foi possível abrir Testar Chatbot. Atualize o painel.');
        const params=new URLSearchParams(location.search);
        await window.OrionSubscriptionChatbotTest.mount({host:$('osSubscriptionChatbotTest'),request,tenantId:state.tenantId,initialDeviceId:params.get('device_id'),initialRuleId:params.get('reply_id')});break;
      }
      case deliveryWhatsAppRoute:
      case 'afiliados-whatsapp':
      case 'dispositivos':if(!window.OrionSubscriptionDevices)throw Error('Não foi possível abrir Dispositivos. Atualize o painel.');await window.OrionSubscriptionDevices.mount({host:$('osSubscriptionDevices'),request,tenantId:state.tenantId,connectionOnly:state.route==='afiliados-whatsapp'||state.route===deliveryWhatsAppRoute});if(state.route===deliveryWhatsAppRoute)await loadDeliveryAssistant(c);break;
      case 'dashboard':{
         if(!homePreviewEnabled())stopHomeLive();
         if(subscriptionWorkspace()){
           if(!window.OrionSubscriptionDashboard)throw Error('Não foi possível abrir o Dashboard. Atualize o painel.');
           await window.OrionSubscriptionDashboard.mount({host:$('osSubscriptionDashboard'),request,tenantId:state.tenantId,
             allowed:{devices:routePermitted('dispositivos'),chatbot:routePermitted('chatbot'),
               messages:routePermitted('mensagens-enviadas'),schedules:routePermitted('programadas'),
               campaigns:routePermitted('campanhas'),templates:routePermitted('templates'),
               direct:routePermitted('enviar-mensagem'),diagnostics:routePermitted('diagnosticos')}});
           break;
         }
         if(dentalWorkspace()){await mountDentalReception(c);break;}
         if(homePreviewEnabled()){await loadHomePreview(c);break;}
         const today=dateKey();const d=await request(mgmt('/dashboard?'+query({start_date:today,end_date:today})));
         if(!current(c))return;state.data.dashboard=d;renderDashboard(d,today);
         await Promise.all([loadDashboardAgenda(c,today),loadDashboardFinance(c,today)]);break;
       }
      case 'agenda':
        if(agendaPeriod()==='day')void loadGoogle();
        if(dentalReceptionEnabled()&&writable())prefetchDentalBookingOptions(c);
        await loadAgenda(c);break;
      case 'clientes':await loadCustomers(c);break;
      case 'inbox':await window.OrionInbox?.mount({host:$('osInboxHost'),request,tenantId:state.tenantId,canWrite:writable()});break;
      case 'servicos':{const d=await request(apiPath('/services'));if(!current(c))return;state.data.services=rows(d);renderServices();break;}
      case 'funcionarios':{
        if(dentalReceptionEnabled()){await loadDentalProfessionals(c);break;}
        const [p,s,links,team]=await Promise.all([request(apiPath('/professionals')),request(apiPath('/services')),request(apiPath('/professional_services')),request(mgmt('/team'))]);
        if(!current(c))return;
        Object.assign(state.data,{professionals:rows(p),services:rows(s),professionalServices:rows(links),team});renderProfessionals();break;
      }
      case 'financeiro':await loadFinance(c);break;
      case 'desempenho':{if(state.filters.performancePeriod!=='custom'&&state.filters.performanceDay!==dateKey()){setPerformancePeriod(state.filters.performancePeriod);const filters=document.querySelector('.os-performance-periods');if(filters)filters.outerHTML=performancePeriodFilters();}
        // Essencial receives the existing performance data, not advanced goals,
        // commissions or payout reports reserved for Profissional and Elite.
        if(state.entitlements?.code==='essencial'&&!platformWorkspace()){
          const [performance,professionals,daily]=await Promise.all([
            request(mgmt('/performance?'+periodQuery())),
            request(apiPath('/professionals')),
            request(mgmt('/performance/daily?'+periodQuery()))
          ]);
          if(!current(c))return;
          Object.assign(state.data,{performance,performanceDaily:daily,professionals:rows(professionals),
            goals:[],goalTemplates:[],commissions:{items:[]},financeAdvances:{items:[]},financePayments:{items:[]}});
          renderEssentialPerformance(performance);
          break;
        }
        const [d,g,p,commissions,daily,advances]=await Promise.all([request(mgmt('/performance?'+periodQuery())),request(mgmt('/goals?'+periodQuery())),request(apiPath('/professionals')),(permitted('commissions.advanced')?request(mgmt('/finance/commissions?'+periodQuery())):Promise.resolve({items:[]})),request(mgmt('/performance/daily?'+periodQuery())),(permitted('commissions.advanced')?request(mgmt('/finance/advances?'+periodQuery()+'&status=all&limit=100')):Promise.resolve({items:[]}))]);if(!current(c))return;Object.assign(state.data,{performance:d,goals:rows(g),goalTemplates:rows(g.templates),professionals:rows(p),commissions,performanceDaily:daily,financeAdvances:advances,financePayments:{items:[]}});renderPerformance(d,rows(g));break;}
      case 'marketing':await loadMarketing(c);break;
      case 'site':await loadSite(c);break;
      case 'fidelizacao':await loadLoyalty(c);break;
      case 'consultor':{const [status,history]=await Promise.all([request(mgmt('/ai/status')),request(mgmt('/ai/history'))]);if(!current(c))return;Object.assign(state.data,{aiStatus:status,aiHistory:history});renderConsultor();break;}
      case 'plano':await loadPlan(c);break;
      case 'configuracoes':await loadSettings(c);break;
      case 'ajuda':renderHelp();break;
      case 'aquecimento':renderWhatsAppWarmup();break;
      case 'evitar-banimento':renderWhatsAppAvoidBan();break;
      case 'resolver-banimento':renderWhatsAppResolveBan();break;
      case 'novidades':renderNews();break;
    }
  }catch(error){if(current(c))bodyHTML(errorHTML(error));}}
  function dashboardAgendaFrame(today){
    return '<section class="os-card os-dashboard-agenda-preview" aria-labelledby="osDashboardAgendaTitle">'+
      '<div class="os-dashboard-agenda-head"><div class="os-dashboard-agenda-heading">'+
        '<span class="os-square-icon" aria-hidden="true">'+icon('calendar')+'</span><div class="os-dashboard-agenda-heading-copy">'+
        '<p class="os-dashboard-agenda-eyebrow">AGENDA DO DIA</p><h3 id="osDashboardAgendaTitle">Agendamentos de hoje</h3>'+
        '<p class="os-dashboard-agenda-date">'+esc(longDay(today))+'</p></div></div>'+
        '<div class="os-dashboard-agenda-controls">'+
          button('Atualizar','dashboard-agenda-refresh','os-ghost os-small','refresh')+
          button('Abrir Agenda','dashboard-agenda-full','os-outline os-small','chevron')+'</div></div>'+
      '<div class="os-dashboard-agenda-content" id="osDashboardAgendaContent" aria-live="polite" aria-busy="true">'+loading('Consultando os agendamentos de hoje…')+'</div>'+
      '</section>';
  }
  function dashboardAgendaItems(result,today){
    const total=number(result.total),list=result.items||[],shown=list.slice(0,8);
    if(!total)return '<div class="os-dashboard-agenda-empty">'+
      '<span class="os-dashboard-agenda-empty-icon" aria-hidden="true">'+icon('calendar')+'</span>'+
      '<strong>Nenhum agendamento para hoje</strong>'+
      '<p>Assim que houver atendimentos registrados para este dia, eles aparecerão aqui.</p>'+
      (writable()?button('Novo agendamento','new-appointment','os-outline os-small','plus'):'')+'</div>';
    return '<div class="os-dashboard-agenda-summary"><span>'+total+' agendamento'+(total===1?'':'s')+' no dia</span>'+
      (total>shown.length?'<span>Exibindo '+shown.length+' de '+total+'</span>':'<span>Somente '+esc(fmtDate(today))+'</span>')+'</div>'+
      '<div class="os-agenda-list os-dashboard-agenda-list">'+shown.map(appointmentRow).join('')+'</div>'+
      (total>shown.length?'<div class="os-dashboard-agenda-more"><span>Mais atendimentos hoje? Consulte a lista completa.</span>'+
        button('Ver todos os agendamentos','dashboard-agenda-full','os-ghost os-small','chevron')+'</div>':'');
  }
  async function loadDashboardAgenda(c=context(),today=dateKey()){
    const target=$('osDashboardAgendaContent');if(!current(c)||!target)return;
    const read=state.dashboardAgendaRead=(state.dashboardAgendaRead||0)+1;
    target.setAttribute('aria-busy','true');
    target.innerHTML=loading('Consultando os agendamentos de hoje…');
    try{
      let data=await request(apiPath('/appointments?'+query({paged:true,day:today,limit:50,offset:0})));
      if(!current(c)||read!==state.dashboardAgendaRead)return;
      if(Array.isArray(data))data={items:data,total:data.length,has_more:false};
      if(!data||!Array.isArray(data.items)||!Number.isInteger(Number(data.total))||
         Number(data.total)<0||data.items.length>50||Number(data.total)<data.items.length||
         (Number(data.total)>0&&!data.items.length))throw Error('A consulta retornou dados incompletos. Atualize a agenda.');
      if(data.items.some(a=>!a||typeof a.id!=='string'||typeof a.start_at!=='string'||
          !Number.isFinite(Date.parse(a.start_at))||dateKey(new Date(a.start_at))!==today)){
        throw Error('A consulta de hoje não pôde ser confirmada. Atualize para tentar novamente.');
      }
      state.data.dashboardAgenda={...data,day:today};
      target.innerHTML=dashboardAgendaItems(data,today);
    }catch(error){
      if(!current(c)||read!==state.dashboardAgendaRead)return;
      state.data.dashboardAgenda=null;
      target.innerHTML='<div class="os-dashboard-agenda-error" role="alert">'+icon('info')+
        '<div><strong>Não foi possível carregar os agendamentos de hoje</strong><p>'+esc(error?.message||'Confira sua conexão e tente novamente.')+'</p></div>'+
        button('Tentar novamente','dashboard-agenda-refresh','os-outline os-small','refresh')+'</div>';
    }finally{
      if(current(c)&&read===state.dashboardAgendaRead)target.removeAttribute('aria-busy');
    }
  }
  function dashboardFinanceFrame(){
    return '<section class="os-card os-dashboard-finance" aria-labelledby="osDashboardFinanceTitle">'+
      '<div class="os-dashboard-finance-head"><div class="os-dashboard-finance-heading">'+
        '<span class="os-square-icon" aria-hidden="true">'+icon('wallet')+'</span>'+
        '<div><p class="os-dashboard-finance-eyebrow">RESUMO</p><h3 id="osDashboardFinanceTitle">Financeiro</h3></div></div>'+
        button('Ver financeiro','dashboard-finance-full','os-outline os-small','chevron')+'</div>'+
      '<div id="osDashboardFinanceContent" class="os-dashboard-finance-content" aria-live="polite" aria-busy="true">'+
        loading('Consultando financeiro…')+'</div></section>'+
      '<section id="osDashboardGoals" data-os-feature="goals.manage" class="os-card os-dashboard-goals" aria-live="polite" hidden></section>';
  }
  // Integer-cent formatting avoids floating point rounding for large but safe
  // financial totals (e.g. 9.007.199.254.740.991 cents must still end in ,91).
  function dashboardFinanceMoney(cents){
    if(!Number.isSafeInteger(cents))throw Error('Valor financeiro fora da precisão suportada.');
    const amount=BigInt(cents),absolute=amount<0n?-amount:amount;
    return (amount<0n?'-':'')+'R$\u00a0'+(absolute/100n).toLocaleString('pt-BR')+','+
      (absolute%100n).toString().padStart(2,'0');
  }
  function dashboardFinanceValues(s){
    const balance=Number(s?.balance_cents),count=Number(s?.count),pending=Number(s?.pending_income_cents ?? 0);
    if(s?.balance_cents==null||s?.count==null||!Number.isSafeInteger(balance)||
       !Number.isSafeInteger(count)||count<0||!Number.isSafeInteger(pending)||pending<0)
      throw Error('Não foi possível confirmar os valores financeiros.');
    const card=(name,value,symbol,css)=>{
      const textValue=String(value),size=textValue.length>=21?' os-dashboard-finance-extra-long':
        textValue.length>=16?' os-dashboard-finance-long':'';
      return '<div class="os-dashboard-finance-value '+css+'">'+
        '<div class="os-dashboard-finance-label"><span>'+esc(name)+'</span>'+icon(symbol)+'</div>'+
        '<strong class="os-dashboard-finance-amount'+size+'" title="'+esc(textValue)+'">'+esc(textValue)+'</strong></div>';
    };
    return '<div class="os-dashboard-finance-values">'+
      card('Saldo/Lucro',dashboardFinanceMoney(balance),'wallet',balance<0?'os-negative':'os-positive')+
      card('A receber',dashboardFinanceMoney(pending),'clock','os-dashboard-finance-pending')+
      card('Lançamentos',count.toLocaleString('pt-BR'),'list','os-dashboard-finance-count')+
      '</div>';
  }
  function activeTeamGoals(items,today){
    // An explicit company goal is the business objective for that metric.
    // Otherwise retain the existing sum of each professional's latest goal.
    const latest=new Map();
    for(const g of items){
      if(!g||g.active!==true||!['revenue_cents','appointments'].includes(g.metric)||
        !(g.scope==='company'||g.professional_id===null||typeof g.professional_id==='string'&&g.professional_id)||
        typeof g.start_date!=='string'||typeof g.end_date!=='string'||
        g.start_date>today||g.end_date<today)continue;
      const target=Number(g.target_value),actual=Number(g.actual_value);
      if(!Number.isSafeInteger(target)||target<=0||!Number.isSafeInteger(actual)||actual<0)continue;
      const k=g.metric+'|'+(g.scope==='company'||g.professional_id===null?'company':g.professional_id),old=latest.get(k);
      if(!old||g.start_date>old.start_date||(g.start_date===old.start_date&&(g.end_date>old.end_date||g.end_date===old.end_date&&g.recurrence==='monthly'&&old.recurrence!=='monthly')))
        latest.set(k,{...g,target_value:target,actual_value:actual});
    }
    return ['revenue_cents','appointments'].map(metric=>{
      const company=latest.get(metric+'|company');
      if(company)return {metric,scope:'company',target:company.target_value,actual:company.actual_value};
      const list=[...latest.values()].filter(g=>g.metric===metric);
      if(!list.length)return null;
      return {metric,professionals:list.length,target:list.reduce((n,g)=>n+g.target_value,0),
        actual:list.reduce((n,g)=>n+g.actual_value,0)};
    }).filter(Boolean);
  }
  function dashboardGoalContent(groups,{homePreview=false}={}){
    if(!groups.length)return '';
    const goalBar=g=>{
      const percent=g.target?g.actual/g.target*100:0,
        rounded=Math.round(percent*10)/10,
        progress=Math.max(0,Math.min(100,percent)),
        moneyGoal=g.metric==='revenue_cents',
        value=v=>moneyGoal?money(v):number(v).toLocaleString('pt-BR'),
        label=moneyGoal?'Faturamento':'Atendimentos';
      return '<div class="os-dashboard-goal-item"><div class="os-dashboard-goal-line">'+
        '<div><strong>'+label+'</strong><small>'+(g.scope==='company'?'Empresa inteira':g.professionals+' '+(g.professionals===1?'profissional':'profissionais'))+'</small></div>'+
        '<span class="os-dashboard-goal-percent">'+esc(rounded.toLocaleString('pt-BR',{maximumFractionDigits:1}))+'%</span></div>'+
        '<div class="os-dashboard-goal-track" role="progressbar" aria-label="Progresso da meta de '+esc(label.toLocaleLowerCase('pt-BR'))+(g.scope==='company'?' da empresa':' da equipe')+'" '+
        'aria-valuenow="'+Math.round(progress)+'" aria-valuemin="0" aria-valuemax="100" '+
        'aria-valuetext="'+esc(rounded.toLocaleString('pt-BR',{maximumFractionDigits:1})+'% da meta')+'">'+
        '<span style="width:'+progress.toFixed(2)+'%"></span></div>'+
        '<div class="os-dashboard-goal-values"><span>Realizado <strong>'+esc(value(g.actual))+'</strong></span>'+
        '<span>Meta <strong>'+esc(value(g.target))+'</strong></span></div></div>';
    };
    const headerClass='os-dashboard-goals-head'+(homePreview?' os-home-panel-head':'');
    const performanceButton=homePreview
      ?button('Ver desempenho','dashboard-goals-full','os-ghost os-small')
      :button('Ver desempenho','dashboard-goals-full','os-outline os-small','chevron');
    return '<div class="'+headerClass+'"><div class="os-dashboard-goals-heading">'+
      '<span class="os-square-icon" aria-hidden="true">'+icon('target')+'</span>'+
      '<div><p class="os-dashboard-finance-eyebrow">OBJETIVOS</p><h3>'+(groups.some(g=>g.scope==='company')?'Metas da empresa':'Meta da equipe')+'</h3></div></div>'+
      performanceButton+'</div>'+
      '<div class="os-dashboard-goals-content">'+groups.map(goalBar).join('')+
      '<p class="os-dashboard-goals-note">Progresso considerando o período definido para cada meta ativa.</p></div>';
  }
  async function loadDashboardFinance(c=context(),today=dateKey()){
    const financeTarget=$('osDashboardFinanceContent'),goalsTarget=$('osDashboardGoals');
    if(!current(c)||!financeTarget||!goalsTarget)return;
    const read=state.dashboardFinanceRead=(state.dashboardFinanceRead||0)+1;
    financeTarget.setAttribute('aria-busy','true');
    financeTarget.innerHTML=loading('Consultando financeiro…');
    goalsTarget.hidden=true;goalsTarget.replaceChildren();
    const period=query({start_date:today,end_date:today});
    // Read-only requests, with independent errors so a failed goal query never
    // suppresses today's financial figures (and vice versa).
    const [financial,goals]=await Promise.allSettled([
      request(mgmt('/finance/summary?'+period)),
      permitted('goals.manage')?request(mgmt('/goals?'+period)):Promise.resolve({items:[]})
    ]);
    if(!current(c)||read!==state.dashboardFinanceRead)return;
    try{
      if(financial.status!=='fulfilled')throw financial.reason;
      const summary=financial.value?.summary;
      financeTarget.innerHTML=dashboardFinanceValues(summary);
      state.data.dashboardFinance={day:today,summary};
    }catch(error){
      financeTarget.innerHTML='<div class="os-dashboard-finance-error" role="alert">'+icon('info')+
        '<div><strong>Não foi possível consultar o financeiro</strong>'+
        '<p>'+esc(error?.message||'Confira a conexão e tente novamente.')+'</p></div>'+
        button('Tentar novamente','dashboard-finance-refresh','os-outline os-small','refresh')+'</div>';
      state.data.dashboardFinance=null;
    }finally{
      financeTarget.removeAttribute('aria-busy');
    }
    try{
      if(goals.status!=='fulfilled')throw goals.reason;
      if(!Array.isArray(goals.value?.items))throw Error('Resposta inválida para metas da equipe.');
      const active=activeTeamGoals(goals.value.items,today);
      state.data.dashboardGoals={day:today,groups:active};
      if(active.length){goalsTarget.innerHTML=dashboardGoalContent(active);goalsTarget.hidden=false;}
    }catch(error){
      state.data.dashboardGoals=null;
      goalsTarget.innerHTML='<div class="os-dashboard-goals-error" role="status">'+
        icon('info')+'<span>Não foi possível consultar as metas da equipe.</span>'+
        button('Tentar novamente','dashboard-finance-refresh','os-ghost os-small','refresh')+'</div>';
      goalsTarget.hidden=false;
    }
  }
  const homeAppointmentLimit=8;
  function homeRange(today=dateKey()){
    const period=['today','yesterday','week'].includes(state.filters.homePeriod)?state.filters.homePeriod:'today';
    const shift=n=>{const d=dayDate(today);d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};
    return {period,today,start:period==='week'?shift(-6):period==='yesterday'?shift(-1):today,
      end:period==='yesterday'?shift(-1):today};
  }
  function homeCount(value){if(!Number.isSafeInteger(value)||value<0)throw Error('Não foi possível confirmar os indicadores.');return value;}
  function homeSummary(data,range){
    const s=data?.summary;
    if(!s||data.period?.start_date!==range.start||data.period?.end_date!==range.end)throw Error('O período dos indicadores não pôde ser confirmado.');
    for(const key of ['appointments','completed','confirmed','customers','completed_revenue_cents'])homeCount(s[key]);
    if(s.completed>s.appointments||s.confirmed>s.appointments)throw Error('Os indicadores estão incompletos.');
    return s;
  }
  function homeMetric(titleText,value,caption,symbol,route){
    const label=titleText+': '+value+'. '+caption;
    const actionable=routePermitted(route);
    return (actionable?'<button type="button" class="os-home-metric" data-os-route="'+route+'" aria-label="'+esc(label)+'">':'<div class="os-home-metric">')+
      '<span class="os-home-metric-title">'+esc(titleText)+'</span><strong title="'+esc(value)+'">'+esc(value)+'</strong>'+
      '<small>'+esc(caption)+'</small><span class="os-home-metric-art">'+icon(symbol)+'</span>'+(actionable?'</button>':'</div>');
  }
  function homeFrame(range){
    const hour=Number(new Intl.DateTimeFormat('en-GB',{hour:'2-digit',hourCycle:'h23',timeZone:zone()}).format(new Date())),
      greeting=hour<12?'Bom dia':hour<18?'Boa tarde':'Boa noite',
      first=String(state.bridge.user?.name||'').trim().split(/\s+/)[0],
      periodName={today:'de hoje',yesterday:'de ontem',week:'dos últimos 7 dias'}[range.period];
    const quick=(name,symbol,attrs)=>'<button type="button" class="os-home-quick" '+attrs+'><span>'+icon(symbol)+'</span><strong>'+esc(name)+'</strong></button>';
    const company=state.bridge.user?.maintenance?.active?'':tenant()?.name,
      pilot=platformWorkspace()?'<span class="os-home-pilot">'+icon('shield')+'Prévia do administrador</span>':'',
      quickActions=(writable()&&routePermitted('agenda')?quick('Novo agendamento','calendarPlus','data-os-action="new-appointment"'):'')+
        (writable()&&routePermitted('clientes')?quick('Novo cliente','userPlus','data-os-action="new-customer"'):'')+
        (routePermitted('site')?quick('Meu site','globe','data-os-route="site"'):'');
    bodyHTML('<section class="os-home-preview" aria-label="Dashboard do negócio"><header class="os-home-heading">'+
      '<div class="os-home-greeting">'+
      (company||pilot?'<div class="os-home-identity">'+(company?'<p class="os-home-company">'+esc(company)+'</p>':'')+pilot+'</div>':'')+
      '<h1>'+greeting+(first?', '+esc(first):'')+'<span>.</span></h1><p class="os-home-date">'+esc(longDay(range.today))+'</p></div>'+
      '<p id="osHomeSync" role="status" aria-live="polite"></p></header>'+
      '<div class="os-home-overview"><article class="os-home-revenue" aria-labelledby="osHomeRevenueTitle"><div class="os-home-revenue-heading"><h2 id="osHomeRevenueTitle">Faturamento <span>'+periodName+'</span></h2><span class="os-home-revenue-art">'+icon('chart')+'</span></div>'+
      '<div class="os-home-periods" role="group" aria-label="Período dos indicadores">'+[['today','Hoje'],['yesterday','Ontem'],['week','7 dias']].map(([value,label])=>'<button type="button" data-os-action="home-period" data-os-period="'+value+'" aria-pressed="'+(range.period===value)+'">'+label+'</button>').join('')+'</div>'+
      '<div id="osHomeRevenue" class="os-home-revenue-result" aria-live="polite" aria-busy="true"><strong class="os-home-revenue-value">—</strong><p class="os-home-pending">Consultando faturamento…</p></div>'+
      (permitted('performance.advanced')?'<div id="osHomeTrend" class="os-home-trend" aria-busy="true"><div class="os-home-chart-placeholder" aria-hidden="true"></div></div>':'')+
      '<div class="os-home-revenue-foot"><span>'+icon('shield')+'Atendimentos concluídos</span>'+(routePermitted('financeiro')?button('Ver financeiro','dashboard-finance-full','os-home-light-link'):'')+'</div></article>'+
      '<div id="osHomeMetrics" class="os-home-metrics" aria-label="Indicadores do período" aria-live="polite" aria-busy="true">'+homeMetric('Atendimentos','—','Consultando período…','list','agenda')+homeMetric('Clientes cadastrados','—','Consultando carteira…','users','clientes')+homeMetric('Confirmados','—','Consultando período…','clock','agenda')+homeMetric('Ticket médio','—','Consultando período…','wallet','financeiro')+'</div></div>'+
      (quickActions?'<section class="os-home-quick-actions" aria-label="Ações rápidas">'+quickActions+'</section>':'')+
      '<div class="os-home-lower">'+(routePermitted('agenda')?'<div class="os-home-agenda">'+homeAgendaFrame(range.today)+'</div>':'')+
      '<aside class="os-home-side"><section class="os-card os-home-team"><div class="os-home-panel-head"><h2>Equipe no período</h2>'+routeButton('Ver equipe','funcionarios','os-ghost os-small')+'</div><div id="osHomeTeam" aria-live="polite"><p class="os-home-muted-message">Consultando a equipe…</p></div></section><section id="osHomeGoals" class="os-card os-dashboard-goals" aria-live="polite" hidden></section></aside></div></section>');
  }
  function homeTeam(data){
    if(!Array.isArray(data.professionals))return '<p class="os-home-muted-message">Não foi possível consultar a equipe.</p>';
    const staff=data.professionals.filter(p=>p.active||Number(p.appointments)>0);
    if(!staff.length)return '<div class="os-home-empty-team">'+icon('users')+'<p>Nenhum profissional no período.</p>'+
      (writable()&&routePermitted('funcionarios')?routeButton('Cadastrar profissional','funcionarios','os-outline os-small'):'')+'</div>';
    return staff.slice(0,5).map(p=>{
      let value='—';try{value=dashboardFinanceMoney(homeCount(p.revenue_cents));}catch{}
      const name=String(p.name||'Profissional'),completed=Number.isSafeInteger(p.completed)?p.completed:null,count=Number.isSafeInteger(p.appointments)?p.appointments:null;
      return '<div class="os-home-team-row"><span class="os-home-avatar" aria-hidden="true">'+esc(name.slice(0,1).toLocaleUpperCase('pt-BR'))+'</span><div><strong>'+esc(name)+'</strong><small>'+(completed!==null&&count!==null?completed+' de '+count+' concluídos':'Resumo indisponível')+'</small></div><strong class="os-home-team-money">'+esc(value)+'</strong></div>';
    }).join('')+(staff.length>5?'<p class="os-home-team-note">'+staff.length+' profissionais no período. Veja a lista completa em Equipe.</p>':'');
  }
  function homeTrend(data,range){
    const hourly=range.period!=='week';
    if(!Array.isArray(data?.items)||data.period?.start_date!==range.start||data.period?.end_date!==range.end||hourly&&data.granularity!=='hour')
      throw Error('O período do gráfico não pôde ser confirmado.');
    const title=hourly?'Faturamento por hora':'Faturamento por dia',
      currentHour=range.period==='today'?Number(new Intl.DateTimeFormat('en-GB',{timeZone:zone(),hour:'numeric',hourCycle:'h23'}).format(new Date())):23;
    const points=Array.from({length:hourly?24:7},(_,index)=>{
      const day=hourly?range.start:shiftDay(range.start,index);
      return {id:hourly?index:day,key:hourly?day+'-'+index:day,
        label:hourly?String(index).padStart(2,'0')+'h':fmtDate(day).slice(0,5),value:0};
    });
    const byId=new Map(points.map(point=>[point.id,point]));
    for(const row of data.items){
      const point=byId.get(hourly?row.hour:row.date);
      if(!point)throw Error('O gráfico retornou uma data ou hora fora do período.');
      point.value=homeCount(point.value+homeCount(row.revenue_cents));
    }
    const max=Math.max(...points.map(point=>point.value));
    const unit=10**Math.floor(Math.log10(Math.max(1,max/2)));
    const step=[1,2,5,10].find(multiplier=>2*unit*multiplier>=max)*unit;
    const top=2*step;
    const tickMoney=new Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:2});
    const scale=[top,step,0].map(value=>'<span>R$ '+esc(tickMoney.format(value/100))+'</span>').join('');
    const saved=points.find(point=>point.key===state.filters.homeChartPoint);
    const current=points.findLast(point=>point.value>0)||points[hourly?currentHour:6]||points[0];
    const selected=saved||current;
    const detailFor=point=>point.label+' · '+(hourly&&point.id>currentHour&&!point.value?'Horário futuro':dashboardFinanceMoney(point.value));
    const bars=points.map(point=>{
      const detail=detailFor(point),active=point===selected,future=hourly&&point.id>currentHour&&!point.value;
      return '<button type="button" class="os-home-chart-column" data-os-action="home-chart-point" data-os-chart-key="'+esc(point.key)+'" data-os-chart-detail="'+esc(detail)+'"'+
        ' title="'+esc(detail)+'" aria-label="'+esc(detail)+'" aria-pressed="'+active+'" tabindex="'+(active?0:-1)+'"'+(future?' data-future="true"':'')+'>'+
        (point.value?'<span class="os-home-chart-bar" style="height:'+(point.value/top*100).toFixed(3)+'%"></span>':'')+'</button>';
    }).join('');
    const dates=points.map((point,index)=>'<span>'+(hourly&&index%4!==0?'':esc(point.label))+'</span>').join('');
    return '<div class="os-home-trend-label"><strong>'+title+'</strong><span id="osHomeChartDetail" aria-live="polite">'+
      esc(max||saved?detailFor(selected):'Sem faturamento no período')+'</span></div>'+
      '<div class="os-home-chart'+(hourly?' os-home-chart-hourly':'')+'" style="--os-chart-count:'+points.length+'">'+
      '<div class="os-home-chart-scale" aria-hidden="true">'+(max?scale:'<span></span><span></span><span>R$ 0</span>')+'</div>'+
      '<div class="os-home-chart-bars" role="group" aria-label="'+title+'">'+bars+'</div>'+
      '<div class="os-home-chart-dates" aria-hidden="true">'+dates+'</div></div>';
  }
  function selectHomeChartPoint(button,focus=false){
    const chart=$('osHomeTrend');
    if(!button||!chart?.contains(button))return;
    state.filters.homeChartPoint=button.dataset.osChartKey;
    for(const column of chart.querySelectorAll('[data-os-chart-key]')){
      column.tabIndex=column===button?0:-1;
      column.setAttribute('aria-pressed',String(column===button));
    }
    $('osHomeChartDetail').textContent=button.dataset.osChartDetail;
    if(focus)button.focus({preventScroll:true});
  }
  function homeAgendaFrame(today){
    return '<section class="os-card os-home-appointments" aria-labelledby="osDashboardAgendaTitle"><div class="os-home-panel-head"><div><h2 id="osDashboardAgendaTitle">Agendamentos de hoje</h2><p>'+esc(longDay(today))+'</p></div>'+button('Ver agenda','dashboard-agenda-full','os-ghost os-small')+'</div><div id="osDashboardAgendaContent" aria-live="polite" aria-busy="true">'+loading('Consultando os agendamentos…')+'</div></section>';
  }
  function homeAgendaResult(result,today){
    if(Array.isArray(result))result={items:result,total:result.length};
    if(!result||!Array.isArray(result.items)||!Number.isSafeInteger(result.total)||result.total<result.items.length||result.items.length>homeAppointmentLimit||(result.total>0&&!result.items.length))throw Error('A consulta de agendamentos retornou dados incompletos.');
    if(result.items.some(a=>!a||typeof a.id!=='string'||typeof a.start_at!=='string'||!Number.isFinite(Date.parse(a.start_at))||dateKey(new Date(a.start_at))!==today))throw Error('O dia dos agendamentos não pôde ser confirmado.');
    const {total,items}=result;
    const appointmentCard=a=>{
      const name=appointmentName(a),time=timeLabel(a.start_at),duration=appointmentDuration(a),
        price=Number.isSafeInteger(a.total_cents)&&a.total_cents>=0?priceLabel(a.total_cents,a.status==='completed'?'fixed':a.price_mode):'—';
      return '<button type="button" class="os-home-appointment" data-os-appointment="'+esc(a.id)+'" aria-label="'+esc('Ver agendamento de '+name+', às '+time)+'">'+
        '<time datetime="'+esc(a.start_at)+'">'+esc(time)+'</time><span class="os-home-appointment-person"><strong>'+esc(name)+'</strong><small>'+esc(appointmentProfessional(a))+
        (Number.isFinite(duration)?' · '+duration+' min':'')+'</small><small>'+esc(rows(a.items).map(i=>i?.name_snapshot).filter(Boolean).join(' + ')||'Serviços do agendamento')+'</small></span>'+
        '<span class="os-home-appointment-state">'+appointmentBadge(a)+'<strong>'+esc(price)+'</strong></span></button>';
    };
    const html=total?'<div class="os-home-agenda-summary"><span>'+total+' agendamento'+(total===1?'':'s')+' hoje</span>'+(total>items.length?'<span>Exibindo '+items.length+'</span>':'')+'</div><div class="os-home-appointment-list">'+items.map(appointmentCard).join('')+'</div>':
      '<div class="os-home-agenda-empty"><span aria-hidden="true">'+icon('calendar')+'</span><div><strong>Nenhum agendamento para hoje</strong><p>Os novos horários aparecem aqui automaticamente.</p></div></div>';
    return {data:{...result,day:today},html};
  }
  function homePatch(id,html){
    const node=$(id);if(!node||node._osHomeHTML===html)return;
    const key=button=>button?.dataset?.osChartKey||button?.dataset?.osAppointment||button?.dataset?.osAction||button?.querySelector('.os-home-metric-title')?.textContent||button?.dataset?.osRoute;
    const focused=node.contains(document.activeElement)?key(document.activeElement):null;
    node.innerHTML=html;node._osHomeHTML=html;
    if(focused)[...node.querySelectorAll('button')].find(b=>key(b)===focused)?.focus({preventScroll:true});
  }
  function stopHomeLive(){clearInterval(state.homeLiveTimer);state.homeLiveTimer=null;state.homePending=null;state.homePreviewRead=(state.homePreviewRead||0)+1;state.homeNextRead=0;state.homeFailures=0;state.homeAgain=false;}
  function ensureHomeLive(){
    if(state.homeLiveTimer)return;
    state.homeLiveTimer=setInterval(()=>{if(state.mounted&&homePreviewEnabled()&&state.route==='dashboard'&&tenant()&&!state.busy&&document.visibilityState!=='hidden')void loadHomePreview(context(),dateKey(),{background:true}).catch(()=>{});},5000);
  }
  function prepareBookingDialog(){
    const dialog=$('osDialog');if(!dialog||!['appointment','fixed-client'].includes(state.dialog?.type))return;
    dialog.classList.add('os-home-booking');
    if(!dialog.querySelector('.os-home-booking-header')){
      const heading=dialog.querySelector('#osDialogTitle'),close=dialog.querySelector('.os-close'),header=document.createElement('header');
      header.className='os-home-booking-header';heading?.setAttribute('tabindex','-1');
      if(heading)header.append(heading);if(close)header.append(close);dialog.prepend(header);
    }
    const form=dialog.querySelector('[data-os-form=appointment],[data-os-form=fixed-client]');
    if(form&&!form.querySelector('.os-home-booking-scroll')){
      const scroll=document.createElement('div');scroll.className='os-home-booking-scroll';
      for(const child of [...form.children])if(!child.classList.contains('os-form-actions'))scroll.append(child);
      form.prepend(scroll);
    }
    dialog.scrollTop=0;
  }
  async function loadHomePreview(c=context(),today=dateKey(),{background=false,force=false}={}){
    if(!current(c)||!homePreviewEnabled()||state.route!=='dashboard')return;
    const range=homeRange(today),pending=state.homePending;
    if(background&&pending&&current(pending.context)){if(force)state.homeAgain=true;return;}
    if(background&&!force&&Date.now()<(state.homeNextRead||0))return;
    if(!background)state.homeAgain=false;
    const read=state.homePreviewRead=(state.homePreviewRead||0)+1,previous=state.data.homePreview,
      keep=background&&!!document.querySelector('.os-home-preview')&&previous?.range?.today===today&&previous?.range?.period===range.period;
    if(!keep){state.data.homePreview=null;homeFrame(range);}
    ensureHomeLive();
    const token=state.homePending={context:c,read},valid=()=>current(c)&&homePreviewEnabled()&&state.route==='dashboard'&&read===state.homePreviewRead;
    const readTrend=permitted('performance.advanced'),readGoals=permitted('goals.manage')&&routePermitted('desempenho'),readAgenda=routePermitted('agenda');
    const reads=await Promise.allSettled([
      request(mgmt('/dashboard?'+query({start_date:range.start,end_date:range.end}))),
      readTrend?request(mgmt('/performance/daily?'+query({start_date:range.start,end_date:range.end,granularity:range.period==='week'?'day':'hour'}))):null,
      readGoals?request(mgmt('/goals?'+query({start_date:today,end_date:today}))):null,
      readAgenda?request(apiPath('/appointments?'+query({paged:true,day:today,limit:homeAppointmentLimit,offset:0}))):null
    ]);
    if(state.homePending===token)state.homePending=null;
    if(!valid())return;
    const [summary,trend,goals,agenda]=reads;let failed=false;
    try{
      if(summary.status!=='fulfilled')throw summary.reason;
      const data=summary.value,s=homeSummary(data,range),revenue=dashboardFinanceMoney(s.completed_revenue_cents),
        caption=range.period==='today'?'no dia':range.period==='yesterday'?'ontem':'nos últimos 7 dias';
      state.data.homePreview={range,data};state.data.dashboard=data;
      homePatch('osHomeRevenue','<strong class="os-home-revenue-value'+(revenue.length>17?' os-home-long-value':'')+'" title="'+esc(revenue)+'">'+esc(revenue)+'</strong><div class="os-home-revenue-description"><span>'+s.completed+' '+(s.completed===1?'atendimento concluído':'atendimentos concluídos')+'</span><span>'+esc(fmtDate(range.start)+(range.start!==range.end?' a '+fmtDate(range.end):''))+'</span></div>');
      const ticket=s.completed?Math.round(s.completed_revenue_cents/s.completed):0;
      homePatch('osHomeMetrics',homeMetric('Atendimentos',s.completed+' / '+s.appointments,'concluídos '+caption,'list','agenda')+homeMetric('Clientes cadastrados',s.customers.toLocaleString('pt-BR'),'carteira ativa da empresa','users','clientes')+homeMetric('Confirmados',s.confirmed.toLocaleString('pt-BR'),'agendamentos '+caption,'clock','agenda')+homeMetric('Ticket médio',dashboardFinanceMoney(ticket),'por atendimento concluído','wallet','financeiro'));
      homePatch('osHomeTeam',homeTeam(data));
    }catch(error){
      failed=true;
      if(!keep){
        homePatch('osHomeRevenue','<p class="os-home-revenue-error" role="alert">Não foi possível consultar o faturamento.</p>');
        homePatch('osHomeMetrics','<div class="os-home-error" role="alert">'+icon('info')+'<strong>Indicadores indisponíveis</strong><p>'+esc(error?.message||'Tentando reconectar automaticamente.')+'</p></div>');
        homePatch('osHomeTeam','<p class="os-home-muted-message">Resumo da equipe indisponível.</p>');
      }
    }
    if(readTrend)try{if(trend.status!=='fulfilled')throw trend.reason;homePatch('osHomeTrend',homeTrend(trend.value,range));}
    catch{failed=true;if(!keep)homePatch('osHomeTrend','<p class="os-home-trend-error" role="status">Evolução indisponível. A reconexão é automática.</p>');}
    if(readGoals)try{
      if(goals.status!=='fulfilled')throw goals.reason;if(!Array.isArray(goals.value?.items))throw Error('Resposta incompleta.');
      const active=activeTeamGoals(goals.value.items,today),target=$('osHomeGoals');
      homePatch('osHomeGoals',dashboardGoalContent(active,{homePreview:true}));
      target.hidden=!active.length;
    }catch{failed=true;if(!keep){homePatch('osHomeGoals','<p class="os-home-muted-message">As metas serão consultadas novamente automaticamente.</p>');$('osHomeGoals').hidden=false;}}
    if(readAgenda)try{if(agenda.status!=='fulfilled')throw agenda.reason;const result=homeAgendaResult(agenda.value,today);state.data.dashboardAgenda=result.data;homePatch('osDashboardAgendaContent',result.html);}
    catch{failed=true;if(!keep){state.data.dashboardAgenda=null;homePatch('osDashboardAgendaContent','<div class="os-home-agenda-error" role="status">'+icon('info')+'<div><strong>Agenda temporariamente indisponível</strong><p>Reconectando automaticamente.</p></div></div>');}}
    for(const id of ['osHomeRevenue','osHomeMetrics','osHomeTrend','osDashboardAgendaContent'])$(id)?.removeAttribute('aria-busy');
    state.homeFailures=failed?Math.min(3,(state.homeFailures||0)+1):0;
    state.homeNextRead=failed?Date.now()+Math.min(30000,5000*2**(state.homeFailures-1)):0;
    if($('osHomeSync'))$('osHomeSync').textContent=failed?(keep?'Dados da última consulta · reconectando…':'Reconectando automaticamente…'):'';
    if(state.homeAgain){state.homeAgain=false;await loadHomePreview(context(),dateKey(),{background:true,force:true});}
  }

  const receptionStatuses=[
    ['confirmed','Confirmadas','calendar'],['completed','Concluídas','check'],
    ['cancelled','Canceladas','close'],['no_show','Faltas','clock']
  ];
  function chairTime(seconds){
    if(seconds>0&&seconds<60)return 'menos de 1 min';
    const minutes=Math.floor(seconds/60),hours=Math.floor(minutes/60);
    if(!hours)return minutes+' min';
    return hours+' h'+(minutes%60?' '+minutes%60+' min':'');
  }
  function chairOccupancyMarkup(metric){
    const {hours_status:status,active_chairs:chairs,capacity_seconds:capacity,reserved_seconds:reserved}=metric||{};
    if(!/^\d{4}-\d{2}-\d{2}$/.test(metric?.day)||!Number.isSafeInteger(chairs)||chairs<0||
       !['open','closed','unconfigured'].includes(status))throw Error('Resumo de cadeiras incompleto');
    const unknown=status==='unconfigured';
    if(unknown?(capacity!==null||reserved!==null):(!Number.isSafeInteger(capacity)||!Number.isSafeInteger(reserved)||
       reserved<0||reserved>capacity||((status==='closed'||chairs===0)&&capacity!==0)))throw Error('Resumo de cadeiras inconsistente');
    let empty='';
    if(!chairs)empty='Nenhuma cadeira ativa na clínica.';
    else if(unknown)empty='Cadastre o expediente da clínica para calcular a ocupação.';
    else if(status==='closed'||!capacity)empty='Sem expediente previsto para hoje.';
    if(empty)return '<p class="os-reception-empty">'+empty+'</p>';
    const percent=new Intl.NumberFormat('pt-BR',{style:'percent',maximumFractionDigits:1}).format(reserved/capacity);
    const chairLabel=chairs===1?'1 cadeira ativa':chairs+' cadeiras ativas';
    return '<div class="os-chair-heading"><strong>'+esc(percent)+'</strong><span>'+chairLabel+'</span></div>'+
      '<progress aria-label="Parcela do expediente reservada" max="'+capacity+'" value="'+reserved+'">'+esc(percent)+'</progress>'+
      '<p>Tempo reservado · '+chairTime(reserved)+' de '+chairTime(capacity)+'</p>';
  }
  async function mountDentalReception(c){
    const shortcuts=[];
    // Contextual access to the real clinical modules, not synthetic preview pages.
    // Every destination passes through the existing route/role checks.
    const dentalActions=[];
    const journeyItem=(symbol,label,description,attrs)=>
      '<button type="button" class="os-dental-journey-action" '+attrs+'>'+
      '<span class="os-dental-journey-icon" aria-hidden="true">'+icon(symbol)+'</span>'+
      '<span><strong>'+esc(label)+'</strong><small>'+esc(description)+'</small></span>'+icon('chevron')+'</button>';
    if(routePermitted('pacientes-odonto'))
      dentalActions.push(journeyItem('users','Pacientes','Cadastro e histórico de consultas','data-os-route="pacientes-odonto"'));
    else if(routePermitted('clientes'))
      dentalActions.push(journeyItem('users','Contatos da agenda','Cadastros administrativos','data-os-route="clientes"'));
    if(routePermitted('clinica')){
      dentalActions.push(journeyItem('clipboard','Anamnese e prontuários','Registro clínico autorizado','data-os-dental-entry="anamnesis"'));
      dentalActions.push(journeyItem('tooth','Odontograma','Dentes e achados por face','data-os-dental-entry="odontogram"'));
      dentalActions.push(journeyItem('fileCheck','Planos de tratamento','Etapas e acompanhamento','data-os-dental-entry="treatment"'));
      dentalActions.push(journeyItem('wallet','Orçamentos','Planejamento e valores','data-os-dental-entry="budget"'));
    }
    const dentalJourney=dentalActions.length?'<section class="os-card os-reception-card os-dental-journey-card" aria-labelledby="osDentalJourneyTitle">'+
      '<header><div><h2 id="osDentalJourneyTitle">Jornada do paciente</h2>'+
      '<p>Abra uma área clínica no fluxo da Orion, com as permissões da equipe.</p></div></header>'+
      '<div class="os-dental-journey-links">'+dentalActions.join('')+'</div></section>':'';

    if(writable()&&routePermitted('agenda'))shortcuts.push(button('Nova consulta','new-appointment','','plus'));
    if(writable()&&routePermitted('pacientes-odonto'))shortcuts.push(button('Novo paciente','new-dental-patient','os-outline','userPlus'));
    else if(writable()&&routePermitted('clientes'))shortcuts.push(button(dedicatedPatients()?'Novo contato':'Novo paciente','new-customer','os-outline','userPlus'));
    const agendaLink=routePermitted('agenda')?button('Ver agenda','dashboard-agenda-full','os-ghost os-small','calendar'):'';
    const financeLink=routePermitted('financeiro')?routeButton('Ver financeiro','financeiro','os-ghost os-small','wallet'):'';
    bodyHTML('<section class="os-reception" aria-labelledby="osReceptionTitle">'+
      '<header class="os-reception-head"><div><h1 id="osReceptionTitle">Dashboard</h1><p>'+esc(tenant()?.name||'')+'</p></div>'+
      (shortcuts.length?'<div class="os-reception-actions">'+shortcuts.join('')+'</div>':'')+'</header>'+
      '<section class="os-card os-reception-card" aria-labelledby="osConsultasTitle"><header><div><h2 id="osConsultasTitle">Consultas de hoje</h2>'+
      '<p id="osReceptionDate"></p></div>'+agendaLink+'</header><div id="osReceptionCounts">'+loading('Consultando a agenda…')+'</div></section>'+
      dentalJourney+
      '<section class="os-card os-reception-card" aria-labelledby="osProximasTitle"><header><h2 id="osProximasTitle">Próximas consultas</h2></header>'+
      '<div id="osReceptionUpcoming" aria-busy="true"></div></section>'+
      '<p id="osReceptionNotice" class="os-reception-notice" role="status"></p>'+
      (state.entitlements?.dental_clinical_enabled===true?'<section class="os-card os-reception-card" aria-labelledby="osChairTitle"><header><h2 id="osChairTitle">Ocupação das cadeiras hoje</h2></header>'+
        '<div id="osChairOccupancy" class="os-chair-occupancy" aria-busy="true">'+loading('Consultando as reservas…')+'</div>'+
        '<p id="osChairNotice" class="os-reception-notice" role="status"></p></section>':'')+
      (financeLink?'<section class="os-card os-reception-card" aria-labelledby="osCashTitle"><header><h2 id="osCashTitle">Caixa da clínica</h2>'+financeLink+'</header>'+
        '<div id="osCashRange" class="os-pill-tabs os-cash-range" role="group" aria-label="Período do caixa">'+
        '<button type="button" class="os-pill-tab" data-cash-range="day" aria-pressed="true">Hoje</button>'+
        '<button type="button" class="os-pill-tab" data-cash-range="month" aria-pressed="false">Mês até hoje</button></div>'+
        '<div id="osCashAmounts" aria-busy="true">'+loading('Consultando o caixa…')+'</div><p class="os-reception-notice" id="osCashNotice" role="status"></p></section>':'')+'</section>');
    const counts=$('osReceptionCounts'),upcoming=$('osReceptionUpcoming'),notice=$('osReceptionNotice');
    let busy=false,lastSnapshot='';
    async function refresh(){
      if(busy||!current(c))return;
      busy=true;
      try{
        const data=await request(apiPath('/dental/reception/today'));
        if(!current(c))return;
        if(!data||!/^\d{4}-\d{2}-\d{2}$/.test(data.day)||!data.timezone||
           !receptionStatuses.every(([key])=>Number.isSafeInteger(data.counts?.[key])&&data.counts[key]>=0)||
           !Array.isArray(data.upcoming)||data.upcoming.length>5||
           data.upcoming.some(slot=>!slot||typeof slot.professional!=='string'||
             !Number.isFinite(Date.parse(slot.start_at))||!(Date.parse(slot.end_at)>Date.parse(slot.start_at))))
          throw Error('Resposta incompleta');
        const clock=new Intl.DateTimeFormat('pt-BR',{timeZone:data.timezone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
        const snapshot=JSON.stringify([data.day,data.timezone,data.counts,data.upcoming]);
        notice.textContent='';
        if(snapshot!==lastSnapshot){
          $('osReceptionDate').textContent=longDay(data.day);
          counts.innerHTML='<dl class="os-reception-metrics">'+receptionStatuses.map(([key,label,symbol])=>
            '<div><dt>'+icon(symbol)+'<span>'+esc(label)+'</span></dt><dd>'+data.counts[key]+'</dd></div>').join('')+'</dl>';
          upcoming.innerHTML=data.upcoming.length?'<ol class="os-reception-visits">'+data.upcoming.map(slot=>
            '<li><time datetime="'+esc(slot.start_at)+'">'+esc(clock.format(new Date(slot.start_at)))+'</time>'+
            '<span>'+esc(slot.professional)+'</span><small>Até '+esc(clock.format(new Date(slot.end_at)))+'</small></li>').join('')+'</ol>':
            '<p class="os-reception-empty">Nenhuma consulta confirmada para o restante do dia.</p>';
          lastSnapshot=snapshot;
        }
      }catch{
        if(!current(c))return;
        if(!lastSnapshot){counts.replaceChildren();upcoming.replaceChildren();}
        notice.textContent=lastSnapshot?'Exibindo a última consulta à agenda. Tentando reconectar…':'Não foi possível consultar a agenda da clínica. Tentando novamente…';
      }finally{busy=false;if(current(c))upcoming.setAttribute('aria-busy','false');}
    }
    const chairView=$('osChairOccupancy'),chairNotice=$('osChairNotice');
    let chairsBusy=false,chairSnapshot='',chairDay='';
    async function refreshChairs(){
      if(!chairView||chairsBusy||!current(c))return;
      chairsBusy=true;
      try{
        const metric=await request(apiPath('/dental/reception/chair-occupancy'));
        if(!current(c))return;
        const markup=chairOccupancyMarkup(metric);
        if(markup!==chairSnapshot){chairView.innerHTML=markup;chairSnapshot=markup;}
        chairDay=metric.day;chairNotice.textContent='';
      }catch{
        if(!current(c))return;
        if(!chairSnapshot||chairDay!==dateKey()){chairView.replaceChildren();chairSnapshot='';}
        chairNotice.textContent=chairSnapshot?'Exibindo a última leitura das cadeiras. Tentando reconectar…':'Não foi possível consultar a ocupação. Tentando novamente…';
      }finally{
        chairsBusy=false;if(current(c))chairView.setAttribute('aria-busy','false');
      }
    }
    const cashAmounts=$('osCashAmounts'),cashNotice=$('osCashNotice'),rangePicker=$('osCashRange');
    let cashRange='day',cashRequest=0,activeKey='',shownKey='',lastReadAt=0;
    async function refreshCash(){
      if(!cashAmounts||!current(c)||!routePermitted('financeiro'))return;
      const end=dateKey(),start=cashRange==='day'?end:end.slice(0,8)+'01',key=start+'/'+end;
      if(activeKey===key||(shownKey===key&&Date.now()-lastReadAt<60000))return;
      activeKey=key;const version=++cashRequest;
      if(shownKey!==key){
        shownKey='';cashAmounts.innerHTML=loading('Consultando o caixa…');cashNotice.textContent='';
      }
      cashAmounts.setAttribute('aria-busy','true');
      try{
        const result=await request(mgmt('/finance/summary?start_date='+start+'&end_date='+end));
        if(!current(c)||version!==cashRequest||!routePermitted('financeiro'))return;
        const financial=result?.summary,period=result?.period;
        const metrics=[['income_cents','Recebido'],['expense_cents','Despesas pagas'],
          ['balance_cents','Saldo do período'],['pending_income_cents','Receitas em aberto']];
        if(period?.start_date!==start||period?.end_date!==end||
           !metrics.every(([k])=>Number.isSafeInteger(financial?.[k])&&(k==='balance_cents'||financial[k]>=0))||
           financial.balance_cents!==financial.income_cents-financial.expense_cents)
          throw Error('Resumo inconsistente.');
        cashAmounts.innerHTML='<dl class="os-cash-values">'+metrics.map(([k,label])=>{
          const amount=dashboardFinanceMoney(financial[k]);
          return '<div'+(amount.length>15?' class="os-cash-long"':'')+'><dt>'+label+'</dt><dd>'+esc(amount)+'</dd></div>';
        }).join('')+'</dl>';
        cashNotice.textContent='';shownKey=key;lastReadAt=Date.now();
      }catch{
        if(!current(c)||version!==cashRequest)return;
        if(!shownKey)cashAmounts.replaceChildren();
        cashNotice.textContent=shownKey===key?'Exibindo a última leitura do caixa. Tentando reconectar…':'Não foi possível consultar o caixa deste período. Tentando novamente…';
      }finally{
        if(current(c)&&version===cashRequest){activeKey='';cashAmounts.setAttribute('aria-busy','false');}
      }
    }
    rangePicker?.addEventListener('click',event=>{
      const target=event.target.closest('[data-cash-range]');
      if(!target||!rangePicker.contains(target))return;
      cashRange=target.dataset.cashRange;
      for(const choice of rangePicker.querySelectorAll('button'))choice.setAttribute('aria-pressed',String(choice===target));
      void refreshCash();
    });
    state.clockTimer=setInterval(()=>{if(document.visibilityState!=='hidden'){void refresh();void refreshChairs();void refreshCash();}},30000);
    await Promise.all([refresh(),refreshChairs(),refreshCash()]);
  }
  function renderDashboard(data,today=dateKey()){
    const s=data.summary||{},t=tenant(),can=writable(),hours=Number(new Intl.DateTimeFormat('en-GB',{hour:'2-digit',hourCycle:'h23',timeZone:zone()}).format(new Date()));
    const greeting=hours<12?'Bom dia':hours<18?'Boa tarde':'Boa noite';
    const quick=(titleText,sub,action,symbol,primary=false)=>'<button type="button" class="os-quick-action'+(primary?' os-primary':'')+'" data-os-action="'+action+'"'+(!can&&action!=='agenda-open'?' disabled':'')+'><span class="os-action-icon">'+icon(symbol)+'</span><div><strong>'+esc(titleText)+'</strong><small>'+esc(sub)+'</small></div>'+icon('chevron')+'</button>';
    let html='<div class="os-dashboard-title"><p class="os-date-label">'+esc(longDay(dateKey()))+'</p><h1>'+esc(routeLabel('dashboard'))+'</h1><p class="os-dashboard-greeting">'+greeting+', '+esc(t?.name||'seu negócio')+'.</p></div>'+(!can?'<div class="os-notice os-readonly">'+icon('lock')+'<p>Seu acesso a esta empresa é somente para consulta.</p></div>':'')+'<div class="os-space">';
    html+='<section class="os-quick-actions" aria-label="Ações rápidas">'+quick('Novo agendamento','Marque um horário em segundos','new-appointment','calendarPlus',true)+quick('Novo cliente','Cadastre nome e telefone','new-customer','userPlus')+'</section>';
    html+='<section class="os-dashboard-today"><h2 class="os-today-title">'+'Hoje no seu negócio'+'</h2><div class="os-stats">'+[[s.appointments,'Agendados'],[s.completed,'Atendidos'],[number(s.cancelled)+number(s.no_show),'Cancel. / faltas']].map(([v,l])=>'<div class="os-stat"><strong>'+number(v)+'</strong><small>'+l+'</small></div>').join('')+'</div>'+dashboardAgendaFrame(today)+dashboardFinanceFrame()+'</section></div>';
    bodyHTML(html);
  }
  const agendaStates={
    confirmed:{label:'Confirmado',symbol:'check'},
    completed:{label:'Finalizado',symbol:'check'},
    no_show:{label:'Falta',symbol:'block'},
    cancelled_customer:{label:'Cancelado pelo cliente',symbol:'close'},
    cancelled_professional:{label:'Cancelado pelo profissional',symbol:'close'},
    cancelled_business:{label:'Cancelado pela empresa',symbol:'close'},
    cancelled:{label:'Cancelado',symbol:'close'},
    hold:{label:'Reserva temporária',symbol:'clock'},
    expired_hold:{label:'Reserva expirada',symbol:'clock'},
    unknown:{label:'Situação indisponível',symbol:'info'}
  };
  function appointmentState(appointment){
    const a=appointment||{};
    if(a.status==='cancelled'){
      if(a.cancellation?.event==='hold_expired')return 'expired_hold';
      const by=a.cancellation?.requested_by;
      return ['customer','professional','business'].includes(by)?'cancelled_'+by:'cancelled';
    }
    if(a.status==='hold'&&a.hold_expires_at&&Date.parse(a.hold_expires_at)<=Date.now())return 'expired_hold';
    return Object.hasOwn(agendaStates,a.status)?a.status:'unknown';
  }
  function appointmentBadge(a){
    const key=appointmentState(a),spec=agendaStates[key];
    return '<span class="os-appointment-status os-status-'+key+'">'+icon(spec.symbol)+'<span>'+esc(spec.label)+'</span></span>'+appointmentOrigin(a);
  }
  function appointmentOrigin(a){const label=a.allow_overlap?'Excepcional · Até 2 clientes':{exceptional:'Excepcional',retroactive:'Registrado depois'}[a.booking_mode];return label?'<span class="os-appointment-origin">'+esc(label)+'</span>':'';}
  function appointmentName(a){return customerDisplayName({name:a.customer_name,display_name:a.customer_display_name,whatsapp_name:a.whatsapp_name,phone:a.customer_phone});}
  function appointmentProfessional(a){return a.professional_name||(state.data.professionals||[]).find(p=>p.id===a.professional_id)?.name||'Profissional';}
  function appointmentDuration(a){return Math.max(0,Math.round((Date.parse(a.end_at)-Date.parse(a.start_at))/60000));}
  function appointmentHistoryOnly(a){return ['cancelled','no_show'].includes(a.status)||appointmentState(a)==='expired_hold';}
  const fixedWeekdays=['segunda-feira','terça-feira','quarta-feira','quinta-feira','sexta-feira','sábado','domingo'];
  const fixedRepeatChoices=[['weekly1','Toda semana'],['weekly2','A cada 2 semanas'],['weekly4','A cada 4 semanas'],['monthly2','2 vezes por mês'],['monthly4','4 vezes por mês']];
  const bookingModes=[['regular','Agendamento normal'],['fixed','Cliente fixo (recorrente)'],['exceptional','Horário excepcional'],['retroactive','Registrar atendimento realizado']];
  const agendaPeriod=()=>['day','week','month'].includes(state.filters.agendaPeriod)?state.filters.agendaPeriod:'day';
  function agendaBounds(){
    const day=state.filters.agendaDay||dateKey(),period=agendaPeriod();
    if(period==='week'){const start=shiftDay(day,-dayDate(day).getUTCDay());return {start,end:shiftDay(start,6)};}
    if(period==='month'){
      const start=day.slice(0,7)+'-01',next=dayDate(start);next.setUTCMonth(next.getUTCMonth()+1);
      return {start,end:shiftDay(next.toISOString().slice(0,10),-1)};
    }
    return {start:day,end:day};
  }
  function agendaShiftMonth(day,delta){
    const selected=dayDate((day||dateKey()).slice(0,7)+'-01');selected.setUTCMonth(selected.getUTCMonth()+delta);
    return selected.toISOString().slice(0,10);
  }
  function agendaSelectedDay(){
    const {start,end}=agendaBounds(),f=state.filters;
    const day=f.agendaFocusDay||f.agendaDay||dateKey();
    return day>=start&&day<=end?day:(dateKey()>=start&&dateKey()<=end?dateKey():start);
  }
  function agendaReadableDay(day){
    const label=longDay(day);
    return label.charAt(0).toLocaleUpperCase('pt-BR')+label.slice(1);
  }
  function agendaPeriodLabel(){
    const bounds=agendaBounds(),period=agendaPeriod();
    if(period==='day')return fmtDate(bounds.start);
    if(period==='week'){
      const a=dayDate(bounds.start),b=dayDate(bounds.end),month=value=>
        new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC',month:'short'}).format(value).replace(/\./g,'');
      const from=a.getUTCDate(),to=b.getUTCDate(),year=b.getUTCFullYear();
      if(a.getUTCFullYear()!==year)return from+' '+month(a)+' '+a.getUTCFullYear()+' – '+to+' '+month(b)+' '+year;
      if(a.getUTCMonth()!==b.getUTCMonth())return from+' '+month(a)+' – '+to+' '+month(b)+' '+year;
      return from+'–'+to+' '+month(b)+' '+year;
    }
    const title=new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC',month:'long',year:'numeric'}).format(dayDate(bounds.start));
    return title.charAt(0).toLocaleUpperCase('pt-BR')+title.slice(1);
  }
  function agendaFrame(readOnly=''){
    const f=state.filters,day=f.agendaDay||dateKey(),weekStart=shiftDay(day,-dayDate(day).getUTCDay()),period=agendaPeriod(),can=writable();
    const block=button('Bloquear horário','new-block','os-outline','block',can?'':'disabled');
    const book=button(dentalWorkspace()?'Nova consulta':'Novo agendamento','new-appointment','','plus',can?'':'disabled');
    return '<div class="os-agenda-heading"><div>'+(dentalWorkspace()?'':'<p class="os-agenda-eyebrow">ORGANIZE SEUS ATENDIMENTOS</p>')+
      '<h1>Agenda</h1><p class="os-date-label" id="osAgendaDate">'+esc(period==='day'?longDay(day):agendaPeriodLabel())+'</p></div><div class="os-agenda-heading-actions">'+
      (dentalWorkspace()?book+block:block+book)+'</div></div>'+
      '<div class="os-agenda-period-switch" role="tablist" aria-label="Período da agenda">'+
        [['day','Dia'],['week','Semana'],['month','Mês']].map(([value,label])=>'<button type="button" role="tab" data-os-agenda-period="'+value+'" aria-selected="'+(period===value)+'" tabindex="'+(period===value?'0':'-1')+'">'+label+'</button>').join('')+'</div>'+
      (period==='day'?'<div class="os-agenda-week"><button class="os-icon-button" type="button" data-os-action="week-prev" aria-label="Semana anterior">'+icon('left')+'</button><div class="os-week-grid" role="tablist" aria-label="Dias da semana">'+Array.from({length:7},(_,i)=>{const date=shiftDay(weekStart,i),selected=date===day;return '<button class="os-week-day" type="button" id="osAgendaDay-'+date+'" data-os-day="'+date+'" role="tab" aria-controls="osPageBody" aria-selected="'+selected+'" tabindex="'+(selected?'0':'-1')+'" aria-label="'+esc(longDay(date))+'"><small>'+['dom','seg','ter','qua','qui','sex','sáb'][i]+'</small><strong>'+dayDate(date).getUTCDate()+'</strong>'+(date===dateKey()?'<span class="os-week-today" aria-label="Hoje"></span>':'')+'</button>';}).join('')+'</div><button type="button" class="os-icon-button" data-os-action="week-next" aria-label="Próxima semana">'+icon('chevron')+'</button></div>':'')+
      '<form id="osAgendaFilters" class="os-agenda-filters" aria-label="Filtrar agendamentos"><label class="os-agenda-search"><span class="os-sr-only">Buscar por nome, telefone ou protocolo</span>'+icon('search')+'<input id="osAgendaSearch" name="query" type="search" maxlength="120" autocomplete="off" placeholder="Nome, telefone ou protocolo" value="'+esc(f.agendaQuery)+'"></label><label class="os-agenda-filter"><span>Profissional</span><select id="osAgendaProfessional" name="professional" aria-label="Filtrar por profissional"><option value="">Toda a equipe</option></select></label><label class="os-agenda-filter"><span>Situação</span><select id="osAgendaStatus" name="status" aria-label="Filtrar por situação">'+[['all','Todas as situações'],['confirmed','Confirmados'],['completed','Finalizados'],['no_show','Faltas'],['cancelled','Todos os cancelamentos'],['cancelled_customer','Pelo cliente'],['cancelled_professional','Pelo profissional'],['cancelled_business','Pela empresa'],['hold','Reservas temporárias']].map(([value,label])=>'<option value="'+value+'"'+(f.agendaStatus===value?' selected':'')+'>'+label+'</option>').join('')+'</select></label><button type="submit" class="os-sr-only">Aplicar filtros</button></form>'+
      '<div class="os-agenda-view-row"><div class="os-agenda-views" role="tablist" aria-label="Visualização da agenda">'+[['list','list','Lista'],['calendar','calendar','Calendário'],['professional','users','Equipe']].map(([value,symbol,label])=>'<button type="button" role="tab" id="osAgendaView-'+value+'" aria-controls="osPageBody" aria-selected="'+(f.agendaMode===value)+'" tabindex="'+(f.agendaMode===value?'0':'-1')+'" data-os-agenda-mode="'+value+'">'+icon(symbol)+'<span>'+label+'</span></button>').join('')+'</div><button type="button" class="os-button os-ghost os-small os-agenda-refresh" data-os-action="agenda-reload" aria-label="Atualizar agendamentos" title="Atualizar agendamentos">'+icon('refresh')+'<span class="os-sr-only">Atualizar</span></button></div>'+
      readOnly+'<div id="osAgendaSummary" class="os-agenda-summary"></div><div class="os-agenda-result-line"><p id="osAgendaCount" tabindex="-1" role="status" aria-live="polite">Carregando agendamentos...</p><div class="os-agenda-result-actions"><button type="button" id="osAgendaClear" class="os-button os-ghost os-small" data-os-action="agenda-clear" hidden>Limpar filtros</button></div></div><div id="osPageBody" role="'+(period==='day'?'tabpanel':'region')+'" '+(period==='day'?'aria-labelledby="osAgendaView-'+esc(f.agendaMode)+'"':'aria-label="Agendamentos do período"')+' tabindex="0">'+loading('Carregando os agendamentos...')+'</div>';
  }
  function syncAgendaControls(){
    const f=state.filters,select=$('osAgendaProfessional');
    if(select){const professionals=(state.data.professionals||[]).filter(p=>p.active||(state.data.appointments||[]).some(a=>a.professional_id===p.id));select.innerHTML='<option value="">Toda a equipe</option>'+professionals.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name)+(p.active?'':' (inativo)')+'</option>').join('');if(f.agendaProfessional&&!professionals.some(p=>p.id===f.agendaProfessional))select.insertAdjacentHTML('beforeend','<option value="'+esc(f.agendaProfessional)+'">Profissional selecionado</option>');select.value=f.agendaProfessional;}
    document.querySelectorAll('[data-os-agenda-mode]').forEach(button=>{const selected=button.dataset.osAgendaMode===f.agendaMode;button.setAttribute('aria-selected',String(selected));button.tabIndex=selected?0:-1;});
    document.querySelectorAll('[data-os-agenda-period]').forEach(button=>{const selected=button.dataset.osAgendaPeriod===agendaPeriod();button.setAttribute('aria-selected',String(selected));button.tabIndex=selected?0:-1;});
    if(agendaPeriod()==='day')$('osPageBody')?.setAttribute('aria-labelledby','osAgendaView-'+f.agendaMode);
    if($('osAgendaClear'))$('osAgendaClear').hidden=!f.agendaQuery&&!f.agendaProfessional&&f.agendaStatus==='all';
  }
  function agendaQuery(offset=state.filters.agendaOffset,limit=50){
    const f=state.filters,cancelledBy=f.agendaStatus.startsWith('cancelled_')?f.agendaStatus.slice(10):'';
    const range=agendaBounds(),dates=agendaPeriod()==='day'?{day:range.start}:{start_date:range.start,end_date:range.end};
    return query({paged:true,...dates,q:f.agendaQuery.trim(),professional_id:f.agendaProfessional,status:cancelledBy?'cancelled':f.agendaStatus==='all'?'':f.agendaStatus,cancellation_requested_by:cancelledBy,limit,offset});
  }
  async function decorateDentalAppointments(list){
    if(!dentalReceptionEnabled()||!list.length)return list;
    const batches=[];
    for(let start=0;start<list.length;start+=200)
      batches.push(dentalReceptionRequest('/appointment-labels','POST',{ids:list.slice(start,start+200).map(item=>item.id)}));
    const responses=await Promise.all(batches).catch(()=>[]);
    const labels=new Map(responses.flatMap(response=>rows(response)).map(row=>[row.id,row]));
    return list.map(item=>{
      const label=labels.get(item.id);
      return label?.patient_name?{...item,customer_display_name:label.patient_name,reception_label:label}:item;
    });
  }
  async function loadAgenda(c=context(),{catalogue=true}={}){
    const read=state.agendaRead=(state.agendaRead||0)+1,calendar=agendaPeriod()==='day'&&state.filters.agendaMode==='calendar',
      limit=calendar?200:agendaPeriod()==='week'?100:50,offset=calendar?0:state.filters.agendaOffset;
    state.agendaFocusRead=(state.agendaFocusRead||0)+1;
    state.data.agendaFocusResult=null;
    const valid=()=>current(c)&&read===state.agendaRead;
    $('osPageBody')?.setAttribute('aria-busy','true');
    if($('osAgendaCount'))$('osAgendaCount').textContent='Atualizando agendamentos...';
    const isPeriod=agendaPeriod()!=='day';
    const catalogueRequests=isPeriod?
      (catalogue||!state.data.professionals?Promise.allSettled([request(apiPath('/professionals'))]):null):
      (catalogue||!state.data.agendaCatalogueReady?Promise.allSettled([
        request(apiPath('/professionals')),request(apiPath('/working_hours')),request(apiPath('/schedule_blocks')),
        request(apiPath('/time_off')),request(apiPath('/working_breaks')),
        request(mgmt('/block-series?'+query({start_date:state.filters.agendaDay,end_date:state.filters.agendaDay})))
      ]):null);
    try{
      let result=await request(apiPath('/appointments?'+agendaQuery(offset,limit)));
      if(!valid())return;
      if(Array.isArray(result))result={items:result,total:result.length,limit,offset:0,has_more:false};
      if(!result||!Array.isArray(result.items)||!Number.isFinite(Number(result.total)))throw Error('A lista de agendamentos não pôde ser confirmada. Tente novamente.');
      let list=[...result.items];
      // The grid must know every appointment before offering empty cells.
      while(calendar&&result.has_more&&list.length<1000){
        const next=await request(apiPath('/appointments?'+agendaQuery(list.length,limit)));
        if(!valid())return;
        if(!Array.isArray(next?.items)||!next.items.length||number(next.total)!==number(result.total))throw Error('A agenda mudou durante a consulta. Atualize para continuar.');
        const known=new Set(list.map(item=>item.id));
        if(next.items.some(item=>known.has(item.id)))throw Error('A agenda mudou durante a consulta. Atualize para continuar.');
        list.push(...next.items);result={...next,offset:0};
      }
      const labelled=decorateDentalAppointments(list);
      if(catalogueRequests){
        const outcomes=await catalogueRequests;if(!valid())return;
        if(isPeriod){
          if(outcomes[0].status==='fulfilled')state.data.professionals=rows(outcomes[0].value);
        }else{
          const keys=['professionals','workingHours','scheduleBlocks','timeOff','workingBreaks','blockSeries'];
          outcomes.forEach((outcome,index)=>{if(outcome.status==='fulfilled')state.data[keys[index]]=rows(outcome.value);});
          state.data.agendaCatalogueReady=outcomes.every(outcome=>outcome.status==='fulfilled');
          state.data.agendaCatalogueError=state.data.agendaCatalogueReady?null:'Não foi possível consultar todos os expedientes e bloqueios. Atualize antes de usar a grade de horários.';
        }
      }
      list=await labelled;
      if(!valid())return;
      Object.assign(state.data,{appointments:list,agendaResult:{...result,items:list,offset:calendar?0:offset,limit},agendaError:null});
      if(!list.length&&offset>0&&number(result.total)>0){state.filters.agendaOffset=Math.max(0,Math.floor((number(result.total)-1)/limit)*limit);await loadAgenda(c,{catalogue:false});return;}
      syncAgendaControls();renderAgenda();
      if(agendaPeriod()!=='day'&&!state.filters.agendaRangeList)void loadAgendaFocus(c);
    }catch(error){
      if(!valid())return;
      state.data.agendaError=error;
      bodyHTML('<div class="os-agenda-error" role="alert">'+icon('info')+'<h2>Não foi possível atualizar a agenda</h2><p>'+esc(error.message||'Confira a conexão e tente novamente.')+'</p>'+button('Tentar novamente','agenda-reload','os-outline','refresh')+'</div>');
      if($('osAgendaCount'))$('osAgendaCount').textContent='A consulta não foi concluída.';
      $('osAgendaSummary')?.replaceChildren();
    }finally{if(valid())$('osPageBody')?.removeAttribute('aria-busy');}
  }

  function agendaFocusQuery(day,offset=0,limit=80){
    const f=state.filters,by=f.agendaStatus.startsWith('cancelled_')?f.agendaStatus.slice(10):'';
    return query({paged:true,day,q:f.agendaQuery.trim(),professional_id:f.agendaProfessional,
      status:by?'cancelled':f.agendaStatus==='all'?'':f.agendaStatus,
      cancellation_requested_by:by,offset,limit});
  }
  function renderAgendaFocus(){
    const target=$('osAgendaRangeFocusBody'),result=state.data.agendaFocusResult;
    if(!target||!result||result.day!==agendaSelectedDay())return;
    const items=result.items||[],total=number(result.total),offset=number(result.offset),limit=number(result.limit)||80;
    target.innerHTML=(items.length?'<div class="os-agenda-list">'+items.map(appointmentRow).join('')+'</div>':
      '<div class="os-agenda-focus-empty">'+icon('calendar')+'<p>Nenhum agendamento nesta data.</p></div>')+
      (total>limit?'<nav class="os-agenda-focus-pagination" aria-label="Outros agendamentos do dia">'+
        '<span>'+(offset+1)+'–'+Math.min(total,offset+items.length)+' de '+total+'</span><div>'+
        button('Anterior','agenda-focus-page-prev','os-outline os-small','left',offset>0?'':'disabled')+
        button('Próxima','agenda-focus-page-next','os-outline os-small','chevron',result.has_more?'':'disabled')+
        '</div></nav>':'');
    target.removeAttribute('aria-busy');
  }
  async function loadAgendaFocus(c=context()){
    const target=$('osAgendaRangeFocusBody');
    if(!target||agendaPeriod()==='day'||state.filters.agendaRangeList)return;
    const day=agendaSelectedDay(),read=state.agendaFocusRead=(state.agendaFocusRead||0)+1;
    state.data.agendaFocusResult=null;
    target.setAttribute('aria-busy','true');
    target.innerHTML=loading('Consultando atendimentos deste dia...');
    const valid=()=>current(c)&&state.route==='agenda'&&read===state.agendaFocusRead&&
      agendaPeriod()!=='day'&&!state.filters.agendaRangeList&&agendaSelectedDay()===day;
    try{
      const result=await request(apiPath('/appointments?'+agendaFocusQuery(day,state.filters.agendaFocusOffset||0)));
      if(!valid())return;
      if(!result||!Array.isArray(result.items)||!Number.isSafeInteger(Number(result.total))||
        !Number.isSafeInteger(Number(result.offset))||Number(result.total)<0)
        throw Error('Não foi possível confirmar os atendimentos do dia.');
      // A removed appointment may invalidate the currently selected day page.
      // Return to the final valid page rather than displaying a false empty day.
      const total=Number(result.total),offset=Number(result.offset),limit=Math.max(1,Number(result.limit)||80);
      if(!result.items.length&&offset>0&&total>0&&offset>=total){
        const last=Math.floor((total-1)/limit)*limit;
        if(last<offset){state.filters.agendaFocusOffset=last;await loadAgendaFocus(c);return;}
      }
      const items=await decorateDentalAppointments(result.items);
      if(!valid())return;
      state.data.agendaFocusResult={...result,items,day};
      renderAgendaFocus();
    }catch(error){
      if(valid()){
        target.removeAttribute('aria-busy');
        target.innerHTML='<div class="os-agenda-focus-empty" role="alert"><p>'+esc(error.message||'Não foi possível consultar a data.')+
          '</p>'+button('Tentar novamente','agenda-focus-retry','os-outline os-small','refresh')+'</div>';
      }
    }
  }
  async function applyAgendaFilters(){
    if(state.busy||state.route!=='agenda')return;
    clearTimeout(state.agendaSearchTimer);state.filters.agendaOffset=0;state.filters.agendaFocusOffset=0;
    await loadAgenda(context(),{catalogue:false});
  }
  function agendaPagination(){
    const result=state.data.agendaResult||{},offset=number(result.offset),limit=number(result.limit)||50,total=number(result.total);
    if((agendaPeriod()==='day'&&state.filters.agendaMode==='calendar')||total<=limit)return '';
    return '<nav class="os-agenda-pagination" aria-label="Páginas de agendamentos"><span>'+Math.min(offset+1,total)+' a '+Math.min(offset+limit,total)+' de '+total+'</span><div>'+button('Anterior','agenda-page-prev','os-outline','left',offset>0?'':'disabled')+button('Próxima','agenda-page-next','os-outline','chevron',result.has_more?'':'disabled')+'</div></nav>';
  }
  function renderAgendaSummary(list){
    const target=$('osAgendaSummary');if(!target)return;
    const counters=[['confirmed','Confirmados'],['completed','Finalizados'],['cancelled','Cancelamentos'],['no_show','Faltas']];
    const days=agendaPeriod()==='day'?null:state.data.agendaResult?.days;
    target.classList.toggle('os-agenda-summary-range',agendaPeriod()!=='day');
    const count=status=>Array.isArray(days)?days.reduce((total,day)=>total+number(day[status]),0):list.filter(a=>a.status===status).length;
    target.innerHTML='<span class="os-agenda-summary-label">'+(days?'No período':'Exibidos')+'</span>'+counters.map(([status,label])=>'<span class="os-agenda-summary-item os-status-'+status+'"><strong>'+count(status)+'</strong><span>'+label+'</span></span>').join('');
  }
  function agendaEmpty(){
    const f=state.filters,filtered=!!(f.agendaQuery||f.agendaProfessional||f.agendaStatus!=='all');
    return '<div class="os-agenda-empty">'+empty('calendar',filtered?'Nenhum agendamento com estes filtros':'Nenhum agendamento '+(agendaPeriod()==='day'?'neste dia':agendaPeriod()==='week'?'nesta semana':'neste mês'),filtered?'Ajuste a busca, o profissional ou a situação para consultar outros registros.':'Escolha outra data ou registre o próximo atendimento.',filtered?button('Limpar filtros','agenda-clear','os-outline'):writable()?button('Novo agendamento','new-appointment','','plus'):'')+'</div>';
  }
  function agendaCalendar(list,professionals,blocks){
    if(!state.data.agendaCatalogueReady)return '<div class="os-notice os-error" role="alert">'+icon('info')+'<p>'+esc(state.data.agendaCatalogueError||'Os horários e bloqueios ainda não foram carregados.')+'</p>'+button('Atualizar','agenda-reload','os-outline','refresh')+'</div>';
    if(!professionals.length)return '<div class="os-agenda-empty">'+empty('users','Nenhum profissional nesta seleção','Escolha outro profissional ou configure a equipe.',state.filters.agendaProfessional?button('Limpar filtros','agenda-clear','os-outline'):routeButton('Ver profissionais','funcionarios','os-outline','users'))+'</div>';
    const f=state.filters,weekday=(dayDate(f.agendaDay).getUTCDay()+6)%7,hours=(state.data.workingHours||[]).filter(h=>number(h.weekday)===weekday&&professionals.some(p=>p.id===h.professional_id));
    const active=list.filter(a=>!appointmentHistoryOnly(a)),archived=list.filter(appointmentHistoryOnly),dayLower=Date.parse(localISO(f.agendaDay,'00:00')),dayUpper=Date.parse(localISO(shiftDay(f.agendaDay,1),'00:00'));
    const at=value=>Date.parse(value)<=dayLower?0:Date.parse(value)>=dayUpper?1440:eventMinute(value);
    const starts=[...hours.map(h=>minuteOf(h.start_time)),...active.map(a=>at(a.start_at))],ends=[...hours.map(h=>minuteOf(h.end_time)),...active.map(a=>at(a.end_at))];
    const first=Math.max(0,Math.floor((starts.length?Math.min(...starts):540)/60)),last=Math.min(24,Math.max(first+1,Math.ceil((ends.length?Math.max(...ends):1140)/60))),count=last-first,scale=1.6;
    const complete=!(state.data.agendaResult?.has_more),filtered=!!f.agendaQuery||f.agendaStatus!=='all',canChooseCell=writable()&&complete&&!filtered;
    let html=(!complete?'<div class="os-notice os-warning">'+icon('info')+'<p>Há mais de 1.000 agendamentos nesta seleção. Filtre por profissional para carregar a grade completa. A criação por horário está pausada.</p></div>':'')+(filtered?'<div class="os-notice"><p>A grade está filtrada. Limpe a busca e a situação para consultar todos os horários ocupados e criar pela grade.</p></div>':'')+'<div class="os-calendar-caption"><span>'+esc(fmtDate(f.agendaDay))+'</span><span>Horários de '+esc(zone())+'</span></div><div class="os-calendar-shell" tabindex="0" role="region" aria-label="Grade de horários por profissional"><div class="os-calendar-board" style="grid-template-columns:52px repeat('+professionals.length+',minmax(200px,1fr))"><div class="os-calendar-column os-calendar-time-column"><div class="os-calendar-column-title os-calendar-time-title">HORA</div><div class="os-calendar-hours">'+Array.from({length:count},(_,i)=>'<div>'+String(first+i).padStart(2,'0')+':00</div>').join('')+'</div></div>';
    html+=professionals.map(p=>{
      const staffHours=hours.filter(h=>h.professional_id===p.id),staffBlocks=blocks.filter(b=>b.professional_id===p.id),staffBreaks=(state.data.workingBreaks||[]).filter(b=>staffHours.some(h=>h.id===b.working_hour_id));
      const appointments=active.filter(a=>a.professional_id===p.id).map(a=>({a,top:Math.max(0,(at(a.start_at)-first*60)*scale),height:Math.max(44,(Math.min(last*60,at(a.end_at))-Math.max(first*60,at(a.start_at)))*scale)})).sort((a,b)=>a.top-b.top);
      // Separate visual overlaps, including short appointments with a 44 px target.
      const groups=[];let group=null;
      appointments.forEach(item=>{if(!group||item.top>=group.end){group={items:[],ends:[],end:0};groups.push(group);}let lane=group.ends.findIndex(end=>end<=item.top);if(lane<0)lane=group.ends.length;item.lane=lane;group.ends[lane]=item.top+item.height;group.end=Math.max(group.end,item.top+item.height);group.items.push(item);});
      groups.forEach(group=>group.items.forEach(item=>item.lanes=group.ends.length));
      return '<div class="os-calendar-column"><div class="os-calendar-column-title"><span class="os-color-dot" style="background:'+cleanColor(p.color,'#2e7bf6')+'"></span><span title="'+esc(p.name)+'">'+esc(p.name)+'</span><small>'+appointments.length+'</small></div><div class="os-calendar-track" style="height:'+(count*96)+'px">'+
        Array.from({length:count},(_,i)=>{const minute=(first+i)*60,time=String(first+i).padStart(2,'0')+':00',isOpen=staffHours.some(h=>minuteOf(h.start_time)<minute+60&&minuteOf(h.end_time)>minute);return '<button type="button" class="os-calendar-cell '+(isOpen?'':'os-outside-hours')+'" data-os-calendar-slot="'+esc(p.id)+'" data-time="'+time+'" aria-label="Consultar horários com '+esc(p.name)+' a partir das '+time+'" '+(canChooseCell&&isOpen?'':'disabled')+'></button>';}).join('')+
        staffBreaks.map(b=>{const start=Math.max(first*60,minuteOf(b.start_time)),end=Math.min(last*60,minuteOf(b.end_time));return end>start?'<div class="os-calendar-block" style="top:'+((start-first*60)*scale)+'px;height:'+((end-start)*scale)+'px"><strong>Pausa</strong><small>'+esc(String(b.start_time).slice(0,5)+' a '+String(b.end_time).slice(0,5))+'</small></div>':'';}).join('')+
        staffBlocks.map(b=>{const start=Math.max(first*60,at(b.starts_at)),end=Math.min(last*60,at(b.ends_at));return end>start?'<button type="button" class="os-calendar-block" data-os-block="'+esc(b.id)+'" data-resource="'+b.resource+'" style="top:'+((start-first*60)*scale)+'px;height:'+Math.max(44,(end-start)*scale)+'px"><strong>'+esc(b.reason||'Bloqueado')+'</strong><small>'+esc(timeLabel(b.starts_at)+' a '+timeLabel(b.ends_at))+'</small></button>':'';}).join('')+
        appointments.map(({a,top,height,lane,lanes})=>'<button type="button" class="os-calendar-booking os-status-'+appointmentState(a)+'" data-os-appointment="'+esc(a.id)+'" style="top:'+top+'px;height:'+height+'px;left:calc('+(lane*100/lanes)+'% + 3px);width:calc('+(100/lanes)+'% - 6px)" aria-label="'+esc(timeLabel(a.start_at)+', '+appointmentName(a)+', '+agendaStates[appointmentState(a)].label+', '+(a.items||[]).map(i=>i.name_snapshot).join(', '))+'"><strong>'+icon(agendaStates[appointmentState(a)].symbol)+'<span>'+esc(timeLabel(a.start_at))+'</span> '+esc(appointmentName(a))+'</strong><small>'+esc(agendaStates[appointmentState(a)].label)+'</small>'+(height>=68?'<span class="os-calendar-status-label">'+esc((a.items||[]).map(i=>i.name_snapshot).join(' + '))+'</span>':'')+'</button>').join('')+'</div></div>';
    }).join('')+'</div></div>';
    if(!hours.length)html+='<p class="os-help os-calendar-note">Não há expediente cadastrado para este dia. Os agendamentos existentes continuam disponíveis para consulta.</p>';
    if(archived.length)html+='<section class="os-agenda-history-list"><div class="os-agenda-section-heading"><div><h2>Histórico do dia</h2><p>Registros preservados fora da grade de horários.</p></div><span>'+archived.length+'</span></div><div class="os-agenda-list">'+archived.map(appointmentRow).join('')+'</div></section>';
    return html;
  }
  const minuteOf=time=>{const parts=String(time||'00:00').split(':');return number(parts[0])*60+number(parts[1]);};
  const eventMinute=value=>minuteOf(timeLabel(value));
  function agendaBlocks(){const day=state.filters.agendaDay,lower=Date.parse(localISO(day,'00:00')),upper=Date.parse(localISO(shiftDay(day,1),'00:00'));return [...(state.data.scheduleBlocks||[]).map(b=>({...b,resource:'schedule_blocks'})),...(state.data.timeOff||[]).map(b=>({...b,resource:'time_off'}))].filter(b=>Date.parse(b.starts_at)<upper&&Date.parse(b.ends_at)>lower);}

  function agendaTeamRangeView(list){
    const title='<div class="os-agenda-range-list-heading"><div><h2>Por profissional</h2>'+
      '<p>Atendimentos de '+esc(agendaPeriodLabel())+', separados por profissional e data.</p></div></div>';
    if(!list.length)return '<div class="os-agenda-team-range" role="region" aria-label="Atendimentos por profissional">'+
      title+agendaEmpty()+agendaPagination()+'</div>';
    const groups=new Map();
    for(const appointment of list){
      const id=String(appointment.professional_id||'unassigned');
      if(!groups.has(id))groups.set(id,{name:appointmentProfessional(appointment),color:appointment.professional_color,items:[]});
      groups.get(id).items.push(appointment);
    }
    const sections=[...groups.values()].sort((a,b)=>a.name.localeCompare(b.name,'pt-BR')).map(group=>{
      const byDay=new Map();
      [...group.items].sort((a,b)=>Date.parse(a.start_at)-Date.parse(b.start_at)).forEach(item=>{
        const day=dateKey(new Date(item.start_at));
        if(!byDay.has(day))byDay.set(day,[]);
        byDay.get(day).push(item);
      });
      const daily=[...byDay].map(([day,items])=>
        '<div class="os-agenda-team-date-group"><h4 class="os-agenda-team-date-title">'+esc(agendaReadableDay(day))+
        '<span>'+items.length+' '+(items.length===1?'atendimento':'atendimentos')+'</span></h4>'+
        '<div class="os-agenda-list">'+items.map(appointmentRow).join('')+'</div></div>').join('');
      return '<section class="os-agenda-team-group"><div class="os-professional-heading">'+
        '<span class="os-color-dot" style="background:'+cleanColor(group.color,'#2e7bf6')+'"></span>'+
        '<strong>'+esc(group.name)+'</strong><span>'+group.items.length+' '+(group.items.length===1?'agendamento':'agendamentos')+'</span></div>'+
        daily+'</section>';
    }).join('');
    return '<div class="os-agenda-team-range" role="region" aria-label="Atendimentos por profissional">'+
      title+'<div class="os-professional-columns os-agenda-period-team">'+sections+'</div>'+
      agendaPagination()+'</div>';
  }
  function agendaRangeView(list,result){
    const period=agendaPeriod(),mode=state.filters.agendaMode,bounds=agendaBounds(),selected=agendaSelectedDay(),today=dateKey(),
      days=Array.isArray(result.days)?result.days:[],
      counts=new Map(days.map(item=>[String(item.day),item])),
      countOn=day=>number(counts.get(day)?.total),
      weekdays=['Dom','Seg','Ter','Qua','Qui','Sex','Sáb'];
    const markers=day=>{
      const value=counts.get(day);
      if(!value)return '';
      return '<span class="os-agenda-range-dots" aria-hidden="true">'+
        ['confirmed','completed','cancelled','no_show','hold'].filter(key=>number(value[key])>0)
          .map(key=>'<i class="os-agenda-dot-'+key+'"></i>').join('')+'</span>';
    };
    const dayButton=(day,kind)=>{
      const date=dayDate(day),count=countOn(day),focused=mode==='calendar'&&day===selected;
      return '<button type="button" class="os-agenda-range-day os-agenda-'+kind+'-day'+
        (day===today?' is-today':'')+(focused?' is-selected':'')+
        '" data-os-open-day="'+day+'" aria-pressed="'+focused+'" aria-label="'+
        esc(fmtDate(day)+': '+count+' agendamento'+(count===1?'':'s')+'. Mostrar horários.')+'">'+
        '<span class="os-agenda-range-day-title"><small>'+weekdays[date.getUTCDay()]+'</small><strong>'+date.getUTCDate()+'</strong></span>'+
        '<span class="os-agenda-range-day-count">'+(count?'<strong>'+count+'</strong>':'<span aria-hidden="true" class="os-agenda-no-bookings">·</span>')+
        '<small>'+(count===1?'agendamento':'agendamentos')+'</small></span>'+markers(day)+'</button>';
    };
    const focusTitle=()=>{
      const count=countOn(selected);
      return '<div class="os-agenda-focus-head"><div><small>AGENDA DO DIA</small><h3>'+esc(agendaReadableDay(selected))+
        '</h3><p>'+count+' agendamento'+(count===1?'':'s')+' nesta data</p></div>'+
        '<button type="button" class="os-button os-outline os-small" data-os-action="agenda-open-selected">'+icon('calendar')+
        '<span>Abrir dia</span></button></div>'+
        '<div id="osAgendaRangeFocusBody" class="os-agenda-focus-body" role="region" aria-label="Atendimentos do dia selecionado" aria-live="polite">'+
        loading('Consultando atendimentos...')+'</div>';
    };
    const wholeList=()=>{
      const grouped=new Map();
      [...list].sort((a,b)=>Date.parse(a.start_at)-Date.parse(b.start_at)).forEach(item=>{
        const day=dateKey(new Date(item.start_at));
        if(!grouped.has(day))grouped.set(day,[]);
        grouped.get(day).push(item);
      });
      const sections=[...grouped].sort(([a],[b])=>a.localeCompare(b)).map(([day,items])=>
        '<section class="os-agenda-period-group"><div class="os-agenda-period-group-heading">'+
        '<h3>'+esc(agendaReadableDay(day))+'</h3><span>'+items.length+' '+(items.length===1?'atendimento':'atendimentos')+'</span></div>'+
        '<div class="os-agenda-list">'+items.map(appointmentRow).join('')+'</div></section>').join('');
      return '<div class="os-agenda-range-all-list" role="region" aria-label="Atendimentos do período">'+
        (sections||agendaEmpty())+agendaPagination()+'</div>';
    };
    const periodNavigation='<span class="os-agenda-period-nav" role="group" aria-label="Navegar '+(period==='week'?'entre semanas':'entre meses')+'">'+
      '<button type="button" class="os-icon-button" data-os-action="agenda-prev" aria-label="'+(period==='week'?'Semana anterior':'Mês anterior')+'">'+icon('left')+'</button>'+
      '<button type="button" class="os-icon-button" data-os-action="agenda-next" aria-label="'+(period==='week'?'Próxima semana':'Próximo mês')+'">'+icon('chevron')+'</button></span>';
    const overviewClass=period==='week'?'os-agenda-week-overview-wrapper':'os-agenda-month-overview';
    const periodHeader='<section class="os-agenda-period-overview '+overviewClass+'">'+
      '<div class="os-agenda-range-heading"><h2>'+esc(agendaPeriodLabel())+'</h2>'+periodNavigation+'</div>';
    const listIntro='<div class="os-agenda-range-list-heading"><div><h2>Agendamentos '+(period==='week'?'da semana':'do mês')+'</h2>'+
      '<p>Todos os horários, organizados por data.</p></div></div>';
    if(period==='week'){
      const strip=Array.from({length:7},(_,i)=>dayButton(shiftDay(bounds.start,i),'week')).join('');
      const overview=periodHeader+'<div class="os-agenda-week-days" role="group" aria-label="Dias da semana">'+strip+'</div></section>';
      if(mode==='professional')return overview+agendaTeamRangeView(list);
      if(mode==='list')return overview+listIntro+wholeList();
      return overview+'<div class="os-agenda-range-list-heading"><div><h2>Dia selecionado</h2>'+
        '<p>Toque em um dia da semana para ver os horários.</p></div></div>'+
        '<section class="os-agenda-focus-shell os-agenda-week-focus">'+focusTitle()+'</section>';
    }
    const monthHeader=periodHeader+'</section>';
    if(mode==='professional')return monthHeader+agendaTeamRangeView(list);
    if(mode==='list')return monthHeader+listIntro+wholeList();
    const gap=dayDate(bounds.start).getUTCDay(),last=dayDate(bounds.end).getUTCDate(),
      cellCount=Math.ceil((gap+last)/7)*7;
    const grid='<div class="os-agenda-month-calendar" role="group" aria-label="Calendário do mês">'+
      '<div class="os-agenda-month-weekdays" aria-hidden="true">'+weekdays.map(x=>'<span>'+x.slice(0,3)+'</span>').join('')+'</div>'+
      '<div class="os-agenda-month-grid">'+Array.from({length:cellCount},(_,i)=>{
        const n=i-gap+1;
        return n<1||n>last?'<span class="os-agenda-month-empty" aria-hidden="true"></span>':
          dayButton(shiftDay(bounds.start,n-1),'month');
      }).join('')+'</div></div>';
    return periodHeader+'<div class="os-agenda-range-layout">'+grid+
      '<aside class="os-agenda-focus-shell">'+focusTitle()+'</aside></div></section>';
  }
  function renderAgenda(){
    const list=state.data.appointments||[],f=state.filters,result=state.data.agendaResult||{},total=number(result.total??list.length),offset=number(result.offset);
    const professionals=(state.data.professionals||[]).filter(p=>(!f.agendaProfessional||p.id===f.agendaProfessional)&&((p.active&&p.accepts_appointments!==false)||list.some(a=>a.professional_id===p.id)));
    const blocks=agendaBlocks().filter(b=>!f.agendaProfessional||b.professional_id===f.agendaProfessional);
    if($('osAgendaCount'))$('osAgendaCount').textContent=agendaPeriod()==='day'?
      (total===0?'Nenhum agendamento encontrado.':(offset||list.length<total?'Exibindo '+(offset+1)+' a '+(offset+list.length)+' de '+total:total+' agendamento'+(total===1?'':'s'))+' nesta seleção.'):
      (total+' agendamento'+(total===1?'':'s')+(agendaPeriod()==='week'?' nesta semana.':' neste mês.'));
    renderAgendaSummary(list);syncAgendaControls();
    if(agendaPeriod()!=='day'){bodyHTML(agendaRangeView(list,result));return;}
    if(f.agendaMode==='calendar'){bodyHTML(agendaCalendar(list,professionals,blocks));return;}
    let html='';
    if(f.agendaMode==='professional'&&list.length){
      const ids=[...new Set([...professionals.map(p=>p.id),...list.map(a=>a.professional_id)])];
      html='<div class="os-professional-columns">'+ids.map(id=>{const appointments=list.filter(a=>a.professional_id===id);if(!appointments.length)return '';const p=professionals.find(p=>p.id===id)||{name:appointmentProfessional(appointments[0]),color:appointments[0].professional_color};return '<section class="os-agenda-team-group"><div class="os-professional-heading"><span class="os-color-dot" style="background:'+cleanColor(p.color,'#2e7bf6')+'"></span><strong>'+esc(p.name)+'</strong><span>'+appointments.length+'</span></div><div class="os-agenda-list">'+appointments.map(appointmentRow).join('')+'</div></section>';}).join('')+'</div>';
    }else html=list.length?'<div class="os-agenda-list">'+list.map(appointmentRow).join('')+'</div>':agendaEmpty();
    html+=agendaPagination();
    if(blocks.length)html+='<section class="os-agenda-blocks"><div class="os-agenda-section-heading"><div><h2>Bloqueios e folgas</h2><p>Períodos reservados na jornada da equipe.</p></div><span>'+blocks.length+'</span></div><div class="os-block-list">'+blocks.map(b=>'<button type="button" class="os-block-list-row" data-os-block="'+esc(b.id)+'" data-resource="'+b.resource+'">'+icon('block')+'<span><strong>'+esc(b.reason||'Horário bloqueado')+'</strong><small>'+esc((state.data.professionals||[]).find(p=>p.id===b.professional_id)?.name||'Profissional')+' · '+esc(timeLabel(b.starts_at)+' a '+timeLabel(b.ends_at))+'</small></span>'+icon('chevron')+'</button>').join('')+'</div></section>';
    if(state.data.agendaCatalogueError)html+='<div class="os-notice os-warning">'+icon('info')+'<p>'+esc(state.data.agendaCatalogueError)+'</p>'+button('Atualizar','agenda-reload','os-outline','refresh')+'</div>';
    bodyHTML(html);
  }
  function showBlockDetail(id,resource){const b=(resource==='time_off'?state.data.timeOff:state.data.scheduleBlocks)?.find(b=>b.id===id);if(!b)return;const p=(state.data.professionals||[]).find(p=>p.id===b.professional_id);showDialog('block-detail','Bloqueio da agenda','<div class="os-summary">'+[['Profissional',p?.name||'—'],['Início',fmtDate(dateKey(new Date(b.starts_at)))+' às '+timeLabel(b.starts_at)],['Fim',fmtDate(dateKey(new Date(b.ends_at)))+' às '+timeLabel(b.ends_at)],['Motivo',b.reason||'Não informado']].map(([label,value])=>'<div class="os-summary-row"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>').join('')+'</div><div class="os-form-actions">'+button('Fechar','close-dialog','os-outline')+(writable()?button('Remover bloqueio','delete-block','os-danger','trash'):'')+'</div>',{record:b,resource,series:(state.data.blockSeries||[]).find(s=>(s.occurrences||[]).some(o=>o.block_id===b.id)),occurrenceDate:state.filters.agendaDay});}
  function appointmentRow(a){
    const name=appointmentName(a),professional=appointmentProfessional(a),services=(a.items||[]).map(item=>item.name_snapshot).join(' + '),status=appointmentState(a);
    return '<button type="button" class="os-agenda-item os-status-'+status+'" data-os-appointment="'+esc(a.id)+'" aria-label="'+esc('Ver agendamento de '+name+', às '+timeLabel(a.start_at)+', '+agendaStates[status].label)+'"><span class="os-agenda-time"><strong>'+esc(timeLabel(a.start_at))+'</strong><small>'+esc(timeLabel(a.end_at))+'</small></span><span class="os-agenda-person"><strong class="os-agenda-name">'+esc(name)+'</strong><span class="os-agenda-service">'+esc(services||'Serviços registrados no agendamento')+'</span><span class="os-agenda-staff"><span class="os-color-dot" style="background:'+cleanColor(a.professional_color||(state.data.professionals||[]).find(p=>p.id===a.professional_id)?.color,'#2e7bf6')+'"></span>'+esc(professional)+'<span class="os-agenda-duration">'+appointmentDuration(a)+' min</span></span></span><span class="os-agenda-meta">'+appointmentBadge(a)+(a.series_id?'<span class="os-fixed-tag">'+icon('repeat')+' Fixo</span>':'')+'<strong>'+esc(priceLabel(a.total_cents,a.status==='completed'?'fixed':a.price_mode))+'</strong></span><span class="os-agenda-row-arrow">'+icon('chevron')+'</span></button>';
  }
  async function loadCustomers(c=context()){
    if(!current(c))return;
    const f=state.filters,read=state.customerRead=(state.customerRead||0)+1;
    if(deliveryPreview()){
      if(!['active','inactive','all'].includes(f.customerStatus)){f.customerStatus='active';f.customerOffset=0;}
      const data=await request(apiPath('/delivery/crm/customers?'+query({q:f.customerQuery,status:f.customerStatus,limit:50,offset:f.customerOffset})));
      if(!current(c)||read!==state.customerRead)return;
      state.data.customers=data;state.data.activeCustomers=number(data.active_total);renderCustomers(data);return;
    }
    if(f.customerStatus==='fixed'&&!dentalWorkspace()&&!deliveryPreview()){
      const [data,active]=await Promise.all([
        request(apiPath('/appointments/series?limit=200')),
        request(mgmt('/customers?status=active&limit=1'))
      ]);
      if(!current(c)||read!==state.customerRead)return;
      state.data.fixedSeries=data;
      state.data.activeCustomers=number(active.total);
      renderFixedCustomers(data);
      return;
    }
    const filter=query({q:f.customerQuery,status:f.customerStatus,risk_days:f.customerRisk,limit:50,offset:f.customerOffset});
    const requests=[request(mgmt('/customers?'+filter))];
    if(f.customerQuery||f.customerStatus!=='active')requests.push(request(mgmt('/customers?status=active&limit=1')));
    const [data,active]=await Promise.all(requests);
    if(!current(c)||read!==state.customerRead)return;
    state.data.customers=data;state.data.activeCustomers=number((active||data).total);renderCustomers(data);
  }
  function renderFixedCustomers(data){
    const q=state.filters.customerQuery.trim().toLocaleLowerCase('pt-BR');
    const digits=q.replace(/\D/g,'');
    const series=rows(data).filter(item=>!item.closed_at&&item.next_start_at&&Date.parse(item.next_start_at)>Date.now());
    const list=series.filter(item=>!q||[item.customer_name,item.customer_phone,item.services_label,item.professional_name].some(
      text=>String(text||'').toLocaleLowerCase('pt-BR').includes(q))||(digits&&String(item.customer_phone||'').replace(/\D/g,'').includes(digits)));
    const people=new Set(series.map(item=>item.customer_id)).size;
    const count=$('osCustomersCount');
    if(count)count.textContent=people+' '+(people===1?'cliente fixo':'clientes fixos');
    if(!list.length){
      bodyHTML('<div class="os-client-empty">'+esc(q?'Nenhum cliente fixo encontrado.':'Nenhum cliente com agendamento fixo ativo.')+'</div>');
      return;
    }
    const label=item=>item.monthly_visits===2?'2 vezes por mês':item.monthly_visits===4?'4 vezes por mês':
      ({1:'Toda semana',2:'A cada 2 semanas',4:'A cada 4 semanas'}[item.interval_weeks]||'Recorrente');
    bodyHTML('<div class="os-fixed-list os-client-fixed-list">'+list.map(item=>{
      const name=item.customer_name||'Cliente',frequency=label(item);
      const date=(fixedWeekdays[item.weekday]||'')+' às '+String(item.local_time||'').slice(0,5);
      return '<button type="button" class="os-fixed-card" data-os-fixed-series="'+esc(item.id)+'" aria-label="'+esc('Ver e editar cliente fixo '+name+', '+frequency)+'">'+
        '<span class="os-fixed-card-icon">'+icon('repeat')+'</span>'+
        '<span class="os-fixed-card-main"><strong>'+esc(name)+'</strong><small>'+esc(item.services_label||'Serviço não informado')+' · '+esc(item.professional_name||'Profissional')+'</small><small>'+esc(date)+'</small></span>'+
        '<span class="os-fixed-card-side"><span class="os-badge os-neutral">'+esc(frequency)+'</span><small>Próxima: '+esc(appointmentMoment(item.next_start_at))+'</small></span>'+icon('chevron')+'</button>';
    }).join('')+'</div>');
  }

  function renderCustomers(data){
    if(deliveryPreview()&&window.OrionDeliveryCRM){
      const count=$('osCustomersCount');if(count)count.textContent=number(data.active_total)+' '+(number(data.active_total)===1?'cliente ativo':'clientes ativos');
      bodyHTML(window.OrionDeliveryCRM.renderList({...deliveryCrmView(),records:data,filters:state.filters}));return;
    }
    if(state.filters.customerStatus==='fixed'&&!dentalWorkspace()&&!deliveryPreview()){renderFixedCustomers(data);return;}
    const list=rows(data),f=state.filters,count=$('osCustomersCount');if(count)count.textContent=state.data.activeCustomers+' '+(dedicatedPatients()?(state.data.activeCustomers===1?'contato ativo':'contatos ativos'):dentalWorkspace()?(state.data.activeCustomers===1?'paciente ativo':'pacientes ativos'):(state.data.activeCustomers===1?'ativo':'ativos'));
    if(!list.length){const message=dedicatedPatients()?(f.customerQuery?'Nenhum contato encontrado.':'Nenhum contato nesta lista.'):dentalWorkspace()?(f.customerQuery?'Nenhum paciente encontrado.':f.customerStatus==='inactive'?'Nenhum paciente inativo.':'Nenhum paciente cadastrado. Cadastre o primeiro!'):f.customerQuery?'Nenhum cliente encontrado.':f.customerStatus==='at_risk'?'Nenhum cliente em risco neste período.':f.customerStatus==='inactive'?'Nenhum cliente inativo.':f.customerStatus==='birthday'?'Nenhum aniversariante nesta semana.':'Nenhum cliente ainda. Cadastre o primeiro!';bodyHTML('<div class="os-client-empty">'+esc(message)+'</div>');return;}
    const actions=c=>'<button type="button" class="os-icon-button" data-os-customer="'+esc(c.id)+'" aria-label="'+(writable()?'Editar ':'Ver ')+esc(customerDisplayName(c))+'">'+icon('edit')+'</button>'+(writable()?'<button type="button" class="os-icon-button" data-os-customer-toggle="'+esc(c.id)+'" aria-label="'+(c.active?'Inativar ':'Ativar ')+esc(customerDisplayName(c))+'">'+icon(c.active?'block':'check')+'</button><button type="button" class="os-icon-button os-negative" data-os-customer-delete="'+esc(c.id)+'" aria-label="Excluir '+esc(customerDisplayName(c))+'">'+icon('trash')+'</button>':'');
    let html='<p class="os-help os-only-mobile" style="margin-bottom:12px">'+(writable()?'Deslize para a esquerda para editar, inativar ou excluir.':'Toque em um cliente para consultar seus dados.')+'</p><div class="os-card os-no-pad os-hide-mobile"><div class="os-table-scroll"><table class="os-table"><thead><tr><th>'+(dedicatedPatients()?'Contato':dentalWorkspace()?'Paciente':'Cliente')+'</th><th>WhatsApp</th>'+(deliveryPreview()?'<th>Bairro</th><th>Cidade</th>':'<th>Última visita</th><th>Atendimentos</th>')+'<th><span class="os-sr-only">Ações</span></th></tr></thead><tbody>'+list.map(c=>'<tr><td><div class="os-person"><span class="os-avatar">'+customerAvatar(c)+'</span><div><strong>'+esc(customerDisplayName(c))+'</strong><small>'+esc(c.email||c.instagram||'')+'</small>'+
      (c.created_at?'<small class="os-client-row-created">Cadastro: '+esc(customerRegisteredAt(c.created_at))+'</small>':'')+
      (number(c.legacy_appointments)>0?'<small>Agenda antiga: '+number(c.legacy_appointments)+' agendamentos</small>':'')+
      '</div></div></td><td>'+esc(c.phone||'—')+'</td>'+(deliveryPreview()?'<td>'+esc(c.neighborhood||'—')+'</td><td>'+esc(c.city||'—')+'</td>':'<td>'+fmtDate(c.last_visit_at)+'</td><td>'+number(c.completed_appointments??c.total_appointments)+'</td>')+'<td><div class="os-table-actions">'+actions(c)+'</div></td></tr>').join('')+'</tbody></table></div></div>';
    html+='<div class="os-mobile-customers os-only-mobile">'+list.map(c=>{
      const name=customerMobileName(c),whatsapp=customerWhatsappLink(c.phone);
      const link=whatsapp?'<a class="os-client-mobile-whatsapp" href="'+whatsapp+'" target="_blank" rel="noopener noreferrer" aria-label="Abrir WhatsApp de '+esc(name)+'" title="Conversar pelo WhatsApp">'+whatsappMark+'</a>':'';
      return '<div class="os-swipe-row"><div class="os-client-mobile-front">'+
        '<button type="button" class="os-client-mobile-main'+(whatsapp?' os-client-mobile-has-whatsapp':'')+'" data-os-customer="'+esc(c.id)+'" aria-label="Ver cadastro de '+esc(name)+'">'+
        '<span class="os-avatar">'+customerAvatar(c)+'</span><span><strong>'+esc(name)+'</strong>'+
        (c.created_at?'<small class="os-client-mobile-created">Desde '+esc(fmtDate(dateKey(new Date(c.created_at))))+'</small>':'')+
        '</span>'+icon('chevron')+'</button>'+link+'</div>'+
        '<div class="os-swipe-actions">'+actions(c)+'</div></div>';
    }).join('')+'</div>';
    if(number(data.total)>50)html+='<div class="os-pagination"><span>'+String(f.customerOffset+1)+'–'+(f.customerOffset+list.length)+' de '+number(data.total)+' clientes</span><div class="os-actions">'+button('Anterior','customers-prev','os-outline os-small','left',f.customerOffset>0?'':'disabled')+button('Próxima','customers-next','os-outline os-small','chevron',f.customerOffset+list.length<number(data.total)?'':'disabled')+'</div></div>';
    bodyHTML(html);
  }
  const serviceModels=[['Atendimento','Atendimento individual'],['Consulta','Consulta inicial'],['Avaliação','Avaliação'],['Retorno','Retorno'],['Sessão','Sessão individual'],['Personalizado','Serviço personalizado']];
  // Nomes da demo são apenas sugestões para o catálogo real; valores e tempos
  // permanecem sob responsabilidade da clínica e são salvos na API existente.
  const dentalServiceModels=[
    ['Clínica geral','Avaliação odontológica'],
    ['Prevenção','Profilaxia e limpeza'],
    ['Dentística','Restauração'],
    ['Ortodontia','Consulta de ortodontia'],
    ['Endodontia','Tratamento endodôntico'],
    ['Retorno','Consulta de retorno']
  ];
  const serviceModelOptions=()=>dentalWorkspace()?dentalServiceModels:serviceModels;
  const cleanColor=(value,fallback='#8b5cf6')=>/^#[0-9a-fA-F]{6}$/.test(value||'')?value:fallback;
  function serviceRecordPayload(s){return {name:s.name,description:s.description||null,duration_min:s.duration_min,price_cents:s.price_cents,price_mode:s.price_mode||'fixed',prep_min:s.prep_min||0,cleanup_min:s.cleanup_min||0,active:s.active,category:s.category||null,color:cleanColor(s.color),image_url:s.image_url||null,sort_order:number(s.sort_order)};}
  function renderServices(){
    const list=[...(state.data.services||[])].filter(s=>!s.catalog_kind||s.catalog_kind==='base').sort((a,b)=>number(a.sort_order)-number(b.sort_order)||a.name.localeCompare(b.name,'pt-BR')),can=writable();
    let html='<section class="os-card os-service-models"><div class="os-card-header" style="margin:0"><button type="button" class="os-plain-disclosure" data-os-action="toggle-service-models" aria-expanded="false" aria-controls="osServiceModels"><span class="os-square-icon">'+icon('sparkles')+'</span><span><strong>'+(dentalWorkspace()?'Modelos de procedimentos':'Modelos de serviços')+'</strong><small>Clique para ver modelos prontos por categoria.</small></span>'+icon('down')+'</button>'+button('Do zero','new-service','os-outline os-small','plus',can?'':'disabled')+'</div><div id="osServiceModels" class="hidden"><div class="os-template-grid">'+serviceModelOptions().map(([category,name],i)=>'<button type="button" class="os-service-option" data-os-service-model="'+i+'" '+(can?'':'disabled')+'><strong>'+esc(category)+'</strong><small>'+esc(name)+'</small></button>').join('')+'</div><p class="os-help" style="margin-top:12px">Escolha um modelo e ajuste a duração e o preço antes de cadastrar.</p></div></section><div class="os-subsection-title"><h2>'+(dentalWorkspace()?'PROCEDIMENTOS CADASTRADOS':'SEUS SERVIÇOS')+'</h2>'+button(dentalWorkspace()?'Novo procedimento':'Novo serviço','new-service','os-small','plus',can?'':'disabled')+'</div><p class="os-help" style="margin-bottom:16px">Use as setas para definir a ordem em que os serviços aparecem no seu site.</p>';
    html+=list.length?'<div class="os-cards-grid os-services-grid">'+list.map((s,i)=>{
      const serviceId=esc(s.id),name=esc(s.name),color=cleanColor(s.color),photo=safePublicURL(s.image_url);
      return '<article class="os-card os-item-card os-service-card" data-os-service-card="'+serviceId+'">'+
        '<div class="os-item-top">'+
          '<div class="os-order-buttons" role="group" aria-label="Organizar '+name+'">'+
            '<button type="button" class="os-icon-button" data-os-service-order="'+serviceId+'" data-direction="-1" aria-label="Mover '+name+' para cima" '+(!can||i===0?'disabled':'')+'>'+icon('arrowUp')+'</button>'+
            '<button type="button" class="os-service-grip" data-os-service-drag="'+serviceId+'" aria-label="Arrastar '+name+' para reordenar (ou usar as setas do teclado)" title="Arraste para reordenar · use as setas do teclado" '+(can?'':'disabled')+'><svg class="os-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="5" r="1.4"/><circle cx="15" cy="5" r="1.4"/><circle cx="9" cy="12" r="1.4"/><circle cx="15" cy="12" r="1.4"/><circle cx="9" cy="19" r="1.4"/><circle cx="15" cy="19" r="1.4"/></svg></button>'+
            '<button type="button" class="os-icon-button" data-os-service-order="'+serviceId+'" data-direction="1" aria-label="Mover '+name+' para baixo" '+(!can||i===list.length-1?'disabled':'')+'>'+icon('arrowDown')+'</button>'+
          '</div>'+
          '<div class="os-service-photo" style="color:'+color+';background:'+color+'15">'+(photo?'<img src="'+esc(photo)+'" alt="" loading="lazy" referrerpolicy="no-referrer">':icon(dentalWorkspace()?'tooth':'scissors'))+'</div>'+
          '<div class="os-service-info"><h3>'+name+'</h3><p class="os-service-meta">'+number(s.duration_min)+' min · '+esc(priceLabel(s.price_cents,s.price_mode))+'</p><div class="os-service-state">'+badge(s.active?'active':'inactive')+'</div></div>'+
        '</div>'+
        '<div class="os-item-commands">'+
          '<button type="button" class="os-button os-ghost os-small os-service-edit" data-os-service="'+serviceId+'">'+icon('edit')+(can?'Editar':'Detalhes')+'</button>'+
          '<div class="os-actions os-service-controls">'+
            '<label class="os-check os-toggle os-service-toggle"><input type="checkbox" data-os-service-toggle="'+serviceId+'" aria-label="'+(s.active?'Inativar ':'Ativar ')+name+'" '+(s.active?'checked ':'')+(can?'':'disabled')+'></label>'+
            '<button type="button" class="os-icon-button os-negative os-service-delete" data-os-service-delete="'+serviceId+'" aria-label="Excluir '+name+'" '+(can?'':'disabled')+'>'+icon('trash')+'</button>'+
          '</div>'+
        '</div></article>';
    }).join('')+'</div>':'<div class="os-card">'+empty('scissors','Nenhum serviço cadastrado','Comece por um modelo ou cadastre seu primeiro serviço.',button('Novo serviço','new-service','','plus',can?'':'disabled'))+'</div>';
    html+='<section id="osPackagesSection" class="os-packages-section" aria-label="Pacotes e combos">'+
      '<div class="os-packages-heading"><div><h2>Pacotes e combos</h2><p>Combine serviços com preço especial.</p></div>'+
      button('Novo combo','new-package','os-outline os-small','plus',can?'':'disabled')+'</div>'+
      '<div id="osPackagesBody">'+loading('Carregando pacotes e combos…')+'</div></section>';bodyHTML(html);void loadPackages();
  }
  function renderProfessionals(){
    const all=state.data.professionals||[],can=writable(),dental=dentalReceptionEnabled();
    if(state.filters.staffTab==='permissions'){bodyHTML(renderTeam());return;}
    const active=all.filter(p=>p.active!==false),inactive=all.filter(p=>p.active===false),
      isInactive=state.filters.staffStatus==='inactive',list=isInactive?inactive:active;
    let html=(atProfessionalLimit()?'<p class="os-notice" role="status">Você atingiu o limite de profissionais do seu plano. '+routeButton('Conhecer planos','plano','os-outline os-small')+'</p>':'')+
      (dental?'':'<div class="os-staff-intro"><p>Cadastre e gerencie sua equipe.</p>'+button(dentalWorkspace()?'Novo profissional':'Novo funcionário','new-professional','','plus',can?'':'disabled')+'</div>')+
      (isInactive?'':renderInvitations(true))+
      '<div class="os-staff-toolbar"><div class="os-subsection-title"><h2>PROFISSIONAIS <span class="os-badge os-neutral">'+list.length+'</span></h2></div>'+
      '<div class="os-pill-tabs os-staff-status-tabs" role="tablist" aria-label="Situação dos profissionais">'+
      [['active','Ativos',active.length],['inactive','Inativos',inactive.length]].map(([value,label,count])=>
        '<button type="button" class="os-pill-tab" role="tab" aria-selected="'+(state.filters.staffStatus===value)+'" data-os-staff-status-filter="'+value+'">'+label+'<span class="os-staff-tab-count">'+count+'</span></button>'
      ).join('')+'</div></div>';
    if(isInactive)html+='<p class="os-help os-staff-inactive-note">Os profissionais removidos ficam aqui para consulta ou reativação. Agendamentos anteriores, comissões e histórico financeiro são preservados.</p>';
    if(list.length){
      html+='<div class="os-cards-grid os-staff-grid">'+list.map(p=>{
        const id=esc(p.id),name=esc(p.name),activeStatus=p.active!==false,
          photo=safePublicURL(p.image_url),
          statusButton='<button class="os-button os-ghost os-small '+(activeStatus?'os-staff-remove':'os-staff-reactivate')+'" type="button" data-os-professional-status="'+id+'" aria-label="'+(activeStatus?'Remover ':'Reativar ')+name+'" '+(can?'':'disabled')+'>'+icon(activeStatus?'trash':'refresh')+(activeStatus?'Remover':'Reativar')+'</button>';
        const specialty=dental&&p.specialties?.length?p.specialties.join(' · '):p.specialty||'Profissional';
        return '<article class="os-card os-staff-card"><button class="os-staff-open" type="button" data-os-professional="'+id+'"><span class="os-avatar" style="background:'+cleanColor(p.color,'#31ad52')+'1a;color:'+cleanColor(p.color,'#31ad52')+'">'+(photo?'<img src="'+esc(photo)+'" alt="" loading="lazy" referrerpolicy="no-referrer">':esc(initials(p.name)))+'</span><span><strong>'+name+'</strong><small>'+esc(specialty)+'</small></span>'+badge(activeStatus?'active':'inactive')+'</button>'+
          '<div class="os-staff-details"><span>'+esc(!activeStatus||p.accepts_appointments===false?'Sem agendamentos':dental&&!p.has_hours?'Expediente pendente':'Recebe agendamentos')+'</span>'+
          (dental&&p.cro_number?'<span>'+esc('CRO-'+p.cro_state+' '+p.cro_number)+'</span>':'')+
          (permitted('commissions.advanced')?'<span>'+(p.commission_mode==='per_service'?'Comissão por serviço':'Comissão '+number(p.commission_percent).toLocaleString('pt-BR')+'%')+'</span>':'')+'</div>'+
          '<div class="os-item-commands">'+(activeStatus?'<button class="os-button os-ghost os-small" type="button" data-os-hours="'+id+'">'+icon('clock')+(dental&&!p.has_hours?'Configurar horários':'Horários')+'</button>':'')+
          '<button class="os-button os-ghost os-small" type="button" data-os-professional="'+id+'">'+icon('edit')+'Editar</button>'+statusButton+'</div></article>';
      }).join('')+'</div>';
    }else{
      html+='<div class="os-card">'+(isInactive?
        empty('users',dental?'Nenhum profissional inativo':'Nenhum funcionário inativo','Os cadastros inativos aparecerão nesta lista.') :
        empty('users','Nenhum profissional ativo',dental?'Cadastre o primeiro profissional para configurar a agenda.':'Cadastre um funcionário ou reative alguém na aba Inativos.',
          button(dental?'Cadastrar primeiro profissional':dentalWorkspace()?'Novo profissional':'Novo funcionário','new-professional','','plus',can?'':'disabled')))+'</div>';
    }
    bodyHTML(html);
  }
  async function loadDentalProfessionals(c=context()){
    const response=await dentalReceptionRequest('/professionals');
    if(!current(c))return;
    state.data.professionals=rows(response);
    if(state.filters.staffTab==='permissions'&&permitted('settings.manage'))await loadDentalTeam(c);
    else renderProfessionals();
  }
  async function loadDentalTeam(c=context()){
    bodyHTML(loading('Consultando acessos da equipe…'));
    try{
      const team=await request(mgmt('/team'));
      if(!current(c)||state.filters.staffTab!=='permissions')return;
      state.data.team=team;
      renderProfessionals();
    }catch(error){
      if(current(c)&&state.filters.staffTab==='permissions')
        bodyHTML(errorHTML(error)+button('Tentar novamente','dental-team-retry','os-outline','refresh'));
    }
  }
  const teamRoles={owner:'Proprietário',editor:'Editor',viewer:'Leitor'};
  const inviteStatuses={pending:'Aguardando aceite',claimed:'Aguardando aprovação',approved:'Aprovado',revoked:'Revogado',expired:'Expirado'};
  function proAccessState(p){
    const team=state.data.team||{},link=rows(team.professional_access).find(a=>a.professional_id===p.id);
    const invite=rows(team.invitations).filter(i=>i.role==='professional'&&i.professional_id===p.id).sort((a,b)=>String(b.created_at).localeCompare(String(a.created_at)))[0];
    const pending=invite&&invite.status==='pending'&&!invite.expired;
    const lastArchive=p.last_archived_at&&Date.parse(p.last_archived_at);
    const linkVersion=link?.updated_at&&Date.parse(link.updated_at);
    const active=Boolean(link?.active&&p.active&&(!lastArchive||linkVersion>lastArchive));
    const label=active?'Acesso ativo':link?.account_id?'Acesso suspenso':pending?'Convite enviado':'Sem acesso';
    return {link,invite,pending,label,active};
  }
  function renderInvitations(compact=false){
    const items=rows(state.data.team?.invitations).filter(i=>i.role==='professional'&&i.status==='pending'&&!i.expired);
    if(compact&&!items.length)return '';
    return '<section class="os-card os-team-invites"><div class="os-card-header"><div><h2>Convites profissionais</h2><p>O convite nasce dentro do cadastro de cada profissional.</p></div></div>'+
      (items.length?'<div class="os-invitation-list">'+items.map(i=>'<div class="os-invitation-row"><div><strong>'+esc(i.email||'Profissional')+'</strong><small>Aguardando aceite · Expira em '+fmtDate(dateKey(new Date(i.expires_at)))+'</small></div>'+
        (state.data.team?.can_manage?button('Revogar','revoke-invitation','os-ghost os-small','close','data-invitation="'+esc(i.id)+'"'):'')+'</div>').join('')+'</div>':
        '<p class="os-help">Nenhum convite profissional aguardando aceite.</p>')+'</section>';
  }
  function renderTeam(){
    const team=state.data.team||{},pros=state.data.professionals||[];
    return '<div class="os-card os-team-access"><div class="os-card-header"><div><h2>Acesso dos profissionais</h2><p>Somente profissionais cadastrados podem receber um acesso individual. O acesso não permite consultar outros funcionários.</p></div></div>'+
      (pros.length?'<div class="os-invitation-list">'+pros.map(p=>{
        const access=proAccessState(p),link=access.link;
        const commands=team.can_manage?'<div class="os-actions">'+
          '<button class="os-button os-ghost os-small" type="button" data-os-professional="'+esc(p.id)+'">'+icon('edit')+'Editar</button>'+
          (link?.account_id?(access.active?button('Suspender','pro-access-suspend','os-outline os-small','lock','data-professional="'+esc(p.id)+'"'):
          (p.active?button('Reativar','pro-access-reactivate','os-outline os-small','refresh','data-professional="'+esc(p.id)+'"'):''))+
          button('Revogar vínculo','pro-access-revoke','os-ghost os-small','close','data-professional="'+esc(p.id)+'"')+
          button(link.can_manage_owner_blocks?'Proteger bloqueios da empresa':'Permitir remover bloqueios da empresa',
            'pro-block-permission','os-ghost os-small',link.can_manage_owner_blocks?'lock':'unlock',
            'data-professional="'+esc(p.id)+'"'):'')+
          '</div>':'';
        return '<div class="os-invitation-row"><div class="os-person"><span class="os-avatar">'+esc(initials(p.name))+'</span><div><strong>'+esc(p.name)+'</strong>'+
          '<small>'+esc(p.specialty||'Profissional')+' · '+esc(access.label)+(p.active?'':' · Inativo')+'</small>'+
          (link?.email?'<small>'+esc(link.email)+'</small>':'')+'</div></div>'+commands+'</div>';
      }).join('')+'</div>':'<p class="os-help">Cadastre um profissional antes de enviar um convite.</p>')+'</div>'+
      renderInvitations()+
      (rows(team.members).some(member=>member.role==='editor'||member.role==='viewer')?
        '<section class="os-card os-team-access" style="margin-top:18px"><div class="os-card-header"><div><h2>Acessos anteriores</h2><p>Contas antigas são mantidas para revisão e revogação; novos convites são exclusivos dos profissionais.</p></div></div>'+
          '<div class="os-invitation-list">'+rows(team.members).filter(member=>member.role==='editor'||member.role==='viewer').map(member=>
            '<div class="os-invitation-row"><div><strong>'+esc(member.name||member.email)+'</strong><small>'+esc(member.email||'')+' · '+esc(teamRoles[member.role]||member.role)+' · '+esc(member.active?'Ativo':'Inativo')+'</small></div>'+
            (team.can_manage?'<button class="os-button os-ghost os-small" type="button" data-os-team-member="'+esc(member.account_id)+'">'+icon('edit')+'Gerenciar</button>':'')+'</div>'
          ).join('')+'</div></section>':'')+renderLegacyInvitations();
  }
  function renderLegacyInvitations(){
    const pending=rows(state.data.team?.invitations).filter(i=>i.role!=='professional'&&
      ['pending','claimed'].includes(i.status)&&!i.expired);
    if(!pending.length)return '';
    return '<section class="os-card os-team-invites"><div class="os-card-header"><div>'+
      '<h2>Convites antigos</h2><p>Estes convites não podem mais ser aprovados. Revogue-os e utilize o cadastro de profissionais.</p>'+
      '</div></div><div class="os-invitation-list">'+pending.map(i=>
      '<div class="os-invitation-row"><div><strong>'+esc(i.email||'Convite antigo')+
      '</strong><small>'+esc(teamRoles[i.role]||i.role)+' · '+esc(inviteStatuses[i.status]||i.status)+'</small></div>'+
      (state.data.team?.can_manage?button('Revogar','revoke-invitation','os-ghost os-small','close',
        'data-invitation="'+esc(i.id)+'"'):'')+'</div>'
      ).join('')+'</div></section>';
  }
  function showInvitation(){toast('Abra o cadastro de um profissional para enviar o convite.');}
  function invitationDeliveryNotice(result){
    const labels={queued:'Convite na fila de envio. A entrega ainda não foi confirmada.',accepted:'O provedor aceitou o envio do convite. Isso não confirma a entrega.',failed:'Não foi possível concluir o envio por e-mail.',disabled:'O envio por e-mail está indisponível.',manual:'Compartilhe o link com a pessoa convidada.',suppressed:'O envio por e-mail não foi realizado.',expired:'O envio deste convite expirou.',uncertain:'O resultado do envio não foi confirmado. Confira a situação antes de tentar novamente.'};
    const text=labels[result.email_delivery?.status];return text?'<p class="os-help" role="status">'+esc(text)+'</p>':'';
  }
  function showInvitationResult(result){const link=safePublicURL(result.link);showDialog('invitation-result','Convite criado',invitationDeliveryNotice(result)+(link?'<p class="os-help">Copie o link agora e compartilhe com a pessoa convidada. Ele será exibido apenas nesta tela.</p><div class="os-copy-field"><input readonly value="'+esc(link)+'" aria-label="Link do convite">'+button('Copiar','copy-invitation','','copy')+'</div><p class="os-help">O convite expira em '+fmtDate(dateKey(new Date(result.expires_at)))+'. O acesso depende de aprovação depois do aceite.</p><div class="os-form-actions">'+button('Concluir','close-dialog','os-outline')+'</div>':'<p class="os-help">Este convite já havia sido criado. O link é exibido apenas uma vez. Se você perdeu o link, revogue o convite anterior e gere outro.</p><div class="os-form-actions">'+button('Fechar','close-dialog','os-outline')+button('Gerar outro convite','new-invitation','','plus')+'</div>'),{link});}
  function showTeamMember(member){if(!state.data.team?.can_manage||member.role==='owner')return;showDialog('team-member','Editar acesso',dialogForm('team-member','<div class="os-person"><span class="os-avatar">'+esc(initials(member.name||member.email))+'</span><div><strong>'+esc(member.name||member.email)+'</strong><small>'+esc(member.email)+'</small></div></div>'+selectField('Perfil de acesso','role',[['editor','Editor'],['viewer','Leitor']],member.role)+checkField('Acesso ativo','active',member.active!==false),'Salvar acesso'),{record:member});}
  const paymentLabels={pix:'Pix',cash:'Dinheiro',credit_card:'Cartão de crédito',debit_card:'Cartão de débito',bank_transfer:'Transferência',other:'Outro'};
  function receiptInfo(entry){
    if(entry.status==='paid')return entry.receipt_source==='automatic'?'Baixado automaticamente':entry.receipt_source==='manual'?'Confirmado pela equipe':'Recebimento registrado';
    if(entry.keep_pending)return 'Manter pendente · confirmação manual';
    return entry.auto_receipt_active?'Baixa automática em '+appointmentMoment(entry.auto_receipt_due_at):'Aguardando confirmação manual';
  }
  function receiptSettingsForm(data){
    if(!data)return loading('Carregando recebimentos…');
    const can=data.can_save===true;
    return '<section class="os-card"><div class="os-card-header"><div><h3>Recebimentos de atendimentos</h3><p>Escolha como os valores pendentes serão confirmados.</p></div></div><form class="os-form" data-os-form="receipt-settings" data-version="'+number(data.version)+'"><fieldset class="os-form" '+(can?'':'disabled')+'>'+selectField('Confirmação do recebimento','receipt_mode',[['manual','Somente confirmação manual'],['after_24h','Automática após 24 horas']],data.mode||'manual')+'<p class="os-help">No modo manual, o valor continua pendente até a equipe registrar o recebimento. No automático, a baixa acontece após 24 horas corridas do término previsto, considerando a duração registrada.</p><p class="os-help">A baixa automática é uma regra interna e compõe os recebimentos registrados. Ela não verifica Pix ou cartão. A origem fica identificada no lançamento.</p><p class="os-help">A regra vale para novos recebimentos. Pendências antigas continuam manuais. Desativar ou reativar a regra não dá baixa no histórico. Em cada atendimento, você pode escolher Manter pendente.</p></fieldset><div class="os-form-message" role="alert"></div><div class="os-form-actions">'+(can?'<button type="submit" class="os-button">Salvar recebimentos</button>':'<p class="os-help">Apenas o proprietário pode alterar esta configuração.</p>')+'</div></form></section>';
  }
  async function showServiceReceipt(id,{appointmentId=null}={}){
    if(state.busy||!permitted('finance.basic'))return;
    const c=context();showDialog('service-receipt','Recebimento do atendimento','<div id="osDialogBody">'+loading('Carregando recebimento…')+'</div>',{receiptId:id,returnAppointment:appointmentId});const d=state.dialog;
    try{const entry=await request(mgmt('/finance/receipts/'+encodeURIComponent(id)));if(!current(c)||state.dialog!==d)return;d.record=entry;
      const pending=entry.status==='pending',can=writable(),now=new Date();
      const summary='<div class="os-summary">'+[['Valor',money(entry.amount_cents)],['Situação',statusLabels[entry.status]||entry.status],['Confirmação',receiptInfo(entry)],['Data do recebimento',entry.received_at?appointmentMoment(entry.received_at):'Ainda não registrado']].map(([label,value])=>'<div class="os-summary-row"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>').join('')+'</div>';
      const events=rows(entry.receipt_history),history=events.length?'<details class="os-compact-disclosure os-section-gap">'+compactDisclosureSummary('Histórico de recebimento')+'<ol class="os-receipt-history">'+events.map(event=>'<li><strong>'+esc({confirm:'Recebimento confirmado',hold:'Mantido pendente',resume:'Regra automática retomada',reopen:'Recebimento reaberto',edit:'Lançamento corrigido'}[event.action]||'Atualização')+'</strong><small>'+esc(appointmentMoment(event.occurred_at))+' · '+esc(event.source==='automatic'?'Sistema':event.actor_name||{owner:'Proprietário',editor:'Equipe',support:'Suporte',admin:'Administração'}[event.actor_role]||'Equipe')+'</small></li>').join('')+'</ol><p class="os-help">Últimos 25 registros. As correções preservam os valores e a origem anteriores.</p></details>':'';
      const controls=can&&pending?selectField('Forma de pagamento','receipt_method',Object.entries(paymentLabels),entry.payment_method||'other')+'<div class="os-form-grid">'+field('Data do recebimento','receipt_day','date',dateKey(now),'required')+field('Horário do recebimento','receipt_time','time',timeLabel(now),'required')+'</div><p class="os-help">Confirme o valor recebido antes de registrar. Esta ação atualiza o lançamento existente.</p>':'';
      const extra=can?pending?button('Manter pendente','receipt-hold','os-outline','',entry.keep_pending?'disabled':'')+(entry.keep_pending&&entry.receipt_policy_mode==='after_24h'&&entry.service_receivable?button('Retomar regra automática','receipt-resume','os-outline'):''):entry.status==='paid'?button('Corrigir recebimento','receipt-reopen','os-outline'):'':'';
      $('osDialogBody').innerHTML=pending&&can?dialogForm('service-receipt',summary+controls+'<input type="hidden" name="receipt_action" value="confirm">'+history,'Registrar recebimento',extra):summary+history+'<div class="os-form-actions">'+extra+button('Fechar','close-dialog','os-outline')+'</div>';
      window.OrionFields?.refresh($('osDialogBody'));
    }catch(error){if(current(c)&&state.dialog===d){$('osDialogBody').innerHTML='<p class="os-help" role="alert">'+esc(error.message||'Não foi possível consultar o recebimento.')+'</p>'+button('Tentar novamente','receipt-retry','os-outline');}}
  }
  function showReceiptDecision(action){
    const d=state.dialog,entry=d?.record;if(!entry)return;
    const message={hold:'Este valor continuará pendente até a equipe confirmar o recebimento, mesmo após 24 horas.',resume:'A regra da empresa voltará a valer. Se as 24 horas já passaram, a baixa poderá ocorrer na próxima verificação.',reopen:'O valor voltará a pendente e sairá dos recebimentos pagos. A baixa automática ficará suspensa neste atendimento. O histórico será preservado.'}[action];
    showDialog('service-receipt','Conferir alteração',dialogForm('service-receipt','<div class="os-summary"><strong>'+money(entry.amount_cents)+'</strong><p>'+esc(message)+'</p></div><input type="hidden" name="receipt_action" value="'+action+'">',action==='hold'?'Manter pendente':action==='resume'?'Retomar regra automática':'Voltar a pendente',button('Voltar','receipt-retry','os-outline')),{record:entry,receiptId:entry.id,returnAppointment:d.returnAppointment});
  }
  async function loadAppointmentReceipts(d){
    if(number(d.record.total_cents)===0){if($('osAppointmentReceipts'))$('osAppointmentReceipts').innerHTML='<p class="os-help">Atendimento sem cobrança.</p>';return;}
    const c=context();try{const result=await request(mgmt('/finance/receipts/appointment/'+encodeURIComponent(d.record.id)));if(!current(c)||state.dialog!==d)return;
      const host=$('osAppointmentReceipts');if(!host)return;
      host.innerHTML='<div class="os-appointment-section-title"><h3>Recebimento</h3></div>'+(rows(result).length?rows(result).map(entry=>'<div class="os-summary-row"><span>'+money(entry.amount_cents)+'<small>'+esc(receiptInfo(entry))+'</small></span>'+button(result.can_write&&entry.status==='pending'?'Registrar recebimento':'Ver recebimento','appointment-receipt','os-outline os-small','','data-receipt-id="'+esc(entry.id)+'"')+'</div>').join(''):'<p class="os-help">Não há recebimento vinculado a este atendimento. Consulte os lançamentos do Financeiro.</p>');
    }catch(error){if(current(c)&&state.dialog===d&&$('osAppointmentReceipts'))$('osAppointmentReceipts').innerHTML='<p class="os-help" role="alert">'+esc(error.message||'Não foi possível consultar o recebimento.')+'</p>'+button('Tentar novamente','appointment-receipts-retry','os-outline os-small');}
  }
  function metric(label,value,symbol,note='',cls=''){return '<div class="os-card os-metric"><div class="os-metric-head"><span>'+esc(label)+'</span>'+icon(symbol)+'</div><strong class="'+cls+'">'+esc(value)+'</strong>'+(note?'<small>'+esc(note)+'</small>':'')+'</div>';}
  function financeEntryTitle(entry){
    const description=String(entry.description||'');
    if(!/^Atendimento\s+AG-[A-Z0-9-]+$/i.test(description.trim()))return description;
    if(entry.customer_deleted)return 'Atendimento · Cliente excluído';
    const name=customerName(entry.customer_display_name)||customerName(entry.customer_name);
    return name?'Atendimento '+name:'Atendimento';
  }
  function financeMoment(value,timeZone=zone()){
    if(!value||!Number.isFinite(Date.parse(value)))return null;
    try{return {date:dateLabel(value,{timeZone,day:'2-digit',month:'2-digit',year:'numeric'}),
      time:dateLabel(value,{timeZone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'})};}catch{return null;}
  }
  function financeAppointmentSummary(entry){
    const a=entry.appointment;if(!a&&!entry.appointment_id)return '';
    const client=entry.customer_deleted?'Cliente excluído':String(entry.customer_display_name||entry.customer_name||'Não informado').replace(/^\+55(\d{2})(\d{4,5})(\d{4})$/,'($1) $2-$3'),
      services=rows(a?.services).filter(item=>typeof item.name==='string'&&item.name.trim()).map(item=>item.name).join(' + '),
      start=financeMoment(a?.start_at,a?.timezone||zone()),end=financeMoment(a?.end_at,a?.timezone||zone()),
      hours=start?start.time+(end?' – '+(end.date!==start.date?end.date+' às ':'')+end.time:''):'';
    return '<section class="os-summary" aria-label="Informações do atendimento">'+
      [['Cliente',client],['Serviços',services],['Profissional',entry.professional_name],['Data do atendimento',start?.date],['Horário',hours],...(a?.protocol?[['Referência',a.protocol]]:[])].map(([label,value])=>
        '<div class="os-summary-row"><span>'+esc(label)+'</span><strong>'+esc(value||'Não informado')+'</strong></div>').join('')+'</section>';
  }
  function financeOccurredAt(record,day){
    if(record?.service_receivable&&record.received_at&&dateKey(new Date(record.received_at))===day)return record.received_at;
    // Editing payment or status must preserve the recorded time when the date is unchanged.
    return record?.occurred_at&&Number.isFinite(Date.parse(record.occurred_at))&&dateKey(new Date(record.occurred_at))===day?
      record.occurred_at:localISO(day,'12:00');
  }
  function financeTable(data,{history=false,entries=rows(data)}={}){
    // Semantic table on desktop; reflow the same rows as cards on mobile.
    let html='<div class="os-table-scroll os-finance-table-scroll"><table class="os-table os-finance-data-table os-finance-ledger-table"><thead><tr><th>Descrição</th><th>Data</th><th>Categoria</th><th>Valor</th><th>Status</th><th aria-label="Ações"></th></tr></thead><tbody>'+
      entries.map(e=>{
        const id=esc(e.id),description=esc(financeEntryTitle(e)),isExpense=e.kind==='expense';
        const fleet=e.fleet_vehicle_id&&window.OrionFleetExpenses;
        return '<tr class="os-finance-entry"><td data-label="Descrição" class="os-finance-primary"><strong>'+description+'</strong><small>'+esc(paymentLabels[e.payment_method]||'')+'</small>'+(fleet?'<small>'+esc(e.fleet_plate+' · '+e.fleet_vehicle_name)+'</small>':'')+(e.kind==='income'&&e.appointment_id?'<small class="os-receipt-note">'+esc(receiptInfo(e))+'</small>':'')+'</td>'+
          '<td data-label="Data" class="os-finance-date">'+fmtDate(dateKey(new Date(e.received_at||e.occurred_at)))+(history?'<small>Versão '+number(e.version)+'</small>':'')+'</td>'+
          '<td data-label="Categoria" class="os-finance-category">'+esc(e.category||'Geral')+'</td>'+
          '<td data-label="Valor" class="os-finance-value '+(isExpense?'os-negative':'os-positive')+'">'+(isExpense?'− ':'+ ')+money(e.amount_cents)+'</td>'+
          '<td data-label="Status" class="os-finance-status">'+(fleet&&e.status==='pending'?'<span class="os-badge os-warning">'+esc(fleet.situationLabels[fleet.situation(e)])+'</span>':badge(e.status))+'</td>'+
          '<td data-label="Ações" class="os-finance-actions-cell"><div class="os-receipt-actions">'+(e.kind==='income'&&e.appointment_id&&e.status!=='cancelled'?'<button type="button" class="os-button os-outline os-small" data-os-receipt="'+id+'">'+(e.status==='pending'&&writable()?'Receber':'Ver')+'</button>':'')+(fleet&&routePermitted(deliveryFleetRoute)?button('Anexos','finance-fleet-documents','os-outline os-small','fileCheck','data-entry="'+id+'"'):'')+'<button type="button" class="os-icon-button" data-os-finance="'+id+'"  aria-label="Ver lançamento '+description+'">'+icon(writable()?'edit':'chevron')+'</button></div></td></tr>';
      }).join('')+'</tbody></table></div>';
    if(number(data.total)>100){const offset=state.filters.financeOffset||0;html+='<div class="os-pagination os-finance-pagination"><span>'+String(offset+1)+'–'+(offset+entries.length)+' de '+number(data.total)+'</span><div class="os-actions">'+button('Anterior','finance-page-prev','os-outline os-small','left',offset?'':'disabled')+button('Próxima','finance-page-next','os-outline os-small','chevron',offset+entries.length<number(data.total)?'':'disabled')+'</div></div>';}
    return html;
  }
  function categoryTotals(items,kind){if(!items?.length)return '<p class="os-finance-empty">Sem '+(kind==='expense'?'despesas':'receitas')+'.</p>';const maximum=Math.max(...items.map(x=>number(x.amount_cents)),1);return '<div class="os-category-list">'+items.slice(0,6).map(x=>'<div><div class="os-summary-row"><span>'+esc(x.category||'Geral')+'</span><strong>'+money(x.amount_cents)+'</strong></div><div class="os-progress"><span style="width:'+number(x.amount_cents)/maximum*100+'%;background:var(--os-'+(kind==='expense'?'danger':'success')+')"></span></div></div>').join('')+'</div>';}
  function seriesChart(series,keys=[['income_cents','Receitas','success'],['expense_cents','Despesas','danger']],tick=date=>String(date||'').slice(8,10)){
    if(!series.length)return '<div class="os-chart-empty" aria-label="Sem movimentações no período"></div>';
    const max=Math.max(1,...series.flatMap(row=>keys.map(([key])=>number(row[key]))));
    return '<div class="os-chart-legend">'+keys.map(([,label,color])=>'<span><i style="background:var(--os-'+color+')"></i>'+esc(label)+'</span>').join('')+'</div><div class="os-series-scroll"><div class="os-series-chart" style="--os-series-count:'+series.length+'">'+series.map(row=>'<div class="os-series-column">'+keys.map(([key,label,color])=>'<div class="os-series-bar" title="'+esc(fmtDate(row.date)+' · '+label+': '+money(row[key]))+'" aria-label="'+esc(fmtDate(row.date)+' · '+label+': '+money(row[key]))+'" style="height:'+Math.max(0,number(row[key])/max*100)+'%;background:var(--os-'+color+')"></div>').join('')+'<span>'+esc(tick(row.date))+'</span></div>').join('')+'</div></div>';
  }
  function renderFinance(data){
    const aggregate=state.data.financeSummary||{},s=aggregate.summary||aggregate,list=rows(data),tab=state.filters.financeTab,income=number(s.income_cents),balance=number(s.balance_cents),dre=state.data.dre?.summary||{},count=number(s.count);
    const ticket=s.average_ticket_cents;
    let html=deliveryPreview()?'<div class="os-delivery-dashboard" data-finance-workspace>'+deliveryFinancePeriod()+deliveryFinanceMetrics(s)+financeTabs():'<div class="os-finance-metrics">'+metric('Receitas',money(income),'arrowUp','','os-positive')+metric('Despesas',money(s.expense_cents),'arrowDown','','os-negative')+metric('Saldo/Lucro',money(balance),'wallet','',balance<0?'os-negative':'os-positive')+metric('Margem',(income?balance/income*100:0).toFixed(1)+'%','chart')+metric('Ticket médio',ticket!=null?money(ticket):'—','credit')+metric('Lançamentos',count,'list')+'</div>'+financeTabs();
    if(tab==='entries'&&deliveryPreview())html+=deliveryFinanceLedger(data,aggregate);
    else if(tab==='entries'){
      html+='<div class="os-actions os-receipt-toolbar">'+button('A receber · '+number(state.data.receiptSummary?.count),'finance-receivables','os-outline os-small','','aria-pressed="'+!!state.filters.financeReceivables+'"')+button('Configurar recebimentos','receipt-settings','os-ghost os-small','settings')+'</div>'+(state.filters.financeReceivables?'<p class="os-help os-receipt-scope">Pendências de atendimentos de todos os meses. O resumo acima continua mostrando o mês selecionado.</p>':'');
      html+='<div class="os-finance-layout"><section class="os-card os-finance-transactions"><div class="os-card-header"><h2>Lançamentos</h2><button class="os-icon-button" type="button" data-os-action="finance-filters" aria-label="Filtrar lançamentos" aria-expanded="'+(state.filters.financeFiltersOpen?'true':'false')+'" aria-controls="osFinanceFilters" title="Filtros">'+icon('settings')+'</button></div><div id="osFinanceFilters" class="os-filter-row os-finance-filters'+(state.filters.financeFiltersOpen?'':' hidden')+'"><select id="osFinanceKind" aria-label="Tipo"><option value="">Todos os tipos</option><option value="income"'+(state.filters.financeKind==='income'?' selected':'')+'>Receitas</option><option value="expense"'+(state.filters.financeKind==='expense'?' selected':'')+'>Despesas</option></select><select id="osFinanceStatus" aria-label="Situação"><option value="">Todos os status</option>'+['paid','pending','cancelled'].map(v=>'<option value="'+v+'"'+(state.filters.financeStatus===v?' selected':'')+'>'+statusLabels[v]+'</option>').join('')+'</select>'+button('Limpar','finance-clear-filters','os-outline os-small','refresh')+'</div>'+(list.length?financeTable(data):'<p class="os-finance-empty">Nenhum lançamento neste mês.</p>')+'</section><section class="os-card"><h2>Fluxo de caixa diário</h2>'+seriesChart(rows(aggregate.daily||s.daily))+'</section><section class="os-card"><h2>Top despesas por categoria</h2>'+categoryTotals(rows(s.by_category).filter(x=>number(x.expense_cents)>0).map(x=>({category:x.category,amount_cents:x.expense_cents})),'expense')+'</section><section class="os-card"><h2>Top receitas por categoria</h2>'+categoryTotals(rows(s.by_category).filter(x=>number(x.income_cents)>0).map(x=>({category:x.category,amount_cents:x.income_cents})),'income')+'</section></div>';
    }else if(tab==='dre'){
      const statement=[['Receita de serviços',dre.service_revenue_cents],['Outras receitas',dre.other_income_cents],['Receita bruta',dre.gross_revenue_cents],['(−) Comissões',-number(dre.commissions_cents)],['(−) Despesas operacionais',-number(dre.operating_expenses_cents)],['Resultado líquido',dre.net_result_cents]];
      html+='<div class="os-metrics os-dre-metrics">'+metric('Receita bruta',money(dre.gross_revenue_cents),'arrowUp','','os-positive')+metric('Comissões',money(dre.commissions_cents),'users')+metric('Despesas operacionais',money(dre.operating_expenses_cents),'arrowDown','','os-negative')+metric('Resultado líquido',money(dre.net_result_cents),'wallet')+'</div><section class="os-card os-dre-report"><div class="os-card-header"><div><h2>Demonstrativo de resultado</h2><p>'+fmtDate(state.filters.periodStart)+' a '+fmtDate(state.filters.periodEnd)+'</p></div>'+button('Imprimir / PDF','print-finance','os-outline os-small','download')+'</div><div class="os-dre-lines">'+statement.map(([label,value],i)=>'<div class="os-summary-row '+([2,5].includes(i)?'os-total':'')+'"><span>'+label+'</span><strong class="'+(number(value)<0?'os-negative':'')+'">'+money(value)+'</strong></div>').join('')+'</div><p class="os-help" style="margin-top:20px">Receitas de atendimentos concluídos e receitas extras recebidas, com desconto das comissões geradas e despesas operacionais pagas. Vales e pagamentos de comissão são registrados no caixa, sem descontar novamente a mesma comissão neste resultado.</p>'+(number(dre.legacy_rate_estimates)?'<p class="os-help" style="margin-top:8px">'+number(dre.legacy_rate_estimates)+' atendimento(s) anterior(es) ao controle de comissão usam a taxa atual do profissional como estimativa.</p>':'')+'</section>';
    }else if(tab==='commissions')html+=renderCommissionReport();
    else if(tab==='advances')html+=renderAdvances();
    else html+='<section class="os-card"><div class="os-card-header"><div><h2>Histórico de lançamentos</h2><p>Registros do período, incluindo lançamentos cancelados.</p></div></div>'+(list.length?financeTable(data,{history:true}):'<p class="os-finance-empty">Nenhum lançamento neste período.</p>')+'</section>';
    if(deliveryPreview())html+='</div>';
    bodyHTML(html);
    if(deliveryPreview())bindDeliveryFinanceChart($('osFinanceCashChart'),aggregate);
    // Keep the selected report visible after rebuilding the horizontal tab strip.
    const tabs=$('osPageBody')?.querySelector('.os-finance-tabs'),selected=tabs?.querySelector('[aria-selected="true"]');
    if(tabs&&selected){
      const viewport=tabs.getBoundingClientRect(),active=selected.getBoundingClientRect();
      if(active.left<viewport.left)tabs.scrollLeft-=viewport.left-active.left;
      else if(active.right>viewport.right)tabs.scrollLeft+=active.right-viewport.right;
    }
  }
  function renderCommissionReport(){const list=rows(state.data.commissions),can=writable();return '<section class="os-card"><div class="os-card-header"><div><h2>Comissões por profissional</h2><p>Comissões geradas por atendimentos concluídos no período.</p></div></div>'+(list.length?'<div class="os-table-scroll os-finance-table-scroll"><table class="os-table os-finance-data-table os-finance-detail-table os-finance-commissions-table"><thead><tr><th>Profissional</th><th>Atendimentos</th><th>Valor vendido</th><th>Comissão</th><th>Vales no período</th><th>Saldo a pagar</th><th></th></tr></thead><tbody>'+list.map(p=>'<tr><td data-label="Profissional" class="os-finance-primary"><strong>'+esc(p.name)+'</strong><br><small>'+(p.commission_mode==='per_service'?'Por serviço · % ou R$':'Base '+number(p.commission_percent).toLocaleString('pt-BR')+'%')+'</small></td><td data-label="Atendimentos">'+number(p.completed)+'</td><td data-label="Valor vendido">'+money(p.revenue_cents)+'</td><td data-label="Comissão">'+money(p.earned_cents)+'</td><td data-label="Vales no período">'+money(p.advances_cents)+'</td><td data-label="Saldo a pagar">'+money(p.payable_cents)+'</td><td data-label="Ações" class="os-finance-actions-cell">'+button('Conferir quitação','settlement-preview','os-outline os-small','wallet','data-professional="'+esc(p.id)+'" '+(can?'':'disabled'))+'</td></tr>').join('')+'</tbody></table></div>':'<p class="os-finance-empty">Cadastre profissionais para acompanhar as comissões.</p>')+'<p class="os-help" style="margin-top:20px">O saldo a pagar considera todas as comissões registradas, menos os vales e pagamentos já lançados. Valores anteriores ao controle de comissão usam a taxa atual como estimativa.</p></section>';}
  const settlementLabels={open:'Em aberto',partial:'Parcial',settled:'Quitado'};
  function advanceTable(data){const list=rows(data),can=writable();return list.length?'<div class="os-table-scroll os-finance-table-scroll"><table class="os-table os-finance-data-table os-finance-detail-table os-finance-advances-table"><thead><tr><th>Profissional / descrição</th><th>Data</th><th>Valor do vale</th><th>Compensado</th><th>Em aberto</th><th>Situação</th><th></th></tr></thead><tbody>'+list.map(entry=>'<tr><td data-label="Profissional / descrição" class="os-finance-primary"><strong>'+esc(entry.professional_name||(state.data.professionals||[]).find(p=>p.id===entry.professional_id)?.name||'Profissional')+'</strong><br><small>'+esc(entry.description)+'</small></td><td data-label="Data">'+fmtDate(dateKey(new Date(entry.occurred_at)))+'</td><td data-label="Valor do vale">'+money(entry.amount_cents)+'</td><td data-label="Compensado">'+money(entry.allocated_cents)+'</td><td data-label="Em aberto">'+money(entry.pending_cents)+'</td><td data-label="Situação">'+badge(entry.settlement_status==='settled'?'completed':'pending',settlementLabels[entry.settlement_status]||entry.settlement_status)+'</td><td data-label="Ações" class="os-finance-actions-cell"><button type="button" class="os-icon-button" data-os-finance="'+esc(entry.id)+'" aria-label="Ver vale de '+esc(entry.professional_name||'profissional')+'">'+icon(can&&!number(entry.allocated_cents)?'edit':'chevron')+'</button></td></tr>').join('')+'</tbody></table></div>':'<p class="os-finance-empty">Nenhum vale neste período e situação.</p>';}
  function settlementHistory(){const data=state.data.settlements||{},items=rows(data),offset=state.filters.settlementOffset||0;return '<section class="os-card os-section-gap"><div class="os-card-header"><div><h2>Histórico de quitações</h2><p>Registros do saldo acumulado, em todos os períodos.</p></div></div>'+(items.length?'<div class="os-table-scroll os-finance-table-scroll"><table class="os-table os-finance-data-table os-finance-detail-table os-finance-settlements-table"><thead><tr><th>Profissional</th><th>Registrada em</th><th>Vales compensados</th><th>Pagamento</th><th></th></tr></thead><tbody>'+items.map(item=>'<tr><td data-label="Profissional" class="os-finance-primary"><strong>'+esc(item.professional_name)+'</strong></td><td data-label="Registrada em">'+fmtDate(dateKey(new Date(item.settled_at)))+'<br><small>'+timeLabel(item.settled_at)+'</small></td><td data-label="Vales compensados">'+money(item.allocated_cents)+'</td><td data-label="Pagamento">'+money(item.payment_cents)+'</td><td data-label="Ações" class="os-finance-actions-cell"><button type="button" class="os-button os-ghost os-small" data-os-settlement="'+esc(item.id)+'">Ver registro '+icon('chevron')+'</button></td></tr>').join('')+'</tbody></table></div>':'<p class="os-finance-empty">Nenhuma quitação registrada ainda.</p>')+(number(data.total)>50?'<div class="os-pagination"><span>'+String(offset+1)+'–'+(offset+items.length)+' de '+number(data.total)+'</span><div class="os-actions">'+button('Anterior','settlement-prev','os-outline os-small','left',offset?'':'disabled')+button('Próxima','settlement-next','os-outline os-small','chevron',offset+items.length<number(data.total)?'':'disabled')+'</div></div>':'')+'</section>';}
  function renderAdvances(){
    const report=rows(state.data.commissions),sum=key=>report.reduce((n,p)=>n+number(p[key]),0),advances=state.data.financeAdvances||{},payments=state.data.financePayments||{},offset=state.filters.advanceOffset||0,paymentOffset=state.filters.paymentOffset||0;
    return '<div class="os-card-header"><div><h2>Vales & Pagamentos</h2><p>Acompanhe os adiantamentos, as compensações e os pagamentos da equipe.</p></div>'+button('Novo vale','new-advance','','plus',writable()?'':'disabled')+'</div><div class="os-metrics os-advance-metrics">'+metric('Comissão do período',money(sum('earned_cents')),'users')+metric('Vales no período',money(sum('advances_cents')),'wallet')+metric('Saldo acumulado a pagar',money(sum('payable_cents')),'credit')+'</div>'+renderCommissionReport()+'<section class="os-card os-section-gap"><div class="os-card-header"><h2>Vales</h2><select id="osAdvanceStatus" aria-label="Situação dos vales">'+[['all','Todos'],['open','Em aberto'],['partial','Parciais'],['settled','Quitados']].map(([value,label])=>'<option value="'+value+'"'+((state.filters.advanceStatus||'all')===value?' selected':'')+'>'+label+'</option>').join('')+'</select></div>'+advanceTable(advances)+(number(advances.total)>100?'<div class="os-pagination"><span>'+String(offset+1)+'–'+(offset+rows(advances).length)+' de '+number(advances.total)+'</span><div class="os-actions">'+button('Anterior','staff-finance-prev','os-outline os-small','left','data-entry-type="advance" '+(offset?'':'disabled'))+button('Próxima','staff-finance-next','os-outline os-small','chevron','data-entry-type="advance" '+(offset+rows(advances).length<number(advances.total)?'':'disabled'))+'</div></div>':'')+'<p class="os-help os-section-gap">Um vale pago representa dinheiro adiantado. A situação de quitação mostra quanto já foi compensado em uma quitação de comissões.</p></section><section class="os-card os-section-gap"><div class="os-card-header"><h2>Pagamentos registrados</h2>'+button('Registrar pagamento avulso','new-commission-payment','os-outline os-small','plus',writable()?'':'disabled')+'</div>'+(rows(payments).length?financeTable({...payments,total:rows(payments).length},{history:true}):'<p class="os-finance-empty">Nenhum pagamento registrado neste período.</p>')+(number(payments.total)>100?'<div class="os-pagination"><span>'+String(paymentOffset+1)+'–'+(paymentOffset+rows(payments).length)+' de '+number(payments.total)+'</span><div class="os-actions">'+button('Anterior','staff-finance-prev','os-outline os-small','left','data-entry-type="commission_payment" '+(paymentOffset?'':'disabled'))+button('Próxima','staff-finance-next','os-outline os-small','chevron','data-entry-type="commission_payment" '+(paymentOffset+rows(payments).length<number(payments.total)?'':'disabled'))+'</div></div>':'')+'</section>'+settlementHistory();
  }
  async function showSettlement(professionalId){
    if(!writable())return;const c=context();showDialog('settlement','Conferir quitação',loading('Consultando o saldo acumulado…'),{professionalId});const d=state.dialog;
    try{const preview=await request(mgmt('/finance/settlements/preview?'+query({professional_id:professionalId})));if(!stillAccount(c)||state.dialog!==d)return;d.preview=preview;const summary=preview.summary||{},available=number(summary.advance_allocation_cents)+number(summary.payable_cents)>0,items=rows(preview.advances).filter(item=>number(item.pending_cents)>0),content='<p class="os-help">Profissional: <strong>'+esc(preview.professional?.name)+'</strong>. Valores acumulados de todos os atendimentos concluídos registrados.</p><div class="os-summary">'+[['Comissões acumuladas',summary.earned_cents],['Pagamentos já registrados',summary.payments_cents],['Vales já compensados',summary.allocated_advances_cents],['Vales em aberto',summary.pending_advances_cents],['Vales a compensar agora',summary.advance_allocation_cents],['Pagamento a registrar',summary.payable_cents]].map(([label,value],index)=>'<div class="os-summary-row '+(index===5?'os-total':'')+'"><span>'+label+'</span><strong>'+money(value)+'</strong></div>').join('')+'</div>'+(items.length?'<details class="os-more-fields"><summary>'+icon('wallet')+'<span class="os-disclosure-label">Conferir vales desta quitação</span></summary><div class="os-disclosure-body"><div class="os-section-gap">'+items.map(item=>'<div class="os-summary-row"><span>'+esc(item.description)+'<small>Em aberto: '+money(item.pending_cents)+'</small></span><strong>'+money(item.allocation_cents)+'</strong></div>').join('')+'</div><p class="os-help os-section-gap">Os vales mais antigos são compensados primeiro. Um vale pode ficar parcialmente em aberto.</p></div></details>':'')+(available?selectField('Forma do pagamento registrado','payment_method',Object.entries(paymentLabels),'pix')+field('Data do pagamento','day','date',dateKey(),'required')+textField('Observações (opcional)','notes','','maxlength="5000"'):'<p class="os-help">Não há comissão disponível para pagar ou compensar em vales.</p>')+(number(summary.legacy_rate_estimates)?'<p class="os-help">'+number(summary.legacy_rate_estimates)+' atendimento(s) anterior(es) ao registro de comissão usam a taxa atual do profissional como estimativa.</p>':'')+'<div class="os-notice">'+icon('info')+'<p>Esta ação registra a quitação no financeiro do Orion. Ela não efetua transferência de dinheiro.</p></div>';
      $('osDialog').innerHTML='<button class="os-icon-button os-close" type="button" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button><h2 id="osDialogTitle">Conferir quitação</h2>'+dialogForm('settlement',content,'Registrar quitação do saldo acumulado',button('Atualizar prévia','refresh-settlement','os-ghost os-small','refresh'));
      if(!available)$('osDialog').querySelector('button[type=submit]').disabled=true;
    }catch(error){if(stillAccount(c)&&state.dialog===d)dialogError(error);}
  }
  async function showSettlementDetail(id){const c=context();showDialog('settlement-detail','Registro de quitação',loading('Carregando registro…'));const d=state.dialog;try{const item=await request(mgmt('/finance/settlements/'+encodeURIComponent(id)));if(!stillAccount(c)||state.dialog!==d)return;const content='<div class="os-summary">'+[['Profissional',item.professional_name],['Registrada em',fmtDate(dateKey(new Date(item.settled_at)))+' às '+timeLabel(item.settled_at)],['Comissões acumuladas',money(item.earned_cents)],['Vales compensados nesta quitação',money(item.allocated_cents)],['Pagamento registrado',money(item.payment_cents)],['Identificação',item.id]].map(([label,value])=>'<div class="os-summary-row"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>').join('')+'</div>'+(rows(item.allocations).length?'<h3 class="os-section-gap">Vales compensados</h3>'+rows(item.allocations).map(row=>'<div class="os-summary-row"><span>'+esc(row.description)+'</span><strong>'+money(row.amount_cents)+'</strong></div>').join(''):'')+(item.notes?'<p class="os-help os-section-gap">'+esc(item.notes)+'</p>':'')+'<p class="os-help os-section-gap">O registro e os lançamentos vinculados preservam o histórico da quitação.</p><div class="os-form-actions">'+button('Fechar','close-dialog','os-outline')+'</div>';$('osDialog').innerHTML='<button class="os-icon-button os-close" type="button" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button><h2 id="osDialogTitle">Registro de quitação</h2>'+content;}catch(error){if(stillAccount(c)&&state.dialog===d)dialogError(error);}}
  function showLockedFinance(entry){showDialog('finance-readonly','Lançamento vinculado a uma quitação','<div class="os-summary">'+[['Descrição',entry.description],['Valor',money(entry.amount_cents)],['Data',fmtDate(dateKey(new Date(entry.occurred_at)))],['Forma de pagamento',paymentLabels[entry.payment_method]||entry.payment_method],['Status',statusLabels[entry.status]||entry.status]].map(([label,value])=>'<div class="os-summary-row"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>').join('')+'</div><p class="os-help os-section-gap">Este lançamento participa de uma quitação. O histórico é preservado e não pode ser editado pelo cadastro comum.</p><div class="os-form-actions">'+button('Fechar','close-dialog','os-outline')+'</div>');}
  const essentialPerformance=()=>state.entitlements?.code==='essencial'&&!platformWorkspace();
  const performancePeople=data=>rows(data).filter(p=>!state.filters.performanceProfessional||p.id===state.filters.performanceProfessional);
  const performanceValue=value=>Number.isFinite(Number(value))?Math.max(0,Number(value)):0;
  function performanceSeries(group=state.filters.performanceGroup){
    const f=state.filters,start=f.periodStart,end=f.periodEnd,valid=day=>/^\d{4}-\d{2}-\d{2}$/.test(day)&&!Number.isNaN(dayDate(day).getTime())&&dayDate(day).toISOString().slice(0,10)===day;
    if(!valid(start)||!valid(end)||start>end)return [];
    const days=new Map();
    for(let day=start,i=0;day<=end&&i<366;day=shiftDay(day,1),i++)days.set(day,{date:day,end_date:day,completed:0,revenue_cents:0,commission_cents:0});
    for(const row of rows(state.data.performanceDaily)){
      const day=String(row.date||'').slice(0,10),entry=days.get(day);
      if(!entry||(f.performanceProfessional&&row.professional_id!==f.performanceProfessional))continue;
      for(const key of ['completed','revenue_cents','commission_cents'])entry[key]+=performanceValue(row[key]);
    }
    const grouped=new Map(),today=dateKey();
    for(const row of days.values()){
      const monday=shiftDay(row.date,-((dayDate(row.date).getUTCDay()+6)%7)),key=group==='week'?monday:row.date;
      if(!grouped.has(key))grouped.set(key,{date:row.date,end_date:row.date,calendar_start:key,completed:0,revenue_cents:0,commission_cents:0});
      const item=grouped.get(key);item.end_date=row.date;
      for(const key of ['completed','revenue_cents','commission_cents'])item[key]+=row[key];
    }
    return [...grouped.values()].map(row=>({...row,future:row.date>today&&!row.completed,
      partial:group==='week'&&(row.date!==row.calendar_start||row.end_date!==shiftDay(row.calendar_start,6)||row.date<=today&&row.end_date>today)}));
  }
  function performanceRangeLabel(row,short=false){
    const date=day=>new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC',day:'2-digit',month:short?'2-digit':'short'}).format(dayDate(day));
    return row.date===row.end_date?date(row.date):date(row.date)+' – '+date(row.end_date);
  }
  function performanceMetric(){
    const key=state.filters.performanceMetric;
    return key==='completed'?{key,label:'Atendimentos',format:v=>performanceValue(v).toLocaleString('pt-BR')}:
      key==='commission_cents'&&!essentialPerformance()?{key,label:'Comissão',format:money}:{key:'revenue_cents',label:'Faturamento',format:money};
  }
  function performanceSelected(series){
    let index=series.findIndex(row=>row.date===state.filters.performancePoint);
    if(index<0){index=series.findLastIndex(row=>row.completed>0);if(index<0)index=Math.max(0,series.findLastIndex(row=>!row.future));}
    return index;
  }
  function performancePointDetails(row){
    if(!row)return '';
    const metric=performanceMetric(),extra=metric.key==='completed'?['Faturamento',money(row.revenue_cents)]:['Concluídos',row.completed.toLocaleString('pt-BR')];
    return '<div class="os-performance-selected-heading"><span>'+esc(performanceRangeLabel(row))+(row.partial?'<small>Semana parcial</small>':'')+'</span>'+(row.future?'<small>Período futuro · ainda sem resultados</small>':'')+'</div><div class="os-performance-selected-values">'+[[metric.label,metric.format(row[metric.key])],extra].map(([label,value])=>'<div><span>'+label+'</span><strong>'+(row.future?'—':esc(value))+'</strong></div>').join('')+'</div>';
  }
  function selectPerformancePoint(index,focus=false){
    const series=performanceSeries(),row=series[index];if(!row)return;
    state.filters.performancePoint=row.date;
    for(const button of document.querySelectorAll('[data-os-performance-point]')){
      const selected=Number(button.dataset.osPerformancePoint)===index;button.setAttribute('aria-pressed',String(selected));button.tabIndex=selected?0:-1;
      if(selected&&focus){button.focus({preventScroll:true});button.scrollIntoView?.({block:'nearest',inline:'nearest'});}
    }
    const detail=$('osPerformanceSelection');if(detail)detail.innerHTML=performancePointDetails(row);
  }
  function performanceChart(series,details=''){
    const metric=performanceMetric(),weekly=state.filters.performanceGroup==='week',selected=performanceSelected(series),peak=Math.max(1,...series.map(r=>r[metric.key])),power=10**Math.floor(Math.log10(peak)),ceiling=Math.ceil(peak/power)*power,max=metric.key==='completed'?Math.max(4,Math.ceil(ceiling/4)*4):Math.max(4,ceiling);
    const axis=value=>metric.key==='completed'?Math.round(value).toLocaleString('pt-BR'):new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL',notation:value>=1000000?'compact':'standard',minimumFractionDigits:max<400?2:0,maximumFractionDigits:max<400?2:0}).format(value/100);
    const hasData=series.some(row=>row.completed>0);
    return '<section class="os-card os-finance-transactions os-performance-chart-card"><div class="os-card-header"><h2>Evolução do período</h2><div class="os-performance-chart-controls"><label class="os-performance-metric-label"><span class="os-sr-only">Indicador do gráfico</span><select id="osPerformanceMetric" aria-label="Indicador do gráfico">'+[['revenue_cents','Faturamento'],['completed','Atendimentos'],...(!essentialPerformance()?[['commission_cents','Comissão']]:[])].map(([key,label])=>'<option value="'+key+'"'+(metric.key===key?' selected':'')+'>'+label+'</option>').join('')+'</select></label><div class="os-pill-tabs" role="group" aria-label="Agrupamento do gráfico">'+[['day','Por dia'],['week','Por semana']].map(([value,label])=>'<button type="button" class="os-pill-tab" aria-pressed="'+(state.filters.performanceGroup===value)+'" data-os-performance-group="'+value+'">'+label+'</button>').join('')+'</div></div></div>'+
      (!hasData?'<p class="os-performance-no-results">Nenhum atendimento concluído neste período. Os dias sem resultado aparecem na linha de base.</p>':'')+
      '<p id="osPerformanceChartHelp" class="os-sr-only os-performance-chart-help">'+icon('info')+'Toque em uma coluna para ver os valores. No teclado, use as setas para navegar.</p><div class="os-performance-chart-frame"><div class="os-performance-y-axis" aria-hidden="true">'+[1,.75,.5,.25,0].map(r=>'<span>'+esc(axis(max*r))+'</span>').join('')+'</div><div class="os-performance-chart-scroll" tabindex="0" role="region" aria-label="Gráfico de '+metric.label+' no período" aria-describedby="osPerformanceChartHelp"><div class="os-performance-plot" style="--os-performance-count:'+series.length+';--os-performance-column:'+(weekly?'78px':'40px')+'">'+series.map((row,index)=>{
        const value=row[metric.key],label=performanceRangeLabel(row,true),aria=performanceRangeLabel(row)+(row.partial?' · Semana parcial':'')+' · '+(row.future?'Período futuro, ainda sem resultados':metric.label+': '+metric.format(value)+' · '+row.completed+' atendimentos concluídos');
        return '<button type="button" class="os-performance-column" data-os-performance-point="'+index+'" aria-label="'+esc(aria)+'" aria-pressed="'+(index===selected)+'" tabindex="'+(index===selected?'0':'-1')+'"'+(row.future?' data-future="true"':'')+'><span class="os-performance-bar" data-empty="'+(value===0)+'" style="height:'+(value/max*100).toFixed(4)+'%"></span><span class="os-performance-x-label">'+esc(label)+(row.partial?'<small>Parcial</small>':'')+'</span></button>';
      }).join('')+'</div></div></div><div id="osPerformanceSelection" class="os-performance-selection" aria-live="polite" aria-atomic="true">'+performancePointDetails(series[selected])+'</div>'+details+'</section>';
  }
  function performanceDetails(series,insights=''){
    const commission=!essentialPerformance(),total=key=>series.reduce((n,row)=>n+row[key],0);
    return '<details class="os-compact-disclosure os-performance-details">'+compactDisclosureSummary('Conferir evolução detalhada')+'<div class="os-table-scroll"><table class="os-table"><caption class="os-sr-only">Resultados do período selecionado</caption><thead><tr><th scope="col">'+(state.filters.performanceGroup==='week'?'Semana':'Dia')+'</th><th scope="col">Concluídos</th><th scope="col">Faturamento</th>'+(commission?'<th scope="col">Comissão</th>':'')+'</tr></thead><tbody>'+series.map(row=>'<tr><th scope="row">'+esc(performanceRangeLabel(row))+(row.partial?'<small class="os-performance-partial">Parcial</small>':'')+'</th><td>'+(row.future?'—':row.completed)+'</td><td>'+(row.future?'—':money(row.revenue_cents))+'</td>'+(commission?'<td>'+(row.future?'—':money(row.commission_cents))+'</td>':'')+'</tr>').join('')+'</tbody><tfoot><tr><th scope="row">Total do período</th><td>'+total('completed')+'</td><td>'+money(total('revenue_cents'))+'</td>'+(commission?'<td>'+money(total('commission_cents'))+'</td>':'')+'</tr></tfoot></table></div>'+insights+'</details>';
  }
  function performanceProfessionals(list){
    return '<section class="os-card os-performance-card os-professional-results"><div class="os-card-header"><div><h2>Resultados por profissional</h2><p>Selecione um profissional para conferir o histórico de atendimentos.</p></div></div>'+(list.length?'<div class="os-table-scroll"><table class="os-table os-performance-people-table"><thead><tr><th>Profissional</th><th>Concluídos</th><th>Cancelamentos</th><th>Faturamento</th><th>Ticket médio</th></tr></thead><tbody>'+list.map(p=>'<tr><td data-label="Profissional"><button type="button" class="os-professional-history-button os-performance-person-button" data-os-performance-history="'+esc(p.id)+'" aria-label="Ver histórico de '+esc(p.name)+'">'+icon('eye')+'<strong>'+esc(p.name)+'</strong>'+(!p.active?'<small>Inativo</small>':'')+'</button></td><td data-label="Concluídos">'+number(p.completed)+'</td><td data-label="Cancelamentos">'+number(p.cancelled)+'</td><td data-label="Faturamento">'+money(p.revenue_cents)+'</td><td data-label="Ticket médio">'+(number(p.completed)?money(Math.round(number(p.revenue_cents)/number(p.completed))):'—')+'</td></tr>').join('')+'</tbody></table></div>':'<p class="os-finance-empty">Nenhum profissional encontrado neste período.</p>')+'</section>';
  }
  function renderEssentialPerformance(data){renderPerformance(data,[],true);}
  function refreshPerformanceView(){
    renderPerformance(state.data.performance,state.data.goals||[],essentialPerformance());
  }
  function renderPerformance(data,goals=[],essential=essentialPerformance()){
    const selected=state.filters.performanceProfessional||'',people=rows(data);
    if(selected&&!people.some(p=>p.id===selected))state.filters.performanceProfessional='';
    const list=performancePeople(data),report=performancePeople(state.data.commissions),sum=(items,key)=>items.reduce((n,x)=>n+performanceValue(x[key]),0),revenue=sum(list,'revenue_cents'),completed=sum(list,'completed'),cancelled=sum(list,'cancelled'),noShow=sum(list,'no_show'),earned=sum(report,'earned_cents'),advances=sum(report,'advances_cents'),payable=sum(report,'payable_cents'),series=performanceSeries(),daily=performanceSeries('day'),observed=daily.filter(row=>row.date<=dateKey()),best=observed.filter(row=>row.completed>0).sort((a,b)=>b.revenue_cents-a.revenue_cents||a.date.localeCompare(b.date))[0];
    if(!['overview','professionals',...(!essential?['goals']:[])].includes(state.filters.performanceTab))state.filters.performanceTab='overview';
    const control=$('osPerformanceProfessional');if(control){control.innerHTML=performanceProfessionalOptions(people);control.value=state.filters.performanceProfessional||'';}
    let html='<div class="os-metrics os-finance-metrics os-performance-metrics">'+metric('Faturamento',money(revenue),'wallet')+metric('Concluídos',completed,'calendar')+metric('Ticket médio',completed?money(Math.round(revenue/completed)):'—','credit')+metric('Cancelamentos',cancelled,'close')+'</div>'+performanceTabs(essential);
    const panel=(value,content)=>'<section id="osPerformancePanel-'+value+'" role="tabpanel" aria-labelledby="osPerformanceTab-'+value+'" data-os-performance-panel="'+value+'"'+(state.filters.performanceTab===value?'':' class="hidden" hidden')+'>'+content+'</section>';
    const insights='<section class="os-card os-performance-insights"><div class="os-card-header"><h2>Resumo do período</h2></div><div class="os-summary-row"><span>Melhor dia</span><strong>'+(best?esc(performanceRangeLabel(best))+'<small>'+money(best.revenue_cents)+'</small>':'—')+'</strong></div><div class="os-summary-row"><span>Média diária</span><strong>'+(observed.length?money(Math.round(sum(observed,'revenue_cents')/observed.length)):'—')+'</strong></div><div class="os-summary-row"><span>Profissionais com atendimentos</span><strong>'+list.filter(p=>number(p.completed)>0).length+' de '+list.length+'</strong></div><div class="os-summary-row"><span>Não compareceram</span><strong>'+noShow+'</strong></div><p class="os-help os-section-gap">A média considera os dias do período até hoje, incluindo os dias sem atendimento.</p></section>';
    html+=panel('overview','<div class="os-finance-layout os-performance-overview">'+performanceChart(series,performanceDetails(series))+insights+'</div>');
    let professionals=performanceProfessionals(list),goalsHTML='';
    if(!essential){
      const movementCard=(title,items,none)=>'<section><h3>'+title+'</h3>'+(items.length?'<div class="os-movement-list">'+items.map(entry=>'<div class="os-summary-row"><span>'+esc(people.find(p=>p.id===entry.professional_id)?.name||'Profissional')+'<small>'+esc(entry.description)+' · '+fmtDate(dateKey(new Date(entry.occurred_at)))+'</small></span><strong>'+money(entry.amount_cents)+'</strong></div>').join('')+'</div>':'<p class="os-finance-empty">'+none+'</p>')+'</section>';
      const movements=rows(state.data.financeAdvances).filter(p=>!state.filters.performanceProfessional||p.professional_id===state.filters.performanceProfessional);
      professionals+='<section class="os-card os-performance-card os-performance-money"><div class="os-card-header"><div><h2>Comissões e vales</h2><p>Resumo do período e saldo acumulado.</p></div></div><div class="os-summary-row"><span>Comissão do período</span><strong>'+money(earned)+'</strong></div><div class="os-summary-row"><span>Vales no período</span><strong>'+money(advances)+'</strong></div><div class="os-summary-row"><span>Saldo acumulado a pagar</span><strong class="os-positive">'+money(payable)+'</strong></div><p class="os-help os-section-gap">O saldo acumulado inclui os períodos anteriores e desconta os vales e pagamentos registrados.</p>'+(movements.length?'<details class="os-compact-disclosure">'+compactDisclosureSummary('Conferir vales do período')+'<div class="os-two-col os-performance-movements">'+movementCard('Vales em aberto',movements.filter(p=>p.settlement_status!=='settled'),'Nenhum vale em aberto na lista do período.')+movementCard('Vales quitados',movements.filter(p=>p.settlement_status==='settled'),'Nenhum vale quitado na lista do período.')+'</div></details>':'')+(number(state.data.financeAdvances?.total)>100?'<p class="os-help">A lista mostra os 100 vales mais recentes do período. Consulte todos no Financeiro.</p>':'')+'</section>';
      const visibleGoals=goals.filter(g=>!state.filters.performanceProfessional||!g.professional_id||g.professional_id===state.filters.performanceProfessional),paused=rows(state.data.goalTemplates).filter(g=>g.active===false&&!goals.some(c=>c.id===g.id&&c.can_edit!==false)&&(!state.filters.performanceProfessional||!g.professional_id||g.professional_id===state.filters.performanceProfessional));
      goalsHTML='<section class="os-performance-goals"><div class="os-card-header"><div><h2>Metas da empresa e da equipe</h2><p>Metas mensais renovam no dia 1º. O progresso considera o período de cada meta.</p></div>'+button('Nova meta','new-goal','os-outline os-small','plus',writable()?'':'disabled')+'</div>'+(visibleGoals.length?'<div class="os-cards-grid">'+visibleGoals.map(g=>performanceGoalCard(g)).join('')+'</div>':'<p class="os-finance-empty">Nenhuma meta definida para o período.</p>')+(paused.length?'<details class="os-paused-goals os-compact-disclosure">'+compactDisclosureSummary('Metas pausadas ('+paused.length+')')+'<div class="os-cards-grid">'+paused.map(g=>performanceGoalCard(g,true)).join('')+'</div></details>':'')+'</section>';
    }
    html+=panel('professionals',professionals)+(!essential?panel('goals',goalsHTML):'');
    bodyHTML(html);
  }
  function goalOwner(g){return g.scope==='company'||g.professional_id===null?'Empresa inteira':g.professional_name||(state.data.professionals||[]).find(p=>p.id===g.professional_id)?.name||'Profissional';}
  function goalKey(g){return g.cycle_id||g.id;}
  function performanceGoalCard(g,template=false){
    const monthly=g.recurrence==='monthly',editable=writable()&&g.can_edit!==false,progress=Math.max(0,Math.min(100,number(g.progress_percent))),value=v=>g.metric==='revenue_cents'?money(v):number(v).toLocaleString('pt-BR');
    return '<article class="os-card os-goal-card"><h3>'+esc(goalOwner(g))+'</h3><p class="os-help">'+(g.metric==='revenue_cents'?'Faturamento':'Atendimentos')+(monthly?' · Mensal':'')+'</p>'+
      (template?'<p class="os-help">Renovação pausada</p><div class="os-summary-row"><span>Objetivo mensal</span><strong>'+value(g.target_value)+'</strong></div>':'<p class="os-goal-period">'+fmtDate(g.start_date)+' a '+fmtDate(g.end_date)+'</p><div class="os-summary-row"><span>Realizado</span><strong>'+value(g.actual_value)+' / '+value(g.target_value)+'</strong></div><div class="os-progress" role="progressbar" aria-label="Progresso da meta de '+esc(goalOwner(g))+'" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+Math.round(progress)+'" aria-valuetext="'+esc(value(g.actual_value)+' de '+value(g.target_value))+'"><span style="width:'+progress+'%"></span></div><p class="os-goal-renewal os-help">'+(g.active===false?'Meta pausada':monthly?(g.can_edit===false?(g.end_date<dateKey()?'Mês encerrado · histórico preservado':'Ciclo mensal'):'Renova automaticamente no dia 1º'):'Meta com período definido')+'</p>')+
      (editable?'<div class="os-item-commands"><button type="button" class="os-button os-ghost os-small" data-os-goal="'+esc(template?'template:'+g.id:goalKey(g))+'">'+icon('edit')+'Editar meta</button></div>':'')+'</article>';
  }
  const professionalHistoryStatuses=[['','Todos'],['completed','Concluídos'],['confirmed','Confirmados'],['cancelled','Cancelados'],['no_show','Não compareceu'],['hold','Reservas temporárias'],['expired_hold','Reservas expiradas']];
  async function showProfessionalHistory(professionalId,trigger){
    const professional=rows(state.data.performance).find(p=>p.id===professionalId);if(!professional)return;
    const period={start_date:state.filters.periodStart,end_date:state.filters.periodEnd};
    const content='<p class="os-history-period">'+fmtDate(period.start_date)+' a '+fmtDate(period.end_date)+'</p><div class="os-history-toolbar"><label for="osProfessionalHistoryStatus">Situação</label><select id="osProfessionalHistoryStatus">'+professionalHistoryStatuses.map(([v,l])=>'<option value="'+v+'">'+l+'</option>').join('')+'</select><p id="osProfessionalHistoryCount" aria-live="polite"></p></div><div id="osProfessionalHistoryResults" tabindex="-1"></div>';
    const titleText='Histórico · '+professional.name;
    if(!showDialog('professional-history',titleText,'',{drawer:true,focusTitle:true,professional,period,status:'',offset:0,read:0,trigger}))return;
    const dialog=$('osDialog');dialog.classList.add('os-professional-history');
    dialog.innerHTML='<header class="os-history-header"><h2 id="osDialogTitle" tabindex="-1">'+esc(titleText)+'</h2><button type="button" class="os-icon-button os-close" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button></header><div class="os-history-scroll">'+content+'</div>';
    $('osDialogTitle').focus({preventScroll:true});
    await loadProfessionalHistory();
  }
  async function loadProfessionalHistory(focusResults=false){
    const d=state.dialog;if(d?.type!=='professional-history')return;
    const c=context(),read=++d.read,target=$('osProfessionalHistoryResults');if(!target)return;
    target.setAttribute('aria-busy','true');target.innerHTML=loading('Carregando atendimentos…');
    try{
      const result=await request(mgmt('/performance/professionals/'+encodeURIComponent(d.professional.id)+'/history?'+query({...d.period,status:d.status,limit:25,offset:d.offset})));
      if(!current(c)||state.dialog!==d||read!==d.read)return;
      // A reservation can expire or change state while another page is open.
      // Recover the last valid page instead of presenting an impossible range.
      if(d.offset>0&&!rows(result).length&&d.offset>=number(result.total)){
        d.offset=Math.floor(Math.max(0,number(result.total)-1)/25)*25;
        await loadProfessionalHistory(focusResults);return;
      }
      d.result=result;
      $('osProfessionalHistoryStatus').innerHTML=professionalHistoryStatuses.map(([v,l])=>'<option value="'+v+'"'+(d.status===v?' selected':'')+'>'+l+' ('+number(result.counts?.[v||'all'])+')</option>').join('');
      $('osProfessionalHistoryCount').textContent=number(result.total).toLocaleString('pt-BR')+' '+(number(result.total)===1?'atendimento':'atendimentos');
      const items=rows(result),tz=result.period?.timezone||zone();
      target.innerHTML=(items.length?'<div class="os-professional-history-list">'+items.map(a=>professionalHistoryItem(a,tz)).join('')+'</div>':'<p class="os-finance-empty">Nenhum atendimento '+(d.status?'com esta situação ':'')+'no período selecionado.</p>')+
        (d.offset||result.has_more?'<div class="os-pagination os-history-pagination"><span>'+(items.length?d.offset+1:0)+'–'+(d.offset+items.length)+' de '+number(result.total)+'</span><div class="os-actions">'+button('Anterior','professional-history-prev','os-outline os-small','left',d.offset?'':'disabled')+button('Próxima','professional-history-next','os-outline os-small','chevron',result.has_more?'':'disabled')+'</div></div>':'')+
        '<p class="os-help os-history-note">O período considera a data do atendimento, no fuso da empresa. Apenas os concluídos contam no faturamento e nas metas.</p>';
    }catch(error){
      if(!current(c)||state.dialog!==d||read!==d.read)return;
      $('osProfessionalHistoryCount').textContent='';
      target.innerHTML='<div class="os-notice os-error" role="alert"><p>'+esc(error.message||'Não foi possível carregar o histórico.')+'</p></div>'+button('Tentar novamente','professional-history-retry','os-outline','refresh');
    }finally{
      if(current(c)&&state.dialog===d&&read===d.read){target.removeAttribute('aria-busy');if(focusResults)target.focus();}
    }
  }
  function professionalHistoryItem(a,tz){
    const services=rows(a.items),finished=a.status==='completed',customer=a.customer_deleted?'Cliente excluído':appointmentName(a),date=value=>dateLabel(value,{timeZone:tz,day:'2-digit',month:'2-digit',year:'numeric'}),time=value=>dateLabel(value,{timeZone:tz,hour:'2-digit',minute:'2-digit'}),cancellation=a.cancellation;
    const stateAppointment=a.history_status==='expired_hold'&&a.status!=='cancelled'?{...a,status:'expired_hold'}:a;
    const startDay=date(a.start_at),endDay=date(a.end_at),dayRange=startDay+(startDay===endDay?'':' a '+endDay);
    return '<article class="os-history-item"><div class="os-history-item-heading"><h3>'+esc(customer)+'</h3>'+appointmentBadge(stateAppointment)+'</div><p class="os-history-services">'+esc(services.map(s=>s.name_snapshot).filter(Boolean).join(' + ')||'Serviço não informado')+'</p><div class="os-history-item-meta"><span>'+icon('calendar')+esc(dayRange)+'</span><span>'+icon('clock')+esc(time(a.start_at)+' – '+time(a.end_at))+'</span></div><div class="os-history-amount"><span>'+(finished?'Valor do atendimento':'Valor previsto')+'</span><strong>'+(!finished&&a.price_mode==='from'?'A partir de ':'')+money(a.total_cents)+'</strong></div><details class="os-history-details os-compact-disclosure">'+compactDisclosureSummary('Detalhes')+'<dl><div><dt>Profissional</dt><dd>'+esc(a.professional_name||'Profissional')+'</dd></div>'+(a.customer_phone&&!a.customer_deleted?'<div><dt>Contato</dt><dd>'+esc(a.customer_phone)+'</dd></div>':'')+'<div><dt>Protocolo</dt><dd>'+esc(a.protocol||'—')+'</dd></div><div><dt>Duração</dt><dd>'+appointmentDuration(a)+' min</dd></div>'+(finished&&Number.isSafeInteger(a.commission_cents)?'<div><dt>Comissão</dt><dd>'+money(a.commission_cents)+'</dd></div>':'')+(number(a.discount_cents)>0?'<div><dt>Desconto</dt><dd>'+money(a.discount_cents)+'</dd></div>':'')+'</dl>'+(services.length?'<ul class="os-history-service-details">'+services.map(s=>'<li><div><strong>'+esc(s.name_snapshot||'Serviço')+'</strong><small>'+number(s.duration_snapshot_min)+' min</small></div><span>'+priceLabel(s.price_snapshot_cents,s.price_mode_snapshot)+'</span></li>').join('')+'</ul><p class="os-help">Preços dos serviços registrados no agendamento. '+(finished?'O total acima considera o valor final e os descontos aplicados.':'Valores previstos não representam faturamento realizado.')+'</p>':'')+(cancellation?'<div class="os-history-cancellation"><strong>'+(cancellation.event==='hold_expired'?'Reserva expirada':'Cancelamento')+'</strong>'+(cancellation.reason?'<p>'+esc(cancellation.reason)+'</p>':'')+(cancellation.occurred_at?'<p class="os-help">'+esc(date(cancellation.occurred_at)+' às '+time(cancellation.occurred_at))+'</p>':'')+'</div>':'')+'</details></article>';
  }
  const marketingTabs=[['overview','Visão geral'],['automations','Automações'],['campaigns','Campanhas'],['queue','Fila de envios']];
  function aiReady(status){return status?.enabled===true&&status?.configured===true&&number(status.remaining_today)>0;}
  function aiAvailability(status){if(!status)return '<div class="os-notice os-ai-availability">'+icon('info')+'<p>Não foi possível consultar a disponibilidade da IA. Atualize a página para tentar novamente.</p></div>';const text=!status.enabled?'A IA está desativada para esta empresa.':!status.configured?'A IA ainda não está configurada nesta empresa.':number(status.remaining_today)<=0?'O limite de gerações de hoje foi atingido. O limite é renovado à meia-noite UTC.':number(status.remaining_today)+' de '+number(status.daily_limit)+' gerações disponíveis hoje.';return '<div class="os-ai-availability '+(aiReady(status)?'os-ai-ready':'os-notice')+'">'+icon(aiReady(status)?'sparkles':'info')+'<p>'+esc(text)+'</p></div>';}
  function renderMarketing(data){const f=state.filters,status=state.data.aiStatus,list=rows(data),can=writable();let html='<div class="os-horizontal-tabs os-marketing-tabs" role="tablist" aria-label="Marketing IA">'+marketingTabs.map(([v,l])=>'<button class="os-pill-tab" type="button" role="tab" data-os-marketing-tab="'+v+'" aria-selected="'+(f.marketingTab===v)+'">'+l+'</button>').join('')+'</div>';
    if(f.marketingTab==='campaigns')html+=marketingGenerator()+marketingSaved(data);
    else if(f.marketingTab==='overview'){html+=aiAvailability(status)+'<section class="os-card"><div class="os-card-header"><h2>Resultado do período</h2><span class="os-help">Hoje</span></div><div class="os-metrics os-marketing-metrics">'+metric('Campanhas cadastradas',number(data.total),'mail')+metric('Gerações realizadas',status?number(status.used_today):'—','sparkles')+metric('Limite diário',status?number(status.daily_limit):'—','target')+metric('Gerações disponíveis',status?number(status.remaining_today):'—','chart')+'</div></section><section class="os-card os-marketing-section"><div class="os-card-header"><h2>Precisa da sua atenção</h2></div><div class="os-marketing-attention"><div><strong>'+(list.length?'Revise suas campanhas':'Crie sua primeira campanha')+'</strong><p>Gere uma promoção com IA e revise as mensagens para cada canal.</p></div>'+button('Criar campanha com IA','marketing-generator','','sparkles',can?'':'disabled')+'</div><div class="os-marketing-attention"><div><strong>Prepare sua mensagem</strong><p>Salve um rascunho para os clientes ativos, aniversariantes ou clientes sem retorno.</p></div>'+button('Escrever campanha','new-campaign','os-outline','edit',can?'':'disabled')+'</div></section><section class="os-card os-marketing-section"><div class="os-card-header"><div><h2>Automações</h2><p>Rotinas de mensagens e recuperação de clientes.</p></div>'+button('Ver automações','marketing-automations','os-outline os-small','settings')+'</div><p class="os-help">'+(data.delivery_enabled?'Consulte as rotinas disponíveis para sua empresa.':'O envio automático de campanhas ainda não está disponível nesta empresa.')+'</p></section>';
    }else if(f.marketingTab==='automations')html+=marketingAutomations();
    else html+=marketingQueue();
    bodyHTML(html);
  }
  const automationDefinitions=[
    ['booking_confirmed','Confirmação de agendamento','Mensagem após a confirmação de um horário.','Olá, {cliente}. Seu atendimento na {empresa} está confirmado para {data} às {horario}, com {profissional}. Confira os detalhes em {link_agendar}.','presence'],
    ['reminder_24h','Lembrete — 24 horas antes','Aviso um dia antes do atendimento.','Olá, {cliente}. Amanhã você tem um horário na {empresa}, às {horario}. Para consultar seu agendamento: {link_agendar}.','presence'],
    ['reminder_2h','Lembrete — 2 horas antes','Lembrete próximo ao atendimento.','Seu atendimento na {empresa} começa em 2 horas, {cliente}. Esperamos você às {horario}.','presence'],
    ['reminder_1h','Lembrete — 1 hora antes','Aviso final antes do horário marcado.','Olá, {cliente}. Falta 1 hora para seu atendimento na {empresa}. Veja os detalhes em {link_agendar}.','presence'],
    ['rescheduled','Reagendamento','Mensagem quando a data ou o horário muda.','Olá, {cliente}. Seu horário na {empresa} foi alterado para {data} às {horario}. Confira: {link_agendar}.','presence'],
    ['cancelled','Cancelamento confirmado','Aviso operacional após o cancelamento registrado na agenda.','Olá, {cliente}. O agendamento de {servico} em {data} às {horario} foi cancelado. Protocolo: {protocolo}.','presence'],
    ['inactive_60d','Cliente sem retorno','Convite para clientes que não voltaram no período definido.','Olá, {cliente}. Como você está? A equipe da {empresa} está à disposição para seu próximo atendimento. Escolha um horário em {link_agendar}.','recovery'],
    ['cancelled_7d','Pós-cancelamento','Convite após um cancelamento sem novo agendamento.','Olá, {cliente}. Quer escolher uma nova data para seu atendimento na {empresa}? Consulte os horários em {link_agendar}.','recovery'],
    ['birthday_7d','Aniversário — 7 dias antes','Convite para a semana do aniversário.','Olá, {cliente}. Sua semana de aniversário está chegando! A {empresa} deseja um ótimo novo ciclo. Se quiser agendar um atendimento, acesse {link_agendar}.','birthday'],
    ['birthday_2d','Aniversário — 2 dias antes','Mensagem próxima ao aniversário.','Feliz aniversário antecipado, {cliente}! A equipe da {empresa} deseja um dia especial. Estamos à disposição em {link_agendar}.','birthday'],
    ['loyalty_reward','Meta de fidelidade atingida','Mensagem quando um prêmio de fidelidade é emitido.','Parabéns, {cliente}. Você ganhou um benefício na {empresa}. Seu cupom é {cupom}. Consulte a validade e as condições no próximo atendimento.','loyalty'],
    ['after_service','Pós-atendimento','Agradecimento e convite para avaliação.','Obrigado pela visita, {cliente}. Esperamos que tenha gostado do atendimento na {empresa}. Conte como foi sua experiência: {link_review}.','loyalty']
  ];
  async function loadMarketing(c){
    const tab=state.filters.marketingTab,requests=[request(mgmt('/marketing?limit=100&offset='+(state.filters.marketingOffset||0))),request(mgmt('/ai/status')),request(mgmt('/ai/history'))];
    if(tab==='automations')requests.push(request(mgmt('/marketing/automations')));
    if(tab==='queue')requests.push(request(mgmt('/marketing/queue?'+query({status:state.filters.marketingQueueStatus||'all',limit:200}))));
    const [data,status,history,extra]=await Promise.all(requests);if(!current(c))return;Object.assign(state.data,{marketing:data,aiStatus:status,aiHistory:history});if(tab==='automations')state.data.automations=extra;if(tab==='queue')state.data.marketingQueue=extra;renderMarketing(data);
  }
  function automationRules(){const saved=state.data.automations?.configuration?.rules||[];return automationDefinitions.map(([event,,,template])=>saved.find(rule=>rule.event===event)||(()=>{const item=state.data.automations?.templates?.find(x=>x.event===event);return item?{event,template:item.template,template_source:'library',template_revision:item.template_revision,requested_enabled:false}:{event,template,requested_enabled:false};})());}
  function marketingAutomations(){
    const data=state.data.automations;if(!data)return loading('Carregando automações…');if(state.filters.automationTab==='vacancy'&&!permitted('reception.automation'))state.filters.automationTab='messages';const tab=state.filters.automationTab||'messages',configuration=data.configuration||{},rules=automationRules(),can=writable(),executionActive=data.execution_enabled===true;
    const executionNotice=tab==='vacancy'?'O preenchimento automático de vagas continua em rascunho e não envia convites, mesmo quando outras rotinas estão autorizadas.':executionActive?'A execução destas regras foi autorizada pelo proprietário e depende dos consentimentos, do canal e dos limites revisados. Isso não comprova envio ou entrega. Salvar alterações exige nova revisão e autorização.':'As configurações abaixo são rascunhos. Salvar ou marcar uma rotina não dispara mensagens. Revise e autorize os envios separadamente.';
    let html='<div class="os-three-col os-marketing-automation-cards">'+[['messages','chat','Mensagens automáticas','Confirmações, lembretes, aniversários, pós-atendimento e fidelidade.'],['recovery','refresh','Trazer de volta','Prepare mensagens para recuperar o relacionamento com clientes.'],['vacancy','calendarPlus','Preencher vagas','Planeje o convite para horários que ficarem disponíveis.']].filter(([value])=>value!=='vacancy'||permitted('reception.automation')).map(([value,symbol,label,description])=>'<button type="button" class="os-card os-automation-choice" data-os-automation-tab="'+value+'" aria-pressed="'+(tab===value)+'"><span class="os-square-icon">'+icon(symbol)+'</span><strong>'+label+'</strong><p>'+description+'</p></button>').join('')+'</div><div class="os-notice os-section-gap">'+icon('info')+'<p>'+esc(executionNotice)+'</p></div><form class="os-form os-section-gap" data-os-form="automations" data-version="'+number(data.version)+'"><fieldset class="os-form" '+(can?'':'disabled')+'>';
    if(tab==='vacancy')html+='<section class="os-card"><div class="os-card-header"><div><h2>Preencher vagas</h2><p>Preferência para oferecer horários que surgirem após cancelamentos.</p></div>'+badge('draft')+'</div>'+checkField('Preparar preenchimento de vagas','vacancy_requested',configuration.vacancy_requested,'Somente planejamento: esta rotina ainda não executa convites.')+'<p class="os-help">A Agenda já permite cadastrar um novo atendimento em um horário liberado.</p><div class="os-form-actions">'+routeButton('Ver agenda','agenda','os-outline','calendar')+'</div></section>';
    else{
      if(tab==='recovery')html+='<section class="os-card"><div class="os-card-header"><div><h2>Trazer de volta</h2><p>Defina o período sem retorno e prepare a mensagem.</p></div>'+badge(executionActive?'active':'draft',executionActive?'Execução autorizada':'Rascunho')+'</div>'+selectField('Considerar clientes sem retorno há','recovery_days',[[30,'30 dias'],[45,'45 dias'],[60,'60 dias'],[90,'90 dias']],configuration.recovery_days||60)+'</section>';
      html+=(tab==='recovery'?[['recovery','Trazer de volta','Mensagens para clientes que não retornaram ou cancelaram.']]:[['presence','Confirmar presença','Prepare confirmações e lembretes dos horários marcados.'],['recovery','Trazer de volta','Mensagens para quem não voltou ou cancelou.'],['birthday','Preencher a agenda','Convites para a semana de aniversário.'],['loyalty','Fidelizar','Relacionamento após o atendimento e benefícios do programa.']]).map(([group,label,description])=>{const items=automationDefinitions.filter(definition=>definition[4]===group),enabled=items.filter(([event])=>rules.find(rule=>rule.event===event)?.requested_enabled).length;return '<section class="os-card os-automation-group"><div class="os-card-header"><div><h2>'+label+'</h2><p>'+description+'</p></div><span class="os-badge os-neutral">'+enabled+'/'+items.length+' preparadas</span></div>'+items.map(([event,name,detail])=>{const rule=rules.find(rule=>rule.event===event);return '<details class="os-automation-rule"><summary><span><strong>'+name+'</strong><small>'+detail+'</small></span>'+icon('down')+'</summary><div class="os-automation-rule-body">'+checkField('Incluir esta rotina no planejamento','rule_enabled_'+event,rule.requested_enabled)+textField('Mensagem','rule_template_'+event,rule.template,'required maxlength="1500"')+'<p class="os-help">Texto para revisão. Os marcadores entre chaves fazem parte do rascunho e não são enviados nesta etapa.</p></div></details>';}).join('')+'</section>';}).join('');
    }
    html+='</fieldset><div class="os-form-message" role="alert"></div><div class="os-form-actions"><button type="submit" class="os-button" '+(can?'':'disabled')+'>'+icon('check')+(executionActive&&tab!=='vacancy'?'Salvar alterações para nova revisão':'Salvar rascunhos das automações')+'</button></div></form>';return html;
  }
  function marketingQueue(){
    const data=state.data.marketingQueue;if(!data)return loading('Consultando a fila de respostas…');const items=rows(data),summary=data.summary||{},filter=state.filters.marketingQueueStatus||'all',labels={pending:'Pendente',sent:'Enviada',dead:'Com falha',verification_required:'Entrega em verificação'};
    return '<div class="os-notice os-section-gap">'+icon('chat')+'<p>Respostas do atendimento WhatsApp via Meta.</p></div><section class="os-card os-section-gap"><div class="os-card-header"><div class="os-pill-tabs" role="tablist" aria-label="Status das respostas">'+[['pending','Pendentes'],['sent','Enviadas'],['dead','Com falha'],['all','Todas']].map(([value,label])=>'<button type="button" class="os-pill-tab" role="tab" aria-selected="'+(filter===value)+'" data-os-queue-status="'+value+'">'+label+(value!=='all'?' <span>'+number(summary[value])+'</span>':'')+'</button>').join('')+'</div>'+button('Atualizar','reload','os-outline os-small','refresh')+'</div>'+(items.length?'<div class="os-table-wrap"><table class="os-table"><thead><tr><th>Destinatário</th><th>Status</th><th>Tentativas</th><th>Criada em</th><th>Próxima tentativa</th></tr></thead><tbody>'+items.map(item=>'<tr><td><strong>WhatsApp ····'+esc(item.recipient_suffix||'—')+'</strong>'+(item.error?'<small>'+esc(item.error)+'</small>':'')+'</td><td>'+badge(item.delivery_state==='verification_required'?'pending':item.status==='sent'?'completed':item.status==='dead'?'cancelled':'pending',labels[item.delivery_state||item.status]||item.status)+'</td><td>'+number(item.attempts)+'</td><td>'+fmtDate(dateKey(new Date(item.created_at)))+'<small>'+timeLabel(item.created_at)+'</small></td><td>'+(item.status==='pending'&&item.next_attempt_at?fmtDate(dateKey(new Date(item.next_attempt_at)))+' às '+timeLabel(item.next_attempt_at):'—')+'</td></tr>').join('')+'</tbody></table></div>'+(items.length===200?'<p class="os-help os-section-gap">Exibindo as 200 respostas mais recentes deste filtro.</p>':''):'<p class="os-loyalty-empty">Nenhuma mensagem nesse status.</p>')+'</section>';
  }
  const campaignExamples=['Quero fazer uma promoção para terça-feira, que está com pouco movimento.','Campanha para os aniversariantes do mês.','Um combo de serviços para o final de semana.','Trazer de volta clientes que não retornam há mais de 60 dias.'];
  function marketingGenerator(){const status=state.data.aiStatus,ready=aiReady(status)&&writable(),tone=state.data.aiCampaignTone||'balanced';return '<section class="os-card"><div class="os-card-header"><div><h2>Assistente de Marketing</h2><p>Gera nome, oferta, WhatsApp, Instagram, Stories e notificação.</p></div>'+icon('sparkles')+'</div>'+aiAvailability(status)+'<div class="os-ai-generator-grid"><form class="os-form" data-os-form="ai-campaign"><fieldset class="os-form" '+(ready?'':'disabled')+'>'+textField('O QUE VOCÊ QUER PROMOVER?','brief',state.data.aiCampaignBrief||'','required minlength="8" maxlength="2000" placeholder="Conte sua ideia, o público e a oferta que quer divulgar…"')+'<div class="os-campaign-examples">'+campaignExamples.map((example,i)=>'<button type="button" data-os-campaign-example="'+i+'">'+esc(example)+'</button>').join('')+'</div><fieldset><legend class="os-overline">Tom</legend><div class="os-tone-options">'+[['balanced','Equilibrado','padrão'],['formal','Formal','institucional'],['casual','Descontraído','leve e divertido'],['urgent','Urgente','converte rápido']].map(([value,label,description])=>'<label><input type="radio" name="tone" value="'+value+'" '+(tone===value?'checked':'')+'><strong>'+label+'</strong><small>'+description+'</small></label>').join('')+'</div></fieldset></fieldset><div class="os-form-message" role="alert"></div><button class="os-button os-full" type="submit" '+(ready?'':'disabled')+'>'+icon('sparkles')+'Gerar campanha</button></form><div id="osCampaignOutput">'+renderCampaignOutput(state.data.aiCampaignResult)+'</div></div></section>';}
  function renderCampaignOutput(result){if(!result)return '<div class="os-ai-output-empty">'+icon('sparkles')+'<p>Preencha o briefing ao lado e clique em Gerar campanha para ver os textos aqui.</p></div>';const output=result.output||{};return '<div class="os-ai-output"><h3>'+esc(output.name||'Sua campanha')+'</h3>'+(output.offer?'<p class="os-ai-offer">'+esc(output.offer)+'</p>':'')+[['whatsapp','WhatsApp'],['instagram','Instagram'],['stories','Stories'],['notification','Notificação']].map(([key,label])=>'<section class="os-ai-channel"><div class="os-card-header"><h3>'+label+'</h3><button class="os-icon-button" type="button" data-os-copy-ai="'+key+'" aria-label="Copiar texto para '+label+'">'+icon('copy')+'</button></div><div class="os-marketing-output">'+esc(output[key]||'')+'</div></section>').join('')+'<div class="os-form-actions">'+button('Salvar como rascunho','save-ai-campaign','os-outline','edit',writable()?'':'disabled')+'</div>'+renderAISources(result.sources)+'</div>';}
  function marketingSaved(data){const list=rows(data),audience={all_active:'Clientes ativos',inactive_customers:'Clientes sem retorno',birthday_month:'Aniversariantes',new_customers:'Novos clientes'},history=rows(state.data.aiHistory).filter(item=>item.output?.whatsapp);let html='<section class="os-card os-marketing-section"><div class="os-card-header"><div><h2>Campanhas salvas <span class="os-badge os-neutral">'+number(data.total)+'</span></h2><p>Mensagens preparadas para revisão.</p></div>'+button('Novo rascunho','new-campaign','os-outline os-small','plus',writable()?'':'disabled')+'</div>'+(list.length?'<div class="os-cards-grid">'+list.map(c=>'<article class="os-campaign-card"><div class="os-card-header"><h3>'+esc(c.name)+'</h3>'+badge(c.status||'draft')+'</div><p class="os-help">'+esc(audience[c.audience]||c.audience||'')+'</p><p class="os-campaign-message">'+esc(c.message||'')+'</p>'+(c.scheduled_at?'<p class="os-help">Data planejada: '+fmtDate(dateKey(new Date(c.scheduled_at)))+'</p>':'')+'<div class="os-item-commands"><button class="os-button os-ghost os-small" type="button" data-os-campaign="'+esc(c.id)+'">'+icon(c.status&&c.status!=='draft'?'chevron':'edit')+(c.status&&c.status!=='draft'?'Ver registro':'Revisar')+'</button></div></article>').join('')+'</div>':'<p class="os-loyalty-empty">Nenhuma campanha salva ainda. Gere uma acima ou escreva seu primeiro rascunho.</p>');if(number(data.total)>100){const offset=state.filters.marketingOffset||0;html+='<div class="os-pagination"><span>'+String(offset+1)+'–'+(offset+list.length)+' de '+number(data.total)+'</span><div class="os-actions">'+button('Anterior','marketing-prev','os-outline os-small','left',offset?'':'disabled')+button('Próxima','marketing-next','os-outline os-small','chevron',offset+list.length<number(data.total)?'':'disabled')+'</div></div>';}html+='</section>';if(history.length)html+='<section class="os-card os-marketing-section"><div class="os-card-header"><h2>Gerações anteriores</h2></div><div class="os-ai-history-list">'+history.map(item=>'<button type="button" data-os-ai-history="'+esc(item.id)+'"><span><strong>'+esc(item.output?.name||'Campanha gerada')+'</strong><small>'+fmtDate(dateKey(new Date(item.created_at)))+'</small></span>'+icon('chevron')+'</button>').join('')+'</div></section>';return html;}
  function renderAISources(sources){
    let list=[];if(Array.isArray(sources))list=sources.map(source=>typeof source==='string'?source:source.description||source.label||source.name||source.source||'Dados agregados da empresa');
    else if(sources&&typeof sources==='object'){if(sources.business_name)list.push('Empresa: '+sources.business_name);if(sources.period)list.push('Período: '+fmtDate(sources.period.start_date)+' a '+fmtDate(sources.period.end_date)+(sources.period.timezone?' · '+sources.period.timezone:''));if(sources.appointments)list.push(number(sources.appointments.completed)+' atendimentos concluídos e '+money(sources.appointments.revenue_cents)+' em serviços no período.');if(sources.customers)list.push(number(sources.customers.active)+' clientes ativos; '+number(sources.customers.at_risk_60_days)+' sem retorno há mais de 60 dias.');if(Array.isArray(sources.services))list.push(sources.services.length+' serviços e combos consultados.');if(Array.isArray(sources.professionals))list.push(sources.professionals.length+' profissionais consultados.');if(sources.loyalty_rule)list.push('Programa de fidelidade: '+sources.loyalty_rule.name+'.');if(sources.scope)list.push(sources.scope);}
    return list.length?'<details class="os-ai-sources"><summary>'+icon('info')+'<span class="os-disclosure-label">Dados usados nesta resposta</span></summary><ul>'+list.map(text=>'<li>'+esc(text)+'</li>').join('')+'</ul></details>':'';
  }
  function safePublicURL(value){if(!value)return '';try{const u=new URL(value,location.origin);return ['http:','https:'].includes(u.protocol)?u.href:'';}catch{return '';}}
  async function loadSite(c){
    const [site,publication,metrics]=await Promise.allSettled([request(mgmt('/site')),request(mgmt('/site/publication')),request(mgmt('/site/metrics?days=30'))]);
    if(!current(c))return;
    if(site.status==='rejected')throw site.reason;
    const status=publication.status==='fulfilled'&&typeof publication.value?.can_publish==='boolean'?publication.value:null;
    Object.assign(state.data,{site:site.value,sitePublication:status,sitePublicationError:status?'':publication.reason?.message||'Não foi possível conferir a publicação. Atualize o estado antes de publicar.',siteMetrics:metrics.status==='fulfilled'?metrics.value:null,siteMetricsError:metrics.status==='rejected'?(metrics.reason?.message||'Não foi possível carregar os indicadores.'):''});
    renderSite(site.value);
  }
  function siteCanEdit(){return typeof state.data.sitePublication?.can_edit==='boolean'?state.data.sitePublication.can_edit:writable();}
  function siteCanPublish(){return state.data.sitePublication?.can_publish===true;}
  function siteNeedsReauthentication(){const p=state.data.sitePublication;return p?.reauthentication_required===true&&p.access_reason==='administrator_reauthentication_required'&&!siteCanPublish();}
  function siteDraftCurrent(){return number(state.data.site?.version)>0&&number(state.data.site?.version)===number(state.data.sitePublication?.draft_version);}
  function sitePublicLink(data=state.data.site){const p=state.route==='site'?state.data.sitePublication:null;return safePublicURL(p?p.public_url:data?.public_url);}
  const sitePublicationLabels={not_published:'Não publicado',draft_saved:'Rascunho salvo',ready:'Pronto para publicar',published:'Publicado',pending_changes:'Alterações pendentes',blocked:'Publicação impedida por pendências',unpublished:'Retirado do ar'};
  function sitePublicationDate(value){const stamp=new Date(value);return value&&!Number.isNaN(stamp.getTime())?dateLabel(stamp,{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}):'';}
  function siteIssueLink(issue){
    const section=String(issue.section||''),code=String(issue.code||''),key=section+' '+code;
    const destination=/service|servic|catalog/i.test(key)?'services':/professional|profission|team|equipe/i.test(key)?'professionals':/hour|horar|schedule|working|agenda/i.test(key)?'hours':/onboard|operational|business|negocio|company/i.test(key)?'business':'site';
    const labels={services:'Revisar serviços',professionals:'Revisar profissionais',hours:'Configurar horários',business:'Configurar negócio',site:'Revisar configurações'};
    return '<button type="button" class="os-button os-ghost os-small" data-os-site-fix="'+destination+'">'+esc(labels[destination])+'</button>';
  }
  function sitePublicationContent(data,embedded=false){
    const p=state.data.sitePublication,link=sitePublicLink(data),can=siteCanPublish(),consistent=siteDraftCurrent();
    const pending=p?.state==='pending_changes'||data.has_unpublished_changes===true;
    const label=p?sitePublicationLabels[p.state]||'Conferir publicação':'Publicação indisponível';
    const status='<span id="osSitePublicationState" role="status" class="os-badge '+(link?'os-success':p?.issues?.length?'os-warning':'os-neutral')+'">'+esc(label)+'</span>';
    const address=link?link.replace(/^https?:\/\//,''):p?.state==='unpublished'?'Seu site está fora do ar':'Seu site ainda não está publicado';
    const title=embedded?'':'<p class="os-help">Endereço do seu site</p>';
    const primary=can?button(link&&!pending&&Array.isArray(p?.dental_procedures)?'Configurar consultas':link?'Publicar alterações':number(p?.public_version)?'Publicar rascunho':'Publicar site','publish-site','','globe',!consistent||p.ready!==true||(link&&!pending&&!Array.isArray(p.dental_procedures))?'disabled':''):'';
    const reauthenticate=siteNeedsReauthentication()?button('Atualizar acesso de admin','site-reauthenticate','','lock'):'';
    const links=(link?button('Copiar link','copy-site','os-outline os-small','copy')+'<a class="os-button os-outline os-small" href="'+esc(link)+'" target="_blank" rel="noopener noreferrer">'+icon('external')+'Abrir site</a>':'')+sitePreviewLink(data,'os-outline os-small');
    const error=state.data.sitePublicationError||(p&&number(data.version)!==number(p.draft_version)?'O rascunho mudou. Atualize o estado antes de publicar.':'');
    const issues=rows(p?.issues);
    const notice=error?'<div class="os-form-message os-section-gap" role="alert">'+esc(error)+'</div><div class="os-actions os-section-gap">'+button('Atualizar estado','site-refresh','os-outline os-small','refresh')+'</div>':'';
    const checklist=issues.length?'<div id="osSitePublicationIssues" class="os-form os-section-gap" role="list" aria-label="Pendências para publicação">'+issues.map(issue=>'<div class="os-actions" role="listitem"><span class="os-help">'+esc(issue.message||'Revise esta configuração antes de publicar.')+'</span>'+siteIssueLink(issue)+'</div>').join('')+'</div>':'';
    const accessNotice=siteNeedsReauthentication()?'<p class="os-help os-section-gap">Confirme seu login de administrador para publicar neste dispositivo.</p>':p?.access_reason==='administrator_identity_unavailable'?'<p class="os-help os-section-gap">Não foi possível confirmar seu acesso de administrador.</p><div class="os-actions os-section-gap">'+button('Atualizar estado','site-refresh','os-ghost os-small','refresh')+'</div>':'';
    return '<div class="os-card-header"><div>'+title+'<strong>'+esc(address)+'</strong></div>'+status+'</div><div class="os-actions">'+primary+reauthenticate+links+'</div>'+accessNotice+notice+checklist+sitePublicationOptions(p,link,consistent);
  }
  function sitePublicationOptions(p,link,consistent){
    if(!p)return '';
    const date=sitePublicationDate(p.published_at),history=rows(p.history).slice(0,20);
    const labels={published:'Publicado',publish:'Publicado',site_published:'Publicado',unpublished:'Retirado do ar',unpublish:'Retirado do ar',site_unpublished:'Retirado do ar',reactivated:'Reativado',restored:'Reativado',restore:'Reativado',site_reactivated:'Reativado'};
    const versions=(number(p.draft_version)?'<div class="os-summary-row"><span>Rascunho</span><strong>Versão '+number(p.draft_version)+'</strong></div>':'')+(number(p.public_version)?'<div class="os-summary-row"><span>Publicado</span><strong>Versão '+number(p.public_version)+'</strong></div>':'');
    const published=date?'<div id="osSitePublicationMeta" class="os-summary-row"><span>Última publicação</span><strong><time datetime="'+esc(p.published_at)+'">'+esc(date)+'</time></strong></div>':'';
    const access=!siteCanPublish()&&!siteNeedsReauthentication()?'<p class="os-help">'+esc(p.access_message||(siteCanEdit()?'Você pode editar e visualizar a prévia. A publicação é feita pelo proprietário.':'Seu acesso permite consultar as configurações e a prévia.'))+'</p>':'';
    const events=history.length?'<div id="osSitePublicationHistory" role="list" aria-label="Histórico de publicações">'+history.map(item=>'<div class="os-summary-row" role="listitem"><span>'+esc(labels[item.action]||'Publicação')+(number(item.version)?' · versão '+number(item.version):'')+'</span><strong>'+esc(sitePublicationDate(item.published_at)||'Data não informada')+'</strong></div>').join('')+'</div>':'';
    const secondary=siteCanPublish()?(link?button('Retirar do ar','unpublish-site','os-outline os-small','block',consistent?'':'disabled'):number(p.public_version)?button('Reativar última publicação','restore-site','os-outline os-small','refresh',consistent?'':'disabled'):''):'';
    if(!versions&&!published&&!access&&!events&&!secondary)return '';
    return '<details id="osSitePublicationOptions" class="os-more-fields"><summary>'+icon('more')+'<span class="os-disclosure-label">Mais opções</span></summary><div class="os-disclosure-body">'+access+'<div>'+published+versions+'</div>'+events+(secondary?'<div class="os-actions">'+secondary+'</div>':'')+'</div></details>';
  }
  function normalizeSiteSlug(value,editing=false){
    const slug=String(value||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+/,'').slice(0,80);
    return editing?slug:slug.replace(/-+$/,'');
  }
  function normalizeSiteSlugInput(input,final=false){
    const raw=input.value,start=input.selectionStart,end=input.selectionEnd,value=normalizeSiteSlug(raw,!final);
    if(raw!==value){
      input.value=value;
      if(start!=null&&end!=null)input.setSelectionRange(Math.min(value.length,normalizeSiteSlug(raw.slice(0,start),true).length),Math.min(value.length,normalizeSiteSlug(raw.slice(0,end),true).length));
    }
    const preview=$('osSiteSlugPreview');if(preview)preview.textContent=normalizeSiteSlug(value)?'/s/'+normalizeSiteSlug(value):'/s/seu-negocio';
    return normalizeSiteSlug(value);
  }
  function clearSiteLookups(){
    clearTimeout(state.siteSlugTimer);state.siteSlugRead=(state.siteSlugRead||0)+1;
    clearTimeout(state.siteCepTimer);clearTimeout(state.siteCepTimeout);state.siteCepRead=(state.siteCepRead||0)+1;
    state.siteCepController?.abort();state.siteCepController=null;
  }
  function renderSiteSlugSuggestions(values,slug){
    const host=$('osSiteSlugSuggestions');if(!host)return;
    const suggestions=[...new Set(rows(values))].filter(value=>typeof value==='string'&&value!==slug&&value.length>=3&&value.length<=80&&/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(value)).slice(0,3);
    host.hidden=!suggestions.length;
    host.innerHTML=suggestions.length?'<p class="os-help">Sugestões disponíveis</p><div class="os-actions">'+suggestions.map(value=>'<button type="button" class="os-button os-outline os-small" data-os-site-slug-suggestion="'+esc(value)+'" aria-label="Usar o link '+esc(value)+'">'+esc(value)+'</button>').join('')+'</div>':'';
  }
  function queueSiteSlugCheck(input,delay=300){
    const form=input.closest('#osSiteForm'),message=$('osSiteSlugStatus');if(!form||!message||!siteCanEdit())return;
    clearTimeout(state.siteSlugTimer);const read=(state.siteSlugRead||0)+1;state.siteSlugRead=read;
    const slug=normalizeSiteSlugInput(input);form._siteSlugQuery=slug;
    input.setCustomValidity('');input.removeAttribute('aria-invalid');renderSiteSlugSuggestions([],slug);
    if(!slug||slug.length<3){message.textContent='Digite um nome com pelo menos 3 letras ou números.';message.dataset.status='invalid';input.setCustomValidity(message.textContent);input.setAttribute('aria-invalid','true');return;}
    message.textContent='Verificando disponibilidade…';message.dataset.status='checking';const c=context();
    const active=()=>current(c)&&state.siteSlugRead===read&&form.isConnected&&normalizeSiteSlug(input.value)===slug;
    state.siteSlugTimer=setTimeout(async()=>{
      if(!active())return;
      try{
        const result=await request(mgmt('/site/slug-availability?'+query({slug})));
        if(!active())return;
        if(result?.slug!==slug||typeof result.available!=='boolean')throw Error('Resposta de disponibilidade inválida.');
        const text=result.available?'Endereço disponível.':typeof result.reason==='string'&&result.reason?result.reason:'Este endereço já está em uso. Escolha uma sugestão ou digite outro nome.';
        message.textContent=text;message.dataset.status=result.available?'available':'unavailable';input.setCustomValidity(result.available?'':text);input.setAttribute('aria-invalid',String(!result.available));
        if(!result.available)renderSiteSlugSuggestions(result.suggestions,slug);
      }catch(error){if(active()){message.textContent='Não foi possível conferir a disponibilidade. Ela será validada ao salvar.';message.dataset.status='unknown';}}
    },delay);
  }
  function finalizeSiteSlug(input){
    const slug=normalizeSiteSlugInput(input,true),form=input.closest('#osSiteForm');
    if(form&&form._siteSlugQuery!==slug&&(form._siteSlugQuery!==undefined||slug!==input.defaultValue))queueSiteSlugCheck(input);
  }
  function formatSitePostalCode(input){
    sharedFields().formatInput(input);
    const raw=input.value.trim();return /^[\d\s-]*$/.test(raw)?raw.replace(/\D/g,''):'';
  }
  function siteCepStatus(form,text,status,retry=false){
    const message=form.querySelector('#osSiteCepStatus'),button=form.querySelector('[data-os-action=site-cep-retry]');
    if(message){message.textContent=text;message.dataset.status=status;}
    if(button)button.hidden=!retry;
    form.dataset.cepPending=String(status==='checking');
    const error=form.querySelector('.os-form-message');if(status!=='checking'&&error?.textContent==='Aguarde a consulta do CEP terminar antes de salvar.')error.textContent='';
  }
  function queueSiteCepLookup(input,delay=300){
    const form=input.closest('#osSiteForm');if(!form||!siteCanEdit())return;
    clearTimeout(state.siteCepTimer);clearTimeout(state.siteCepTimeout);state.siteCepController?.abort();state.siteCepController=null;
    const read=(state.siteCepRead||0)+1;state.siteCepRead=read;
    const cep=formatSitePostalCode(input);form._siteCepQuery=cep;input.removeAttribute('aria-invalid');
    if(cep.length!==8){siteCepStatus(form,cep?'Complete os 8 dígitos do CEP.':'Digite o CEP para preencher o endereço automaticamente.','idle');return;}
    const c=context(),fields={address:'logradouro',neighborhood:'bairro',city:'localidade',state:'uf'};
    const before=Object.fromEntries(Object.keys(fields).map(name=>[name,form.elements[name]?.value||''])),revisions={...(siteAddressRevisions.get(form)||{})};
    const active=()=>current(c)&&state.siteCepRead===read&&form.isConnected&&input.value.replace(/\D/g,'')===cep;
    siteCepStatus(form,'Buscando endereço…','checking');
    state.siteCepTimer=setTimeout(async()=>{
      if(!active())return;
      const controller=new AbortController();state.siteCepController=controller;
      state.siteCepTimeout=setTimeout(()=>controller.abort(),8000);
      try{
        const response=await fetch('https://viacep.com.br/ws/'+cep+'/json/',{signal:controller.signal,credentials:'omit',referrerPolicy:'no-referrer'});
        if(!response.ok)throw Error('Consulta indisponível.');
        const data=await response.json();if(!active())return;
        if(data?.erro===true||data?.erro==='true'){siteCepStatus(form,'CEP não encontrado. Confira os números ou preencha o endereço manualmente.','unknown',true);return;}
        if(!data||typeof data.cep!=='string'||data.cep.replace(/\D/g,'')!==cep||typeof data.localidade!=='string'||!data.localidade.trim()||typeof data.uf!=='string'||!brazilianStates.includes(data.uf))throw Error('Endereço incompleto.');
        if(state.busy)return;
        let preserved=false;
        Object.entries(fields).forEach(([name,key])=>{
          const field=form.elements[name];if(!field)return;
          if(field.value!==before[name]||(siteAddressRevisions.get(form)?.[name]||0)!==(revisions[name]||0)){preserved=true;return;}
          const value=typeof data[key]==='string'?data[key].trim():'';
          field.value=value.slice(0,field.maxLength>0?field.maxLength:500);
        });
        form.dataset.dirty='true';
        const incomplete=!form.elements.address.value||!form.elements.neighborhood.value;
        siteCepStatus(form,preserved?'Endereço consultado. Mantivemos os campos que você editou; confira e informe o número.':incomplete?'CEP encontrado. Complete a rua, o bairro e o número do estabelecimento.':'Endereço preenchido. Informe o número do estabelecimento.','found');
      }catch(error){if(active())siteCepStatus(form,'Não foi possível consultar o CEP agora. Você pode preencher o endereço manualmente.','unknown',true);}
      finally{if(state.siteCepRead===read){clearTimeout(state.siteCepTimeout);state.siteCepController=null;if(form.dataset.cepPending==='true')form.dataset.cepPending='false';}}
    },delay);
  }
  function syncSiteNumber(form){
    const input=form.elements.address_number,checked=form.elements.address_no_number?.checked;if(!input)return;
    input.disabled=!!checked;
    if(checked){input.dataset.previousNumber=input.value;input.value='';}
    else if(input.dataset.previousNumber!==undefined){input.value=input.dataset.previousNumber;delete input.dataset.previousNumber;}
  }
  function handleSiteFocusOut(event){
    if(state.mounted&&!state.busy&&siteCanEdit()&&event.target.matches?.('#osSiteForm [name=slug]'))finalizeSiteSlug(event.target);
  }
  function handleSiteCompositionEnd(event){if(event.target.closest?.('#osSiteForm'))handleInput(event);}
  function showSitePublication(actionName){
    const data=state.data.site,p=state.data.sitePublication;if(!data||!siteCanPublish())return;
    if(!siteDraftCurrent()){toast('Atualize o estado e confira o rascunho antes de alterar a publicação.',true);return;}
    if($('osSiteForm')?.dataset.dirty==='true'){toast('Salve as configurações antes de alterar a publicação.',true);return;}
    const enabled=actionName!=='unpublish-site',restore=actionName==='restore-site';
    if(enabled&&!restore&&p.ready!==true){toast('Confira as pendências antes de publicar.',true);return;}
    const titleText=!enabled?'Retirar site do ar':restore?'Reativar última publicação':sitePublicLink(data)?'Publicar alterações':'Publicar site';
    const description=!enabled?'O site deixará de aceitar acessos públicos. Seus agendamentos e configurações serão preservados.':restore?'Reativar a última versão publicada. As alterações do rascunho continuarão aguardando publicação.':'Publicar o rascunho salvo de '+(data.title||tenant()?.name)+' em '+location.origin+'/s/'+data.slug+'. Confira a prévia antes de confirmar.';
    const chooseDentalProcedures=enabled&&!restore&&dentalWorkspace()&&Array.isArray(p.dental_procedures);
    const dentalOptions=chooseDentalProcedures?'<fieldset class="os-form"><legend>Consultas disponíveis no site</legend>'+
      '<p class="os-help">Libere os procedimentos que a clínica aceita agendar como avaliação ou retorno.</p>'+
      p.dental_procedures.map(item=>'<label class="os-field"><span>'+esc(item.name)+'</span>'+
        '<select data-dental-public-procedure="'+esc(item.id)+'">'+
        [['','Não disponibilizar'],['evaluation','Avaliação'],['return','Retorno']].map(([value,label])=>
          '<option value="'+value+'"'+(item.purpose===value?' selected':'')+'>'+label+'</option>').join('')+
        '</select></label>').join('')+
      (!p.dental_procedures.length?'<p class="os-help">Cadastre um procedimento ativo e vincule um profissional para liberar o agendamento online.</p>':'')+'</fieldset>':'';
    showDialog('site-publication',titleText,'<p class="os-help">'+esc(description)+'</p><form class="os-form os-section-gap" data-os-form="site-publication">'+dentalOptions+'<div class="os-form-message" role="alert"></div><div class="os-form-actions">'+button('Voltar','close-dialog','os-outline')+button('Atualizar estado','site-refresh','os-outline os-small','refresh','hidden')+'<button type="submit" class="os-button">Confirmar</button></div></form>',{chooseDentalProcedures,publication:{expected_version:number(data.version),enabled,...(restore?{restore_previous:true}:{})},publicationSuccess:!enabled?'Site retirado do ar.':restore?'Última publicação reativada.':'Site publicado.'});
  }
  async function saveSitePublication(form,d){
    if(!siteCanPublish()||state.busy)return;const c=context(),error=form.querySelector('.os-form-message'),submit=form.querySelector('button[type=submit]'),label=$('osSitePublicationState'),oldLabel=label?.textContent;
    const payload={...d.publication};
    if(d.chooseDentalProcedures){
      payload.dental_procedures=[...form.querySelectorAll('[data-dental-public-procedure]')].filter(field=>field.value)
        .map(field=>({procedure_id:field.dataset.dentalPublicProcedure,purpose:field.value}));
      if(!payload.dental_procedures.length){
        error.textContent='Escolha pelo menos uma avaliação ou um retorno para publicar.';
        form.querySelector('[data-dental-public-procedure]')?.focus();
        return;
      }
    }
    markBusy(form,true);error.textContent='';submit.textContent=d.publication.enabled?(d.publication.restore_previous?'Reativando…':'Publicando…'):'Retirando do ar…';if(label)label.textContent=d.publication.enabled?'Publicando':'Retirando do ar';
    let ok=false;
    try{const result=await request(mgmt('/site/publication'),'POST',payload);if(!stillAccount(c)||state.dialog!==d)return;if(result?.published!==d.publication.enabled||!number(result.version))throw Error('Não foi possível confirmar o resultado. Atualize o estado antes de tentar novamente.');ok=true;toast(d.publicationSuccess);}
    catch(ex){if(stillAccount(c)&&state.dialog===d){error.textContent=ex.message||'Não foi possível alterar a publicação. Confira o estado antes de tentar novamente.';form.querySelector('[data-os-action="site-refresh"]').hidden=false;}}
    finally{if(stillAccount(c)){markBusy(form,false);if(label?.isConnected)label.textContent=oldLabel;if(ok){closeDialog();if(current(c))await open('site',{keepScroll:true});}else if(submit.isConnected)submit.textContent='Tentar novamente';}else state.busy=false;}
  }
  function sitePreviewLink(data,kind='os-outline'){const url=safePublicURL(data.preview_url);return url?'<a class="os-button '+kind+'" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+icon('external')+'Prévia</a>':'';}
  function siteAddressCard(data,embedded=false){return embedded?'<div id="osSitePublication" class="os-section-gap">'+sitePublicationContent(data,true)+'</div>':'<section id="osSitePublication" class="os-card os-site-address">'+sitePublicationContent(data)+'</section>'; }
  function renderSite(data){
    const tab=state.filters.siteTab||'dashboard',metrics=state.data.siteMetrics||{};
    let html='<div class="os-site-tabs"><div class="os-horizontal-tabs" role="tablist" aria-label="Meu site">'+[['dashboard','Painel'],['settings','Configurações']].map(([value,label])=>'<button type="button" role="tab" class="os-pill-tab" data-os-site-tab="'+value+'" aria-selected="'+(tab===value)+'">'+label+'</button>').join('')+'</div>'+button('Mais informações','site-information','os-ghost os-small','info')+'</div>';
    if(tab==='settings')html+=sitePreferencesForm(data);
    else{
      const daily=rows(metrics.daily),today=daily.find(item=>item.day===dateKey()),yesterday=daily.find(item=>item.day===shiftDay(dateKey(),-1));
      html+=siteAddressCard(data)+(state.data.siteMetricsError?'<section class="os-card os-site-metrics-error" role="status"><p>Os indicadores estão temporariamente indisponíveis. A edição e a publicação continuam disponíveis.</p>'+button('Consultar indicadores novamente','site-refresh','os-outline os-small','refresh')+'</section>':'<div class="os-site-metrics">'+metric('Acessos (30 dias)',number(metrics.visits),'globe','Hoje '+number(today?.visits)+' · ontem '+number(yesterday?.visits))+metric(metrics.clients_booked!=null?'Clientes que agendaram':'Acessos hoje',metrics.clients_booked!=null?number(metrics.clients_booked):number(today?.visits),'users',metrics.clients_booked!=null?'pelo site, 30 dias':'aberturas da página hoje')+metric('Agendamentos pelo site',number(metrics.site_bookings),'calendar','30 dias')+metric('Taxa de agendamento',number(metrics.conversion_percent).toLocaleString('pt-BR',{maximumFractionDigits:1,minimumFractionDigits:1})+'%','chart','agendamentos ÷ acessos')+'</div><section class="os-card"><div class="os-card-header"><h2>Visitas e agendamentos por dia</h2></div>'+siteMetricsChart(daily)+'<p class="os-help os-section-gap">Agendamentos confirmados pelo cliente no site público. As prévias e os agendamentos criados pela equipe não entram na contagem.</p></section>');
    }
    bodyHTML(html);
  }
  function siteMetricsChart(daily){
    const max=Math.max(1,...daily.flatMap(item=>[number(item.visits),number(item.bookings)])),height=210,width=840,left=34,bottom=30,plotWidth=width-left-14,plotHeight=height-bottom-12,x=index=>left+index/Math.max(1,daily.length-1)*plotWidth,y=value=>height-bottom-number(value)/max*plotHeight;
    let svg='<svg class="os-site-chart" viewBox="0 0 '+width+' '+height+'" role="img" aria-label="Visitas e agendamentos públicos nos últimos 30 dias">';
    for(let i=0;i<5;i++){const value=max*i/4,py=y(value);svg+='<line x1="'+left+'" y1="'+py+'" x2="'+(width-10)+'" y2="'+py+'" class="os-chart-grid"/><text x="'+(left-8)+'" y="'+(py+4)+'" text-anchor="end">'+(Number.isInteger(value)?value:value.toFixed(1))+'</text>';}
    [['visits','var(--os-primary)'],['bookings','var(--os-success)']].forEach(([key,color])=>{svg+='<polyline points="'+daily.map((item,index)=>x(index)+','+y(item[key])).join(' ')+'" fill="none" stroke="'+color+'" stroke-width="2.5"/>';daily.forEach((item,index)=>{if(number(item[key]))svg+='<circle cx="'+x(index)+'" cy="'+y(item[key])+'" r="3" fill="'+color+'"><title>'+esc(fmtDate(item.day)+': '+number(item[key])+' '+(key==='visits'?'acessos':'agendamentos'))+'</title></circle>';});});
    daily.forEach((item,index)=>{if(index%4===0||index===daily.length-1)svg+='<text x="'+x(index)+'" y="'+(height-8)+'" text-anchor="middle">'+esc(fmtDate(item.day).slice(0,5))+'</text>';});svg+='</svg>';
    return '<div class="os-chart-legend"><span><i style="background:var(--os-primary)"></i>Acessos</span><span><i style="background:var(--os-success)"></i>Agendamentos</span></div><div class="os-chart-scroll">'+svg+'</div>';
  }
  const SITE_AMENITIES = [{"name":"amenity_wifi","title":"Wi-Fi","description":"Conexão para clientes","icon":"wifi"},{"name":"amenity_parking","title":"Estacionamento","description":"Vagas para clientes","icon":"parking"},{"name":"amenity_accessibility","title":"Acessibilidade","description":"Acesso acessível","icon":"accessibility"},{"name":"amenity_children","title":"Atende crianças","description":"Atendimento infantil","icon":"children"}];
  const SITE_AMENITY_SVG = {"wifi":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M2 8.8a15.3 15.3 0 0 1 20 0\"/><path d=\"M5.3 12.3a10 10 0 0 1 13.4 0\"/><path d=\"M8.7 15.8a4.7 4.7 0 0 1 6.6 0\"/><circle cx=\"12\" cy=\"19.4\" r=\"1\" fill=\"currentColor\" stroke=\"none\"/></svg>","parking":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M5.4 11l1.5-4.8A2.2 2.2 0 0 1 9 4.7h6a2.2 2.2 0 0 1 2.1 1.5l1.5 4.8\"/><path d=\"M4.5 11h15a1.5 1.5 0 0 1 1.5 1.5V17H3v-4.5A1.5 1.5 0 0 1 4.5 11Z\"/><path d=\"M5.5 17v2.5h2V17M16.5 17v2.5h2V17\"/><circle cx=\"6.8\" cy=\"14.1\" r=\".9\" fill=\"currentColor\" stroke=\"none\"/><circle cx=\"17.2\" cy=\"14.1\" r=\".9\" fill=\"currentColor\" stroke=\"none\"/></svg>","accessibility":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"11.5\" cy=\"3.5\" r=\"1.45\"/><path d=\"M11.5 6.5V14h5l2.9 5.3\"/><path d=\"M11.5 9.6h5.5M8.4 11.6A6.8 6.8 0 1 0 16.5 20\"/></svg>","children":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"13.3\" r=\"7.7\"/><path d=\"M7 7.3A3.3 3.3 0 0 1 10 4c1.4 0 2.2.8 2.2 2.1M5 11.6a2.8 2.8 0 0 0 0 4.6M19 11.6a2.8 2.8 0 0 1 0 4.6\"/><path d=\"M9.1 12.6h.01M14.9 12.6h.01M9.5 16a3.6 3.6 0 0 0 5 0\"/></svg>"};
  function siteAmenityControls(data){
    return '<div class="os-site-amenities-grid">'+SITE_AMENITIES.map(item=>
      '<label class="os-check os-toggle os-site-amenity-option">'+
        '<span class="os-site-amenity-main">'+
          '<span class="os-site-amenity-icon" aria-hidden="true">'+SITE_AMENITY_SVG[item.icon]+'</span>'+
          '<span class="os-site-amenity-copy"><strong>'+esc(item.title)+'</strong><small>'+esc(item.description)+'</small></span>'+
        '</span>'+
        '<input type="checkbox" name="'+item.name+'" '+(data[item.name]===true?'checked':'')+' aria-label="Ativar '+esc(item.title)+' no site">'+
      '</label>').join('')+'</div>'+
      '<p class="os-help os-section-gap">Apenas as comodidades ativadas aparecem no site. Salve e publique as alterações para os clientes.</p>';
  }
  function siteSlugControls(data){
    const slug=data.slug||tenant()?.slug||'';
    return field('Link do site','slug','text',slug,'required minlength="3" maxlength="80" pattern="[a-z0-9]+(?:-[a-z0-9]+)*-?" autocapitalize="none" autocomplete="off" spellcheck="false" aria-describedby="osSiteSlugHelp osSiteSlugStatus"')+
      '<p id="osSiteSlugHelp" class="os-help os-section-gap">Digite o nome como preferir. Ajustamos maiúsculas, acentos e espaços automaticamente.</p>'+
      '<p class="os-site-slug-preview"><span>Prévia do link</span><strong id="osSiteSlugPreview">/s/'+esc(slug||'seu-negocio')+'</strong></p>'+
      '<p id="osSiteSlugStatus" class="os-help os-site-slug-status" role="status" aria-live="polite">A disponibilidade é verificada enquanto você digita.</p>'+
      '<div id="osSiteSlugSuggestions" class="os-site-slug-suggestions" hidden></div>'+
      (data.published?'<p class="os-help os-section-gap">O link publicado só muda quando você salvar e publicar as alterações.</p>':'')+siteAddressCard(data,true);
  }
  function siteLocationFields(data){
    return '<div class="os-form os-site-location">'+
      '<div>'+field('CEP','postal_code','text',data.postal_code||'','data-orion-field="postal-code" inputmode="numeric" autocomplete="postal-code" placeholder="00000-000" aria-describedby="osSiteCepStatus"')+
      '<p id="osSiteCepStatus" class="os-help os-site-cep-status" role="status" aria-live="polite">Digite o CEP para preencher o endereço automaticamente.</p>'+button('Consultar CEP novamente','site-cep-retry','os-ghost os-small','refresh','hidden')+'</div>'+
      field('Rua ou avenida','address','text',data.address||'','maxlength="500" autocomplete="address-line1"')+
      '<div class="os-form-grid"><div class="os-site-number-field">'+field('Número do estabelecimento','address_number','text',data.address_number||'','maxlength="30" placeholder="Ex.: 123 ou 123A" '+(data.address_no_number?'disabled':''))+checkField('Sem número','address_no_number',data.address_no_number===true)+'</div>'+
      field('Complemento (opcional)','address_complement','text',data.address_complement||'','maxlength="160" autocomplete="address-line2" placeholder="Sala, loja, andar…"')+'</div>'+
      field('Bairro','neighborhood','text',data.neighborhood||'','maxlength="120" autocomplete="address-level3"')+
      '<div class="os-form-grid">'+field('Cidade','city','text',data.city||'','maxlength="120" autocomplete="address-level2"')+
      selectField('Estado (UF)','state',[['','Selecione a UF'],...brazilianStates.map(uf=>[uf,uf])],data.state||'','autocomplete="address-level1"')+'</div>'+
      field('Link do Google Maps (opcional)','maps_url','url',data.maps_url||'','maxlength="2048" placeholder="https://maps.google.com/…"')+'</div>';
  }
  function sitePreferencesForm(data){
    const can=siteCanEdit(),section=(symbol,titleText,description,content)=>'<section class="os-card os-site-config-card"><div class="os-card-header"><span class="os-square-icon">'+icon(symbol)+'</span><div><h3>'+titleText+'</h3><p>'+description+'</p></div></div>'+content+'</section>',imageURL=(label,name,value)=>imageUploadField(label,name,value,name==='cover_url'?'cover':'logo');
    return '<form id="osSiteForm" class="os-form os-site-config" data-os-form="site" data-version="'+number(data.version)+'"><fieldset class="os-form" '+(can?'':'disabled')+'>'+section('globe','Como sua empresa aparece','Nome e contato que os clientes veem no site.','<div class="os-form-grid">'+field('Nome exibido','title','text',data.title||tenant()?.name||'','required maxlength="160"')+field('Telefone de contato (WhatsApp)','contact_phone','tel',data.contact_phone||'','maxlength="40" placeholder="(11) 91234-5678"')+'</div><p class="os-help os-section-gap">O telefone de contato é exibido publicamente.</p>')+section('link','Endereço do site','Escolha o link que você vai divulgar.',siteSlugControls(data))+section('edit','Identidade visual','Personalize a apresentação do seu negócio.','<div class="os-form-grid">'+imageURL('Logotipo','logo_url',data.logo_url)+imageURL('Imagem de capa','cover_url',data.cover_url)+'</div><div class="os-section-gap">'+colorField('Cor principal','theme_color',cleanColor(data.theme_color,'#2e7bf6'))+'</div><div class="os-section-gap">'+textField('Sobre a empresa','description',data.description||'','maxlength="5000"')+'</div>'+checkField('Mostrar os preços dos serviços','show_prices',data.show_prices!==false))+section('check','Comodidades','Mostre apenas o que seu negócio realmente oferece.',siteAmenityControls(data))+section('globe','Endereço & mapa','Comece pelo CEP e complete o número do estabelecimento.',siteLocationFields(data))+section('instagram','Redes sociais','Links públicos para seus canais de contato.','<div class="os-form-grid">'+field('WhatsApp (com DDD)','whatsapp_phone','tel',data.whatsapp_phone||'','maxlength="40"')+field('Instagram (usuário ou URL)','instagram_url','text',data.instagram_url||'','maxlength="2048" placeholder="@seunegocio"')+field('Facebook (usuário ou URL)','facebook_url','text',data.facebook_url||'','maxlength="2048"')+field('TikTok (usuário ou URL)','tiktok_url','text',data.tiktok_url||'','maxlength="2048"')+'</div><div class="os-section-gap">'+field('Já possui um site? Informe o link aqui.','external_url','url',data.external_url||'','maxlength="2048" placeholder="https://…"')+'</div>')+section('shield','Marca Orion na página','Opção indisponível no momento.','<div class="os-check os-toggle os-site-brand-locked"><span>Ocultar rodapé “Feito com Orion”</span><button type="button" class="os-site-brand-lock" disabled aria-label="Ocultar rodapé indisponível no momento">'+icon('lock')+'</button></div>')+'</fieldset><div class="os-form-message" role="alert"></div><div class="os-form-actions os-site-save"><p class="os-help">Salvar atualiza o rascunho. A publicação é feita separadamente.</p><button type="submit" class="os-button" '+(can?'':'disabled')+'>'+icon('check')+'Salvar configurações</button></div></form>';
  }
  function socialURL(value,network){const text=String(value||'').trim();if(!text)return null;if(/^https:\/\//i.test(text))return text;const username=text.replace(/^@/,'');if(!/^[A-Za-z0-9._-]+$/.test(username))throw Error('Informe um usuário ou um link HTTPS válido para '+network+'.');return network==='Instagram'?'https://instagram.com/'+username:network==='Facebook'?'https://facebook.com/'+username:'https://www.tiktok.com/@'+username;}
  const loyaltyTabs=[['ranking','Ranking'],['near','Perto do prêmio'],['coupons','Cupons'],['share','Divulgar'],['ideas','Ideias IA'],['settings','Configurar']];
  async function loadLoyalty(c){const f=state.filters,[data,services]=await Promise.all([request(mgmt('/loyalty')),request(apiPath('/services'))]);if(!current(c))return;Object.assign(state.data,{loyalty:data,services:rows(services)});
    if(['ranking','near'].includes(f.loyaltyTab))state.data.loyaltyRanking=await request(mgmt('/loyalty/ranking?'+query({near_reward:f.loyaltyTab==='near',limit:50,offset:f.loyaltyOffset})));
    else if(f.loyaltyTab==='coupons')state.data.loyaltyCoupons=await request(mgmt('/loyalty/coupons?'+query({status:f.couponStatus,limit:50,offset:f.loyaltyOffset})));
    else if(f.loyaltyTab==='share')state.data.site=await request(mgmt('/site'));
    else if(f.loyaltyTab==='ideas')state.data.aiStatus=await request(mgmt('/ai/status'));
    if(current(c))renderLoyalty(data);
  }
  function loyaltyPagination(data){const offset=state.filters.loyaltyOffset;if(number(data?.total)<=50)return '';return '<div class="os-pagination"><span>'+String(offset+1)+'–'+(offset+rows(data).length)+' de '+number(data.total)+'</span><div class="os-actions">'+button('Anterior','loyalty-prev','os-outline os-small','left',offset?'':'disabled')+button('Próxima','loyalty-next','os-outline os-small','chevron',offset+rows(data).length<number(data.total)?'':'disabled')+'</div></div>';}
  function renderLoyalty(data){const s=data.summary||{},tab=state.filters.loyaltyTab,rule=rows(data.rules).find(r=>r.active)||rows(data.rules)[0];
    let html='<div class="os-loyalty-metrics">'+metric('Clientes participando',s.customers,'users')+metric('Pontos emitidos',s.points_issued,'sparkles')+metric('Cupons gerados',s.coupons_generated,'gift')+metric('Cupons usados',s.coupons_used,'check')+metric('Taxa de resgate',number(s.redemption_rate_percent).toLocaleString('pt-BR')+'%','chart')+'</div><div class="os-horizontal-tabs os-loyalty-tabs" role="tablist" aria-label="Fidelização">'+loyaltyTabs.map(([v,l])=>'<button type="button" class="os-pill-tab" role="tab" data-os-loyalty-tab="'+v+'" aria-selected="'+(tab===v)+'">'+l+'</button>').join('')+'</div>';
    if(['ranking','near'].includes(tab)){const ranking=state.data.loyaltyRanking,list=rows(ranking);html+='<section class="os-card">'+(list.length?'<div class="os-card-header"><h2>'+(tab==='near'?'Perto do prêmio':'Ranking de pontos')+'</h2>'+button('Lançar pontos','loyalty-points','os-outline os-small','plus',writable()?'':'disabled')+'</div><div class="os-table-scroll"><table class="os-table"><thead><tr><th>Cliente</th><th>Pontos</th><th>Para o prêmio</th><th></th></tr></thead><tbody>'+list.map((customer,i)=>'<tr><td><div class="os-person"><span class="os-ranking-position">'+(state.filters.loyaltyOffset+i+1)+'</span><span class="os-avatar">'+esc(initials(customer.name))+'</span><div><strong>'+esc(customer.name)+'</strong><small>'+esc(customer.phone||'')+'</small></div></div></td><td><strong>'+number(customer.points)+'</strong></td><td>'+(customer.points_to_reward!=null?number(customer.points_to_reward)+' pontos':'Configure o programa')+(customer.progress_percent!=null?'<div class="os-progress"><span style="width:'+Math.min(100,Math.max(0,number(customer.progress_percent)))+'%"></span></div>':'')+'</td><td>'+(writable()&&rule?.active&&rule.reward_type!=='manual'&&number(customer.points)>=number(rule.reward_points)?button('Emitir cupom','issue-coupon','os-outline os-small','gift','data-customer="'+esc(customer.id)+'"'):'')+'</td></tr>').join('')+'</tbody></table></div>'+loyaltyPagination(ranking):'<p class="os-loyalty-empty">'+(tab==='near'?'Nenhum cliente está perto do prêmio ainda. Aqui aparecem clientes que já alcançaram 70% da meta.':'Ainda não há clientes com pontos acumulados. Assim que os atendimentos gerarem pontos, o ranking aparece aqui.')+'</p>')+'</section>';
    }else if(tab==='coupons'){const coupons=state.data.loyaltyCoupons;html+='<section class="os-card"><div class="os-card-header"><h2>Cupons de fidelidade</h2><select id="osCouponStatus" aria-label="Situação do cupom">'+[['all','Todos'],['available','Disponíveis'],['redeemed','Usados'],['expired','Expirados']].map(([v,l])=>'<option value="'+v+'"'+(state.filters.couponStatus===v?' selected':'')+'>'+l+'</option>').join('')+'</select></div>'+(rows(coupons).length?'<div class="os-cards-grid">'+rows(coupons).map(c=>'<article class="os-coupon"><div class="os-card-header"><strong>'+esc(c.code)+'</strong>'+badge(c.status)+'</div><h3>'+esc(c.customer_name)+'</h3><p>'+esc(c.description)+'</p><small>Válido até '+fmtDate(dateKey(new Date(c.expires_at)))+'</small><div class="os-item-commands"><button type="button" class="os-button os-ghost os-small" data-os-coupon-copy="'+esc(c.id)+'">'+icon('copy')+'Copiar código</button></div></article>').join('')+'</div>'+loyaltyPagination(coupons):'<p class="os-loyalty-empty">Nenhum cupom encontrado. Os cupons são gerados quando o cliente alcança a meta do programa.</p>')+'<p class="os-help" style="margin-top:16px">Para usar um cupom, selecione-o ao concluir o atendimento do cliente na Agenda.</p></section>';
    }else if(tab==='settings')html+=loyaltyConfiguration(rule);
    else if(tab==='share')html+=loyaltyShare(rule);
    else html+=loyaltyIdeas();
    bodyHTML(html);
  }
  function loyaltyConfiguration(record){const r=record||{},type=r.reward_type&&r.reward_type!=='manual'?r.reward_type:'percent',hasCustomStep=record&&number(r.spend_step_cents)!==100;return '<section class="os-card"><div class="os-card-header"><div><h2>Plano de fidelidade</h2><p>Cliente ganha pontos por atendimento; ao atingir a meta, ganha cupom automático.</p></div>'+badge(r.active?'active':'inactive')+'</div><form class="os-form" data-os-form="loyalty-inline" data-rule-id="'+esc(r.id||'')+'" data-version="'+number(r.version)+'" data-key="'+crypto.randomUUID()+'"><fieldset class="os-form" '+(writable()?'':'disabled')+'><div class="os-form-grid">'+field(hasCustomStep?'Pontos por faixa de valor':'Pontos por R$ gasto','points_per_step','number',['spend','both'].includes(r.earning_mode)?r.points_per_step:0,'min="0" max="10000" step="1" required')+field('Pontos por atendimento','points_per_visit','number',['visit','both'].includes(r.earning_mode)?r.points_per_visit:record?0:1,'min="0" max="10000" step="1" required')+(hasCustomStep?moneyField('Valor de cada faixa (R$)','spend_step','text',currencyInput(r.spend_step_cents),'required data-field-min="1" inputmode="decimal"'):'<input type="hidden" name="spend_step" value="1,00">')+field('Meta para gerar cupom','reward_points','number',r.reward_points||100,'min="1" max="1000000" required')+selectField('Tipo do cupom','reward_type',[['percent','Percentual (%)'],['fixed','Valor fixo (R$)'],['free_service','Serviço grátis']],type)+'<div id="osLoyaltyRewardValue" class="'+(type==='free_service'?'hidden':'')+'">'+field(type==='fixed'?'Valor do cupom (R$)':'Valor do cupom (%)','reward_value','text',type==='fixed'?currencyInput(r.reward_value_cents):r.reward_percent??10,(type==='free_service'?'disabled ':'required ')+numericAttributes(type,{min:type==='fixed'?1:0.01,max:type==='fixed'?1000000000:100}))+'</div><div id="osLoyaltyRewardService" class="'+(type!=='free_service'?'hidden':'')+'">'+selectField('Serviço do prêmio','reward_service_id',[['','Selecionar'],...(state.data.services||[]).filter(s=>s.active&&(!s.catalog_kind||s.catalog_kind==='base')).map(s=>[s.id,s.name])],r.reward_service_id||'',type==='free_service'?'required':'disabled')+'</div>'+field('Validade (dias)','reward_valid_days','number',r.reward_valid_days||30,'required min="1" max="3650"')+'</div>'+checkField('Programa ativo','active',r.active===true)+'<p class="os-help">Os pontos por valor gasto e por atendimento se somam. Cada conclusão pode gerar um cupom; os pontos que sobrarem ficam no saldo do cliente. Apenas um programa pode ficar ativo por vez.</p></fieldset><div class="os-form-message" role="alert"></div><div class="os-form-actions">'+button('Lançar pontos','loyalty-points','os-outline','plus',writable()?'':'disabled')+'<button class="os-button" type="submit" '+(writable()?'':'disabled')+'>Salvar configuração</button></div></form></section>';}
  function loyaltyShare(rule){const site=state.data.site||{},link=site.published?safePublicURL(site.public_url):'',message=rule?.active?'Programa de Fidelidade '+(tenant()?.name||'Orion')+'!\n\nA cada atendimento você acumula pontos. Ao chegar em '+number(rule.reward_points)+' pontos, ganha '+rule.reward_description+'.'+(link?'\n\nAgende agora: '+link:''):'';state.data.loyaltyShareText=message;return '<section class="os-card"><div class="os-card-header"><div><h2>Divulgue seu programa de fidelidade</h2><p>Explique o programa e compartilhe o link de agendamento com seus clientes.</p></div></div>'+(rule?.active?'<div class="os-field"><label>Link público da sua empresa</label>'+(link?'<div class="os-copy-field"><input readonly value="'+esc(link)+'" aria-label="Link público">'+button('Copiar','copy-site','os-outline os-small','copy')+'</div>':'<p class="os-help">Publique sua página em Meu site para incluir o link de agendamento.</p>')+'</div><div class="os-card-header" style="margin-top:24px"><h3>Mensagem pronta (WhatsApp / Instagram)</h3>'+button('Copiar texto','copy-loyalty-message','os-outline os-small','copy')+'</div><div class="os-marketing-output">'+esc(message)+'</div><div class="os-form-actions">'+button('Copiar para o Instagram','copy-loyalty-message','os-outline','copy')+'</div>':'<p class="os-loyalty-empty">Configure e ative seu programa para criar a mensagem de divulgação.</p>')+'</section>';}
  function loyaltyIdeas(){const status=state.data.aiStatus;return '<section class="os-card"><div class="os-card-header"><div><h2>Ideias IA para fidelizar</h2><p>Sugestões a partir do programa e dos resultados da sua empresa.</p></div>'+icon('sparkles')+'</div>'+aiAvailability(status)+'<form class="os-form" data-os-form="loyalty-ideas"><fieldset '+(aiReady(status)&&writable()?'':'disabled')+'>'+textField('O que você quer melhorar?','goal',state.data.loyaltyGoal||'','maxlength="1000" placeholder="Ex.: Incentivar uma segunda visita dos novos clientes"')+'</fieldset><div class="os-form-message" role="alert"></div><div class="os-form-actions"><button type="submit" class="os-button" '+(aiReady(status)&&writable()?'':'disabled')+'>'+icon('sparkles')+'Gerar ideias</button></div></form><div id="osLoyaltyIdeas">'+renderLoyaltyIdeasResult(state.data.loyaltyIdeasResult)+'</div></section>';}
  function renderLoyaltyIdeasResult(result){if(!result)return '';const output=result.output||{};return '<div class="os-ai-result"><p class="os-ai-answer">'+esc(output.diagnosis||'')+'</p><div class="os-cards-grid">'+rows(output.ideas).map((idea,index)=>'<article class="os-card"><h3>'+esc(idea.title)+'</h3><p class="os-help" style="margin:10px 0">'+esc(idea.description)+'</p><div class="os-marketing-output">'+esc(idea.message)+'</div><div class="os-form-actions"><button type="button" class="os-button os-ghost os-small" data-os-copy-loyalty-idea="'+index+'">'+icon('copy')+'Copiar mensagem</button></div></article>').join('')+'</div></div>';}
  async function showCompleteAppointment(appointment){
    if(!appointmentCan(appointment,'complete'))return;
    const c=context(),d=beginAppointmentSheet('complete-appointment','Finalizar atendimento','<div class="os-appointment-scroll">'+loading('Consultando cupons do cliente...')+'</div>',{record:appointment,appointmentId:appointment.id,action:'complete'});if(!d)return;
    try{const data=await request(mgmt('/loyalty/coupons?'+query({customer_id:appointment.customer_id,status:'available',limit:250})));if(!current(c)||state.dialog!==d)return;d.coupons=rows(data).filter(coupon=>coupon.reward_type!=='free_service'||rows(appointment.items).some(item=>item.service_id===coupon.reward_service_id));setAppointmentSheet('Finalizar atendimento',appointmentForm('complete-appointment',appointmentBrief(appointment)+
    (appointment.price_mode==='from'||variableItems(appointment.items)?
      '<section class="os-appointment-variable-price">'+
        '<h3>Definir valor final</h3><p>Este serviço foi agendado a partir de '+money(appointment.total_cents)+
        '. Informe o valor realmente combinado com o cliente; o sistema não registra a estimativa como receita.</p>'+
        moneyField('Valor final acordado (R$)','final_total','text','','required inputmode="decimal" placeholder="Ex.: 150,00"')+
      '</section>':'')+
    selectField('Cupom de fidelidade','coupon_id',[['','Sem cupom'],...d.coupons.map(coupon=>[coupon.id,coupon.code+' · '+coupon.description])],'')+'<div id="osCompleteSummary" class="os-summary"></div><p class="os-help">Finalizar registra o atendimento realizado, os pontos e a comissão conforme a configuração. Esta ação não registra o recebimento do valor no caixa.</p>','Finalizar atendimento'));updateCompletionSummary();$('osDialogTitle')?.focus();}
    catch(error){if(current(c)&&state.dialog===d){setAppointmentSheet('Finalizar atendimento','<div class="os-appointment-scroll"><div class="os-agenda-error" role="alert"><p>'+esc(error.message||'Não foi possível consultar os cupons.')+'</p>'+button('Consultar novamente','complete-appointment','os-outline','refresh')+button('Voltar aos detalhes','appointment-back','os-ghost')+'</div></div>');$('osDialogTitle')?.focus();}}
  }
  function updateCompletionSummary(){
    const d=state.dialog,form=$('osDialog')?.querySelector('form');
    if(d?.type!=='complete-appointment'||!form)return;
    const coupon=d.coupons.find(item=>item.id===form.elements.coupon_id.value),a=d.record,
      variable=a.price_mode==='from'||variableItems(a.items),
      supplied=form.elements.final_total?.value?.trim()||'';
    let total=number(a.total_cents),discount=0;
    if(variable){
      if(!supplied){
        $('osCompleteSummary').innerHTML='<p class="os-help">Valor mínimo estimado: '+money(total)+
          '. Informe o valor final para calcular a comissão e os descontos.</p>';
        return;
      }
      try{total=cents(supplied);}catch{
        $('osCompleteSummary').innerHTML='<p class="os-help">Informe um valor final válido.</p>';
        return;
      }
      if(total<number(a.total_cents)){
        $('osCompleteSummary').innerHTML='<p class="os-help">O valor final não pode ser inferior ao mínimo do agendamento: '+money(a.total_cents)+'.</p>';
        return;
      }
    }
    if(coupon){
      if(coupon.reward_type==='percent')discount=Math.floor((total*Math.round(number(coupon.reward_percent)*100)+5000)/10000);
      else if(coupon.reward_type==='fixed')discount=Math.min(total,number(coupon.reward_value_cents));
      else discount=Math.min(total,(a.items||[]).filter(i=>i.service_id===coupon.reward_service_id)
        .reduce((n,i)=>n+number(i.price_snapshot_cents),0));
    }
    $('osCompleteSummary').innerHTML='<div class="os-summary-row"><span>Valor dos serviços</span><strong>'+money(total)+'</strong></div>'+
      '<div class="os-summary-row"><span>Desconto do cupom</span><strong>− '+money(discount)+'</strong></div>'+
      '<div class="os-summary-row os-total"><span>Total do atendimento</span><strong>'+money(Math.max(0,total-discount))+'</strong></div>';
  }
  const consultantPrompts=['Como posso aumentar o retorno dos clientes?','Quais serviços merecem mais atenção?','Como está o desempenho da minha equipe?','Quais são as prioridades do meu negócio hoje?'];
  function renderConsultor(){const messages=state.data.consultorMessages||[],ready=aiReady(state.data.aiStatus)&&writable();let html='<section class="os-consultor-card"><div class="os-consultor-heading"><span class="os-consultor-avatar">'+icon('bot')+'</span><div><h2>Consultor Orion</h2><p>Uma conversa sobre os resultados e as oportunidades da sua empresa.</p></div>'+button('Nova conversa','consultor-reset','os-ghost os-small','plus')+'</div>'+aiAvailability(state.data.aiStatus)+'<div id="osConsultorMessages" class="os-consultor-messages" role="log" aria-live="polite">';if(!messages.length)html+='<div class="os-consultor-welcome"><span class="os-square-icon">'+icon('sparkles')+'</span><h3>Como posso ajudar seu negócio hoje?</h3><p>Faça uma pergunta sobre seus resultados ou escolha uma sugestão.</p><div class="os-consultor-prompts">'+consultantPrompts.map((prompt,i)=>'<button type="button" data-os-consultor-prompt="'+i+'" '+(ready?'':'disabled')+'>'+esc(prompt)+icon('arrow')+'</button>').join('')+'</div></div>';else html+=messages.map(message=>'<article class="os-consultor-message os-message-'+message.role+'"><span class="os-message-author">'+(message.role==='user'?'Você':'Consultor Orion')+'</span><div class="os-ai-answer">'+esc(message.content)+'</div>'+rows(message.actions).map(action=>'<div class="os-ai-action"><strong>'+esc(action.title)+'</strong><p>'+esc(action.description)+'</p>'+(appPages.has(action.page)?routeButton('Abrir '+routeNames[routeAliases.get(action.page)||action.page],action.page,'os-outline os-small','arrow'):'')+'</div>').join('')+renderAISources(message.sources)+'</article>').join('');html+='</div><form class="os-consultor-form" data-os-form="ai-consultant"><label class="os-sr-only" for="osConsultorQuestion">Sua pergunta</label><textarea id="osConsultorQuestion" name="question" rows="2" required minlength="3" maxlength="2000" placeholder="Pergunte sobre seu negócio…" '+(ready?'':'disabled')+'></textarea><button type="submit" class="os-button" '+(ready?'':'disabled')+' aria-label="Enviar pergunta ao Consultor IA">'+icon('arrow')+'</button><div class="os-form-message" role="alert"></div></form><p class="os-help os-consultor-note">As sugestões usam dados agregados da empresa. Revise as recomendações antes de tomar decisões.</p></section>';bodyHTML(html);$('osConsultorMessages')?.scrollTo({top:$('osConsultorMessages').scrollHeight,behavior:'smooth'});}
  async function generateAI(form,path,payload,apply){if(!aiReady(state.data.aiStatus)||!writable()||state.busy)return;const c=context();markBusy(form,true);const error=form.querySelector('.os-form-message');if(error)error.textContent='';const submit=form.querySelector('button[type=submit]'),oldText=submit?.innerHTML;if(submit)submit.innerHTML='<span class="os-spinner"></span> Gerando…';try{const result=await request(mgmt(path),'POST',payload);if(!stillAccount(c))return;try{state.data.aiStatus=await request(mgmt('/ai/status'));}catch{state.data.aiStatus=null;}if(!current(c))return;markBusy(form,false);apply(result);}catch(ex){if(stillAccount(c)&&error)error.textContent=ex.message||'Não foi possível gerar a resposta.';}finally{if(stillAccount(c)){markBusy(form,false);if(submit?.isConnected)submit.innerHTML=oldText;}else state.busy=false;}}
  async function loadPlan(c){
    try{
      const data=await request(mgmt('/plan-overview'));
      if(!current(c))return;
      state.data.plan=data;
      renderPlan(data);
    }catch(error){
      if(!current(c))return;
      if([403,404].includes(error.status))bodyHTML('<div class="os-card">'+empty('credit','Assinatura indisponível','Não foi possível consultar os planos desta empresa.')+'</div>');
      else throw error;
    }
  }
  function renderPlan(data){
    bodyHTML('');
    const root=$('osPageBody');
    if(!window.OrionPlans){root.innerHTML=errorHTML(new Error('Atualize a página para carregar a nova aba Plano.'));return;}
    const currentTenant=tenant();
    const ctx={
      request:(suffix,method='GET',payload)=>request(mgmt(suffix),method,payload),
      adminRequest:(path,method='GET',payload)=>request(path,method,payload),
      user:state.bridge.user,
      tenant:currentTenant,
      canManage:writable(true),
      canPurchase:()=>platformWorkspace()||permitted('plan.manage')&&state.entitlements?.manual_assignment?.active!==true,
      isAdmin:state.bridge.user?.role==='admin'
    };
    window.OrionPlans.mount(root,data,ctx);
  }
  const siteRequestsPath='/api/v1/admin/sales-requests';
  const siteRequestStatuses={new:'Nova',contacted:'Contatada',closed:'Encerrada'};
  const siteRequestIntents={trial:'Teste de 3 dias',essencial:'Plano Essencial',profissional:'Plano Profissional',escala:'Plano Escala',contact:'Contato comercial'};
  const siteRequestSegments={barbearia:'Barbearia',estetica:'Estética e beleza',odontologia:'Odontologia',restaurante:'Restaurante',fitness:'Fitness',outro:'Outro negócio'};
  function siteRequestDate(value){
    if(!value)return 'Não informada';
    try{return new Intl.DateTimeFormat('pt-BR',{timeZone:'America/Sao_Paulo',dateStyle:'short',timeStyle:'short'}).format(new Date(value));}catch{return 'Não informada';}
  }
  async function loadSiteRequests(c){
    if(!canManageSiteRequests()||!current(c))return;
    state.data.siteRequestsLoading=true;state.data.siteRequestsError=null;renderSettings();
    const f=state.filters,fetchPage=()=>request(siteRequestsPath+'?'+query({status:f.siteRequestStatus,intent:f.siteRequestIntent,q:f.siteRequestQuery,limit:25,offset:f.siteRequestOffset}));
    try{
      let data=await fetchPage();
      if(!current(c)||!canManageSiteRequests())return;
      if(!data||!Array.isArray(data.items)||!Number.isInteger(data.total)||data.total<0)throw Error('A resposta do servidor não contém uma lista de solicitações válida.');
      if(data.total>0&&number(data.offset)>=data.total&&!data.items.length){
        f.siteRequestOffset=Math.floor((data.total-1)/25)*25;data=await fetchPage();
        if(!current(c)||!canManageSiteRequests())return;
        if(!data||!Array.isArray(data.items)||!Number.isInteger(data.total)||data.total<0)throw Error('A resposta do servidor não contém uma lista de solicitações válida.');
      }
      if(data.total===0)f.siteRequestOffset=0;
      state.data.siteRequests=data;
    }catch(error){
      if(!current(c)||!canManageSiteRequests())return;
      state.data.siteRequests=null;state.data.siteRequestsError=error;
    }finally{
      if(current(c)&&canManageSiteRequests()){state.data.siteRequestsLoading=false;renderSettings();}
    }
  }
  function renderSiteRequests(){
    if(!canManageSiteRequests())return '';
    const f=state.filters,data=state.data.siteRequests,busy=state.data.siteRequestsLoading,error=state.data.siteRequestsError;
    const counts=data?.counts,items=rows(data),total=Math.max(0,number(data?.total)),offset=Math.max(0,number(data?.offset)),limit=Math.max(1,number(data?.limit)||25),canUpdate=data?.access?.can_update===true;
    const totals=!busy&&counts?'<dl class="os-site-request-counts" aria-label="Contagem geral de todas as solicitações">'+[['all','Total'],['new','Novas'],['contacted','Contatadas'],['closed','Encerradas']].map(([key,label])=>'<div><dt>'+label+'</dt><dd>'+number(counts[key]).toLocaleString('pt-BR')+'</dd></div>').join('')+'</dl><p class="os-help">Contagem geral, independente dos filtros abaixo.</p>':'';
    const filters='<form id="osSiteRequestFilters" class="os-site-request-filters"><div class="os-field os-site-request-search"><label for="osSiteRequestQuery">Buscar solicitações</label><input id="osSiteRequestQuery" name="q" type="search" maxlength="120" placeholder="Nome, e-mail, telefone ou empresa" value="'+esc(f.siteRequestQuery)+'"></div><div class="os-field"><label for="osSiteRequestStatus">Situação</label><select id="osSiteRequestStatus" name="status">'+[['all','Todas'],['new','Novas'],['contacted','Contatadas'],['closed','Encerradas']].map(([value,label])=>'<option value="'+value+'"'+(f.siteRequestStatus===value?' selected':'')+'>'+label+'</option>').join('')+'</select></div><div class="os-field"><label for="osSiteRequestIntent">Interesse</label><select id="osSiteRequestIntent" name="intent">'+[['all','Todos'],...Object.entries(siteRequestIntents)].map(([value,label])=>'<option value="'+value+'"'+(f.siteRequestIntent===value?' selected':'')+'>'+label+'</option>').join('')+'</select></div><button type="submit" class="os-button os-outline">Buscar</button></form>';
    let results='';
    if(busy)results=loading('Carregando solicitações do site…');
    else if(error)results='<div class="os-notice os-error" role="alert">'+icon('info')+'<div><strong>Não foi possível consultar as solicitações.</strong><p>'+esc(error.message||'Tente novamente em instantes.')+'</p></div>'+button('Tentar novamente','site-requests-refresh','os-outline os-small','refresh')+'</div>';
    else if(data){
      results='<div class="os-site-request-results"><p role="status">'+total.toLocaleString('pt-BR')+' '+(total===1?'solicitação encontrada':'solicitações encontradas')+'</p><small>Datas e horários de Brasília</small></div>';
      if(items.length){
        results+='<div class="os-site-request-list">'+items.map(item=>{
          const name=typeof item.name==='string'?item.name:'Nome não informado',status=siteRequestStatuses[item.status]||'Não informada',intent=siteRequestIntents[item.intent]||'Não informado',segment=siteRequestSegments[item.segment]||'Não informado';
          const copyField=(kind,label,value)=>'<div class="os-site-request-contact"><span><small>'+label+'</small><strong>'+esc(typeof value==='string'&&value?value:'Não informado')+'</strong></span>'+(typeof value==='string'&&value?'<button type="button" class="os-icon-button" data-os-site-request-copy="'+kind+'" data-request-id="'+esc(item.id)+'" aria-label="Copiar '+label+' de '+esc(name)+'">'+icon('copy')+'</button>':'')+'</div>';
          const commandAttributes='data-request-id="'+esc(item.id)+'"'+(state.data.siteRequestSaving?' disabled':'');
          const commands=canUpdate?'<div class="os-actions">'+(item.status!=='contacted'?button('Marcar como contatada','site-request-status','','check',commandAttributes+' data-status="contacted"'):'')+(item.status!=='closed'?button('Encerrar','site-request-status','os-outline','',commandAttributes+' data-status="closed"'):'')+(item.status!=='new'?button('Voltar para nova','site-request-status','os-ghost','',commandAttributes+' data-status="new"'):'')+'</div>':'';
          return '<details class="os-site-request" data-site-request="'+esc(item.id)+'"><summary><span class="os-site-request-person"><strong>'+esc(name)+'</strong><small>'+esc(item.business_name||segment)+'</small></span><span class="os-site-request-intent">'+intent+'</span><span class="os-site-request-state">'+badge(item.status==='new'?'pending':item.status==='contacted'?'completed':'archived',status)+'<time datetime="'+esc(item.created_at)+'">'+siteRequestDate(item.created_at)+'</time></span>'+icon('down')+'</summary><div class="os-site-request-details"><div>'+copyField('email','E-mail',item.email)+copyField('phone','WhatsApp',item.phone)+'</div><dl class="os-site-request-interest"><div><dt>Negócio</dt><dd>'+esc(item.business_name||'Não informado')+'</dd></div><div><dt>Segmento</dt><dd>'+segment+'</dd></div><div><dt>Interesse</dt><dd>'+intent+'</dd></div></dl></div><footer class="os-site-request-footer"><div><p>Atualizada em '+siteRequestDate(item.updated_at||item.created_at)+'</p>'+(item.contacted_at?'<p>Contato registrado em '+siteRequestDate(item.contacted_at)+'</p>':'')+'</div>'+commands+'</footer></details>';
        }).join('')+'</div><div class="os-pagination os-site-request-pagination"><span>'+Math.min(offset+1,total)+' a '+Math.min(offset+items.length,total)+' de '+total.toLocaleString('pt-BR')+'</span><div class="os-actions">'+button('Anterior','site-requests-prev','os-outline os-small','left',offset>0?'':'disabled')+button('Próxima','site-requests-next','os-outline os-small','chevron',offset+limit<total?'':'disabled')+'</div></div>';
      }else results+=empty('mail',f.siteRequestQuery||f.siteRequestStatus!=='all'||f.siteRequestIntent!=='all'?'Nenhuma solicitação neste filtro':'Nenhuma solicitação recebida',f.siteRequestQuery||f.siteRequestStatus!=='all'||f.siteRequestIntent!=='all'?'Altere a busca, a situação ou o interesse para consultar outros contatos.':'As solicitações enviadas pelo formulário do site Orion aparecerão aqui.');
    }
    return '<section class="os-card os-site-requests" aria-label="Solicitações do site"><header class="os-site-requests-heading"><div><h2>Solicitações do site</h2><p>Contatos recebidos pelo site do Orion, disponíveis para a administração.</p></div>'+button('Atualizar','site-requests-refresh','os-outline os-small','refresh',busy?'disabled':'')+'</header>'+totals+filters+'<div aria-busy="'+Boolean(busy)+'">'+results+'</div><p class="os-site-request-note">Alterar a situação registra o acompanhamento interno. O teste é ativado pela equipe após contato com o interessado.</p></section>';
  }
  async function applySiteRequestFilters(form){
    if(!state.mounted||state.busy||!canManageSiteRequests()||state.route!=='configuracoes'||state.filters.settingsTab!=='site-requests'||!form.reportValidity())return;
    const values=getValues(form);
    state.filters.siteRequestStatus=Object.hasOwn(siteRequestStatuses,values.status)?values.status:'all';
    state.filters.siteRequestIntent=Object.hasOwn(siteRequestIntents,values.intent)?values.intent:'all';
    state.filters.siteRequestQuery=String(values.q||'').trim();state.filters.siteRequestOffset=0;
    await open('configuracoes',{keepScroll:true});
  }
  async function updateSiteRequestStatus(element){
    if(!canManageSiteRequests()||state.data.siteRequests?.access?.can_update!==true||state.data.siteRequestSaving||state.route!=='configuracoes'||state.filters.settingsTab!=='site-requests')return;
    const item=rows(state.data.siteRequests).find(item=>item.id===element.dataset.requestId),status=element.dataset.status;
    if(!item||!Object.hasOwn(siteRequestStatuses,status)||status===item.status)return;
    const c=context(),data=state.data;data.siteRequestSaving=item.id;
    document.querySelectorAll('.os-site-requests [data-os-action="site-request-status"]').forEach(button=>button.disabled=true);element.textContent='Salvando…';
    try{
      await request(siteRequestsPath+'/'+encodeURIComponent(item.id),'PATCH',{status,expected_version:item.version});
      if(stillAccount(c))toast('Situação da solicitação atualizada.');
    }catch(error){
      if(stillAccount(c))toast(error.message||'Não foi possível atualizar a solicitação.',true);
    }finally{
      data.siteRequestSaving=null;
      if(stillAccount(c)&&state.route==='configuracoes'&&state.filters.settingsTab==='site-requests')await open('configuracoes',{keepScroll:true});
    }
  }
  const settingsSections=[['finance','wallet','Financeiro','Recebimentos de atendimentos'],['general','settings','Negócio','Dados operacionais e fiscais'],['hours','clock','Horários','Jornada de trabalho da equipe'],['dental-chairs','tooth','Cadeiras','Consultórios e cadeiras da clínica'],['dental-intake','book','Anamnese','Modelos de perguntas para a clínica'],['dental-sales-stages','layers','Etapas de vendas','Organização do funil da clínica'],['site-requests','mail','Solicitações do site','Contatos e testes solicitados'],['appearance','sun','Aparência','Tema e visual do painel'],['ai','sparkles','Uso de IA','Gerações e limite diário'],['notifications','bell','Notificações','Avisos de agendamentos'],['whatsapp','phone','WhatsApp por empresa','Conexão e atendimento'],['calendar','calendar','Google Agenda','Sincronização dos horários'],['account','shield','Minha conta','Dados de acesso ao Orion']];
  async function loadSettings(c){
    if(!settingsTabAllowed(state.filters.settingsTab))state.filters.settingsTab=personalAccount()?(settingsSections.find(([key])=>!personalSettingsTab(key)&&settingsTabAllowed(key))?.[0]||'general'):'account';
    // Old bookmarks and persisted settings must not reopen the retired
    // Administration section, regardless of account role.
    if(state.filters.settingsTab==='administration')
      state.filters.settingsTab='general';
    if(state.filters.settingsTab==='site-requests'){
      if(canManageSiteRequests()){await loadSiteRequests(c);return;}
      state.filters.settingsTab='general';
    }
    if(!tenant()){renderSettings();return;}
    const tab=state.filters.settingsTab;
    if(tab==='general'){const data=await request(mgmt('/preferences'));if(!current(c))return;state.data.preferences=data;}
    if(tab==='dental-sales-stages'){
      const result=await request(apiPath('/dental/sales/stages'));
      if(!current(c)||state.filters.settingsTab!==tab||!dentalSettingsAllowed())return;
      if(!Array.isArray(result?.items)||!result.items.length||result.items.some(stage=>
        typeof stage.id!=='string'||typeof stage.name!=='string'||typeof stage.custom!=='boolean'))
        throw Error('Não foi possível carregar as etapas de vendas.');
      state.data.dentalSalesStages=result.items;
    }
    if(['dental-chairs','dental-intake'].includes(tab)){
      const chairs=tab==='dental-chairs';
      const data=await request(apiPath(chairs?'/dental/chair-settings':'/dental/intake-templates'));
      if(!current(c)||state.filters.settingsTab!==tab||!dentalSettingsAllowed())return;
      state.data[chairs?'dentalChairs':'dentalIntakes']=rows(data);
    }
    if(tab==='finance'){const data=await request(mgmt('/finance/receipts/settings'));if(!current(c))return;state.data.receiptSettings=data;}
    if(tab==='hours'){
      const needsBlocks=appLayoutEnabled()&&state.filters.appHoursView==='blocks';
      const [professionals,hours,breaks,blocks,timeOff]=await Promise.all([request(apiPath('/professionals')),request(apiPath('/working_hours')),request(apiPath('/working_breaks')),
        needsBlocks?request(apiPath('/schedule_blocks')):Promise.resolve([]),needsBlocks?request(apiPath('/time_off')):Promise.resolve([])]);
      if(!current(c))return;
      Object.assign(state.data,{professionals:rows(professionals),workingHours:rows(hours),workingBreaks:rows(breaks),
        ...(needsBlocks?{scheduleBlocks:rows(blocks),timeOff:rows(timeOff)}:{})});
      if(!state.data.professionals.some(p=>p.id===state.filters.hoursProfessional))state.filters.hoursProfessional=state.data.professionals[0]?.id||'';
      if(state.filters.hoursProfessional)await loadSettingsStartPolicies(state.filters.hoursProfessional,c);
    }
    if(tab==='ai'&&!permitted('marketing.ai')&&!permitted('consultant.ai')){state.filters.settingsTab='general';}
    if(tab==='ai'&&(permitted('marketing.ai')||permitted('consultant.ai'))){const [status,history]=await Promise.all([request(mgmt('/ai/status')),request(mgmt('/ai/history'))]);if(!current(c))return;Object.assign(state.data,{aiStatus:status,aiHistory:history});}
    if(current(c))renderSettings();
  }
  function appearancePanel(){
    const tab='appearance';let panel='';
    if(tab==='appearance')panel='<section class="os-card"><div class="os-card-header"><div><h2>Aparência</h2><p>Escolha como o painel será exibido neste dispositivo.</p></div></div><div class="os-appearance-options">'+[['light','sun','Claro','Painel claro, com fundo suave.'],['dark','moon','Escuro','Painel escuro, com menos luminosidade.'],['auto','monitor','Sistema','Acompanha a aparência do dispositivo.']].map(([value,symbol,label,description])=>'<button type="button" class="os-appearance-option" data-os-theme="'+value+'" aria-pressed="'+((document.documentElement.dataset.themePreference||'auto')===value)+'"><span class="os-theme-preview os-preview-'+value+'"><i></i><span><b></b><em></em><em></em><em></em></span></span><span class="os-theme-caption">'+icon(symbol)+'<strong>'+label+'</strong></span><small>'+description+'</small></button>').join('')+'</div></section>';
    if(tab==='appearance'&&appLayoutEligible())panel+='<section class="os-card os-section-gap"><div class="os-card-header"><div><h2>Layout de navegação</h2><p>Escolha como deseja usar o Orion neste navegador.</p></div></div><div class="os-app-layout-choices">'+
      [['classic','menu','Clássico','Menu lateral, como você já utiliza.'],['app','home','Aplicativo','Cinco atalhos e demais funções em Perfil.']].map(([value,symbol,label,description])=>
        '<button type="button" class="os-app-layout-option" data-os-layout="'+value+'" aria-pressed="'+(state.layoutMode===value)+'"><span class="os-app-layout-preview os-app-layout-preview-'+value+'"><i></i><b></b><b></b><b></b></span><span class="os-theme-caption">'+icon(symbol)+'<strong>'+label+'</strong></span><small>'+description+'</small></button>').join('')+'</div></section>';
    if(tab==='appearance'&&appLayoutEligible())panel+=appShortcutEditor();
    return panel;
  }
  function renderSettings(){
    if(personalAccount()&&!businessSettingsAvailable()){accountSection('profile');return;}
    const t=tenant(),isAdmin=['support','admin'].includes(state.bridge.user?.role),
      sections=settingsSections.filter(([key])=>subscriptionWorkspace()||affiliateWorkspace()?['appearance','account'].includes(key):key==='account'||key==='appearance'||key==='finance'&&permitted('finance.basic')||key==='general'&&(permitted('business.setup')||permitted('settings.manage'))||key==='site-requests'&&isAdmin||key==='ai'&&(permitted('marketing.ai')||permitted('consultant.ai'))||key==='hours'&&permitted('agenda.manage')||key==='calendar'&&permitted('calendar.manage')||['dental-chairs','dental-intake','dental-sales-stages'].includes(key)&&dentalSettingsAllowed()||key==='notifications'&&permitted('notifications.basic')||key==='whatsapp'&&permitted('conversations.manual')).filter(([key])=>!personalAccount()||!personalSettingsTab(key)),
      tab=sections.some(item=>item[0]===state.filters.settingsTab)?state.filters.settingsTab:sections[0]?.[0]||'general',
      definition=sections.find(item=>item[0]===tab)||sections[0];let panel='';
    if(tab==='finance')panel=receiptSettingsForm(state.data.receiptSettings);
    if(tab==='site-requests')panel=renderSiteRequests();
    if(tab==='general')panel=t?businessPreferencesForm(state.data.preferences):'<section class="os-card">'+empty('users','Empresa indisponível','Confirme o acesso à sua empresa para consultar as preferências.')+'</section>';
    if(tab==='hours')panel=settingsHours();
    if(tab==='dental-chairs')panel=renderDentalChairSettings();
    if(tab==='dental-intake')panel=renderDentalIntakeSettings();
    if(tab==='dental-sales-stages')panel=renderDentalSalesStages();
    if(tab==='calendar')panel='<section class="os-card"><div class="os-card-header"><div><h2>Google Agenda</h2><p>Sincronize os agendamentos com a agenda do seu negócio.</p></div></div><div id="osGoogleStatus">'+loading('Consultando integração…')+'</div></section>';
    if(tab==='whatsapp')panel='<section id="osManagedChannels"></section>';
    if(tab==='appearance')panel=appearancePanel();
    if(tab==='ai'){const status=state.data.aiStatus;panel='<section class="os-card"><div class="os-card-header"><div><h2>Uso de IA</h2><p>Consulte suas gerações e a disponibilidade de hoje.</p></div></div>'+aiAvailability(status)+'<div class="os-stats">'+[[status?.used_today,'Utilizadas'],[status?.remaining_today,'Disponíveis'],[status?.daily_limit,'Limite diário']].map(([value,label])=>'<div class="os-stat"><strong>'+(status?number(value):'—')+'</strong><small>'+label+'</small></div>').join('')+'</div><p class="os-help os-section-gap">O limite é compartilhado pelas ferramentas de IA desta empresa e é renovado à meia-noite UTC. Consultar esta tela não consome gerações.</p><div class="os-form-actions">'+routeButton('Criar campanha','marketing','os-outline','sparkles')+routeButton('Conversar com o consultor','consultor','','bot')+'</div></section>';}
    if(tab==='notifications')panel='<section class="os-card"><div class="os-card-header"><div><h2>Notificações</h2><p>Acompanhe as mudanças nos agendamentos.</p></div>'+icon('bell')+'</div><p class="os-help">Confirmações, reagendamentos, cancelamentos, conclusões e ausências aparecem no sino do painel. A marcação de leitura é individual para cada conta.</p><div class="os-form-actions">'+button('Ver notificações','notifications','','bell',t?'':'disabled')+'</div></section><section class="os-card os-section-gap"><h3>Notificações no aplicativo</h3>'+ (state.bridge.user?.role==='admin'&&!state.bridge.user?.maintenance?.active?'<div id="orionPwaPushHost"></div>':'<p class="os-help">Em teste na conta de administrador. O sino do painel continua disponível.</p>')+'</section>';
    if(tab==='account')panel='<section class="os-card"><div class="os-card-header"><div><h2>Minha conta</h2><p>Seu acesso ao Orion.</p></div></div><div class="os-summary-row"><span>Nome</span><strong>'+esc(state.bridge.user?.name||$('sidebarAccountName')?.textContent||'Administrador')+'</strong></div><div class="os-summary-row"><span>E-mail</span><strong>'+esc(state.bridge.user?.email||'—')+'</strong></div><div class="os-summary-row"><span>Acesso</span><strong>'+esc(['support','admin'].includes(state.bridge.user?.role)?'Administração':t?.role==='viewer'?'Leitor':t?.role==='editor'?'Editor':'Proprietário')+'</strong></div><div class="os-form-actions">'+(!['support','admin'].includes(state.bridge.user?.role)?routeButton('Ver minha conta','member','os-outline','edit'):'')+button('Sair da conta','logout','os-outline','logout')+'</div></section>';
    if(tab==='hours'&&appLayoutEnabled()){bodyHTML(appHoursView());return;}
    bodyHTML('<div class="os-settings-mobile"><label class="os-sr-only" for="osSettingsSection">Seção de configurações</label><select id="osSettingsSection">'+sections.map(([value,,label])=>'<option value="'+value+'"'+(tab===value?' selected':'')+'>'+label+'</option>').join('')+'</select></div><div class="os-settings-layout"><nav class="os-settings-menu" aria-label="Seções de configurações">'+sections.map(([value,symbol,label,description])=>'<button type="button" data-os-settings="'+value+'" aria-current="'+(tab===value)+'"><span class="os-settings-icon">'+icon(symbol)+'</span><span><strong>'+label+'</strong><small>'+description+'</small></span></button>').join('')+'</nav><section class="os-settings-panel"><div class="os-settings-section-heading"><h2>'+definition[2]+'</h2><p>'+definition[3]+'</p></div>'+panel+'</section></div>');
    if(tab==='notifications'&&t){const host=document.createElement('div');document.querySelector('.os-settings-panel')?.append(host);void window.OrionAppointmentCommunications?.mount({host,request,tenantId:state.tenantId,canWrite:isAdmin||t.role==='owner',canFeature:permitted});}
    if(tab==='notifications'&&state.bridge.user?.role==='admin'&&!state.bridge.user?.maintenance?.active){
      const pushHost=document.getElementById('orionPwaPushHost');
      if(pushHost)void window.OrionPWA?.mount(pushHost,state.bridge.request);
    }
    if(tab==='calendar'&&t)void loadGoogle();
    if(tab==='whatsapp'&&t)window.OrionChannels?.mount({host:$('osManagedChannels'),request,tenantId:state.tenantId});
  }
  function dentalSalesPeriodForm(){
    const {dentalSalesStart:start,dentalSalesEnd:end}=state.filters;
    const selected=start&&end?(start===end?fmtDate(start):fmtDate(start)+' a '+fmtDate(end)):
      start?'A partir de '+fmtDate(start):end?'Até '+fmtDate(end):'';
    return '<details class="os-card os-dental-sales-period"'+(selected?' open':'')+'>'+
      '<summary>'+icon('calendar')+'<span>Período de criação'+
      (selected?'<small>'+esc(selected)+'</small>':'')+'</span></summary><form id="osDentalSalesPeriod">'+
      '<div class="os-form-grid">'+field('De','sales_start','date',start)+field('Até','sales_end','date',end)+'</div>'+
      '<p class="os-form-message" role="alert"></p><div class="os-form-actions">'+
      '<button class="os-button" type="submit">Aplicar período</button>'+
      button('Limpar período','dental-sales-clear','os-ghost')+'</div></form></details>';
  }
  function dentalSalesSearchForm(){
    const query=state.filters.dentalSalesQuery;
    return '<form id="osDentalSalesSearch" class="os-card os-dental-sales-search" role="search">'+
      '<label class="os-sr-only" for="osDentalSalesQuery">Buscar oportunidades por paciente, título ou descrição</label>'+
      '<div class="os-search">'+icon('search')+
      '<input id="osDentalSalesQuery" name="sales_query" type="search" minlength="2" maxlength="80" '+
      'placeholder="Paciente, título ou descrição" value="'+esc(query)+'" autocomplete="off">'+
      '<button class="os-icon-button" type="submit" aria-label="Buscar oportunidades">'+icon('search')+'</button></div>'+
      (query?button('Limpar busca','dental-sales-search-clear','os-ghost os-small'):'')+
      '<p class="os-form-message" role="alert"></p></form>';
  }
  async function applyDentalSalesSearch(form,clear=false){
    if(state.route!=='vendas-odonto'||!dentalSettingsAllowed())return;
    const query=clear?'':form.elements.sales_query.value.trim().replace(/\s+/g,' ');
    const message=form.querySelector('.os-form-message');
    if(query&&[...query].length<2){
      message.textContent='Digite pelo menos 2 caracteres.';form.elements.sales_query.focus();return;
    }
    state.filters.dentalSalesQuery=query;
    await open('vendas-odonto',{keepScroll:true});
    if(state.route==='vendas-odonto')$('osSalesHeading')?.focus({preventScroll:true});
  }
  async function applyDentalSalesPeriod(form,clear=false){
    if(state.route!=='vendas-odonto'||!dentalSettingsAllowed())return;
    const start=clear?'':form.elements.sales_start.value,end=clear?'':form.elements.sales_end.value;
    if(start&&end&&start>end){
      form.querySelector('.os-form-message').textContent='A data final deve ser igual ou posterior à inicial.';
      form.elements.sales_end.focus();return;
    }
    state.filters.dentalSalesStart=start;state.filters.dentalSalesEnd=end;
    await open('vendas-odonto',{keepScroll:true});
    if(state.route==='vendas-odonto')$('osSalesHeading')?.focus({preventScroll:true});
  }
  async function loadDentalOpportunities(c, more){
    if(!dentalSettingsAllowed()||!current(c))return;
    const older=more?.dataset.before;
    const params=new URLSearchParams(),{dentalSalesQuery:query,dentalSalesStart:start,dentalSalesEnd:end}=state.filters;
    if(start)params.set('start_date',start);
    if(end)params.set('end_date',end);
    if(older)params.set('before',older);
    if(more)more.disabled=true;
    try{
      const encoded=params.toString();
      const data=query?await request(apiPath('/dental/sales/opportunities/search'),'POST',{
        query,...(start?{start_date:start}:{}),...(end?{end_date:end}:{}),...(older?{before:older}:{})
      }):await request(apiPath('/dental/sales/opportunities')+(encoded?'?'+encoded:''));
      if(!current(c)||!dentalSettingsAllowed())return;
      const list=data.items.map(item=>'<li><div><strong>'+esc(item.title)+'</strong>'+
        (item.patient?'<small class="os-dental-sales-patient">'+icon('user')+esc(item.patient.name)+
          (item.patient.birth_date?' · '+esc(fmtDate(item.patient.birth_date)):'')+'</small>':'')+
        (item.description?'<p>'+esc(item.description)+'</p>':'')+'</div><time datetime="'+esc(item.created_at)+'">'+
        esc(new Intl.DateTimeFormat('pt-BR',{timeZone:tenant()?.timezone||'America/Sao_Paulo'}).format(new Date(item.created_at)))+
        '</time></li>').join('');
      const next=data.next?button('Carregar mais','dental-opportunity-more','os-ghost','','data-before="'+esc(data.next)+'"'):'';
      if(more){
        if(!more.isConnected)return;
        const container=$('osDentalSalesList'),firstNew=container.children.length;
        container.insertAdjacentHTML('beforeend',list);
        $('osDentalSalesPager').innerHTML=next;
        const item=container.children[firstNew];
        if(item){item.tabIndex=-1;item.focus({preventScroll:true});}
        return;
      }
      $('osPageBody').innerHTML='<section class="os-card" aria-labelledby="osSalesHeading">'+
        '<div class="os-card-header"><h2 id="osSalesHeading" tabindex="-1">Oportunidades em aberto</h2></div>'+
        (list?'<ul id="osDentalSalesList" class="os-dental-sales-list">'+list+'</ul><div id="osDentalSalesPager">'+next+'</div>':
          (query?empty('search','Nenhuma oportunidade encontrada','Revise o paciente, o título ou a descrição informada.'):
          start||end?empty('calendar','Nenhuma oportunidade neste período','Ajuste as datas para consultar outras oportunidades.'):
          empty('layers','Nenhuma oportunidade em aberto','Cadastre uma negociação para acompanhá-la aqui.')))+'</section>';
    }finally{
      if(more?.isConnected)more.disabled=false;
    }
  }
  function renderDentalSalesStages(){
    const stages=state.data.dentalSalesStages;
    return '<section class="os-card"><div class="os-card-header"><h3>Etapas do funil</h3>'+
      button('Nova etapa','dental-sales-stage-new','','plus')+'</div>'+
      '<ol class="os-sales-stages" aria-label="Ordem das etapas">'+stages.map(stage=>
        '<li><span>'+esc(stage.name)+'</span><small>'+(stage.custom?'Personalizada':'Padrão')+'</small></li>').join('')+'</ol></section>';
  }
  function renderDentalChairSettings(){
    const chairs=state.data.dentalChairs||[],filter=state.filters.dentalChairFilter||'all';
    const create=button('Nova cadeira','dental-chair-new','','plus');
    if(!chairs.length)return '<section class="os-card">'+
      empty('tooth','Nenhuma cadeira cadastrada','Cadastre uma cadeira para vinculá-la às consultas da clínica.',create)+'</section>';
    const visible=chairs.filter(chair=>filter==='all'||chair.active===(filter==='active'));
    return '<section class="os-card"><div class="os-card-header"><div><h3>Cadeiras cadastradas</h3></div>'+create+'</div>'+
      '<div class="os-field os-section-gap"><label for="osDentalChairFilter">Exibir</label><select id="osDentalChairFilter">'+
      [['all','Todas'],['active','Ativas'],['inactive','Inativas']].map(([value,label])=>
        '<option value="'+value+'"'+(value===filter?' selected':'')+'>'+label+'</option>').join('')+
      '</select></div><div class="os-section-gap">'+(visible.length?visible.map(chair=>
        '<div class="os-summary-row"><span><strong>'+esc(chair.name)+'</strong><small>'+(chair.active?'Ativa':'Inativa')+'</small></span>'+
        '<div class="os-actions">'+button('Editar','dental-chair-edit','os-outline os-small','edit','data-id="'+esc(chair.id)+
          '" aria-label="Editar '+esc(chair.name)+'"')+
        button(chair.active?'Inativar':'Reativar','dental-chair-availability','os-ghost os-small','',
          'data-id="'+esc(chair.id)+'" aria-label="'+(chair.active?'Inativar ':'Reativar ')+esc(chair.name)+'"')+
        '</div></div>').join(''):'<p class="os-help" role="status">Nenhuma cadeira nesta situação.</p>')+'</div></section>';
  }
  function showDentalChairEditor(chair=null){
    if(!dentalSettingsAllowed()||state.filters.settingsTab!=='dental-chairs')return;
    const title=chair?'Editar cadeira':'Nova cadeira';
    const content=field('Nome da cadeira','name','text',chair?.name||'',
      'required minlength="2" maxlength="80" placeholder="Ex.: Cadeira 1"');
    showDialog('dental-chair',title,dialogForm('dental-chair',content,chair?'Salvar alterações':'Cadastrar cadeira'),{record:chair});
  }
  function renderDentalIntakeSettings(){
    const templates=state.data.dentalIntakes||[],create=button('Novo modelo','dental-intake-new','','plus');
    return '<section class="os-card">'+(templates.length?
      '<div class="os-card-header"><div><h3>Modelos de anamnese</h3></div>'+create+'</div>'+
      templates.map(template=>{
        const total=rows(template.questions).filter(question=>question.active).length;
        return '<div class="os-summary-row"><span><strong>'+esc(template.name)+'</strong><small>'+
          total+(total===1?' pergunta ativa':' perguntas ativas')+'</small></span>'+
          button('Editar','dental-intake-edit','os-outline os-small','edit','data-id="'+esc(template.id)+'"')+'</div>';
      }).join(''):
      empty('book','Nenhum modelo de anamnese','Crie um conjunto reutilizável de perguntas.',create))+'</section>';
  }
  function intakeQuestionField(question={prompt:'',active:true}){
    const id='osIntakeQuestion-'+crypto.randomUUID();
    return '<div class="os-card os-form" data-os-intake-question>'+
      '<div class="os-field"><label for="'+id+'">Pergunta</label><input id="'+id+
      '" name="prompt" required minlength="2" maxlength="240" value="'+esc(question.prompt)+'"></div>'+
      '<div class="os-actions"><label class="os-check"><input type="checkbox" name="question_active"'+(question.active?' checked':'')+
      '><span>Pergunta ativa</span></label>'+button('Remover pergunta','dental-intake-remove-question','os-ghost os-small')+'</div></div>';
  }
  function showDentalIntakeEditor(template=null){
    if(!dentalSettingsAllowed()||state.filters.settingsTab!=='dental-intake')return;
    const content=field('Nome do modelo','name','text',template?.name||'','required minlength="2" maxlength="80"')+
      '<div class="os-form" id="osIntakeQuestions">'+(template?rows(template.questions).map(intakeQuestionField).join(''):intakeQuestionField())+
      '</div>'+button('Adicionar pergunta','dental-intake-add-question','os-outline','plus');
    showDialog('dental-intake',template?'Editar modelo de anamnese':'Novo modelo de anamnese',
      dialogForm('dental-intake',content,template?'Salvar alterações':'Criar modelo'),{record:template});
  }
  function businessPreferencesForm(data){
    if(!data)return loading('Carregando preferências…');const b=data.business||{},can=data.can_save===true;return '<form class="os-form os-preferences-form" data-os-form="business-preferences" data-version="'+number(data.version)+'"><fieldset class="os-form" '+(can?'':'disabled')+'><section class="os-card"><div class="os-card-header"><div><h3>Dados operacionais</h3><p>Usados internamente no sistema.</p></div></div><div class="os-form-grid">'+field('Telefone administrativo','contact_phone','tel',b.contact_phone||'','maxlength="40" placeholder="(11) 91234-5678"')+(permitted('goals.manage')?'<div data-os-feature="goals.manage">'+moneyField('Meta mensal (R$)','monthly_goal','text',currencyInput(b.monthly_goal_cents),'required inputmode="decimal"')+'</div>':'')+'</div><div class="os-preferences-divider"></div><div class="os-card-header"><div><h3>Cadastro da empresa</h3><p>Dados fiscais e jurídicos. Não aparecem no site público.</p></div></div><div class="os-form-grid">'+selectField('Tipo de documento','tax_document_kind',[['none','Não informar'],['cnpj','CNPJ'],['cpf','CPF']],b.tax_document_kind||'none')+taxDocumentField(b)+field('Nome fantasia','trade_name','text',b.trade_name||'','maxlength="160"')+field('Razão social (nome empresarial)','legal_name','text',b.legal_name||'','maxlength="160"')+'</div></section><section class="os-card"><div class="os-card-header"><div><h3>Avaliações no Google</h3><p>Prepare o convite para avaliação após um atendimento.</p></div>'+badge('draft')+'</div>'+field('Link de avaliação do Google','google_review_url','url',b.google_review_url||'','maxlength="2048" placeholder="https://…"')+'<p class="os-help os-section-gap">Copie o link de “Pedir avaliações” no Perfil da Empresa no Google ou o endereço público da sua empresa no Maps.</p><div class="os-section-gap">'+textField('Mensagem do convite','google_review_message',b.google_review_message||'','maxlength="1000"')+'</div>'+(permitted('notifications.basic')?'<div data-os-feature="notifications.basic">'+checkField('Preparar convite automático','auto_review_requested',b.auto_review_requested,'Preferência salva em rascunho. O envio automático ainda não está habilitado.')+'</div>':'')+'</section>'+(permitted('finance.advanced')?'<section class="os-card" data-os-feature="finance.advanced"><div class="os-card-header"><div><h3>Relatório semanal por WhatsApp</h3><p>Preferência para receber um resumo dos resultados da empresa.</p></div>'+badge('draft')+'</div>'+checkField('Quero receber o relatório semanal','weekly_summary_requested',b.weekly_summary_requested,'A preferência fica salva. Nenhum relatório é enviado enquanto a rotina não estiver habilitada.')+'</section>':'')+'</fieldset><div class="os-form-message" role="alert"></div><div class="os-form-actions">'+(can?'<button type="submit" class="os-button">'+icon('check')+'Salvar configurações</button>':'<p class="os-help">Apenas o proprietário pode alterar os dados operacionais e fiscais.</p>')+'</div></form>';
  }
  function settingsHours(){
    const professionals=state.data.professionals||[];if(!professionals.length)return '<section class="os-card">'+empty('users','Cadastre um profissional','O expediente é definido para cada profissional da empresa.',routeButton('Cadastrar profissional','funcionarios','','plus'))+'</section>';
    if(!professionals.some(p=>p.id===state.filters.hoursProfessional))state.filters.hoursProfessional=professionals[0].id;
    const id=state.filters.hoursProfessional,person=professionals.find(p=>p.id===id),hours=(state.data.workingHours||[]).filter(h=>h.professional_id===id).sort((a,b)=>a.weekday-b.weekday||a.start_time.localeCompare(b.start_time)),breaks=state.data.workingBreaks||[],days=['Segunda-feira','Terça-feira','Quarta-feira','Quinta-feira','Sexta-feira','Sábado','Domingo'];
    let total=0;hours.forEach(h=>total+=minuteOf(h.end_time)-minuteOf(h.start_time)-breaks.filter(b=>b.working_hour_id===h.id).reduce((sum,b)=>sum+minuteOf(b.end_time)-minuteOf(b.start_time),0));
    const startPolicies=state.data.hoursStartPolicies?.[id];
    return '<section class="os-card"><div class="os-card-header"><div><h2>Horários de trabalho</h2><p>Os horários disponíveis respeitam o expediente, as pausas e os bloqueios.</p></div></div><label class="os-sr-only" for="osHoursProfessional">Profissional</label><select id="osHoursProfessional">'+professionals.map(p=>'<option value="'+esc(p.id)+'"'+(p.id===id?' selected':'')+'>'+esc(p.name)+(p.active?'':' · Inativo')+'</option>').join('')+'</select>'+
      (startPolicies?.error?'<p class="os-help os-hours-policy-error" role="status">Não foi possível carregar os horários de início. Abra a edição para tentar novamente.</p>':'')+
      '<div class="os-hours-overview">'+days.map((label,weekday)=>{const periods=hours.filter(h=>Number(h.weekday)===weekday),policy=startPolicies?.policies?.find(p=>p.weekday===weekday);return '<div class="os-hours-day"><strong>'+label+'</strong><span>'+ (periods.length?periods.map(h=>'<span>'+esc(h.start_time.slice(0,5)+' – '+h.end_time.slice(0,5))+breaks.filter(b=>b.working_hour_id===h.id).map(b=>'<small>Pausa '+esc(b.start_time.slice(0,5)+' – '+b.end_time.slice(0,5))+'</small>').join('')+'</span>').join('')+'<small class="os-hours-mode-summary'+(policy?.mode==='manual'?' is-manual':'')+'">'+(policy?'Inícios: '+startPolicyModeLabel(policy.mode):startPolicies?.error?'Inícios não carregados':'Carregando inícios…')+'</small>':'<small>Não atende</small>')+'</span></div>';}).join('')+'</div><div class="os-summary-row"><span>Carga horária semanal</span><strong>'+Math.floor(total/60)+'h'+(total%60?' '+total%60+'min':'')+'</strong></div><p class="os-help os-section-gap">Horários no fuso '+esc(zone())+'.</p><div class="os-form-actions"><button type="button" class="os-button" data-os-hours="'+esc(person.id)+'" '+(writable()?'':'disabled')+'>'+icon('edit')+'Editar horários e pausas</button></div></section>';
  }
  const googleStatusLabels={email_confirmation_required:'Confirme seu e-mail',not_configured:'Integração indisponível',not_connected:'Não conectado',choose_calendar:'Escolha o calendário',paused:'Sincronização pausada',reauthorization_required:'Reconecte sua conta',pending:'Sincronização pendente',attention:'Requer atenção',up_to_date:'Sincronizado',idle:'Conectado'};
  const googleDisclosure='O Orion envia nome do cliente, serviço, profissional e horários para o calendário escolhido. Telefone, observações internas e motivo do cancelamento ficam no Orion.';
  const googleErrorLabels={
    google_authorization_expired:'A autorização venceu. Reconecte a mesma conta Google.',
    google_permissions_incomplete:'A autorização não incluiu as permissões necessárias. Reconecte e autorize o acesso ao calendário.',
    google_permission_denied:'O Google não permitiu editar este calendário. Confira o acesso da conta e reconecte.',
    google_calendar_unavailable:'O calendário vinculado não está acessível. Confira o acesso da mesma conta Google.',
    google_calendar_not_writable:'A conta precisa de permissão para editar o calendário escolhido.',
    google_calendar_selection_required:'Autorize a conta e confirme o calendário antes de iniciar os envios.',
    google_refresh_token_missing:'A autorização precisa ser renovada. Reconecte a mesma conta Google.',
    google_credential_unreadable:'A conexão precisa ser renovada. Reconecte a mesma conta Google.',
    google_oauth_unavailable:'A conexão está temporariamente indisponível. Tente novamente mais tarde.',
    google_configuration_error:'A configuração da integração precisa ser revisada pelo suporte.',
    google_rate_limited:'O Google limitou as solicitações temporariamente. Aguarde a próxima tentativa.',
    google_unavailable:'O Google está temporariamente indisponível. As alterações permanecem no Orion.',
    google_worker_failure:'O envio não pôde ser concluído. Consulte a situação e tente novamente.',
    google_invalid_response:'Não foi possível confirmar a resposta do Google. Consulte a situação antes de tentar novamente.',
    google_event_conflict:'O evento mudou no Google. O Orion precisa conferir o vínculo antes de continuar.',
    google_event_not_owned:'O evento encontrado não pode ser alterado por esta conexão. Peça ao suporte para revisar o vínculo.',
    google_event_has_attendees:'O evento tem convidados e não pode ser atualizado por esta integração. Peça ao suporte para revisar o vínculo.',
    google_request_rejected:'O Google recusou a alteração. Confira a conexão antes de tentar novamente.',
    google_appointment_not_exportable:'Este registro não está disponível para exportação ao Google.',
    google_appointment_invalid_time:'Os horários deste agendamento precisam ser revisados antes do envio.',
    google_calendar_list_too_large:'Não foi possível carregar todos os calendários desta conta. Peça ao suporte para revisar a conexão.',
    calendar_not_connected:'Não há uma conta Google conectada para este envio.'
  };
  function googleErrorText(code){return googleErrorLabels[code]||'Não foi possível concluir a sincronização. Confira a conexão ou peça ao suporte para revisar.';}
  function googleState(data){if(data?.configured===false)return 'not_configured';if(googleStatusLabels[data?.sync_status])return data.sync_status;return data?.connected===true?'idle':'not_connected';}
  function googleCan(action){return state.data.google?.capabilities?.[action]===true;}
  function googlePanel(){
    const data=state.data.google;if(state.data.googleLoading&&!data)return loading('Consultando Google Agenda...');
    if(state.data.googleError){
      const expired=state.data.googleAuthExpired===true;
      return '<div class="os-google-state os-google-state-error" role="alert"><h3>'+(expired?'Sua sessão do Orion expirou':'Não foi possível consultar o Google Agenda')+'</h3><p>'+esc(expired?'Entre novamente na sua conta para continuar a conexão com o Google. Seus agendamentos permanecem salvos.':state.data.googleError)+'</p>'+
        (expired?button('Entrar novamente','google-sign-in','','log-in'):button('Tentar novamente','google-refresh','os-outline','refresh'))+'</div>';
    }
    if(!data)return loading('Consultando conexão...');
    const key=googleState(data),descriptions={email_confirmation_required:'Confirme o e-mail da sua conta Orion antes de autorizar o Google Agenda. Seus agendamentos continuam disponíveis.',not_configured:'A integração ainda não está configurada nesta instalação. Os agendamentos do Orion continuam disponíveis.',not_connected:'Conecte uma conta Google e escolha o calendário que receberá os seus agendamentos.',choose_calendar:'Sua conta foi autorizada. Escolha o calendário para ativar a sincronização.',paused:'A conta está conectada, mas a sincronização está pausada nesta instalação.',reauthorization_required:'A autorização precisa ser renovada para retomar a sincronização.',pending:'Há alterações aguardando envio ao Google. A agenda do Orion já contém os dados atuais.',attention:'Algumas alterações não foram sincronizadas. Consulte a situação e tente novamente.',up_to_date:'As alterações enviadas ao Google estão atualizadas.',idle:'Sua conta está conectada. Os agendamentos serão enviados conforme a configuração de sincronização.'};
    let html='<div class="os-google-state os-google-state-'+key+'"><span class="os-google-mark" aria-hidden="true"><img src="https://www.gstatic.com/images/branding/productlogos/calendar_2026/v2/web/192px.svg" alt="" width="26" height="26" loading="lazy" referrerpolicy="no-referrer"></span><div><h3>'+esc(googleStatusLabels[key])+'</h3><p>'+esc(descriptions[key])+'</p></div></div>'+(data.calendar_id?'<dl class="os-google-facts"><div><dt>Calendário escolhido</dt><dd>'+esc(data.calendar_name||data.calendar_id)+'</dd></div>'+(data.last_synced_at?'<div><dt>Última sincronização</dt><dd>'+esc(appointmentMoment(data.last_synced_at))+'</dd></div>':'')+'</dl>':'');
    if(data.connected)html+='<div class="os-google-counters"><span><strong>'+number(data.pending)+'</strong>Pendentes</span><span><strong>'+number(data.failed)+'</strong>Com falha</span><span><strong>'+number(data.sent)+'</strong>Enviados</span></div>';
    if(data.last_error)html+='<p class="os-google-error" role="status">'+esc(googleErrorText(data.last_error))+'</p>';
    if(data.connected&&data.worker_online===false&&data.sync_enabled)
      html+='<p class="os-google-error" role="status">Não há confirmação recente do serviço de sincronização. Os horários do Orion continuam salvos.</p>';
    else if(data.connected&&data.worker_online===true&&!data.worker_ready)
      html+='<p class="os-google-error" role="status">O serviço de envio do Google precisa ser habilitado ou configurado pela equipe Orion.</p>';
    if(data.setup&&Array.isArray(data.setup.checks))html+='<section class="os-google-explainer" aria-label="Preparação da integração"><h4>Preparar a conexão</h4><ul>'+data.setup.checks.map(item=>'<li>'+esc(item.ready===true?'Pronto: ':'Pendente: ')+esc(item.label)+'</li>').join('')+'</ul><p>As pendências de instalação devem ser configuradas pela administração do Orion. Depois, o proprietário autoriza sua conta Google e escolhe o calendário.</p><p>Preparação concluída não significa conta conectada ou sincronização ativa.</p></section>';
    if(key!=='not_configured')html+='<div class="os-google-explainer"><h4>Do Orion para o Google</h4><p>'+esc(googleDisclosure)+'</p><p>Os eventos são privados e não incluem convidados. Cancelar no Orion remove o evento correspondente. Alterações feitas diretamente no Google não voltam para a agenda do Orion.</p>'+(data.calendar_change_locked?'<p>Este vínculo usa sempre o mesmo calendário. Reconecte a mesma conta para mantê-lo. A troca para outro calendário não está disponível.</p>':'')+'</div>';
    html+='<div class="os-google-actions">'+(data.email_confirmation_required&&writable()&&state.bridge.user?.email?button('Confirmar meu e-mail','google-email','','mail'):'')+(googleCan('can_connect')&&(!data.connected||key==='reauthorization_required')?button(key==='reauthorization_required'?'Reconectar Google':'Conectar Google Agenda','google-connect','','link'):'')+(googleCan('can_select_calendar')&&data.selection_pending?button('Escolher calendário','google-calendars','','calendar'):'')+(googleCan('can_retry')?button('Repetir sincronização','google-retry','os-outline','refresh'):'')+button('Atualizar situação','google-refresh','os-ghost','refresh')+(googleCan('can_disconnect')?button('Desconectar','google-revoke','os-ghost os-google-disconnect','link'):'')+'</div>';
    if(data.configured!==false&&!data.email_confirmation_required&&!Object.values(data.capabilities||{}).some(value=>value===true))html+='<p class="os-help">Seu acesso permite consultar a integração. O proprietário da empresa ou o suporte pode gerenciar a conexão quando ela estiver disponível.</p>';
    return html;
  }
  function renderGoogleTargets(){
    const data=state.data.google,label=$('osAgendaGoogleLabel');if(label){label.textContent=state.data.googleLoading&&!data?'Consultando conexão...':state.data.googleError?'Não foi possível consultar':googleStatusLabels[googleState(data)];label.closest('button').dataset.connection=state.data.googleError?'attention':googleState(data);}
    if($('osGoogleStatus'))$('osGoogleStatus').innerHTML=googlePanel();
    if(state.dialog?.type==='google'&&$('osGooglePanel'))$('osGooglePanel').innerHTML=googlePanel();
  }
  async function loadGoogle({handleReturn=true}={}){
    const c=context(),read=state.googleRead=(state.googleRead||0)+1;state.data.googleLoading=true;state.data.googleError=null;state.data.googleAuthExpired=false;renderGoogleTargets();
    try{const data=await request(apiPath('/google/status'));if(!current(c)||read!==state.googleRead)return;if(!data||typeof data!=='object'||Array.isArray(data))throw Error('A situação da integração não pôde ser confirmada.');state.data.google=data;}
    catch(error){if(!current(c)||read!==state.googleRead)return;state.data.googleAuthExpired=error?.status===401||/Sua sessão expirou|Sessão expirada|Faça login no painel|Entre novamente/i.test(String(error?.message||''));state.data.googleError=error.message||'Confira a conexão e tente novamente.';state.data.google=null;}
    finally{if(current(c)&&read===state.googleRead){state.data.googleLoading=false;renderGoogleTargets();}}
    if(!current(c)||read!==state.googleRead||!handleReturn||state.route!=='agenda')return;
    const url=new URL(location.href),returned=url.searchParams.get('google');if(!['choose','error'].includes(returned)||!tenant()||state.dialog)return;
    url.searchParams.delete('google');history.replaceState(history.state,'',url.pathname+url.search);
    if(returned==='choose'&&googleCan('can_select_calendar')&&state.data.google?.selection_pending)await showGoogleCalendars();else await showGoogle({refresh:false,notice:returned==='error'?'A autorização não foi concluída. Confira a situação da conexão e tente novamente quando estiver pronto.':''});
  }
  async function showGoogle({refresh=true,notice=''}={}){
    const appointmentId=state.dialog?.appointmentId;if(!showDialog('google','Google Agenda','<div class="os-google-dialog-intro">'+(notice?'<div class="os-notice" role="status"><p>'+esc(notice)+'</p></div>':'')+'<div id="osGooglePanel">'+googlePanel()+'</div></div>'+(appointmentId?'<div class="os-form-actions">'+button('Voltar ao agendamento','appointment-back','os-outline')+'</div>':''),{drawer:true,appointmentId}))return;
    $('osDialog').classList.add('os-google-sheet');if(refresh)await loadGoogle({handleReturn:false});
  }
  function showGoogleAction(action){
    const capability={connect:'can_connect',revoke:'can_disconnect',retry:'can_retry'}[action];if(!googleCan(capability))return;
    // The server supplies the configured OAuth origin; public-domain changes do
    // not move a registered callback or its host-only browser nonce.
    let authorizationOrigin=state.data.google?.authorization_origin||'';
    if(authorizationOrigin){try{const target=new URL(authorizationOrigin);if(target.protocol!=='https:'||target.username||target.password||target.pathname!=='/'||target.search||target.hash)throw Error();authorizationOrigin=target.origin;}catch{throw Error('Não foi possível confirmar o endereço de conexão Google. Atualize a situação.');}}
    if(!authorizationOrigin&&location.hostname==='orion-painel-iota.vercel.app')authorizationOrigin='https://orion-assistente-production.up.railway.app';
    if(action==='connect'&&authorizationOrigin&&authorizationOrigin!==location.origin){
      const originalPanel=authorizationOrigin+'/painel?aba=agenda&empresa='+encodeURIComponent(state.tenantId);
      showDialog('google-original-panel','Conectar Google Agenda','<p>Para conectar o Google Agenda, continue no painel original do Orion. Talvez seja necessário entrar novamente.</p><div class="os-form-actions">'+button('Cancelar','close-dialog','os-outline')+'<a class="os-button" href="'+esc(originalPanel)+'">Continuar no painel original</a></div>',{capability});
      return;
    }
    const titleText={connect:'Conectar Google Agenda',revoke:'Desconectar Google Agenda',retry:'Repetir sincronização'}[action],description={connect:googleDisclosure,revoke:'A autorização será removida e os novos envios serão interrompidos. Os agendamentos do Orion permanecem registrados. Os eventos já enviados não serão apagados por esta ação.',retry:'As alterações com falha serão reenviadas ao calendário escolhido. O Orion mantém o controle dos eventos para evitar duplicações.'}[action],extra=action==='connect'?'<p>Os eventos são privados e não incluem convidados. Alterações feitas diretamente no Google não voltam para a agenda do Orion.</p><p>'+(state.data.google?.calendar_change_locked?'Reconecte a mesma conta e mantenha o calendário já vinculado.':'Depois da autorização, você escolherá um calendário. Após a primeira ativação, o vínculo permanece nesse calendário.')+'</p>':'';
    showDialog('google-action',titleText,dialogForm('google-action','<div class="os-google-explainer"><p>'+esc(description)+'</p>'+extra+'</div>',action==='connect'?'Continuar com o Google':action==='revoke'?'Confirmar desconexão':'Confirmar nova tentativa'),{action,capability});
  }
  async function showGoogleCalendars(){
    if(!googleCan('can_select_calendar'))return;const c=context();if(!showDialog('google-calendar','Escolher calendário',loading('Consultando os calendários...'),{capability:'can_select_calendar'}))return;const d=state.dialog;
    try{const data=await request(apiPath('/google/calendars'));if(!current(c)||state.dialog!==d)return;if(!Array.isArray(data?.items))throw Error('Não foi possível confirmar a lista de calendários.');d.calendars=data.items;d.locked=data.calendar_change_locked===true||state.data.google?.calendar_change_locked===true;d.calendarId=data.calendar_id||state.data.google?.calendar_id;
      const available=d.calendars.filter(item=>item.selectable===true),selected=available.find(item=>item.id===d.calendarId)||(d.locked&&available.length===1?available[0]:null);$('osDialog').innerHTML='<button type="button" class="os-icon-button os-close" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button><h2 id="osDialogTitle">Escolher calendário</h2>'+(available.length?dialogForm('google-calendar',selectField('Calendário do Google','calendar_id',[['','Selecione um calendário'],...available.map(item=>[item.id,item.name+(item.primary?' (principal)':'')])],d.locked?selected?.id||'':'','required')+'<div class="os-google-explainer"><p>'+esc(googleDisclosure)+'</p><p>'+(d.locked?'O calendário já vinculado será mantido. A troca para outro calendário não está disponível.':'Este calendário ficará vinculado ao Orion após a ativação. Escolha uma agenda usada pela equipe para os atendimentos.')+'</p><p>Alterações feitas diretamente no Google não voltam para o Orion.</p></div>','Ativar sincronização'):'<div class="os-agenda-error" role="status"><h3>Nenhum calendário disponível</h3><p>'+(d.locked?'O calendário já vinculado não está acessível nesta conta. Reconecte a conta que possui acesso a ele.':'Não foi encontrado um calendário com permissão de edição nesta conta.')+'</p>'+button('Voltar à conexão','agenda-google','os-outline')+'</div>');$('osDialog').querySelector('select,button:not(.os-close)')?.focus();
    }catch(error){if(current(c)&&state.dialog===d)dialogError(error);}
  }
  async function submitGoogleAction(form,d,values){
    if(!googleCan(d.capability)||state.busy)return;const action=d.type==='google-calendar'?'calendar':d.action;
    if(action==='calendar'&&!d.calendars?.some(item=>item.id===values.calendar_id&&item.selectable===true))throw Error('Escolha um calendário autorizado para esta conexão.');
    const c=context(),message=form.querySelector('.os-form-message');message.textContent='';markBusy(form,true);let done=false;
    try{const data=await request(apiPath('/google/'+action),'POST',action==='calendar'?{calendar_id:values.calendar_id}:{});if(!current(c)||state.dialog!==d)return;
      if(action==='connect'){const url=new URL(data?.authorization_url||'');if(url.protocol!=='https:'||url.hostname!=='accounts.google.com'||url.username||url.password||url.port)throw Error('O endereço de autorização do Google não foi reconhecido.');location.assign(url.href);return;}
      done=true;
    }catch(error){if(current(c)&&state.dialog===d){
      const raw=String(error?.message||'');
      message.textContent=/HTTP 409|status 409|conflito/i.test(raw)
        ?'Não foi possível iniciar a conexão por conflito de configuração. Atualize a situação e tente novamente.'
        :raw||'Não foi possível concluir a alteração. Atualize a conexão antes de tentar novamente.';
      message.setAttribute('role','alert');
    }}
    finally{if(stillAccount(c))markBusy(form,false);else state.busy=false;}
    if(done&&current(c)&&state.dialog===d){await showGoogle({notice:action==='calendar'?'Calendário selecionado. Acompanhe a situação da sincronização abaixo.':action==='revoke'?'Conexão removida.':'Nova tentativa de sincronização solicitada.'});}
  }
  function showGoogleEmailVerification(code=false){
    const email=state.bridge.user?.email;
    if(!state.data.google?.email_confirmation_required||!email||!writable())return;
    showDialog('google-email',code?'Digite o código do e-mail':'Confirme seu e-mail',dialogForm('google-email',
      '<p>Use o e-mail da sua conta Orion: <strong>'+esc(email)+'</strong>.</p>'+
      (code?'<p>Confira sua caixa de entrada e o spam. O código vale por 10 minutos.</p>'+field('Código de confirmação','code','text','','required data-orion-field="otp" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6"'):
      '<p>Vamos enviar um código para confirmar que este e-mail pertence a você antes de conectar o Google Agenda.</p>'),code?'Confirmar e-mail':'Enviar código'),{email,code});
  }
  async function submitGoogleEmail(form,d,values){
    if(!state.data.google?.email_confirmation_required||d.email!==state.bridge.user?.email||state.busy)return;
    const c=context();let done=false;markBusy(form,true);
    try{
      await request(d.code?'/auth/verify':'/auth/verify/resend','POST',{email:d.email,...(d.code?{code:values.code}:{})});
      if(current(c)&&state.dialog===d)done=true;
    }catch(error){if(current(c)&&state.dialog===d)dialogError(error);}
    finally{if(stillAccount(c))markBusy(form,false);else state.busy=false;}
    if(!done||!current(c)||state.dialog!==d)return;
    if(d.code)await showGoogle({notice:'E-mail confirmado. Agora você pode conectar sua conta Google.'});
    else showGoogleEmailVerification(true);
  }
  const helpCategories=[["agenda","Agenda","calendar"],["clientes","Clientes","users"],["servicos","Serviços","scissors"],["combos","Combos e adicionais","box"],["equipe","Equipe","users"],["horarios","Horários","clock"],["financeiro","Financeiro","wallet"],["comissoes","Comissões e vales","credit"],["desempenho","Desempenho","chart"],["fidelidade","Fidelização","gift"],["site","Meu site","globe"],["marketing","Marketing","sparkles"],["consultor","Consultor IA","bot"],["configuracoes","Configurações","settings"],["whatsapp","WhatsApp","phone"],["atendimento","Atendimento Orion","chat"],["catalogo","Catálogo e pedidos","box"],["conta","Conta e acesso","shield"]];
  const helpArticles=[["agendar","agenda","Como criar e confirmar um agendamento","Do cadastro do cliente à escolha do horário disponível.","agenda",["Na Agenda, escolha Novo agendamento. Busque um cliente cadastrado ou informe nome e WhatsApp. Se o cliente escolhido ainda não tiver telefone, o número informado será salvo no mesmo cadastro ao confirmar.","Escolha a data, os serviços e o profissional. O campo Horário mostra as opções que respeitam o expediente, os intervalos e os agendamentos já existentes. Se não houver opções, confira outro dia ou profissional.","Ao clicar em Agendar, o Orion registra a reserva e confirma o horário. O protocolo aparece no detalhe do agendamento. Se a confirmação demorar ou falhar, os dados ficam preservados para verificar a mesma reserva antes de tentar criar outra."]],["remarcar","agenda","Como reagendar, cancelar ou concluir um atendimento","Entenda as ações disponíveis em cada situação.","agenda",["Abra o agendamento na lista ou no calendário. Em uma reserva ou horário confirmado, você pode reagendar ou cancelar, conforme sua permissão. O Orion confere os conflitos antes de alterar o horário.","Depois do início previsto, um atendimento confirmado pode ser concluído ou marcado como ausência. Ao concluir, confira o total e escolha um cupom disponível, se houver. A comissão é registrada com a taxa usada na conclusão.","O histórico de cancelamentos e alterações permanece disponível. Um atendimento concluído não recebe um novo desconto pela edição comum do cadastro."]],["cadastro-cliente","clientes","Como cadastrar um cliente sem telefone","O nome é suficiente para iniciar o cadastro.","clientes",["Em Clientes, clique em Novo cliente. Apenas o nome é obrigatório. WhatsApp, Instagram e observações podem ser preenchidos quando você tiver essas informações.","Abra Mais dados para incluir e-mail, aniversário, bairro e cidade. Evite usar números provisórios: deixe o WhatsApp vazio até receber o contato correto.","Para fazer um agendamento, o Orion exige o WhatsApp do cliente. Ao selecionar o cadastro sem telefone na Agenda, informe o número e confirme; ele será associado ao mesmo cliente."]],["filtros-clientes","clientes","Como encontrar clientes em risco e aniversariantes","Use os filtros do diretório para acompanhar os retornos.","clientes",["O filtro Em Risco considera clientes ativos que já concluíram um atendimento, não voltaram há mais de 30, 60 ou 90 dias e não têm um agendamento futuro válido. Escolha o período nos botões do filtro.","Aniversariantes reúne os aniversários da semana atual, de domingo a sábado, usando o fuso da empresa. Um cliente sem data de nascimento não entra nesse filtro.","Inativar mantém o cadastro fora da lista de ativos. Excluir remove o cliente do diretório, preservando o histórico dos atendimentos. As duas ações exigem permissão de edição."]],["criar-servico","servicos","Como configurar preço e duração de um serviço","Prepare o catálogo e os vínculos com profissionais.","servicos",["Em Serviços, use Novo serviço, Do zero ou um modelo para iniciar o formulário. Revise nome, duração, preço e categoria antes de salvar. Um modelo apenas preenche o rascunho; nada é cadastrado automaticamente.","Selecione os profissionais que realizam o serviço. Se nenhum estiver marcado, o serviço será vinculado a todos os profissionais cadastrados. Para aceitar agendamentos, o profissional também precisa estar ativo, aceitar agenda e ter expediente.","Preparação e intervalo após o serviço reservam tempo adicional na agenda. Use os campos de cor e imagem para identificar o serviço no catálogo."]],["organizar-servicos","servicos","Como organizar ou inativar os serviços","Defina a ordem do catálogo sem apagar atendimentos passados.","servicos",["Use as setas dos cartões para mudar a posição dos serviços. A ordem é salva no catálogo da empresa.","Desative um serviço quando ele não estiver mais disponível para novos agendamentos. O histórico dos atendimentos já registrados continua preservado.","A exclusão pode ser impedida quando há vínculos que precisam ser mantidos. Nessa situação, use a opção de inativar e revise os vínculos antes de tentar novamente."]],["montar-combo","combos","Como montar um combo de serviços","Combine de dois a seis serviços com um preço próprio.","servicos",["Na seção Pacotes e combos, clique para criar um combo. Escolha de dois a seis serviços e confira a soma dos preços e da duração.","Defina o preço final diretamente ou use um percentual de desconto sobre a soma. Visibilidade e destaque controlam a apresentação do pacote.","O combo usa a duração dos serviços que o compõem. Só poderá ser agendado com profissionais que realizam todos esses serviços. Mudanças nos serviços podem alterar sua disponibilidade."]],["adicionais","combos","Como oferecer adicionais com ou sem tempo extra","Configure extras sem somar duração indevidamente.","servicos",["Abra a edição de um serviço e expanda Adicionais. Você pode escolher até cinco serviços extras do catálogo.","Para cada adicional, indique se ele deve somar tempo ao atendimento. O valor do adicional compõe o preço; a duração só aumenta quando Somar tempo está marcado.","O agendamento público usa a seleção do serviço e dos adicionais para calcular preço, duração e profissional elegível. Revise a prévia do site para conferir como essas opções aparecem."]],["profissionais","equipe","Como cadastrar profissionais e suas comissões","Separe o cadastro de atendimento do acesso ao painel.","funcionarios",["Em Funcionários, cadastre nome, especialidade, cor e taxa de comissão. O profissional pode existir na agenda sem possuir uma conta de acesso ao painel.","Ativo controla o cadastro; Aceitar agendamentos controla sua participação na disponibilidade. Vincule os serviços que ele realiza e configure os horários de trabalho.","A comissão de um atendimento é registrada quando ele é concluído. Alterar a taxa do profissional não substitui a taxa já registrada em uma conclusão com esse controle."]],["convidar-equipe","equipe","Como convidar alguém para a equipe","Crie um link de convite e aprove o acesso depois do aceite.","funcionarios",["O proprietário pode criar um convite na seção Equipe & Permissões. Escolha Editor ou Leitor e, se desejar, associe um e-mail. O sistema apresenta um link para compartilhar manualmente.","O link é exibido uma vez. Nenhum e-mail é enviado por esta ação. Se a resposta for recuperada sem o link, revogue o convite e gere outro quando precisar de um novo endereço.","Após o aceite, o convite aguarda aprovação do proprietário. Só então a pessoa passa a acessar a empresa com o papel escolhido. Proprietários não são rebaixados por esse formulário."]],["expediente","horarios","Como definir expediente e pausas","Cadastre os períodos de trabalho de cada profissional.","configuracoes",["Em Configurações, abra Horários e escolha o profissional. O resumo mostra os períodos cadastrados de segunda a domingo e a carga horária semanal.","Use Editar horários e pausas para adicionar um período de trabalho. O fim precisa ser posterior ao início. Para separar manhã e tarde, cadastre períodos diferentes ou uma pausa dentro do expediente.","Os horários usam o fuso da empresa. Alterações no expediente influenciam as novas opções disponíveis na Agenda e no agendamento público."]],["bloquear","horarios","Como bloquear horários, folgas e períodos recorrentes","Impeça novos agendamentos durante um período indisponível.","agenda",["Na Agenda, clique em Bloquear e escolha o profissional. Use Horário específico para informar data, início e fim. Use Dia inteiro / Férias para escolher o intervalo de dias.","Um horário específico pode se repetir diariamente, toda semana ou em dias da semana escolhidos, até a data final informada. A série admite no máximo 366 dias ou ocorrências.","Se um bloqueio conflitar com um agendamento existente, a série não é gravada parcialmente. Ao remover um bloqueio recorrente, escolha somente o dia, o dia e os seguintes, ou a série completa."]],["lancamentos","financeiro","Como registrar receitas e despesas","Informe valor, data, categoria e situação do lançamento.","financeiro",["Em Financeiro, selecione o mês e clique em Novo lançamento. Escolha receita ou despesa, informe a descrição, o valor e a categoria.","A situação Pago compõe o caixa realizado. Pendente identifica valores que ainda não foram recebidos ou pagos. Cancelar preserva o registro no histórico.","Confira a forma de pagamento e as observações antes de salvar. Registrar uma movimentação no Orion não realiza cobranças ou transferências externas."]],["ler-dre","financeiro","Como interpretar o DRE e o fluxo de caixa","Entenda por que resultado e movimentação de caixa podem diferir.","financeiro",["O fluxo de caixa reúne receitas e despesas pagas na data dos lançamentos. O DRE usa receitas dos atendimentos concluídos, receitas extras recebidas, comissões geradas e despesas operacionais pagas.","Vales e pagamentos de comissão movimentam o caixa, mas não descontam novamente a mesma comissão no DRE. Isso evita contabilizar a comissão duas vezes no resultado.","Atendimentos anteriores ao controle de comissão podem usar a taxa atual do profissional como estimativa. Quando isso ocorrer, o relatório identifica essa limitação."]],["registrar-vale","comissoes","Como registrar um vale para um profissional","Diferencie adiantamento pago de vale quitado.","financeiro",["Na aba Vales & Pagamentos, clique em Novo vale. Escolha o profissional, o valor, a data, a forma de pagamento e a descrição.","O vale representa um valor adiantado à pessoa. Estar pago no financeiro não significa que já foi compensado em suas comissões.","A lista de vales separa Em aberto, Parcial e Quitado. Os valores compensados são registrados durante a quitação do saldo acumulado do profissional."]],["quitar-comissao","comissoes","Como conferir e registrar uma quitação","Revise o saldo acumulado e a compensação dos vales.","financeiro",["Na tabela de comissões, use Conferir quitação. A prévia mostra comissões acumuladas, pagamentos anteriores, vales e o valor que será registrado como pagamento.","Os vales mais antigos são compensados primeiro. Se a comissão não cobrir todo o adiantamento, o vale pode permanecer parcialmente em aberto.","Confira os valores e use Registrar quitação do saldo acumulado. A ação grava o histórico financeiro e não transfere dinheiro. Se o saldo mudou desde a prévia, atualize e confira novamente."]],["periodos-desempenho","desempenho","Como comparar períodos no desempenho","Consulte atendimentos, receita e comissão por dia ou semana.","desempenho",["Em Meu desempenho, escolha Hoje, 7 dias, Mês, 30 dias, 90 dias ou um período personalizado. Os resultados usam os atendimentos concluídos dentro do período.","O gráfico pode ser agrupado por dia ou semana. No olho ao lado de cada profissional, consulte o histórico do mesmo período, incluindo concluídos, cancelados, faltas e reservas. Cada atendimento mostra cliente, serviços, data, horário e valor; abra os detalhes para conferir o protocolo e os dados registrados.","O saldo acumulado a pagar considera todo o histórico, enquanto a comissão e os vales do período seguem o filtro. Os rótulos distinguem essas bases de cálculo."]],["metas","desempenho","Como acompanhar metas da empresa e da equipe","Defina objetivos mensais para a empresa inteira ou para um profissional.","desempenho",["Em Meu desempenho, use Nova meta. Escolha Empresa inteira ou Profissional, o tipo de meta e o objetivo mensal. A meta começa no mês atual da empresa.","No dia 1º, um novo mês começa com o mesmo objetivo e seu próprio progresso. Apenas atendimentos concluídos contam: a meta de faturamento soma os valores finais e a de atendimentos conta as conclusões. O filtro exibe os meses correspondentes, cada um com o resultado do mês completo.","Editar altera o mês atual e os próximos. Desative Meta ativa para pausar e retome pela seção Metas pausadas. Excluir encerra a meta; os meses anteriores ficam preservados. No resumo do Dashboard, a meta da empresa tem prioridade sobre a soma das metas individuais da mesma métrica."]],["programa-pontos","fidelidade","Como configurar o programa de fidelidade","Combine pontos por valor gasto e por atendimento.","fidelizacao",["Em Fidelização, abra Configurar. Defina os pontos por valor gasto e por atendimento, a meta de pontos, o tipo de recompensa e a validade do cupom.","Os ganhos por valor e por atendimento podem se somar. A conclusão de um atendimento em um programa ativo acumula pontos e pode emitir até um cupom. Os pontos excedentes permanecem no saldo.","Apenas um programa fica ativo por vez. Cupons percentuais, de valor fixo e de serviço grátis possuem configurações próprias. Confira o benefício antes de ativar o programa."]],["usar-cupom","fidelidade","Como emitir e usar um cupom","Acompanhe o saldo, a validade e o atendimento de resgate.","fidelizacao",["No Ranking, acompanhe os pontos de cada cliente. Perto do prêmio destaca quem atingiu ao menos 70% da meta do programa.","Quando houver saldo suficiente, um cupom pode ser emitido manualmente. A emissão consome os pontos necessários e preserva o excedente. A aba Cupons mostra código, validade e situação.","Para usar um cupom, abra o atendimento confirmado e clique em Concluir atendimento. Escolha um benefício disponível para o cliente e confira o desconto. O uso só é registrado quando a conclusão é salva."]],["publicar-site","site","Como revisar e publicar sua página","Saiba a diferença entre salvar o rascunho e publicar.","site",["Em Meu Site, abra Configurações. Preencha nome, contato, apresentação, endereço, imagens e links. Salvar atualiza o rascunho da página.","Use Visualizar prévia para revisar o conteúdo salvo. A prévia não registra visitas nas métricas. Quando estiver pronto, o proprietário usa Publicar página ou Publicar alterações.","Alterar o endereço do site no rascunho não troca imediatamente a página pública. O novo endereço passa a valer após a publicação. Retirar do ar preserva os agendamentos e as configurações."]],["metricas-site","site","O que as métricas do site contabilizam","Acompanhe visitas, clientes e agendamentos públicos.","site",["O Painel de Meu Site mostra acessos, clientes distintos que agendaram, agendamentos confirmados pelo site e taxa de agendamento nos últimos 30 dias.","A taxa divide a quantidade de agendamentos públicos pelos acessos registrados. O gráfico apresenta as contagens de cada dia no fuso da empresa.","As prévias e os agendamentos feitos pela equipe no painel não entram nesses indicadores. Os dados descrevem o uso registrado da página, sem estimar visitantes externos."]],["gerar-campanha","marketing","Como criar uma campanha com IA","Gere os textos, revise a oferta e salve um rascunho.","marketing",["Abra Marketing IA e selecione Campanhas. Descreva o que deseja promover e escolha o tom da mensagem. A IA só é consultada quando você clicar em Gerar campanha.","O resultado pode incluir nome, oferta e textos para WhatsApp, Instagram, Stories e notificação. Confira preços, condições e promessas antes de usar o conteúdo.","Você pode copiar os textos ou salvar um rascunho para revisão. Gerar ou salvar a campanha não envia mensagens aos clientes. A disponibilidade de geração depende da configuração e do limite diário da empresa."]],["automacoes-fila","marketing","Como diferenciar automações e fila de respostas","Planeje rotinas e acompanhe as respostas do atendimento.","marketing",["Na aba Automações, prepare textos e preferências de confirmações, lembretes, recuperação, aniversários e fidelidade. As configurações ficam em rascunho; marcar ou salvar uma rotina não inicia envios.","A Fila de envios mostra as respostas reais do atendimento WhatsApp via Meta, com situação, tentativas e data. Ela não representa campanhas disparadas pelo Marketing.","Use os filtros Pendentes, Enviadas, Com falha e Todas para consultar a fila. Quando houver falha, confira a operação do canal de atendimento."]],["consultar-ia","consultor","Como conversar com o Consultor IA","Faça perguntas a partir dos dados da empresa.","consultor",["No Consultor IA, escreva uma pergunta sobre seus resultados ou escolha uma sugestão. A pergunta só é enviada ao provedor quando você usa o botão de envio.","As respostas usam informações agregadas da empresa, como atendimentos, faturamento, catálogo e programa de fidelidade. A seção Dados usados nesta resposta apresenta o período e as bases consultadas.","O consultor pode sugerir ações e atalhos. Nenhuma alteração é executada automaticamente. Confira as sugestões e abra a área correspondente quando quiser agir."]],["limite-ia","consultor","Como funciona o limite diário de gerações","Consulte a disponibilidade sem consumir uma geração.","configuracoes",["Em Configurações, abra Uso de IA para ver o limite diário, o total utilizado e o saldo disponível. O limite é compartilhado pelas ferramentas de IA da empresa.","Abrir uma tela, ler o histórico ou consultar a disponibilidade não chama o provedor. A geração começa após uma ação explícita, como Gerar campanha ou enviar uma pergunta.","A cota é renovada à meia-noite UTC. Se a IA estiver desativada, sem configuração ou sem saldo diário, o painel explica a situação e não inicia uma geração."]],["dados-negocio","configuracoes","Como editar os dados operacionais e fiscais","Mantenha os dados internos separados da página pública.","configuracoes",["Em Configurações, abra Negócio. O proprietário pode editar telefone administrativo, meta mensal, documento, nome fantasia e razão social.","Esses dados são internos e não substituem as informações públicas de Meu Site. Revise cada área conforme o uso pretendido.","Os convites para avaliação e o relatório semanal são preferências em rascunho. O painel informa quando a execução automática ainda não está habilitada."]],["aparencia","configuracoes","Como escolher entre claro, escuro e sistema","Ajuste a aparência para o dispositivo que você usa.","configuracoes",["Use o ícone de aparência no cabeçalho ou abra Configurações e Aparência. Escolha Claro, Escuro ou Sistema.","Sistema acompanha a preferência de aparência do dispositivo. A escolha fica disponível neste navegador e não altera os dados da empresa.","O menu se adapta à largura da tela. No celular, use o botão do cabeçalho para abrir a navegação; no computador, o controle de recolher reduz a barra lateral."]],["canal-whatsapp","whatsapp","Como consultar a conexão do WhatsApp","A operação do canal depende do acesso autorizado.","dispositivo",["A conexão do WhatsApp é operada por contas de administração autorizadas do Orion. Quando esse acesso estiver disponível, o menu Conectar WhatsApp abre o fluxo existente de dispositivo.","Siga o estado apresentado pelo assistente de conexão. Um código ou QR Code pode expirar; consulte a tela para verificar a etapa atual antes de tentar novamente.","Os acessos comuns da empresa não recebem automaticamente permissão para operar dispositivos. O cadastro de profissionais da agenda é independente da administração do canal."]],["respostas-whatsapp","whatsapp","Onde acompanhar mensagens pendentes ou com falha","Consulte a fila real de respostas Meta.","marketing",["Em Marketing IA, abra Fila de envios. A lista reúne respostas do canal Meta que já entraram no processamento do atendimento.","Cada registro mostra o final do telefone, a situação, o número de tentativas e, quando aplicável, a próxima tentativa. O painel preserva o número completo do destinatário nessa listagem.","O filtro Com falha identifica respostas que exigem atenção da operação. Salvar um rascunho de campanha não adiciona uma mensagem a essa fila."]],["configurar-atendimento","atendimento","Como preparar o atendimento do Orion","Revise o conhecimento do negócio antes de publicar uma versão.","empresa",["Abra Configurar atendimento no menu Atendimento Orion. Essa área mantém as informações e regras que o assistente usa para responder sobre a empresa.","Revise o conteúdo, os serviços e as orientações aplicáveis ao negócio. Use o simulador para conferir como as respostas se comportam com perguntas reais de teste.","As configurações de atendimento seguem seu próprio fluxo de revisão e publicação. Salvar a apresentação de Meu Site não publica automaticamente uma versão do atendimento."]],["testar-audio","atendimento","Como testar respostas de texto e áudio","Use o simulador para conferir o atendimento configurado.","ai",["Abra Testar atendimento para usar o simulador existente do Orion. Escolha os controles de texto e áudio disponíveis para sua configuração.","Faça perguntas que representem o uso do seu negócio: serviços, horários, condições e dúvidas frequentes. Revise se a resposta está coerente com as informações cadastradas.","A disponibilidade de áudio e do provedor depende da configuração do servidor. Uma mensagem de indisponibilidade indica que é necessário revisar a integração antes de usar o recurso."]],["catalogo-pedidos","catalogo","Como acessar o catálogo comercial e os pedidos","Encontre o módulo de comércio já existente no Orion.","catalogo",["O menu Catálogo e pedidos mantém o módulo comercial do Orion. Seus produtos e pedidos são separados dos serviços de atendimento cadastrados na Agenda.","Consulte a área correspondente para revisar catálogo e situação dos pedidos. As operações dependem da ativação do módulo e das permissões da empresa.","Se o catálogo estiver desativado pelo servidor, o painel informa a indisponibilidade. Cadastrar um serviço na Agenda não cria automaticamente um produto comercial."]],["cadastros-avancados","configuracoes","Onde administrar telefones autorizados e folgas","Encontre os controles específicos do atendimento Orion.","cadastros",["Em Configurações, abra Administração e use Administração do atendimento. Essa área reúne os telefones autorizados e os períodos de folga dos profissionais.","A consulta e a edição respeitam o acesso à empresa. Somente o proprietário e a administração podem alterar os telefones autorizados da empresa vinculada à conta.","Para serviços, profissionais, horários e bloqueios, use as abas correspondentes no menu de gestão. Os links antigos de cadastros continuam abrindo a área administrativa."]],["empresa-da-conta","conta","Como acessar a empresa da minha conta","Seu negócio fica vinculado ao seu acesso.","dashboard",["Cada conta acessa uma única empresa. O nome do negócio aparece no topo do menu, sem precisar selecionar um estabelecimento.","A agenda, os clientes, o financeiro e as configurações pertencem à empresa vinculada à conta autenticada.","Se o painel informar um problema no vínculo, verifique novamente ou entre com a conta da empresa. Dados de outro negócio não são escolhidos automaticamente."]],["permissoes","conta","O que cada papel pode fazer","Entenda proprietário, editor e leitor.","funcionarios",["O proprietário administra o acesso da equipe e a publicação da página pública. O Editor executa as operações de gestão permitidas pelo módulo. O Leitor consulta os dados, com controles de gravação desabilitados.","Algumas preferências, como dados fiscais e operacionais, ficam restritas ao proprietário. Operações de infraestrutura do Orion podem exigir acesso de administração.","Os convites para Editor ou Leitor precisam ser aceitos e aprovados. A leitura de notificações é individual, por isso um leitor pode marcar seus próprios avisos como lidos sem alterar os agendamentos."]]];
  const releaseNotes=[["feature","Gestão em um só painel","Agenda, clientes, serviços e equipe passam a usar uma navegação comum para celular, tablet e computador.",["A barra lateral reúne as áreas de gestão e os módulos já existentes de atendimento Orion.","O tema pode ser claro, escuro ou acompanhar o dispositivo."],"dashboard"],["feature","Página pública com revisão antes de publicar","A apresentação do negócio pode ser salva, conferida em prévia e publicada pelo proprietário.",["As métricas separam acessos e confirmações pelo site público.","As prévias ficam fora da contagem de visitas e não criam reservas públicas."],"site"],["feature","Comissões, vales e quitações","A gestão financeira ganha uma conferência do saldo acumulado de cada profissional.",["A quitação registra a compensação de vales por ordem de antiguidade.","Os lançamentos vinculados preservam o histórico da operação, sem realizar transferência externa."],"financeiro"],["feature","Pontos e cupons de fidelidade","O programa usa os atendimentos concluídos para acumular pontos e emitir benefícios.",["Os pontos por valor e por atendimento podem ser combinados.","Cada conclusão gera no máximo um cupom automático e mantém os pontos excedentes."],"fidelizacao"],["improvement","Mais formas de organizar a agenda","Calendário, lista e visão por profissional compartilham os dados reais da agenda.",["O modo tablet oferece uma visualização dedicada.","Bloqueios recorrentes podem ser removidos por ocorrência, a partir de uma data ou por série."],"agenda"],["improvement","Campanhas revisáveis e fontes da IA","As ferramentas de IA geram conteúdo a partir de uma ação explícita e mostram a base consultada.",["Campanhas podem ser copiadas ou salvas como rascunho.","As rotinas de automação preparadas no painel continuam identificadas como rascunhos."],"marketing"],["fix","Confirmação de reserva com dados preservados","Uma falha de confirmação mantém a mesma reserva disponível para conferência.",["O formulário evita confirmar uma reserva anterior com dados que tenham sido alterados depois da tentativa.","O protocolo permite conferir o estado na Agenda antes de criar outro agendamento."],"agenda"],["fix","Dados da sua conta durante a navegação","A saída da conta descarta consultas e buscas do contexto anterior.",["Respostas atrasadas não substituem os dados da conta autenticada.","As ações continuam vinculadas ao acesso autorizado da conta."],"dashboard"]];
  const dentalHelpArticles={
    agendar:['agendar','agenda','Como marcar uma consulta odontológica','Do cadastro rápido à reserva na Agenda.','agenda',[
      'Na Agenda, clique em Nova consulta. Busque o paciente por nome, CPF ou celular. Se o cadastro ainda não existir, use Cadastrar paciente aqui.',
      'Escolha o tipo de consulta, o profissional, o procedimento e o horário. Ajuste a duração e, quando houver, selecione a cadeira. Use a observação para orientações administrativas.',
      'Marque a consulta e abra a ficha pela Agenda. Se for o primeiro atendimento da clínica, a mesma tela oferece os atalhos para cadastrar profissional, procedimento e expediente.'
    ]],
    'cadastro-cliente':['cadastro-cliente','clientes','Como cadastrar um paciente e seu responsável','Cadastre o paciente mesmo quando ele ainda não tem telefone.','pacientes-odonto',[
      'Em Pacientes, clique em Novo paciente. Informe o nome e os dados administrativos de que você dispõe. O paciente pode ser cadastrado sem telefone.',
      'Use Responsável legal para incluir o nome, o vínculo e o telefone do responsável. Irmãos podem usar o mesmo telefone e ter fichas independentes.',
      'A ficha reúne cadastro e consultas. A seção Clínica segue a autorização específica de cada profissional.'
    ]],
    profissionais:['profissionais','equipe','Como cadastrar dentistas e configurar horários','Cadastre o profissional antes de montar a agenda.','funcionarios',[
      'Em Profissionais, clique em Novo profissional. Preencha o nome e selecione as especialidades. Se informar o CRO, escolha também a UF.',
      'Configure o expediente e vincule os procedimentos que o dentista realiza. O cadastro de agenda pode existir por conta própria.',
      'Para dar acesso ao painel, use a seção Equipe e permissões. A autorização para registros clínicos é administrada nos Ajustes da clínica.'
    ]],
    'criar-servico':['criar-servico','servicos','Como cadastrar procedimentos odontológicos','Defina duração e quais profissionais podem atender.','servicos',[
      'Em Procedimentos, escolha Novo procedimento. Revise nome, categoria, duração e valor antes de salvar.',
      'Marque os profissionais habilitados. Configure os horários de cada pessoa em Profissionais para que a Agenda encontre horários livres.',
      'Para disponibilizar uma avaliação ou um retorno no site, configure a publicação em Agendamento online.'
    ]]
  };
  const affiliateHelpCategories=[
    ['shopee','Shopee','box'],['ofertas','Ofertas','gift'],['canais','Canais e WhatsApp','link'],
    ['templates','Templates','list'],['automacoes','Automações','repeat'],['conta','Conta e acesso','shield']
  ];
  const affiliateHelpArticles=[
    ['af-shopee','shopee','Como conectar a Shopee','Valide as credenciais da sua conta de afiliados.','afiliados-plataformas',[
      'Abra Plataformas e escolha Shopee. Preencha o App ID e a chave da API da sua conta de afiliados.',
      'Ao salvar, a Orion testa se a conta consegue consultar ofertas. Se a validação falhar, confira as credenciais no Portal de Afiliados da Shopee e tente novamente.',
      'Com a plataforma conectada, abra Ofertas para buscar produtos e preparar o link de afiliado.'
    ]],
    ['af-oferta','ofertas','Como preparar uma oferta com card e link','Cole o link do produto, revise a oferta e escolha onde enviar.','afiliados-ofertas',[
      'Em Ofertas, cole o link de uma das lojas disponíveis ou busque um produto no Catálogo Shopee. Confira o nome, o preço e a imagem; complete os campos que a loja não informou.',
      'Escolha o template e uma sugestão de frase ou escreva a sua. A Shopee conectada gera seu link de afiliado; para outras lojas, informe o link próprio do seu programa de afiliados.',
      'Selecione um, vários ou todos os destinos habilitados e clique em Enviar. Acompanhe o resultado de cada publicação na própria tela ou em Fila e histórico. Você também pode copiar a legenda e baixar o card.'
    ]],
    ['af-whatsapp','canais','Como vincular um aparelho do WhatsApp','Use o mesmo fluxo de conexão da Orion, por QR Code ou código.','afiliados-whatsapp',[
      'Abra Conexões e destinos, escolha Gerenciar WhatsApp e crie o dispositivo da empresa. Abra a conexão e escolha QR Code ou código, conforme as opções mostradas.',
      'No celular, abra Aparelhos conectados no WhatsApp e conclua o vínculo. Volte à Orion e confira se a conexão aparece como Conectado.',
      'O aparelho fica vinculado à empresa selecionada. Em Destinos, escolha um grupo administrado por essa conta ou informe o link do canal e verifique a administração para habilitar os envios.'
    ]],
    ['af-destino','canais','Como cadastrar um canal ou grupo','Configure o destino e confira o estado da administração.','afiliados-conexoes',[
      'Em Conexões e destinos, informe o nome do destino, selecione a plataforma e preencha a identificação ou o link solicitado.',
      'Para Telegram, conecte um bot dedicado e torne a conta e o bot administradores do destino. Use o identificador exibido pelo canal ou grupo.',
      'Para WhatsApp, consulte os grupos da conta conectada ou informe o link do canal e verifique a administração. Depois de salvar e verificar o destino, ele fica disponível para seleção em Ofertas.'
    ]],
    ['af-template','templates','Como editar a legenda e o card','Altere o texto, o formato e a identidade visual da oferta.','afiliados-templates',[
      'Abra Templates e edite um modelo existente ou crie um novo. Use as variáveis disponíveis para inserir título, preços, vendas e link da oferta.',
      'Escolha a marca e o formato da imagem, salve e volte a Ofertas para conferir a prévia com um produto.',
      'Para ver como as informações aparecem juntas, revise o card e a legenda antes de publicar.'
    ]],
    ['af-automacao','automacoes','Como configurar a frequência e as categorias','Escolha categorias da Shopee, horário, intervalo, template e destinos.','afiliados-automacoes',[
      'Entre em Automações e escolha Nova automação. Defina o intervalo, os dias, a janela de publicação e o template usado.',
      'Marque as categorias que deseja publicar ou use Selecionar todas. Escolha entre os destinos habilitados. A tela informa quando algum destino exige configuração adicional.',
      'Revise a regra antes de ativar e acompanhe os estados em Fila e histórico.'
    ]],
    ['af-fila','automacoes','Como acompanhar a fila de publicações','Veja o que está em revisão, programado, publicado ou com erro.','afiliados-fila',[
      'Abra Fila e histórico e use os filtros para encontrar as publicações pendentes, confirmadas ou que precisam de atenção.',
      'Confira o destino, o horário e o detalhe de cada ocorrência. Use a revisão quando a publicação estiver aguardando aprovação.',
      'Se um envio estiver sem confirmação, confira o canal antes de tentar publicar novamente.'
    ]],
    ['af-layout','conta','Como personalizar o painel de Afiliados','Escolha o tema, o layout e os atalhos desta conta.','member',[
      'Abra Minha conta > Aparência para escolher Claro, Escuro ou Sistema. Em Layout de navegação, selecione Clássico ou Aplicativo.',
      'No Aplicativo, personalize quatro atalhos e salve. Abra Perfil para encontrar as demais áreas, Minha conta e Sair com segurança.'
    ]]
  ];
  const affiliateReleaseNotes=[
    ['feature','Shopee em Plataformas','Conecte sua conta de afiliados no painel.',
      ['Valide as credenciais da API e busque produtos por categoria ou link.'],'afiliados-plataformas'],
    ['feature','Ofertas com prévia','Confira a legenda, o card e o link antes de publicar.',
      ['Revise o desconto, a avaliação e as vendas quando esses dados estiverem disponíveis.'],'afiliados-ofertas'],
    ['feature','Templates de publicação','Personalize os modelos de legenda e imagem.',
      ['Use as variáveis do produto e confira o resultado na prévia da oferta.'],'afiliados-templates'],
    ['feature','Automações por categoria','Escolha o que publicar e em quais horários.',
      ['Selecione categorias da Shopee, destinos, template e frequência.','Confira as ocorrências em Fila e histórico.'],'afiliados-automacoes'],
    ['improvement','Conexões e destinos','O WhatsApp usa a tela de dispositivos da Orion.',
      ['Vincule o aparelho da empresa e confira o estado de cada destino.'],'afiliados-conexoes'],
    ['fix','Carregamento dentro da Orion','As páginas de Afiliados abrem diretamente no painel.',
      ['As telas usam o carregamento padrão da Orion e acompanham o tema e o layout escolhidos.'],'dashboard']
  ];
  const currentHelpCategories=()=>affiliateWorkspace()?affiliateHelpCategories:helpCategories;

  function currentHelpArticles(){
    if(affiliateWorkspace())return affiliateHelpArticles;
    return dentalWorkspace()?helpArticles.map(article=>dentalHelpArticles[article[0]]||article):helpArticles;
  }
  const normalizedSearch=value=>String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('pt-BR');
  function helpCategory(id){return currentHelpCategories().find(item=>item[0]===id)||['','Orientação','book'];}
  function helpCard(article,featured=false){return '<button type="button" class="os-help-card '+(featured?'os-help-featured':'')+'" data-os-help-article="'+article[0]+'"><span class="os-badge os-neutral">'+helpCategory(article[1])[1]+'</span><h2>'+esc(article[2])+'</h2><p>'+esc(article[3])+'</p><span class="os-help-card-footer"><span>'+icon('clock')+'1 min de leitura</span><span>Ler '+icon('arrow')+'</span></span></button>';}
  function renderHelp(){
    const article=currentHelpArticles().find(item=>item[0]===state.filters.helpArticle);if(article){renderHelpArticle(article);return;}
    bodyHTML('<header class="os-help-hero"><span class="os-badge os-help-count">'+icon('book')+helpArticles.length+' artigos disponíveis</span><h1>Base de conhecimento</h1><p>'+(affiliateWorkspace()?'Aprenda a conectar a Shopee, preparar ofertas, cadastrar canais e agendar publicações.':'Guias práticos para configurar seu negócio e usar o Orion: agenda, equipe, clientes, financeiro e atendimento.')+'</p><div class="os-search">'+icon('search')+'<input id="osHelpSearch" type="search" placeholder="O que você quer aprender?" value="'+esc(state.filters.helpQuery)+'" aria-label="Buscar artigos"></div></header><div class="os-help-categories" role="group" aria-label="Categorias de artigos">'+[['all','Todos','book'],...currentHelpCategories()].map(([id,label,symbol])=>'<button type="button" class="os-pill-tab" data-os-help-category="'+id+'" aria-pressed="'+(state.filters.helpCategory===id)+'">'+icon(symbol)+label+'</button>').join('')+'</div><div id="osHelpResults"></div>');renderHelpResults();
  }
  function renderHelpResults(){const query=normalizedSearch(state.filters.helpQuery),category=state.filters.helpCategory,articles=currentHelpArticles(),list=articles.filter(article=>(category==='all'||article[1]===category)&&(!query||normalizedSearch(article[2]+' '+article[3]+' '+article[5].join(' ')).includes(query))),featured=!query&&category==='all'?affiliateWorkspace()?[articles[0],articles[1]]:[articles.find(article=>article[0]==='bloquear'),articles[0]]:[];const target=$('osHelpResults');if(!target)return;target.innerHTML='<div class="os-help-results-heading"><p>'+list.length+' artigo'+(list.length===1?' encontrado':'s encontrados')+'</p></div>'+(featured.length?'<section class="os-help-featured-grid" aria-label="Artigos em destaque">'+featured.map(article=>helpCard(article,true)).join('')+'</section>':'')+(list.length?'<section class="os-help-grid" aria-label="Artigos">'+list.filter(article=>!featured.some(item=>item[0]===article[0])).map(article=>helpCard(article)).join('')+'</section>':'<section class="os-card">'+empty('search','Nenhum artigo encontrado','Tente buscar por outro termo ou escolha outra categoria.')+'</section>');}
  function renderHelpArticle(article){const category=helpCategory(article[1]),articles=currentHelpArticles(),related=[...articles.filter(item=>item[0]!==article[0]&&item[1]===article[1]),...articles.filter(item=>item[0]!==article[0]&&item[1]!==article[1])].slice(0,3);bodyHTML('<article class="os-help-article">'+button('Voltar para a base','help-back','os-ghost','left')+'<header><span class="os-badge os-neutral">'+category[1]+'</span><h1>'+esc(article[2])+'</h1><p class="os-help-article-meta">'+icon('clock')+'1 min de leitura <span>Guia da gestão Orion</span></p></header><div class="os-help-prose">'+article[5].map(paragraph=>'<p>'+esc(paragraph)+'</p>').join('')+'</div><div class="os-form-actions">'+routeButton('Abrir '+routeLabel(article[4]),article[4],'os-outline',category[2])+'</div><section class="os-help-related"><h2>Continue lendo</h2><div>'+related.map(item=>'<button type="button" data-os-help-article="'+item[0]+'"><strong>'+esc(item[2])+'</strong><span>Ler '+icon('arrow')+'</span></button>').join('')+'</div></section><section class="os-card os-help-article-footer"><h3>Precisa consultar seus dados?</h3><p>Abra a área correspondente do painel para conferir os registros da sua empresa.</p>'+routeButton('Voltar ao painel','dashboard','os-outline os-small','dashboard')+'</section></article>');}
  function openHelpArticle(id){if(!currentHelpArticles().some(article=>article[0]===id))return;state.filters.helpArticle=id;renderHelp();window.scrollTo({top:0,behavior:'instant'});}
  const guidanceMeta=summary=>'<p class="os-help-article-meta"><span class="os-guidance-meta-summary">'+icon('book')+'<span>'+esc(summary)+'</span></span><span class="os-guidance-meta-scope">Serviços de assinaturas</span></p>';
  function renderWhatsAppWarmup(){
    if(!routePermitted('aquecimento'))return;
    const paragraphs=items=>items.map(text=>'<p>'+esc(text)+'</p>').join('');
    const step=(number,title,body)=>'<section class="os-section-gap" data-os-guidance-step="'+number+'" aria-labelledby="osWarmupStep'+number+'"><h2 id="osWarmupStep'+number+'">'+number+'. '+esc(title)+'</h2>'+body+'</section>';
    const example='<div class="os-card os-table-scroll"><table class="os-table" style="min-width:0" data-os-warmup-example aria-describedby="osWarmupExampleNote"><caption>Exemplo ilustrativo de progressão manual</caption><thead><tr><th scope="col">Dia</th><th scope="col">Contatos</th></tr></thead><tbody>'+[10,20,50,80,100].map((volume,index)=>'<tr><th scope="row">'+(index+1)+'</th><td>'+volume+'</td></tr>').join('')+'</tbody></table></div>';
    bodyHTML('<article class="os-help-article" data-os-guidance="warmup">'+routeButton('Base de conhecimento','ajuda','os-ghost','left')+
      '<header><span class="os-badge os-neutral">WhatsApp</span><h1>Aquecimento</h1>'+guidanceMeta('Guia de uso manual')+'</header>'+
      '<div class="os-help-prose">'+paragraphs(['Prepare a presença da sua empresa no WhatsApp e acompanhe conversas reais antes de ampliar o atendimento. Este roteiro de uso manual reúne os cuidados para organizar essas ações no aplicativo.'])+
      step(1,'Complete o perfil da empresa',paragraphs(['No WhatsApp Business, confira nome, foto, descrição, horário de atendimento e canais de contato. Use informações verdadeiras e atualizadas para que as pessoas reconheçam quem está falando.','Verifique se o número e o aparelho estão sob controle da empresa antes de conectar ferramentas de atendimento.']))+
      step(2,'Comece com interações conhecidas',paragraphs(['Nos dias 1 e 2 do exemplo, converse manualmente com pessoas que conhecem a empresa e autorizaram seu contato. Respeite pedidos para parar de receber mensagens.','Participe de grupos legítimos dos quais você já faz parte. Use status e chamadas quando fizerem sentido para essas relações, respeitando as preferências de cada pessoa. Não crie conversas artificiais apenas para aumentar a atividade do número.']))+
      step(3,'Revise a progressão com cuidado',paragraphs(['Entre os dias 2 e 5 do roteiro, avalie a necessidade de ampliar as conversas e a capacidade de responder a cada pessoa. Prepare texto, imagem, áudio, documento ou vídeo conforme o assunto e a preferência do contato. Reserve intervalos para ler as respostas e atender cada pessoa. A tabela ilustra uma progressão de contatos.'])+example+
        '<div class="os-notice os-section-gap">'+icon('info')+'<p id="osWarmupExampleNote">As quantidades de contatos da tabela e prazos como 7 ou 14 dias são exemplos de organização. Esses exemplos não são limites oficiais nem metas obrigatórias e não garantem entrega, aprovação ou proteção contra restrições. Cada contato precisa ter autorizado as mensagens; ajuste o ritmo às conversas reais.</p></div>')+
      step(4,'Confira o uso antes de conectar',paragraphs(['Faça uma revisão do perfil, das conversas e das permissões antes de usar o número no Orion. Considere as respostas das pessoas e os avisos do WhatsApp nessa avaliação.','Quando estiver pronto para conferir a conexão, abra Meus Dispositivos e acompanhe a situação do número no painel.'])+'<div class="os-form-actions">'+routeButton('Meus Dispositivos','dispositivos','os-outline','phone')+'</div>')+
      '<section class="os-section-gap" aria-labelledby="osWarmupMistakes"><h2 id="osWarmupMistakes">Erros a evitar</h2><ul>'+[
        'Começar com mensagens em massa antes de estabelecer o atendimento e a autorização dos destinatários.',
        'Usar listas compradas ou contatos que não deram autorização para receber mensagens da empresa.',
        'Enviar promoções inesperadas ou insistir depois de um pedido de interrupção.',
        'Conectar vários sistemas sem conferir a compatibilidade e o que cada um está autorizado a fazer.',
        'Usar automação agressiva ou tentar contornar avisos e restrições da plataforma.'
      ].map(text=>'<li>'+esc(text)+'</li>').join('')+'</ul></section>'+
      '<section class="os-section-gap" aria-labelledby="osWarmupSignals"><h2 id="osWarmupSignals">Quando interromper e revisar</h2>'+paragraphs(['Demora incomum, mensagens sem entrega, pouca resposta ou alertas no aplicativo são motivos para revisar o uso. Esses sinais podem ter causas diferentes e não comprovam, por si só, uma restrição.','Interrompa a expansão dos envios, confira a conexão, os avisos da plataforma e se as pessoas esperam o contato. Diante de um aviso do WhatsApp, siga as instruções oficiais mostradas no aplicativo.'])+'</section>'+
      '<section class="os-help-related" aria-labelledby="osWarmupOfficial"><h2 id="osWarmupOfficial">Orientações oficiais</h2><ul><li><a class="os-inline-link" href="https://whatsappbusiness.com/policy/" target="_blank" rel="noopener noreferrer" aria-label="Política de mensagens do WhatsApp Business (abre em nova aba)">Política de mensagens do WhatsApp Business'+icon('external')+'</a></li><li><a class="os-inline-link" href="https://www.whatsapp.com/legal/messaging-guidelines" target="_blank" rel="noopener noreferrer" aria-label="Diretrizes de mensagens do WhatsApp (abre em nova aba)">Diretrizes de mensagens do WhatsApp'+icon('external')+'</a></li></ul></section></div></article>');
  }
  function renderWhatsAppAvoidBan(){
    if(!routePermitted('evitar-banimento'))return;
    const paragraphs=items=>items.map(text=>'<p>'+esc(text)+'</p>').join('');
    const tip=(number,title,body)=>'<section class="os-section-gap" data-os-guidance-tip="'+number+'" aria-labelledby="osAvoidBanTip'+number+'"><h2 id="osAvoidBanTip'+number+'">'+number+'. '+esc(title)+'</h2>'+body+'</section>';
    const action=(label,route,symbol)=>'<div class="os-form-actions">'+routeButton(label,route,'os-outline',symbol)+'</div>';
    bodyHTML('<article class="os-help-article" data-os-guidance="avoid-ban">'+routeButton('Base de conhecimento','ajuda','os-ghost','left')+
      '<header><span class="os-badge os-neutral">WhatsApp</span><h1>Evitar Banimento</h1>'+guidanceMeta('Orientações de uso')+'</header>'+
      '<div class="os-help-prose">'+paragraphs(['Revise a autorização dos contatos, as ferramentas conectadas e a capacidade de atendimento da empresa. Estas dez orientações ajudam a organizar a comunicação com quem espera receber suas mensagens.'])+
      '<div class="os-notice">'+icon('info')+'<p>Esses cuidados não garantem proteção contra restrições. As políticas e os avisos oficiais do WhatsApp devem orientar o uso do número.</p></div>'+
      tip(1,'Confira as ferramentas conectadas',paragraphs(['Defina quais automações serão operadas pelo Orion e os responsáveis na equipe. Revise quais sessões e ferramentas usam o número, quem tem acesso e quais ações cada integração realiza. Confira a compatibilidade antes de combinar sistemas e mantenha apenas as conexões autorizadas e necessárias à operação.'])+action('Dispositivos','dispositivos','phone'))+
      tip(2,'Peça autorização antes do contato',paragraphs(['Peça permissão no cadastro, no atendimento ou em outro canal já autorizado antes de iniciar mensagens pelo WhatsApp. Explique a finalidade do contato e respeite a decisão de parar de receber mensagens.','Exemplo: “Você autoriza receber pelo WhatsApp os avisos sobre sua assinatura? Você pode pedir para interromper a qualquer momento.”']))+
      tip(3,'Personalize com informações reais',paragraphs(['Use o nome confirmado da pessoa e o contexto da solicitação ou da assinatura para tornar a mensagem relevante. Confira o destinatário, os dados e o motivo do contato antes de enviar; a personalização deve refletir a conversa real.','Exemplo: “Olá, Ana. Sobre a renovação da assinatura que você consultou ontem, posso esclarecer alguma condição?”']))+
      tip(4,'Prepare os números novos',paragraphs(['Complete o perfil com informações verdadeiras, confira o controle do número e comece pelas conversas autorizadas. O guia de Aquecimento reúne um roteiro manual para organizar essa preparação.'])+action('Aquecimento','aquecimento','book'))+
      tip(5,'Acompanhe a conexão e as respostas',paragraphs(['Observe desconexões, erros de entrega, demora incomum e queda de interação. Esses sinais podem ter causas técnicas ou estar relacionados à expectativa dos contatos; confira a situação antes de ampliar os envios. Abra Diagnósticos para consultar os recursos de verificação disponíveis.'])+action('Diagnósticos','diagnosticos','monitor'))+
      tip(6,'Dê contexto a cobranças e ofertas',paragraphs(['Ao falar de Pix, boleto ou promoção, identifique a empresa e explique a relação com a assinatura ou com o pedido da pessoa. Apresente valores, prazos e condições de forma clara quando forem pertinentes, usando informações legítimas e verificáveis.','Exemplo: “Olá, Bruno. Este boleto corresponde à renovação da assinatura que combinamos. O valor e o vencimento estão no documento; posso esclarecer a cobrança?”']))+
      tip(7,'Siga os canais oficiais de revisão',paragraphs(['Se o WhatsApp apresentar uma restrição, leia o aviso e use os canais oficiais indicados no aplicativo para solicitar análise. Mantenha nome, foto e demais informações do perfil verdadeiros e consistentes com a empresa, reunindo o contexto necessário à revisão.']))+
      tip(8,'Organize o acompanhamento da conversa',paragraphs(['Combine a frequência com a finalidade autorizada e com a necessidade de cada conversa. Este exemplo pode ajudar a planejar o atendimento:'])+'<ol><li>Comece com uma saudação e explique o motivo do contato autorizado.</li><li>Algumas horas depois, acompanhe o assunto se houver uma pendência e a pessoa esperar essa mensagem.</li><li>No dia seguinte, conclua o assunto quando ainda fizer sentido para o atendimento.</li></ol>'+paragraphs(['Essa sequência é ilustrativa e depende da conversa. Se a pessoa pedir para parar ou não houver motivo para nova mensagem, encerre o acompanhamento.']))+
      tip(9,'Considere o momento da comunicação',paragraphs(['Em crises, emergências ou períodos sensíveis, priorize informações pertinentes e verificáveis para quem será atendido. Revise o tom e a oportunidade de uma promoção ou cobrança, mantendo o contato dentro da finalidade autorizada.']))+
      tip(10,'Planeje a capacidade do atendimento',paragraphs(['Defina quem responde às conversas, os horários de atendimento e como as campanhas serão acompanhadas. Organize a operação com os números autorizados e disponíveis para a empresa, respeitando o limite de dispositivos e a capacidade da equipe de responder.','Se houver números adicionais autorizados e capacidade disponível, organize separadamente o atendimento diário e as campanhas, mantendo a identificação da empresa em cada canal.']))+
      '<section class="os-help-related" aria-labelledby="osAvoidBanOfficial"><h2 id="osAvoidBanOfficial">Orientações oficiais</h2><ul><li><a class="os-inline-link" href="https://whatsappbusiness.com/policy/" target="_blank" rel="noopener noreferrer" aria-label="Política de mensagens do WhatsApp Business (abre em nova aba)">Política de mensagens do WhatsApp Business'+icon('external')+'</a></li><li><a class="os-inline-link" href="https://www.whatsapp.com/legal/messaging-guidelines" target="_blank" rel="noopener noreferrer" aria-label="Diretrizes de mensagens do WhatsApp (abre em nova aba)">Diretrizes de mensagens do WhatsApp'+icon('external')+'</a></li></ul></section></div></article>');
  }
  function renderWhatsAppResolveBan(){
    if(!routePermitted('resolver-banimento'))return;
    const paragraphs=items=>items.map(text=>'<p>'+esc(text)+'</p>').join('');
    const step=(number,title,body)=>'<section class="os-section-gap" data-os-guidance-step="'+number+'" aria-labelledby="osResolveBanStep'+number+'"><h2 id="osResolveBanStep'+number+'">'+number+'. '+esc(title)+'</h2>'+body+'</section>';
    const sources=[
      ['Banimento no WhatsApp','https://faq.whatsapp.com/465883178708358'],
      ['Banimento no WhatsApp Business','https://faq.whatsapp.com/723378546580115/'],
      ['Contas temporariamente banidas','https://faq.whatsapp.com/1848531392146538/'],
      ['Recuperação da conta após a liberação','https://faq.whatsapp.com/1297640017664693/'],
      ['Número usado anteriormente por outra pessoa','https://faq.whatsapp.com/465883178708358'],
      ['Aplicativos não oficiais','https://faq.whatsapp.com/1217634902127718/'],
      ['Política de mensagens do WhatsApp Business','https://whatsappbusiness.com/policy/'],
    ].map(([label,url])=>'<li><a class="os-inline-link" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer" aria-label="'+esc(label)+' (abre em nova aba)">'+esc(label)+icon('external')+'</a></li>').join('');
    bodyHTML('<article class="os-help-article" data-os-guidance="resolve-ban">'+routeButton('Base de conhecimento','ajuda','os-ghost','left')+
      '<header><span class="os-badge os-neutral">WhatsApp</span><h1>Resolver Banimento</h1>'+guidanceMeta('Revisão e reconexão')+'</header>'+
      '<div class="os-help-prose">'+paragraphs(['Se o aplicativo informar um banimento, leia o aviso e identifique as instruções disponíveis para o número. Para uma restrição temporária, consulte também a orientação específica na Central de Ajuda oficial.'])+
      '<div class="os-notice">'+icon('info')+'<p>A decisão de banir ou liberar a conta é do WhatsApp. Não pague a pessoas ou serviços que prometem remover o banimento.</p></div>'+
      '<section class="os-section-gap" aria-labelledby="osResolveBanReasons"><h2 id="osResolveBanReasons">Possíveis motivos</h2>'+paragraphs(['As restrições podem estar relacionadas a situações como:'])+'<ul><li>Mensagens indesejadas, repetitivas ou enviadas sem autorização.</li><li>Informações enganosas, fraude ou uso de uma identidade que não corresponde à empresa.</li><li>Aplicativos não oficiais ou coleta de informações sem autorização.</li><li>Outras violações dos Termos de Serviço e das políticas de mensagens do WhatsApp.</li></ul></section>'+
      step(1,'Solicite a revisão no aplicativo, quando disponível',paragraphs(['Abra o aplicativo oficial e, se a tela do banimento oferecer “Solicitar revisão”, use essa opção. Explique o contexto com clareza e informe somente os dados pedidos no próprio aplicativo. Se houver uma verificação do número, conclua essa etapa ali.','Cada solicitação deve tratar de um único número. Acompanhe a resposta no aplicativo ou na notificação enviada pelo WhatsApp. A maioria das revisões é concluída em 24 horas, mas esse prazo pode variar.','Quando o aviso de banimento não oferecer a opção de revisão, a decisão é final e não há recurso disponível. Solicitações em outros canais de suporte não aceleram a análise.']))+
      step(2,'Confirme a liberação e confira a conexão',paragraphs(['Depois que o WhatsApp confirmar a liberação, siga as instruções para verificar novamente o número no aplicativo oficial. Conclua somente as verificações solicitadas ali.','Se usava um aplicativo não oficial, consulte as instruções de migração, remova esse aplicativo e use o WhatsApp ou o WhatsApp Business oficial. A transferência do histórico de conversas de aplicativos não oficiais não é garantida.','Com o número liberado e funcionando no aplicativo, abra Meus Dispositivos e confira o estado da conexão no Orion. Se precisar reconectar, use “Abrir conexão” e siga as opções disponíveis para mostrar e ler o QR Code. A opção “Refazer vínculo” encerra o vínculo atual; use-a apenas quando necessário.'])+'<div class="os-form-actions">'+routeButton('Meus Dispositivos','dispositivos','os-outline','phone')+'</div>')+
      '<section class="os-help-related" aria-labelledby="osResolveBanOfficial"><h2 id="osResolveBanOfficial">Orientações oficiais</h2><ul>'+sources+'</ul></section></div></article>');
  }
  function renderNews(){const labels={feature:'Novidade',improvement:'Melhoria',fix:'Correção'},filter=state.filters.newsFilter,list=(affiliateWorkspace()?affiliateReleaseNotes:releaseNotes).filter(note=>filter==='all'||note[0]===filter);bodyHTML('<section class="os-card os-news-toolbar"><div><h2>'+(affiliateWorkspace()?'O que mudou em Afiliados':'O que mudou no Orion')+'</h2><p>Atualizações desta versão do painel.</p></div>'+routeButton('Base de conhecimento','ajuda','os-outline os-small','book')+'</section><div class="os-help-categories os-news-filters" role="tablist" aria-label="Tipo de atualização">'+[['all','Todos'],...Object.entries(labels)].map(([value,label])=>'<button type="button" role="tab" class="os-pill-tab" aria-selected="'+(filter===value)+'" data-os-news-filter="'+value+'">'+label+'</button>').join('')+'</div><div class="os-news-list">'+list.map(note=>'<article class="os-card os-news-card"><header><span class="os-badge '+(note[0]==='feature'?'os-success':note[0]==='fix'?'os-warning':'os-neutral')+'">'+labels[note[0]]+'</span><h2>'+esc(note[1])+'</h2><p>'+esc(note[2])+'</p></header><div><ul>'+note[3].map(text=>'<li>'+esc(text)+'</li>').join('')+'</ul>'+(subscriptionWorkspace()&&note[4]==='dashboard'?'':routeButton('Abrir '+(affiliateWorkspace()?routeLabel(note[4]):routeNames[note[4]]),note[4],'os-ghost os-small','arrow'))+'</div></article>').join('')+'</div>');}
  function showDialog(type,titleText,content,meta={},wide=false){
    if(state.busy)return false;
    if(subscriptionWorkspace()){toast('Esta função ainda não está disponível para este tipo de negócio.',true);return false;}
    if(!permitted(dialogFeature(type))){toast('Seu plano não inclui este recurso.',true);return false;}
    closeDialog();const d=$('osDialog');
    state.dialog={type,requiredFeature:dialogFeature(type),epoch:state.epoch,tenantId:state.tenantId,trigger:document.activeElement,key:crypto.randomUUID(),...meta};
    d.className='os-dialog'+(wide?' os-dialog-wide':'')+(meta.drawer?' os-sheet':'')+(type==='customer'?' os-customer-dialog':'')+(type==='period'?' os-period-dialog':'')+(meta.agendaSheet?' os-appointment-sheet':'')+(type==='delivery-editor'||type==='delivery-details'||(deliveryPreview()&&['customer','finance'].includes(type))?' os-delivery-dialog':'');
    d.innerHTML='<button type="button" class="os-icon-button os-close" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button><h2 id="osDialogTitle">'+esc(titleText)+'</h2>'+content;
    window.OrionFields?.refresh(d);d.showModal();const opened=state.dialog;setTimeout(()=>{if(state.dialog!==opened)return;if(meta.focusTitle)$('osDialogTitle')?.focus({preventScroll:true});else if(meta.agendaSheet)$('osDialogTitle')?.focus();else d.querySelector('input:not([disabled]),select:not([disabled]),textarea:not([disabled]),button:not(.os-close):not([disabled])')?.focus();},0);return true;
  }
  function closeDialog(force=false){if(state.busy&&!force)return;const d=$('osDialog'),previous=state.dialog;if(d?.open)d.close();if(d)d.replaceChildren();state.dialog=null;if(previous?.trigger?.isConnected)previous.trigger.focus();else if(previous?.type==='professional-history'){const trigger=[...document.querySelectorAll('[data-os-performance-history]')].find(el=>el.dataset.osPerformanceHistory===previous.professional?.id);trigger?.focus();}else if(previous?.appointmentId){const row=[...document.querySelectorAll('[data-os-appointment]')].find(el=>el.dataset.osAppointment===previous.appointmentId);(row||$('osAgendaCount'))?.focus();}}
  function dialogForm(type,content,submitLabel='Salvar',extra='',afterFields=''){
    return '<form class="os-form" data-os-form="'+type+'"><fieldset '+(writable()?'':'disabled')+' class="os-form">'+content+'</fieldset>'+afterFields+'<div class="os-form-message" role="alert"></div><div class="os-form-actions">'+extra+button('Cancelar','close-dialog','os-outline')+'<button type="submit" class="os-button" '+(writable()?'':'disabled')+'>'+esc(submitLabel)+'</button></div></form>';
  }
  function dialogError(error){const dialog=$('osDialog'),target=dialog?.querySelector('.os-form-message'),message=error?.message||String(error);if(target){target.textContent=message;target.scrollIntoView({block:'nearest'});}else if(dialog?.open&&dialog.querySelector('.os-loading'))dialog.querySelector('.os-loading').outerHTML='<div class="os-notice os-error" role="alert">'+icon('info')+'<p>'+esc(message)+'</p></div><div class="os-form-actions">'+button('Fechar','close-dialog','os-outline')+'</div>';else toast(message,true);}
  function requestKey(form,payload){const signature=JSON.stringify(payload);if(form._osRequestKey?.signature!==signature)form._osRequestKey={signature,key:crypto.randomUUID()};return form._osRequestKey.key;}
  function markBusy(form,value){state.busy=value;form.setAttribute('aria-busy',String(value));form.querySelectorAll('button,input,select,textarea').forEach(n=>{if(value){n.dataset.osWasDisabled=String(n.disabled);n.disabled=true;}else if(n.dataset.osWasDisabled!==undefined){n.disabled=n.dataset.osWasDisabled==='true';delete n.dataset.osWasDisabled;}});const close=$('osDialog')?.querySelector('.os-close');if(close)close.disabled=value;}
  async function saveForm(form,operation,message){if(state.busy||!writable())return;const c=context(),d=state.dialog;const error=form.querySelector('.os-form-message');if(error)error.textContent='';markBusy(form,true);let ok=false;
    try{const result=await operation(c);if(!stillAccount(c))return;ok=true;toast(typeof message==='function'?message(result):message);}
    catch(ex){if(stillAccount(c)){if(error)error.textContent=ex.message||'Não foi possível salvar. Tente novamente.';else toast(ex.message,true);}}
    finally{if(stillAccount(c)){markBusy(form,false);if(ok){closeDialog();if(current(c)){if(homePreviewEnabled()&&state.route==='dashboard')await loadHomePreview(context(),dateKey(),{background:true,force:true});else await open(state.route,{keepScroll:true});}}}else{state.busy=false;if(d&&state.dialog===d)closeDialog(true);}}
  }
  function getValues(form){return Object.fromEntries(new FormData(form));}
  // Customer fields reuse the exact original names and IDs; only their presentation changes.
  function customerInputField(label,name,type,value,symbol='',extra='',help=''){
    ({value,extra}=typedField(type,value,extra,name));
    return '<div class="os-field os-client-field" data-field-wrapper>'+
      '<label for="osField-'+name+'">'+esc(label)+'</label>'+
      '<div class="os-client-input'+(symbol?'':' os-client-input-plain')+(type==='date'?' os-client-date':'')+'">'+
        (symbol?'<span class="os-client-input-icon" aria-hidden="true">'+icon(symbol)+'</span>':'')+
        '<input id="osField-'+name+'" name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+extra+'>'+
      '</div>'+(help?'<p class="os-client-hint">'+esc(help)+'</p>':'')+
    '</div>';
  }
  function customerNotesField(value){
    const dental=dentalWorkspace();
    return '<div class="os-field os-client-field"><label for="osField-notes">'+(dental?'Observações administrativas':'Observações')+'</label>'+
      '<div class="os-client-textarea"><textarea id="osField-notes" name="notes" maxlength="2000" placeholder="'+
      (dental?'Ex.: preferência de contato ou horário':'Preferências, alergias e informações importantes...')+'">'+esc(value||'')+'</textarea></div>'+
      (dental?'<p class="os-client-hint">Não registre sintomas, diagnósticos, tratamentos ou exames aqui. Informações clínicas precisam de prontuário protegido.</p>':'')+
      '</div>';
  }
  // created_at is generated once by PostgreSQL for manual, WhatsApp and site records.
  function customerRegisteredAt(value){
    if(typeof value!=='string'||!Number.isFinite(Date.parse(value)))return 'Data de cadastro indisponível';
    return fmtDate(dateKey(new Date(value)))+' às '+timeLabel(value);
  }
  function customerHistoryPanel(record){
    const count=Number(record.completed_appointments),known=Number.isSafeInteger(count)&&count>=0;
    return '<details id="osCustomerServiceHistory" class="os-client-history">'+
      '<summary aria-controls="osCustomerHistoryBody">'+
        '<span class="os-client-history-icon">'+icon('book')+'</span>'+
        '<span class="os-client-history-title"><strong>Histórico de serviços</strong><small>Visitas concluídas, serviços e valores</small></span>'+
        '<span id="osCustomerHistoryCount" class="os-client-history-count">'+
          (known?count+' concluído'+(count===1?'':'s'):'Consultar')+'</span>'+
        '<span class="os-client-history-chevron" aria-hidden="true">'+icon('down')+'</span>'+
      '</summary><div id="osCustomerHistoryBody" class="os-client-history-body" role="region" aria-label="Atendimentos realizados" aria-live="polite">'+
      '<p class="os-help">Expanda para consultar os serviços realizados.</p></div></details>';
  }
  function customerLegacyHistoryPanel(){
    return '<details id="osCustomerLegacyHistory" class="os-client-history">'+
      '<summary aria-controls="osCustomerLegacyBody"><span class="os-client-history-icon">'+icon('book')+'</span>'+
      '<span class="os-client-history-title"><strong>Histórico da agenda antiga</strong><small>Dados importados, separados dos agendamentos da Orion</small></span>'+
      '<span class="os-client-history-chevron" aria-hidden="true">'+icon('down')+'</span></summary>'+
      '<div id="osCustomerLegacyBody" class="os-client-history-body" role="region" aria-label="Histórico da agenda antiga" aria-live="polite">'+
      '<p class="os-help">Expanda para consultar os dados importados.</p></div></details>';
  }
  async function loadCustomerLegacyHistory(d){
    if(d?.type!=='customer'||!d.record||state.dialog!==d||d.legacyLoading)return;
    const c=context(),target=$('osCustomerLegacyBody');if(!target)return;
    d.legacyLoading=true;target.innerHTML=loading('Carregando agenda antiga…');
    try{
      const result=await request(mgmt('/customers/'+encodeURIComponent(d.record.id)+'/legacy-history'));
      if(!stillAccount(c)||!current(c)||state.dialog!==d)return;
      if(!Array.isArray(result?.sources))throw Error('Histórico antigo indisponível.');
      d.legacyLoaded=true;
      target.innerHTML=result.sources.length?result.sources.map(source=>{
        const visits=Array.isArray(source.history)?source.history:[];
        return '<div class="os-client-history-overview"><strong>'+number(source.reported_appointments)+
          ' agendamentos informados pela agenda antiga</strong><small>Total informado: '+money(source.reported_spent_cents)+
          ' · Ticket médio: '+money(source.reported_ticket_cents)+'</small></div>'+
          (!source.history_complete?'<p class="os-client-history-error" role="status">A agenda antiga não forneceu os detalhes de todos os agendamentos deste cliente.</p>':'')+
          '<div class="os-client-history-list">'+visits.map(visit=>'<article class="os-client-history-visit">'+
            '<div class="os-client-visit-heading"><span class="os-client-visit-calendar" aria-hidden="true">'+icon('calendar')+
            '</span><div><strong>'+esc(visit.date||'Data indisponível')+'</strong><small>'+
            (visit.time?'às '+esc(visit.time):'Horário não informado')+'</small><small>'+
            esc(visit.professional||'Profissional não informado')+'</small></div>'+
            '<strong class="os-client-visit-total">'+money(visit.price_cents)+'</strong></div>'+
            '<ul class="os-client-visit-services"><li><span class="os-client-service-dot" aria-hidden="true"></span>'+
            '<div><strong>'+esc(visit.service||'Serviço não informado')+'</strong></div></li></ul></article>').join('')+'</div>';
      }).join(''):'<p class="os-help">Este cliente não tem histórico importado.</p>';
    }catch(error){if(stillAccount(c)&&current(c)&&state.dialog===d)
      target.innerHTML='<p class="os-client-history-error" role="alert">'+esc(error.message||'Não foi possível consultar a agenda antiga.')+'</p>';
    }finally{if(state.dialog===d)d.legacyLoading=false;}
  }
  function customerHistoryVisit(visit){
    const services=rows(visit.services),validDate=typeof visit.start_at==='string'&&Number.isFinite(Date.parse(visit.start_at));
    const date=validDate?fmtDate(dateKey(new Date(visit.start_at)))+' às '+timeLabel(visit.start_at):'Data não disponível';
    const duration=Date.parse(visit.end_at)-Date.parse(visit.start_at),minutes=Number.isFinite(duration)&&duration>0?Math.round(duration/60000):0;
    const discount=number(visit.discount_cents);
    return '<article class="os-client-history-visit">'+
      '<div class="os-client-visit-heading"><span class="os-client-visit-calendar">'+icon('calendar')+'</span>'+
        '<div><strong>'+esc(date)+'</strong><small>'+esc(visit.professional_name||'Profissional não disponível')+
        (minutes>0?' · '+minutes+' min':'')+'</small></div>'+
        '<strong class="os-client-visit-total">'+money(visit.total_cents)+'</strong></div>'+
      '<ul class="os-client-visit-services">'+(services.length?services.map(service=>
        '<li><span class="os-client-service-dot" aria-hidden="true"></span>'+
        '<div><strong>'+esc(service.name||'Serviço registrado')+'</strong><small>'+number(service.duration_min)+' min</small></div>'+
        '<span>'+esc(priceLabel(service.price_cents,service.price_mode_snapshot))+'</span></li>').join(''):
        '<li class="os-client-visit-empty">Os detalhes dos serviços não estão disponíveis neste registro.</li>')+'</ul>'+
      (discount>0?'<div class="os-client-visit-discount"><span>Desconto aplicado</span><strong>− '+money(discount)+'</strong></div>':'')+
      '<div class="os-client-visit-footer"><span>'+icon('check')+' Atendimento finalizado</span>'+
        (visit.protocol?'<small>Protocolo '+esc(visit.protocol)+'</small>':'')+'</div></article>';
  }
  function renderCustomerServiceHistory(d){
    if(state.dialog!==d||d.type!=='customer'||!d.historyData)return;
    const target=$('osCustomerHistoryBody'),counter=$('osCustomerHistoryCount'),data=d.historyData;
    if(!target)return;
    if(counter)counter.textContent=data.total+' concluído'+(data.total===1?'':'s');
    const visits=data.items;
    if(!visits.length){
      target.innerHTML='<div class="os-client-history-empty">'+icon('calendar')+
        '<strong>Nenhum serviço finalizado</strong>'+
        '<p>Quando um atendimento for concluído, os serviços e valores ficarão registrados aqui.</p></div>';
      return;
    }
    target.innerHTML='<div class="os-client-history-overview"><strong>'+data.total+
      (data.total===1?' atendimento realizado':' atendimentos realizados')+
      '</strong><small>Mais recentes primeiro</small></div>'+
      '<div class="os-client-history-list">'+visits.map(customerHistoryVisit).join('')+'</div>'+
      (visits.length<data.total?'<div class="os-client-history-more">'+
      button('Ver mais atendimentos','customer-history-more','os-outline os-small','down')+'</div>':'');
  }
  async function loadCustomerServiceHistory(d,{append=false}={}){
    if(d?.type!=='customer'||!d.record||state.dialog!==d||d.historyLoading)return;
    const c=context(),target=$('osCustomerHistoryBody'),limit=6;
    if(!target)return;
    d.historyLoading=true;d.historyRetryAppend=append;
    if(!append)target.innerHTML=loading('Carregando atendimentos realizados…');
    else{
      const more=target.querySelector('.os-client-history-more');
      if(more)more.innerHTML=loading('Carregando mais atendimentos…');
    }
    try{
      const previous=append&&d.historyData?.items||[];
      const result=await request(mgmt('/customers/'+encodeURIComponent(d.record.id)+'/services?'+query({limit,offset:previous.length})));
      if(!stillAccount(c)||!current(c)||state.dialog!==d)return;
      if(!Array.isArray(result?.items)||!Number.isSafeInteger(Number(result.total))||
         Number(result.total)<0||result.items.length>limit||
         result.items.some(item=>!item||typeof item.id!=='string'||!Array.isArray(item.services)))
        throw Error('Os registros dos serviços não puderam ser confirmados.');
      const seen=new Set(previous.map(item=>item.id));
      if(result.items.some(item=>seen.has(item.id)))throw Error('A lista mudou durante a consulta. Atualize o histórico.');
      d.historyData={items:[...previous,...result.items],total:Number(result.total)};
      renderCustomerServiceHistory(d);
    }catch(error){
      if(stillAccount(c)&&current(c)&&state.dialog===d){
        if(append&&d.historyData){
          renderCustomerServiceHistory(d);
          target.insertAdjacentHTML('beforeend','<div class="os-client-history-error" role="alert"><p>'+
            esc(error.message||'Não foi possível buscar mais atendimentos.')+'</p>'+
            button('Tentar novamente','customer-history-retry','os-outline os-small','refresh')+'</div>');
        }else{
          target.innerHTML='<div class="os-client-history-error" role="alert"><p>'+
            esc(error.message||'Não foi possível consultar os atendimentos.')+'</p>'+
            button('Tentar novamente','customer-history-retry','os-outline os-small','refresh')+'</div>';
        }
      }
    }finally{if(state.dialog===d)d.historyLoading=false;}
  }
  function dentalPatientJourney(record){
    if(!dentalWorkspace()||!record)return '';
    // CRM-only numbers. Do not infer clinical progress or diagnoses from visits.
    const appointments=number(record.total_appointments);
    const completed=number(record.completed_appointments);
    const last=record.last_visit_at&&!Number.isNaN(Date.parse(record.last_visit_at))?
      fmtDate(dateKey(new Date(record.last_visit_at))):'Sem atendimento concluído';
    return '<details class="os-client-more os-dental-journey" aria-label="Jornada administrativa do paciente">'+
      '<summary class="os-client-more-toggle"><span class="os-client-more-icon" aria-hidden="true">'+
      icon('plus')+'<svg class="os-icon os-client-more-minus" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M5 12h14"/></svg></span><span class="os-client-more-text"><span class="os-client-more-label-collapsed">Jornada do paciente</span>'+
      '<span class="os-client-more-label-expanded">Jornada do paciente</span>'+
      '<small>Consultas e atendimentos registrados no Orion</small></span></summary>'+
      '<div class="os-client-extra-fields"><div class="os-stats os-client-stats">'+
      '<div class="os-stat"><strong>'+appointments+'</strong><small>Agendamentos registrados</small></div>'+
      '<div class="os-stat"><strong>'+completed+'</strong><small>Atendimentos concluídos</small></div>'+
      '<div class="os-stat"><strong>'+money(record.total_spent_cents)+'</strong><small>Valor dos atendimentos</small></div>'+
      '</div><p class="os-client-hint">Último atendimento: '+esc(last)+'. Dados administrativos provenientes da agenda e do financeiro do Orion, não de um prontuário clínico.</p></div></details>';
  }
  function mountDeliveryCustomerProfile(record,opened){
    const panel=$('osDeliveryCustomerProfile');
    if(!panel)return;
    let version=0,offset=0;
    const labels={confirmed:'Reservado',dispatched:'Em rota',fulfilled:'Concluído',cancelled:'Cancelado'};
    const modes={counter:'Balcão',pickup:'Retirada',delivery:'Entrega'};
    const channels={pos:'Ponto de venda',phone:'Telefone',attendant:'Atendimento humano',storefront:'Loja pública',manual:'Painel',whatsapp:'WhatsApp'};
    const valid=()=>state.dialog===opened&&deliveryPreview()&&panel.isConnected;
    const control=(name,action,disabled=false)=>'<button type="button" class="os-button os-outline os-small" data-delivery-customer-page="'+action+'" '+(disabled?'disabled':'')+'>'+name+'</button>';
    const row=(name,value)=>'<div class="os-summary-row"><span>'+esc(name)+'</span><strong>'+esc(value)+'</strong></div>';
    async function read(){
      const stamp=++version;
      panel.setAttribute('aria-busy','true');
      panel.innerHTML=loading('Carregando histórico de compras…');
      try{
        const data=await request(apiPath('/delivery/order-customers/'+encodeURIComponent(record.id)+'/profile?'+query({offset})));
        if(!valid()||stamp!==version)return;
        const s=data.summary;
        const stats='<div class="os-delivery-customer-metrics">'+[
          ['Compras concluídas',number(s.completed)],['Total comprado',money(s.purchased_cents)],
          ['Recebido em vendas concluídas',money(s.received_cents)],['Saldo a prazo',money(s.outstanding_cents)],
          ['Pedidos pelo WhatsApp',s.whatsapp_orders==null?'—':number(s.whatsapp_orders)],['Pedidos em aberto',number(s.open_orders)]
        ].map(([label,value])=>'<div class="os-card os-metric"><div class="os-metric-head"><span>'+esc(label)+'</span></div><strong>'+esc(value)+'</strong></div>').join('')+'</div>';
        const details=row('Ticket médio',s.average_ticket_cents==null?'—':money(s.average_ticket_cents))+
          row('Última compra',s.last_purchase_at?fmtDate(dateKey(new Date(s.last_purchase_at))):'—')+
          row('Intervalo médio entre compras',s.average_interval_days==null?'Sem histórico suficiente':new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1}).format(s.average_interval_days)+' dias')+
          row('Pedidos em aberto',number(s.open_orders));
        const list=(heading,items,format,emptyText)=>'<section class="os-delivery-customer-section"><h3>'+heading+'</h3>'+
          (items.length?items.map(format).join(''):'<p class="os-help">'+emptyText+'</p>')+'</section>';
        const history=list('Histórico de pedidos',data.items,item=>'<article class="os-delivery-customer-order">'+
          '<div class="os-summary-row"><strong>Pedido '+esc(item.id.slice(0,8).toUpperCase())+'</strong><strong>'+esc(money(item.total_cents))+'</strong></div>'+
          '<p class="os-help">'+esc(fmtDate(dateKey(new Date(item.created_at)))+' · '+(modes[item.mode]||'—')+' · '+(channels[item.sales_channel]||'Painel'))+'</p>'+
          '<div class="os-summary-row"><span>'+esc(labels[item.status]||item.status)+'</span><span>'+esc(item.receipt_status==='refunded'?'Estornado':item.outstanding_cents>0?'A receber '+money(item.outstanding_cents):item.receipt_status==='paid'?'Recebido':item.pix_state==='pending'?'Pix a conferir':'')+'</span></div></article>',
          'Nenhum pedido vinculado ao cliente.');
        const contact=customerWhatsappLink(record.phone);
        panel.innerHTML=(contact?'<div class="od-crm-contact"><a class="os-button os-outline" href="'+esc(contact)+'" target="_blank" rel="noopener noreferrer">'+icon('phone')+'Conversar no WhatsApp</a></div>':'')+
          stats+'<div class="os-delivery-customer-section">'+details+'</div>'+
          list('Produtos mais comprados',data.favorites,x=>row([x.product,x.variant].filter(Boolean).join(' · '),number(x.quantity)+' un.'),'Sem compras concluídas.')+
          list('Vasilhames com o cliente',data.containers,x=>row(x.name,number(x.quantity)+' un.'),'Nenhum vasilhame pendente.')+
          list('Endereços salvos',data.address_labels,x=>row(x,'Cadastrado'),'Nenhum endereço salvo.')+
          history+(data.offset||data.has_more?'<div class="os-pagination"><span>Página '+(data.offset/data.limit+1)+'</span><div class="os-actions">'+control('Anterior','previous',!data.offset)+control('Próxima','next',!data.has_more)+'</div></div>':'');
        panel.dataset.pageSize=String(data.limit);
      }catch(error){
        if(valid()&&stamp===version)panel.innerHTML='<div class="os-notice os-error" role="alert"><p>'+esc(error.message||'Não foi possível consultar o histórico.')+'</p>'+control('Tentar novamente','retry')+'</div>';
      }finally{if(valid()&&stamp===version)panel.removeAttribute('aria-busy');}
    }
    panel.addEventListener('click',event=>{
      const action=event.target.closest('[data-delivery-customer-page]')?.dataset.deliveryCustomerPage;
      if(!action||!valid())return;
      event.stopPropagation();
      const size=Number(panel.dataset.pageSize)||25;
      if(action==='next')offset+=size;
      if(action==='previous')offset=Math.max(0,offset-size);
      void read();
    });
    void read();
  }
  function deliveryCrmView(){
    const c=context();
    return {...deliveryView(c),managementCall:(path,method,data)=>request(mgmt(path),method,data),
      ui:{...deliveryView(c).ui,displayName:customerDisplayName,avatar:customerAvatar,whatsapp:customerWhatsappLink,phoneValue:customerPhoneValue},
      openEditor:(heading,content,submit,message,{label='Salvar',bind}={})=>{
        if(showDialog('delivery-editor',heading,dialogForm('delivery-editor',content,label),{deliveryCRM:true,deliverySubmit:submit,deliveryMessage:message}))bind?.($('osDialog'));
      },
      openProfile:(heading,content,bind)=>{if(showDialog('delivery-details',heading,content,{deliveryCRM:true},true))bind($('osDialog'));}
    };
  }
  function showCustomer(record=null){
    if(deliveryPreview()&&window.OrionDeliveryCRM){const view=deliveryCrmView();if(record)window.OrionDeliveryCRM.profile(view,record);else if(writable())window.OrionDeliveryCRM.edit(view);return;}
    const c=record||{};
    const hasExtra=!!(record&&(c.email||c.birth_date||c.birth_day||c.neighborhood||c.city));
    const expandExtra=dentalWorkspace()||hasExtra;
    const legacyBirthday=!c.birth_date&&c.birth_month&&c.birth_day;
    const extras='<details class="os-client-more"'+(expandExtra?' open':'')+'>'+
      '<summary class="os-client-more-toggle"><span class="os-client-more-icon" aria-hidden="true">'+
        icon('plus')+'<svg class="os-icon os-client-more-minus" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M5 12h14"/></svg></span>'+
      '<span class="os-client-more-text"><span class="os-client-more-label-collapsed">Mais dados</span><span class="os-client-more-label-expanded">Menos dados</span><small>(e-mail, aniversário, endereço)</small></span></summary>'+
      '<div class="os-client-extra-fields">'+
        customerInputField('E-mail','email','email',c.email||'','mail','autocomplete="email" maxlength="254" placeholder="nome@email.com"')+
        customerInputField('Data de nascimento (opcional)','birth_date','date',c.birth_date||'','calendar','min="1900-01-01" max="'+dateKey()+'" autocomplete="bday"'+(legacyBirthday?' aria-describedby="osCustomerLegacyBirthday"':''))+
        (legacyBirthday?'<div id="osCustomerLegacyBirthday" class="os-client-birthday-legacy"><p class="os-client-hint">Aniversário registrado: '+esc(String(c.birth_day).padStart(2,'0')+'/'+String(c.birth_month).padStart(2,'0'))+'. Preencha a data completa para atualizar.</p>'+button('Remover data','customer-birth-clear','os-ghost os-small')+'</div>':'')+
        '<div class="os-client-grid">'+
          customerInputField('Bairro','neighborhood','text',c.neighborhood||'','','maxlength="120" placeholder="Ex.: Centro"')+
          customerInputField('Cidade','city','text',c.city||'','','maxlength="120" placeholder="Ex.: Sua cidade"')+
        '</div>'+
      '</div></details>';
    let content='<div class="os-client-form">'+
      '<p class="os-client-hint os-client-intro">'+(dentalWorkspace()?'Cadastro administrativo. Prontuários e dados clínicos não devem ser registrados nesta ficha.':'Somente o nome é obrigatório.')+'</p>'+
      customerInputField(dedicatedPatients()?'Nome do contato *':dentalWorkspace()?'Nome do paciente *':'Nome completo *','name','text',c.name||'','userPlus','required maxlength="120" autocomplete="name" placeholder="Ex.: João Silva"')+
      customerInputField('WhatsApp','phone','tel',c.phone||'','phone','autocomplete="tel" placeholder="(11) 91234-5678"',deliveryPreview()?'Usado para identificar o cliente nos pedidos.':'Usado para identificar o cliente nos agendamentos.')+
      customerInputField('Instagram','instagram','text',c.instagram||'','instagram','maxlength="120" placeholder="@usuario"')+
      extras+customerNotesField(c.notes||'')+
      (record?'<p class="os-client-created"><span class="os-client-created-icon" aria-hidden="true">'+icon('clock')+'</span>'+
        '<span>Cadastrado em '+esc(customerRegisteredAt(c.created_at))+'</span></p>':'')+'</div>'+
      (record?checkField(dedicatedPatients()?'Contato ativo':dentalWorkspace()?'Paciente ativo':'Cliente ativo','active',c.active!==false):'');
    if(record&&!deliveryPreview())content+='<div class="os-stats os-client-stats"><div class="os-stat os-client-stat-total"><strong>'+money(c.total_spent_cents)+'</strong><small>Total atendido na Orion</small></div><div class="os-stat"><strong>'+number(c.total_appointments)+'</strong><small>Agendamentos na Orion</small></div><div class="os-stat"><strong>'+number(c.loyalty_points)+'</strong><small>Pontos</small></div></div>'+
      (number(c.legacy_appointments)>0?'<p class="os-client-hint">Agenda antiga: '+number(c.legacy_appointments)+' agendamentos e '+money(c.legacy_spent_cents)+' informados pela origem. Consulte os detalhes abaixo.</p>':'');
    const afterFields=record?(deliveryPreview()?'<section class="os-delivery-customer-history"><h2>Histórico comercial</h2><div id="osDeliveryCustomerProfile" aria-live="polite"></div></section>':(dedicatedPatients()?'':dentalPatientJourney(c))+customerHistoryPanel(c)+customerLegacyHistoryPanel()):'';
    if(!showDialog('customer',record?(dedicatedPatients()?(writable()?'Editar contato':'Contato'):dentalWorkspace()?(writable()?'Editar paciente':'Paciente'):(writable()?'Editar cliente':'Cliente')):(dedicatedPatients()?'Novo contato':dentalWorkspace()?'Novo paciente':'Novo cliente'),
      dialogForm('customer',content,record?'Salvar alterações':'Cadastrar cliente',
        record&&writable()?button('Excluir','delete-customer','os-ghost','trash'):'',afterFields),{record}))return;
    if(record&&deliveryPreview()){mountDeliveryCustomerProfile(c,state.dialog);return;}
    if(record){
      const opened=state.dialog,history=$('osCustomerServiceHistory');
      const startHistory=()=>{
        if(state.dialog===opened&&!opened.historyData&&!opened.historyLoading)
          void loadCustomerServiceHistory(opened);
      };
      // A direct summary click is deterministic in Safari and avoids waiting
      // for its deferred native toggle event. Toggle also handles keyboard or
      // programmatic expansion. The loading guard prevents duplicate requests.
      history?.querySelector('summary')?.addEventListener('click',()=>{
        if(!history.open){
          opened.historyOpened=true;
          startHistory();
        }else opened.historyOpened=false;
      });
      history?.addEventListener('toggle',()=>{
        if(!history.open){opened.historyOpened=false;return;}
        if(!opened.historyOpened){
          opened.historyOpened=true;
          startHistory();
        }
      });
      const legacy=$('osCustomerLegacyHistory');
      legacy?.querySelector('summary')?.addEventListener('click',()=>{
        if(!legacy.open&&!opened.legacyLoaded)void loadCustomerLegacyHistory(opened);
      });
      legacy?.addEventListener('toggle',()=>{
        if(legacy.open&&!opened.legacyLoaded){
          void loadCustomerLegacyHistory(opened);
        }
      });
    }
  }
  function imageUploadField(label,name,value,kind){
    const safe=safePublicURL(value),id='osImageFile-'+name;
    return '<div class="os-field os-image-upload" data-os-image-kind="'+esc(kind)+'" data-os-image-name="'+esc(name)+'">'+
      '<label for="'+esc(id)+'">'+esc(label)+'</label>'+
      '<div class="os-image-upload-row">'+
        '<div class="os-image-thumb'+(kind==='cover'?' os-image-cover':kind==='logo'?' os-image-logo':'')+'">'+
          (safe?'<img src="'+esc(safe)+'" alt="Prévia da imagem" loading="lazy" referrerpolicy="no-referrer">':icon('upload'))+
        '</div>'+
        '<div class="os-image-upload-controls">'+
          '<button type="button" class="os-button os-outline os-image-choose" data-os-action="image-pick">'+icon('upload')+'Escolher imagem</button>'+
          '<button type="button" class="os-button os-ghost os-image-remove" data-os-action="image-remove" '+(value?'':'disabled')+'>Retirar imagem</button>'+
          '<small class="os-help">JPG, PNG, WebP ou HEIC · até 8 MB. Otimização automática.</small>'+
        '</div>'+
      '</div>'+
      '<input class="os-image-file" id="'+esc(id)+'" type="file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif" data-os-image-file="'+esc(name)+'">'+
      '<input type="hidden" id="osField-'+esc(name)+'" name="'+esc(name)+'" value="'+esc(value||'')+'">'+
      '<p class="os-image-status" role="status" aria-live="polite"></p>'+
    '</div>';
  }
  async function sendImageFile(input){
    const box=input.closest('.os-image-upload'),file=input.files?.[0];
    if(!box||!file)return;
    if(input.closest('#osSiteForm')&&!siteCanEdit())return;
    input.value='';
    const status=box.querySelector('.os-image-status'),choose=box.querySelector('[data-os-action=image-pick]'),
      remove=box.querySelector('[data-os-action=image-remove]'),field=box.querySelector('input[type=hidden]'),
      thumb=box.querySelector('.os-image-thumb');
    if(!writable()||state.busy||state.imageUploading){status.textContent="Aguarde o envio anterior.";return;}
    if(file.size>8*1024*1024||!file.size){status.textContent="Selecione uma imagem com até 8 MB.";return;}
    if(file.type&&!['image/jpeg','image/png','image/webp','image/heic','image/heif','application/octet-stream'].includes(file.type)){
      status.textContent="Escolha uma foto JPG, PNG, WebP ou HEIC.";return;
    }
    const epoch=state.epoch,currentTenant=state.tenantId,currentDialog=state.dialog;
    state.imageUploading=true;box.dataset.osUploading='true';choose.disabled=true;remove.disabled=true;
    const form=box.closest('form'),submit=form?.querySelector('button[type=submit]');
    if(submit)submit.disabled=true;
    status.textContent="Enviando e otimizando a imagem…";
    try{
      if(typeof state.bridge.uploadImage!=='function')throw Error("Atualize a página para habilitar o envio de imagens.");
      const result=await state.bridge.uploadImage(apiPath('/media'),file,box.dataset.osImageKind);
      if(!state.mounted||epoch!==state.epoch||currentTenant!==state.tenantId||currentDialog!==state.dialog||!box.isConnected)return;
      const target=result?.url,prefix='/media/'+currentTenant+'/';
      if(typeof target!=='string'||!target.startsWith(prefix)||!/^[0-9a-f-]{36}\.webp$/.test(target.slice(prefix.length)))
        throw Error("O servidor retornou um endereço de imagem inválido.");
      field.value=target;
      const img=document.createElement('img');img.src=target;img.alt="Prévia da imagem";img.loading='lazy';
      thumb.replaceChildren(img);
      status.textContent="Imagem enviada. Salve o formulário para confirmar a alteração.";
      remove.disabled=false;
      if(form?.id==='osSiteForm')form.dataset.dirty='true';
    }catch(ex){
      if(state.mounted&&epoch===state.epoch&&currentDialog===state.dialog&&box.isConnected)
        status.textContent=ex.message||"Não foi possível enviar a imagem. Tente novamente.";
    }finally{
      if(state.mounted&&epoch===state.epoch&&currentTenant===state.tenantId){
        state.imageUploading=false;
        if(box.isConnected){delete box.dataset.osUploading;choose.disabled=false;remove.disabled=!field.value;}
        if(submit?.isConnected)submit.disabled=!writable();
      }
    }
  }
  function servicePayload(form,record){const f=getValues(form),price=cents(f.price,{max:100000000}),mode=f.price_mode||'fixed';if(!['fixed','from'].includes(mode))throw Error('Escolha um tipo de preço válido.');if(mode==='from'&&price<1)throw Error('Informe um valor mínimo maior que zero para serviços a partir de.');return {name:f.name.trim(),description:f.description?.trim()||null,duration_min:Number(f.duration_min),price_cents:price,price_mode:mode,prep_min:Number(f.prep_min||0),cleanup_min:Number(f.cleanup_min||0),active:form.elements.active.checked,category:f.category?.trim()||null,color:f.color||record?.color||'#8b5cf6',image_url:form.elements.image_url?(f.image_url?.trim()||null):(record?.image_url||null),sort_order:number(record?.sort_order)};}
  function updateServicePriceMode(form){
    const from=form?.elements?.price_mode?.value==='from';
    const label=form?.querySelector('[for=osField-price]'),hint=form?.querySelector('#osServicePriceModeHint');
    if(label)label.textContent=from?'Valor mínimo (R$)':'Preço (R$)';
    if(hint)hint.textContent=from?'O cliente verá “A partir de”. O valor final será combinado e registrado pela equipe ao concluir.':'O cliente verá o valor exato no site e no WhatsApp.';
  }
  async function showService(record=null,preset={}){
    const s=record||preset,c=context(),dental=dentalReceptionEnabled();let pros,links,services,addons;
    try{[pros,links,services,addons]=await Promise.all([request(apiPath('/professionals')),request(apiPath('/professional_services')),request(apiPath('/services')),record?request(mgmt('/services/'+encodeURIComponent(record.id)+'/addons')):Promise.resolve({version:0,items:[]})]);if(!current(c))return;state.data.professionals=rows(pros);state.data.professionalServices=rows(links);state.data.services=rows(services);}catch(ex){toast(ex.message,true);return;}
    const addonServices=rows(services).filter(service=>service.id!==s.id&&(!service.catalog_kind||service.catalog_kind==='base')),selected=rows(links).filter(l=>l.service_id===s.id).map(l=>l.professional_id),colors=['#8b5cf6','#2e7bf6','#06b6d4','#14b8a6','#22c55e','#84cc16','#eab308','#f59e0b','#f97316','#ef4444','#ec4899','#64748b'];
    if(dental&&!record){
      const qualified=rows(pros).filter(person=>person.active&&person.accepts_appointments!==false);
      if(qualified.length===1)selected.push(qualified[0].id);
    }
    const kind=s.price_mode==='from'?'from':'fixed',pricing='<fieldset class="os-service-price-modes"><legend>Tipo de preço</legend><div class="os-service-price-choices">'+
      [['fixed','Preço fixo','Valor definido'],['from','A partir de','Valor inicial']].map(([value,title,description])=>
      '<label class="os-service-price-choice"><input type="radio" name="price_mode" value="'+value+'" '+(kind===value?'checked':'')+'><span><strong>'+title+'</strong><small>'+description+'</small></span></label>').join('')+'</div>'+
      '<p class="os-help" id="osServicePriceModeHint" role="status" aria-live="polite"></p></fieldset>';
    const appearance='<div class="os-field os-service-color-field"><span class="os-color-group-label">Cor do serviço</span><div class="os-color-presets" role="group" aria-label="Cor do serviço">'+colors.map(color=>'<button type="button" data-os-color="'+color+'" aria-label="Cor '+color+'" aria-pressed="'+(color.toLowerCase()===(s.color||'#8b5cf6').toLowerCase())+'" style="--os-preset-color:'+color+'"></button>').join('')+colorField('Personalizar cor','color',s.color||'#8b5cf6',true)+'</div></div>'+imageUploadField('Imagem do serviço (opcional)','image_url',s.image_url||'','service');
    const content=field('Nome','name','text',s.name||'','required maxlength="120" placeholder="'+(dentalWorkspace()?'Ex.: Avaliação odontológica':'Ex.: Atendimento completo')+'"')+field('Categoria (opcional)','category','text',s.category||'','maxlength="80" placeholder="'+(dental?'Ex.: Avaliação, Ortodontia, Prótese':'Ex.: Consultas, Cuidados, Estética')+'"')+field('Duração (min)','duration_min','number',s.duration_min||30,'required min="1" max="1440"')+'<div class="os-service-duration-shortcuts" role="group" aria-label="Preencher duração rapidamente">'+[15,30,45,60,90].map(m=>'<button type="button" class="os-button os-outline os-small" data-os-duration="'+m+'" aria-pressed="'+(Number(s.duration_min||30)===m)+'">'+m+' min</button>').join('')+'</div>'+pricing+moneyField('Preço (R$)','price','text',s.price_cents!=null?currencyInputGrouped(s.price_cents):'','required inputmode="decimal" autocomplete="off" maxlength="18" data-os-money-mask="whole" data-field-max="100000000" placeholder="0,00"')+(dental?'':appearance)+'<fieldset><legend>'+(dental?'Profissionais habilitados':'Profissionais que realizam este serviço')+'</legend><p class="os-help" style="margin-bottom:12px">'+(dental?'Escolha quem pode agendar este procedimento.':'Nenhum selecionado significa todos os profissionais cadastrados.')+'</p>'+(rows(pros).length?'<div class="os-checkbox-chips">'+rows(pros).map(p=>'<label class="os-check"><input type="checkbox" name="professional_ids" value="'+esc(p.id)+'" '+(selected.includes(p.id)?'checked':'')+'><span>'+esc(p.name)+'</span></label>').join('')+'</div>':'<p class="os-help">Cadastre um profissional para vinculá-lo a este serviço.</p>')+'</fieldset>'+textField('Descrição','description',s.description||'','maxlength="500"')+'<details class="os-more-fields"><summary>'+icon('clock')+'<span class="os-disclosure-label">Intervalos de atendimento</span></summary><div class="os-disclosure-body"><div class="os-form-grid" style="margin-top:16px">'+field('Preparação (min)','prep_min','number',s.prep_min||0,'min="0" max="240"')+field('Intervalo após serviço (min)','cleanup_min','number',s.cleanup_min||0,'min="0" max="240"')+'</div></div></details>'+'<details class="os-more-fields"><summary>'+icon('sparkles')+'<span class="os-disclosure-label">Adicionais</span></summary><div class="os-disclosure-body"><p class="os-help" style="margin:8px 0 12px">Selecione até 5 serviços extras. Escolha se o adicional aumenta o tempo do atendimento.</p><div class="os-form">'+addonServices.map(service=>{const addon=rows(addons).find(a=>a.addon_service_id===service.id);return '<div class="os-addon-option"><label class="os-check"><input type="checkbox" name="addon_ids" value="'+esc(service.id)+'" '+(addon?'checked':'')+'><span>'+esc(service.name)+'<small>'+esc(priceLabel(service.price_cents,service.price_mode))+' · '+number(service.duration_min)+' min</small></span></label><label class="os-check"><input type="checkbox" name="addon_duration_'+esc(service.id)+'" '+(!addon||addon.add_duration?'checked ':'')+(addon?'':'disabled')+'><small>Somar tempo</small></label></div>';}).join('')+(addonServices.length?'':'<p class="os-help">Cadastre outro serviço para oferecê-lo como adicional.</p>')+'</div></div></details>'+checkField('Ativo','active',s.active!==false,'Disponível para novos agendamentos.');
    if(showDialog('service',dental?(record?'Editar procedimento':'Novo procedimento'):(record?'Editar serviço':'Novo serviço'),dialogForm('service',content,'Salvar',record&&writable()?button('Excluir','delete-service','os-ghost','trash'):'') ,{record,drawer:true,addonVersion:number(addons.version),dental})){const form=$('osDialog')?.querySelector('form');updateServicePriceMode(form);syncServiceDurationPresets(form);}
  }
  function compactServiceDuration(minutes){
    const n=Math.max(0,Math.round(number(minutes)));
    const h=Math.floor(n/60),m=n%60;
    return h?(h+'h'+(m?' '+m+'min':'')):(n+'min');
  }
  function packageComponentNames(packageRow){
    // Names are included in the authenticated combo API, and may describe
    // historical records no longer present in the editable base catalog.
    const mapped=rows(packageRow.items).map(item=>item.name).filter(name=>typeof name==='string'&&name.trim());
    if(mapped.length)return mapped;
    return rows(packageRow.service_ids).map(id=>(state.data.services||[]).find(s=>s.id===id)?.name||'Serviço');
  }
  function packageCardMarkup(p,can){
    const id=esc(p.id),name=esc(p.name),color=cleanColor(p.color),photo=safePublicURL(p.image_url);
    const components=packageComponentNames(p).join(' + '),
      status=p.active===false?'Inativo':p.available===false?'Indisponível':'Ativo';
    const duration=compactServiceDuration(p.duration_min);
    const value=priceLabel(p.effective_price_cents??p.price_cents,p.price_mode);
    const image=photo?'<img src="'+esc(photo)+'" alt="" loading="lazy" referrerpolicy="no-referrer">':icon('layers');
    return '<article class="os-card os-package-card" data-os-package-card="'+id+'">'+
      '<div class="os-package-main">'+
        '<div class="os-package-photo" style="--os-package-tone:'+color+';--os-package-tint:'+color+'12">'+image+'</div>'+
        '<div class="os-package-info">'+
          '<h3 title="'+name+'">'+name+'</h3>'+
          '<p class="os-package-components" title="'+esc(components)+'">'+esc(components||'Serviços do combo')+'</p>'+
          '<div class="os-package-meta"><strong>'+esc(value)+'</strong><span class="os-package-meta-dot" aria-hidden="true">•</span><span class="os-package-duration">'+duration+'</span></div>'+
          '<div class="os-package-status">'+badge(status==='Ativo'?'active':'inactive',status)+'</div>'+
        '</div>'+
      '</div>'+
      '<div class="os-item-commands os-package-actions">'+
        '<button type="button" class="os-button os-ghost os-small os-package-edit" data-os-package="'+id+'">'+icon('edit')+(can?'Editar':'Detalhes')+'</button>'+
        (p.featured?'<span class="os-package-featured">'+icon('sparkles')+'<span>Destaque</span></span>':'')+
      '</div></article>';
  }
  async function loadPackages(){
    const c=context();
    try{
      const data=await request(mgmt('/service-packages'));
      if(!current(c)||!$('osPackagesBody'))return;
      state.data.packages=data;
      const list=rows(data),can=writable();
      $('osPackagesBody').innerHTML=list.length?
        '<div class="os-cards-grid os-packages-grid">'+list.map(p=>packageCardMarkup(p,can)).join('')+'</div>':
        '<button type="button" class="os-package-empty" data-os-action="new-package" '+(can?'':'disabled')+'>'+
        '<span class="os-square-icon">'+icon('plus')+'</span><strong>Crie seu primeiro combo</strong>'+
        '<small>Combine serviços com um preço especial</small></button>';
    }catch(ex){
      if(current(c)&&$('osPackagesBody'))$('osPackagesBody').innerHTML=errorHTML(ex);
    }
  }
  async function showPackage(record=null){
    const c=context();if(!state.data.services){try{state.data.services=rows(await request(apiPath('/services')));if(!current(c))return;}catch(ex){toast(ex.message,true);return;}}
    const services=(state.data.services||[]).filter(s=>!s.catalog_kind||s.catalog_kind==='base'),p=record||{};
    if(services.length<2){showDialog('package-start','Novo combo',empty('scissors','Cadastre pelo menos dois serviços','Os combos reúnem serviços do seu catálogo. Cadastre os serviços antes de criar o pacote.',button('Fechar','close-dialog','os-outline')));return;}
    const customDuration=p.duration_override_min!=null;
    const durationSettings='<fieldset class="os-package-duration-settings"><legend>Duração do combo</legend>'+
      checkField('Definir duração personalizada','custom_duration',customDuration,'Desativado: soma automática dos serviços.')+
      '<div id="osPackageCustomDuration" class="'+(customDuration?'':'hidden')+'">'+
        field('Duração personalizada (min)','duration_override_min','number',customDuration?p.duration_override_min:'',
          'min="1" max="1440" step="1" inputmode="numeric"')+
        '<p class="os-help">Pode ser maior ou menor que a soma dos serviços.</p></div></fieldset>';
    const selected=p.service_ids||[],content=field('Nome do combo','name','text',p.name||'','required maxlength="120" placeholder="Ex.: Atendimento completo"')+'<fieldset><legend>Serviços do combo</legend><p class="os-help" style="margin-bottom:12px">Escolha de 2 a 6 serviços.</p><div class="os-form">'+services.map(service=>'<label class="os-check"><input type="checkbox" name="service_ids" value="'+esc(service.id)+'" '+(selected.includes(service.id)?'checked':'')+'><span>'+esc(service.name)+' <small>'+number(service.duration_min)+' min · '+esc(priceLabel(service.price_cents,service.price_mode))+'</small></span></label>').join('')+'</div></fieldset>'+durationSettings+'<div id="osPackageSummary" class="os-summary"></div>'+moneyField('Preço do combo (R$)','price','text',p.price_cents!=null?currencyInputGrouped(p.price_cents):'','required inputmode="decimal" autocomplete="off" maxlength="18" data-os-money-mask="whole" data-field-max="100000000" placeholder="0,00"')+'<p id="osPackageVariableHint" class="os-help hidden" role="status">Este combo será exibido como “A partir de”. O preço informado é o mínimo, e a equipe confirmará o valor final antes de concluir o atendimento.</p><div class="os-actions">'+[5,10,15,20].map(n=>'<button type="button" class="os-button os-outline os-small" data-os-package-discount="'+n+'">−'+n+'%</button>').join('')+'</div>'+checkField('Visível no agendamento','active',p.active!==false)+checkField('Destacar combo','featured',p.featured===true)+textField('Descrição (opcional)','description',p.description||'','maxlength="500"')+imageUploadField('Imagem do combo (opcional)','image_url',p.image_url||'','package');
    if(showDialog('package',record?'Editar combo':'Novo combo',dialogForm('package',content,record?'Salvar alterações':'Criar combo',record?button('Excluir','delete-package','os-ghost','trash'):''),{record,services,priceTouched:!!record})){
      syncPackageDurationMode(false);
    }
  }
  function syncPackageDurationMode(fillDefault=true){
    const d=state.dialog,form=$('osDialog')?.querySelector('[data-os-form=package]');
    if(d?.type!=='package'||!form)return;
    const customized=form.elements.custom_duration?.checked===true;
    const durationInput=form.elements.duration_override_min;
    const wrapper=$('osPackageCustomDuration');
    if(wrapper)wrapper.classList.toggle('hidden',!customized);
    if(durationInput){
      durationInput.disabled=!customized;
      durationInput.required=customized;
      if(customized&&fillDefault&&!durationInput.value){
        const selected=new FormData(form).getAll('service_ids');
        const automatic=d.services.filter(s=>selected.includes(s.id)).reduce((sum,s)=>sum+number(s.duration_min),0);
        if(automatic>=1&&automatic<=1440)durationInput.value=String(automatic);
      }
    }
    updatePackageSummary();
  }
  function updatePackageSummary(){
    const d=state.dialog,form=$('osDialog')?.querySelector('form');
    if(d?.type!=='package'||!form)return;
    const ids=new FormData(form).getAll('service_ids'),
      services=d.services.filter(s=>ids.includes(s.id)),
      total=services.reduce((n,s)=>n+number(s.price_cents),0),
      duration=services.reduce((n,s)=>n+number(s.duration_min),0),
      custom=form.elements.custom_duration?.checked===true,
      rawDuration=String(form.elements.duration_override_min?.value||'').trim(),
      customMinutes=/^\d{1,4}$/.test(rawDuration)?Number(rawDuration):null,
      shownDuration=custom?(customMinutes>=1&&customMinutes<=1440?customMinutes:null):duration,
      variable=services.some(s=>s.price_mode==='from');
    $('osPackageSummary').innerHTML=
      '<div class="os-summary-row"><span>Valor dos serviços avulsos</span><strong>'+esc(priceLabel(total,variable?'from':'fixed'))+'</strong></div>'+
      '<div class="os-summary-row"><span>Duração do combo</span><strong>'+
      (shownDuration===null?'Informe o tempo':shownDuration+' min'+(custom?' (personalizada)':' (automática)'))+'</strong></div>'+
      (custom?'<div class="os-summary-row"><span>Soma dos serviços</span><strong>'+duration+' min</strong></div>':'')+
      '<div class="os-summary-row"><span>Tipo de preço do combo</span><strong>'+(variable?'A partir de':'Fixo')+'</strong></div>';
    const label=form.elements.price.closest('.os-field')?.querySelector('label');
    if(label)label.textContent=variable?'Preço mínimo do combo (R$)':'Preço do combo (R$)';
    const note=$('osPackageVariableHint');
    if(note)note.classList.toggle('hidden',!variable);
    if(!d.priceTouched)form.elements.price.value=total?currencyInputGrouped(total):'';
  }
  function applyPackageDiscount(percent){const d=state.dialog,form=$('osDialog')?.querySelector('form');if(d?.type!=='package'||!form)return;const ids=new FormData(form).getAll('service_ids'),total=d.services.filter(s=>ids.includes(s.id)).reduce((n,s)=>n+number(s.price_cents),0);form.elements.price.value=currencyInputGrouped(Math.round(total*(100-percent)/100));d.priceTouched=true;}
  function syncProfessionalCommissionControls(form){
    if(!form||form.dataset.osForm!=='professional')return;
    if(!form?.elements.commission_mode)return;
    const custom=form.elements.commission_mode.value==='per_service';
    const section=form.querySelector('[data-os-custom-commission]');
    if(section)section.classList.toggle('hidden',!custom);
    const name=form.querySelector('[data-os-default-commission-label]');
    if(name)name.textContent=custom?'Taxa para outros serviços (%)':'Comissão (%)';
    const note=form.querySelector('[data-os-default-commission-note]');
    if(note)note.classList.toggle('hidden',!custom);
    form.querySelectorAll('[data-os-commission-row]').forEach(row=>{
      const checked=row.querySelector('input[name="service_ids"]')?.checked;
      const settings=row.querySelector('[data-os-commission-controls]');
      const kind=settings?.querySelector('select'),input=settings?.querySelector('input');
      if(!settings||!kind||!input)return;
      const visible=custom&&checked;
      settings.classList.toggle('hidden',!visible);
      kind.disabled=!visible;input.disabled=!visible;input.required=visible;
      setNumericMode(input,kind.value,{min:0,max:kind.value==='fixed'?100000000:100});
      input.setAttribute('aria-label',kind.value==='fixed'?'Comissão em reais':'Comissão em porcentagem');
    });
  }
  const dentalSpecialtyList=['Clínica geral','Ortodontia','Endodontia','Periodontia','Implantodontia',
    'Odontopediatria','Prótese dentária','Dentística','Cirurgia bucomaxilofacial','Estomatologia',
    'Radiologia odontológica','Odontologia para pacientes com necessidades especiais'];
  const professionalStates='AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split(' ');
  function dentalProfessionalFields(person,rooms){
    const specialties=person.specialties?.length?person.specialties:(person.specialty?[person.specialty]:[]);
    const options=[...new Set([...dentalSpecialtyList,...specialties])];
    return '<fieldset class="os-field"><legend>Especialidades odontológicas</legend><div class="os-checkbox-chips">'+
      options.map(name=>'<label class="os-check"><input type="checkbox" name="dental_specialties" value="'+esc(name)+
        '" '+(specialties.includes(name)?'checked':'')+'><span>'+esc(name)+'</span></label>').join('')+'</div></fieldset>'+
      field('Outra especialidade','other_specialty','text','','maxlength="100" placeholder="Informe quando não estiver na lista"')+
      '<div class="os-form-grid">'+field('Número do CRO','cro_number','text',person.cro_number||'',
        'inputmode="numeric" pattern="[0-9]{3,14}" maxlength="14"')+
      selectField('UF do CRO','cro_state',[['','Selecionar UF'],...professionalStates.map(uf=>[uf,uf])],person.cro_state||'')+'</div>'+
      (rooms.length?selectField('Consultório padrão','default_room_id',[['','Selecionar na consulta'],...rooms.map(room=>[room.id,room.name])],
        person.default_room_id||''):'');
  }
  async function showProfessional(record=null){
    if(!permitted('professionals.manage'))return;
    const p=record||{},c=context(),dental=dentalReceptionEnabled(),heading=dental?(record?'Editar profissional':'Novo profissional'):
      (record?'Editar funcionário':'Novo funcionário');
    let dentalDialog,rooms=[];
    if(dental){
      if(!showDialog('professional',heading,loading('Preparando o cadastro…'),{record,drawer:true,dental}))return;
      dentalDialog=state.dialog;
    }
    try{
      if(dental){
        const [services,links,commissions,availableRooms]=await Promise.all([
          permitted('services.manage')?request(apiPath('/services')):[],
          record&&permitted('services.manage')?request(apiPath('/professional_services')):[],
          record&&permitted('commissions.advanced')?request(mgmt('/professionals/commission-rules')):[],
          dentalReceptionRequest('/rooms')
        ]);
        if(!current(c)||state.dialog!==dentalDialog)return;
        Object.assign(state.data,{services:rows(services),professionalServices:rows(links),commissionRules:rows(commissions)});
        rooms=rows(availableRooms);
      }else{
        if(!state.data.services)state.data.services=rows(await request(apiPath('/services')));
        if(!current(c))return;
        if(!state.data.professionalServices)state.data.professionalServices=rows(await request(apiPath('/professional_services')));
        if(!current(c))return;
        state.data.commissionRules=permitted('commissions.advanced')?rows(await request(mgmt('/professionals/commission-rules'))):[];
        if(!current(c))return;
      }
    }catch(ex){
      if(!dental)toast(ex.message,true);
      else if(current(c)&&state.dialog===dentalDialog)
        $('osDialog').innerHTML='<h2 id="osDialogTitle">'+esc(heading)+'</h2>'+errorHTML(ex)+button('Fechar','close-dialog','os-outline');
      return;
    }
    const selected=(state.data.professionalServices||[]).filter(x=>x.professional_id===p.id).map(x=>x.service_id),
      rules=(state.data.commissionRules||[]).filter(x=>x.professional_id===p.id),
      mode=p.commission_mode==='per_service'?'per_service':'percent',
      custom=mode==='per_service';
    const services=(state.data.services||[]).filter(service=>!service.catalog_kind||service.catalog_kind==='base');
    const serviceRows=services.map(service=>{
      const rule=rules.find(x=>x.service_id===service.id),
        kind=rule?.commission_kind||'percent',
        value=rule?(kind==='fixed'?currencyInput(rule.commission_fixed_cents):String(number(rule.commission_percent)).replace('.',',')):String(number(p.commission_percent)).replace('.',',');
      return '<div class="os-commission-service-row" data-os-commission-row>'+
        '<label class="os-check"><input type="checkbox" name="service_ids" value="'+esc(service.id)+'" '+(selected.includes(service.id)?'checked':'')+'>'+
        '<span>'+esc(service.name)+' <small>'+number(service.duration_min)+' min · '+esc(priceLabel(service.price_cents,service.price_mode))+'</small></span></label>'+
        (permitted('commissions.advanced')?'<div data-field-wrapper class="os-commission-service-controls'+(custom&&selected.includes(service.id)?'':' hidden')+'" data-os-commission-controls>'+
        '<select name="commission_kind_'+esc(service.id)+'" aria-label="Tipo de comissão de '+esc(service.name)+'">'+
          [['percent','%'],['fixed','R$']].map(([v,t])=>'<option value="'+v+'"'+(kind===v?' selected':'')+'>'+t+'</option>').join('')+
        '</select><input type="text" '+numericAttributes(kind,{min:0,max:kind==='fixed'?100000000:100})+' autocomplete="off" name="commission_value_'+esc(service.id)+'" value="'+esc(value)+'" placeholder="'+(kind==='fixed'?'0,00':'0')+'" aria-label="Comissão do serviço '+esc(service.name)+'" '+(custom&&selected.includes(service.id)?'required':'disabled')+'></div>':'')+'</div>';
    }).join('');
    const access=rows(state.data.team?.professional_access).find(a=>a.professional_id===p.id);
    const content=field('Nome completo','name','text',p.name||'','required maxlength="120" placeholder="Nome do profissional"')+
      (dental?dentalProfessionalFields(p,rooms):
        field('Especialidade','specialty','text',p.specialty||'','maxlength="120" placeholder="Ex.: Cabeleireiro, Terapeuta, Consultor"'))+
      '<div class="os-field" data-field-wrapper><label for="osField-phone_e164">Telefone/WhatsApp (opcional)</label>'+
        '<input id="osField-phone_e164" name="phone_e164" type="tel" inputmode="tel" autocomplete="tel-national" data-orion-field="phone" data-os-professional-phone aria-describedby="osProfessionalPhoneHelp" placeholder="(00) 00000-0000" value="'+esc(professionalPhoneDisplay(p.phone_e164))+'">'+
        '<p id="osProfessionalPhoneHelp" class="os-help">Número de contato deste profissional, com DDD.</p></div>'+
      (state.data.team?.can_manage&&(!dental||record&&state.filters.staffTab==='permissions')?
        field('E-mail de acesso (opcional)','access_email','email',access?.email||'',
          'maxlength="254" placeholder="profissional@exemplo.com" '+(access?.account_id?'disabled':'autocomplete="email"'))+
        (access?.account_id?'<p class="os-help">Já existe uma conta vinculada. Revogue o acesso na aba Acessos antes de alterar o e-mail.</p>':
          checkField('Enviar convite ao salvar','send_invitation',false)+'<p class="os-help">O convite libera apenas a área individual após confirmação do e-mail.</p>')
        : '')+
      (dental&&permitted('commissions.advanced')?'<details class="os-more-fields"><summary>Comissões</summary><div class="os-disclosure-body">':'')+
      '<div class="os-form-grid">'+(dental?'':colorField('Cor na agenda','color',p.color||'#31ad52'))+
      (permitted('commissions.advanced')?selectField('Modelo de comissão','commission_mode',[['percent','Percentual padrão'],['per_service','Por serviço']],mode):'')+'</div>'+
      (permitted('commissions.advanced')?
      '<div class="os-field os-commission-default" data-field-wrapper data-os-default-commission>'+
        '<label for="osField-commission_percent" data-os-default-commission-label>'+(custom?'Taxa para outros serviços (%)':'Comissão (%)')+'</label>'+
        '<input id="osField-commission_percent" name="commission_percent" type="text" data-orion-field="decimal" data-field-min="0" data-field-max="100" data-field-scale="2" inputmode="decimal" value="'+esc(sharedFields().decimalDisplay(number(p.commission_percent)))+'" placeholder="Ex.: 10,5" required>'+
        '<p class="os-help'+(custom?'':' hidden')+'" data-os-default-commission-note>Aplicada a combos ou adicionais que ainda não tenham uma comissão específica.</p></div>':'')+
      (dental&&permitted('commissions.advanced')?'</div></details>':'')+
      (dental?'':imageUploadField('Foto do profissional (opcional)','image_url',p.image_url||'','professional'))+
      '<fieldset class="os-commission-services"><legend>'+(dental?'Procedimentos que realiza':'Serviços que realiza')+'</legend>'+
        (permitted('commissions.advanced')?'<p class="os-help'+(custom?'':' hidden')+'" data-os-custom-commission>Escolha % ou R$ para cada serviço realizado por este profissional.</p>':'')+
        (services.length?'<div class="os-commission-service-list">'+serviceRows+'</div>':dental?
          '<p class="os-help">Os procedimentos poderão ser vinculados depois do cadastro.</p>':'<p class="os-help">Cadastre serviços para vinculá-los ao profissional.</p>')+
      '</fieldset>'+
      checkField('Recebe agendamentos','accepts_appointments',p.accepts_appointments!==false)+
      checkField('Profissional ativo','active',p.active!==false);
    const form=dialogForm('professional',content,dental?'Salvar profissional':'Salvar funcionário');
    if(dental){
      dentalDialog.commissionRules=rules;
      $('osDialog').innerHTML='<button class="os-icon-button os-close" type="button" data-os-action="close-dialog" aria-label="Fechar">'+
        icon('close')+'</button><h2 id="osDialogTitle">'+esc(heading)+'</h2>'+form;
      window.OrionFields?.refresh($('osDialog'));
      $('osDialog').querySelector('[name=name]')?.focus({preventScroll:true});
    }else showDialog('professional',heading,form,{record,drawer:true,commissionRules:rules});
    syncProfessionalCommissionControls($('osDialog')?.querySelector('form'));
  }

  const workweekDays=['Segunda-feira','Terça-feira','Quarta-feira','Quinta-feira','Sexta-feira','Sábado','Domingo'];
  const shortClock=value=>String(value??'').slice(0,5);
  function sortedWorkingHours(items){
    return [...items].sort((a,b)=>Number(a.weekday)-Number(b.weekday)||
      shortClock(a.start_time).localeCompare(shortClock(b.start_time))||
      shortClock(a.end_time).localeCompare(shortClock(b.end_time))||String(a.id).localeCompare(String(b.id)));
  }
  function startPolicyModeLabel(mode){return mode==='manual'?'Manual':'Automático';}
  function validStartClock(value){return typeof value==='string'&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value);}
  function normalizeStartPolicy(policy,weekday){
    if(!policy||policy.weekday!==weekday||!['automatic','manual'].includes(policy.mode)||
       !Number.isSafeInteger(policy.version)||policy.version<0||!Array.isArray(policy.start_times)||
       policy.start_times.some(time=>!validStartClock(time))||policy.mode==='manual'&&!policy.start_times.length)
      throw Error('Não foi possível confirmar os horários de início. Tente carregar novamente.');
    return {weekday,mode:policy.mode,start_times:[...new Set(policy.start_times)].sort(),version:policy.version};
  }
  async function readStartPolicies(professionalId){
    try{
      const result=await request(apiPath('/professionals/'+encodeURIComponent(professionalId)+'/start-policies'));
      if(result?.professional_id!==professionalId||!Array.isArray(result.policies)||result.policies.length!==7)
        throw Error('Não foi possível confirmar os horários de início. Tente carregar novamente.');
      return {policies:workweekDays.map((_,weekday)=>normalizeStartPolicy(result.policies.find(p=>p.weekday===weekday),weekday)),error:null};
    }catch(error){return {policies:null,error:error?.message||'Não foi possível carregar os horários de início.'};}
  }
  async function loadSettingsStartPolicies(professionalId,c=context()){
    const cache=state.data.hoursStartPolicies||(state.data.hoursStartPolicies={}),pending={loading:true};
    cache[professionalId]=pending;
    const result=await readStartPolicies(professionalId);
    if(current(c)&&state.data.hoursStartPolicies===cache&&cache[professionalId]===pending)cache[professionalId]=result;
  }
  function rememberHoursStartPolicies(d){
    const cache=state.data.hoursStartPolicies||(state.data.hoursStartPolicies={});
    cache[d.record.id]={policies:d.startPolicies,error:d.startPoliciesError||null};
    if(state.route==='configuracoes'&&state.filters.settingsTab==='hours')renderSettings();
  }
  function hoursStartTimeError(d,weekday,time,hours=d.hours,breaks=d.breaks){
    if(!validStartClock(time))return 'Informe um horário válido no formato HH:MM.';
    const periods=(hours||[]).filter(h=>Number(h.weekday)===weekday&&time>=shortClock(h.start_time)&&time<shortClock(h.end_time));
    if(!periods.length)return 'Escolha um horário dentro do expediente.';
    let pause;
    for(const hour of periods){
      const blocked=(breaks||[]).find(b=>b.working_hour_id===hour.id&&time>=shortClock(b.start_time)&&time<shortClock(b.end_time));
      if(!blocked)return '';
      pause=blocked;
    }
    return 'Este horário está dentro da pausa de '+shortClock(pause.start_time)+' às '+shortClock(pause.end_time)+'.';
  }
  function hoursStartDraft(d,weekday){
    const drafts=d.startPolicyDrafts||(d.startPolicyDrafts={});
    if(!drafts[weekday]){
      const policy=d.startPolicies?.find(p=>p.weekday===weekday);if(!policy)return null;
      drafts[weekday]={mode:policy.mode,startTimes:[...policy.start_times],version:policy.version,pendingTime:'',message:'',conflict:false};
    }
    return drafts[weekday];
  }
  function validateActiveStartPolicies(d,hours,breaks){
    for(const policy of d.startPolicies||[]){
      if(policy.mode!=='manual')continue;
      const invalid=policy.start_times.filter(time=>hoursStartTimeError(d,policy.weekday,time,hours,breaks));
      if(invalid.length)throw Error('A alteração deixaria os horários de início '+invalid.join(', ')+' inválidos em '+workweekDays[policy.weekday]+'. Ajuste os horários de início ou ative o modo automático antes de salvar.');
    }
  }
  function renderHoursStartPolicy(d,weekday){
    const policy=d.startPolicies?.find(p=>p.weekday===weekday),can=writable(),
      expanded=d.hoursEditor?.mode==='start-policy'&&d.hoursEditor.weekday===weekday,
      panelId='osHoursStartPolicy-'+weekday;
    if(!policy)return '<div class="os-hours-start-section"><div class="os-hours-start-heading">Horários de início</div><p class="os-help os-hours-policy-error" role="status">Não foi possível carregar esta configuração.</p><button type="button" class="os-button os-ghost os-small" data-os-start-policy-retry="'+weekday+'">'+icon('refresh')+'Tentar novamente</button></div>';
    let content='';
    if(expanded&&can){
      const draft=hoursStartDraft(d,weekday),manual=draft.mode==='manual',
        invalid=draft.startTimes.filter(time=>hoursStartTimeError(d,weekday,time));
      content='<form class="os-form os-hours-editor os-hours-start-editor" data-os-form="hours-start-policy" data-weekday="'+weekday+'">'+
        '<fieldset class="os-hours-start-modes"><legend>Como oferecer os horários de início</legend>'+[['automatic','Automático'],['manual','Definir manualmente']].map(([value,label])=>
          '<label><input type="radio" name="start_mode" value="'+value+'" '+(draft.mode===value?'checked ':'')+'data-os-start-policy-mode><span>'+label+'</span></label>').join('')+'</fieldset>'+
        (manual?'<p class="os-help">Ofereça novos agendamentos apenas nos horários que você adicionar.</p>'+
          '<div class="os-hours-start-add"><div class="os-field"><label for="osHoursStartTime-'+weekday+'">Horário de início</label><input id="osHoursStartTime-'+weekday+'" name="start_time" type="time" step="60" value="'+esc(draft.pendingTime)+'" data-os-start-time-input aria-describedby="osHoursStartHelp-'+weekday+'"></div><button type="button" class="os-button os-outline os-small" data-os-start-time-add>'+icon('plus')+'Adicionar</button></div>'+
          '<div class="os-hours-start-list" aria-label="Horários de início adicionados">'+(draft.startTimes.length?draft.startTimes.map(time=>{
            const error=hoursStartTimeError(d,weekday,time);
            return '<span class="os-hours-start-chip'+(error?' is-invalid':'')+'"'+(error?' title="'+esc(error)+'"':'')+'><span>'+esc(time)+'</span><button type="button" data-os-start-time-remove="'+esc(time)+'" aria-label="Remover horário de início '+esc(time)+'">'+icon('close')+'</button></span>';
          }).join(''):'<p class="os-help os-hours-start-empty">Nenhum horário adicionado. Digite o primeiro horário de início.</p>')+'</div>'+
          (invalid.length?'<p class="os-hours-policy-error" role="status">Revise os horários destacados: '+esc(invalid.join(', '))+'. Eles precisam estar dentro do expediente e fora das pausas.</p>':'')+
          '<p id="osHoursStartHelp-'+weekday+'" class="os-help">A duração do serviço, as pausas e as reservas continuam sendo consideradas.</p>':
          '<p class="os-help">O sistema calcula os horários de início a partir do expediente, das pausas e da duração do serviço.</p>'+
          (policy.start_times.length?'<p class="os-help">A última lista manual salva será mantida para quando você quiser usá-la novamente.</p>':''))+
        '<p class="os-form-message" role="alert" aria-live="polite">'+esc(draft.message)+'</p>'+
        (draft.conflict?'<button type="button" class="os-button os-outline os-small os-hours-start-reload" data-os-start-policy-reload="'+weekday+'">Recarregar horários salvos</button><p class="os-help">Recarregar substitui este rascunho pela configuração salva.</p>':'')+
        '<div class="os-form-actions"><button type="button" class="os-button os-outline os-small" data-os-start-policy-cancel="'+weekday+'">Cancelar</button><button type="submit" class="os-button os-small">Salvar horários</button></div></form>';
    }else if(expanded){
      content='<p class="os-help os-hours-start-readonly">'+(policy.mode==='manual'?'Inícios permitidos: '+esc(policy.start_times.join(' · '))+'. A duração do serviço, as pausas e as reservas continuam sendo consideradas.':'O sistema calcula os horários de início a partir do expediente, das pausas e da duração do serviço.')+'</p>';
    }
    return '<div class="os-hours-start-section"><button type="button" class="os-hours-start-disclosure" data-os-start-policy-toggle="'+weekday+'" aria-expanded="'+expanded+'" aria-controls="'+panelId+'"><span>Horários de início</span><span class="os-hours-start-status'+(policy.mode==='manual'?' is-manual':'')+'">'+startPolicyModeLabel(policy.mode)+'</span>'+icon('down')+'</button>'+
      '<div id="'+panelId+'"'+(expanded?'':' hidden')+'>'+content+'</div></div>';
  }
  function setHoursStartMessage(d,weekday,message){
    const draft=hoursStartDraft(d,weekday);if(draft)draft.message=message;
    const form=$('osDialog')?.querySelector('[data-os-form="hours-start-policy"][data-weekday="'+weekday+'"]');
    const target=form?.querySelector('.os-form-message');if(target)target.textContent=message;
  }
  function addHoursStartTime(form){
    const d=state.dialog;if(d?.type!=='hours'||!writable()||state.busy||!form)return false;
    const weekday=Number(form.dataset.weekday),draft=hoursStartDraft(d,weekday),input=form.elements.start_time;
    if(!draft||draft.mode!=='manual'||!input)return false;
    const time=input.value;draft.pendingTime=time;
    const message=hoursStartTimeError(d,weekday,time)||(draft.startTimes.includes(time)?'Este horário já foi adicionado.':'');
    if(message){setHoursStartMessage(d,weekday,message);input.focus({preventScroll:true});return false;}
    draft.startTimes=[...draft.startTimes,time].sort();draft.pendingTime='';draft.message='';
    renderHoursDialog();$('osHoursStartTime-'+weekday)?.focus({preventScroll:true});return true;
  }
  async function reloadHoursStartPolicies(d,weekday,replaceDraft=false){
    if(d?.type!=='hours'||state.busy)return;
    const c=context(),dialog=$('osDialog');markBusy(dialog,true);
    try{
      const [policies,hours,breaks]=await Promise.all([readStartPolicies(d.record.id),request(apiPath('/working_hours')),request(apiPath('/working_breaks'))]);
      if(!current(c)||state.dialog!==d)return;
      if(policies.error)throw Error(policies.error);
      d.startPolicies=policies.policies;d.startPoliciesError=null;
      d.hours=rows(hours).filter(h=>h.professional_id===d.record.id);d.breaks=rows(breaks);
      state.data.workingHours=rows(hours);state.data.workingBreaks=rows(breaks);
      if(replaceDraft){delete d.startPolicyDrafts?.[weekday];hoursStartDraft(d,weekday);}
      rememberHoursStartPolicies(d);
    }catch(error){
      if(current(c)&&state.dialog===d){
        if(d.startPolicies)setHoursStartMessage(d,weekday,error?.message||'Não foi possível recarregar os horários.');
        else d.startPoliciesError=error?.message||'Não foi possível carregar os horários de início.';
      }
    }finally{
      if(stillAccount(c)&&state.dialog===d){markBusy(dialog,false);renderHoursDialog();}
      else state.busy=false;
    }
  }
  async function submitHoursStartPolicy(form,d){
    if(d?.type!=='hours'||!writable()||state.busy)return;
    const weekday=Number(form.dataset.weekday),draft=hoursStartDraft(d,weekday);
    if(!draft||d.hoursEditor?.mode!=='start-policy'||d.hoursEditor.weekday!==weekday)return;
    if(draft.mode==='manual'){
      const pending=form.elements.start_time?.value||'';
      if(pending){if(!addHoursStartTime(form))return;form=$('osDialog').querySelector('[data-os-form="hours-start-policy"]');}
      if(!draft.startTimes.length){setHoursStartMessage(d,weekday,'Adicione pelo menos um horário para usar a seleção manual.');return;}
      const invalid=draft.startTimes.filter(time=>hoursStartTimeError(d,weekday,time));
      if(invalid.length){setHoursStartMessage(d,weekday,'Revise os horários '+invalid.join(', ')+': eles precisam estar dentro do expediente e fora das pausas.');return;}
    }
    const c=context(),payload={mode:draft.mode,expected_version:draft.version,...(draft.mode==='manual'?{start_times:[...draft.startTimes]}:{})};
    draft.message='';draft.conflict=false;markBusy(form,true);
    let saved=false;
    try{
      const result=await request(apiPath('/professionals/'+encodeURIComponent(d.record.id)+'/start-policies/'+weekday),'PUT',payload);
      if(!current(c)||state.dialog!==d)return;
      saved=true;
      const policy=normalizeStartPolicy(result,weekday);
      d.startPolicies=d.startPolicies.map(item=>item.weekday===weekday?policy:item);
      delete d.startPolicyDrafts[weekday];d.hoursEditor=null;
      rememberHoursStartPolicies(d);toast('Horários de início salvos.');
    }catch(error){
      if(current(c)&&state.dialog===d){
        draft.message=(saved?'Não foi possível confirmar o resultado. Recarregue os horários salvos antes de tentar novamente. ':'')+(error?.message||'Não foi possível salvar os horários de início.');
        draft.conflict=saved||error?.status===409;
      }
    }finally{
      if(stillAccount(c)&&state.dialog===d)markBusy(form,false);else state.busy=false;
    }
    if(current(c)&&state.dialog===d){renderHoursDialog();if(d.hoursEditor)$('osDialog').querySelector('.os-form-message')?.scrollIntoView({block:'nearest'});else $('osDialog').querySelector('[data-os-start-policy-toggle="'+weekday+'"]')?.focus({preventScroll:true});}
  }
  function hoursEditorForm(editor,record,parentHour=null){
    if(!writable())return '';
    const mode=editor.mode,isHour=mode==='add-hour'||mode==='edit-hour',
      editing=mode==='edit-hour'||mode==='edit-break',
      formKind=isHour?(editing?'hours-edit':'hours'):(editing?'pause-edit':'pause');
    let first=shortClock(record?.start_time||(isHour?'09:00':'12:00'));
    let last=shortClock(record?.end_time||(isHour?'18:00':'13:00'));
    if(mode==='add-break'&&parentHour){
      const minute=time=>{const parts=shortClock(time).split(':').map(Number);return parts[0]*60+parts[1];};
      const beginning=minute(parentHour.start_time),ending=minute(parentHour.end_time),
        length=Math.min(60,Math.max(1,ending-beginning));
      let start=beginning<=720&&ending>=780?720:Math.round((beginning+ending-length)/30)*15;
      start=Math.max(beginning,Math.min(start,ending-length));
      const clock=n=>String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');
      first=clock(start);last=clock(start+length);
    }
    const dayField=mode==='edit-hour'
      ?selectField('Dia da semana','weekday',workweekDays.map((day,index)=>[index,day]),Number(record.weekday),'required')
      :mode==='add-hour'?'<input type="hidden" name="weekday" value="'+Number(editor.weekday)+'">':'';
    return '<form class="os-form os-hours-editor" data-os-form="'+formKind+'">'+
      '<h4>'+esc(editing?(isHour?'Editar horário':'Editar pausa'):(isHour?'Novo horário':'Adicionar pausa'))+'</h4>'+
      '<div class="os-hours-edit-fields'+(mode==='edit-hour'?' os-hours-edit-fields-day':'')+'">'+dayField+
      field('Início','start_time','time',first,'required step="60"')+
      field('Fim','end_time','time',last,'required step="60"')+'</div>'+
      '<p class="os-form-message" role="alert" aria-live="polite"></p>'+
      '<div class="os-form-actions"><button type="button" class="os-button os-outline os-small" data-os-hours-cancel>Cancelar</button>'+
      '<button type="submit" class="os-button os-small">'+(editing?'Salvar':'Adicionar')+'</button></div></form>';
  }
  async function showHours(id){
    const p=(state.data.professionals||[]).find(x=>x.id===id);if(!p)return;
    const c=context();
    if(!showDialog('hours','Horários de '+p.name,loading('Carregando expediente…'),{record:p,hoursEditor:null,startPolicyDrafts:{}},true))return;
    $('osDialog').classList.add('os-hours-dialog');
    const activeDialog=state.dialog;
    try{
      const [hours,breaks,startPolicies]=await Promise.all([request(apiPath('/working_hours')),request(apiPath('/working_breaks')),readStartPolicies(id)]);
      if(!current(c)||state.dialog!==activeDialog)return;
      activeDialog.hours=rows(hours).filter(h=>h.professional_id===id);
      activeDialog.breaks=rows(breaks);
      activeDialog.startPolicies=startPolicies.policies;activeDialog.startPoliciesError=startPolicies.error;
      state.data.workingHours=rows(hours);state.data.workingBreaks=rows(breaks);
      rememberHoursStartPolicies(activeDialog);
      renderHoursDialog();
    }catch(ex){
      if(current(c)&&state.dialog===activeDialog)dialogError(ex);
    }
  }
  function renderHoursDialog(){
    const d=state.dialog;if(!d||d.type!=='hours')return;
    const dialog=$('osDialog'),lastScroll=dialog.scrollTop,
      periods=sortedWorkingHours(d.hours||[]),breaks=d.breaks||[],editor=d.hoursEditor,can=writable();
    const content='<p class="os-hours-description">Organize o expediente no fuso <strong>'+esc(zone())+
      '</strong>. Os dias seguem de segunda a domingo. Alterações de expediente não remanejam agendamentos já confirmados.</p>'+
      '<div class="os-hours-days" aria-label="Expediente semanal">'+workweekDays.map((day,weekday)=>{
        const daily=periods.filter(item=>Number(item.weekday)===weekday);
        return '<section class="os-staff-hours-day '+(daily.length?'has-hours':'is-closed')+'" data-os-hours-weekday="'+weekday+'">'+
          '<div class="os-hours-day-head"><div><h3 class="os-hours-day-name">'+day+'</h3><span class="os-hours-day-meta">'+
          (daily.length?daily.length+' período'+(daily.length===1?'':'s'):'Fechado')+'</span></div>'+
          (can&&!daily.length?'<button type="button" class="os-button os-ghost os-small os-hours-add" data-os-hours-add="'+weekday+'" aria-label="Adicionar horário na '+day+'">'+icon('plus')+'Novo horário</button>':'')+'</div>'+
          (daily.length?daily.map(hour=>{
            const hourId=esc(hour.id),hourBreaks=breaks.filter(b=>b.working_hour_id===hour.id)
                .sort((a,b)=>shortClock(a.start_time).localeCompare(shortClock(b.start_time))||String(a.id).localeCompare(String(b.id)));
            return '<div class="os-hours-shift" data-os-hours-period="'+hourId+'">'+
              '<div class="os-hours-shift-head"><strong class="os-hours-clock">'+esc(shortClock(hour.start_time))+
              ' <span aria-hidden="true">–</span> '+esc(shortClock(hour.end_time))+'</strong>'+
              (can?'<div class="os-hours-shift-actions">'+
                '<button type="button" class="os-button os-ghost os-small" data-os-edit-hour="'+hourId+'" aria-label="Editar horário de '+day+' das '+esc(shortClock(hour.start_time))+' às '+esc(shortClock(hour.end_time))+'">'+icon('edit')+'Editar</button>'+
                '<button type="button" class="os-icon-button os-hours-trash" data-os-delete-hour="'+hourId+'" aria-label="Remover horário de '+day+' das '+esc(shortClock(hour.start_time))+' às '+esc(shortClock(hour.end_time))+'">'+icon('trash')+'</button></div>':'')+'</div>'+
              (editor?.mode==='edit-hour'&&editor.id===hour.id?hoursEditorForm(editor,hour):'')+
              (hourBreaks.length?'<div class="os-hours-break-list">'+hourBreaks.map(b=>
                '<div class="os-hours-break" data-os-hours-break="'+esc(b.id)+'">'+
                '<span class="os-hours-break-label">'+icon('clock')+'<span><span class="os-hours-break-caption">Pausa</span> <strong>'+esc(shortClock(b.start_time))+' – '+esc(shortClock(b.end_time))+'</strong></span></span>'+
                (can?'<div class="os-hours-break-actions"><button type="button" class="os-button os-ghost os-small" data-os-edit-break="'+esc(b.id)+'" aria-label="Editar pausa das '+esc(shortClock(b.start_time))+' às '+esc(shortClock(b.end_time))+'">'+icon('edit')+'Editar</button>'+
                '<button type="button" class="os-icon-button os-hours-trash" data-os-delete-break="'+esc(b.id)+'" aria-label="Remover pausa das '+esc(shortClock(b.start_time))+' às '+esc(shortClock(b.end_time))+'">'+icon('trash')+'</button></div>':'')+
                (editor?.mode==='edit-break'&&editor.id===b.id?hoursEditorForm(editor,b):'')+'</div>'
              ).join('')+'</div>':'')+
              (can?'<button type="button" class="os-button os-ghost os-small os-hours-pause-add" data-os-pause="'+hourId+'">'+icon('plus')+'Adicionar pausa</button>':'')+
              (editor?.mode==='add-break'&&editor.id===hour.id?hoursEditorForm(editor,null,hour):'')+
              '</div>';
          }).join(''):'')+
          (daily.length?renderHoursStartPolicy(d,weekday):'')+
          (editor?.mode==='add-hour'&&editor.weekday===weekday?hoursEditorForm(editor):'')+
          '</section>';
      }).join('')+'</div>'+
      '<div class="os-hours-footer"><p>Horários e pausas atualizam a disponibilidade para novos agendamentos. As reservas existentes são mantidas.</p>'+
      button('Concluir','close-dialog','os-outline')+'</div>';
    dialog.innerHTML='<button type="button" class="os-icon-button os-close" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button>'+
      '<h2 id="osDialogTitle">Horários de '+esc(d.record.name)+'</h2>'+content;
    dialog.scrollTop=lastScroll;
  }
  async function submitHoursEditor(form,kind,values,d){
    if(d?.type!=='hours'||!writable()||state.busy)return;
    const edit=d.hoursEditor;
    const kindToMode={hours:'add-hour','hours-edit':'edit-hour',pause:'add-break','pause-edit':'edit-break'};
    if(!edit||edit.mode!==kindToMode[kind])return;
    const isHour=kind==='hours'||kind==='hours-edit',
      isEdit=kind==='hours-edit'||kind==='pause-edit',
      start=values.start_time,end=values.end_time;
    if(!/^\d{2}:\d{2}$/.test(start)||!/^\d{2}:\d{2}$/.test(end)||start>=end)
      throw Error(isHour?'O horário final deve ser posterior ao inicial.':'O fim da pausa deve ser posterior ao início.');
    let path,payload;
    if(isHour){
      const weekday=Number(values.weekday),original=isEdit?(d.hours||[]).find(h=>h.id===edit.id):null;
      if(!Number.isInteger(weekday)||weekday<0||weekday>6||isEdit&&!original)throw Error('Dia da semana inválido. Atualize os horários.');
      if((d.hours||[]).some(h=>(!isEdit||h.id!==original.id)&&Number(h.weekday)===weekday))
        throw Error('Já existe um expediente nesse dia. Edite o horário existente ou use uma pausa.');
      if(isEdit&&(d.breaks||[]).some(b=>b.working_hour_id===original.id&&
           (shortClock(b.start_time)<start||shortClock(b.end_time)>end)))
        throw Error('Há pausas fora do novo expediente. Ajuste ou remova essas pausas primeiro.');
      path=apiPath('/working_hours'+(isEdit?'/'+encodeURIComponent(original.id):''));
      payload={professional_id:d.record.id,weekday,start_time:start,end_time:end};
      validateActiveStartPolicies(d,isEdit?d.hours.map(h=>h.id===original.id?{...h,...payload}:h):[...d.hours,{...payload,id:'new-hour'}],d.breaks);
    }else{
      const previous=isEdit?(d.breaks||[]).find(b=>b.id===edit.id):null,
        hour=(d.hours||[]).find(h=>h.id===(isEdit?previous?.working_hour_id:edit.id));
      if(!hour||isEdit&&!previous)throw Error('Este período não está mais disponível. Reabra os horários.');
      if(start<shortClock(hour.start_time)||end>shortClock(hour.end_time))
        throw Error('A pausa precisa ficar inteiramente dentro do horário de trabalho.');
      if((d.breaks||[]).some(b=>b.working_hour_id===hour.id&&(!isEdit||b.id!==previous.id)&&
           start<shortClock(b.end_time)&&end>shortClock(b.start_time)))
        throw Error('Esta pausa se sobrepõe a outra pausa do mesmo período.');
      path=apiPath('/working_breaks'+(isEdit?'/'+encodeURIComponent(previous.id):''));
      payload={working_hour_id:hour.id,start_time:start,end_time:end};
      validateActiveStartPolicies(d,d.hours,isEdit?d.breaks.map(b=>b.id===previous.id?{...b,...payload}:b):[...d.breaks,{...payload,id:'new-break'}]);
    }
    const c=context(),message=form.querySelector('.os-form-message');
    if(message)message.textContent='';
    markBusy(form,true);
    let changed=false;
    try{
      await request(path,isEdit?'PUT':'POST',payload);
      if(!current(c)||state.dialog!==d)return;
      changed=true;
      const [newHours,newBreaks,startPolicies]=await Promise.all([request(apiPath('/working_hours')),request(apiPath('/working_breaks')),readStartPolicies(d.record.id)]);
      if(!current(c)||state.dialog!==d)return;
      d.hours=rows(newHours).filter(h=>h.professional_id===d.record.id);
      d.breaks=rows(newBreaks);
      d.startPolicies=startPolicies.policies;d.startPoliciesError=startPolicies.error;
      state.data.workingHours=rows(newHours);state.data.workingBreaks=rows(newBreaks);
      d.hoursEditor=null;
      rememberHoursStartPolicies(d);
      toast(isHour?(isEdit?'Horário atualizado.':'Horário cadastrado.'):(isEdit?'Pausa atualizada.':'Pausa adicionada.'));
    }catch(error){
      if(current(c)&&state.dialog===d&&message){
        message.textContent=(changed?'Alteração salva, mas não foi possível atualizar a lista. Feche e reabra os horários. ':'')+
          (error?.message||'Falha ao salvar.');
        message.scrollIntoView({block:'nearest'});
      }
      return;
    }finally{
      if(stillAccount(c)&&state.dialog===d)markBusy(form,false);
      else state.busy=false;
    }
    if(current(c)&&state.dialog===d)renderHoursDialog();
  }
  // Clientes fixos: o mesmo formulário, catálogo, cliente e estilo da agenda atual.
  function resetFixedPreview(){
    const d=state.dialog;if(d?.type!=='fixed-client')return;
    d.preview=null;d.previewKey='';d.key=crypto.randomUUID();
    $('osFixedPreview')?.replaceChildren();
    const submit=$('osDialog')?.querySelector('[data-os-form=fixed-client] button[type=submit]');
    if(submit){submit.disabled=false;submit.textContent='Verificar horários';}
    const selected=d.services.filter(s=>d.serviceIds.includes(s.id));
    const summary=$('osFixedServiceSummary');
    if(summary)summary.textContent=selected.length?selected.length+' serviço(s) · '+selected.reduce((sum,item)=>sum+number(item.duration_min),0)+' min · '+priceLabel(selected.reduce((sum,item)=>sum+number(item.price_cents),0),selected.some(x=>x.price_mode==='from')?'from':'fixed'):'';
  }
  function filterFixedCustomers(value){
    const d=state.dialog,target=$('osFixedCustomers');if(d?.type!=='fixed-client'||!target)return;
    const q=value.toLocaleLowerCase('pt-BR').trim(),digits=q.replace(/\D/g,'');
    const matches=q?d.customers.filter(c=>c.name.toLocaleLowerCase('pt-BR').includes(q)||(digits&&(c.phone||'').replace(/\D/g,'').includes(digits))).slice(0,8):[];
    target.innerHTML=matches.map(c=>'<button type="button" data-os-fixed-customer="'+esc(c.id)+'"><span>'+esc(c.name)+'</span><small>'+esc(c.phone||'Sem WhatsApp')+'</small></button>').join('');
  }
  async function showFixedClient(preset={}){
    if(!writable()){toast('Seu acesso permite apenas consultar a agenda.',true);return;}
    const c=context(),existing=preset.editSeries||null,editing=!!existing;
    const serviceIds=[...(preset.serviceIds||existing?.service_ids||[])];
    const titleText=editing?'Editar cliente fixo':'Novo agendamento';
    if(!showDialog('fixed-client',titleText,loading('Carregando clientes, serviços e profissionais...'),
      {serviceIds,customers:[],services:[],professionals:[],preview:null,previewKey:'',focusTitle:true,
       editSeriesId:editing?existing.id:null},true))return;
    $('osDialog').classList.add('os-booking-dialog');prepareBookingDialog();
    const d=state.dialog;
    try{
      const [customers,services,professionals]=await Promise.all([
        preset.customers||request(mgmt('/customers?limit=200&status=active')),
        preset.services||request(apiPath('/services')),preset.professionals||request(apiPath('/professionals'))]);
      if(!stillAccount(c)||state.dialog!==d)return;
      d.customers=rows(customers);d.services=rows(services).filter(item=>item.active);
      d.professionals=rows(professionals).filter(p=>p.active&&p.accepts_appointments!==false);
      d.serviceIds=d.serviceIds.filter(id=>d.services.some(service=>service.id===id));
      const reference=existing?.next_start_at?dateKey(new Date(existing.next_start_at)):
        preset.day||state.filters.agendaDay||dateKey();
      const referenceWeekday=(dayDate(reference).getUTCDay()+6)%7;
      const weekday=editing?Number(existing.weekday):referenceWeekday;
      const first=editing?shiftDay(reference,(weekday-referenceWeekday+7)%7):reference;
      const repetition=existing?.monthly_visits?'monthly'+existing.monthly_visits:
        'weekly'+(existing?.interval_weeks||1);
      const futureCount=editing?rows(existing.appointments).filter(visit=>visit.status==='confirmed'&&Date.parse(visit.start_at)>Date.now()).length:0;
      const quantity=editing?Math.max(2,Math.min(52,futureCount||2)):12;
      const content=(editing?'':selectField('Tipo de registro','booking_mode',bookingModes,'fixed'))+
        '<p id="osBookingModeHelp" class="os-help">'+(editing?
          'Altere apenas as próximas visitas. Os atendimentos anteriores e o financeiro são preservados.':
          'Escolha o dia, o horário e quantas vezes este cliente será atendido.')+'</p>'+
        '<div class="os-booking-contact"><div class="os-field"><label for="osFixedCustomer">Cliente</label><div class="os-search os-fixed-search">'+icon('search')+
          '<input id="osFixedCustomer" type="search" name="customer_name" placeholder="Buscar nome ou telefone" required maxlength="120" autocomplete="off"'+(editing?' readonly':'')+'></div><div id="osFixedCustomers" class="os-customer-results"></div></div>'+
        field('WhatsApp do cliente','customer_phone','tel',existing?.customer_phone||'','required placeholder="(67) 99999-9999"'+(editing?' readonly':''))+'</div>'+
        '<fieldset class="os-fixed-service-fieldset"><legend>Serviço</legend><div class="os-service-options">'+(d.services.length?d.services.map(item=>
          '<button type="button" class="os-service-option" data-os-fixed-service="'+esc(item.id)+'" aria-pressed="'+d.serviceIds.includes(item.id)+'"><strong>'+esc(item.name)+'</strong><small>'+esc(priceLabel(item.price_cents,item.price_mode))+' · '+number(item.duration_min)+' min</small></button>').join(''):'<p class="os-help">Cadastre ao menos um serviço ativo.</p>')+'</div><p class="os-help" id="osFixedServiceSummary"></p></fieldset>'+
        selectField('Profissional','professional_id',[['','Selecionar profissional'],...d.professionals.map(p=>[p.id,p.name])],existing?.professional_id||preset.professionalId||'','required')+
        '<div class="os-booking-schedule"><div class="os-form-grid">'+selectField('Dia da semana','weekday',fixedWeekdays.map((name,i)=>[i,name]),weekday)+
        field('Primeiro atendimento','first_date','date',first,'required')+'</div>'+
        '<div class="os-form-grid">'+field('Horário fixo','local_time','time',editing?String(existing.local_time).slice(0,5):'14:00','required')+
        selectField('Frequência','repeat_pattern',fixedRepeatChoices,repetition)+'</div>'+
        field('Quantidade de próximos atendimentos','occurrence_count','number',String(quantity),'required min="2" max="52" step="1"')+'</div>'+
        '<div id="osFixedPreview" class="os-fixed-preview" aria-live="polite"></div>';
      $('osDialog').innerHTML='<button type="button" class="os-icon-button os-close" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button><h2 id="osDialogTitle">'+esc(titleText)+'</h2>'+dialogForm('fixed-client',content,'Verificar horários');
      const fixedForm=$('osDialog').querySelector('[data-os-form=fixed-client]');
      if(editing){
        fixedForm.elements.customer_name.value=existing.customer_name||'';
        fixedForm.elements.customer_phone.value=existing.customer_phone||'';
      }else{
        if(preset.customerName)fixedForm.elements.customer_name.value=preset.customerName;
        if(preset.customerPhone)fixedForm.elements.customer_phone.value=preset.customerPhone;
      }
      resetFixedPreview();
      prepareBookingDialog();$('osDialogTitle')?.focus({preventScroll:true});
      window.OrionFields?.refresh($('osDialog'));
      if(!d.services.length||!d.professionals.length)fixedForm.querySelector('button[type=submit]').disabled=true;
    }catch(error){if(stillAccount(c)&&state.dialog===d)dialogError(error);}
  }
  function fixedDraft(d,f){
    const phone=customerPhoneValue(f.customer_phone);
    if(!/^(?:\+55[1-9][0-9]{9,10}|\+5959[0-9]{8})$/.test(phone))throw Error('Informe um WhatsApp brasileiro com DDD ou celular paraguaio +595.');
    if(!d.serviceIds.length)throw Error('Selecione ao menos um serviço.');
    if(!f.first_date||!f.local_time||!f.professional_id)throw Error('Informe profissional, data inicial e horário.');
    if(!Number.isInteger(Number(f.occurrence_count))||Number(f.occurrence_count)<2||Number(f.occurrence_count)>52)throw Error('Escolha entre 2 e 52 atendimentos.');
    const repetition=String(f.repeat_pattern||'weekly1');
    if(!['weekly1','weekly2','weekly4','monthly2','monthly4'].includes(repetition))throw Error('Selecione a frequência.');
    return {customer_name:f.customer_name.trim(),customer_phone:phone,
      professional_id:f.professional_id,service_ids:[...d.serviceIds],
      first_date:f.first_date,weekday:Number(f.weekday),
      local_time:f.local_time,interval_weeks:repetition.startsWith('weekly')?Number(repetition.slice(-1)):1,
      monthly_visits:repetition.startsWith('monthly')?Number(repetition.slice(-1)):null,
      occurrence_count:Number(f.occurrence_count)};
  }

  function renderFixedPreview(d,preview){
    const target=$('osFixedPreview');if(!target)return;
    const okay=preview.conflict_count===0;
    target.innerHTML='<section class="os-fixed-preview-card"><div class="os-fixed-preview-heading"><strong>'+icon(okay?'check':'info')+(okay?' Todos os horários disponíveis':' Conflitos encontrados')+'</strong>'+badge(okay?'active':'pending',number(preview.available_count)+' de '+number(preview.count)+' disponíveis')+'</div>'+
      '<p class="os-help">'+number(preview.duration_min)+' min por atendimento · '+esc(priceLabel(preview.price_cents,d.services.some(s=>d.serviceIds.includes(s.id)&&s.price_mode==='from')?'from':'fixed'))+' por visita. Preço e duração seguem o serviço cadastrado.</p>'+
      '<ol class="os-fixed-occurrences">'+rows(preview.occurrences).map(o=>
        '<li class="'+(o.available?'':'os-fixed-conflict')+'"><span>'+icon(o.available?'check':'block')+esc(fmtDate(o.day))+'</span><span>'+esc(timeLabel(o.start_at))+'</span><small>'+esc(o.available?'Disponível':o.reason||'Indisponível')+'</small></li>').join('')+'</ol>'+
      '<p class="os-help">'+(okay?'Confirme para registrar todas as visitas de uma vez.':'Nenhuma visita será registrada enquanto houver conflito. Ajuste a primeira data, serviço, horário ou quantidade e verifique novamente.')+'</p></section>';
    const submit=$('osDialog')?.querySelector('[data-os-form=fixed-client] button[type=submit]');
    if(submit)submit.textContent=okay?'Confirmar '+number(preview.count)+' agendamentos':'Ajustar e verificar novamente';
  }
  async function showFixedSeriesDetail(id){
    if(!id||state.busy)return;
    const c=context(),d=beginAppointmentSheet('fixed-detail','Cliente fixo',
      '<div class="os-appointment-scroll">'+loading('Consultando recorrência...')+'</div>',{seriesId:id});
    if(!d)return;
    try{
      const data=await request(apiPath('/appointments/series/'+encodeURIComponent(id)));
      if(!stillAccount(c)||state.dialog!==d)return;
      d.record=data;
      const interval=data.monthly_visits===2?'2 vezes por mês':data.monthly_visits===4?'4 vezes por mês':({1:'Toda semana',2:'A cada duas semanas',4:'A cada quatro semanas'}[data.interval_weeks]||'Recorrente');
      const times=rows(data.appointments),future=times.filter(x=>x.status==='confirmed'&&Date.parse(x.start_at)>Date.now());
      const content='<div class="os-appointment-scroll"><div class="os-appointment-customer"><span class="os-avatar">'+esc(initials(data.customer_name))+'</span><div><h3>'+esc(data.customer_name)+'</h3><p>'+esc(data.customer_phone||'')+'</p></div></div>'+
        '<section class="os-appointment-section"><h3>Horário combinado</h3><div class="os-summary">'+
        [['Serviço',data.services_label],['Profissional',data.professional_name],['Repetição',interval],['Dia e horário',(fixedWeekdays[data.weekday]||'')+' às '+String(data.local_time).slice(0,5)],['Quantidade',data.occurrence_count+' atendimentos'],['Próxima visita',data.next_start_at?appointmentMoment(data.next_start_at):'Sem visitas futuras']].map(([label,value])=>
          '<div class="os-summary-row"><span>'+esc(label)+'</span><strong>'+esc(value||'—')+'</strong></div>').join('')+'</div></section>'+
        '<section class="os-appointment-section"><div class="os-appointment-section-title"><h3>Atendimentos da série</h3><span>'+times.length+' registros</span></div><div class="os-fixed-dates">'+times.map(item=>
          '<button type="button" data-os-fixed-appointment="'+esc(item.id)+'" class="os-fixed-date-row"><span><strong>'+esc(fmtDate(dateKey(new Date(item.start_at))))+'</strong><small>'+esc(timeLabel(item.start_at))+' · '+esc(item.protocol)+'</small></span>'+badge(item.status)+icon('chevron')+'</button>').join('')+'</div>'+
        '<p class="os-help">Selecione uma visita para cancelar, remarcar ou finalizar somente aquele atendimento.</p></section>'+
        '<p class="os-help">Atendimentos finalizados permanecem no histórico e no financeiro. O encerramento libera apenas horários futuros.</p></div>';
      setAppointmentSheet('Cliente fixo',content,writable()&&future.length?button('Editar recorrência','fixed-edit','','edit')+button('Fechar','close-dialog','os-ghost')+button('Encerrar horários','fixed-stop','os-outline os-appointment-cancel','close'):button('Fechar','close-dialog','os-outline'));
    }catch(error){if(stillAccount(c)&&state.dialog===d)setAppointmentSheet('Cliente fixo','<div class="os-appointment-scroll">'+errorHTML(error)+'</div>',button('Fechar','close-dialog','os-outline'));}
  }
  async function showAppointment(preset={}){
    if(dentalReceptionEnabled()&&(!preset.bookingMode||preset.bookingMode==='exceptional'))
      return showDentalAppointment(preset);
    if(preset.bookingMode==='fixed'){await showFixedClient(preset);return;}
    if(!writable()){toast('Seu acesso permite apenas consultar agendamentos.',true);return;}
    const c=context(),homePreview=homePreviewEnabled()&&state.route==='dashboard';
    if(!showDialog('appointment','Novo agendamento',loading('Carregando clientes, serviços e profissionais…'),{
      homePreview,focusTitle:true,serviceIds:[...(preset.serviceIds||[])],engineServiceIds:[],addonIds:[],addonCache:{},
      customerId:preset.customerId||'',slots:[],availabilityVersion:0,preset
    }))return;
    $('osDialog').classList.add('os-booking-dialog');prepareBookingDialog();const activeDialog=state.dialog;
    try{const [customers,services,professionals,links]=await Promise.all([request(mgmt('/customers?limit=200&status=active')),request(apiPath('/services')),request(apiPath('/professionals')),request(apiPath('/professional_services'))]);if(!stillAccount(c)||state.dialog!==activeDialog)return;
      Object.assign(state.dialog,{customers:rows(customers),services:rows(services).filter(s=>s.active),professionals:rows(professionals).filter(p=>p.active&&p.accepts_appointments!==false),links:rows(links)});state.dialog.serviceIds=state.dialog.serviceIds.filter(id=>state.dialog.services.some(service=>service.id===id));renderAppointmentForm();if(state.dialog.serviceIds.length)await updateAvailability();
    }catch(ex){if(stillAccount(c)&&state.dialog===activeDialog){$('osDialog').innerHTML='<button class="os-icon-button os-close" type="button" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button><h2 id="osDialogTitle">Novo agendamento</h2>'+errorHTML(ex)+button('Fechar','close-dialog','os-outline');prepareBookingDialog();}}
  }
  function prefetchDentalBookingOptions(c){
    const preview={context:c,expires:Date.now()+15000,
      result:dentalReceptionRequest('/booking-options')};
    state.data.dentalBookingPreview=preview;
    preview.result.catch(()=>{
      if(state.data.dentalBookingPreview===preview)delete state.data.dentalBookingPreview;
    });
  }
  function dentalBookingRequest(path,method,data){
    if(path==='/booking-options'){
      const preview=state.data.dentalBookingPreview;
      delete state.data.dentalBookingPreview;
      if(preview&&preview.expires>Date.now()&&current(preview.context))return preview.result;
    }
    return dentalReceptionRequest(path,method,data);
  }
  async function showDentalAppointment(preset={}){
    if(!writable()||!routePermitted('agenda')||!window.OrionDentalReception)return;
    const c=context(),today=dateKey(),day=preset.day||state.filters.agendaDay||today;
    if(!showDialog('appointment-dental','Nova consulta','<div id="osDentalBooking"></div>',{drawer:true,focusTitle:true}))return;
    const d=state.dialog;
    const staffSetup=async (action, id)=>{
      await open('funcionarios');
      if(state.route!=='funcionarios')return;
      if(action==='new')return showProfessional();
      const person=rows(state.data.professionals).find(item=>item.id===id);
      if(person)return action==='hours'?showHours(id):showProfessional(person);
    };
    await window.OrionDentalReception.mountBooking({
      host:$('osDentalBooking'),call:dentalBookingRequest,canAccess:()=>current(c)&&state.dialog===d&&dentalReceptionEnabled(),
      preset,day,today,clockLabel:timeLabel,localTimestamp:localISO,
      close:()=>closeDialog(),
      setBusy:busy=>{
        if(state.dialog!==d)return;
        state.busy=busy;
        const close=$('osDialog').querySelector('.os-close');
        if(close)close.disabled=busy;
      },
      setupActions:{
        ...(routePermitted('funcionarios')?{
          professional:()=>staffSetup('new'), hours:id=>staffSetup('hours',id), links:id=>staffSetup('edit',id)
        }:{}),
        ...(routePermitted('servicos')?{procedure:async()=>{await open('servicos');if(state.route==='servicos')await showService();}}:{})
      },
      onBooked:async (appointment,selectedDay)=>{
        closeDialog();
        state.filters.agendaDay=selectedDay;
        state.filters.agendaFocusDay=selectedDay;
        state.filters.agendaOffset=0;
        state.filters.agendaPeriod='day';
        state.filters.agendaQuery='';
        state.filters.agendaStatus='all';
        state.filters.agendaProfessional='';
        toast('Consulta marcada. Protocolo '+appointment.protocol+'.');
        await open('agenda');
      }
    });
  }
  function renderAppointmentForm(){
    const d=state.dialog;if(d?.type!=='appointment')return;
    const noServices=!d.services.length,noPros=!d.professionals.length;
    const mode=['exceptional','retroactive'].includes(d.preset?.bookingMode)?d.preset.bookingMode:'regular';
    const content='<div class="os-booking-mode">'+selectField('Tipo de registro','booking_mode',bookingModes,mode)+'<p id="osBookingModeHelp" class="os-help"></p></div>'+
      '<div class="os-booking-contact"><div class="os-field"><label for="osBookingCustomer">Cliente</label><div class="os-search" style="max-width:none">'+icon('search')+'<input id="osBookingCustomer" name="customer_name" type="search" placeholder="Buscar nome ou telefone" required maxlength="120" autocomplete="off" aria-autocomplete="list" aria-controls="osBookingCustomers"></div><div id="osBookingCustomers" class="os-customer-results"></div><p id="osBookingCustomerHelp" class="os-help">'+(d.customers.length?'Busque um cliente ou digite o nome para cadastrar.':'Nenhum cliente cadastrado ainda.')+'</p></div>'+
      '<div class="os-booking-phone-group"><div id="osBookingPhone">'+field('WhatsApp do cliente','customer_phone','tel','','required placeholder="(11) 91234-5678"')+'</div>'+
      '<div id="osBookingWalkIn" hidden><label class="os-check os-booking-option"><input type="checkbox" name="walk_in"><span>Cliente avulso, sem WhatsApp</span></label></div></div></div>'+
      '<div class="os-booking-schedule"><div id="osBookingWhen" class="os-form">'+field('Data','day','date',d.homePreview?(d.preset?.day||dateKey()):(state.filters.agendaDay||dateKey()),'required')+
      '<div id="osBookingClock" hidden>'+field('Horário','clock','time',d.preset?.time||'','disabled')+'<span class="os-booking-time-placeholder" aria-hidden="true">hh:mm</span></div></div>'+
      '<div id="osBookingOverlap" hidden><label class="os-check os-booking-option"><input type="checkbox" name="allow_overlap" aria-describedby="osBookingOverlapHelp"><span>Permitir dois clientes neste horário</span></label>'+
      '<p class="os-help" id="osBookingOverlapHelp">Até dois clientes simultâneos. Folgas, bloqueios e a indisponibilidade no site continuam valendo.</p></div></div>'+
      '<fieldset><legend style="font:500 14px/20px var(--os-font);margin:0 0 6px">Serviço</legend><div id="osBookingServices" class="os-service-options">'+(noServices?'<p class="os-help">Cadastre um serviço ativo antes de agendar.</p>':d.services.map(service=>'<button type="button" class="os-service-option" data-os-book-service="'+esc(service.id)+'" aria-pressed="'+d.serviceIds.includes(service.id)+'"><strong>'+esc(service.name)+'</strong><small>'+esc(priceLabel(service.price_cents,service.price_mode))+' · '+number(service.duration_min)+' min</small></button>').join(''))+'</div></fieldset>'+
      '<div id="osBookingAddons" class="hidden"></div>'+selectField('Profissional','professional_id',[['',noPros?'Nenhum profissional disponível':'Selecionar'],...d.professionals.map(pro=>[pro.id,pro.name])],d.preset?.professionalId||'','required')+
      '<div id="osBookingSlotField" class="os-field"><label for="osBookingSlot">Horário</label><select id="osBookingSlot" name="start_at" required disabled><option value="">Escolha profissional e serviço</option></select><p id="osBookingSlotHelp" class="os-help"></p></div>'+
      '<div id="osBookingSummary" class="os-summary hidden"></div>'+
      '<div id="osBookingCompleted" class="os-booking-schedule" hidden><div class="os-form-grid">'+moneyField('Valor final (R$)','final_total','text','','disabled inputmode="decimal" placeholder="0,00"')+
      field('Duração real (min)','actual_duration_min','number','','disabled min="1" max="1440" step="1" placeholder="Opcional"')+'</div><p class="os-help">O atendimento será concluído e o recebimento ficará pendente no Financeiro.</p></div>';
    $('osDialog').innerHTML='<button class="os-icon-button os-close" type="button" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button><h2 id="osDialogTitle">Novo agendamento</h2>'+dialogForm('appointment',content,'Agendar');
    const form=$('osDialog').querySelector('[data-os-form=appointment]');
    if(d.preset?.customerName)form.elements.customer_name.value=d.preset.customerName;
    if(d.preset?.customerPhone)form.elements.customer_phone.value=d.preset.customerPhone;
    d.bookingMode=mode;syncBookingMode();
    if(noServices||noPros)form.querySelectorAll('button[type=submit]').forEach(button=>{button.disabled=true;});
    prepareBookingDialog();window.OrionFields?.refresh($('osDialog'));
    $('osDialogTitle')?.focus({preventScroll:true});
  }
  function syncBookingMode(){
    const d=state.dialog,form=$('osDialog')?.querySelector('[data-os-form=appointment]');if(d?.type!=='appointment'||!form||d.holdForm||d.manualOperation)return;
    const mode=form.elements.booking_mode.value,manual=mode!=='regular',retro=mode==='retroactive';
    d.bookingMode=mode;$('osBookingWhen').classList.toggle('os-booking-date-time',manual);
    $('osBookingModeHelp').textContent=retro?'Registre um atendimento que já terminou.':manual?'Informe o horário, inclusive fora do expediente.':'Escolha um horário disponível na agenda.';
    $('osBookingOverlap').hidden=mode!=='exceptional';form.elements.allow_overlap.disabled=mode!=='exceptional';if(mode!=='exceptional')form.elements.allow_overlap.checked=false;
    $('osBookingWalkIn').hidden=!manual;form.elements.walk_in.disabled=!manual;if(!manual)form.elements.walk_in.checked=false;
    const selected=d.customers.find(customer=>customer.id===d.customerId);
    if(manual&&form.elements.walk_in.checked&&selected?.phone)form.elements.walk_in.checked=false;
    const walkIn=manual&&form.elements.walk_in.checked;
    $('osBookingPhone').hidden=walkIn;form.elements.customer_phone.disabled=walkIn;form.elements.customer_phone.required=!walkIn;
    $('osBookingClock').hidden=!manual;form.elements.clock.disabled=!manual;form.elements.clock.required=manual;
    $('osBookingSlotField').hidden=manual;form.elements.start_at.required=!manual;form.elements.start_at.disabled=manual||!d.slots.length;
    $('osBookingCompleted').hidden=!retro;form.elements.final_total.disabled=!retro;form.elements.final_total.required=retro;form.elements.actual_duration_min.disabled=!retro;
    form.elements.day.max=retro?dateKey():'';
    const submit=form.querySelector('[type=submit]');
    submit.textContent=retro?'Registrar atendimento':'Agendar';
  }
  function renderBookingAddons(d){const target=$('osBookingAddons');if(!target)return;const options=d.addons||[];target.classList.toggle('hidden',!options.length);target.innerHTML=options.length?'<fieldset><legend>Adicionais (opcional)</legend><div class="os-booking-addon-options">'+options.map(item=>'<label class="os-check"><input type="checkbox" data-os-book-addon="'+esc(item.addon_service_id)+'" '+(d.addonIds.includes(item.addon_service_id)?'checked':'')+'><span>'+esc(item.name)+'<small>'+esc(priceLabel(item.price_cents,item.price_mode))+' · '+(item.add_duration?'+ '+number(item.duration_min)+' min':'sem tempo extra')+'</small></span></label>').join('')+'</div></fieldset>':'';}
  function renderBookingSummary(d,selected,prepared=null){
    const addons=(d.addons||[]).filter(item=>d.addonIds.includes(item.addon_service_id)),
      total=prepared?.price_cents??selected.reduce((sum,item)=>sum+number(item.price_cents),0)+
        addons.reduce((sum,item)=>sum+number(item.price_cents),0),
      duration=prepared?.duration_min??selected.reduce((sum,item)=>sum+number(item.duration_min),0)+
        addons.reduce((sum,item)=>sum+(item.add_duration?number(item.duration_min):0),0),
      variable=prepared?.price_mode==='from'||selected.some(x=>x.price_mode==='from')||
        addons.some(x=>x.price_mode==='from');
    d.estimatedTotal=total;d.estimatedDuration=duration;
    const completedTotal=$('osDialog')?.querySelector('[name=final_total]');if(completedTotal&&!d.finalTotalTouched)completedTotal.value=selected.length?currencyInput(total):'';
    $('osBookingSummary').classList.toggle('hidden',!selected.length);
    $('osBookingSummary').innerHTML='<div class="os-summary-row"><span>Serviços e adicionais</span><strong>'+
      (selected.length+addons.length)+'</strong></div><div class="os-summary-row"><span>Duração</span><strong>'+
      duration+' min</strong></div><div class="os-summary-row os-total"><span>'+
      (variable?'Mínimo estimado':'Total')+'</span><strong>'+esc(priceLabel(total,variable?'from':'fixed'))+
      '</strong></div>'+(variable?'<p class="os-help">O valor final será confirmado pela equipe ao concluir o atendimento. O mínimo não é uma cobrança definitiva.</p>':'');
  }
  async function updateAvailability(){
    const d=state.dialog,form=$('osDialog')?.querySelector('form');if(d?.type!=='appointment'||!form||d.holdForm||d.manualOperation)return;
    const professional=form.elements.professional_id.value,day=form.elements.day.value,slot=$('osBookingSlot'),version=++d.availabilityVersion,c=context(),selected=d.services.filter(service=>d.serviceIds.includes(service.id));
    d.slots=[];d.engineServiceIds=[...d.serviceIds];d.selectionPending=true;d.selectionError='';
    slot.replaceChildren(new Option('Escolha profissional e serviço',''));slot.disabled=true;$('osBookingSlotHelp').textContent='';
    const base=selected.length===1?selected[0].id:'';
    if(d.addonBase!==base){d.addonBase=base;d.addonIds=[];d.addons=[];}
    renderBookingAddons(d);renderBookingSummary(d,selected);
    try{
      if(base){
        if(!d.addonCache[base]){const data=await request(mgmt('/services/'+encodeURIComponent(base)+'/addons'));if(!stillAccount(c)||state.dialog!==d||version!==d.availabilityVersion)return;d.addonCache[base]=rows(data).filter(item=>item.active!==false);}
        d.addons=d.addonCache[base];d.addonIds=d.addonIds.filter(id=>d.addons.some(item=>item.addon_service_id===id));renderBookingAddons(d);renderBookingSummary(d,selected);
      }
      if(!professional||!day||!selected.length)return;
      if(base&&d.addonIds.length){
        const prepared=await request(mgmt('/booking-selection'),'POST',{service_id:base,professional_id:professional,addon_ids:[...d.addonIds]});
        if(!stillAccount(c)||state.dialog!==d||version!==d.availabilityVersion)return;
        if(!prepared.engine_service_id)throw Error('Não foi possível preparar os adicionais deste atendimento.');
        d.engineServiceIds=[prepared.engine_service_id];renderBookingSummary(d,selected,prepared);
      }
      if(d.bookingMode!=='regular')return;
      slot.replaceChildren(new Option('Consultando horários…',''));
      const params=new URLSearchParams({professional_id:professional,day});d.engineServiceIds.forEach(id=>params.append('service_ids',id));
      const data=await request(apiPath('/availability?'+params));if(!stillAccount(c)||state.dialog!==d||version!==d.availabilityVersion)return;
      d.slots=data.slots||[];slot.replaceChildren(new Option(d.slots.length?'Selecionar horário':'Sem horários disponíveis',''));
      d.slots.forEach(value=>slot.add(new Option(timeLabel(value),value)));slot.disabled=!d.slots.length;
      if(d.preset?.time){const preferred=d.slots.find(value=>timeLabel(value)===d.preset.time);if(preferred)slot.value=preferred;}
      $('osBookingSlotHelp').textContent=d.slots.length?'Horários no fuso '+(data.timezone||zone())+'.':'Tente outro dia ou profissional.';
    }catch(error){
      if(stillAccount(c)&&state.dialog===d&&version===d.availabilityVersion){
        d.selectionError=error.message;slot.replaceChildren(new Option('Não foi possível carregar',''));$('osBookingSlotHelp').textContent=error.message;
        if(d.bookingMode!=='regular'){const message=form.querySelector('.os-form-message');if(message)message.textContent=error.message;}
      }
    }finally{if(stillAccount(c)&&state.dialog===d&&version===d.availabilityVersion)d.selectionPending=false;}
  }
  async function submitManualAppointment(form,d,values){
    if(state.busy||!writable())return;
    let operation=d.manualOperation;
    if(!operation){
      if(d.selectionPending)throw Error('Aguarde a conferência dos serviços.');
      if(d.selectionError)throw Error(d.selectionError);
      if(!d.serviceIds.length)throw Error('Selecione ao menos um serviço.');
      const mode=form.elements.booking_mode.value,walkIn=form.elements.walk_in.checked;
      if(!['exceptional','retroactive'].includes(mode))throw Error('Selecione o tipo de registro.');
      const customerPhone=walkIn?null:customerPhoneValue(values.customer_phone);
      if(!walkIn&&!customerPhone)throw Error('Informe o WhatsApp ou marque Cliente avulso.');
      if(!values.day||!/^\d{2}:\d{2}$/.test(values.clock||''))throw Error('Informe a data e o horário do atendimento.');
      const start=localISO(values.day,values.clock),retro=mode==='retroactive';
      const actual=retro&&values.actual_duration_min?Number(values.actual_duration_min):null;
      if(actual!==null&&(!Number.isInteger(actual)||actual<1||actual>1440))throw Error('Informe uma duração entre 1 e 1440 minutos.');
      const payload={mode,professional_id:values.professional_id,service_ids:[...d.engineServiceIds],customer_id:d.customerId||null,
        customer_name:values.customer_name.trim(),customer_phone:customerPhone,walk_in:walkIn,start_at:start,
        final_total_cents:retro?cents(values.final_total):null,actual_duration_min:actual,
        allow_overlap:mode==='exceptional'&&form.elements.allow_overlap.checked};
      const selected=d.customers.find(customer=>customer.id===d.customerId);
      operation={payload:{...payload,idempotency_key:requestKey(form,payload)},day:values.day,customerUpdate:selected&&customerPhone&&customerPhoneValue(selected.phone)!==customerPhone?{id:selected.id,phone:customerPhone,version:selected.version}:null};
    }
    const c=context(),message=form.querySelector('.os-form-message'),submit=form.querySelector('[type=submit]');
    message.textContent='';d.manualOperation=operation;markBusy(form,true);let result=null;
    try{
      if(operation.customerUpdate){
        const update=operation.customerUpdate,path=mgmt('/customers/'+encodeURIComponent(update.id));let updated;
        try{updated=await request(path,'PATCH',{phone:update.phone,expected_version:update.version});}
        catch(error){
          if(error.status>=400&&error.status<500&&error.status!==409)throw error;
          try{updated=await request(path);}catch{throw error;}
          if(updated?.id!==update.id||customerPhoneValue(updated.phone)!==update.phone)throw error;
        }
        if(!stillAccount(c)||state.dialog!==d)return;
        const selected=d.customers.find(customer=>customer.id===update.id);if(selected)Object.assign(selected,updated);operation.customerUpdate=null;
      }
      result=await request(apiPath('/appointments/manual'),'POST',operation.payload);
      if(!current(c)||state.dialog!==d)return;
      const expected=operation.payload.mode==='retroactive'?'completed':'confirmed';
      if(!result?.id||result.status!==expected)throw Error('Não foi possível confirmar o registro. Tente novamente para verificar a mesma solicitação.');
      d.manualOperation=null;state.filters.agendaDay=operation.day;
    }catch(error){
      result=null;if(!stillAccount(c)||state.dialog!==d)return;
      if(error.status>=400&&error.status<500&&![408,429].includes(error.status))d.manualOperation=null;
      message.textContent=(error.message||'Não foi possível registrar.')+(d.manualOperation?' Os dados foram preservados. Tente novamente para conferir a mesma solicitação.':'');
    }finally{
      if(stillAccount(c)){
        markBusy(form,false);
        if(state.dialog===d&&d.manualOperation){
          form.querySelector('fieldset').disabled=true;
          submit.textContent='Verificar este registro';
        }else if(state.dialog===d)syncBookingMode();
      }
      else state.busy=false;
    }
    if(!current(c)||state.dialog!==d)return;
    if(result){
      closeDialog();toast(operation.payload.mode==='retroactive'?'Atendimento registrado como concluído. O recebimento está pendente no Financeiro.':'Agendamento excepcional registrado.');
      if(state.route==='dashboard'&&homePreviewEnabled())await loadHomePreview(c,dateKey(),{background:true,force:true});
      else await open(state.route,{keepScroll:true});
    }
  }
  function freezePendingBooking(form,d){
    form.querySelectorAll('fieldset').forEach(fieldset=>fieldset.disabled=true);
    const submit=form.querySelector('button[type=submit]');if(submit){submit.disabled=!writable();submit.textContent=d.holdId?'Tentar confirmar a mesma reserva':'Verificar e confirmar esta reserva';}
    if(!$('osPendingBooking'))form.querySelector('.os-home-booking-scroll').insertAdjacentHTML('afterbegin','<div id="osPendingBooking" class="os-notice os-warning">'+icon('info')+'<p>Os dados foram preservados para verificar a mesma reserva. '+(d.holdId?'Protocolo: '+esc(d.holdRecord?.protocol||d.holdId)+'. ':'')+'Tente confirmar novamente ou consulte a Agenda antes de criar outro agendamento.</p></div>');
  }
  function filterBookingCustomers(value){const d=state.dialog;if(d?.type!=='appointment'||d.holdForm||d.manualOperation)return;const q=value.toLocaleLowerCase('pt-BR').trim(),digits=q.replace(/\D/g,'');d.customerId='';const list=q?d.customers.filter(c=>c.name.toLocaleLowerCase('pt-BR').includes(q)||(digits&&(c.phone||'').replace(/\D/g,'').includes(digits))).slice(0,8):[];
    $('osBookingCustomerHelp').textContent=d.customers.length?'Busque um cliente ou digite o nome para cadastrar.':'';
    $('osBookingCustomers').innerHTML=list.map(c=>'<button type="button" data-os-book-customer="'+esc(c.id)+'"><span>'+esc(c.name)+'</span><small>'+esc(c.phone||'Sem WhatsApp')+'</small></button>').join('');}
  function appointmentCan(a,action){return writable()&&typeof a?.updated_at==='string'&&Array.isArray(a.allowed_actions)&&a.allowed_actions.includes(action);}
  function appointmentMoment(value,timeZone=zone()){
    const moment=financeMoment(value,timeZone);
    return moment?moment.date+' às '+moment.time:'Não informado';
  }
  function appointmentBrief(a){
    const timeZone=a.timezone||zone(),start=financeMoment(a.start_at,timeZone),end=financeMoment(a.end_at,timeZone);
    const time=appointmentMoment(a.start_at,timeZone)+(end?' – '+(end.date!==start?.date?end.date+' às ':'')+end.time:'');
    return '<div class="os-appointment-brief">'+appointmentBadge(a)+'<strong>'+esc(appointmentName(a))+'</strong><span>'+esc(time)+
      '</span><small>'+esc(appointmentProfessional(a))+' · '+appointmentDuration(a)+' min</small></div>';
  }
  function setAppointmentSheet(titleText,content,footer=''){
    const dialog=$('osDialog');if(!dialog?.open)return;
    dialog.innerHTML='<header class="os-appointment-sheet-header"><h2 id="osDialogTitle" tabindex="-1">'+esc(titleText)+'</h2>'+'<button type="button" class="os-icon-button os-close" data-os-action="close-dialog" aria-label="Fechar detalhes do agendamento">'+icon('close')+'</button>'+'</header>'+content+(footer?'<footer class="os-appointment-sheet-footer">'+footer+'</footer>':'');
  }
  function beginAppointmentSheet(type,titleText,content,meta={}){
    if(!showDialog(type,titleText,'',{drawer:true,agendaSheet:true,...meta}))return null;
    setAppointmentSheet(titleText,content);return state.dialog;
  }
  function appointmentForm(type,content,submitLabel,destructive=false){
    return '<form class="os-appointment-form" data-os-form="'+type+'"><div class="os-appointment-scroll"><fieldset class="os-form">'+content+'</fieldset><div class="os-form-message" role="alert" tabindex="-1"></div></div><footer class="os-appointment-sheet-footer">'+button('Voltar aos detalhes','appointment-back','os-outline')+'<button type="submit" class="os-button'+(destructive?' os-danger':'')+'">'+esc(submitLabel)+'</button></footer></form>';
  }
  const appointmentEventLabels={exceptional_created:'Agendamento excepcional criado',retroactive_created:'Atendimento passado registrado',services_added:'Serviços adicionados',hold_created:'Reserva criada',hold_expired:'Reserva expirada',confirmed:'Agendamento confirmado',rescheduled:'Agendamento remarcado',cancelled:'Agendamento cancelado',completed:'Atendimento finalizado',no_show:'Falta registrada'};
  const appointmentSourceLabels={panel:'Painel Orion',public_site:'Site de agendamento',whatsapp:'WhatsApp',whatsapp_qr:'WhatsApp',whatsapp_meta:'WhatsApp',system:'Sistema',unknown:'Origem não informada'};
  const appointmentActorLabels={support:'Suporte',admin:'Administração',owner:'Proprietário',editor:'Equipe',professional:'Profissional',customer:'Cliente',system:'Sistema'};
  function appointmentHistory(a,timeZone){
    const history=rows(a.history),total=number(a.history_total??history.length);
    const events=history.map(item=>{
      const attribution=item.event==='cancelled'?({customer:'Solicitado pelo cliente',professional:'Solicitado pelo profissional',business:'Solicitado pela empresa',system:'Cancelamento automático'}[item.requested_by]||'Quem solicitou não foi registrado'):'';
      const actor=appointmentActorLabels[item.actor?.role];
      const origin=[...new Set([appointmentSourceLabels[item.source]||'Origem não informada',actor,attribution].filter(Boolean))].join(' · ');
      return '<li><span class="os-history-dot" aria-hidden="true"></span><div>'+
        '<strong>'+esc(appointmentEventLabels[item.event]||'Atualização do agendamento')+'</strong>'+
        '<time datetime="'+esc(item.occurred_at)+'">'+esc(appointmentMoment(item.occurred_at,timeZone))+'</time>'+
        '<small>'+esc(origin)+'</small>'+
        (item.event==='rescheduled'&&item.previous?.start_at?'<p>Horário anterior: '+esc(appointmentMoment(item.previous.start_at,timeZone))+'</p>':'')+
        (item.reason?'<p class="os-appointment-reason">'+esc(item.reason)+'</p>':'')+'</div></li>';
    });
    return '<section class="os-appointment-section"><div class="os-appointment-section-title"><h3>Histórico</h3><span>'+
      total+(total===1?' registro':' registros')+'</span></div>'+
      (events.length?'<ol class="os-appointment-history">'+events.join('')+'</ol>':'<p class="os-help">Nenhum evento registrado.</p>')+
      (a.history_has_more?'<p class="os-help">Exibindo os '+history.length+' eventos mais recentes.</p>':'')+'</section>';
  }
  function appointmentDetailActions(can){
    const reschedule=can('reschedule')?button('Remarcar','reschedule-appointment','os-outline','calendar'):'';
    const primary=can('confirm')?button('Confirmar reserva','confirm-appointment','','check'):
      can('complete')?button('Finalizar atendimento','complete-appointment','','check'):'';
    const options=(primary?reschedule:'')+
      (can('no_show')?button('Registrar falta','no-show-appointment','os-outline os-appointment-option-danger','block'):'')+
      (can('cancel')?button('Cancelar agendamento','cancel-appointment','os-outline os-appointment-option-danger','close'):'');
    const disclosure=options?'<div class="os-appointment-options">'+
      button('Mais opções','appointment-more','os-outline','more','id="osAppointmentMore" aria-expanded="false" aria-controls="osAppointmentOptions"')+
      '<div id="osAppointmentOptions" class="os-appointment-options-list" hidden>'+options+'</div></div>':'';
    return disclosure+(primary||reschedule);
  }
  function setAppointmentOptions(open,restoreFocus=false){
    const button=$('osAppointmentMore'),list=$('osAppointmentOptions');
    if(!button||!list)return;
    if(!open&&(restoreFocus||list.contains(document.activeElement)))button.focus({preventScroll:true});
    list.hidden=!open;
    button.setAttribute('aria-expanded',String(open));
  }
  function appointmentDetailOverview(a,timeZone){
    const name=appointmentName(a),phone=typeof a.customer_phone==='string'?a.customer_phone:'';
    const start=financeMoment(a.start_at,timeZone),end=financeMoment(a.end_at,timeZone);
    const day=start?dateLabel(a.start_at,{timeZone,weekday:'long',day:'numeric',month:'long',year:'numeric'}):'Data indisponível';
    const hours=start?start.time+(end?' – '+(end.date!==start.date?end.date+' às ':'')+end.time:''):'';
    const duration=appointmentDuration(a);
    return '<section class="os-appointment-overview" aria-label="Resumo do agendamento">'+
      '<div class="os-appointment-state-row">'+appointmentBadge(a)+'</div>'+
      '<div class="os-appointment-customer"><span class="os-avatar" aria-hidden="true">'+esc(initials(name))+'</span>'+
      '<div><h3>'+esc(name)+'</h3><p>'+esc(phone?sharedFields().phoneDisplay(phone):'WhatsApp não informado')+'</p></div>'+
      (phone?button('','appointment-copy-phone','os-icon-button os-ghost','copy','aria-label="Copiar WhatsApp do cliente" title="Copiar WhatsApp do cliente"'):'')+'</div>'+
      '<div class="os-appointment-overview-facts"><div class="os-appointment-when">'+icon('calendar')+
      '<div><strong>'+esc(day)+'</strong>'+(hours?'<span>'+esc(hours)+(duration?' · '+duration+' min':'')+'</span>':'')+'</div></div>'+
      '<div class="os-appointment-when">'+icon('users')+'<div><span>Profissional</span><strong>'+esc(appointmentProfessional(a))+'</strong></div></div></div>'+
      (a.protocol?'<div class="os-appointment-protocol"><div><span>Protocolo</span><strong>'+esc(a.protocol)+'</strong></div>'+
        button('Copiar','appointment-copy-protocol','os-ghost os-small','copy','aria-label="Copiar protocolo"')+'</div>':'')+
      '</section>';
  }
  function appointmentDetailServices(a,can){
    const items=rows(a.items),variable=a.price_mode==='from'&&a.status!=='completed',mode=variable?'from':'fixed';
    return '<section class="os-appointment-section"><div class="os-appointment-section-title"><h3>Serviços</h3>'+
      (can('add_services')?button('Adicionar serviços','appointment-extras','os-outline os-small','plus'):'')+'</div>'+
      (items.length?'<ul class="os-appointment-services">'+items.map(item=>'<li><div><strong>'+esc(item.name_snapshot||'Serviço registrado')+'</strong><small>'+
        number(item.duration_snapshot_min)+' min'+(item.item_origin==='extra'?' · Adicionado no atendimento':'')+
        (item.item_origin==='extra'&&item.added_duration_min===0?' · Sem tempo extra':'')+'</small></div>'+
        '<span>'+esc(priceLabel(item.price_snapshot_cents,item.price_mode_snapshot))+'</span></li>').join('')+'</ul>':'<p class="os-help">Nenhum serviço registrado.</p>')+
      '<dl class="os-appointment-totals"><div><dt>'+(variable?'Valor mínimo previsto':'Valor dos serviços')+
      '</dt><dd>'+esc(priceLabel(a.original_total_cents??a.total_cents,mode))+'</dd></div><div><dt>Desconto</dt><dd>'+money(a.discount_cents)+
      '</dd></div><div class="os-appointment-net"><dt>'+(variable?'Mínimo estimado':'Total líquido')+'</dt><dd>'+
      esc(priceLabel(a.total_cents,mode))+'</dd></div></dl>'+
      (a.status==='completed'?'<p class="os-help">O recebimento é acompanhado separadamente no Financeiro.</p>':
        variable?'<p class="os-help">O valor final é informado pela equipe na conclusão.</p>':'')+'</section>';
  }
  function renderAppointmentDetail(d,notice=''){
    const a=d.record,can=action=>appointmentCan(a,action),cancel=a.cancellation;
    const savedTimeZone=a.timezone||zone();
    const timeZone=financeMoment(a.start_at,savedTimeZone)?savedTimeZone:zone();
    let content='<div class="os-appointment-scroll os-appointment-detail">'+
      (notice?'<div class="os-notice os-appointment-notice" role="status">'+icon('info')+'<p>'+esc(notice)+'</p></div>':'')+
      appointmentDetailOverview(a,timeZone);
    const reception=d.reception;
    if(reception?.patient_id){
      const today=dateKey()===dateKey(new Date(a.start_at));
      const progress=reception.started_at?'Em atendimento':reception.checked_in_at?'Aguardando atendimento':'Consulta marcada';
      content+='<section class="os-appointment-section"><div class="os-appointment-section-title"><h3>'+esc(
        window.OrionDentalReception?.visitLabel(reception.visit_type)||'Paciente vinculado')+'</h3>'+
        button('Abrir ficha','dental-open-appointment-patient','os-outline os-small','fileCheck')+'</div>'+
        (reception.room_name?'<p>'+esc(reception.room_name)+'</p>':'')+
        (reception.administrative_note?'<p class="os-dental-reception-note">'+esc(reception.administrative_note)+'</p>':'')+
        (a.status==='confirmed'&&reception.visit_type?'<p class="os-help">'+progress+'</p>'+
          (today&&writable()&&!reception.started_at?button(reception.checked_in_at?'Iniciar atendimento':'Registrar chegada',
            reception.checked_in_at?'dental-start-visit':'dental-arrival-visit','os-outline os-small','check'):''):'')+'</section>';
    }
    if(appointmentState(a)==='expired_hold'||a.status==='cancelled'){
      const expired=appointmentState(a)==='expired_hold';
      const reason=expired?'O prazo para confirmar terminou.':{customer:'Solicitado pelo cliente ou paciente.',professional:'Solicitado pelo profissional.',business:'Solicitado pela empresa.',system:'Cancelamento registrado pelo sistema.'}[cancel?.requested_by]||'Solicitante não informado.';
      content+='<section class="os-appointment-section"><h3>'+(expired?'Reserva expirada':'Cancelamento')+'</h3><p>'+esc(reason)+'</p>'+
        (cancel?.reason?'<p class="os-appointment-reason">'+esc(cancel.reason)+'</p>':'')+
        (cancel?.occurred_at?'<small class="os-help">'+esc(appointmentMoment(cancel.occurred_at,timeZone))+'</small>':'')+'</section>';
    }
    content+=appointmentDetailServices(a,can);
    if(a.status==='completed'&&permitted('finance.basic'))content+='<section class="os-appointment-section"><div id="osAppointmentReceipts">'+loading('Consultando recebimento…')+'</div></section>';
    if(a.booking_mode==='retroactive')content+='<section class="os-appointment-section"><h3>Registro do atendimento</h3><p class="os-help">Realizado em '+esc(appointmentMoment(a.start_at,timeZone))+'. Registrado em '+esc(appointmentMoment(a.created_at,timeZone))+'.</p></section>';
    if(a.actual_duration_min||a.services_duration_min&&a.services_duration_min!==appointmentDuration(a))content+='<section class="os-appointment-section"><h3>Duração</h3><dl class="os-appointment-totals"><div><dt>Horário reservado</dt><dd>'+appointmentDuration(a)+' min</dd></div>'+(a.services_duration_min?'<div><dt>Tempo dos serviços</dt><dd>'+number(a.services_duration_min)+' min</dd></div>':'')+(a.actual_duration_min?'<div><dt>Duração realizada</dt><dd>'+number(a.actual_duration_min)+' min</dd></div>':'')+'</dl></section>';
    if(a.series_id)content+='<section class="os-appointment-section os-fixed-appointment-link"><div><strong>'+icon('repeat')+' Cliente fixo</strong><p class="os-help">Cancelar ou remarcar este horário preserva as demais visitas.</p></div>'+button('Ver recorrência','fixed-open-from-appointment','os-outline os-small','chevron')+'</section>';
    setAppointmentSheet('Detalhes do agendamento',content+appointmentHistory(a,timeZone)+'</div>',appointmentDetailActions(can));
  }
  function refreshAppointmentView(c){
    if(!current(c))return;
    if(state.route==='agenda')void loadAgenda(c,{catalogue:false});
    if(state.route==='dashboard'&&homePreviewEnabled())void loadHomePreview(c,dateKey(),{background:true,force:true}).catch(()=>{});
  }
  async function showAppointmentDetail(id,{notice='',trigger=null}={}){
    if(!id||state.busy)return;const c=context(),d=beginAppointmentSheet('appointment-detail','Detalhes do agendamento','<div class="os-appointment-scroll">'+loading('Atualizando o agendamento...')+'</div>',{appointmentId:id,...(trigger?.isConnected?{trigger}:{})});if(!d)return;
    try{
      const relative='/appointments/'+encodeURIComponent(id);
      const [record,reception]=await Promise.all([request(apiPath(relative)),dentalReceptionEnabled()?
        dentalReceptionRequest(relative).catch(()=>null):null]);
      if(!current(c)||state.dialog!==d)return;
      if(!record||String(record.id)!==String(id)||!record.status)throw Error('Não foi possível confirmar os dados deste agendamento.');
      d.reception=reception;
      d.record=reception?.patient_name?{...record,customer_display_name:reception.patient_name}:record;
      renderAppointmentDetail(d,notice);
      $('osDialogTitle')?.focus();
      if(record.status==='completed'&&permitted('finance.basic'))void loadAppointmentReceipts(d);
    }
    catch(error){if(!current(c)||state.dialog!==d)return;setAppointmentSheet('Detalhes do agendamento','<div class="os-appointment-scroll"><div class="os-agenda-error" role="alert"><h3>Não foi possível consultar o agendamento</h3><p>'+esc(error.message||'Confira a conexão e tente novamente.')+'</p>'+button('Tentar novamente','appointment-back','os-outline','refresh')+'</div></div>');$('osDialogTitle')?.focus();}
  }
  function appointmentExtraItems(items){
    return '<ul class="os-appointment-services">'+rows(items).map(item=>'<li><div><strong>'+esc(item.name_snapshot||'Serviço registrado')+'</strong><small>'+(item.item_origin==='extra'?'Adicionado no atendimento':'Serviço original')+'</small></div><span>'+esc(priceLabel(item.price_snapshot_cents,item.price_mode_snapshot))+'</span></li>').join('')+'</ul>';
  }
  async function showAppointmentExtras(){
    const a=state.dialog?.record;if(!appointmentCan(a,'add_services'))return;
    const c=context(),d=beginAppointmentSheet('appointment-extras','Adicionar serviços','<div class="os-appointment-scroll">'+loading('Carregando serviços disponíveis…')+'</div>',{record:a,appointmentId:a.id,extraIds:[],extraPreview:null});if(!d)return;
    try{
      const data=await request(apiPath('/appointments/'+encodeURIComponent(a.id)+'/extras-catalog'));
      if(!current(c)||state.dialog!==d)return;
      if(!data?.appointment||String(data.appointment.id)!==String(a.id)||!Array.isArray(data.services))throw Error('Não foi possível confirmar os serviços deste atendimento.');
      d.record=data.appointment;
      if(!appointmentCan(d.record,'add_services')){await showAppointmentDetail(a.id,{notice:'Este atendimento não está disponível para adicionar serviços.'});return;}
      d.extraServices=data.services;d.extraLimit=Math.max(0,Math.min(6,number(data.max_items)||6)-rows(d.record.items).length);
      const recommended=data.services.filter(item=>item.recommended),others=data.services.filter(item=>!item.recommended);
      const choices=(items,label)=>items.length?'<fieldset class="os-extra-options"><legend>'+esc(label)+'</legend>'+items.map(item=>'<label class="os-check"><input type="checkbox" name="extra_service_ids" data-os-extra-service="'+esc(item.id)+'" value="'+esc(item.id)+'"><span><strong>'+esc(item.name)+'</strong><small>'+esc(priceLabel(item.price_cents,item.price_mode))+' · '+(item.add_duration===false?'sem tempo extra':number(item.duration_min)+' min')+'</small></span></label>').join('')+'</fieldset>':'';
      const available=d.extraLimit>0&&d.extraServices.length>0;
      const content=appointmentBrief(d.record)+'<section class="os-appointment-section"><h3>Serviços registrados</h3>'+appointmentExtraItems(d.record.items)+'</section>'+
        (available?choices(recommended,'Adicionais deste atendimento')+choices(others,recommended.length?'Outros serviços':'Serviços disponíveis')+
          '<p class="os-help">Selecione até '+d.extraLimit+' serviço'+(d.extraLimit===1?'':'s')+'. Os itens já registrados serão preservados.</p>'+
          (Date.parse(d.record.start_at)<=Date.now()?field('Duração realizada (min, opcional)','actual_duration_min','number','','min="1" max="1440" step="1"'):'')+
          '<div id="osExtraPreview" class="os-summary" hidden aria-live="polite"></div>'+
          '<div id="osExtraConflict" class="os-extra-conflict" hidden><p id="osExtraConflictMessage" class="os-help" aria-live="polite" aria-atomic="true"></p>'+checkField('Manter o horário reservado e registrar os extras','preserve_reserved_time',false,'Os horários dos demais clientes permanecem como estão.')+'</div>':
          '<p class="os-help">'+(d.extraLimit?'Não há outros serviços disponíveis para este profissional.':'Este atendimento já contém o limite de serviços.')+'</p>');
      setAppointmentSheet('Adicionar serviços',appointmentForm('appointment-extras',content,'Conferir serviços'));
      const form=$('osDialog').querySelector('form');form.querySelector('[type=submit]').disabled=!available;
      if(form.elements.preserve_reserved_time)form.elements.preserve_reserved_time.disabled=true;
      window.OrionFields?.refresh($('osDialog'));$('osDialogTitle')?.focus();
    }catch(error){if(current(c)&&state.dialog===d)setAppointmentSheet('Adicionar serviços','<div class="os-appointment-scroll">'+errorHTML(error)+button('Tentar novamente','appointment-extras','os-outline','refresh')+button('Voltar aos detalhes','appointment-back','os-ghost')+'</div>');}
  }
  function resetExtrasPreview(d=state.dialog){
    if(d?.type!=='appointment-extras'||d.pendingExtras)return;
    d.extraPreview=null;d.extraPreviewSignature=null;
    const form=$('osDialog')?.querySelector('form');if(!form)return;
    if($('osExtraPreview'))$('osExtraPreview').hidden=true;
    if($('osExtraConflict'))$('osExtraConflict').hidden=true;
    if(form.elements.preserve_reserved_time){form.elements.preserve_reserved_time.checked=false;form.elements.preserve_reserved_time.required=false;form.elements.preserve_reserved_time.disabled=true;}
    form.querySelector('[type=submit]').textContent='Conferir serviços';
  }
  function renderExtrasPreview(d){
    const preview=d.extraPreview,form=$('osDialog')?.querySelector('form'),target=$('osExtraPreview');if(!preview||!target||!form)return;
    target.hidden=false;
    const selected=[...form.querySelectorAll('[name=extra_service_ids]:checked')].map(input=>input.value),variable=d.record.price_mode==='from'||d.extraServices.some(item=>selected.includes(item.id)&&item.price_mode==='from');
    target.innerHTML='<div class="os-summary-row"><span>Tempo dos serviços</span><strong>'+number(preview.services_duration_min)+' min</strong></div>'+
      '<div class="os-summary-row"><span>Horário reservado</span><strong>'+esc(timeLabel(d.record.start_at))+' a '+esc(timeLabel(preview.duration_conflict?d.record.end_at:preview.new_end_at||d.record.end_at))+'</strong></div>'+
      '<div class="os-summary-row os-total"><span>'+(variable?'Mínimo atualizado':'Total atualizado')+'</span><strong>'+esc(priceLabel(preview.total_cents,variable?'from':'fixed'))+'</strong></div>';
    $('osExtraConflict').hidden=!preview.duration_conflict;
    $('osExtraConflictMessage').textContent=preview.conflict_message||'Não é possível ampliar o horário deste atendimento. Você pode registrar os serviços mantendo o horário já reservado.';
    const preserve=form.elements.preserve_reserved_time;preserve.disabled=!preview.duration_conflict;preserve.required=!!preview.duration_conflict;preserve.setAttribute('aria-describedby','osExtraConflictMessage');
    form.querySelector('[type=submit]').textContent='Adicionar serviços';
  }
  async function submitAppointmentExtras(form,d,values){
    if(state.busy||!appointmentCan(d.record,'add_services'))return;
    let payload=d.pendingExtras,signature=null,previewOnly=false;
    if(!payload){
      const ids=[...form.querySelectorAll('[name=extra_service_ids]:checked')].map(input=>input.value);
      if(!ids.length||ids.length>d.extraLimit)throw Error('Selecione de 1 a '+d.extraLimit+' serviços disponíveis.');
      const actual=Date.parse(d.record.start_at)<=Date.now()&&values.actual_duration_min?Number(values.actual_duration_min):null;
      if(actual!==null&&(!Number.isInteger(actual)||actual<1||actual>1440))throw Error('Informe uma duração entre 1 e 1440 minutos.');
      const intent={service_ids:ids,expected_updated_at:d.record.updated_at,actual_duration_min:actual};
      signature=JSON.stringify(intent);previewOnly=!d.extraPreview||d.extraPreviewSignature!==signature;
      const preserve=!previewOnly&&d.extraPreview.duration_conflict&&form.elements.preserve_reserved_time.checked;
      if(!previewOnly&&d.extraPreview.duration_conflict&&!preserve)throw Error('Confirme se deseja manter o horário reservado.');
      payload={...intent,preserve_reserved_time:preserve===true,idempotency_key:requestKey(form,{...intent,preserve_reserved_time:preserve===true})};
    }
    const c=context(),error=form.querySelector('.os-form-message');error.textContent='';markBusy(form,true);
    let saved=false,changed=false,showPreview=false;
    if(!previewOnly)d.pendingExtras=payload;
    try{
      const result=await request(apiPath('/appointments/'+encodeURIComponent(d.record.id)+'/extras'+(previewOnly?'/preview':'')),'POST',payload);
      if(!current(c)||state.dialog!==d)return;
      if(previewOnly){
        if(!result?.appointment||String(result.appointment.id)!==String(d.record.id)||!Number.isFinite(result.total_cents))throw Error('Não foi possível conferir os valores deste atendimento.');
        d.extraPreview=result;d.extraPreviewSignature=signature;showPreview=true;
      }else{
        if(!result?.id||String(result.id)!==String(d.record.id))throw Error('Não foi possível confirmar a atualização. Tente novamente para conferir a mesma solicitação.');
        d.pendingExtras=null;saved=true;
      }
    }catch(ex){
      if(!current(c)||state.dialog!==d)return;
      if(ex.status>=400&&ex.status<500&&![408,429].includes(ex.status))d.pendingExtras=null;
      if(ex.status===409&&ex.detail?.code==='extra_duration_conflict'&&d.extraPreview){
        d.extraPreview={...d.extraPreview,duration_conflict:true,conflict_message:ex.message};form.elements.preserve_reserved_time.checked=false;showPreview=true;
      }else if(ex.status===409){changed=true;}
      else error.textContent=(ex.message||'Não foi possível atualizar.')+(d.pendingExtras?' Os dados desta tentativa foram preservados. Tente novamente para verificar o resultado.':'');
    }finally{
      if(stillAccount(c)){markBusy(form,false);if(state.dialog===d){form.querySelector('fieldset').disabled=!!d.pendingExtras;form.querySelector('[type=submit]').textContent=d.pendingExtras?'Verificar atualização':d.extraPreview?'Adicionar serviços':'Conferir serviços';if(showPreview)renderExtrasPreview(d);}}
      else state.busy=false;
    }
    if(!current(c)||state.dialog!==d)return;
    if(saved||changed){await showAppointmentDetail(d.record.id,{notice:saved?(payload.preserve_reserved_time?'Serviços adicionados. Total atualizado e horário reservado mantido.':'Serviços adicionados ao atendimento. Total atualizado.'):'O atendimento mudou. Confira os dados atualizados antes de adicionar serviços.'});refreshAppointmentView(c);}
  }
  async function showAppointmentAction(action){
    const a=state.dialog?.record;if(!appointmentCan(a,action))return;
    if(action==='complete'){await showCompleteAppointment(a);return;}
    const titles={confirm:'Confirmar reserva',cancel:'Cancelar agendamento',no_show:'Registrar falta',reschedule:'Remarcar agendamento'},labels={confirm:'Confirmar agendamento',cancel:'Confirmar cancelamento',no_show:'Registrar falta',reschedule:'Salvar novo horário'};
    let content=appointmentBrief(a);
    if(action==='cancel')content+='<fieldset class="os-cancellation-options"><legend>Quem solicitou o cancelamento?</legend>'+[['customer','Cliente ou paciente'],['professional','Profissional'],['business','Empresa']].map(([value,label])=>'<label><input type="radio" name="requested_by" value="'+value+'" required><span>'+label+'</span></label>').join('')+'</fieldset>'+textField('Motivo (opcional)','reason','','maxlength="1000" rows="3" placeholder="Registre o motivo para a equipe"')+'<p class="os-help">O horário será liberado e o motivo ficará no histórico do Orion.</p>';
    if(action==='no_show')content+='<p>Confirme que o cliente ou paciente não compareceu a este atendimento. A falta ficará registrada no histórico.</p>';
    if(action==='confirm')content+='<p>Confirme os dados e reserve este horário para o atendimento.</p>';
    if(action==='reschedule')content+=field('Nova data','day','date',dateKey(new Date(a.start_at)),'required')+'<div class="os-field"><label for="osRescheduleSlot">Novo horário</label><select id="osRescheduleSlot" name="start_at" required disabled><option value="">Consultando horários...</option></select><p id="osRescheduleHelp" class="os-help" aria-live="polite"></p></div><p class="os-help">O profissional e os serviços serão mantidos. O horário atual só é liberado quando a remarcação for confirmada.</p>';
    const d=beginAppointmentSheet('appointment-action',titles[action],appointmentForm('appointment-action',content,labels[action],['cancel','no_show'].includes(action)),{record:a,appointmentId:a.id,action});if(!d)return;$('osDialogTitle')?.focus();if(action==='reschedule')await loadRescheduleAvailability(d);
  }
  async function loadRescheduleAvailability(d=state.dialog){
    if(d?.action!=='reschedule'||d.pendingAction)return;const form=$('osDialog')?.querySelector('form');if(!form)return;const day=form.elements.day.value,select=$('osRescheduleSlot'),help=$('osRescheduleHelp'),read=d.availabilityRead=(d.availabilityRead||0)+1,c=context();d.slots=[];select.disabled=true;select.replaceChildren(new Option('Consultando horários...',''));help.textContent='';form.querySelector('[type=submit]').disabled=true;if(!day){select.replaceChildren(new Option('Escolha uma data',''));return;}
    try{const params=new URLSearchParams({day,professional_id:d.record.professional_id,appointment_id:d.record.id});rows(d.record.items).forEach(item=>params.append('service_ids',item.service_id));const data=await request(apiPath('/availability?'+params));if(!current(c)||state.dialog!==d||read!==d.availabilityRead)return;if(!Array.isArray(data?.slots))throw Error('Não foi possível consultar os horários.');d.slots=data.slots.filter(value=>Date.parse(value)!==Date.parse(d.record.start_at));select.replaceChildren(new Option(d.slots.length?'Selecione o novo horário':'Sem outro horário disponível',''));d.slots.forEach(value=>select.add(new Option(timeLabel(value),value)));select.disabled=!d.slots.length;form.querySelector('[type=submit]').disabled=!d.slots.length;help.textContent=d.slots.length?'Horários de '+(data.timezone||zone())+'.':'Escolha outra data para encontrar um novo horário.';}
    catch(error){if(!current(c)||state.dialog!==d||read!==d.availabilityRead)return;select.replaceChildren(new Option('Consulta indisponível',''));help.innerHTML=esc(error.message)+' '+button('Tentar novamente','reschedule-reload','os-ghost os-small','refresh');}
  }
  async function submitAppointmentAction(form,d,values){
    const action=d.action||(d.type==='complete-appointment'?'complete':null),a=d.record;if(!appointmentCan(a,action)||state.busy)return;
    const fields={expected_updated_at:a.updated_at};if(['complete','no_show'].includes(action))fields.expected_status='confirmed';
    if(action==='cancel'){if(!['customer','professional','business'].includes(values.requested_by)&&!d.pendingAction)throw Error('Selecione quem solicitou o cancelamento.');fields.requested_by=values.requested_by;fields.reason=values.reason?.trim()||null;}
    if(action==='reschedule'){if(!d.pendingAction&&!d.slots?.includes(values.start_at))throw Error('Selecione um novo horário disponível.');fields.start_at=values.start_at;}
    if(action==='complete'){
      fields.coupon_id=values.coupon_id||null;
      if(a.price_mode==='from'||variableItems(a.items)){
        if(!values.final_total?.trim())throw Error('Informe o valor final combinado com o cliente.');
        fields.final_total_cents=cents(values.final_total);
        if(fields.final_total_cents<number(a.total_cents))
          throw Error('O valor final não pode ser inferior ao mínimo do agendamento.');
      }
    }
    const operation=d.pendingAction||{path:['complete','no_show'].includes(action)?mgmt('/appointments/'+encodeURIComponent(a.id)+(action==='complete'?'/complete':'/no-show')):apiPath('/appointments/'+encodeURIComponent(a.id)+'/'+action),payload:{...fields,idempotency_key:requestKey(form,fields)}};
    const c=context(),error=form.querySelector('.os-form-message'),submit=form.querySelector('[type=submit]'),original=submit.textContent;error.textContent='';markBusy(form,true);submit.textContent='Salvando...';d.pendingAction=operation;let success=false,conflict=false,pendingAcceptance=false;
    try{const result=await request(operation.path,'POST',operation.payload);if(!current(c)||state.dialog!==d)return;const expected={confirm:'confirmed',cancel:'cancelled',reschedule:'confirmed',complete:'completed',no_show:'no_show'}[action];if(result?.status!==expected)throw Error('A resposta não confirmou o resultado da ação. Verifique o agendamento antes de continuar.');pendingAcceptance=result.change_status==='pending_customer_acceptance';success=true;d.pendingAction=null;}
    catch(ex){if(!current(c)||state.dialog!==d)return;conflict=ex.status===409;if(ex.status>=400&&ex.status<500&&![408,429].includes(ex.status))d.pendingAction=null;if(!conflict){error.textContent=(ex.message||'Não foi possível confirmar o resultado.')+(d.pendingAction?' Os dados desta tentativa foram preservados. Tente novamente ou volte aos detalhes para verificar o resultado.':'');error.focus();}}
    finally{if(stillAccount(c)){markBusy(form,false);if(state.dialog===d){submit.textContent=d.pendingAction?'Tentar novamente':original;form.querySelector('fieldset').disabled=!!d.pendingAction;}}else state.busy=false;}
    if(!current(c)||state.dialog!==d)return;
    if(success||conflict){const message=conflict?'O agendamento mudou ou a ação não pôde ser aplicada. Os detalhes foram atualizados. Confira os dados antes de tentar outra ação.':pendingAcceptance?'Proposta de novo horário enviada para aceite. O horário atual foi preservado.':{confirm:'Agendamento confirmado.',cancel:'Cancelamento registrado.',reschedule:'Novo horário confirmado.',complete:'Atendimento finalizado. O recebimento é acompanhado separadamente no Financeiro.',no_show:'Falta registrada.'}[action];await showAppointmentDetail(a.id,{notice:message});refreshAppointmentView(c);}
  }
  async function showBlock(){
    const c=context();let pros=state.data.professionals;try{if(!pros){pros=rows(await request(apiPath('/professionals')));if(!current(c))return;state.data.professionals=pros;}}catch(ex){toast(ex.message,true);return;}
    const selectedDay=state.filters.agendaDay||dateKey(),repeatUntil=dayDate(selectedDay);repeatUntil.setUTCMonth(repeatUntil.getUTCMonth()+3);
    const content=selectField('Profissional','professional_id',[['','Selecionar'],...pros.filter(p=>p.active).map(p=>[p.id,p.name])],'','required')+selectField('Tipo de bloqueio','block_type',[['hours','Horário específico'],['days','Dia inteiro / Férias']],'hours')+'<div id="osBlockHours" class="os-form">'+field('Data','day','date',selectedDay,'required')+'<div class="os-form-grid">'+field('Início','start_time','time','12:00','required')+field('Fim','end_time','time','13:00','required')+'</div>'+checkField('Repetir este bloqueio','repeat',false)+'<div id="osBlockRepeat" class="os-form hidden">'+selectField('Frequência','frequency',[['daily','Todos os dias'],['weekly','Toda semana (mesmo dia)'],['weekdays','Dias específicos da semana']],'weekly')+'<div id="osBlockWeekdays" class="os-checkbox-chips hidden">'+['Seg','Ter','Qua','Qui','Sex','Sáb','Dom'].map((day,i)=>'<label class="os-check"><input type="checkbox" name="weekdays" value="'+i+'" '+(i===(dayDate(selectedDay).getUTCDay()+6)%7?'checked':'')+'><span>'+day+'</span></label>').join('')+'</div>'+field('Repetir até','until_date','date',repeatUntil.toISOString().slice(0,10))+'<p class="os-help">Ideal para almoço, folga fixa ou treinamento semanal. Depois você pode remover só um dia ou a série inteira.</p></div></div><div id="osBlockDays" class="os-form-grid hidden">'+field('De','from_day','date',selectedDay)+field('Até','to_day','date',selectedDay)+'</div>'+field('Motivo (opcional)','reason','text','','maxlength="200" placeholder="Ex.: Compromisso, folga ou férias"');
    showDialog('block','Bloquear agenda',dialogForm('block',content,'Bloquear horário'),{professionals:pros});
  }
  async function showFinance(kind='expense',record=null,fleetOrigin=null){
    const e=record||{},date=(e.received_at||e.occurred_at)?dateKey(new Date(e.received_at||e.occurred_at)):dateKey();
    if(['advance','commission_payment'].includes(e.entry_type)){void showStaffFinance(e.entry_type,e.professional_id,e);return;}
    const module=window.OrionFleetExpenses,c=context(),view=deliveryFleetView(c);
    let fleetConfig;
    if(module&&view.allowed()&&(!record||(kind==='expense'&&!e.appointment_id&&!e.customer_id&&!e.professional_id))){
      try{
        fleetConfig=await module.financeContext(view,record,fleetOrigin?.vehicle,fleetOrigin?.maintenance);
        fleetConfig.required=Boolean(fleetOrigin?.required||e.fleet_vehicle_id);
        if(fleetConfig.required&&!fleetConfig.initial&&fleetConfig.vehicles.length===1)fleetConfig.initial=fleetConfig.vehicles[0].id;
      }catch(error){
        if(fleetOrigin||e.fleet_vehicle_id){if(current(c))toast(error.message,true);return;}
      }
      if(!current(c))return;
      if(fleetOrigin?.required&&!record&&fleetConfig&&!fleetConfig.vehicles.length){
        module.promptForVehicle(view,fleetConfig.meta);
        return;
      }
    }
    const amount=moneyField('Valor (R$)','amount','text',e.amount_cents!=null?currencyInput(e.amount_cents):'','required data-field-min="1" inputmode="decimal" placeholder="0,00"');
    const day=field('Data','day','date',date,'required');
    const payment=selectField('Forma de pagamento','payment_method',Object.entries(paymentLabels),e.payment_method||'pix');
    const notes=textField('Observações','notes',e.notes||'','maxlength="5000"');
    const content=fleetConfig?.required?module.financeFields(fleetConfig,{
      amount,day,payment,notes,description:field('Descrição','description','text',e.description||'','maxlength="255" placeholder="Use o tipo de despesa ou informe uma descrição"'),
    }):(record?financeAppointmentSummary(e):'')+selectField('Tipo','kind',[['expense','Despesa'],['income','Receita']],e.kind||kind)+
      field('Categoria','category','text',e.category||'Geral','required maxlength="64" list="osFinanceCategories"')+
      '<datalist id="osFinanceCategories">'+['Geral','Serviços','Produtos','Aluguel','Materiais','Energia','Internet','Manutenção','Outros'].map(x=>'<option value="'+x+'">').join('')+'</datalist>'+
      '<div class="os-form-grid">'+amount+day+'</div>'+
      field('Descrição','description','text',financeEntryTitle(e),'required maxlength="255" placeholder="Descrição do lançamento"')+
      (fleetConfig?module.financeFields(fleetConfig):'')+
      '<details class="os-more-fields" '+(record?'open':'')+'><summary>'+icon('credit')+'<span class="os-disclosure-label">Pagamento e observações</span></summary><div class="os-disclosure-body"><div class="os-form" style="margin-top:16px">'+payment+selectField('Situação','status',[['paid','Pago'],['pending','Pendente'],['cancelled','Cancelado']],e.status||'paid')+notes+'</div></div></details>';
    const canCancel=record&&writable(Boolean(e.fleet_vehicle_id))&&e.status!=='cancelled';
    const heading=record?(writable()?'Editar lançamento':'Lançamento'):fleetOrigin?.maintenance?'Registrar manutenção':fleetOrigin?'Registrar despesa':'Novo lançamento';
    if(showDialog('finance',heading,dialogForm('finance',content,'Salvar',canCancel?button('Cancelar lançamento','delete-finance','os-ghost','trash'):''),{record,fleetConfig})&&fleetConfig){
      module.bindFinance($('osDialog').querySelector('form'),fleetConfig);
    }
  }
  async function showStaffFinance(entryType,professionalId='',record=null){
    const c=context();let professionals=state.data.professionals;
    try{if(!professionals){professionals=rows(await request(apiPath('/professionals')));if(!current(c))return;state.data.professionals=professionals;}}catch(ex){toast(ex.message,true);return;}
    const e=record||{},report=rows(state.data.commissions).find(p=>p.id===(professionalId||e.professional_id)),isAdvance=entryType==='advance',label=isAdvance?'Vale':'Pagamento de comissão';
    if(!professionals.length){showDialog('staff-finance-start',isAdvance?'Novo vale':'Registrar pagamento',empty('users','Cadastre um profissional primeiro','O lançamento precisa identificar quem recebeu o valor.',button('Fechar','close-dialog','os-outline')));return;}
    const content=selectField('Profissional','professional_id',[['','Selecionar'],...professionals.map(p=>[p.id,p.name])],e.professional_id||professionalId,'required')+'<div class="os-form-grid">'+moneyField('Valor (R$)','amount','text',e.amount_cents!=null?currencyInput(e.amount_cents):!isAdvance&&report?currencyInput(report.payable_cents):'','required data-field-min="1" inputmode="decimal" placeholder="0,00"')+field('Data','day','date',e.occurred_at?dateKey(new Date(e.occurred_at)):dateKey(),'required')+'</div>'+field('Descrição','description','text',e.description||label,'required maxlength="255"')+selectField('Forma de pagamento','payment_method',Object.entries(paymentLabels),e.payment_method||'pix')+textField('Observações (opcional)','notes',e.notes||'','maxlength="5000"')+'<p class="os-help">O valor será registrado no caixa como despesa e vinculado ao profissional.</p>';
    showDialog('staff-finance',record?'Editar '+label.toLocaleLowerCase('pt-BR'):isAdvance?'Novo vale':'Registrar pagamento',dialogForm('staff-finance',content,'Registrar',record?button('Cancelar lançamento','delete-finance','os-ghost','trash'):''),{record,entryType});
  }
  function showCampaign(record=null,audience='all_active'){if(record&&record.status&&record.status!=='draft'){showDialog('campaign-readonly','Registro da campanha','<div class="os-card-header"><h3>'+esc(record.name)+'</h3>'+badge(record.status)+'</div><div class="os-marketing-output">'+esc(record.message)+'</div><div class="os-form-actions">'+button('Fechar','close-dialog','os-outline')+'</div>');return;}const c=record||{};const content=field('Nome da campanha','name','text',c.name||'','required maxlength="120" placeholder="Ex.: Volte a se cuidar"')+selectField('Público','audience',[['all_active','Clientes ativos'],['inactive_customers','Clientes sem retorno'],['birthday_month','Aniversariantes do mês'],['new_customers','Novos clientes']],c.audience||audience)+textField('Mensagem','message',c.message||'','required maxlength="5000" placeholder="Escreva a mensagem que deseja revisar…"')+'<p class="os-help">A campanha será salva como rascunho. Nenhuma mensagem será enviada ao salvar.</p>'+field('Data planejada (opcional)','scheduled_day','date',c.scheduled_at?dateKey(new Date(c.scheduled_at)):'')+field('Horário planejado','scheduled_time','time',c.scheduled_at?timeLabel(c.scheduled_at):'09:00');
    showDialog('campaign',record?'Revisar campanha':'Criar campanha',dialogForm('campaign',content,'Salvar rascunho',record&&writable()?button('Excluir rascunho','delete-campaign','os-ghost','trash'):'') ,{record});}
  function showLoyalty(record=null){const r=record||{};const content=field('Nome do programa','name','text',r.name||'','required maxlength="120" placeholder="Ex.: Cliente especial"')+selectField('Como acumular pontos','earning_mode',[['visit','Por visita'],['spend','Por valor gasto']],r.earning_mode||'visit')+'<div class="os-form-grid">'+field('Pontos por visita','points_per_visit','number',r.points_per_visit??1,'min="1" max="10000" required')+moneyField('Valor para acumular (R$)','spend_step','text',currencyInput(r.spend_step_cents||10000),'inputmode="decimal" data-field-min="1" required')+field('Pontos por valor gasto','points_per_step','number',r.points_per_step??1,'min="1" max="10000" required')+field('Pontos para resgatar','reward_points','number',r.reward_points??10,'min="1" max="1000000" required')+'</div>'+field('Recompensa','reward_description','text',r.reward_description||'','required maxlength="500" placeholder="Ex.: Um atendimento cortesia"')+checkField('Programa ativo','active',r.active!==false);
    showDialog('loyalty',record?'Editar fidelidade':'Nova regra de fidelidade',dialogForm('loyalty',content,'Salvar regra',record&&writable()?button('Desativar','delete-loyalty','os-ghost','trash'):'') ,{record});}
  async function showLoyaltyPoints(){const c=context();showDialog('loyalty-points','Lançar pontos',loading('Carregando clientes…'));try{const d=await request(mgmt('/customers?status=active&limit=200'));if(!stillAccount(c)||state.dialog?.type!=='loyalty-points')return;const list=rows(d);if(!list.length){$('osDialog').innerHTML='<h2 id="osDialogTitle">Lançar pontos</h2>'+empty('users','Cadastre um cliente primeiro','Os pontos precisam estar vinculados a um cadastro de cliente.',button('Fechar','close-dialog','os-outline'));return;}const rules=rows(state.data.loyalty?.rules);$('osDialog').innerHTML='<button type="button" class="os-icon-button os-close" data-os-action="close-dialog" aria-label="Fechar">'+icon('close')+'</button><h2 id="osDialogTitle">Lançar pontos</h2>'+dialogForm('loyalty-points',selectField('Cliente','customer_id',list.map(c=>[c.id,c.name]),'','required')+selectField('Operação','operation',[['credit','Conceder pontos'],['redeem','Resgatar pontos']],'credit')+field('Quantidade de pontos','points','number',1,'required min="1" max="1000000"')+selectField('Programa (opcional)','rule_id',[['','Sem programa'],...rules.filter(r=>r.active).map(r=>[r.id,r.name])])+field('Motivo','reason','text','','required maxlength="300" placeholder="Ex.: Visita concluída ou resgate de recompensa"'),'Registrar pontos');}catch(ex){if(stillAccount(c))dialogError(ex);}}
  async function showGoal(record=null){
    if(record?.can_edit===false)return;
    const c=context();let pros=state.data.professionals;
    try{if(!pros){pros=rows(await request(apiPath('/professionals')));if(!current(c))return;state.data.professionals=pros;}}catch(ex){toast(ex.message,true);return;}
    const g=record||{},monthly=!record||g.recurrence==='monthly',company=g.scope==='company'||g.professional_id===null||!record&&!pros.some(p=>p.active!==false),metric=g.metric||'appointments';
    const content=selectField('Meta de','scope',[['professional','Profissional'],['company','Empresa inteira']],company?'company':'professional')+
      '<div data-os-goal-professional'+(company?' hidden':'')+'>'+selectField('Profissional','professional_id',[['','Selecionar'],...pros.filter(p=>p.active!==false||p.id===g.professional_id).map(p=>[p.id,p.name])],g.professional_id||'',company?'disabled':'required')+'</div>'+
      selectField('Tipo de meta','metric',[['appointments','Atendimentos'],['revenue_cents','Faturamento (R$)']],metric)+field('Objetivo'+(monthly?' mensal':'')+(metric==='revenue_cents'?' (R$)':''),'target','text',metric==='revenue_cents'?currencyInput(g.target_value):g.target_value||'','required '+numericAttributes(metric,{min:1,max:1000000000,scale:metric==='revenue_cents'?2:0})+' placeholder="Informe a meta"')+
      (monthly?'<div class="os-goal-monthly-info"><strong>'+icon('refresh')+'Renovação mensal automática</strong><p>Começa no mês atual. No dia 1º, o progresso volta a zero e o mesmo objetivo passa a valer para o novo mês.</p><p>Alterações valem para o mês atual e os próximos. Os meses anteriores ficam preservados.</p></div>':'<div class="os-form-grid">'+field('Início','start_date','date',g.start_date||state.filters.periodStart,'required')+field('Fim','end_date','date',g.end_date||state.filters.periodEnd,'required')+'</div><p class="os-help">Esta meta usa o período definido acima.</p>')+
      checkField('Meta ativa','active',g.active!==false,monthly?'Desative para pausar a renovação mensal.':'');
    showDialog('goal',record?'Editar meta':'Nova meta',dialogForm('goal',content,'Salvar meta',record&&writable()?button('Excluir meta','delete-goal','os-ghost','trash'):''),{record,monthly});
  }
  function confirmMutation(titleText,description,operation,success){showDialog('confirm',titleText,'<p style="margin:0 0 20px;line-height:23px">'+esc(description)+'</p><form class="os-form" data-os-form="confirm"><div class="os-form-message" role="alert"></div><div class="os-form-actions">'+button('Voltar','close-dialog','os-outline')+'<button type="submit" class="os-button">Confirmar</button></div></form>',{operation,success});}
  async function runInline(operation,success){if(state.busy||!writable())return;const c=context();state.busy=true;try{await operation(c);if(stillAccount(c))toast(success);}catch(ex){if(stillAccount(c))toast(ex.message||'Não foi possível salvar.',true);}finally{if(stillAccount(c)){state.busy=false;if(current(c))await open(state.route,{keepScroll:true});}}}
  function deleteService(record){if(!record||!writable())return;const path=apiPath('/services/'+encodeURIComponent(record.id));confirmMutation('Excluir serviço','O serviço '+record.name+' deixará de aparecer no catálogo. Agendamentos antigos continuarão no histórico.',()=>request(path,'DELETE'),'Serviço excluído.');}
  function sortedServices(){return [...(state.data.services||[])].filter(s=>!s.catalog_kind||s.catalog_kind==='base').sort((a,b)=>number(a.sort_order)-number(b.sort_order)||a.name.localeCompare(b.name,'pt-BR'));}
  async function saveServiceOrder(list){
    await runInline(async c=>{
      try{
        for(let i=0;i<list.length;i++){
          if(!stillAccount(c))return;
          if(number(list[i].sort_order)!==i)await request(apiPath('/services/'+encodeURIComponent(list[i].id)),'PUT',{...serviceRecordPayload(list[i]),sort_order:i});
        }
      }catch(ex){throw Error('Não foi possível salvar toda a ordenação. A lista será atualizada para mostrar a ordem registrada. '+ex.message);}
    },'Ordem dos serviços atualizada.');
  }
  async function moveService(id,direction){
    if(!writable()||state.busy||![-1,1].includes(direction))return;
    const list=sortedServices(),index=list.findIndex(s=>s.id===id),target=index+direction;
    if(index<0||target<0||target>=list.length)return;
    const item=list.splice(index,1)[0];list.splice(target,0,item);await saveServiceOrder(list);
  }
  async function moveServiceTo(id,targetId,after=false){
    if(!writable()||state.busy||id===targetId)return;
    const before=sortedServices(),list=[...before],from=list.findIndex(s=>s.id===id);
    if(from<0||!list.some(s=>s.id===targetId))return;
    const item=list.splice(from,1)[0],to=list.findIndex(s=>s.id===targetId);
    list.splice(to+(after?1:0),0,item);
    if(before.every((s,i)=>s.id===list[i].id))return;
    await saveServiceOrder(list);
  }
  let serviceDrag=null;
  function clearServiceDrag(){
    if(!serviceDrag)return;
    serviceDrag.handle?.classList.remove('os-service-grip-active');
    document.querySelectorAll('.os-service-drop-target').forEach(card=>card.classList.remove('os-service-drop-target'));
    const d=serviceDrag;serviceDrag=null;
    try{if(d.pointerId!=null)d.handle?.releasePointerCapture?.(d.pointerId);}catch{}
  }
  function handleServicePointerDown(event){
    const handle=event.target.closest?.('[data-os-service-drag]');
    if(!handle||!state.mounted||state.route!=='servicos'||state.busy||!writable()||handle.disabled||event.button>0)return;
    clearServiceDrag();
    serviceDrag={handle,id:handle.dataset.osServiceDrag,pointerId:event.pointerId??0,startX:event.clientX,startY:event.clientY,moving:false,targetId:null,after:false};
    try{if(event.pointerId!=null)handle.setPointerCapture?.(event.pointerId);}catch{}
  }
  function handleServicePointerMove(event){
    const drag=serviceDrag;
    if(!drag||(event.pointerId??0)!==drag.pointerId)return;
    if(!drag.moving&&Math.hypot(event.clientX-drag.startX,event.clientY-drag.startY)<8)return;
    drag.moving=true;drag.handle.classList.add('os-service-grip-active');
    event.preventDefault();
    const target=document.elementFromPoint?.(event.clientX,event.clientY)?.closest?.('[data-os-service-card]');
    document.querySelectorAll('.os-service-drop-target').forEach(card=>card.classList.remove('os-service-drop-target'));
    drag.targetId=target?.dataset.osServiceCard!==drag.id?target?.dataset.osServiceCard:null;
    if(drag.targetId){target.classList.add('os-service-drop-target');const rect=target.getBoundingClientRect();drag.after=event.clientY>=rect.top+rect.height/2;}
  }
  function handleServicePointerUp(event){
    const drag=serviceDrag;if(!drag||(event.pointerId??0)!==drag.pointerId)return;
    const target=drag.moving?drag.targetId:null,after=drag.after,id=drag.id;
    clearServiceDrag();
    if(target)void moveServiceTo(id,target,after);
  }
  function deleteResource(kind,record){if(!record||!writable())return;const specs={customer:['Excluir cliente','O cadastro de '+customerDisplayName(record)+' será removido do diretório. O histórico de atendimentos será preservado.','/customers/','Cliente excluído.'],finance:['Cancelar lançamento','Este lançamento será cancelado, mantendo o histórico financeiro.','/finance/','Lançamento cancelado.'],campaign:['Excluir rascunho','O rascunho '+record.name+' será arquivado.','/marketing/','Rascunho excluído.'],loyalty:['Desativar programa','O programa '+record.name+' será desativado. Os pontos já registrados serão preservados.','/loyalty/rules/','Programa desativado.'],goal:['Desativar meta','A meta selecionada deixará de ficar ativa.','/goals/','Meta desativada.']};const spec=specs[kind];if(!spec)return;const path=mgmt(spec[2]+encodeURIComponent(record.id));confirmMutation(spec[0],spec[1],()=>request(path,'DELETE',{expected_version:record.version}),spec[3]);}
  async function submitForm(event){
    const form=event.target.closest('form');if(!form)return;
    if(form.id==='osDentalSalesSearch'){event.preventDefault();await applyDentalSalesSearch(form);return;}
    if(form.id==='osDentalSalesPeriod'){event.preventDefault();await applyDentalSalesPeriod(form);return;}
    if(form.id==='osAgendaFilters'){event.preventDefault();await applyAgendaFilters();return;}
    if(form.id==='osSiteRequestFilters'){event.preventDefault();await applySiteRequestFilters(form);return;}
    if(form.id==='osPeriodForm'){event.preventDefault();const f=getValues(form);if(f.start_date>f.end_date){toast('A data final deve ser igual ou posterior à inicial.',true);return;}const days=(dayDate(f.end_date)-dayDate(f.start_date))/86400000;if(!Number.isFinite(days)||days>=366||Number(f.start_date.slice(0,4))<1900||Number(f.end_date.slice(0,4))>2100){toast('Selecione um período de até 366 dias, entre 1900 e 2100.',true);return;}state.filters.periodStart=f.start_date;state.filters.periodEnd=f.end_date;if(state.route==='financeiro'){state.filters.financeOffset=0;state.filters.financeChartGroup='';state.filters.financeChartIndex=null;state.filters.financeRangeChoice={type:'custom',start:f.start_date,end:f.end_date};}state.filters.performancePeriod='custom';state.filters.performancePoint='';closeDialog();await open(state.route,{keepScroll:true});return;}
    const kind=form.dataset.osForm;if(!kind)return;event.preventDefault();if(!permitted(state.dialog?.requiredFeature||dialogFeature(kind))){dialogError(Error('Seu plano não inclui este recurso.'));return;}if(kind==='site'){if(!siteCanEdit())return;finalizeSiteSlug(form.elements.slug);if(form.dataset.cepPending==='true'){form.querySelector('.os-form-message').textContent='Aguarde a consulta do CEP terminar antes de salvar.';return;}}if(state.imageUploading){const message=form.querySelector('.os-form-message');if(message)message.textContent='Aguarde o envio da imagem antes de salvar.';return;}if(!form.reportValidity())return;if(state.busy||!writable())return;
    const d=state.dialog,f=getValues(form);if(!['site','business-preferences','receipt-settings','automations','loyalty-inline','loyalty-ideas','ai-campaign','ai-consultant'].includes(kind)&&(!d||d.epoch!==state.epoch||d.tenantId!==state.tenantId))return;
    try{
      if(kind==='delivery-editor'){
        if(!deliveryPreview()||(!deliveryRoutes.includes(state.route)&&!(state.route==='clientes'&&d.deliveryCRM))||d.type!==kind)return;
        await saveForm(form,()=>d.deliverySubmit(form,f,payload=>requestKey(form,payload)),d.deliveryMessage);
        return;
      }
      if(kind==='appointment-extras'){await submitAppointmentExtras(form,d,f);return;}
      if(kind==='appointment-action'||kind==='complete-appointment'){await submitAppointmentAction(form,d,f);return;}
      if(kind==='google-action'||kind==='google-calendar'){await submitGoogleAction(form,d,f);return;}
      if(kind==='google-email'){await submitGoogleEmail(form,d,f);return;}
      if(kind==='automations'){const data=state.data.automations,previous=data.configuration||{},rules=automationRules().map(rule=>{const template=form.elements['rule_template_'+rule.event],enabled=form.elements['rule_enabled_'+rule.event];return {...rule,template:template?template.value:rule.template,...(template&&template.value!==rule.template?{template_source:'custom'}:{}),requested_enabled:enabled?enabled.checked:rule.requested_enabled};}),configuration={rules,...(previous.delivery_policy?{delivery_policy:previous.delivery_policy}:{}),...(permitted('relationships.manage')?{recovery_days:f.recovery_days?Number(f.recovery_days):previous.recovery_days||60}:{}),...(permitted('reception.automation')?{vacancy_requested:form.elements.vacancy_requested?form.elements.vacancy_requested.checked:previous.vacancy_requested===true}:{})};await saveForm(form,()=>request(mgmt('/marketing/automations'),'PUT',{expected_version:number(form.dataset.version),configuration}),'Rascunhos das automações salvos.');return;}
      if(kind==='receipt-settings'){await saveForm(form,()=>request(mgmt('/finance/receipts/settings'),'PUT',{mode:f.receipt_mode,expected_version:number(form.dataset.version)}),'Configuração de recebimentos salva.');return;}
      if(kind==='service-receipt'){const record=d.record,action=f.receipt_action,payload={action,expected_version:record.version,...(action==='confirm'?{payment_method:f.receipt_method,received_at:localISO(f.receipt_day,f.receipt_time)}:{})};let saved;await saveForm(form,async()=>{const result=await request(mgmt('/finance/'+encodeURIComponent(record.id)+'/receipt'),'POST',{...payload,idempotency_key:requestKey(form,payload)});if(result.id!==record.id||(action==='confirm'?result.status!=='paid':result.status!=='pending'))throw Error('O resultado do recebimento não foi confirmado.');saved=result;return result;},action==='confirm'?'Recebimento registrado.':action==='reopen'?'Recebimento voltou a pendente.':action==='hold'?'Recebimento mantido pendente.':'Regra automática retomada.');if(saved&&d.returnAppointment&&state.route==='agenda'&&d.epoch===state.epoch&&d.tenantId===state.tenantId)await showAppointmentDetail(d.returnAppointment);return;}
      if(kind==='dental-sales-opportunity'){
        if(d.type!==kind||state.route!=='vendas-odonto'||!dentalSettingsAllowed())return;
        const title=f.title.trim(),description=f.description.trim();
        if(!title||[...title].length>40||[...description].length>300)throw Error('Confira o título e a descrição da oportunidade.');
        const details={title,description,patient_id:d.patient?.id||null};
        const payload={...details,id:requestKey(form,details)};
        await saveForm(form,()=>request(apiPath('/dental/sales/opportunities'),'POST',payload),'Oportunidade cadastrada.');
        return;
      }
      if(kind==='dental-sales-stage'){
        if(!dentalSettingsAllowed()||d.type!==kind||state.filters.settingsTab!=='dental-sales-stages')return;
        const name=f.name.trim().replace(/\s+/g,' ');
        if(!name||[...name].length>16)throw Error('Informe um nome de até 16 caracteres.');
        const payload={id:requestKey(form,{name}),name};
        await saveForm(form,()=>request(apiPath('/dental/sales/stages'),'POST',payload),'Etapa cadastrada.');
        return;
      }
      if(kind==='dental-intake'){
        if(!dentalSettingsAllowed()||d.type!==kind||state.filters.settingsTab!=='dental-intake')return;
        const questions=[...form.querySelectorAll('[data-os-intake-question]')].map(box=>({
          prompt:box.querySelector('[name=prompt]').value.trim(),active:box.querySelector('[name=question_active]').checked
        }));
        if(!questions.some(question=>question.active))throw Error('Mantenha pelo menos uma pergunta ativa.');
        if(new Set(questions.map(question=>question.prompt.toLocaleLowerCase('pt-BR'))).size!==questions.length)
          throw Error('Use perguntas distintas.');
        const template=d.record,payload={name:f.name.trim(),questions};
        await saveForm(form,()=>template?request(apiPath('/dental/intake-templates/'+encodeURIComponent(template.id)),
          'PATCH',{...payload,expected_version:template.version}):request(apiPath('/dental/intake-templates'),'POST',payload),
          'Modelo de anamnese salvo.');
        return;
      }
      if(kind==='dental-chair-availability'){
        if(!dentalSettingsAllowed()||d.type!==kind||state.filters.settingsTab!=='dental-chairs')return;
        const chair=d.record,active=!chair.active;
        await saveForm(form,()=>request(apiPath('/dental/chair-settings/'+encodeURIComponent(chair.id)+'/availability'),
          'PATCH',{active}),active?'Cadeira reativada.':'Cadeira inativada.');
        return;
      }
      if(kind==='dental-chair'){
        if(!dentalSettingsAllowed()||d.type!=='dental-chair'||state.filters.settingsTab!=='dental-chairs')return;
        const name=f.name?.trim(),chair=d.record;
        if(!name||name.length<2||name.length>80)throw Error('Informe um nome entre 2 e 80 caracteres.');
        await saveForm(form,()=>chair?
          request(apiPath('/dental/chair-settings/'+encodeURIComponent(chair.id)),'PATCH',{name,expected_name:chair.name}):
          request(apiPath('/dental/chair-settings'),'POST',{name}),
        chair?'Nome da cadeira atualizado.':'Cadeira cadastrada.');
        return;
      }
      if(kind==='business-preferences'){if(!state.data.preferences?.can_save)return;const business={approved_link_hosts:state.data.preferences?.business?.approved_link_hosts||[],contact_phone:phone(f.contact_phone)||null,...(permitted('goals.manage')?{monthly_goal_cents:cents(f.monthly_goal)}:{}),tax_document_kind:f.tax_document_kind,tax_document:f.tax_document_kind==='none'?null:sharedFields().documentValue(f.tax_document,f.tax_document_kind,{original:state.data.preferences?.business?.tax_document,originalKind:state.data.preferences?.business?.tax_document_kind}),trade_name:f.trade_name?.trim()||'',legal_name:f.legal_name?.trim()||'',google_review_url:f.google_review_url?.trim()||null,google_review_message:f.google_review_message?.trim()||'',...(permitted('notifications.basic')?{auto_review_requested:form.elements.auto_review_requested?.checked===true}:{}),...(permitted('finance.advanced')?{weekly_summary_requested:form.elements.weekly_summary_requested?.checked===true}:{})};await saveForm(form,()=>request(mgmt('/preferences'),'PUT',{expected_version:number(form.dataset.version),business}),'Configurações salvas.');return;}
      if(kind==='ai-campaign'){const brief=f.brief.trim(),tone=f.tone||'balanced';state.data.aiCampaignBrief=brief;state.data.aiCampaignTone=tone;const key=requestKey(form,{brief,tone});await generateAI(form,'/ai/generate-campaign',{brief,tone,idempotency_key:key},result=>{state.data.aiCampaignResult=result;const existing=rows(state.data.aiHistory).filter(item=>item.id!==result.id);state.data.aiHistory={items:[{...result,created_at:new Date().toISOString()},...existing]};renderMarketing(state.data.marketing);});return;}
      if(kind==='ai-consultant'){const question=f.question.trim(),messages=state.data.consultorMessages||[],history=messages.slice(-6).map(({role,content})=>({role,content:String(content).slice(0,3000)})),key=requestKey(form,{question,history});await generateAI(form,'/ai/consultant',{question,history,idempotency_key:key},result=>{state.data.consultorMessages=[...messages,{role:'user',content:question},{role:'assistant',content:result.output?.answer||'',actions:result.output?.actions||[],sources:result.sources}];renderConsultor();});return;}
      if(kind==='loyalty-ideas'){state.data.loyaltyGoal=f.goal?.trim()||'';const key=requestKey(form,{goal:state.data.loyaltyGoal});await generateAI(form,'/ai/loyalty-ideas',{goal:state.data.loyaltyGoal,idempotency_key:key},result=>{state.data.loyaltyIdeasResult=result;renderLoyalty(state.data.loyalty);});return;}
      if(kind==='invitation'){if(!state.data.team?.can_manage)return;const c=context();markBusy(form,true);try{const result=await request(mgmt('/team/invitations'),'POST',{email:f.email?.trim()||null,role:f.role,idempotency_key:d.key});if(!stillAccount(c))return;try{state.data.team=await request(mgmt('/team'));}catch(ex){toast('O convite foi criado, mas a lista não pôde ser atualizada.',true);}if(!stillAccount(c))return;markBusy(form,false);renderProfessionals();showInvitationResult(result);}catch(ex){if(stillAccount(c))dialogError(ex);}finally{if(stillAccount(c))markBusy(form,false);}return;}
      if(kind==='team-member'){if(!state.data.team?.can_manage)return;const r=d.record;await saveForm(form,()=>request(mgmt('/team/members/'+encodeURIComponent(r.account_id)),'PATCH',{role:f.role,active:form.elements.active.checked,expected_updated_at:r.updated_at}),'Acesso atualizado.');}
      if(kind==='customer'){
        const c=d.record,payload={name:f.name.trim(),phone:customerPhoneValue(f.phone)||null,email:f.email?.trim()||null,...(!c?.birth_date&&c?.birth_day&&c?.birth_month&&!f.birth_date&&form.elements.birth_date.dataset.edited!=='true'?{}:{birth_date:f.birth_date||null}),instagram:f.instagram?.trim()||null,neighborhood:f.neighborhood?.trim()||null,city:f.city?.trim()||null,notes:f.notes?.trim()||null,active:c?form.elements.active.checked:true};
        if(payload.phone&&!/^(?:\+55[1-9][0-9]{9,10}|\+5959[0-9]{8})$/.test(payload.phone))throw Error('Informe telefone brasileiro com DDD ou celular paraguaio +595.');
        await saveForm(form,()=>request(mgmt('/customers'+(c?'/'+encodeURIComponent(c.id):'')),c?'PATCH':'POST',{...payload,...(c?{expected_version:c.version}:{idempotency_key:d.key})}),result=>c?'Cliente atualizado.':result?.reused_existing===true?'Cliente já cadastrado. Mantivemos as informações existentes.':'Cliente cadastrado.');
      }
      if(kind==='service'){const s=d.record,payload=servicePayload(form,s),explicit=new FormData(form).getAll('professional_ids'),selected=d.dental||explicit.length?explicit:(state.data.professionals||[]).map(pro=>pro.id),addonIds=new FormData(form).getAll('addon_ids'),addonItems=addonIds.map(id=>({addon_service_id:id,add_duration:form.elements['addon_duration_'+id].checked}));if(addonIds.length>5)throw Error('Escolha no máximo 5 adicionais.');await saveForm(form,async c=>{const id=s?.id||d.savedId,result=await request(apiPath('/services'+(id?'/'+encodeURIComponent(id):'')),id?'PUT':'POST',payload);if(!stillAccount(c))return;d.savedId=result?.id||id;if(!d.savedId)throw Error('O servidor não retornou a identificação do serviço.');try{const links=rows(await request(apiPath('/professional_services'))).filter(l=>l.service_id===d.savedId);for(const professionalId of selected.filter(id=>!links.some(l=>l.professional_id===id))){if(!stillAccount(c))return;await request(apiPath('/professional_services'),'POST',{professional_id:professionalId,service_id:d.savedId});}for(const link of links.filter(l=>!selected.includes(l.professional_id))){if(!stillAccount(c))return;await request(apiPath('/professional_services/'+encodeURIComponent(link.id)),'DELETE');}}catch(ex){throw Error('O serviço foi salvo, mas nem todos os profissionais foram vinculados. Revise os vínculos e tente salvar novamente. '+ex.message);}try{const result=await request(mgmt('/services/'+encodeURIComponent(d.savedId)+'/addons'),'PUT',{expected_version:d.addonVersion,items:addonItems});d.addonVersion=result.version;}catch(ex){throw Error('O serviço foi salvo, mas os adicionais não foram atualizados. '+ex.message);}},s?'Serviço atualizado.':'Serviço cadastrado.');}
      if(kind==='package'){const r=d.record,ids=new FormData(form).getAll('service_ids');if(ids.length<2||ids.length>6)throw Error('Selecione de 2 a 6 serviços para o combo.');const custom=form.elements.custom_duration.checked,raw=String(form.elements.duration_override_min.value||'').trim();if(custom&&!/^\d{1,4}$/.test(raw))throw Error('Informe uma duração personalizada em minutos inteiros.');const minutes=custom?Number(raw):null;if(custom&&(minutes<1||minutes>1440))throw Error('A duração deve estar entre 1 e 1.440 minutos.');const payload={name:f.name.trim(),description:f.description?.trim()||null,service_ids:ids,duration_override_min:minutes,price_cents:cents(f.price,{max:100000000}),active:form.elements.active.checked,featured:form.elements.featured.checked,sort_order:number(r?.sort_order),color:r?.color||'#8b5cf6',image_url:f.image_url?.trim()||null};await saveForm(form,()=>request(mgmt('/service-packages'+(r?'/'+encodeURIComponent(r.id):'')),r?'PATCH':'POST',{...payload,...(r?{expected_version:r.version}:{idempotency_key:d.key})}),r?'Combo atualizado.':'Combo criado.');}
      if(kind==='professional'){
        const p=d.record,fields=new FormData(form),selected=fields.getAll('service_ids'),
          advanced=permitted('commissions.advanced'),mode=advanced?form.elements.commission_mode.value:null,
          baseRate=advanced?sharedFields().parseDecimal(form.elements.commission_percent.value,{required:true,min:0,max:100,scale:2}):null;
        const specialties=fields.getAll('dental_specialties');
        const customSpecialty=f.other_specialty?.trim();
        if(customSpecialty&&!specialties.some(name=>name.toLocaleLowerCase('pt-BR')===customSpecialty.toLocaleLowerCase('pt-BR')))
          specialties.push(customSpecialty);
        if(d.dental&&specialties.length>12)throw Error('Selecione até 12 especialidades.');
        if(d.dental&&Boolean(f.cro_number)!==Boolean(f.cro_state))throw Error('Informe o número e a UF do CRO juntos.');
        let professionalPhone;
        try{professionalPhone=professionalPhoneValue(f.phone_e164);}
        catch(error){form.elements.phone_e164.setAttribute('aria-invalid','true');form.elements.phone_e164.focus();throw error;}
        if(advanced&&(!Number.isFinite(baseRate)||baseRate<0||baseRate>100||Math.abs(Math.round(baseRate*100)-baseRate*100)>1e-7))
          throw Error('Informe um percentual padrão válido de 0 a 100, com até duas casas decimais.');
        const payload={
          name:f.name.trim(),active:form.elements.active.checked,
          specialty:(d.dental?specialties[0]:f.specialty?.trim())||null,phone_e164:professionalPhone,
          color:d.dental?(p?.color||'#2f7af4'):(f.color||'#31ad52'),
          image_url:(d.dental?p?.image_url:f.image_url?.trim())||null,
          ...(advanced?{commission_mode:mode,commission_percent:baseRate}:{}),
          accepts_appointments:form.elements.accepts_appointments.checked,
          service_ids:selected,commission_rules:[]
        };
        if(mode==='per_service'){
          payload.commission_rules=selected.map(serviceId=>{
            const kind=form.elements['commission_kind_'+serviceId].value,
              value=String(form.elements['commission_value_'+serviceId].value).trim();
            if(kind==='fixed'){
              const fixed=cents(value,{max:100000000});
              if(fixed>100000000)throw Error('A comissão fixa excede o valor máximo por serviço.');
              return {service_id:serviceId,commission_kind:'fixed',commission_fixed_cents:fixed};
            }
            const percent=sharedFields().parseDecimal(value,{required:true,min:0,max:100,scale:2});
            return {service_id:serviceId,commission_kind:'percent',commission_percent:percent};
          });
        }else{
          payload.commission_rules=(d.commissionRules||[]).filter(rule=>selected.includes(rule.service_id)).map(rule=>
            rule.commission_kind==='fixed'
              ?{service_id:rule.service_id,commission_kind:'fixed',commission_fixed_cents:number(rule.commission_fixed_cents)}
              :{service_id:rule.service_id,commission_kind:'percent',commission_percent:number(rule.commission_percent)});
        }
        if(!advanced)delete payload.commission_rules;
        if(payload.active&&(!p||p.active===false)&&atProfessionalLimit())throw Error('Você atingiu o limite de profissionais do seu plano.');
        if(p?.id)payload.expected_version=number(p.commission_config_version)||1;
        else payload.idempotency_key=d.key;
        let invitationResult=null;
        const inviteEmail=(f.access_email||'').trim();
        const sendInvitation=form.elements.send_invitation?.checked===true;
        if(sendInvitation&&!inviteEmail)throw Error('Informe o e-mail para enviar o convite.');
        await saveForm(form,async c=>{
          const id=p?.id||d.savedId;
          const result=d.dental?await dentalReceptionRequest('/professionals'+(id?'/'+encodeURIComponent(id):''),id?'PUT':'POST',{
            professional:payload,profile:{specialties,cro_number:f.cro_number?.trim()||null,cro_state:f.cro_state||null,
              default_room_id:f.default_room_id||null}
          }):await request(mgmt('/professionals/'+(id?encodeURIComponent(id)+'/':'')+'configure'),id?'PUT':'POST',payload);
          if(!stillAccount(c))return;
          d.savedId=result?.id||id;
          if(!d.savedId)throw Error('Não foi possível confirmar o cadastro do profissional.');
          if(state.route==='funcionarios')state.filters.staffStatus=payload.active?'active':'inactive';
          state.data.commissionRules=null;
          state.data.professionalServices=null;
          if(stillAccount(c)){
            try{
              if(sendInvitation){
                invitationResult=await request(mgmt('/team/professionals/'+encodeURIComponent(d.savedId)+'/invite'),'POST',
                   {email:inviteEmail,idempotency_key:d.inviteKey||(d.inviteKey=crypto.randomUUID())});
              }else if(form.elements.access_email&&!form.elements.access_email.disabled&&(inviteEmail||null)!==(access?.email||null)){
                await request(mgmt('/team/professionals/'+encodeURIComponent(d.savedId)+'/email'),'PUT',
                   {email:inviteEmail||null});
              }
            }catch(error){throw Error('Profissional salvo, mas o acesso não foi atualizado: '+error.message);}
          }
        },p?'Profissional atualizado.':'Profissional cadastrado.');
        if(invitationResult&&state.mounted)showInvitationResult(invitationResult);
      }
      if(kind==='hours-start-policy'){await submitHoursStartPolicy(form,d);return;}
      if(['hours','hours-edit','pause','pause-edit'].includes(kind)){await submitHoursEditor(form,kind,f,d);return;}
      if(kind==='fixed-client'){
        const payload=fixedDraft(d,f),signature=JSON.stringify(payload);
        if(!d.preview||d.previewKey!==signature){
          const c=context();markBusy(form,true);
          try{
            const endpoint=d.editSeriesId?'/appointments/series/'+encodeURIComponent(d.editSeriesId)+'/preview':'/appointments/series/preview';
            const preview=await request(apiPath(endpoint),'POST',payload);
            if(stillAccount(c)&&state.dialog===d){d.preview=preview;d.previewKey=signature;renderFixedPreview(d,preview);}
          }catch(error){if(stillAccount(c)&&state.dialog===d)dialogError(error);}
          finally{if(stillAccount(c)&&state.dialog===d)markBusy(form,false);}
          return;
        }
        if(d.preview.conflict_count)throw Error('Existem conflitos nas datas. Ajuste os horários e verifique novamente.');
        await saveForm(form,async c=>{
          const endpoint=d.editSeriesId?'/appointments/series/'+encodeURIComponent(d.editSeriesId)+'/replace':'/appointments/series';
          const result=await request(apiPath(endpoint),'POST',{...payload,idempotency_key:requestKey(form,payload)});
          if(current(c)&&!d.editSeriesId){
            state.filters.agendaMode='list';
            state.filters.agendaDay=payload.first_date;
            state.filters.agendaOffset=0;
          }
          return result;
        },d.editSeriesId?'Cliente fixo atualizado. Os novos horários estão na Agenda.':'Cliente fixo cadastrado. Todas as visitas foram reservadas na Agenda.');
        return;
      }
      if(kind==='appointment'){
        if(d.manualOperation||form.elements.booking_mode.value!=='regular'){await submitManualAppointment(form,d,f);return;}
        if(d.selectionPending)throw Error('Aguarde a conferência dos serviços e horários.');
        if(d.selectionError)throw Error(d.selectionError);
        const values=d.holdForm||f,customerPhone=customerPhoneValue(values.customer_phone);if(!/^(?:\+55[1-9][0-9]{9,10}|\+5959[0-9]{8})$/.test(customerPhone))throw Error('Para agendar, informe WhatsApp com DDD brasileiro ou celular paraguaio +595.');if(!d.serviceIds.length)throw Error('Selecione ao menos um serviço.');if(!d.holdForm&&!d.slots.includes(values.start_at))throw Error('Selecione um horário disponível.');
        await saveForm(form,async c=>{
          let hold=d.holdId?d.holdRecord:null;
          if(!hold){
            const selected=d.customers.find(customer=>customer.id===d.customerId);
            if(selected&&customerPhoneValue(selected.phone)!==customerPhone){
              const path=mgmt('/customers/'+encodeURIComponent(selected.id));let updated;
              try{updated=await request(path,'PATCH',{phone:customerPhone,expected_version:selected.version});}
              catch(error){
                if(error.status>=400&&error.status<500&&error.status!==409)throw error;
                try{updated=await request(path);}catch{throw error;}
                if(updated?.id!==selected.id||customerPhoneValue(updated.phone)!==customerPhone)throw error;
              }
              if(!stillAccount(c))return;Object.assign(selected,updated);
            }
            if(!d.holdForm){d.holdForm={...values};d.holdPayload={professional_id:values.professional_id,service_ids:[...(d.engineServiceIds||d.serviceIds)],customer_name:values.customer_name.trim(),customer_phone:customerPhone,start_at:values.start_at,idempotency_key:d.key};}
            try{hold=await request(apiPath('/appointments/hold'),'POST',d.holdPayload);d.holdId=hold.id;d.holdRecord=hold;}
            catch(error){if(error.status>=400&&error.status<500){d.holdForm=null;d.holdPayload=null;d.key=crypto.randomUUID();}throw error;}
          }
          if(!stillAccount(c))return;if(typeof hold.updated_at!=='string')throw Error('Não foi possível confirmar a versão da reserva. Consulte os detalhes na Agenda antes de continuar.');if(!d.confirmPayload)d.confirmPayload={expected_updated_at:hold.updated_at,idempotency_key:crypto.randomUUID()};const confirmed=await request(apiPath('/appointments/'+encodeURIComponent(hold.id)+'/confirm'),'POST',d.confirmPayload);if(confirmed.status!=='confirmed')throw Error('A reserva ainda não foi confirmada. Confira a agenda antes de tentar novamente.');state.filters.agendaDay=values.day;
        },'Agendamento confirmado. O protocolo está disponível na agenda.');
        if(state.dialog===d&&d.holdForm)freezePendingBooking(form,d);else if(state.dialog===d&&$('osPendingBooking')){form.querySelectorAll('fieldset').forEach(fieldset=>fieldset.disabled=false);$('osPendingBooking').remove();syncBookingMode();}
      }
      if(kind==='block'){
        const dayOff=f.block_type==='days',repeating=form.elements.repeat.checked&&!dayOff,start=dayOff?f.from_day:f.day,end=dayOff?f.to_day:repeating?f.until_date:f.day;
        if(!start||!end||end<start)throw Error('Confira as datas do bloqueio.');if((dayDate(end)-dayDate(start))/86400000>365)throw Error('O bloqueio pode abranger até 366 dias.');if(!dayOff&&f.start_time>=f.end_time)throw Error('O horário final deve ser posterior ao inicial.');
        const weekdays=new FormData(form).getAll('weekdays').map(Number),frequency=repeating?f.frequency:'daily';if(frequency==='weekdays'&&!weekdays.length)throw Error('Escolha pelo menos um dia da semana.');
        const payload={professional_id:f.professional_id,start_date:start,until_date:end,frequency,weekdays:frequency==='weekdays'?weekdays:[],kind:dayOff?'day_off':'hours',start_time:dayOff?null:f.start_time,end_time:dayOff?null:f.end_time,reason:f.reason?.trim()||null,idempotency_key:d.key};
        await saveForm(form,()=>request(mgmt('/block-series'),'POST',payload),repeating?'Bloqueios recorrentes registrados.':'Período bloqueado.');
      }
      if(kind==='settlement'){const preview=d.preview;if(!preview)return;await saveForm(form,()=>request(mgmt('/finance/settlements'),'POST',{professional_id:d.professionalId,expected_snapshot:preview.snapshot_hash,payment_method:f.payment_method,occurred_at:f.day?localISO(f.day,'12:00'):null,notes:f.notes?.trim()||null,idempotency_key:d.key}),'Quitação registrada no financeiro.');return;}
      if(kind==='staff-finance'){const r=d.record,payload={kind:'expense',entry_type:d.entryType,description:f.description.trim(),amount_cents:cents(f.amount,{min:1}),category:d.entryType==='advance'?'Vale':'Comissão',payment_method:f.payment_method,status:r?.status||'paid',professional_id:f.professional_id,occurred_at:localISO(f.day,'12:00'),notes:f.notes?.trim()||null};if(!payload.amount_cents)throw Error('Informe um valor maior que zero.');await saveForm(form,()=>request(mgmt('/finance'+(r?'/'+encodeURIComponent(r.id):'')),r?'PATCH':'POST',{...payload,...(r?{expected_version:r.version}:{idempotency_key:d.key})}),r?'Lançamento atualizado.':d.entryType==='advance'?'Vale registrado.':'Pagamento registrado.');}
      if(kind==='finance'){
        const r=d.record,description=f.description?.trim(),payload={kind:f.kind,description:r&&description===financeEntryTitle(r)?r.description:description,amount_cents:cents(f.amount,{min:1}),category:f.category?.trim()||'Geral',payment_method:f.payment_method,status:f.status,occurred_at:financeOccurredAt(r,f.day),notes:f.notes?.trim()||null};
        const module=window.OrionFleetExpenses;
        if(d.fleetConfig)Object.assign(payload,module.ledgerFields(f,r));
        if(!payload.description)payload.description=payload.fleet_expense_type||'';
        if(!payload.amount_cents)throw Error('O valor do lançamento deve ser maior que zero.');
        await saveForm(form,async()=>{
          const signature=JSON.stringify(payload);
          if(!d.fleetSaved||d.fleetSaved.signature!==signature){
            const saved=await request(mgmt('/finance'+(r?'/'+encodeURIComponent(r.id):'')),r?'PATCH':'POST',{...payload,...(r?{expected_version:r.version}:{idempotency_key:d.key})});
            if(d.fleetConfig){d.fleetSaved={signature,saved};d.record={...r,...saved};}
            if(!payload.fleet_vehicle_id)return saved;
          }
          if(payload.fleet_vehicle_id)await module.attachSelected(d.fleetConfig.view,form,d.fleetSaved.saved,f.fleet_doc_kind);
          return d.fleetSaved?.saved;
        },r?'Lançamento atualizado.':'Lançamento registrado.');
      }
      if(kind==='delete-series')await saveForm(form,()=>request(mgmt('/block-series/'+encodeURIComponent(d.series.id)+'?'+query({scope:f.scope,occurrence_date:d.occurrenceDate})),'DELETE'),'Bloqueio removido.');
      if(kind==='campaign'){const r=d.record,payload={name:f.name.trim(),message:f.message.trim(),audience:f.audience,scheduled_at:f.scheduled_day?localISO(f.scheduled_day,f.scheduled_time||'09:00'):null};await saveForm(form,()=>request(mgmt('/marketing'+(r?'/'+encodeURIComponent(r.id):'')),r?'PATCH':'POST',{...payload,...(r?{expected_version:r.version}:{idempotency_key:d.key})}),'Rascunho salvo.');}
      if(kind==='loyalty-inline'){const r=rows(state.data.loyalty?.rules).find(r=>r.id===form.dataset.ruleId),type=f.reward_type,rewardValue=type==='fixed'?cents(f.reward_value,{min:1}):type==='percent'?sharedFields().parseDecimal(f.reward_value,{required:true,min:0.01,max:100,scale:2}):null,service=(state.data.services||[]).find(s=>s.id===f.reward_service_id),description=type==='percent'?rewardValue+'% de desconto':type==='fixed'?money(rewardValue)+' de desconto':service?.name+' grátis';const payload={name:r?.name||('Fidelidade '+(tenant()?.name||'Orion')).slice(0,120),earning_mode:'both',points_per_visit:Number(f.points_per_visit),points_per_step:Number(f.points_per_step),spend_step_cents:cents(f.spend_step,{min:1}),reward_points:Number(f.reward_points),reward_type:type,reward_percent:type==='percent'?rewardValue:null,reward_value_cents:type==='fixed'?rewardValue:null,reward_service_id:type==='free_service'?f.reward_service_id:null,reward_valid_days:Number(f.reward_valid_days),reward_description:description,active:form.elements.active.checked};await saveForm(form,()=>request(mgmt('/loyalty/rules'+(r?'/'+encodeURIComponent(r.id):'')),r?'PATCH':'POST',{...payload,...(r?{expected_version:number(form.dataset.version)}:{idempotency_key:form.dataset.key})}),'Programa de fidelidade salvo.');}
      if(kind==='loyalty'){const r=d.record,payload={name:f.name.trim(),earning_mode:f.earning_mode,points_per_visit:Number(f.points_per_visit),spend_step_cents:cents(f.spend_step,{min:1}),points_per_step:Number(f.points_per_step),reward_points:Number(f.reward_points),reward_description:f.reward_description.trim(),active:form.elements.active.checked};await saveForm(form,()=>request(mgmt('/loyalty/rules'+(r?'/'+encodeURIComponent(r.id):'')),r?'PATCH':'POST',{...payload,...(r?{expected_version:r.version}:{idempotency_key:d.key})}),'Regra de fidelidade salva.');}
      if(kind==='loyalty-points'){const payload={customer_id:f.customer_id,points_delta:Number(f.points)*(f.operation==='redeem'?-1:1),reason:f.reason.trim(),rule_id:f.rule_id||null,idempotency_key:d.key};await saveForm(form,()=>request(mgmt('/loyalty/transactions'),'POST',payload),'Pontos registrados.');}
      if(kind==='goal'){
        const r=d.record;if(r?.can_edit===false)return;
        if(!d.monthly&&f.start_date>f.end_date)throw Error('A data final deve ser igual ou posterior à inicial.');
        const payload={scope:f.scope,professional_id:f.scope==='company'?null:f.professional_id,metric:f.metric,target_value:f.metric==='revenue_cents'?cents(f.target,{min:1}):sharedFields().parseDecimal(f.target,{required:true,min:1,max:1000000000,scale:0}),active:form.elements.active.checked,recurrence:d.monthly?'monthly':'none',...(!d.monthly?{start_date:f.start_date,end_date:f.end_date}:{})};
        if(payload.scope==='professional'&&!payload.professional_id)throw Error('Selecione um profissional.');
        if(!Number.isSafeInteger(payload.target_value)||payload.target_value<=0||payload.target_value>1000000000)throw Error('Informe uma meta válida maior que zero.');
        await saveForm(form,()=>request(mgmt('/goals'+(r?'/'+encodeURIComponent(r.id):'')),r?'PATCH':'POST',{...payload,...(r?{expected_version:r.template_version||r.version}:{idempotency_key:requestKey(form,payload)})}),'Meta salva.');
      }
      if(kind==='site'){if(!siteCanEdit())return;const payload={title:f.title.trim(),description:f.description?.trim()||'',slug:normalizeSiteSlug(f.slug)||null,theme_color:f.theme_color,logo_url:f.logo_url?.trim()||null,cover_url:f.cover_url?.trim()||null,address:f.address?.trim()||null,address_number:form.elements.address_no_number.checked?null:f.address_number?.trim()||null,address_no_number:form.elements.address_no_number.checked,address_complement:f.address_complement?.trim()||null,neighborhood:f.neighborhood?.trim()||null,city:f.city?.trim()||null,state:f.state?.trim().toUpperCase()||null,postal_code:f.postal_code?.trim()||null,contact_phone:phone(f.contact_phone)||null,whatsapp_phone:phone(f.whatsapp_phone)||null,instagram_url:socialURL(f.instagram_url,'Instagram'),facebook_url:socialURL(f.facebook_url,'Facebook'),tiktok_url:socialURL(f.tiktok_url,'TikTok'),maps_url:f.maps_url?.trim()||null,external_url:f.external_url?.trim()||null,show_prices:form.elements.show_prices.checked,amenity_wifi:form.elements.amenity_wifi.checked,amenity_parking:form.elements.amenity_parking.checked,amenity_accessibility:form.elements.amenity_accessibility.checked,amenity_children:form.elements.amenity_children.checked,expected_version:number(form.dataset.version)};await saveForm(form,async c=>{try{return await request(mgmt('/site'),'PUT',payload);}catch(error){if(current(c)&&error.status===409&&form.isConnected)queueSiteSlugCheck(form.elements.slug,0);throw error;}},'Configurações do site salvas no rascunho.');}
      if(kind==='site-publication')await saveSitePublication(form,d);
      if(kind==='confirm')await saveForm(form,d.operation,d.success);
    }catch(ex){const target=form.querySelector('.os-form-message');if(target)target.textContent=ex.message;else toast(ex.message,true);}
  }
  async function action(name,element){
    if(name==='permissions-retry'){state.entitlements=null;await open(state.route,{force:true});return;}
    if(name==='managed-whatsapp'&&!permitted('conversations.manual'))return;
    if(name==='managed-whatsapp'){if(state.busy)return;state.filters.settingsTab='whatsapp';await open('configuracoes');return;}
    if(['image-pick','image-remove'].includes(name)&&element.closest('#osSiteForm')&&!siteCanEdit())return;
    if(name==='image-pick'){element.closest('.os-image-upload')?.querySelector('.os-image-file')?.click();return;}
    if(name==='image-remove'){
      const box=element.closest('.os-image-upload'),field=box?.querySelector('input[type=hidden]'),thumb=box?.querySelector('.os-image-thumb');
      if(!box||!field||state.imageUploading||!writable())return;
      field.value='';thumb.innerHTML=icon('upload');element.disabled=true;
      box.querySelector('.os-image-status').textContent="Imagem retirada. Salve o formulário para confirmar.";
      if(box.closest('#osSiteForm'))box.closest('form').dataset.dirty='true';
      return;
    }
    if(name==='app-shortcuts-default'){
      if(!appLayoutEligible()||!appearanceView())return;
      state.appShortcutDraft=appDefaultShortcuts().filter(tab=>appTabAllowed(tab));
      while(state.appShortcutDraft.length<4)state.appShortcutDraft.push('');
      refreshAppearanceView();$('osAppShortcut0')?.focus({preventScroll:true});return;
    }
    if(name==='app-shortcuts-save'){saveAppShortcuts();return;}
    if(name==='menu'){drawer(true);return;}if(name==='close-menu'){drawer(false);return;}if(name==='collapse'){if(matchMedia('(max-width:767px)').matches){drawer(false);return;}const app=$('appView');app.classList.toggle('os-rail-collapsed');element.innerHTML=icon(app.classList.contains('os-rail-collapsed')?'chevron':'left');element.setAttribute('aria-label',app.classList.contains('os-rail-collapsed')?'Expandir menu':'Recolher menu');return;}
    if(name==='notifications'){if(state.busy)return;const show=!state.notificationsOpen;closeNotifications();if(show){state.notificationsOpen=true;$('osNotificationsPanel').classList.remove('hidden');$('osNotificationsToggle').setAttribute('aria-expanded','true');await loadNotifications();$('osNotificationsPanel').focus();}return;}
    if(name==='close-notifications'){closeNotifications(true);return;}
    if(name==='refresh-notifications'){await loadNotifications();return;}
    if(name==='read-notifications'){await markNotificationsRead(rows(state.data.notifications).filter(item=>!item.read_at).map(item=>item.id));return;}
    if(name==='theme-menu'){$('osThemeMenu').classList.toggle('hidden');$('osThemeToggle').setAttribute('aria-expanded',String(!$('osThemeMenu').classList.contains('hidden')));return;}
    if(name==='close-dialog'){closeDialog();return;}if(name==='logout'){state.bridge.logout?state.bridge.logout():$('logout').click();return;}
    if(state.busy)return;
    const d=state.dialog,f=state.filters;
    switch(name){
      case 'finance-receivables':f.financeReceivables=!f.financeReceivables;f.financeOffset=0;await open('financeiro',{keepScroll:true});break;
      case 'receipt-settings':f.settingsTab='finance';await open('configuracoes');break;
      case 'receipt-retry':if(d?.receiptId)await showServiceReceipt(d.receiptId,{appointmentId:d.returnAppointment});break;
      case 'receipt-hold':showReceiptDecision('hold');break;
      case 'receipt-resume':showReceiptDecision('resume');break;
      case 'receipt-reopen':showReceiptDecision('reopen');break;
      case 'appointment-receipts-retry':if(d?.record)await loadAppointmentReceipts(d);break;
      case 'appointment-receipt':await showServiceReceipt(element.dataset.receiptId,{appointmentId:d?.record?.id});break;
      case 'business-setup':state.bridge.openSetup?.({force:true});break;
      case 'business-context-retry':state.bridge.retryBusinessContext?.();break;
      case 'reload':await open(state.route,{keepScroll:true});break;
      case 'site-requests-refresh':if(canManageSiteRequests()&&state.filters.settingsTab==='site-requests')await open('configuracoes',{keepScroll:true});break;
      case 'site-requests-prev':case 'site-requests-next':{if(!canManageSiteRequests()||state.filters.settingsTab!=='site-requests'||!state.data.siteRequests)return;const data=state.data.siteRequests,limit=number(data.limit)||25,offset=number(data.offset),next=Math.max(0,offset+(name==='site-requests-prev'?-limit:limit));if(name==='site-requests-next'&&next>=number(data.total))return;f.siteRequestOffset=next;await open('configuracoes',{keepScroll:true});break;}
      case 'site-request-status':await updateSiteRequestStatus(element);break;
      case 'new-dental-patient':if(writable()&&routePermitted('pacientes-odonto'))await open('pacientes-odonto',{newDentalPatient:true});break;
      case 'new-customer':if(state.route!=='dashboard'||!homePreviewEnabled()||writable()&&routePermitted('clientes'))showCustomer();break;
      case 'customer-birth-clear':{if(d?.type!=='customer'||!writable())return;const input=$('osDialog')?.querySelector('[name=birth_date]');if(input){input.value='';markCustomerBirthChanged(input);input.focus();}break;}
      case 'new-service':await showService();break;
      case 'toggle-service-models':{const box=$('osServiceModels');box.classList.toggle('hidden');element.setAttribute('aria-expanded',String(!box.classList.contains('hidden')));break;}
      case 'new-package':await showPackage();break;
      case 'delete-package':{if(!d?.record||!writable())return;const r=d.record,path=mgmt('/service-packages/'+encodeURIComponent(r.id));confirmMutation('Excluir combo','O combo '+r.name+' deixará de aparecer no catálogo. Os atendimentos anteriores serão preservados.',()=>request(path,'DELETE',{expected_version:r.version}),'Combo excluído.');break;}
      case 'finance-filters':f.financeFiltersOpen=!f.financeFiltersOpen;$('osFinanceFilters')?.classList.toggle('hidden',!f.financeFiltersOpen);element.setAttribute('aria-expanded',String(f.financeFiltersOpen));break;
      case 'finance-clear-filters':f.financeKind='';f.financeStatus='';f.financeFleetOnly=false;f.financeOffset=0;f.financeFiltersOpen=true;await open('financeiro',{keepScroll:true});break;
      case 'finance-prev':case 'finance-next':{const month=dayDate(f.periodStart);month.setUTCDate(1);f.financeChartGroup='';f.financeChartIndex=null;month.setUTCMonth(month.getUTCMonth()+(name==='finance-prev'?-1:1));setMonth(month.toISOString().slice(0,7));f.financeRangeChoice={type:'month',start:f.periodStart,end:f.periodEnd};await open('financeiro',{keepScroll:true});break;}
      case 'finance-today':resetPeriod();f.financeOffset=0;await open('financeiro',{keepScroll:true});break;
      case 'delivery-fiscal-order':
        if(routePermitted(deliveryFiscalRoute)){closeDialog();await open(deliveryFiscalRoute,{fiscalOrder:element.dataset.order});}break;
      case 'delivery-fiscal-variant':
        if(routePermitted(deliveryFiscalRoute)){closeDialog();await open(deliveryFiscalRoute,{fiscalVariant:element.dataset.variant});}break;
      case 'finance-range':if(deliveryPreview()&&state.route==='financeiro'&&setDeliveryFinanceRange(element.dataset.financeRange))await open('financeiro',{keepScroll:true});break;
      case 'finance-chart-group':if(deliveryPreview()&&state.route==='financeiro'&&['day','week','month'].includes(element.dataset.financeGroup)){f.financeChartGroup=element.dataset.financeGroup;f.financeChartIndex=null;const host=$('osFinanceCashChart');if(host){const aggregate=state.data.financeSummary||{};host.innerHTML=deliveryFinanceCashChart(aggregate);bindDeliveryFinanceChart(host,aggregate);host.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});}}break;
      case 'finance-quick-filter':if(deliveryPreview()&&state.route==='financeiro'&&['all','income','expense','pending'].includes(element.dataset.financeFilter)){const key=element.dataset.financeFilter;f.financeKind=['income','expense'].includes(key)?key:'';f.financeStatus=key==='pending'?'pending':'';f.financeOffset=0;await open('financeiro',{keepScroll:true});}break;
      case 'staff-finance-prev':case 'staff-finance-next':{const key=element.dataset.entryType==='advance'?'advanceOffset':'paymentOffset';f[key]=Math.max(0,(f[key]||0)+(name==='staff-finance-prev'?-100:100));await open('financeiro',{keepScroll:true});break;}
      case 'finance-page-prev':f.financeOffset=Math.max(0,(f.financeOffset||0)-100);await open('financeiro',{keepScroll:true});break;
      case 'finance-page-next':f.financeOffset=(f.financeOffset||0)+100;await open('financeiro',{keepScroll:true});break;
      case 'settlement-preview':await showSettlement(element.dataset.professional);break;
      case 'refresh-settlement':if(d?.professionalId)await showSettlement(d.professionalId);break;
      case 'settlement-prev':case 'settlement-next':f.settlementOffset=Math.max(0,(f.settlementOffset||0)+(name==='settlement-prev'?-50:50));await open('financeiro',{keepScroll:true});break;
      case 'new-advance':await showStaffFinance('advance',element.dataset.professional);break;
      case 'new-commission-payment':await showStaffFinance('commission_payment',element.dataset.professional);break;
      case 'print-finance':window.print();break;
      case 'refresh-performance':await open('desempenho',{keepScroll:true});break;
      case 'custom-period':showDialog('period','Escolher período',periodFilters());break;
      case 'new-professional':await showProfessional();break;
      case 'dental-team-retry':if(dentalReceptionEnabled()&&state.route==='funcionarios')await loadDentalTeam();break;
      case 'new-invitation':showInvitation();break;
      case 'pro-access-suspend':case 'pro-access-reactivate':case 'pro-access-revoke':{
        if(!state.data.team?.can_manage)return;
        const prof=rows(state.data.professionals).find(p=>p.id===element.dataset.professional);
        if(!prof)return;
        const link=proAccessState(prof).link;
        if(!link?.account_id)return;
        const action=name==='pro-access-suspend'?'suspend':name==='pro-access-reactivate'?'reactivate':'revoke';
        confirmMutation(action==='revoke'?'Revogar acesso de '+prof.name:action==='suspend'?'Suspender acesso de '+prof.name:'Reativar acesso de '+prof.name,
          action==='revoke'?'Esta conta deixará de estar vinculada ao profissional. O histórico será preservado.':'A alteração vale imediatamente para a área profissional.',
          ()=>request(mgmt('/team/professionals/'+encodeURIComponent(prof.id)+'/access'),'PATCH',
            {action,expected_updated_at:link.updated_at}),'Acesso profissional atualizado.');
        break;
      }
      case 'pro-block-permission':{
        if(!state.data.team?.can_manage)return;
        const prof=rows(state.data.professionals).find(p=>p.id===element.dataset.professional);
        if(!prof)return;
        const link=proAccessState(prof).link;
        if(!link?.account_id)return;
        const grant=!link.can_manage_owner_blocks;
        confirmMutation(grant?'Permitir remover bloqueios da empresa':'Proteger bloqueios da empresa',
          grant?'O profissional poderá remover bloqueios criados pela empresa em sua própria agenda. Não terá acesso aos horários de colegas.':
            'O profissional ficará limitado aos bloqueios que ele mesmo criou.',
          ()=>request(mgmt('/team/professionals/'+encodeURIComponent(prof.id)+'/block-permissions'),
            'PATCH',{can_manage_owner_blocks:grant,expected_updated_at:link.updated_at}),
            'Permissão de bloqueios atualizada.');
        break;
      }
      case 'copy-invitation':if(d?.link){await navigator.clipboard.writeText(d.link);toast('Link do convite copiado.');}break;
      case 'approve-invitation':case 'revoke-invitation':{if(!state.data.team?.can_manage)return;const invitation=rows(state.data.team.invitations).find(i=>i.id===element.dataset.invitation);if(!invitation)return;const approval=name==='approve-invitation',path=mgmt('/team/invitations/'+encodeURIComponent(invitation.id));confirmMutation(approval?'Aprovar acesso':'Revogar convite',approval?'Autorizar o acesso de '+(invitation.claimed_by_name||invitation.email||'quem aceitou o convite')+' como '+(teamRoles[invitation.role]||invitation.role)+'.':'Este convite não poderá mais ser usado para entrar na equipe.',()=>request(path,'PATCH',{action:approval?'approve':'revoke',expected_version:invitation.version}),approval?'Acesso aprovado.':'Convite revogado.');break;}
      case 'new-appointment':await showAppointment();break;
      case 'dental-open-appointment-patient':
        if(dentalReceptionEnabled()&&d?.reception?.patient_id)await open('pacientes-odonto',{dentalPatient:d.reception.patient_id});
        break;
      case 'dental-start-visit':case 'dental-arrival-visit':{
        if(!dentalReceptionEnabled()||d?.type!=='appointment-detail'||!d.reception?.visit_type||!writable())break;
        const stage=name==='dental-start-visit'?'start':'arrival';
        await dentalReceptionRequest('/appointments/'+encodeURIComponent(d.record.id)+'/progress/'+stage,'POST');
        if(state.dialog===d)await showAppointmentDetail(d.record.id,{notice:stage==='start'?'Atendimento iniciado.':'Chegada registrada.'});
        break;
      }
      case 'new-fixed-client':await showAppointment({bookingMode:'fixed'});break;
      case 'new-block':await showBlock();break;
      case 'home-chart-point':selectHomeChartPoint(element);break;
      case 'home-period':{
        if(homePreviewEnabled()&&state.route==='dashboard'&&['today','yesterday','week'].includes(element.dataset.osPeriod)){state.filters.homePeriod=element.dataset.osPeriod;await loadHomePreview(context());document.querySelector('[data-os-action=home-period][data-os-period="'+state.filters.homePeriod+'"]')?.focus({preventScroll:true});}break;
      }
      case 'dashboard-finance-refresh':if(state.route==='dashboard')await loadDashboardFinance(context(),dateKey());break;
      case 'dashboard-finance-full':f.financeTab='entries';await open('financeiro');break;
      case 'dashboard-goals-full':state.filters.performanceTab='goals';await open('desempenho');break;
      case 'dashboard-agenda-refresh':if(state.route==='dashboard')await open('dashboard',{keepScroll:true});break;
      case 'dashboard-agenda-full':{
        f.agendaDay=dateKey();f.agendaMode='list';f.agendaPeriod='day';f.agendaOffset=0;
        f.agendaQuery='';f.agendaProfessional='';f.agendaStatus='all';
        await open('agenda');break;
      }
      case 'agenda-open':await open('agenda');break;
      case 'agenda-reload':await loadAgenda(context());if(agendaPeriod()==='day')void loadGoogle();break;
      case 'agenda-range-list':
        f.agendaMode=f.agendaMode==='list'?'calendar':'list';
        f.agendaRangeList=f.agendaMode!=='calendar';
        f.agendaFocusOffset=0;
        renderAgenda();
        if(!f.agendaRangeList)await loadAgendaFocus(context());
        break;
      case 'agenda-open-selected':
        f.agendaDay=agendaSelectedDay();f.agendaPeriod='day';f.agendaMode='list';f.agendaOffset=0;
        await open('agenda',{keepScroll:true});break;
      case 'agenda-focus-retry':await loadAgendaFocus(context());break;
      case 'agenda-focus-page-prev':case 'agenda-focus-page-next':{
        const r=state.data.agendaFocusResult;if(!r)return;
        const amount=number(r.limit)||80;
        f.agendaFocusOffset=Math.max(0,number(r.offset)+(name==='agenda-focus-page-next'?amount:-amount));
        if(f.agendaFocusOffset>=number(r.total))return;
        await loadAgendaFocus(context());break;
      }
      case 'agenda-clear':f.agendaProfessional='';f.agendaStatus='all';f.agendaQuery='';f.agendaOffset=0;f.agendaFocusOffset=0;await open('agenda',{keepScroll:true});break;
      case 'agenda-page-prev':case 'agenda-page-next':{const result=state.data.agendaResult;if(!result||state.data.agendaError)return;const next=Math.max(0,f.agendaOffset+(name==='agenda-page-prev'?-1:1)*(number(result.limit)||50));if(next>=number(result.total))return;f.agendaOffset=next;await loadAgenda(context(),{catalogue:false});$('osAgendaCount')?.focus();break;}
      case 'agenda-google':await showGoogle();break;
      case 'dental-opportunity-new':{
        if(state.route!=='vendas-odonto'||!dentalSettingsAllowed()||!writable())break;
        const content=field('Título','title','text','','required maxlength="40"')+
          '<div class="os-field"><label for="osSaleDescription">Descrição (opcional)</label>'+
          '<textarea id="osSaleDescription" name="description" maxlength="300" rows="3"></textarea></div>'+
          '<section class="os-sales-patient-picker" aria-labelledby="osSalesPatientLabel">'+
          '<h3 id="osSalesPatientLabel">Paciente (opcional)</h3><p class="os-help">Busque por nome ou telefone e selecione a pessoa correta. Um telefone pode pertencer a vários pacientes.</p>'+
          '<div class="os-search">'+icon('search')+'<input id="osSalesPatientQuery" type="search" minlength="2" maxlength="120" autocomplete="off" placeholder="Nome ou telefone">'+
          button('Buscar','dental-sales-patient-search','os-outline os-small')+'</div>'+
          '<div id="osSalesPatientResults" class="os-sales-patient-results" aria-live="polite"></div></section>';
        showDialog('dental-sales-opportunity','Nova oportunidade',dialogForm('dental-sales-opportunity',content,'Criar oportunidade'));
        break;
      }
      case 'dental-sales-patient-search':{
        if(d?.type!=='dental-sales-opportunity'||state.route!=='vendas-odonto')break;
        const input=$('osSalesPatientQuery'),host=$('osSalesPatientResults'),query=input?.value.trim();
        if(!input||!host)break;
        if(!query||[...query].length<2){host.innerHTML='<p class="os-form-message">Digite pelo menos 2 caracteres.</p>';input.focus();break;}
        element.disabled=true;host.innerHTML='<p class="os-help">Buscando pacientes…</p>';
        try{
          const data=await request(apiPath('/dental/sales/patients/search'),'POST',{query,limit:20,offset:0});
          if(state.dialog!==d||!host.isConnected)return;
          d.patientOptions=data.items;
          host.innerHTML=data.items.length?'<div role="list" aria-label="Pacientes encontrados">'+data.items.map(patient=>
            '<button type="button" class="os-sales-patient-option" data-os-action="dental-sales-patient-select" data-id="'+esc(patient.id)+'" role="listitem">'+
            '<strong>'+esc(patient.name)+'</strong><span>'+(patient.birth_date?'Nascimento: '+esc(fmtDate(patient.birth_date)):'Nascimento não informado')+
            (patient.guardian_name?' · Responsável: '+esc(patient.guardian_name):'')+'</span></button>').join('')+'</div>'+
            (data.has_more?'<p class="os-help">Refine a busca para ver outros resultados.</p>':''):
            '<p class="os-help">Nenhum paciente encontrado.</p>';
        }catch(error){if(state.dialog===d&&host.isConnected)host.innerHTML='<p class="os-form-message">'+esc(error.message)+'</p>';}
        finally{if(element.isConnected)element.disabled=false;}
        break;
      }
      case 'dental-sales-patient-select':{
        if(d?.type!=='dental-sales-opportunity')break;
        const patient=d.patientOptions?.find(item=>item.id===element.dataset.id);if(!patient)break;
        d.patient=patient;
        const host=$('osSalesPatientResults');if(host)host.innerHTML='<div class="os-sales-patient-selected">'+icon('check')+'<span><strong>'+esc(patient.name)+'</strong><small>'+(patient.birth_date?'Nascimento: '+esc(fmtDate(patient.birth_date)):'Nascimento não informado')+(patient.guardian_name?' · Responsável: '+esc(patient.guardian_name):'')+'</small></span>'+button('Trocar','dental-sales-patient-clear','os-ghost os-small')+'</div>';
        break;
      }
      case 'dental-sales-patient-clear':{
        if(d?.type!=='dental-sales-opportunity')break;d.patient=null;d.patientOptions=[];
        const input=$('osSalesPatientQuery'),host=$('osSalesPatientResults');if(input)input.value='';if(host)host.replaceChildren();input?.focus();break;
      }
      case 'dental-sales-clear':{
        const form=$('osDentalSalesPeriod');if(form)await applyDentalSalesPeriod(form,true);
        break;
      }
      case 'dental-sales-search-clear':{
        const form=$('osDentalSalesSearch');if(form)await applyDentalSalesSearch(form,true);
        break;
      }
      case 'dental-opportunity-more':
        if(state.route==='vendas-odonto'&&dentalSettingsAllowed())await loadDentalOpportunities(context(),element);
        break;
      case 'dental-sales-stage-new':
        if(dentalSettingsAllowed()&&state.filters.settingsTab==='dental-sales-stages'){
          const content=field('Nome da etapa','name','text','','required maxlength="16"');
          showDialog('dental-sales-stage','Nova etapa de vendas',dialogForm('dental-sales-stage',content,'Criar etapa'));
        }
        break;
      case 'dental-intake-new':showDentalIntakeEditor();break;
      case 'dental-intake-edit':{
        const template=state.data.dentalIntakes?.find(item=>item.id===element.dataset.id);
        if(template)showDentalIntakeEditor(template);
        break;
      }
      case 'dental-intake-add-question':{
        if(!dentalSettingsAllowed()||d?.type!=='dental-intake')break;
        const host=$('osIntakeQuestions');
        if(!host||host.children.length>=50)break;
        host.insertAdjacentHTML('beforeend',intakeQuestionField());
        host.lastElementChild.querySelector('input').focus();
        if(host.children.length>=50)element.disabled=true;
        break;
      }
      case 'dental-intake-remove-question':{
        if(!dentalSettingsAllowed()||d?.type!=='dental-intake')break;
        const host=$('osIntakeQuestions'),question=element.closest('[data-os-intake-question]');
        if(!host||host.children.length<=1||!host.contains(question))break;
        question.remove();
        const add=$('osDialog').querySelector('[data-os-action=dental-intake-add-question]');
        add.disabled=false;
        add.focus();
        break;
      }
      case 'dental-chair-new':showDentalChairEditor();break;
      case 'dental-chair-edit':{
        const chair=state.data.dentalChairs?.find(item=>item.id===element.dataset.id);
        if(chair)showDentalChairEditor(chair);
        break;
      }
      case 'dental-chair-availability':{
        if(!dentalSettingsAllowed()||state.filters.settingsTab!=='dental-chairs')break;
        const chair=state.data.dentalChairs?.find(item=>item.id===element.dataset.id);
        if(!chair)break;
        const label=chair.active?'Inativar cadeira':'Reativar cadeira';
        const content='<p><strong>'+esc(chair.name)+'</strong></p><p>'+
          (chair.active?'A cadeira sairá das opções de reserva. O histórico permanece disponível.':
            'A cadeira ficará disponível para novas reservas.')+'</p>';
        showDialog('dental-chair-availability',label,dialogForm('dental-chair-availability',content,label),{record:chair});
        break;
      }
      case 'google-refresh':await loadGoogle({handleReturn:false});break;
      case 'google-sign-in':window.location.assign('/painel?aba=agenda');break;
      case 'google-calendars':await showGoogleCalendars();break;
      case 'google-retry':showGoogleAction('retry');break;
      case 'appointment-more':setAppointmentOptions(element.getAttribute('aria-expanded')!=='true');break;
      case 'appointment-extras':await showAppointmentExtras();break;
      case 'appointment-back':if(d?.appointmentId||d?.record?.id)await showAppointmentDetail(d.appointmentId||d.record.id);break;
      case 'reschedule-reload':await loadRescheduleAvailability();break;
      case 'appointment-copy-phone':case 'appointment-copy-protocol':{if(d?.type!=='appointment-detail'||!d.record)return;const text=name==='appointment-copy-phone'?d.record.customer_phone:d.record.protocol;if(typeof text==='string'&&text){const c=context();await navigator.clipboard.writeText(text);if(current(c)&&state.dialog===d)toast(name==='appointment-copy-phone'?'WhatsApp copiado.':'Protocolo copiado.');}break;}
      case 'agenda-tablet':f.agendaTablet=true;f.agendaMode='calendar';await open('agenda',{keepScroll:true});break;
      case 'agenda-tablet-exit':f.agendaTablet=false;await open('agenda',{keepScroll:true});break;
      case 'delete-block':{if(!d?.record||!writable())return;if(d.series){const series=d.series,occurrenceDate=d.occurrenceDate;showDialog('delete-series','Remover bloqueio',dialogForm('delete-series',selectField('Quais bloqueios remover?','scope',[['one','Somente este dia'],['following','Este dia e os próximos'],['all','Toda a série']],'one')+'<p class="os-help">Os períodos selecionados voltarão a aceitar novos agendamentos, conforme o expediente.</p>','Remover bloqueio'),{series,occurrenceDate});}else{const path=apiPath('/'+d.resource+'/'+encodeURIComponent(d.record.id));confirmMutation('Remover bloqueio','Este período voltará a aceitar novos agendamentos, conforme o expediente do profissional.',()=>request(path,'DELETE'),'Bloqueio removido.');}break;}
      case 'agenda-today':f.agendaOffset=0;f.agendaDay=dateKey();f.agendaFocusDay=dateKey();f.agendaFocusOffset=0;await open('agenda',{keepScroll:true});break;
      case 'agenda-prev':case 'agenda-next':case 'week-prev':case 'week-next':{
        f.agendaOffset=0;f.agendaFocusDay='';f.agendaFocusOffset=0;
        const delta=name.endsWith('prev')?-1:1,period=agendaPeriod();
        const restoreWeekNav=period==='week'&&document.activeElement===element;
        const day=name.startsWith('week-')?shiftDay(f.agendaDay,delta*7):
          period==='month'?agendaShiftMonth(f.agendaDay,delta):
          shiftDay(f.agendaDay,delta*(period==='week'?7:1));
        f.agendaDay=day;
        await open('agenda',{keepScroll:true});
        if(restoreWeekNav&&state.route==='agenda'&&agendaPeriod()==='week'&&state.filters.agendaDay===day)
          document.querySelector('.os-agenda-week-overview-wrapper [data-os-action="'+name+'"]')?.focus({preventScroll:true});
        break;
      }
      case 'customer-history-more':if(d?.type==='customer')await loadCustomerServiceHistory(d,{append:true});break;
      case 'customer-history-retry':if(d?.type==='customer')await loadCustomerServiceHistory(d,{append:!!d.historyRetryAppend});break;
      case 'customers-prev':f.customerOffset=Math.max(0,f.customerOffset-50);await open('clientes',{keepScroll:true});break;
      case 'customers-next':f.customerOffset+=50;await open('clientes',{keepScroll:true});break;
      case 'customer-birthdays':f.customerStatus=f.customerStatus==='birthday'?'active':'birthday';f.customerOffset=0;await open('clientes',{keepScroll:true});break;
      case 'export-customers':{const url=mgmt('/customers/export.csv?'+query({q:f.customerQuery,status:f.customerStatus,risk_days:f.customerRisk}));if(state.bridge.exportRequest){await state.bridge.exportRequest(url,'clientes.csv');}else{const a=document.createElement('a');a.href=url;a.download='clientes.csv';a.rel='noopener';document.body.appendChild(a);a.click();a.remove();}break;}
      case 'period-month':if(state.route==='financeiro'&&deliveryPreview())setDeliveryFinanceRange('month');else resetPeriod();closeDialog();await open(state.route,{keepScroll:true});break;
      case 'new-income':showFinance('income');break;
      case 'new-expense':showFinance('expense');break;
      case 'new-campaign':showCampaign();break;
      case 'marketing-generator':f.marketingTab='campaigns';renderMarketing(state.data.marketing);$('page-suite').querySelector('[name=brief]')?.focus();break;
      case 'marketing-automations':f.marketingTab='automations';await open('marketing',{keepScroll:true});break;
      case 'marketing-prev':f.marketingOffset=Math.max(0,(f.marketingOffset||0)-100);await open('marketing',{keepScroll:true});break;
      case 'marketing-next':f.marketingOffset=(f.marketingOffset||0)+100;await open('marketing',{keepScroll:true});break;
      case 'save-ai-campaign':{const output=state.data.aiCampaignResult?.output;if(!output)return;showCampaign();const form=$('osDialog').querySelector('form');form.elements.name.value=String(output.name||'Campanha').slice(0,120);form.elements.message.value=String(output.whatsapp||output.offer||'').slice(0,5000);break;}
      case 'consultor-reset':state.data.consultorMessages=[];renderConsultor();break;
      case 'new-loyalty':f.loyaltyTab='settings';await open('fidelizacao',{keepScroll:true});break;
      case 'loyalty-prev':f.loyaltyOffset=Math.max(0,f.loyaltyOffset-50);await open('fidelizacao',{keepScroll:true});break;
      case 'loyalty-next':f.loyaltyOffset+=50;await open('fidelizacao',{keepScroll:true});break;
      case 'copy-loyalty-message':if(state.data.loyaltyShareText){await navigator.clipboard.writeText(state.data.loyaltyShareText);toast('Mensagem copiada.');}break;
      case 'issue-coupon':{const customer=rows(state.data.loyaltyRanking).find(c=>c.id===element.dataset.customer),rule=rows(state.data.loyalty?.rules).find(r=>r.active);if(!customer||!rule||!writable())return;const path=mgmt('/loyalty/coupons'),key=crypto.randomUUID();confirmMutation('Emitir cupom','Usar '+number(rule.reward_points)+' pontos de '+customer.name+' para gerar '+rule.reward_description+'.',async()=>{await request(path,'POST',{customer_id:customer.id,idempotency_key:key});f.loyaltyTab='coupons';f.loyaltyOffset=0;},'Cupom emitido.');break;}
      case 'loyalty-points':await showLoyaltyPoints();break;
      case 'new-goal':await showGoal();break;
      case 'professional-history-retry':await loadProfessionalHistory(true);break;
      case 'professional-history-prev':case 'professional-history-next':if(d?.type==='professional-history'){if(name==='professional-history-next'&&!d.result?.has_more)return;d.offset=Math.max(0,d.offset+(name==='professional-history-prev'?-25:25));await loadProfessionalHistory(true);}break;
      case 'help-back':state.filters.helpArticle='';renderHelp();window.scrollTo({top:0,behavior:'instant'});break;
      case 'site-information':showDialog('site-information','Sobre o seu site','<div class="os-form"><p>O cliente pode consultar seus serviços, escolher um profissional e reservar um horário disponível na página pública.</p><p>As configurações salvas formam um rascunho. A prévia mostra esse rascunho e não registra visitas no painel de métricas.</p><p>O proprietário publica uma versão revisada. Alterações posteriores de apresentação aguardam nova publicação. A disponibilidade dos horários continua sendo verificada na agenda real.</p><div class="os-form-actions">'+button('Entendi','close-dialog','','check')+'</div></div>');break;
      case 'publish-site':case 'unpublish-site':case 'restore-site':showSitePublication(name);break;
      case 'site-refresh':if($('osSiteForm')?.dataset.dirty==='true'){toast('Salve as configurações antes de atualizar o estado.',true);return;}closeDialog();await open('site',{keepScroll:true});break;
      case 'site-reauthenticate':if(siteNeedsReauthentication()){if($('osSiteForm')?.dataset.dirty==='true'){toast('Salve as configurações antes de atualizar seu acesso de administrador.',true);return;}if(typeof state.bridge.reauthenticate==='function')await state.bridge.reauthenticate();else toast('Atualize a página para confirmar seu acesso de administrador.',true);}break;
      case 'site-cep-retry':{const input=$('osSiteForm')?.elements.postal_code;if(input&&siteCanEdit())queueSiteCepLookup(input,0);break;}
      case 'copy-site':{const link=sitePublicLink();if(!link)throw Error('Sua página ainda não foi publicada.');await navigator.clipboard.writeText(link);toast('Link copiado.');break;}
      case 'google-connect':showGoogleAction('connect');break;
      case 'google-email':showGoogleEmailVerification();break;
      case 'google-revoke':showGoogleAction('revoke');break;
      case 'delete-customer':deleteResource('customer',d?.record);break;
      case 'delete-finance':deleteResource('finance',d?.record);break;
      case 'finance-fleet-documents':if(routePermitted(deliveryFleetRoute))await window.OrionFleetExpenses?.openDocuments(deliveryFleetView(context()),'entries',element.dataset.entry);break;
      case 'delete-campaign':deleteResource('campaign',d?.record);break;
      case 'delete-loyalty':deleteResource('loyalty',d?.record);break;
      case 'delete-goal':{
        const g=d?.record;if(!g||!writable()||g.can_edit===false)return;
        const path=mgmt('/goals/'+encodeURIComponent(g.id));
        confirmMutation('Excluir meta','A meta de '+goalOwner(g)+(g.recurrence==='monthly'?' deixará de valer no mês atual e nos próximos. Os resultados dos meses anteriores serão preservados.':' será encerrada. O histórico do período anterior à exclusão será preservado.'),()=>request(path,'DELETE',{expected_version:g.template_version||g.version}),'Meta excluída.');break;
      }
      case 'delete-service':{if(!d?.record||!writable())return;const r=d.record,path=apiPath('/services/'+encodeURIComponent(r.id));confirmMutation('Excluir serviço','O serviço '+r.name+' deixará de aparecer no catálogo. Agendamentos antigos continuarão no histórico.',()=>request(path,'DELETE'),'Serviço excluído.');break;}
      case 'confirm-appointment':await showAppointmentAction('confirm');break;
      case 'cancel-appointment':await showAppointmentAction('cancel');break;
      case 'complete-appointment':await showAppointmentAction('complete');break;
      case 'no-show-appointment':await showAppointmentAction('no_show');break;
      case 'reschedule-appointment':await showAppointmentAction('reschedule');break;
      case 'fixed-open-from-appointment':if(d?.record?.series_id)await showFixedSeriesDetail(d.record.series_id);break;
      case 'fixed-edit':if(d?.type==='fixed-detail'&&d.record&&writable())await showFixedClient({editSeries:d.record});break;
      case 'fixed-stop':if(d?.type==='fixed-detail'&&d.record?.next_start_at)confirmMutation('Encerrar cliente fixo','Cancelar todos os horários futuros dessa recorrência? Atendimentos anteriores, histórico e financeiro serão preservados. Esta operação não envia cancelamentos em massa pelo WhatsApp.',()=>request(apiPath('/appointments/series/'+encodeURIComponent(d.record.id)+'/stop'),'POST',{}),'Horários futuros cancelados.');break;
    }
  }
  async function handleClick(event){
    if(!state.mounted)return;
    if(event.target.closest('#osAppointmentOptions[hidden]'))return;
    if($('osAppointmentMore')?.getAttribute('aria-expanded')==='true'&&!event.target.closest('.os-appointment-options'))setAppointmentOptions(false);
    if(state.notificationsOpen&&!event.target.closest('.os-notifications')&&!event.target.closest('[data-os-action=notifications]'))closeNotifications();let el=event.target.closest('button,[role=button],a[data-os-route]');if(el&&!Object.keys(el.dataset).some(key=>key.startsWith('os')))el=null;
    if(!el){if(!$('osThemeMenu')?.classList.contains('hidden')&&!event.target.closest('.os-theme')){$('osThemeMenu').classList.add('hidden');$('osThemeToggle').setAttribute('aria-expanded','false');}return;}if(el.disabled)return;
    event.preventDefault();try{
      if(el.dataset.osAccountTab){accountSection(el.dataset.osAccountTab);return;}
      if(el.dataset.osLayout){chooseAppLayout(el.dataset.osLayout);return;}
      if(el.dataset.osTheme){setTheme(el.dataset.osTheme);return;}
      if(el.dataset.osAppTab){
        if(!appLayoutEnabled()||!appTabAllowed(el.dataset.osAppTab))return;
        if(el.dataset.osAppTab==='hours'){state.filters.settingsTab='hours';await open('configuracoes');}
        else await open(el.dataset.osAppTab);
        return;
      }
      if(el.dataset.osAction){await action(el.dataset.osAction,el);return;}
      if(state.busy)return;
      if(el.dataset.osHelpArticle){openHelpArticle(el.dataset.osHelpArticle);return;}
      if(el.dataset.osHelpCategory){state.filters.helpCategory=el.dataset.osHelpCategory;state.filters.helpArticle='';renderHelp();return;}
      if(el.dataset.osNewsFilter){state.filters.newsFilter=el.dataset.osNewsFilter;renderNews();return;}
      if(el.dataset.osSiteSlugSuggestion){if(!siteCanEdit())return;const form=$('osSiteForm'),input=form?.elements.slug;if(!input||!el.closest('#osSiteSlugSuggestions'))return;input.value=el.dataset.osSiteSlugSuggestion;form.dataset.dirty='true';queueSiteSlugCheck(input,0);input.focus({preventScroll:true});return;}
      if(el.dataset.osSiteTab){if($('osSiteForm')?.dataset.dirty==='true'){toast('Salve as configurações antes de mudar de aba.',true);return;}state.filters.siteTab=el.dataset.osSiteTab;renderSite(state.data.site);return;}
      if(el.dataset.osSiteFix){if($('osSiteForm')?.dataset.dirty==='true'){toast('Salve as configurações antes de revisar outra área.',true);return;}const target=el.dataset.osSiteFix;if(target==='site'){state.filters.siteTab='settings';renderSite(state.data.site);}else if(target==='hours'){state.filters.settingsTab='hours';await open('configuracoes');}else if(target==='business')await action('business-setup',el);else await open(target==='services'?'servicos':'funcionarios');return;}
      if(el.dataset.osAutomationTab){if(el.dataset.osAutomationTab==='vacancy'&&!permitted('reception.automation'))return;state.filters.automationTab=el.dataset.osAutomationTab;renderMarketing(state.data.marketing);return;}
      if(el.dataset.osQueueStatus){state.filters.marketingQueueStatus=el.dataset.osQueueStatus;await open('marketing',{keepScroll:true});return;}
      if(el.dataset.osNotificationFilter){state.filters.notificationsUnread=el.dataset.osNotificationFilter==='true';await loadNotifications();return;}
      if(el.dataset.osNotification){const item=rows(state.data.notifications).find(item=>item.id===el.dataset.osNotification);if(!item)return;const c=context();if(!item.read_at&&state.data.notifications?.can_mark_read)await markNotificationsRead([item.id]);if(!stillAccount(c))return;closeNotifications();await showAppointmentDetail(item.appointment_id);return;}
      if(el.dataset.osAppHours){if(!appLayoutEnabled()||!settingsTabAllowed('hours')||!['hours','blocks'].includes(el.dataset.osAppHours))return;state.filters.appHoursView=el.dataset.osAppHours;await open('configuracoes',{keepScroll:true});return;}
      if(el.dataset.osAppSettings){if(personalAccount()&&personalSettingsTab(el.dataset.osAppSettings)){accountSection(el.dataset.osAppSettings==='appearance'?'appearance':'profile');return;}if(!(appLayoutEnabled()||subscriptionWorkspace()||affiliateWorkspace())||!settingsTabAllowed(el.dataset.osAppSettings))return;state.filters.settingsTab=el.dataset.osAppSettings;await open('configuracoes');return;}
      if(el.dataset.osDentalSetting){
        const tab=el.dataset.osDentalSetting;
        if(tab==='dental-access'){
          if(state.route==='ajustes-odonto'&&dentalSettingsAllowed()&&routePermitted('clinica'))await open('clinica',{dentalTeam:true});
          return;
        }
        const fromChair=state.route==='consultorios-odonto'&&tab==='dental-chairs';
        if((state.route!=='ajustes-odonto'&&!fromChair)||!dentalWorkspace()||!routePermitted('configuracoes')||!settingsTabAllowed(tab))return;
        state.filters.settingsTab=tab;await open('configuracoes');return;
      }
      if(el.dataset.osDentalEntry){
      const tab=el.dataset.osDentalEntry;
      const route=Object.hasOwn(dentalTabRoutes,tab)?dentalTabRoutes[tab]:null;
      if(dentalWorkspace()&&route&&routePermitted(route))await open(route);
      return;
    }
    if(el.dataset.osRoute){if(dentalWorkspace()&&state.route==='ajustes-odonto'&&el.dataset.osRoute==='configuracoes')state.filters.settingsTab=settingsTabAllowed('general')?'general':'account';if(appLayoutEnabled()&&state.route==='perfil'&&el.dataset.osRoute==='configuracoes')state.filters.settingsTab='general';await open(el.dataset.osRoute);return;}
      if(el.dataset.osOpenDay){
        const day=el.dataset.osOpenDay,{start,end}=agendaBounds();
        if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||day<start||day>end)return;
        state.filters.agendaDay=day;state.filters.agendaFocusDay=day;
        state.filters.agendaFocusOffset=0;state.filters.agendaMode='calendar';state.filters.agendaRangeList=false;
        renderAgenda();
        document.querySelector('[data-os-open-day="'+day+'"]')?.focus({preventScroll:true});
        await loadAgendaFocus(context());
        return;
      }
      if(el.dataset.osAgendaPeriod){const period=el.dataset.osAgendaPeriod;if(!['day','week','month'].includes(period)||period===agendaPeriod())return;state.filters.agendaPeriod=period;state.filters.agendaMode=period==='month'?'calendar':'list';state.filters.agendaOffset=0;state.filters.agendaFocusDay='';state.filters.agendaFocusOffset=0;state.filters.agendaRangeList=period!=='month';await open('agenda',{keepScroll:true});return;}
      if(el.dataset.osDay){state.filters.agendaDay=el.dataset.osDay;state.filters.agendaOffset=0;await open('agenda',{keepScroll:true});$('osAgendaDay-'+state.filters.agendaDay)?.focus();return;}
      if(el.dataset.osAgendaMode){const mode=el.dataset.osAgendaMode;if(!['list','calendar','professional'].includes(mode))return;state.filters.agendaMode=mode;state.filters.agendaOffset=0;state.filters.agendaFocusDay='';state.filters.agendaFocusOffset=0;if(agendaPeriod()!=='day')state.filters.agendaRangeList=mode!=='calendar';clearTimeout(state.agendaSearchTimer);await open('agenda',{keepScroll:true});return;}
      if(el.dataset.osSettings){if(personalAccount()&&personalSettingsTab(el.dataset.osSettings)){accountSection(el.dataset.osSettings==='appearance'?'appearance':'profile');return;}state.filters.settingsTab=el.dataset.osSettings;await open('configuracoes',{keepScroll:true});return;}
      if(el.dataset.osSiteRequestCopy){if(!canManageSiteRequests()||state.filters.settingsTab!=='site-requests')return;const item=rows(state.data.siteRequests).find(item=>item.id===el.dataset.requestId),key=el.dataset.osSiteRequestCopy;if(!item||!['email','phone'].includes(key)||typeof item[key]!=='string')return;const c=context();await navigator.clipboard.writeText(item[key]);if(current(c))toast(key==='email'?'E-mail copiado.':'WhatsApp copiado.');return;}
      if(el.dataset.osCustomerStatus){state.filters.customerStatus=el.dataset.osCustomerStatus;state.filters.customerOffset=0;await open('clientes',{keepScroll:true});return;}
      if(el.dataset.osCustomerRisk){state.filters.customerRisk=Number(el.dataset.osCustomerRisk);state.filters.customerOffset=0;await open('clientes',{keepScroll:true});return;}
      if(el.dataset.osCustomerToggle){const c=rows(state.data.customers).find(c=>c.id===el.dataset.osCustomerToggle);if(c)await runInline(()=>request(mgmt('/customers/'+encodeURIComponent(c.id)),'PATCH',{active:!c.active,expected_version:c.version}),c.active?'Cliente inativado.':'Cliente ativado.');return;}
      if(el.dataset.osCustomerDelete){deleteResource('customer',rows(state.data.customers).find(c=>c.id===el.dataset.osCustomerDelete));return;}
      if(el.dataset.osStaffTab){
        state.filters.staffTab=el.dataset.osStaffTab;
        document.querySelectorAll('[data-os-staff-tab]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.osStaffTab===state.filters.staffTab)));
        if(dentalReceptionEnabled()&&state.filters.staffTab==='permissions')await loadDentalTeam();
        else renderProfessionals();
        return;
      }
       if(el.dataset.osStaffStatusFilter){
         if(state.route!=='funcionarios'||state.filters.staffTab!=='professionals'||!['active','inactive'].includes(el.dataset.osStaffStatusFilter))return;
         state.filters.staffStatus=el.dataset.osStaffStatusFilter;renderProfessionals();return;
       }
       if(el.dataset.osProfessionalStatus){
         if(state.route!=='funcionarios'||state.filters.staffTab!=='professionals'||!writable())return;
         const p=(state.data.professionals||[]).find(item=>item.id===el.dataset.osProfessionalStatus);
         if(!p)return;
         const activate=p.active===false,version=Number(p.commission_config_version);
         if(activate&&atProfessionalLimit()){toast('Você atingiu o limite de profissionais do seu plano.',true);return;}
         if(!Number.isInteger(version)||version<1){toast('Atualize a lista antes de alterar este funcionário.',true);return;}
         confirmMutation(activate?'Reativar funcionário':'Remover funcionário',
           activate?'Reativar '+p.name+'? O profissional voltará para a lista de ativos. A disponibilidade continuará respeitando as configurações dos horários e agendamentos.':
             'Remover '+p.name+' da equipe ativa? Ele irá para Inativos e deixará de aparecer nas opções de novos agendamentos. Os atendimentos, valores e comissões anteriores serão preservados. Se ele tiver acesso ao painel, desative-o também em Equipe & Permissões.',
           ()=>request(mgmt('/professionals/'+encodeURIComponent(p.id)+'/status'),'PATCH',{active:activate,expected_version:version}),
           activate?'Profissional reativado.':'Funcionário movido para Inativos.');
         return;
       }
      if(el.dataset.osReceipt){await showServiceReceipt(el.dataset.osReceipt);return;}
      if(el.dataset.osFinanceTab){if(!permitted(financeFeature(el.dataset.osFinanceTab)))return;state.filters.financeTab=el.dataset.osFinanceTab;state.filters.financeOffset=0;await open('financeiro',{keepScroll:true});return;}
      if(el.dataset.osPerformancePeriod){setPerformancePeriod(el.dataset.osPerformancePeriod);await open('desempenho',{keepScroll:true});return;}
      if(el.dataset.osPerformanceTab){selectPerformanceTab(el.dataset.osPerformanceTab);return;}
      if(el.dataset.osPerformanceGroup){if(!['day','week'].includes(el.dataset.osPerformanceGroup))return;state.filters.performanceGroup=el.dataset.osPerformanceGroup;state.filters.performancePoint='';refreshPerformanceView();document.querySelector('[data-os-performance-group="'+state.filters.performanceGroup+'"]')?.focus({preventScroll:true});return;}
      if(el.hasAttribute('data-os-performance-point')){selectPerformancePoint(Number(el.dataset.osPerformancePoint));return;}
      if(el.dataset.osPerformanceHistory){await showProfessionalHistory(el.dataset.osPerformanceHistory,el);return;}
      if(el.dataset.osServiceModel!==undefined){const model=serviceModelOptions()[Number(el.dataset.osServiceModel)];if(model)await showService(null,{name:model[1],category:model[0]});return;}
      if(el.dataset.osServiceOrder){await moveService(el.dataset.osServiceOrder,Number(el.dataset.direction));return;}
      if(el.dataset.osServiceDelete){deleteService((state.data.services||[]).find(s=>s.id===el.dataset.osServiceDelete));return;}
      if(el.dataset.osPackage){const record=rows(state.data.packages).find(p=>p.id===el.dataset.osPackage);if(record)await showPackage(record);return;}
      if(el.dataset.osPackageDiscount){applyPackageDiscount(Number(el.dataset.osPackageDiscount));return;}
      if(el.dataset.osColor){const input=$('osDialog')?.querySelector('input.os-color-native[name=color]');if(input){input.value=el.dataset.osColor;syncColorPicker(input);}return;}
      if(el.dataset.osCustomer){const c=rows(state.data.customers).find(c=>c.id===el.dataset.osCustomer);if(c)showCustomer(c);return;}
      if(el.dataset.osService){const s=(state.data.services||[]).find(s=>s.id===el.dataset.osService);if(s)await showService(s);return;}
      if(el.dataset.osTeamMember){const member=rows(state.data.team?.members).find(m=>m.account_id===el.dataset.osTeamMember);if(member)showTeamMember(member);return;}
      if(el.dataset.osProfessional){const p=(state.data.professionals||[]).find(p=>p.id===el.dataset.osProfessional);if(p)await showProfessional(p);return;}
      if(el.dataset.osHours){await showHours(el.dataset.osHours);return;}
      if(el.dataset.osBlock){showBlockDetail(el.dataset.osBlock,el.dataset.resource);return;}
      if(el.dataset.osCalendarSlot){await showAppointment({professionalId:el.dataset.osCalendarSlot,time:el.dataset.time});return;}
      if(el.dataset.osAppointment){await showAppointmentDetail(el.dataset.osAppointment,{trigger:el});return;}
      if(el.dataset.osFixedSeries){await showFixedSeriesDetail(el.dataset.osFixedSeries);return;}
      if(el.dataset.osFixedAppointment){await showAppointmentDetail(el.dataset.osFixedAppointment,{trigger:el});return;}
      if(el.dataset.osFixedService){const d=state.dialog;if(d?.type!=='fixed-client')return;const id=el.dataset.osFixedService;if(!d.serviceIds.includes(id)&&d.serviceIds.length>=6){toast('Selecione até 6 serviços.',true);return;}d.serviceIds=d.serviceIds.includes(id)?d.serviceIds.filter(x=>x!==id):[...d.serviceIds,id];el.setAttribute('aria-pressed',String(d.serviceIds.includes(id)));resetFixedPreview();return;}
      if(el.dataset.osFixedCustomer){const d=state.dialog;if(d?.type!=='fixed-client')return;const c=d.customers.find(item=>item.id===el.dataset.osFixedCustomer);if(!c)return;const form=$('osDialog').querySelector('form');form.elements.customer_name.value=c.name;form.elements.customer_phone.value=sharedFields().phoneDisplay(c.phone||'');$('osFixedCustomers')?.replaceChildren();resetFixedPreview();return;}
      if(el.dataset.osSettlement){await showSettlementDetail(el.dataset.osSettlement);return;}
      if(el.dataset.osFinance){const r=[...rows(state.data.finance),...rows(state.data.financeAdvances),...rows(state.data.financePayments)].find(r=>r.id===el.dataset.osFinance);if(r){if(number(r.allocated_cents)>0||rows(state.data.settlements).some(item=>item.payment_entry_id===r.id))showLockedFinance(r);else showFinance(r.kind,r);}return;}
      if(el.dataset.osMarketingTab){state.filters.marketingTab=el.dataset.osMarketingTab;if(['automations','queue'].includes(el.dataset.osMarketingTab))await open('marketing',{keepScroll:true});else renderMarketing(state.data.marketing);return;}
      if(el.dataset.osCampaignExample!==undefined){const example=campaignExamples[Number(el.dataset.osCampaignExample)],input=$('page-suite').querySelector('[name=brief]');if(input&&example){input.value=example;input.focus();}return;}
      if(el.dataset.osCopyAi){if(['whatsapp','instagram','stories','notification'].includes(el.dataset.osCopyAi)){const text=state.data.aiCampaignResult?.output?.[el.dataset.osCopyAi];if(text){await navigator.clipboard.writeText(text);toast('Texto copiado.');}}return;}
      if(el.dataset.osAiHistory){const item=rows(state.data.aiHistory).find(item=>item.id===el.dataset.osAiHistory);if(item){state.data.aiCampaignResult=item;renderMarketing(state.data.marketing);}return;}
      if(el.dataset.osConsultorPrompt!==undefined){const question=consultantPrompts[Number(el.dataset.osConsultorPrompt)],input=$('osConsultorQuestion');if(question&&input){input.value=question;input.focus();}return;}
      if(el.dataset.osCampaign){const r=rows(state.data.marketing).find(r=>r.id===el.dataset.osCampaign);if(r)showCampaign(r);return;}
      if(el.dataset.osCampaignAudience){showCampaign(null,el.dataset.osCampaignAudience);return;}
      if(el.dataset.osLoyaltyTab){state.filters.loyaltyTab=el.dataset.osLoyaltyTab;state.filters.loyaltyOffset=0;await open('fidelizacao',{keepScroll:true});return;}
      if(el.dataset.osCouponCopy){const coupon=rows(state.data.loyaltyCoupons).find(c=>c.id===el.dataset.osCouponCopy);if(coupon){await navigator.clipboard.writeText(coupon.code);toast('Código copiado.');}return;}
      if(el.dataset.osCopyLoyaltyIdea!==undefined){const idea=rows(state.data.loyaltyIdeasResult?.output?.ideas)[Number(el.dataset.osCopyLoyaltyIdea)];if(idea?.message){await navigator.clipboard.writeText(idea.message);toast('Mensagem copiada.');}return;}
      if(el.dataset.osLoyalty){const r=rows(state.data.loyalty?.rules).find(r=>r.id===el.dataset.osLoyalty);if(r)showLoyalty(r);return;}
      if(el.dataset.osGoal){const key=el.dataset.osGoal,r=key.startsWith('template:')?rows(state.data.goalTemplates).find(g=>'template:'+g.id===key):rows(state.data.goals).find(g=>goalKey(g)===key);if(r)await showGoal(r);return;}
      if(el.dataset.osDuration){const form=$('osDialog')?.querySelector('[data-os-form=service]');const input=form?.elements?.duration_min;if(input){input.value=el.dataset.osDuration;syncServiceDurationPresets(form);}return;}
      if(el.dataset.osBookService){const d=state.dialog;if(d?.type!=='appointment'||d.holdForm||d.manualOperation)return;const id=el.dataset.osBookService;if(d.serviceIds.includes(id))d.serviceIds=d.serviceIds.filter(s=>s!==id);else if(d.serviceIds.length<6)d.serviceIds.push(id);else{toast('Escolha até 6 serviços por agendamento.',true);return;}el.setAttribute('aria-pressed',String(d.serviceIds.includes(id)));await updateAvailability();return;}
      if(el.dataset.osBookCustomer){const d=state.dialog;if(d?.type!=='appointment'||d.holdForm||d.manualOperation)return;const c=d.customers.find(c=>c.id===el.dataset.osBookCustomer);if(!c)return;const form=$('osDialog').querySelector('form');form.elements.customer_name.value=c.name;form.elements.customer_phone.value=sharedFields().phoneDisplay(c.phone||'');d.customerId=c.id;syncBookingMode();$('osBookingCustomers').replaceChildren();$('osBookingCustomerHelp').textContent=c.phone?'':d.bookingMode!=='regular'?'Cliente selecionado sem WhatsApp. Informe o contato ou marque Cliente avulso.':'Este cliente ainda não tem WhatsApp. Ao confirmar, o número informado será salvo neste cadastro.';return;}

      if(el.dataset.osStartPolicyToggle!==undefined){
        const d=state.dialog,weekday=Number(el.dataset.osStartPolicyToggle);
        if(d?.type!=='hours'||!d.startPolicies?.some(p=>p.weekday===weekday))return;
        const expanded=d.hoursEditor?.mode==='start-policy'&&d.hoursEditor.weekday===weekday;
        d.hoursEditor=expanded?null:{mode:'start-policy',weekday};
        if(!expanded&&writable())hoursStartDraft(d,weekday);
        renderHoursDialog();
        const target=expanded?'[data-os-start-policy-toggle="'+weekday+'"]':'#osHoursStartPolicy-'+weekday+' input:checked';
        $('osDialog').querySelector(target)?.focus({preventScroll:true});return;
      }
      if(el.dataset.osStartPolicyCancel!==undefined){
        const d=state.dialog,weekday=Number(el.dataset.osStartPolicyCancel);
        if(d?.type!=='hours'||!writable())return;
        delete d.startPolicyDrafts?.[weekday];d.hoursEditor=null;renderHoursDialog();
        $('osDialog').querySelector('[data-os-start-policy-toggle="'+weekday+'"]')?.focus({preventScroll:true});return;
      }
      if(el.dataset.osStartPolicyRetry!==undefined||el.dataset.osStartPolicyReload!==undefined){
        await reloadHoursStartPolicies(state.dialog,Number(el.dataset.osStartPolicyRetry??el.dataset.osStartPolicyReload),el.dataset.osStartPolicyReload!==undefined);return;
      }
      if(el.dataset.osStartTimeAdd!==undefined){addHoursStartTime(el.closest('form'));return;}
      if(el.dataset.osStartTimeRemove!==undefined){
        const d=state.dialog,form=el.closest('[data-os-form="hours-start-policy"]'),weekday=Number(form?.dataset.weekday);
        if(d?.type!=='hours'||!writable()||!form)return;
        const draft=hoursStartDraft(d,weekday);if(!draft||draft.mode!=='manual')return;
        draft.startTimes=draft.startTimes.filter(time=>time!==el.dataset.osStartTimeRemove);draft.message='';
        draft.pendingTime=form.elements.start_time?.value||'';renderHoursDialog();$('osHoursStartTime-'+weekday)?.focus({preventScroll:true});return;
      }
      if(el.dataset.osHoursCancel!==undefined){
        if(state.dialog?.type==='hours'){state.dialog.hoursEditor=null;renderHoursDialog();}return;
      }
      if(el.dataset.osHoursAdd!==undefined||el.dataset.osEditHour||el.dataset.osPause||el.dataset.osEditBreak){
        const d=state.dialog;if(d?.type!=='hours'||!writable())return;
        let next;
        if(el.dataset.osHoursAdd!==undefined){
          const weekday=Number(el.dataset.osHoursAdd);
          if(!Number.isInteger(weekday)||weekday<0||weekday>6)return;
          next={mode:'add-hour',weekday};
        }else if(el.dataset.osEditHour){
          if(!(d.hours||[]).some(h=>h.id===el.dataset.osEditHour))return;
          next={mode:'edit-hour',id:el.dataset.osEditHour};
        }else if(el.dataset.osPause){
          if(!(d.hours||[]).some(h=>h.id===el.dataset.osPause))return;
          next={mode:'add-break',id:el.dataset.osPause};
        }else{
          if(!(d.breaks||[]).some(b=>b.id===el.dataset.osEditBreak))return;
          next={mode:'edit-break',id:el.dataset.osEditBreak};
        }
        const prev=d.hoursEditor;
        d.hoursEditor=prev&&prev.mode===next.mode&&prev.id===next.id&&prev.weekday===next.weekday?null:next;
        renderHoursDialog();
        const form=$('osDialog')?.querySelector('.os-hours-editor');
        if(form){form.scrollIntoView({block:'nearest'});form.querySelector('select,input:not([type=hidden])')?.focus({preventScroll:true});}
        return;
      }
      if(el.dataset.osDeleteHour||el.dataset.osDeleteBreak){if(!writable())return;const isBreak=!!el.dataset.osDeleteBreak,id=el.dataset.osDeleteBreak||el.dataset.osDeleteHour,path=apiPath('/'+(isBreak?'working_breaks':'working_hours')+'/'+encodeURIComponent(id));confirmMutation(isBreak?'Remover pausa':'Remover horário','Este período deixará de fazer parte da disponibilidade do profissional.',()=>request(path,'DELETE'),isBreak?'Pausa removida.':'Horário removido.');}
    }catch(ex){toast(ex.message||'Não foi possível concluir a ação.',true);}
  }
  function markCustomerBirthChanged(input){
    if(state.dialog?.type!=='customer'||input?.name!=='birth_date'||!input.closest('[data-os-form=customer]'))return;
    input.dataset.edited='true';
    const legacy=$('osCustomerLegacyBirthday');if(legacy){legacy.hidden=true;input.removeAttribute('aria-describedby');}
  }
  async function handleChange(event){if(!state.mounted)return;const el=event.target;markCustomerBirthChanged(el);markSiteAddressEdit(el);if(el.matches?.('[data-os-image-file]')){await sendImageFile(el);return;}if(state.busy)return;if(el.matches?.('input.os-color-native'))syncColorPicker(el);if(el.closest('#osSiteForm'))el.closest('form').dataset.dirty='true';
    if(el.closest('#osSiteForm')&&siteCanEdit()){if(el.name==='slug'){finalizeSiteSlug(el);return;}if(el.name==='postal_code'){const form=el.closest('form');if(form._siteCepQuery!==el.value.replace(/\D/g,''))queueSiteCepLookup(el);return;}if(el.name==='address_no_number'){syncSiteNumber(el.closest('form'));return;}if(el.name==='state'){el.value=el.value.toUpperCase();return;}}
    if(el.id==='osAgendaDatePicker'){if(/^\d{4}-\d{2}-\d{2}$/.test(el.value)){state.filters.agendaDay=el.value;state.filters.agendaFocusDay=el.value;state.filters.agendaFocusOffset=0;state.filters.agendaOffset=0;await open('agenda',{keepScroll:true});$('osAgendaDatePicker')?.focus();}return;}
    if(el.id==='osAgendaProfessional'||el.id==='osAgendaStatus'){state.filters[el.id==='osAgendaProfessional'?'agendaProfessional':'agendaStatus']=el.value;await applyAgendaFilters();return;}
    if(state.dialog?.action==='reschedule'&&el.name==='day'){await loadRescheduleAvailability();return;}
    if(el.dataset.osAppShortcut!==undefined){
      if(appLayoutEligible()&&appearanceView())changeAppShortcut(Number(el.dataset.osAppShortcut),el.value);
      return;
    }
    if(el.id==='osDentalChairFilter'&&dentalSettingsAllowed()){
      if(!['all','active','inactive'].includes(el.value))return;
      state.filters.dentalChairFilter=el.value;
      renderSettings();
      $('osDentalChairFilter')?.focus({preventScroll:true});
      return;
    }
    if(el.id==='osSettingsSection'){if(personalAccount()&&personalSettingsTab(el.value)){accountSection(el.value==='appearance'?'appearance':'profile');return;}state.filters.settingsTab=el.value;await open('configuracoes',{keepScroll:true});return;}
    if(['osSiteRequestStatus','osSiteRequestIntent'].includes(el.id)){await applySiteRequestFilters(el.closest('form'));return;}
    if(el.id==='osHoursProfessional'){
      const c=context(),id=el.value;state.filters.hoursProfessional=id;
      const pending=loadSettingsStartPolicies(id,c);renderSettings();await pending;
      if(current(c))renderSettings();return;
    }
    if(el.matches?.('[data-os-start-policy-mode]')){
      const d=state.dialog,form=el.closest('[data-os-form="hours-start-policy"]'),weekday=Number(form?.dataset.weekday);
      if(d?.type!=='hours'||!writable()||!form||!['automatic','manual'].includes(el.value))return;
      const draft=hoursStartDraft(d,weekday);if(!draft)return;
      draft.pendingTime=form.elements.start_time?.value||draft.pendingTime;draft.mode=el.value;draft.message='';
      renderHoursDialog();$('osDialog').querySelector('[data-os-start-policy-mode]:checked')?.focus({preventScroll:true});return;
    }
    if(el.name==='tax_document_kind'&&el.closest('[data-os-form=business-preferences]')){const input=el.closest('form').elements.tax_document;setTaxDocumentKind(input,el.value);return;}
    if(el.id==='osFinanceMonth'){if(/^\d{4}-\d{2}$/.test(el.value)){setMonth(el.value);state.filters.financeChartGroup='';state.filters.financeChartIndex=null;state.filters.financeRangeChoice={type:'month',start:state.filters.periodStart,end:state.filters.periodEnd};await open('financeiro',{keepScroll:true});}return;}
    if(el.id==='osPerformanceMetric'){if(!['revenue_cents','completed',...(!essentialPerformance()?['commission_cents']:[])].includes(el.value))return;state.filters.performanceMetric=el.value;refreshPerformanceView();$('osPerformanceMetric')?.focus({preventScroll:true});return;}
    if(el.id==='osPerformanceProfessional'){if(el.value&&!rows(state.data.performance).some(p=>p.id===el.value))return;state.filters.performanceProfessional=el.value;state.filters.performancePoint='';refreshPerformanceView();$('osPerformanceProfessional')?.focus({preventScroll:true});return;}
    if(el.id==='osPerformancePeriod'){if(el.value==='custom'){el.value=state.filters.performancePeriod;await action('custom-period',el);return;}setPerformancePeriod(el.value);await open('desempenho',{keepScroll:true});return;}
    if(el.id==='osProfessionalHistoryStatus'&&state.dialog?.type==='professional-history'){state.dialog.status=el.value;state.dialog.offset=0;await loadProfessionalHistory();return;}
    if(el.closest('[data-os-form=goal]')&&el.name==='scope'){const form=el.closest('form'),company=el.value==='company';form.querySelector('[data-os-goal-professional]').hidden=company;form.elements.professional_id.disabled=company;form.elements.professional_id.required=!company;return;}
    if(el.closest('[data-os-form=goal]')&&el.name==='metric'){const form=el.closest('form'),moneyGoal=el.value==='revenue_cents';form.querySelector('label[for=osField-target]').textContent='Objetivo'+(state.dialog?.monthly?' mensal':'')+(moneyGoal?' (R$)':'');setNumericMode(form.elements.target,el.value,{min:1,max:1000000000,scale:moneyGoal?2:0});return;}
    if(el.dataset.osServiceToggle){const s=(state.data.services||[]).find(s=>s.id===el.dataset.osServiceToggle);if(s)await runInline(()=>request(apiPath('/services/'+encodeURIComponent(s.id)),'PUT',{...serviceRecordPayload(s),active:el.checked}),el.checked?'Serviço ativado.':'Serviço inativado.');return;}
    if(state.dialog?.type==='service'&&el.name==='addon_ids'){const form=el.closest('form'),checked=form.querySelectorAll('[name=addon_ids]:checked');if(checked.length>5){el.checked=false;toast('Selecione até 5 adicionais.',true);}const duration=form.elements['addon_duration_'+el.value];if(duration)duration.disabled=!el.checked;return;}
    if(state.dialog?.type==='package'&&el.name==='service_ids'){updatePackageSummary();return;}
    if(state.dialog?.type==='package'&&el.name==='custom_duration'){syncPackageDurationMode();return;}
    if(el.id==='osCustomerStatus'){state.filters.customerStatus=el.value;state.filters.customerOffset=0;await open('clientes',{keepScroll:true});return;}
    if(el.id==='osCouponStatus'){state.filters.couponStatus=el.value;state.filters.loyaltyOffset=0;await open('fidelizacao',{keepScroll:true});return;}
    if(el.name==='reward_type'&&el.closest('[data-os-form=loyalty-inline]')){const free=el.value==='free_service',value=$('osLoyaltyRewardValue'),service=$('osLoyaltyRewardService'),input=value.querySelector('input'),select=service.querySelector('select');value.classList.toggle('hidden',free);service.classList.toggle('hidden',!free);input.required=!free;input.disabled=free;select.required=free;select.disabled=!free;setNumericMode(input,el.value,{min:el.value==='fixed'?1:0.01,max:el.value==='fixed'?1000000000:100});value.querySelector('label').textContent=el.value==='fixed'?'Valor do cupom (R$)':'Valor do cupom (%)';return;}
    if(state.dialog?.type==='complete-appointment'&&['coupon_id','final_total'].includes(el.name)){updateCompletionSummary();return;}
    if(state.dialog?.type==='professional'&&
       (el.name==='commission_mode'||el.name==='service_ids'||el.name.startsWith('commission_kind_'))){
      syncProfessionalCommissionControls(el.closest('form'));return;
    }
    if(state.dialog?.type==='service'&&el.name==='price_mode'){updateServicePriceMode(el.closest('form'));return;}
    if(el.id==='osAdvanceStatus'){state.filters.advanceStatus=el.value;state.filters.advanceOffset=0;await open('financeiro',{keepScroll:true});return;}
    if(el.id==='osFinanceKind'){state.filters.financeKind=el.value;state.filters.financeOffset=0;state.filters.financeFiltersOpen=true;await open('financeiro',{keepScroll:true});return;}
    if(el.id==='osFinanceStatus'){state.filters.financeStatus=el.value;state.filters.financeOffset=0;state.filters.financeFiltersOpen=true;await open('financeiro',{keepScroll:true});return;}
    if(el.id==='osFinanceFleetOnly'&&routePermitted(deliveryFleetRoute)){state.filters.financeFleetOnly=el.checked;state.filters.financeOffset=0;state.filters.financeFiltersOpen=true;await open('financeiro',{keepScroll:true});return;}
    if(state.dialog?.type==='appointment-extras'&&el.dataset.osExtraService){const d=state.dialog;if(d.pendingExtras)return;const selected=el.form.querySelectorAll('[name=extra_service_ids]:checked');if(selected.length>d.extraLimit){el.checked=false;toast('Este atendimento permite mais '+d.extraLimit+' serviços.',true);return;}resetExtrasPreview(d);return;}
    if(state.dialog?.type==='appointment-extras'&&el.name==='actual_duration_min'){resetExtrasPreview();return;}
    if(el.dataset.osBookAddon){const d=state.dialog;if(d?.type!=='appointment'||d.holdForm||d.manualOperation)return;const id=el.dataset.osBookAddon;if(!d.addons?.some(item=>item.addon_service_id===id))return;d.addonIds=el.checked?[...new Set([...d.addonIds,id])]:d.addonIds.filter(value=>value!==id);await updateAvailability();return;}
    if(state.dialog?.type==='appointment'&&el.name==='booking_mode'&&el.value==='fixed'){
      const d=state.dialog,form=el.form;
      await showFixedClient({customers:d.customers,services:d.services,professionals:d.professionals,
        customerName:form.elements.customer_name.value,customerPhone:form.elements.customer_phone.value,
        serviceIds:[...d.serviceIds],professionalId:form.elements.professional_id.value,day:form.elements.day.value});return;
    }
    if(state.dialog?.type==='fixed-client'&&el.name==='booking_mode'){
      if(el.value==='fixed')return;
      const d=state.dialog,form=el.form;
      await showAppointment({bookingMode:el.value,customerName:form.elements.customer_name.value,
        customerPhone:form.elements.customer_phone.value,serviceIds:[...d.serviceIds],
        professionalId:form.elements.professional_id.value,day:form.elements.first_date.value});return;
    }
    if(state.dialog?.type==='appointment'&&['booking_mode','walk_in'].includes(el.name)){syncBookingMode();await updateAvailability();return;}
    if(state.dialog?.type==='fixed-client'&&el.closest('[data-os-form=fixed-client]')){
      const form=el.closest('form');
      if(el.name==='weekday'){
        const first=form.elements.first_date.value||dateKey(),base=state.dialog.editSeriesId?dateKey():first;
        const current=(dayDate(base).getUTCDay()+6)%7;
        form.elements.first_date.value=shiftDay(base,(Number(el.value)-current+7)%7);
      }else if(el.name==='first_date'&&el.value){
        form.elements.weekday.value=(dayDate(el.value).getUTCDay()+6)%7;
      }
      resetFixedPreview();return;
    }
    if(state.dialog?.type==='appointment'&&['professional_id','day'].includes(el.name)){await updateAvailability();return;}
    if(state.dialog?.type==='block'&&el.name==='repeat'){$('osBlockRepeat').classList.toggle('hidden',!el.checked);$('osField-until_date').required=el.checked;return;}
    if(state.dialog?.type==='block'&&el.name==='frequency'){$('osBlockWeekdays').classList.toggle('hidden',el.value!=='weekdays');return;}
    if(state.dialog?.type==='block'&&el.name==='block_type'){$('osBlockHours').classList.toggle('hidden',el.value==='days');$('osBlockDays').classList.toggle('hidden',el.value!=='days');const form=el.closest('form');['day','start_time','end_time'].forEach(name=>form.elements[name].required=el.value==='hours');form.elements.until_date.required=el.value==='hours'&&form.elements.repeat.checked;$('osBlockDays').querySelectorAll('input').forEach(i=>i.required=el.value==='days');}
  }
  function handleInput(event){if(!state.mounted)return;const el=event.target;markCustomerBirthChanged(el);markSiteAddressEdit(el);if(state.dialog?.type==='service'&&el.name==='duration_min')syncServiceDurationPresets(el.closest('form'));if(el.matches?.('input.os-color-native'))syncColorPicker(el);if(el.id==='osAgendaSearch'&&!state.busy){state.filters.agendaQuery=el.value;state.filters.agendaOffset=0;state.agendaRead=(state.agendaRead||0)+1;state.agendaFocusRead=(state.agendaFocusRead||0)+1;clearTimeout(state.agendaSearchTimer);state.agendaSearchTimer=setTimeout(()=>void applyAgendaFilters(),250);return;}if(el.closest('#osSiteForm'))el.closest('form').dataset.dirty='true';if(el.closest('#osSiteForm')&&!state.busy&&siteCanEdit()&&!event.isComposing){if(el.name==='slug')queueSiteSlugCheck(el);if(el.name==='postal_code')queueSiteCepLookup(el);if(el.name==='state')el.value=el.value.toUpperCase();}if(el.id==='osHelpSearch'){state.filters.helpQuery=el.value;renderHelpResults();}if(el.id==='osCustomerSearch'){state.filters.customerQuery=el.value;state.filters.customerOffset=0;state.customerRead=(state.customerRead||0)+1;clearTimeout(state.searchTimer);clearTimeout(state.agendaSearchTimer);const c=context();state.searchTimer=setTimeout(()=>loadCustomers(c).catch(ex=>{if(current(c))bodyHTML(errorHTML(ex));}),250);}if(el.id==='osResourceSearch')renderServices(el.value);if(state.dialog?.type==='appointment-extras'&&el.name==='actual_duration_min')resetExtrasPreview();if(state.dialog?.type==='appointment'&&el.name==='final_total')state.dialog.finalTotalTouched=true;if(el.id==='osBookingCustomer')filterBookingCustomers(el.value);if(el.id==='osFixedCustomer')filterFixedCustomers(el.value);if(state.dialog?.type==='fixed-client'&&el.closest('[data-os-form=fixed-client]'))resetFixedPreview();if(state.dialog?.type==='appointment'&&el.name==='customer_phone'&&state.dialog.customerId){$('osBookingCustomerHelp').textContent='Ao confirmar, o WhatsApp informado será salvo no cadastro deste cliente.';}if(state.dialog?.type==='package'&&el.name==='price')state.dialog.priceTouched=true;
    if(el.matches?.('[data-os-start-time-input]')&&state.dialog?.type==='hours'&&writable()&&!state.busy){
      const form=el.closest('[data-os-form="hours-start-policy"]'),draft=hoursStartDraft(state.dialog,Number(form?.dataset.weekday));
      if(draft)draft.pendingTime=el.value;
    }
    if(state.dialog?.type==='package'&&el.name==='duration_override_min')updatePackageSummary();
    if(state.dialog?.type==='complete-appointment'&&el.name==='final_total')updateCompletionSummary();}
  function handleKeydown(event){if(!state.mounted)return;
    const homePoint=event.target.closest?.('#osHomeTrend [data-os-chart-key]');
    if(homePoint&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){
      const columns=[...$('osHomeTrend').querySelectorAll('[data-os-chart-key]')];
      const index=columns.indexOf(homePoint),last=columns.length-1;
      const next=event.key==='Home'?0:event.key==='End'?last:Math.max(0,Math.min(last,index+(event.key==='ArrowRight'?1:-1)));
      event.preventDefault();selectHomeChartPoint(columns[next],true);return;
    }
    const performanceTab=event.target.closest?.('[data-os-performance-tab]');
    if(performanceTab&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)&&!state.busy){const tabs=[...document.querySelectorAll('[data-os-performance-tab]')],index=tabs.indexOf(performanceTab),next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;event.preventDefault();selectPerformanceTab(tabs[next].dataset.osPerformanceTab,true);return;}
    const point=event.target.closest?.('[data-os-performance-point]');
    if(point&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)&&!state.busy){
      const index=Number(point.dataset.osPerformancePoint),last=performanceSeries().length-1,next=event.key==='Home'?0:event.key==='End'?last:Math.max(0,Math.min(last,index+(event.key==='ArrowRight'?1:-1)));
      event.preventDefault();selectPerformancePoint(next,true);return;
    }
    const appTab=event.target.closest?.('[data-os-app-tab]');
    if(appTab&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){
      const tabs=[...$('osAppDock').querySelectorAll('[data-os-app-tab]:not(:disabled)')],index=tabs.indexOf(appTab),next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;
      if(index>=0&&tabs[next]){event.preventDefault();tabs[next].focus();tabs[next].click();}return;
    }
    const serviceGrip=event.target.closest?.('[data-os-service-drag]');if(serviceGrip&&['ArrowUp','ArrowDown'].includes(event.key)){event.preventDefault();void moveService(serviceGrip.dataset.osServiceDrag,event.key==='ArrowUp'?-1:1);return;}if(event.key==='Escape'){if(state.notificationsOpen){event.preventDefault();closeNotifications(true);}if($('appView').classList.contains('os-menu-open')){event.preventDefault();drawer(false);}if(!$('osThemeMenu').classList.contains('hidden')){$('osThemeMenu').classList.add('hidden');$('osThemeToggle').setAttribute('aria-expanded','false');$('osThemeToggle').focus();}}
    if(event.key==='Enter'&&!event.isComposing&&event.target.matches?.('[data-os-start-time-input]')){event.preventDefault();addHoursStartTime(event.target.closest('form'));return;}
    const agendaTab=event.target.closest('[data-os-day],[data-os-agenda-mode],[data-os-agenda-period]');
    if(agendaTab&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)&&!state.busy){const tabs=[...agendaTab.closest('[role=tablist]').querySelectorAll('[role=tab]')],index=tabs.indexOf(agendaTab),next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;event.preventDefault();tabs[next].focus();tabs[next].click();return;}
    const row=event.target.closest('[data-os-appointment][role=button]');if(row&&(event.key==='Enter'||event.key===' ')){event.preventDefault();void showAppointmentDetail(row.dataset.osAppointment,{trigger:row});}
    if(event.key==='Tab'&&$('appView').classList.contains('os-menu-open')){const focusable=[...$('osSidebar').querySelectorAll('button:not([disabled]),select:not([disabled]),a[href]')].filter(el=>el.getClientRects().length);const first=focusable[0],last=focusable[focusable.length-1];if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}}
  }
  function onDialogCancel(event){
    event.preventDefault();
    if(state.busy)return;
    if($('osAppointmentMore')?.getAttribute('aria-expanded')==='true'){setAppointmentOptions(false,true);return;}
    closeDialog();
  }
  function sync(bridge={}){
    const oldIdentity=state.bridge.user?.email+'|'+state.bridge.user?.role,oldTenant=state.tenantId,oldReady=state.bridge.businessContextReady,oldError=businessAccessError(),oldProfile=tenant()?.workspace_profile;state.bridge={...state.bridge,...bridge};
    state.tenantId=accountTenantId();
    const nextProfile=tenant()?.workspace_profile,profileChanged=!!nextProfile&&oldProfile!==nextProfile;
    const identity=state.bridge.user?.email+'|'+state.bridge.user?.role;if(oldIdentity!==identity||(oldTenant&&oldTenant!==state.tenantId)||(oldProfile&&profileChanged)){window.OrionSubscriptionSentMessages?.clearContext();window.OrionSubscriptionAudience?.clearContext();window.OrionSubscriptionNumberCheck?.clearContext();window.OrionSubscriptionWhatsappLink?.clearContext();window.OrionSubscriptionGroupAdd?.clearContext();window.OrionSubscriptionGroupContacts?.clearContext();window.OrionSubscriptionDirectMessages?.clearContext();window.OrionSubscriptionBulkMessages?.clearContext();window.OrionSubscriptionScheduledMessages?.clearContext();window.OrionSubscriptionCampaigns?.clearContext();window.OrionSubscriptionDiagnostics?.clearContext();}if(oldIdentity!==identity||oldTenant!==state.tenantId||profileChanged){stopHomeLive();window.OrionSubscriptionDashboard?.unmount();state.workspaceProfile=nextProfile||null;clearTimeout(state.permissionExpiryTimer);state.permissionExpiryTimer=null;state.permissionExpiryConsumed=null;state.entitlements=null;state.permissionPending=null;state.permissionRead=(state.permissionRead||0)+1;state.epoch++;state.imageUploading=false;clearSiteLookups();clearTimeout(state.searchTimer);clearTimeout(state.agendaSearchTimer);state.data={};state.filters=defaultFilters();state.appShortcutDraft=null;applyAppLayout();closeNotifications();$('osNotificationsPanel')?.replaceChildren();$('osNotificationDot')?.classList.add('hidden');state.filters.agendaDay=dateKey();resetPeriod();closeDialog(true);}
    if(!state.mounted)return;renderSidebar();state.bridge.onWorkspaceProfile?.();if(oldIdentity!==identity||oldTenant!==state.tenantId||profileChanged||oldReady!==state.bridge.businessContextReady||oldError!==businessAccessError())void open(state.pendingRoute||state.route,{replace:true,force:true});
  }
  async function refreshLiveRoute(){
    if(state.mounted&&tenant()&&document.visibilityState!=='hidden')await refreshPermissions({reconcile:true});
    if(state.mounted&&homePreviewEnabled()&&state.route==='dashboard'){if(document.visibilityState!=='hidden'&&!state.busy)await loadHomePreview(context(),dateKey(),{background:true});return;}
    if(!state.mounted||!tenant()||state.busy||state.dialog||document.visibilityState==='hidden'||affiliatePanelRoute(state.route))return;
    if(document.activeElement?.matches?.('input,select,textarea,[contenteditable=true]'))return;
    const c=context();
    if(state.route==='agenda'){
      await loadAgenda(c,{catalogue:false});
      if(current(c))void loadGoogle({handleReturn:false});
    }else if(['dashboard','financeiro','desempenho'].includes(state.route)){
      await loadRoute();
    }
  }
  function refreshAccess(event){if(state.mounted&&homePreviewEnabled()&&state.route==='dashboard'&&document.visibilityState!=='hidden')void loadHomePreview(context(),dateKey(),{background:true,force:true}).catch(()=>{});if(state.mounted&&tenant()&&document.visibilityState!=='hidden')void refreshPermissions({reconcile:event?.detail?.preservePage!==true});}
  function mount(bridge){
    if(state.mounted){sync(bridge);return;}
    state.bridge=bridge||{};state.mounted=true;state.epoch++;state.load++;state.tenantId=accountTenantId();state.workspaceProfile=tenant()?.workspace_profile||null;state.filters.agendaDay=dateKey();resetPeriod();
    buildShell();if(typeof window.BroadcastChannel==='function'){try{state.permissionChannel=new BroadcastChannel('orion-plan-access');state.permissionChannel.onmessage=event=>{if(event.data?.type!=='changed'||event.data.tenantId!==state.tenantId||!tenant())return;const epoch=state.epoch,id=state.tenantId,refresh=()=>{if(state.mounted&&state.epoch===epoch&&state.tenantId===id)void refreshPermissions({reconcile:true});};if(state.permissionPending)void state.permissionPending.then(refresh);else refresh();};}catch{state.permissionChannel=null;}}state.permissionObserver=new MutationObserver(()=>applyPermissionDOM());state.permissionObserver.observe($('page-suite'),{childList:true,subtree:true});window.addEventListener('focus',refreshAccess);document.addEventListener('visibilitychange',refreshAccess);window.addEventListener('orion:plan-changed',refreshAccess);clearInterval(state.liveRefreshTimer);state.liveRefreshTimer=setInterval(()=>{void refreshLiveRoute().catch(()=>{});},30000);document.addEventListener('click',handleClick);document.addEventListener('change',handleChange);document.addEventListener('input',handleInput);document.addEventListener('focusout',handleSiteFocusOut);document.addEventListener('compositionend',handleSiteCompositionEnd);document.addEventListener('submit',submitForm);document.addEventListener('keydown',handleKeydown);document.addEventListener('pointerdown',handleServicePointerDown);document.addEventListener('pointermove',handleServicePointerMove);document.addEventListener('pointerup',handleServicePointerUp);document.addEventListener('pointercancel',clearServiceDrag);$('osDialog').addEventListener('cancel',onDialogCancel);
    state.observer=new MutationObserver(()=>applyThemeState());state.observer.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme','data-theme-preference']});
    const desired=bridge?.initialRoute||'dashboard';void open(appPages.has(desired)?desired:'dashboard');
  }
  function destroy(){disposeAffiliate();stopHomeLive();$('appView')?.classList.remove('os-dental-workspace','os-structured-workspace','os-delivery-workspace');window.OrionDentalDirectory?.unmount();window.OrionDentalClinic?.unmount?.();window.OrionSubscriptionAudience?.clearContext();window.OrionSubscriptionNumberCheck?.clearContext();window.OrionSubscriptionWhatsappLink?.clearContext();window.OrionSubscriptionGroupAdd?.clearContext();window.OrionSubscriptionGroupContacts?.clearContext();window.OrionSubscriptionDirectMessages?.clearContext();window.OrionSubscriptionBulkMessages?.clearContext();window.OrionSubscriptionScheduledMessages?.clearContext();window.OrionSubscriptionCampaigns?.clearContext();window.OrionSubscriptionDiagnostics?.clearContext();window.OrionSubscriptionSentMessages?.clearContext();window.OrionSubscriptionAudience?.unmount();window.OrionSubscriptionNumberCheck?.unmount();window.OrionSubscriptionWhatsappLink?.unmount();window.OrionSubscriptionGroupAdd?.unmount();window.OrionSubscriptionGroupContacts?.unmount();window.OrionSubscriptionDirectMessages?.unmount();window.OrionSubscriptionBulkMessages?.unmount();window.OrionSubscriptionScheduledMessages?.unmount();window.OrionSubscriptionCampaigns?.unmount();window.OrionSubscriptionDiagnostics?.unmount();window.OrionSubscriptionSentMessages?.unmount();window.OrionSubscriptionTemplates?.unmount();window.OrionSubscriptionChatbotTest?.unmount();window.OrionSubscriptionChatbot?.unmount();window.OrionSubscriptionDevices?.unmount();window.OrionSubscriptionDashboard?.unmount();window.OrionChannels?.unmount();window.OrionAutomations?.unmount();window.OrionCommunication?.unmount();window.OrionInbox?.unmount();state.mounted=false;clearInterval(state.clockTimer);clearInterval(state.liveRefreshTimer);state.epoch++;state.load++;state.busy=false;state.imageUploading=false;clearTimeout(state.searchTimer);clearTimeout(state.agendaSearchTimer);clearSiteLookups();closeDialog(true);state.data={};state.bridge={};state.tenantId='';state.workspaceProfile=null;state.filters=defaultFilters();state.appShortcutDraft=null;applyAppLayout();closeNotifications();$('osNotificationsPanel')?.replaceChildren();$('osNotificationDot')?.classList.add('hidden');clearTimeout(state.permissionExpiryTimer);state.permissionExpiryTimer=null;if(state.permissionChannel){state.permissionChannel.onmessage=null;state.permissionChannel.close();state.permissionChannel=null;}state.permissionObserver?.disconnect();state.permissionObserver=null;window.removeEventListener('focus',refreshAccess);document.removeEventListener('visibilitychange',refreshAccess);window.removeEventListener('orion:plan-changed',refreshAccess);state.entitlements=null;state.permissionPending=null;state.observer?.disconnect();state.observer=null;document.removeEventListener('click',handleClick);document.removeEventListener('change',handleChange);document.removeEventListener('input',handleInput);document.removeEventListener('focusout',handleSiteFocusOut);document.removeEventListener('compositionend',handleSiteCompositionEnd);document.removeEventListener('submit',submitForm);document.removeEventListener('keydown',handleKeydown);document.removeEventListener('pointerdown',handleServicePointerDown);document.removeEventListener('pointermove',handleServicePointerMove);document.removeEventListener('pointerup',handleServicePointerUp);document.removeEventListener('pointercancel',clearServiceDrag);clearServiceDrag();$('osDialog')?.removeEventListener('cancel',onDialogCancel);$('page-suite')?.replaceChildren();$('osNav')?.replaceChildren();$('osSidebarContext')?.replaceChildren();$('osToastRegion')?.replaceChildren();$('appView')?.classList.remove('os-menu-open','os-tablet-mode');}
  window.OrionSuite=Object.freeze({mount,sync,destroy,open,legacyOpened,workspaceProfile});
})();
