/* Fiscal workspace. Reuses the Delivery shell, dialogs, forms and report tables. */
(function () {
  'use strict';
  const models = {'55':'NF-e', '65':'NFC-e', '57':'CT-e', '58':'MDF-e'};
  const tabs = [['drafts','Documentos'], ['incoming','Recebidos'], ['config','Configurações']];
const statuses={queued:'Aguardando transmissão',uncertain:'Situação incerta',rejected:'Rejeitado',authorized:'Autorizado em homologação',needs_review:'Revisão necessária'};
  const fiscalAdvice={'203':'Confira o credenciamento do emitente na SEFAZ MS.','207':'Confira o CNPJ no cadastro do estabelecimento.',
    '208':'Confira o CNPJ do destinatário da venda.','209':'Confira a inscrição estadual do emitente.',
    '210':'Confira a inscrição estadual do destinatário.','215':'Revise a estrutura do XML e a versão do leiaute.',
    '225':'Revise o leiaute do lote e a validação XSD.','656':'Aguarde o intervalo de consulta imposto pelo autorizador.'};
  const periods = [['today','Hoje'],['7','7 dias'],['30','30 dias'],['all','Sempre']];

  async function fileValue(input, limit) {
    const file = input.files[0];
    if (!file || file.size < 1 || file.size > limit) throw Error('Confira o arquivo e o tamanho permitido.');
    return new Promise((resolve,reject)=>{
      const reader = new FileReader();
      reader.onerror = ()=>reject(Error('Não foi possível ler o arquivo.'));
      reader.onload = ()=>resolve(String(reader.result).split(',')[1]);
      reader.readAsDataURL(file);
    });
  }

  async function mount({host,filters,call,allowed,ui,openEditor,openDetails,basePath,orderId,variant}) {
    if (!host || !allowed()) return;
    const {esc,icon,field,selectField,checkField,money,fmtDate,empty,title,loading} = ui;
    const api = (path='',method='GET',data)=>call('/fiscal'+path,method,data);
    const selected = filters.tab ?? 'drafts';
    filters.tab = tabs.some(([key])=>key===selected) ? selected : 'drafts';
    filters.period ??= '30';
    filters.offset ??= 0;
    let setup, overview, pending=0;
    const current = ()=>host.isConnected && allowed();
    const action = (id,label,style='os-outline',symbol='',attrs='')=>
      '<button type="button" class="os-button '+style+'" data-fiscal="'+id+'" '+attrs+'>'+
      (symbol?icon(symbol):'')+esc(label)+'</button>';
    const pair = (label,value)=>'<div class="os-field os-fiscal-value"><strong>'+esc(label)+'</strong><span>'+esc(value??'—')+'</span></div>';
    const info = text=>'<p class="os-help">'+esc(text)+'</p>';
    const card = (heading,body)=>'<section class="os-card"><h2>'+esc(heading)+'</h2>'+body+'</section>';
    const formGrid = content=>'<div class="os-form-grid">'+content+'</div>';
    const activeModels = ()=>Object.entries(models).filter(([key])=>setup.settings.models.includes(key));
    function metric(label,value,symbol,tone){
      return '<article class="os-card os-delivery-dashboard-metric" data-density="compact" data-tone="'+tone+'"><div class="os-delivery-dashboard-metric-label"><span class="os-square-icon">'+
        icon(symbol)+'</span><span>'+esc(label)+'</span></div><strong>'+esc(value)+'</strong></article>';
    }
    const periodBar = ()=>'<div class="odd-period-quick" role="group" aria-label="Período fiscal">'+periods.map(([key,label])=>
      '<button type="button" data-fiscal="period" data-id="'+key+'" aria-pressed="'+(filters.period===key)+'">'+label+'</button>').join('')+'</div>';
    function documentList(){
      const incoming=filters.tab==='incoming',items=incoming?overview.received:overview.drafts;
      const count=incoming?overview.received_count:overview.draft_count;
      const hasArchived=(overview.homologation_metrics||[]).some(r=>r.state==='authorized'||r.state==='cancelled');
      const buttons=incoming&&setup.configured?'<div class="os-actions">'+action('import','Importar XML','','upload')+
        (overview.received_count?action('export','Exportar XMLs','os-outline','download'):'')+'</div>':
        !incoming&&hasArchived?action('exportHml','Exportar homologação','os-outline','download'):'';
      const table=items.length?'<div class="os-table-scroll od-report-table-scroll"><table class="os-table od-report-table"><thead><tr>'+
        ['Documento',incoming?'Fornecedor':'Pedido','Valor','Situação',''].map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+
        items.map(row=>'<tr><td data-label="Documento">'+esc(models[row.model])+'</td><td data-label="'+(incoming?'Fornecedor':'Pedido')+'">'+
          esc(incoming?row.supplier:String(row.order_id).slice(0,8))+'</td><td data-label="Valor">'+money(row.total_cents)+'</td><td data-label="Situação">'+
          (incoming?(row.purchase_id?'Entrada registrada':'A conferir'):(row.cancelled_homologation?'Cancelado em homologação':row.homologation_state?esc(statuses[row.homologation_state]):'Rascunho'))+'</td><td>'+action('detail','Ver detalhes','os-outline os-small','fileCheck','data-id="'+esc(row.id)+'"')+
          (incoming&&row.environment==='1'&&!row.purchase_id?action('review','Conferir entrada','os-outline os-small','box','data-id="'+esc(row.id)+'"'):'')+
          '</td></tr>').join('')+'</tbody></table></div>':
        empty('fileCheck',incoming?'Nenhum XML recebido':'Nenhum rascunho no período',
          incoming?'Importe a NF-e enviada pelo fornecedor.':'Prepare o documento nos detalhes de um pedido.');
      const summary=overview.homologation_metrics||[];
      const reserved=summary.reduce((sum,r)=>sum+r.quantity,0);
      const names={authorized:'Autorizados',cancelled:'Cancelados',queued:'Na fila',uncertain:'Situação incerta',needs_review:'Revisão necessária',rejected:'Rejeitados'};
      const totals=summary.map(r=>metric((names[r.state]||r.state)+' · Homologação',r.quantity,'fileCheck','primary')+
        (r.state==='authorized'?metric('Valor autorizado · Homologação',money(r.total_cents),'fileCheck','revenue'):'')).join('');
      const days=setup.certificate?Math.floor((Date.parse(setup.certificate.expires_at)-Date.now())/86400000):null;
      const certNotice=days!==null&&days<=30?metric(days<0?'A1 vencido':'A1 vence em',days<0?fmtDate(setup.certificate.expires_at.slice(0,10)):days+' dias','shield','primary'):'';
      const manifest=overview.open_manifests;
      const openCount=manifest&&Number.isInteger(manifest.quantity)?metric('Manifestos abertos · Homologação',manifest.quantity,'fileCheck','primary'):'';
      const pager=count>25?'<div class="os-actions">'+action('previous','Anterior','os-outline os-small','',filters.offset?'':'disabled')+
        action('next','Próxima','os-outline os-small','',filters.offset+25<count?'':'disabled')+'</div>':'';
      return '<section class="os-card">'+periodBar()+'</section><div class="os-delivery-dashboard-metrics">'+
        metric('Rascunhos',Math.max(0,overview.draft_count-reserved),'fileCheck','primary')+metric('XMLs recebidos',overview.received_count,'download','revenue')+totals+certNotice+openCount+
        '</div><section class="os-card"><div class="os-title-row"><h2>'+(incoming?'Notas de fornecedores':'Documentos de venda')+
        '</h2>'+buttons+'</div>'+table+pager+'</section>';
    }
    function configuration(){
      const s=setup.settings, cert=setup.certificate;
      let content=card('Estabelecimento',(setup.configured?'<p><strong>'+esc(s.legal_name)+'</strong><br>'+esc(s.cnpj)+'</p>':'')+
        action('company',setup.configured?'Editar cadastro':'Configurar estabelecimento','','building'));
      if(!setup.configured)return content;
      content+=card('Documentos e credenciamento','<p>'+esc(activeModels().map(([,label])=>label).join(' · ')||'Selecione os modelos aplicáveis.')+'</p>'+
        action('models','Selecionar modelos','os-outline','fileCheck')+' <a href="https://www.sefaz.ms.gov.br/documentos-fiscais-eletronicos/" target="_blank" rel="noopener noreferrer">Consultar a SEFAZ MS</a>');
      content+=card('Certificado A1',cert?'<p>Válido até '+esc(fmtDate(String(cert.expires_at).slice(0,10)))+'</p>':
        info(setup.vault_ready?'Nenhum certificado cadastrado.':'O cofre de certificados aguarda configuração da Orion.') );
      if(setup.vault_ready || cert)content+='<div class="os-actions">'+(setup.vault_ready?action('certificate',cert?'Substituir A1':'Cadastrar A1','os-outline','shield'):'')+
        (cert?action('removeCert','Remover acesso','os-outline','shield'):'')+'</div>';
      content+=card('Séries',setup.series.map(row=>'<p>'+esc(models[row.model]+' · '+(row.environment==='2'?'Homologação':'Produção')+
        ' · Série '+row.series+' · Próximo '+row.next_number)+'</p>').join('')+(activeModels().length?action('series','Cadastrar série','os-outline','list'):info('Selecione um modelo para configurar a série.')));
      content+=card('Perfis de produtos',setup.profiles.map(p=>'<p>'+esc(p.name+' · NCM '+p.data.ncm)+'</p>').join('')+
        action('profile','Novo perfil','os-outline','box'));
      if(s.models.includes('58')){
        const last=overview.open_manifests;
        content+=card('Manifestos abertos · Homologação',last?
          info('Consulta solicitada em '+new Date(last.requested_at).toLocaleString('pt-BR'))+
          action('manifests','Ver consulta da SVRS','os-outline','fileCheck'):
          info('A primeira consulta depende do credenciamento e do A1 do estabelecimento.'));
      }
      content+=card('Classificação de IBS e CBS', '<form data-fiscal-classification>'+formGrid(
        field('cClassTrib','code','text','','required inputmode="numeric" pattern="[0-9]{6}" maxlength="6"')+
        selectField('Modelo de documento','model',[['55','NF-e'],['65','NFC-e'],['57','CT-e']])+
        field('Data da operação','effective_on','date',ui.dateKey(),'required'))+
        '<button type="submit" class="os-button os-outline">'+icon('search')+'Consultar classificação</button></form>'+
        '<div data-fiscal-classification-result role="status"></div>');
      return content+card('Homologação',info('A emissão está bloqueada. A Orion ainda precisa validar a transmissão e os eventos de cada modelo na SEFAZ MS.'));
    }
    function paint(){
      host.innerHTML=title('Fiscal','')+'<div class="os-delivery-dashboard" data-fiscal-workspace>'+
        '<div class="os-pill-tabs od-tab-strip" aria-label="Área fiscal">'+tabs.map(([id,label])=>
        '<button type="button" class="os-pill-tab" data-fiscal="tab" data-id="'+id+'" aria-pressed="'+(filters.tab===id)+'" aria-selected="'+(filters.tab===id)+'">'+label+'</button>').join('')+
        '</div>'+(filters.tab==='config'?configuration():documentList())+'</div>';
    }
    async function load(){
      const seq=++pending;
      try{
        const [a,b]=await Promise.all([api('/setup'),api('?period='+filters.period+'&offset='+filters.offset)]);
        if(!current()||seq!==pending)return;
        setup=a;overview=b;paint();
      }catch(error){
        if(current()&&seq===pending)host.innerHTML=title('Fiscal','')+'<div class="os-notice os-error" role="alert"><p>'+
          esc(error.message||'Não foi possível carregar a área fiscal.')+'</p>'+action('retry','Tentar novamente','os-outline','refresh')+'</div>';
      }
    }
    function configEditor(selection){
      const s=setup.settings;
      const personal=[['Razão social','legal_name',160],['Nome fantasia','trade_name',160],['Inscrição Estadual','ie',20],
        ['Inscrição Municipal','im',20],['CNAE','cnae',7],['CEP','cep',8],['Município','city',80],['Código IBGE','ibge',7],
        ['Logradouro','street',160],['Número','number',20],['Bairro','neighborhood',80],['Complemento','complement',100],
        ['Telefone','phone',22],['E-mail','email',180]];
      const companyFields=field('CNPJ','cnpj','text',s.cnpj,'required maxlength="18" '+(setup.configured?'readonly':''))+
        personal.map(([label,key,max])=>field(label,key,key==='email'?'email':'text',s[key]??'','maxlength="'+max+'" '+(key==='legal_name'?'required':''))).join('')+
        selectField('UF','uf',[['','Selecionar'],['MS','Mato Grosso do Sul']],s.uf==='MS'?'MS':'')+selectField('Regime tributário (CRT)','crt',
          [['','Selecionar'],['1','Simples Nacional'],['2','Simples Nacional com excesso de sublimite'],['3','Regime normal'],['4','MEI']],s.crt);
      const transport=checkField('Presta transporte para terceiros','third_party_transport',s.third_party_transport);
      const choices=Object.entries(models).map(([key,value])=>checkField(value,'model_'+key,s.models.includes(key))).join('');
      openEditor(selection?'Documentos habilitados':'Estabelecimento fiscal',formGrid(selection?transport+choices:companyFields),async (form,fields)=>{
        const next={...s};
        if(selection){
          next.third_party_transport=form.elements.third_party_transport.checked;
          next.models=Object.keys(models).filter(key=>form.elements['model_'+key].checked);
        }else {if(fields.uf!=='MS')throw Error('O piloto atende estabelecimentos em Mato Grosso do Sul. Confira a UF.');Object.assign(next,fields);}
        await api('/setup','PUT',next);
      },'Configuração fiscal salva.');
    }
    async function show(id){
      const incoming=filters.tab==='incoming',row=await api('/'+(incoming?'incoming':'drafts')+'/'+encodeURIComponent(id));
      if(!current())return;
      const items=incoming?row.details.items:row.snapshot.items;
      const heading=incoming?'NF-e recebida':row.homologation?models[row.model]+' de homologação':'Rascunho de '+models[row.model];
      const body=incoming?pair('Fornecedor',row.details.supplier)+pair('Emitente',row.issuer)+pair('Destinatário',row.recipient)+
        pair('Chave de acesso',row.access_key)+pair('Protocolo informado',row.reported_protocol)+
        pair('Consulta à SEFAZ','Pendente')+pair('Ambiente',row.environment==='1'?'Produção':'Homologação'):
        pair('Pedido',row.order_id)+pair('Origem',row.snapshot.sales_channel)+pair('Total',money(row.total_cents));
      const h=row.homologation;
      let stage='';
      if(!incoming && h){
        const events=h.events||[],cancelled=events.some(e=>e.kind==='cancel'&&e.state==='registered');
        stage=formGrid(pair('Homologação MS',cancelled?'Cancelado em homologação':statuses[h.state]||h.state)+pair('Chave de acesso',h.access_key)+
          (h.last_code?pair('Resposta da SEFAZ',h.last_code+' · '+h.reason):'')+(fiscalAdvice[h.last_code]?pair('Conferir',fiscalAdvice[h.last_code]):''));
        if(h.state==='authorized'){
          const layouts=cancelled?[['xml','XML original']]:row.model==='65'?[['xml','XML autorizado'],['58','Imprimir 58 mm'],['80','Imprimir 80 mm']]:[['xml','XML autorizado'],['a4','Abrir DANFE']];
          stage+='<div class="os-actions">'+layouts.map(([type,label])=>'<a class="os-button os-outline" rel="noopener noreferrer" target="_blank" href="'+
            esc(basePath+'/drafts/'+id+'/homologation/'+type)+'">'+esc(label)+'</a>').join('')+'</div>';
        }
      }
      if(h?.events?.length){
        const state={registered:'Registrado',uncertain:'Situação incerta',queued:'Aguardando transmissão',review:'Revisão necessária'};
        stage+=card('Eventos de homologação',h.events.map(e=>'<p><strong>'+esc((e.kind==='cancel'?'Cancelamento':'Carta de correção')+' · '+e.sequence)+'</strong><br>'+
          esc(state[e.state]||e.state)+(e.code?' · '+esc(e.code+' '+e.reason):'')+
          (e.state==='registered'?' <a download href="'+esc(basePath+'/drafts/'+id+'/events/'+e.kind+'/'+e.sequence+'.xml')+'">Baixar evento</a>':'')+'</p>').join(''));
      }
      openDetails(heading,formGrid(body)+stage+'<ul class="os-delivery-order-items">'+items.map(i=>'<li>'+esc(incoming?
        i.qCom+' '+i.uCom+' · '+i.xProd:i.quantity+' × '+i.product_name)+' '+(!incoming&&!i.fiscal_profile?' · Perfil fiscal pendente':'')+'</li>').join('')+
        '</ul>'+(incoming?'<a class="os-button os-outline" download href="'+esc(basePath+'/incoming/'+id+'/xml')+'">'+icon('download')+'Baixar XML original</a> <a class="os-button os-outline" target="_blank" rel="noopener noreferrer" href="'+esc(basePath+'/incoming/'+id+'/conference.pdf')+'">'+icon('fileCheck')+'Abrir conferência em PDF</a>':''));
    }
    function editCertificate(remove){
      const fields=field('Senha da conta Orion','password','password','','autocomplete="current-password" required')+
        (remove?'':field('Arquivo A1','file','file','','accept=".pfx,.p12" required')+
          field('Senha do certificado','passphrase','password','','autocomplete="off" required'));
      openEditor(remove?'Remover acesso ao A1':'Certificado A1',formGrid(fields),async form=>{
        const data={action:remove?'remove':'replace',password:form.elements.password.value};
        if(!remove){data.pfx=await fileValue(form.elements.file,65536);data.passphrase=form.elements.passphrase.value;}
        await api('/certificate/manage','POST',data);
      },remove?'Acesso ao certificado removido.':'Certificado salvo.');
    }
    function series(){
      openEditor('Cadastrar série',formGrid(selectField('Modelo','model',activeModels())+
        selectField('Ambiente','environment',[['2','Homologação'],['1','Produção']],'2')+
        field('Série','series','number','','min="0" max="999" required')+
        field('Próximo número','next_number','number','','min="1" max="999999999" required'))+
        info('Na migração de emissor, confira o próximo número com a contabilidade.'),async (_form,fields)=>{
          const data={...fields};data.series=Number(data.series);data.next_number=Number(data.next_number);
          await api('/series','POST',data);
        },'Série cadastrada.');
    }
    function createProfile(){
      const fields=[['Perfil','name',100],['NCM','ncm',8],['CEST','cest',7],['GTIN','gtin',14],
        ['Código ANP','anp',9],['Origem da mercadoria (0 a 8)','origin',1],['Unidade comercial','unit',6],['Unidade tributável','tax_unit',6]];
      openEditor('Perfil de produto',formGrid(fields.map(([label,key,max])=>field(label,key,'text','','maxlength="'+max+'" '+
        (['name','ncm','origin','unit','tax_unit'].includes(key)?'required':''))).join('')),async (_form,fields)=>{
          await api('/profiles','POST',fields);
        },'Perfil fiscal cadastrado.');
    }
    async function reviewPurchase(id){
      const doc=await api('/incoming/'+encodeURIComponent(id));
      if(doc.purchase_id)return openDetails('Entrada registrada',pair('Compra',doc.purchase_id));
      if(doc.environment!=='1')throw Error('XML de homologação não movimenta estoque nem financeiro.');
      const lines=doc.details.items;
      if(!lines.length||lines.length>60)throw Error('A conferência integrada aceita até 60 itens por compra.');
      const [vendors,initial]=await Promise.all([
        call('/suppliers?active_only=true&search='+encodeURIComponent(doc.issuer)),
        call('/catalog?offset=0')
      ]);
      const vendorOptions=vendors.items.filter(v=>v.active&&v.cnpj===doc.issuer).map(v=>[v.id,v.name]);
      if(!vendorOptions.length)throw Error('Cadastre um fornecedor ativo com o CNPJ '+doc.issuer+' em Produtos e estoque.');
      const options=items=>items.filter(v=>v.product_active!==false&&v.variant_active!==false).map(v=>[v.variant_id,[v.name,v.variant_name,v.sku].filter(Boolean).join(' · ')]);
      const productOptions=options(initial.items);
      const selectProduct=(line,index)=>selectField((index+1)+'. '+line.xProd+' · '+line.qCom+' '+line.uCom,
        'item_'+index,[['','Selecionar produto'],...productOptions]);
      const fields=selectField('Fornecedor','supplier_id',vendorOptions)+
        field('Buscar produtos no catálogo','catalog_search','search','','maxlength="120"')+
        '<p data-review-feedback class="os-help" aria-live="polite"></p>'+
        lines.map(selectProduct).join('')+selectField('Condição financeira','payment',[
          ['due','A pagar'],['cash','Pago em dinheiro'],['pix','Pago por Pix'],['debit_card','Pago no débito'],
          ['credit_card','Pago no crédito'],['bank_transfer','Pago por transferência'],['other','Pago por outro meio']])+
        field('Vencimento','due_on','date',ui.dateKey())+
        checkField('Conferi fisicamente os itens e autorizo a entrada no estoque e o lançamento financeiro.','counted',false);
      openEditor('Conferir entrada de mercadorias',info('Total da NF-e: '+money(doc.details.total_cents))+formGrid(fields),
        async(form,values)=>{
          const items=lines.map((_,i)=>({line:i+1,variant_id:values['item_'+i]}));
          if(items.some(i=>!i.variant_id))throw Error('Selecione um produto para cada item da NF-e.');
          if(!form.elements.counted.checked)throw Error('Confirme o recebimento físico dos itens.');
          if(values.payment==='due'&&!values.due_on)throw Error('Informe o vencimento.');
          await api('/incoming/'+encodeURIComponent(id)+'/purchase','POST',{items,supplier_id:values.supplier_id,
            counted:true,due_on:values.payment==='due'?values.due_on:null,payment_method:values.payment==='due'?null:values.payment});
        },'Entrada registrada no estoque e no financeiro.',{label:'Registrar entrada',bind:dialog=>{
          const form=dialog.querySelector('form'),query=form.elements.catalog_search,feedback=form.querySelector('[data-review-feedback]');
          let generation=0,timer;
          form.elements.payment.onchange=()=>{form.elements.due_on.disabled=form.elements.payment.value!=='due';};
          query.addEventListener('input',()=>{
            const request=++generation;clearTimeout(timer);
            timer=setTimeout(async()=>{
              try{
                const matches=await call('/catalog?search='+encodeURIComponent(query.value.trim())+'&offset=0');
                if(!form.isConnected||generation!==request)return;
                const candidates=options(matches.items);
                for(let i=0;i<lines.length;i++){
                  const select=form.elements['item_'+i],selected=select.value,previous=select.selectedOptions[0]?.textContent;
                  const choices=new Map([['','Selecionar produto'],...(selected?[[selected,previous]]:[]),...candidates]);
                  select.replaceChildren(...Array.from(choices,([value,label])=>new Option(label,value,false,value===selected)));
                }
                feedback.textContent=candidates.length?'':'Nenhum produto encontrado para esta busca.';
              }catch(e){if(form.isConnected&&generation===request)feedback.textContent=e.message;}
            },250);
          });
        }});
    }
    async function handle(event){
      const control=event.target.closest('[data-fiscal]');
      if(!control||!host.contains(control)||!current())return;
      const id=control.dataset.id,op=control.dataset.fiscal;
      if(op==='retry')return load();
      if(!setup)return;
      if(op==='tab'){filters.tab=id;filters.offset=0;return load();}
      if(op==='period'){filters.period=id;filters.offset=0;return load();}
      if(op==='previous'||op==='next'){filters.offset=Math.max(0,filters.offset+(op==='next'?25:-25));return load();}
      if(op==='company'||op==='models')return configEditor(op==='models');
      if(op==='series')return series();
      if(op==='profile')return createProfile();
      if(op==='certificate'||op==='removeCert')return editCertificate(op==='removeCert');
      if(op==='detail')return show(id);
      if(op==='manifests'){
        const last=await api('/open-manifests');
        if(!current())return;
        const summary=Number.isInteger(last.quantity)?pair('Manifestos abertos',last.quantity):
          info('A quantidade de manifestos está pendente de confirmação.');
        const details=(last.documents||[]).map(entry=>formGrid(pair('Chave de acesso',entry.access_key)+pair('Protocolo',entry.protocol))).join('');
        return openDetails('Consulta de MDF-e em homologação',summary+pair('Solicitada em',new Date(last.requested_at).toLocaleString('pt-BR'))+
          (last.code?pair('Código da SVRS',last.code):'')+details);
      }
      if(op==='review')return reviewPurchase(id);
      if(op==='import')return openEditor('Importar NF-e',field('XML do fornecedor','xmlfile','file','','accept=".xml,application/xml,text/xml" required')+
        info('Até 512 KiB. O arquivo ficará disponível para conferência.'),async form=>{
          await api('/incoming','POST',{xml:await fileValue(form.elements.xmlfile,524288)});
        },'XML recebido para conferência.',{label:'Importar'});
      if(op==='export'||op==='exportHml'){
        const homologation=op==='exportHml',collection=homologation?'homologation':'received';
        return openEditor(homologation?'Exportar documentos e eventos de homologação':'Exportar XMLs recebidos',formGrid(field('De','start','date',ui.dateKey(),'required')+
        field('Até','end','date',ui.dateKey(),'required')),async (_form,f)=>{
          const days=(Date.parse(f.end)-Date.parse(f.start))/86400000;
          if(!Number.isFinite(days)||days<0||days>30)throw Error('Selecione até 31 dias.');
          const url=basePath+'/accounting/'+collection+'.zip?'+new URLSearchParams({start:f.start,end:f.end});
          const response=await fetch(url,{credentials:'same-origin'});
          if(!response.ok){const msg=await response.json().catch(()=>({}));throw Error(msg.detail||'Falha na exportação.');}
          const obj=URL.createObjectURL(await response.blob()),link=document.createElement('a');
          link.href=obj;link.download=(homologation?'homologacao':'recebidos')+'-'+f.start+'-'+f.end+'.zip';link.click();setTimeout(()=>URL.revokeObjectURL(obj),30000);
        },'Arquivo contábil preparado.',{label:'Exportar'});
      }
    }
    host.onsubmit=async event=>{
      const form=event.target;
      if(!form.matches('[data-fiscal-classification]'))return;
      event.preventDefault();
      const out=host.querySelector('[data-fiscal-classification-result]'),submit=form.querySelector('[type=submit]');
      const fields=Object.fromEntries(new FormData(form));
      submit.disabled=true;out.textContent='Consultando…';
      try{
        const found=await api('/classification','POST',fields);
        if(!out.isConnected)return;
        out.innerHTML=found.matches.length?found.matches.map(r=>'<p><strong>'+esc('CST '+r.cst+' · '+found.code)+'</strong><br>'+
          esc(r.description)+'</p>').join('')+info('Base da Receita Federal '+found.database_version):
          info('Sem classificação vigente para este código, modelo e data.');
      }catch(error){out.textContent=error.message||'Falha ao consultar a classificação.';}
      finally{submit.disabled=false;}
    };
    host.onclick=event=>{void handle(event).catch(error=>{if(current())openDetails('Fiscal','<p role="alert">'+esc(error.message)+'</p>');});};
    host.innerHTML=title('Fiscal','')+loading('Carregando documentos fiscais…');
    await load();
    if(!current()||!setup)return;
    if(orderId || variant){
      if(!setup.configured){filters.tab='config';paint();return configEditor(false);}
      if(variant){
        if(!setup.profiles.length){filters.tab='config';paint();return createProfile();}
        return openEditor('Dados fiscais do produto',selectField('Perfil tributário','profile_id',setup.profiles.map(p=>[p.id,p.name])),
          async (_form,fields)=>{await api('/variants/'+encodeURIComponent(variant),'PUT',fields);},'Produto vinculado ao perfil fiscal.');
      }
      const readiness=await api('/orders/'+encodeURIComponent(orderId)+'/readiness');
      if(readiness.existing_draft){filters.tab='documents';return show(readiness.existing_draft.id);}
      const allowed=new Map(readiness.models.filter(item=>item.can_prepare).map(item=>[item.model,item]));
      const options=activeModels().filter(([key])=>allowed.has(key));
      if(!options.length){
        const pending=readiness.models.flatMap(item=>item.blockers.map(block=>models[item.model]+': '+block.message));
        return openDetails('Preparação fiscal','<p role="alert">Este pedido ainda não está pronto para a revisão fiscal.</p><ul>'+pending.map(item=>'<li>'+esc(item)+'</li>').join('')+'</ul>');
      }
      const status=readiness.models.map(item=>'<li><strong>'+esc(models[item.model])+'</strong> · '+
        esc(item.can_prepare?'pronto para preparar':item.blockers.map(block=>block.message).join(' '))+'</li>').join('');
      openEditor('Preparar documento fiscal',selectField('Modelo para a operação','model',options)+
        '<ul class="os-fiscal-readiness">'+status+'</ul>'+info('O rascunho preserva os itens e valores. A tributação da operação continua sujeita à revisão responsável antes da assinatura.'),
        async (_form,fields)=>{await api('/orders/'+encodeURIComponent(orderId)+'/draft','POST',fields);},'Rascunho fiscal preparado.',{label:'Preparar rascunho'});
    }
  }
  window.OrionFiscal=Object.freeze({mount});
})();
