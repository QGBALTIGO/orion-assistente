/* Delivery CRM: commercial directory, reusable addresses and purchase history. */
(() => {
  'use strict';
  const pin='<svg class="os-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M19 10c0 5-7 10-7 10S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.5"/></svg>';
  const statuses={confirmed:'Reservado',dispatched:'Em rota',fulfilled:'Concluído',cancelled:'Cancelado'};
  const modes={counter:'Balcão',pickup:'Retirada',delivery:'Entrega'};
  const channels={pos:'Ponto de venda',phone:'Telefone',attendant:'Atendimento humano',storefront:'Loja pública',manual:'Painel',whatsapp:'WhatsApp'};
  function shell({ui,filters,canWrite,readOnly}){
    const {esc,icon,button,loading}=ui;
    return '<header class="os-title-row os-client-heading os-delivery-title od-crm-heading"><div><span class="os-delivery-kicker">'+icon('users')+' Clientes e CRM</span><h1>Clientes</h1><p id="osCustomersCount">Carregando clientes…</p></div><div class="os-actions">'+(canWrite()?button('Novo cliente','new-customer','','plus'):'')+'</div></header>'+readOnly+
      '<section class="os-card od-crm-toolbar"><div class="os-search os-client-search">'+icon('search')+'<input id="osCustomerSearch" type="search" placeholder="Nome, telefone ou e-mail" aria-label="Buscar clientes" maxlength="120" value="'+esc(filters.customerQuery)+'"></div><div class="od-crm-filter-row"><div class="os-pill-tabs" role="group" aria-label="Situação dos clientes">'+
      [['active','Ativos'],['inactive','Inativos'],['all','Todos']].map(([v,label])=>'<button type="button" class="os-pill-tab" aria-pressed="'+(filters.customerStatus===v)+'" data-os-customer-status="'+v+'">'+label+'</button>').join('')+'</div>'+button('Exportar','export-customers','os-outline os-small','download')+'</div></section><div id="osPageBody">'+loading('Carregando clientes…')+'</div>';
  }
  function renderList({ui,records,filters,canWrite}){
    const {esc,icon,button,badge,empty,fmtDate,dateKey,displayName,avatar,whatsapp}=ui;
    const items=records.items||[],offset=Number(records.offset??filters.customerOffset??0),total=Number(records.total||0),limit=Number(records.limit||50);
    const date=v=>v?fmtDate(dateKey(new Date(v))):'Sem compras';
    if(!items.length)return '<div class="os-card od-crm-empty">'+empty('users',filters.customerQuery?'Nenhum cliente encontrado':filters.customerStatus==='inactive'?'Nenhum cliente inativo':'Nenhum cliente cadastrado',filters.customerQuery?'Confira o nome ou telefone.':filters.customerStatus==='inactive'?'Clientes inativados serão exibidos aqui.':'Cadastre um cliente para salvar endereços e acompanhar suas compras.',canWrite()&&filters.customerStatus!=='inactive'&&!filters.customerQuery?button('Cadastrar cliente','new-customer','','plus'):'')+'</div>';
    return '<div class="od-crm-results-heading"><h2>Carteira de clientes</h2><span>'+total+' '+(total===1?'cliente':'clientes')+'</span></div><div class="od-crm-list">'+items.map(c=>{
      const name=displayName(c),link=whatsapp(c.phone),address=[c.address_neighborhood||c.neighborhood,c.address_city||c.city].filter(Boolean).join(' · '),count=Number(c.address_count||0);
      return '<article class="os-card od-crm-card"><div class="od-crm-identity"><span class="os-avatar">'+avatar(c)+'</span><div><h3>'+esc(name)+'</h3><p>'+esc(c.phone?window.OrionFields.phoneDisplay(c.phone):'Sem telefone')+'</p></div>'+badge(c.active?'active':'inactive',c.active?'Ativo':'Inativo')+'</div><div class="od-crm-address-summary">'+pin+'<div><strong>'+esc(address||(count?'Endereço cadastrado':'Sem endereço salvo'))+'</strong><small>'+esc(count?count+' '+(count===1?'endereço salvo':'endereços salvos'):'Cadastre um endereço para entrega')+'</small></div></div><div class="od-crm-card-stats"><div><small>Compras</small><strong>'+Number(c.completed||0)+'</strong></div><div><small>Última compra</small><strong>'+esc(date(c.last_purchase_at))+'</strong></div></div><div class="od-crm-card-actions"><button type="button" class="os-button os-outline" data-os-customer="'+esc(c.id)+'">'+icon('users')+'Ver ficha</button>'+
      (link?'<a class="os-button os-outline" href="'+esc(link)+'" target="_blank" rel="noopener noreferrer">'+icon('phone')+'WhatsApp</a>':'')+(canWrite()?'<button type="button" class="os-button os-ghost od-crm-toggle" data-os-customer-toggle="'+esc(c.id)+'" aria-label="'+esc((c.active?'Inativar ':'Reativar ')+name)+'" title="'+(c.active?'Inativar':'Reativar')+'">'+icon(c.active?'block':'check')+'</button>':'')+'</div></article>';
    }).join('')+'</div>'+(total>limit?'<div class="os-pagination"><span>'+esc(String(offset+1)+'–'+String(offset+items.length)+' de '+total)+'</span><div class="os-actions">'+button('Anterior','customers-prev','os-outline os-small','left',offset?'':'disabled')+button('Próxima','customers-next','os-outline os-small','chevron',offset+items.length<total?'':'disabled')+'</div></div>':'');
  }
  function addressFields(ui,record){
    const {field,selectField,checkField,icon,brazilianStates}=ui,a=record?.address||{};
    return '<div class="od-crm-address-fields">'+field('Identificação do endereço','crm_label','text',record?.label||'Casa','required maxlength="60" placeholder="Casa, trabalho..."')+
      '<div class="od-crm-cep">'+field('CEP (opcional)','crm_postal','text',a.postal_code||'','data-orion-field="postal-code" inputmode="numeric" maxlength="9" placeholder="00000-000"')+'<button type="button" class="os-button os-outline" data-crm-cep aria-label="Buscar CEP">'+icon('search')+'</button></div><p class="os-help" data-crm-cep-status aria-live="polite"></p>'+
      field('Rua / avenida','crm_street','text',a.street||'','required maxlength="160" placeholder="Nome da rua" autocomplete="address-line1"')+
      '<div class="od-crm-field-pair">'+field('Número','crm_number','text',a.number||'','required maxlength="30" placeholder="123"')+checkField('Sem número','crm_no_number',!!a.no_number)+'</div>'+
      field('Bairro','crm_neighborhood','text',a.neighborhood||'','required maxlength="120"')+'<div class="od-crm-field-pair od-crm-city">'+field('Cidade','crm_city','text',a.city||'','required maxlength="120" autocomplete="address-level2"')+
      selectField('UF','crm_state',[['','Selecione'],...brazilianStates.map(uf=>[uf,uf])],a.state||'','required')+'</div>'+
      field('Complemento / referência','crm_complement','text',a.complement||'','maxlength="160" placeholder="Portão azul, apartamento, ponto de referência"')+'</div>';
  }
  function addressPayload(v){
    const value=name=>String(v[name]||'').trim(),noNumber=v.crm_no_number==='on',postal=value('crm_postal');
    const address={postal_code:postal?window.OrionFields.postalCodeValue(postal,{required:true}):null,street:value('crm_street'),number:noNumber?null:value('crm_number')||null,no_number:noNumber,neighborhood:value('crm_neighborhood'),city:value('crm_city'),state:value('crm_state'),complement:value('crm_complement')||null};
    if(!value('crm_label')||!address.street||!address.neighborhood||!address.city||!address.state||(!noNumber&&!address.number))throw Error('Preencha identificação, rua, número, bairro, cidade e UF.');
    return {label:value('crm_label'),address};
  }
  function prepareEditor(dialog){
    dialog.classList.add('od-crm-dialog');
    const form=dialog.querySelector('form'),fieldset=form.querySelector('fieldset');
    const scroll=dialog.ownerDocument.createElement('div');scroll.className='od-crm-scroll';
    fieldset.before(scroll);scroll.append(fieldset);
    const footer=form.querySelector('.os-form-actions');footer?.classList.add('od-crm-footer');
  }
  function bindAddress({dialog,call,allowed}){
    prepareEditor(dialog);
    const form=dialog.querySelector('form'),els=form.elements,box=form.querySelector('.od-crm-address-fields');
    if(!box)return;
    const toggle=els.crm_save_address,status=box.querySelector('[data-crm-cep-status]'),lookup=box.querySelector('[data-crm-cep]');
    let sequence=0;
    const refresh=()=>{
      const enabled=!toggle||toggle.checked;
      box.hidden=!enabled;
      for(const node of box.querySelectorAll('input,select,button'))node.disabled=!enabled;
      els.crm_number.disabled=!enabled||els.crm_no_number.checked;els.crm_number.required=enabled&&!els.crm_no_number.checked;
      if(els.phone)els.phone.required=enabled;
      if(!enabled){sequence++;status.textContent='';}
    };
    toggle?.addEventListener('change',refresh);els.crm_no_number.addEventListener('change',refresh);
    lookup.addEventListener('click',async()=>{
      const stamp=++sequence;
      let postal;
      try{postal=window.OrionFields.postalCodeValue(els.crm_postal.value,{required:true});}catch(e){status.textContent=e.message;els.crm_postal.focus();return;}
      const original=els.crm_postal.value,names=['street','neighborhood','city','state'],snapshot=Object.fromEntries(names.map(n=>[n,els['crm_'+n].value]));
      lookup.disabled=true;status.textContent='Consultando CEP…';
      try{
        const found=await call('/cep/'+encodeURIComponent(postal.replace(/\D/g,'')));
        if(!allowed()||!form.isConnected||stamp!==sequence||els.crm_postal.value!==original||box.hidden)return;
        for(const n of names)if(found[n]&&els['crm_'+n].value===snapshot[n])els['crm_'+n].value=found[n];
        status.textContent='Confira o endereço e informe o número.';
      }catch(e){if(allowed()&&form.isConnected&&stamp===sequence)status.textContent=e.message||'Preencha o endereço manualmente.';}
      finally{if(form.isConnected&&stamp===sequence)lookup.disabled=box.hidden;}
    });
    refresh();
  }
  function edit(view,record=null){
    const {ui,openEditor,call,managementCall,allowed}=view,{field,textField,checkField,icon}=ui,initialId=crypto.randomUUID(),c=record||{};
    const content='<div class="od-crm-editor"><section class="od-crm-editor-section"><h3>'+icon('users')+' Dados do cliente</h3>'+
      field('Nome completo','name','text',c.name||'','required maxlength="120" autocomplete="name" placeholder="Ex.: João Silva"')+
      field('WhatsApp / telefone','phone','tel',c.phone||'','autocomplete="tel" maxlength="40"')+
      '<p class="os-help">Informe o telefone para identificar o cliente nos próximos pedidos.</p>'+
      field('E-mail (opcional)','email','email',c.email||'','maxlength="254" autocomplete="email"')+'</section>'+
      (!record?'<section class="od-crm-editor-section"><h3>'+pin+' Endereço de entrega</h3>'+checkField('Cadastrar endereço agora','crm_save_address',true,'Desative para cadastrar sem entrega.')+addressFields(ui,null)+'</section>':'')+
      '<section class="od-crm-editor-section"><h3>'+icon('info')+' Preferências e instruções</h3>'+textField('Observações (opcional)','notes',c.notes||'','maxlength="5000" rows="3" placeholder="Ex.: receber na portaria, marca preferida, melhor horário para entrega"')+'</section>'+
      (record?checkField('Cliente ativo','active',c.active!==false):'')+'</div>';
    openEditor(record?'Editar cliente':'Novo cliente',content,async(form,v,key)=>{
      const payload={name:v.name.trim(),phone:ui.phoneValue(v.phone)||null,email:v.email?.trim()||null,notes:v.notes?.trim()||null};
      if(record)return managementCall('/customers/'+encodeURIComponent(record.id),'PATCH',{...payload,active:v.active==='on',expected_version:record.version});
      if(v.crm_save_address==='on'){
        if(!payload.phone)throw Error('Informe o telefone do cliente para entrega.');
        payload.delivery_address={id:initialId,...addressPayload(v)};
      }
      return call('/crm/customers','POST',{...payload,idempotency_key:key(payload)});
    },record?'Cliente atualizado.':'Cliente cadastrado.',{label:record?'Salvar alterações':'Cadastrar cliente',bind:dialog=>bindAddress({dialog,call,allowed})});
  }
  function editAddress(view,record,entry=null){
    const {ui,call,openEditor,allowed}=view,id=entry?.id||crypto.randomUUID();
    openEditor(entry?'Editar endereço':'Novo endereço','<div class="od-crm-editor"><section class="od-crm-editor-section">'+addressFields(ui,entry)+'</section></div>',
      (form,v)=>call('/order-customers/'+encodeURIComponent(record.id)+'/addresses/'+encodeURIComponent(id),'PUT',{...addressPayload(v),expected_revision:entry?.revision||0}),
      'Endereço salvo.',{label:'Salvar endereço',bind:dialog=>bindAddress({dialog,call,allowed})});
  }
  function removeAddress(view,record,entry){
    const {ui,call,openEditor}=view;
    openEditor('Excluir endereço','<div class="od-crm-editor"><p>Excluir '+ui.esc(entry.label)+' do cadastro? Os endereços dos pedidos anteriores serão preservados.</p></div>',
      ()=>call('/order-customers/'+encodeURIComponent(record.id)+'/addresses/'+encodeURIComponent(entry.id)+'?revision='+entry.revision,'DELETE'),
      'Endereço excluído.',{label:'Excluir endereço',bind:dialog=>dialog.querySelector('button[type=submit]')?.classList.add('od-inventory-danger')});
  }
  function profile(view,record){
    const {ui,call,openProfile,canWrite,allowed}=view,{esc,icon,badge,money,fmtDate,dateKey,displayName,avatar,whatsapp}=ui,link=whatsapp(record.phone),name=displayName(record);
    openProfile('Ficha do cliente','<div id="osDeliveryCustomerProfile" class="od-crm-profile" aria-live="polite"></div>',dialog=>{
      dialog.classList.add('od-crm-profile-dialog');
      const panel=dialog.querySelector('#osDeliveryCustomerProfile'),base='/order-customers/'+encodeURIComponent(record.id)+'/profile?';
      let data=null,tab='overview',offset=0,sequence=0;
      const valid=()=>allowed()&&panel.isConnected&&dialog.open;
      const action=(label,key,symbol='',extra='')=>'<button type="button" class="os-button os-outline os-small" data-crm-action="'+key+'" '+extra+'>'+(symbol==='location'?pin:symbol?icon(symbol):'')+esc(label)+'</button>';
      const date=v=>v?fmtDate(dateKey(new Date(v))):'—';
      const row=(label,value)=>'<div class="od-crm-summary-row"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>';
      const section=(label,content)=>'<section class="od-crm-profile-section"><h3>'+esc(label)+'</h3>'+content+'</section>';
      const placeholder=label=>'<p class="os-help od-crm-placeholder">'+esc(label)+'</p>';
      function render(){
        if(!valid()||!data)return;
        const s=data.summary||{},addresses=data.addresses||[],labels=data.address_labels||addresses.map(a=>a.label);
        const head='<div class="od-crm-profile-head"><span class="os-avatar">'+avatar(record)+'</span><div><h3>'+esc(name)+'</h3><p>'+esc(record.phone?window.OrionFields.phoneDisplay(record.phone):'Sem telefone')+'</p></div>'+badge(record.active?'active':'inactive',record.active?'Ativo':'Inativo')+'</div><div class="od-crm-profile-actions">'+(canWrite()?action('Editar cadastro','edit','edit'):'')+(link?'<a class="os-button os-outline os-small" href="'+esc(link)+'" target="_blank" rel="noopener noreferrer">'+icon('phone')+'WhatsApp</a>':'')+'</div>';
        const tabs='<div class="os-pill-tabs od-crm-profile-tabs" role="group" aria-label="Seções da ficha">'+[['overview','Resumo'],['addresses','Endereços'],['orders','Histórico de pedidos']].map(([id,l])=>'<button type="button" class="os-pill-tab" aria-pressed="'+(tab===id)+'" data-crm-tab="'+id+'">'+l+'</button>').join('')+'</div>';
        let content='';
        if(tab==='overview'){
          const stats=[['Compras concluídas',Number(s.completed||0)],['Total comprado',money(s.purchased_cents||0)],['Pedidos em aberto',Number(s.open_orders||0)],['Saldo a prazo',money(s.outstanding_cents||0)]];
          content='<div class="od-crm-metrics">'+stats.map(([l,v])=>'<div class="os-card os-metric"><div class="os-metric-head"><span>'+esc(l)+'</span></div><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
            section('Comportamento de compra',row('Última compra',date(s.last_purchase_at))+row('Ticket médio',s.average_ticket_cents==null?'—':money(s.average_ticket_cents))+row('Intervalo médio',s.average_interval_days==null?'Sem histórico suficiente':String(s.average_interval_days).replace('.',',')+' dias')+row('Pedidos pelo WhatsApp',s.whatsapp_orders==null?'—':String(s.whatsapp_orders)))+
            section('Produtos mais comprados',(data.favorites||[]).length?data.favorites.map(x=>row([x.product,x.variant].filter(Boolean).join(' · '),x.quantity+' un.')).join(''):placeholder('Ainda não há compras concluídas.'))+
            section('Vasilhames com o cliente',(data.containers||[]).length?data.containers.map(x=>row(x.name,x.quantity+' un.')).join(''):placeholder('Nenhum vasilhame pendente.'))+
            section('Endereços salvos',(labels.length?placeholder(labels.join(' · ')):placeholder('Nenhum endereço salvo.'))+action('Gerenciar endereços','addresses','location'))+
            section('Preferências e instruções',placeholder(record.notes||'Nenhuma preferência registrada.'))+(record.email?section('Contato',row('E-mail',record.email)):'');
        }else if(tab==='addresses'){
          content=section('Endereços de entrega',(canWrite()&&record.active?action('Novo endereço','new-address','plus'):'')+
            (addresses.length?addresses.map(a=>{
              const v=a.address||{};
              return '<article class="od-crm-address-card"><div class="od-crm-address-title">'+pin+'<strong>'+esc(a.label)+'</strong></div><p>'+esc([v.street,v.no_number?'s/n':v.number,v.complement].filter(Boolean).join(', '))+'</p><small>'+esc([v.neighborhood,v.city,v.state,v.postal_code].filter(Boolean).join(' · '))+'</small>'+
                (canWrite()&&record.active?'<div class="od-crm-address-actions">'+action('Editar','edit-address','edit','data-address-id="'+esc(a.id)+'"')+action('Excluir','remove-address','trash','data-address-id="'+esc(a.id)+'"')+'</div>':'')+'</article>';
            }).join(''):placeholder('Nenhum endereço salvo. Cadastre para reutilizar nos próximos pedidos.'))+(!record.active?placeholder('Reative o cliente para editar os endereços.'):''));
        }else{
          content=section('Histórico de pedidos',(data.items||[]).length?data.items.map(o=>'<article class="od-crm-order"><div class="od-crm-order-head"><strong>Pedido '+esc(o.id.slice(0,8).toUpperCase())+'</strong>'+badge(o.status==='fulfilled'?'completed':o.status==='cancelled'?'cancelled':'pending',statuses[o.status]||o.status)+'</div><p class="os-help">'+esc(date(o.created_at)+' · '+(modes[o.mode]||'—')+' · '+(channels[o.sales_channel]||'Painel'))+'</p>'+
            ((o.products||[]).length?'<div class="od-crm-order-items">'+o.products.map(x=>'<span>'+esc(x.quantity+' × '+[x.product,x.variant].filter(Boolean).join(' · '))+'</span>').join('')+'</div>':'')+
            '<div class="od-crm-order-total"><strong>'+esc(money(o.total_cents))+'</strong><small>'+esc(o.receipt_status==='refunded'?'Estornado':Number(o.outstanding_cents)>0?'A receber '+money(o.outstanding_cents):o.receipt_status==='paid'?'Recebido':o.pix_state==='pending'?'Pix a conferir':'')+'</small></div></article>').join(''):placeholder('Nenhum pedido vinculado.'))+
            (data.offset||data.has_more?'<div class="os-pagination"><span>Página '+(Number(data.offset)/Number(data.limit)+1)+'</span><div class="os-actions">'+action('Anterior','previous','left',data.offset?'':'disabled')+action('Próxima','next','chevron',data.has_more?'':'disabled')+'</div></div>':'');
        }
        panel.innerHTML=head+tabs+'<div class="od-crm-profile-body">'+content+'</div>';
      }
      async function read(){
        const stamp=++sequence;panel.setAttribute('aria-busy','true');
        if(!data)panel.innerHTML=ui.loading('Carregando ficha do cliente…');
        try{const next=await call(base+ui.query({offset}));if(!valid()||sequence!==stamp)return;data=next;render();}
        catch(e){if(valid()&&sequence===stamp)panel.innerHTML='<div class="os-notice os-error"><p>'+esc(e.message||'Não foi possível consultar a ficha.')+'</p>'+action('Tentar novamente','retry','refresh')+'</div>';}
        finally{if(valid()&&sequence===stamp)panel.removeAttribute('aria-busy');}
      }
      panel.addEventListener('click',event=>{
        const tabButton=event.target.closest('[data-crm-tab]');
        if(tabButton){tab=tabButton.dataset.crmTab;render();panel.querySelector('[data-crm-tab="'+tab+'"]')?.focus({preventScroll:true});return;}
        const btn=event.target.closest('[data-crm-action]');if(!btn||!valid())return;
        const key=btn.dataset.crmAction,entry=data?.addresses?.find(a=>a.id===btn.dataset.addressId);
        if(key==='retry'){void read();return;}
        if(key==='previous'||key==='next'){offset=Math.max(0,offset+(key==='next'?1:-1)*(data.limit||25));void read();return;}
        if(key==='addresses'){tab='addresses';render();return;}
        if(!canWrite())return;
        if(key==='edit')edit(view,record);
        if(record.active&&key==='new-address')editAddress(view,record);
        if(record.active&&key==='edit-address'&&entry)editAddress(view,record,entry);
        if(record.active&&key==='remove-address'&&entry)removeAddress(view,record,entry);
      });
      void read();
    });
  }
  window.OrionDeliveryCRM=Object.freeze({shell,renderList,edit,profile});
})();
