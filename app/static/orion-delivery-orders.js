/* Manual orders and delivery dispatch in the Orion management workspace. */
(function () {
  'use strict';

  const statusLabels={confirmed:'Reservado',dispatched:'Em rota',fulfilled:'Concluído',cancelled:'Cancelado'};
  const modes=[['counter','Balcão'],['pickup','Retirada'],['delivery','Entrega']];
  const payments=[['','Selecione'],['cash','Dinheiro'],['pix','Pix confirmado'],['debit_card','Cartão de débito'],['credit_card','Cartão de crédito']];
  const storefrontPaymentLabels={cash:'Dinheiro',debit_card:'Cartão de débito',credit_card:'Cartão de crédito',pix:'Pix na entrega'};
  const intakeChannels=[['pos','Ponto de venda'],['phone','Telefone'],['attendant','Atendimento humano']];
  const salesChannels={...Object.fromEntries(intakeChannels),storefront:'Loja pública',manual:'Painel',whatsapp:'WhatsApp'};
  function paymentInstructions(order,money) {
    const method=order.tender_preference||order.storefront?.payment_preference;
    const change=order.change_for_cents??order.storefront?.change_for_cents;
    if (!method) return '';
    return '<p>Preferência de pagamento: '+storefrontPaymentLabels[method]+
      (['debit_card','credit_card'].includes(method)&&order.mode==='delivery'?' · Levar maquininha':'')+'</p>'+
      (method==='cash'&&change!=null?'<p>Troco para '+money(change)+' · Troco previsto '+money(change-order.total_cents)+'</p>':'');
  }
  const creditStatuses=[['all','Todos'],['pending','Pendentes'],['overdue','Em atraso'],['paid','Recebidos']];
  const command = (button,label,action,symbol,extra='') => button(label,action,'os-outline os-small',symbol,extra);
  const code = order => order.id.slice(0,8).toUpperCase();
  const modeLabel = order => modes.find(([key])=>key===order.mode)?.[1];
  const picture = (item,esc) => window.OrionDeliveryEditor?.picture(item.image_url,esc)||'';

  const orderDateTime=(value,{fmtDate,dateKey,timeLabel})=>fmtDate(dateKey(new Date(value)))+' '+timeLabel(value);
  const statusBadge=(state,badge)=>badge(state==='fulfilled'?'completed':['confirmed','dispatched'].includes(state)?'pending':state,statusLabels[state]);
  const orderAttribute=(name,id,esc)=>'data-delivery-'+name+'="'+esc(id)+'"';
  const orderError=(error,esc)=>'<div class="os-notice os-error" role="alert"><p>'+esc(error.message || 'Não foi possível concluir a ação.')+'</p></div>';

  function openOrderEditor({call,current,ui,openEditor,deliveryOnly=false,onCreated,repeat=null}) {
    const {esc,icon,loading,field,moneyField,selectField,checkField,button,money,query,brazilianStates,requestKey,localISO}=ui;
    const containerUi=window.OrionDeliveryOrderContainers;
    const itemAttr=(name,id)=>orderAttribute(name,id,esc);
    const err=error=>orderError(error,esc);
    const cart=new Map();
    let customer=null, estimate=null, customerSaving=false;
    let packaging, policy;
    const smallAction=(label,action,symbol,extra='')=>'<button type="button" class="odo-icon-action" data-os-action="'+action+'" aria-label="'+esc(label)+'" title="'+esc(label)+'" '+extra+'>'+icon(symbol)+'</button>';
    const searchRow=(label,name,placeholder,action,actionLabel)=>'<div class="odo-search-row">'+
      field(label,name,'search','','maxlength="120" autocomplete="off" placeholder="'+esc(placeholder)+'"')+
      smallAction(actionLabel,action,'search')+'</div>';
    const thumb=item=>picture(item,esc)||'<span class="odo-item-icon" aria-hidden="true">'+icon('box')+'</span>';
    const fixedPrice=item=>item.price_kind==='fixed'&&Number.isSafeInteger(item.unit_price_cents)?item.unit_price_cents:null;
    const addressFields='<fieldset data-delivery-address hidden disabled class="os-form odo-section odo-address">'+
      '<legend>Endereço de entrega</legend>'+
      '<div class="os-actions hidden" data-delivery-previous-control hidden>'+
      command(button,'Usar último endereço','delivery-use-address','left')+
      command(button,'Endereços do cliente','delivery-address-book','users')+'</div>'+
      '<div class="os-form hidden" data-delivery-address-book hidden>'+
      selectField('Endereço salvo','saved_address',[['','Novo endereço']],'')+
      field('Identificação do endereço','address_label','text','','maxlength="60" placeholder="Casa ou Trabalho"')+
      '<div class="os-actions">'+command(button,'Salvar endereço','delivery-address-save','check')+
      command(button,'Excluir endereço','delivery-address-remove','trash')+'</div></div>'+
      '<p data-delivery-address-status class="os-help" aria-live="polite"></p><div class="os-form-grid odo-address-grid">'+
      '<div class="odo-wide odo-search-row">'+field('CEP','address_postal','text','','data-orion-field="postal-code" inputmode="numeric" autocomplete="postal-code" placeholder="00000-000"')+
      smallAction('Buscar CEP','delivery-lookup-cep','search')+'</div>'+
      '<div class="odo-wide">'+field('Rua','address_street','text','','required maxlength="160"')+'</div>'+
      '<div class="odo-number-field">'+field('Número','address_number','text','','required maxlength="30"')+checkField('Sem número','address_no_number')+'</div>'+
      field('Bairro','address_neighborhood','text','','required maxlength="120"')+
      field('Cidade','address_city','text','','required maxlength="120"')+
      selectField('UF','address_state',[['','Selecione'],...brazilianStates.map(state=>[state,state])],'','required')+
      '<div class="odo-wide">'+field('Complemento ou referência','address_complement','text','','maxlength="160"')+'</div>'+
      moneyField('Taxa de entrega','delivery_fee','text',window.OrionFields.moneyDisplay(0))+
      '<div class="hidden odo-wide" data-delivery-schedule-box hidden>'+
      field('Agendar para','delivery_schedule','datetime-local','','aria-describedby="osDeliveryScheduleHint"')+
      '<p id="osDeliveryScheduleHint" class="os-help">Horário da empresa</p></div>'+
      '</div></fieldset>';
    const quickCustomer='<fieldset data-delivery-quick-customer hidden disabled class="os-form hidden odo-quick-customer">'+
      '<legend>Novo cliente</legend><div class="os-form-grid">'+
      field('Nome do cliente','new_customer_name','text','','maxlength="120"')+
      field('Telefone do cliente','customer_phone','tel','','maxlength="40"')+'</div>'+
      '<div data-delivery-customer-feedback aria-live="polite"></div><div class="os-actions">'+
      command(button,'Salvar cliente','delivery-save-customer','check')+'</div></fieldset>';
    const content='<section class="odo-section odo-mode">'+
      selectField('Tipo de pedido','mode',deliveryOnly?modes.slice(2):modes,repeat?.mode||(deliveryOnly?'delivery':'counter'))+'</section>'+
      '<div class="odo-layout"><div class="odo-main"><section class="odo-section odo-products"><div class="odo-section-head"><h3>Produtos</h3><span data-delivery-item-count class="odo-muted">0 itens</span></div>'+
      searchRow('Buscar produto','product_search','Nome ou código do produto','delivery-choose-items','Buscar produtos')+
      '<div class="odo-search-results" data-delivery-product-results aria-live="polite"></div>'+
      '<div data-delivery-cart class="odo-cart"></div></section>'+
      (containerUi?.fields()||'')+'</div><div class="odo-side">'+
      '<section class="odo-section odo-customer"><div class="odo-section-head"><div><h3>Cliente</h3><span data-delivery-customer-requirement class="odo-muted">Opcional no balcão</span></div>'+
      '<button type="button" class="odo-text-action" data-os-action="delivery-new-customer" aria-expanded="false">'+icon('userPlus')+'<span>Novo cliente</span></button></div>'+
      '<div data-delivery-customer class="odo-selected-customer" hidden aria-live="polite"></div>'+
      searchRow('Buscar cliente','customer_search','Nome ou telefone','delivery-choose-customer','Buscar clientes')+
      '<div class="odo-search-results" data-delivery-customer-results aria-live="polite"></div>'+quickCustomer+'</section>'+
      addressFields+
      '<section class="odo-section odo-payment"><h3>Pagamento</h3>'+
      selectField('Forma combinada','tender_preference',[['','A combinar'],...Object.entries(storefrontPaymentLabels)],'')+
      '<div hidden data-delivery-cash-change>'+moneyField('Troco para','cash_change','text','')+'</div></section>'+
      '<details class="os-more-fields odo-more"><summary>'+icon('info')+'<span class="os-disclosure-label">Mais informações</span></summary><div class="os-disclosure-body os-form-grid">'+
      selectField('Origem do pedido','intake_channel',[['','Painel'],...intakeChannels],'')+
      field('Observação do pedido','operator_note','text','','maxlength="300" placeholder="Ex.: entregar na portaria"')+'</div></details></div></div>'+
      '<section class="odo-total"><div class="odo-total-head"><div><span>Total do pedido</span><strong data-delivery-total-value>—</strong></div>'+
      '<button type="button" class="odo-text-action" data-os-action="delivery-estimate">'+icon('refresh')+'<span>Conferir total</span></button></div>'+
      '<div data-delivery-estimate aria-live="polite"></div></section>';
    const items=()=>[...cart].map(([id,item])=>({variant_id:id,quantity:window.OrionFields.parseDecimal(item.quantity,{required:true,scale:0,min:1,max:1000})}));
    const estimateInput=form=>{
      const mode=form.elements.mode.value;
      const base={mode,items:items(),delivery_fee_cents:0};
      if(mode!=='delivery')return base;
      const values=form.elements, [day,time]=(values.delivery_schedule.value||'').split('T');
      return {...base,delivery_fee_cents:policy?.coverage_mode==='areas'?0:
        window.OrionFields.parseMoney(values.delivery_fee.value,{required:true,min:0,max:1000000000}),
        address:{postal_code:window.OrionFields.postalCodeValue(values.address_postal.value),
          street:values.address_street.value,number:values.address_no_number.checked?null:values.address_number.value||null,
          no_number:values.address_no_number.checked,neighborhood:values.address_neighborhood.value,
          city:values.address_city.value,state:values.address_state.value,complement:values.address_complement.value||null},
        scheduled_at:day?localISO(day,time):null};
    };
    openEditor(repeat?'Repetir pedido':'Novo pedido',content,async(form,values,key)=>{
      if (customerSaving) throw Error('Aguarde o cadastro do cliente.');
      const quoted=estimateInput(form);
      if (quoted.mode!=='counter'&&!customer) throw Error('Selecione um cliente para a retirada ou entrega.');
      if (!estimate||estimate.key!==JSON.stringify(quoted)) throw Error('Confira o total antes de confirmar o pedido.');
      const payload={...quoted,customer_id:customer?.id||null,estimate_version:estimate.version,
        container_plan:packaging?.collect(quoted.items,customer?.id)||[]};
      if (values.intake_channel) payload.intake_channel=values.intake_channel;
      if (values.tender_preference) payload.tender_preference=values.tender_preference;
      if (values.operator_note?.trim()) payload.operator_note=values.operator_note.trim();
      if (values.tender_preference==='cash'&&values.cash_change) {
        const change=window.OrionFields.parseMoney(values.cash_change,{min:0,max:1000000000});
        if(change) {
          if(change<estimate.total)throw Error('O valor para troco deve cobrir o total do pedido.');
          payload.change_for_cents=change;
        }
      }
      const saved=await call('/orders','POST',{...payload,idempotency_key:key(payload)});
      if (saved?.status!=='confirmed') throw Error('Não foi possível confirmar a reserva.');
      onCreated?.();
    },'Pedido reservado.',{label:'Confirmar pedido',bind:dialog=>{
      const form=dialog.querySelector('form'), productMatches=form.querySelector('[data-delivery-product-results]'), customerMatches=form.querySelector('[data-delivery-customer-results]');
      const quote=form.querySelector('[data-delivery-estimate]'), basket=form.querySelector('[data-delivery-cart]');
      const productSearch=form.elements.product_search,customerSearch=form.elements.customer_search;
      const confirm=form.querySelector('button[type=submit]'),totalValue=form.querySelector('[data-delivery-total-value]');
      const quoteButton=form.querySelector('[data-os-action="delivery-estimate"]');
      const count=form.querySelector('[data-delivery-item-count]');
      const formBody=form.querySelector('fieldset'), actions=form.querySelector('.os-form-actions');
      dialog.classList.add('os-delivery-order-editor');
      form.classList.add('odo-form');formBody.classList.add('odo-body');
      const scrollBody=document.createElement('div');scrollBody.className='odo-scroll';
      formBody.before(scrollBody);scrollBody.append(formBody);
      const footer=document.createElement('div');footer.className='odo-footer';
      actions.before(footer);footer.append(form.querySelector('.odo-total'),actions);
      const newCustomerButton=form.querySelector('[data-os-action="delivery-new-customer"]');
      let quoteTimer=0,searchTimer=0,quotePending=null;
      const customerInfo=form.querySelector('[data-delivery-customer]');
      const addressBox=form.querySelector('[data-delivery-address]');
      const previous=form.querySelector('[data-delivery-previous-control]');
      const addressStatus=form.querySelector('[data-delivery-address-status]');
      const book=form.querySelector('[data-delivery-address-book]');
      const bookChoice=form.elements.saved_address, labelField=form.elements.address_label;
      const removeAddress=book.querySelector('[data-os-action="delivery-address-remove"]');
      let savedAddresses=[], bookVersion=0, unsavedId, deletionPending=false;
      const quick=form.querySelector('[data-delivery-quick-customer]');
      const feedback=form.querySelector('[data-delivery-customer-feedback]');
      const addressNames=['street','number','neighborhood','city','state','complement'];
      let products=[], customers=[], searchVersion=0, quoteVersion=0, addressVersion=0, addressOwner=null;
      const dialogActive = () => current()&&dialog.open&&form.isConnected;
      function refreshConfirmation(){
        const needsCustomer=form.elements.mode.value!=='counter'&&!customer;
        if(form.getAttribute('aria-busy')!=='true')confirm.disabled=!estimate||needsCustomer||customerSaving;
        quoteButton.hidden=!cart.size||!!estimate||!!quotePending||(form.elements.mode.value==='delivery'&&!addressReady());
        quoteButton.disabled=!cart.size||!!quotePending;
      }
      function quoteHint(){
        if(!cart.size)return 'Adicione produtos para calcular o total.';
        if(form.elements.mode.value==='delivery'&&!addressReady())return 'Complete o endereço para calcular a entrega.';
        if(form.elements.mode.value!=='counter'&&!customer)return 'Selecione o cliente para confirmar o pedido.';
        return 'O total é conferido com os preços e o estoque atuais.';
      }
      function addressReady(){
        const v=form.elements;
        return ['street','neighborhood','city','state'].every(key=>v['address_'+key].value.trim())&&
          (v.address_no_number.checked||v.address_number.value.trim());
      }
      function invalidate(){
        quoteVersion++;estimate=null;quotePending=null;clearTimeout(quoteTimer);
        totalValue.textContent='—';quote.textContent=quoteHint();refreshConfirmation();
        if(cart.size&&(form.elements.mode.value!=='delivery'||addressReady())){
          quoteTimer=setTimeout(()=>{if(dialogActive())void requestEstimate(false);},280);
        }
      }
      async function requestEstimate(manual){
        clearTimeout(quoteTimer);
        let input;
        try {input=estimateInput(form);}catch(error){if(manual)quote.innerHTML=err(error);return;}
        if(!input.items.length||input.mode==='delivery'&&!addressReady()){if(manual)quote.textContent=quoteHint();return;}
        const key=JSON.stringify(input);
        if(estimate?.key===key||quotePending===key)return;
        const sequence=++quoteVersion,latest=()=>dialogActive()&&sequence===quoteVersion;
        estimate=null;quotePending=key;totalValue.textContent='—';refreshConfirmation();
        quote.textContent='Calculando total…';
        try{
          const result=await call('/orders/estimate','POST',input);
          if(!latest())return;
          if(!result.confirmation_requirements_met)throw Error('Confira o preço e o estoque dos itens selecionados.');
          estimate={version:result.estimate_version,total:result.total_cents,key};
          totalValue.textContent=money(result.total_cents);
          quote.innerHTML='<span class="odo-sr-only">Total</span>'+
            (input.mode==='delivery'?'<span>Produtos '+esc(money(result.subtotal_cents))+' · Entrega '+esc(money(result.delivery_fee_cents))+'</span>':'<span>Preço e estoque conferidos.</span>')+
            (result.eta_minutes?'<span>Prazo estimado: '+esc(String(result.eta_minutes))+' min.</span>':'')+
            (input.mode!=='counter'&&!customer?'<span>Selecione o cliente para confirmar.</span>':'');
        }catch(error){if(latest())quote.innerHTML=err(error);}
        finally{if(latest()){quotePending=null;refreshConfirmation();}}
      }
      packaging=containerUi?.bind(form,{call,ui,current:dialogActive});
      const scheduleBox=form.querySelector('[data-delivery-schedule-box]');
      function resetAddressBook() {
        bookVersion++;
        book.hidden=true;
        book.classList.add('hidden');
        savedAddresses=[];
        bookChoice.replaceChildren(new Option('Novo endereço',''));
        labelField.value='';
        unsavedId=null;
        deletionPending=false;
        removeAddress.hidden=true;
      }
      function selectBookEntry(row) {
        unsavedId=null;
        deletionPending=false;
        removeAddress.hidden=!row;
        labelField.value=row?.label||'';
        addressStatus.textContent='';
        if (row) fillAddress(row.address);
      }
      function fillAddress(address) {
        addressVersion++;
        addressOwner=customer?.id;
        form.elements.address_postal.value=address.postal_code||'';
        for (const name of addressNames) form.elements['address_'+name].value=address[name]||'';
        form.elements.address_no_number.checked=!!address.no_number;
        updateAddress();
        invalidate();
        window.OrionFields.refresh(addressBox);
        addressStatus.textContent='Confira o endereço antes de confirmar.';
      }
      function updateAddress() {
        addressBox.hidden=addressBox.disabled=form.elements.mode.value!=='delivery';
        addressBox.classList.toggle('hidden',addressBox.hidden);
        form.querySelector('[data-delivery-customer-requirement]').textContent=form.elements.mode.value==='counter'?'Opcional no balcão':'Obrigatório para este pedido';
        previous.hidden=!customer;
        previous.classList.toggle('hidden',previous.hidden);
        form.elements.address_number.disabled=form.elements.address_no_number.checked;
        form.elements.delivery_fee.readOnly=policy?.coverage_mode==='areas';
        scheduleBox.hidden=!policy?.scheduling_enabled;
        scheduleBox.classList.toggle('hidden',scheduleBox.hidden);
        form.elements.delivery_schedule.disabled=scheduleBox.hidden;
      }
      function setCustomer(next) {
        if (customer?.id!==next?.id) {
          addressVersion++;
          resetAddressBook();
        }
        if ((customer||addressOwner)&&customer?.id!==next?.id) {
          addressOwner=null;
          form.elements.address_postal.value='';
          for (const name of addressNames) form.elements['address_'+name].value='';
          form.elements.address_no_number.checked=false;
        }
        customer=next;
        customerInfo.hidden=!customer;
        customerInfo.innerHTML=customer?'<span class="odo-item-icon">'+icon('users')+'</span><div class="odo-customer-copy"><strong>Cliente: '+esc(customer.name)+'</strong>'+
          (customer.whatsapp_e164?'<small>'+esc(customer.whatsapp_e164)+'</small>':'')+'</div>'+smallAction('Remover cliente','delivery-clear-customer','close'):'';
        addressStatus.textContent='';
        invalidate();
        updateAddress();
      }
      function toggleQuick(show) {
        quick.hidden=quick.disabled=!show;
        quick.classList.toggle('hidden',!show);
        newCustomerButton.setAttribute('aria-expanded',String(show));
        if(show){searchVersion++;clearTimeout(searchTimer);customerMatches.replaceChildren();form.elements.new_customer_name.focus();}
      }
      function showCart() {
        count.textContent=cart.size+' '+(cart.size===1?'item':'itens');
        basket.innerHTML=cart.size?Array.from(cart,([id,row])=>
          '<div class="odo-cart-row"><div class="odo-cart-copy">'+thumb(row)+'<div><strong>'+esc(row.label)+'</strong>'+
          (row.price!=null?'<small>'+esc(money(row.price))+' / un.</small>':'')+'</div></div>'+
          '<div class="odo-cart-controls"><div class="odo-stepper">'+
          '<button type="button" data-os-action="delivery-quantity-minus" '+itemAttr('match',id)+' aria-label="Diminuir quantidade">−</button>'+
          '<input type="number" inputmode="numeric" name="qty-'+esc(id)+'" aria-label="'+esc('Quantidade de '+row.label)+'" required min="1" max="1000" step="1" value="'+esc(row.quantity)+'" '+itemAttr('quantity',id)+'>'+
          '<button type="button" data-os-action="delivery-quantity-plus" '+itemAttr('match',id)+' aria-label="Aumentar quantidade">+</button></div>'+
          smallAction('Remover '+row.label,'delivery-remove-item','close',itemAttr('match',id))+'</div></div>').join(''):
          '<div class="odo-cart-empty">'+icon('box')+'<span>Nenhum produto adicionado</span></div>';
        window.OrionFields.refresh(basket);
        packaging?.render(cart);
      }
      async function search(kind,manual=false){
        clearTimeout(searchTimer);
        const isProduct=kind==='product',target=isProduct?productMatches:customerMatches;
        const input=isProduct?productSearch:customerSearch,value=input.value.trim(),sequence=++searchVersion;
        const latest=()=>dialogActive()&&sequence===searchVersion;
        (isProduct?customerMatches:productMatches).replaceChildren();
        if(!isProduct&&value.length<2){target.textContent=manual?'Digite ao menos dois caracteres para buscar.':'';return;}
        target.innerHTML=loading('Buscando…');
        try{
          if(isProduct){
            const mode=form.elements.mode.value;
            const result=await call('/catalog?'+query({state:'active',sale_mode:mode,search:value}));
            if(!latest()||mode!==form.elements.mode.value)return;
            products=result.items||[];
            target.innerHTML=products.length?'<div class="odo-result-list">'+products.map(item=>{
              const label=item.name+' · '+item.variant_name,price=fixedPrice(item);
              return '<button type="button" class="odo-result-row" data-os-action="delivery-add-item" '+itemAttr('match',item.variant_id)+' aria-label="'+esc(label)+'">'+thumb(item)+
                '<span class="odo-result-copy"><strong>'+esc(item.name)+'</strong><small>'+esc(item.variant_name)+(price!=null?' · '+esc(money(price)):'')+'</small></span>'+
                '<span class="odo-result-add">'+icon('plus')+'</span></button>';
            }).join('')+'</div>':'<p class="os-help">Nenhum produto encontrado.</p>';
            if(result.has_more)target.insertAdjacentHTML('beforeend','<p class="os-help">Refine a busca para ver outros produtos.</p>');
          }else{
            const result=await call('/order-customers?'+query({search:value}));
            if(!latest())return;
            customers=result.items||[];
            target.innerHTML=customers.length?'<div class="odo-result-list">'+customers.map(c=>
              '<button type="button" class="odo-result-row" data-os-action="delivery-pick-customer" '+itemAttr('match',c.id)+' aria-label="'+esc([c.name,c.whatsapp_e164].filter(Boolean).join(' · '))+'">'+
              '<span class="odo-item-icon">'+icon('users')+'</span><span class="odo-result-copy"><strong>'+esc(c.name)+'</strong>'+
              (c.whatsapp_e164?'<small>'+esc(c.whatsapp_e164)+'</small>':'')+'</span>'+icon('chevron')+'</button>').join('')+'</div>':'<p class="os-help">Nenhum cliente encontrado.</p>';
          }
        }catch(error){if(latest())target.innerHTML=err(error);}
      }
      if (repeat) {
        for (const item of repeat.items) {
          cart.set(item.variant_id,{quantity:item.quantity,label:item.product_name+' · '+item.variant_name,image_url:item.image_url});
        }
        if (repeat.customer_id) setCustomer({id:repeat.customer_id,name:repeat.customer_name||'Cliente do pedido'});
      }
      showCart();
      updateAddress();invalidate();
      void call('/logistics').then(value=>{
        if(!dialogActive())return;
        policy=value;
        updateAddress();invalidate();
      }).catch(()=>{});
      form.addEventListener('change',event=>{
        if (event.target.name==='tender_preference') {
          const hide=event.target.value!=='cash';
          form.querySelector('[data-delivery-cash-change]').hidden=hide;
          if(hide)form.elements.cash_change.value='';
        }
        if (event.target.name==='mode') {addressVersion++;searchVersion++;clearTimeout(searchTimer);resetAddressBook();updateAddress();invalidate();products=[];productMatches.replaceChildren();customerMatches.replaceChildren();}
        if (event.target===bookChoice) {bookVersion++;selectBookEntry(savedAddresses.find(row=>row.id===bookChoice.value));}
        if (event.target.name==='address_no_number') {addressVersion++;updateAddress();invalidate();}
      });
      form.addEventListener('keydown',event=>{
        if(event.key==='Enter'&&[productSearch,customerSearch].includes(event.target)){
          event.preventDefault();void search(event.target===productSearch?'product':'customer',true);
        }
      });
      form.addEventListener('input',event=>{
        if([productSearch,customerSearch].includes(event.target)){
          const isProduct=event.target===productSearch;
          searchVersion++;clearTimeout(searchTimer);
          (isProduct?productMatches:customerMatches).replaceChildren();
          if(event.target.value.trim().length>=2)searchTimer=setTimeout(()=>{if(dialogActive())void search(isProduct?'product':'customer');},240);
          return;
        }
        if (event.target.name?.startsWith('address_')) {addressVersion++;addressStatus.textContent='';invalidate();}
        if (['delivery_fee','delivery_schedule'].includes(event.target.name)) invalidate();
        const id=event.target.dataset.deliveryQuantity;
        if (!id||!cart.has(id)) return;
        cart.get(id).quantity=event.target.value;
        invalidate();
        packaging?.render(cart);
      });
      form.addEventListener('click',async event=>{
        const node=event.target.closest('button'), action=node?.dataset.osAction;
        if (!action?.startsWith('delivery-')||!current()) return;
        event.stopPropagation();
        const id=node.dataset.deliveryMatch;
        if(action==='delivery-quantity-minus'||action==='delivery-quantity-plus'){
          const row=cart.get(id);if(!row)return;
          const qty=Math.max(1,Math.min(1000,(Number(row.quantity)||1)+(action.endsWith('plus')?1:-1)));
          row.quantity=String(qty);const input=basket.querySelector('[data-delivery-quantity="'+id+'"]');if(input)input.value=qty;
          invalidate();packaging?.render(cart);return;
        }
        if (action==='delivery-remove-item') {cart.delete(id);showCart();invalidate();return;}
        if (action==='delivery-add-item') {
          const item=products.find(p=>p.variant_id===id);
          if (!item||(!cart.has(id)&&cart.size>=30)) return;
          cart.set(id,{label:item.name+' · '+item.variant_name,quantity:String(Math.min(1000,(Number(cart.get(id)?.quantity)||0)+1)),
            price:fixedPrice(item),image_url:item.image_url,exchange_container_id:item.exchange_container_id,exchange_container_name:item.exchange_container_name});
          searchVersion++;clearTimeout(searchTimer);productMatches.replaceChildren();productSearch.value='';
          showCart();invalidate();return;
        }
        if (action==='delivery-pick-customer') {
          setCustomer(customers.find(c=>c.id===id)||null);
          searchVersion++;clearTimeout(searchTimer);customerMatches.replaceChildren();customerSearch.value='';toggleQuick(false);return;
        }
        if(action==='delivery-clear-customer'){setCustomer(null);return;}
        if (action==='delivery-new-customer') {toggleQuick(quick.hidden);return;}
        if (action==='delivery-save-customer'&&!customerSaving) {
          feedback.replaceChildren();
          try {
            const name=form.elements.new_customer_name.value.trim();
            if (!name) throw Error('Informe o nome do cliente.');
            const phone=window.OrionFields.phoneValue(form.elements.customer_phone.value,{allowInternational:true})||null;
            const input={name,phone};
            customerSaving=node.disabled=true;refreshConfirmation();
            feedback.innerHTML=loading('Salvando cliente…');
            const created=await call('/order-customers','POST',{...input,idempotency_key:requestKey(form,input)});
            if (!dialogActive()) return;
            if (!created?.id) throw Error('Confira o cadastro antes de repetir.');
            setCustomer(created);
            feedback.replaceChildren();
            form.elements.new_customer_name.value=form.elements.customer_phone.value='';
            toggleQuick(false);
          } catch (error) {if (dialogActive()) feedback.innerHTML=err(error);}
          finally {customerSaving=node.disabled=false;refreshConfirmation();}
          return;
        }
        if (action==='delivery-use-address'&&customer) {
          const selected=customer.id;
          const version=++addressVersion;
          node.disabled=true;
          addressStatus.textContent='Buscando o endereço…';
          try {
            const result=await call('/order-customers/'+encodeURIComponent(selected)+'/previous-address');
            if (!dialogActive()||selected!==customer?.id||addressVersion!==version) return;
            const address=result.address;
            if (address) {resetAddressBook();fillAddress(address);}
            addressStatus.textContent=address?'Confira o endereço antes de confirmar.':'Nenhum endereço de entrega concluída.';
          } catch (error) {if (dialogActive()&&selected===customer?.id&&addressVersion===version) addressStatus.textContent=error.message;}
          finally {node.disabled=false;}
          return;
        }
        if (['delivery-address-book','delivery-address-save','delivery-address-remove'].includes(action)&&customer) {
          const owner=customer.id, path='/order-customers/'+encodeURIComponent(owner)+'/addresses';
          const version=++bookVersion;
          const active=()=>dialogActive()&&customer?.id===owner&&version===bookVersion;
          const row=savedAddresses.find(entry=>entry.id===bookChoice.value);
          if (action==='delivery-address-book'&&!book.hidden) {resetAddressBook();return;}
          node.disabled=true;
          try {
            if (action==='delivery-address-book') {
              const result=await call(path);
              if (!active()) return;
              savedAddresses=result.items;
              bookChoice.replaceChildren(new Option('Novo endereço',''),...savedAddresses.map(entry=>new Option(entry.label,entry.id)));
              book.hidden=false;
              book.classList.remove('hidden');
              selectBookEntry(null);
              bookChoice.focus();
            } else if (action==='delivery-address-save') {
              const inputVersion=addressVersion;
              const v=form.elements;
              if (!labelField.value.trim()) {labelField.focus();throw Error('Informe um nome para o endereço.');}
              const address={postal_code:window.OrionFields.postalCodeValue(v.address_postal.value),no_number:v.address_no_number.checked};
              for (const name of addressNames) address[name]=v['address_'+name].value.trim()||null;
              if (address.no_number) address.number=null;
              if (!address.street||!address.city||!address.state||!address.neighborhood||!(address.number||address.no_number))
                throw Error('Preencha rua, número, bairro, cidade e UF antes de salvar.');
              unsavedId ||= crypto.randomUUID();
              const saved=await call(path+'/'+encodeURIComponent(row?.id||unsavedId),'PUT',
                {label:labelField.value.trim(),address,expected_revision:row?.revision||0});
              if (!active()) return;
              savedAddresses=savedAddresses.filter(entry=>entry.id!==saved.id).concat(saved);
              bookChoice.replaceChildren(new Option('Novo endereço',''),...savedAddresses.map(entry=>new Option(entry.label,entry.id)));
              bookChoice.value=saved.id;
              if (inputVersion===addressVersion) selectBookEntry(saved);
              else {removeAddress.hidden=false;deletionPending=false;}
              addressStatus.textContent='Endereço salvo no cadastro do cliente.';
            } else if (row) {
              if (!deletionPending) {deletionPending=true;addressStatus.textContent='Para confirmar a exclusão de '+row.label+', toque em Excluir endereço novamente.';return;}
              await call(path+'/'+encodeURIComponent(row.id)+'?revision='+row.revision,'DELETE');
              if (!active()) return;
              savedAddresses=savedAddresses.filter(entry=>entry.id!==row.id);
              bookChoice.selectedOptions[0]?.remove();
              bookChoice.value='';
              selectBookEntry(null);
              addressStatus.textContent='Endereço excluído do cadastro.';
            }
          } catch(error) {if(active())addressStatus.textContent=error.message;}
          finally {node.disabled=false;}
          return;
        }
        if (action==='delivery-lookup-cep') {
          let cep;
          try {cep=window.OrionFields.postalCodeValue(form.elements.address_postal.value,{required:true});}
          catch(error) {addressStatus.textContent=error.message;return;}
          if (!cep) {addressStatus.textContent='Informe o CEP com oito dígitos.';return;}
          const version=++addressVersion;
          node.disabled=true;
          addressStatus.textContent='Consultando CEP…';
          try {
            const address=await call('/cep/'+encodeURIComponent(cep));
            if (!dialogActive()||addressVersion!==version) return;
            for (const name of ['street','neighborhood','city','state']) {
              if (address[name]) form.elements['address_'+name].value=address[name];
            }
            addressOwner=null;
            invalidate();
            window.OrionFields.refresh(addressBox);
            addressStatus.textContent='Confira o endereço e informe o número.';
          } catch(error) {if(dialogActive()&&addressVersion===version) addressStatus.textContent=error.message;}
          finally {node.disabled=false;}
          return;
        }
        if(action==='delivery-estimate'){await requestEstimate(true);return;}
        if(action==='delivery-choose-items'||action==='delivery-choose-customer'){
          await search(action==='delivery-choose-items'?'product':'customer',true);
        }
      });
    }});
  }

  async function showOrderDetail({id,call,current,openDetails,ui}) {
    const {esc,money,badge}=ui;
    const containerUi=window.OrionDeliveryOrderContainers;
    const when=value=>orderDateTime(value,ui);
    try {
      const result=await call('/orders/'+encodeURIComponent(id));
      if (!current()) return;
      const address=result.address;
      const addressText=address?'<div class="os-card"><h3>Entrega</h3><p>'+esc([
        address.street+(address.number?', '+address.number:' (sem número)'),address.neighborhood,address.city+' - '+address.state,
        address.postal_code,address.complement,
      ].filter(Boolean).join(' · '))+'</p><p>Taxa '+money(result.delivery_fee_cents)+'</p>'+
      (result.scheduled_at?'<p>Agendado para '+esc(when(result.scheduled_at))+'</p>':'')+
      (result.courier_name?'<p>Entregador: '+esc(result.courier_name)+'</p>':'')+'</div>':'';
      const sourceText=result.storefront?'<p>'+esc(result.sales_channel==='whatsapp'?'Pedido pelo WhatsApp':'Pedido pela loja')+' · '+esc(result.storefront.customer_name||'')+' · '+
        esc(result.storefront.contact_e164||'')+'</p>':'<p>Origem: '+esc(salesChannels[result.sales_channel]||'Painel')+'</p>';
      const note=result.storefront?.buyer_note||result.operator_note;
      const contact=result.storefront?.contact_e164;
      const chat=typeof contact==='string'&&/^\+[1-9][0-9]{7,14}$/.test(contact)?
        '<div class="os-actions os-delivery-contact"><a class="os-button os-outline" href="https://wa.me/'+esc(contact.slice(1))+
        '" target="_blank" rel="noopener noreferrer">'+ui.icon('phone')+'Abrir conversa no WhatsApp</a></div>':'';
      openDetails('Pedido '+code({id}),'<div class="os-delivery-detail-summary">'+statusBadge(result.status,badge)+'<strong>'+money(result.total_cents)+'</strong></div>'+
        sourceText+chat+(ui.fiscalEnabled?.()?'<div class="os-actions">'+ui.button('Documento fiscal','delivery-fiscal-order','os-outline os-small','fileCheck','data-order="'+esc(id)+'"')+'</div>':'')+paymentInstructions(result,money)+(note?'<p>Observação: '+esc(note)+'</p>':'')+addressText+
        '<ul class="os-delivery-order-items">'+result.items.map(item=>
        '<li>'+picture(item,esc)+esc(item.quantity+' × '+item.product_name+' · '+item.variant_name)+' · '+money(item.total_cents)+'</li>').join('')+
        '</ul>'+(containerUi?.summary(result.container_plan,ui)||'')+'<h3>Histórico</h3><ul>'+result.history.map(event=>
          '<li>'+esc((({received:'Recebimento registrado',partially_received:'Recebimento parcial',returned:'Devolução registrada',
            delivery_rescheduled:'Entrega reagendada',delivery_recipient_absent:'Cliente ausente',
            whatsapp_late_review:'Mensagem atrasada no WhatsApp. Confira a solicitação do cliente.'})[event.action]||
            statusLabels[event.action]||event.action)+' · '+when(event.created_at))+
            (event.action==='whatsapp_late_review'&&event.details?.customer_message?'<p>'+esc(event.details.customer_message)+'</p>':'')+
            (event.details?.tenders?.length?'<ul>'+event.details.tenders.map(t=>'<li>'+esc(payments.find(([key])=>key===t.method)?.[1]||t.method)+' · '+money(t.amount_cents)+'</li>').join('')+'</ul>':'')+
            '</li>').join('')+'</ul>');
    } catch(error) {if (current()) openDetails('Pedido '+code({id}),orderError(error,esc));}
  }

  async function salesReport({host,filters,call,allowed,ui,presentation,exportPath}) {
    const {esc,loading,selectField,money,fmtDate,dateKey,timeLabel,query}=ui;
    if(!host||!allowed())return;
    const defaults={start:'',end:'',mode:'all',state:'all',receipt:'all',channel:'all'};
    for(const [key,value] of Object.entries(defaults))filters[key]??=value;
    filters.offset??=0;
    const options=(offset=false)=>query({...Object.fromEntries(Object.keys(defaults).map(key=>[key,filters[key]])),...(offset?{offset:filters.offset}:{})});
    const paymentsByStatus={pending:'A receber',paid:'Recebido',refunded:'Estornado',cancelled:'Cancelado'};
    host.innerHTML='<div class="od-report-heading"><h2>Relatório de vendas</h2><p>Pedidos criados no período</p></div>'+
      presentation.filterForm({id:'osDeliverySalesFilters',label:'Filtrar vendas',values:filters,dated:true,
        fields:selectField('Atendimento','mode',[['all','Todos'],...modes],filters.mode)+
        selectField('Origem','channel',[['all','Todas'],...Object.entries(salesChannels)],filters.channel)+
        selectField('Status','state',[['all','Todos'],...Object.entries(statusLabels)],filters.state)+
        selectField('Recebimento','receipt',[['all','Todos'],['paid','Recebidos'],['pending','A receber'],['refunded','Estornados'],['none','Sem recebimento']],filters.receipt)})+
      '<div class="od-report-results" data-delivery-report aria-live="polite"></div>';
    window.OrionFields.refresh(host);
    const form=host.querySelector('form'),panel=host.querySelector('[data-delivery-report]');
    const valid=()=>allowed()&&host.isConnected;
    const controls=presentation.bindFilters(form,filters,{dated:true,defaults,valid,read});
    let version=0,result;
    async function read(){
      const attempt=++version,current=()=>valid()&&attempt===version,sent={start:filters.start,end:filters.end};
      result=null;panel.setAttribute('aria-busy','true');panel.innerHTML=loading('Carregando vendas…');
      try{
        const data=await call('/reports/sales?'+options(true));
        if(!current())return;
        result=data;controls.sync(data.period,sent);
        const {offset,limit,summary}=data,csv=exportPath+'?'+options();
        const metrics=presentation.metrics([
          {label:'Pedidos',value:Number(summary.orders).toLocaleString('pt-BR'),symbol:'deliveryReceipt'},
          {label:'Cancelados',value:Number(summary.cancelled).toLocaleString('pt-BR'),symbol:'close',tone:'warning'},
          {label:'Recebido',value:money(summary.paid_cents),symbol:'wallet',tone:'revenue'},
          {label:'A receber',value:money(summary.pending_cents),symbol:'clock',tone:'primary'}]);
        const columns=['Pedido','Data','Cliente','Atendimento','Origem','Status','Recebimento','Total'];
        const rows=data.items.map(order=>[code(order),fmtDate(dateKey(new Date(order.created_at)))+' '+timeLabel(order.created_at),
          order.customer_name||'Venda avulsa',modeLabel(order),salesChannels[order.sales_channel]||'Painel',statusLabels[order.status],
          paymentsByStatus[order.receipt_status]||'Sem recebimento',money(order.total_cents)].map(esc));
        panel.innerHTML=metrics+presentation.result({heading:'Vendas',items:data.items,columns,rows,csv,offset,limit,hasMore:data.has_more,prev:'delivery-report-prev',next:'delivery-report-next'});
      }catch(error){if(current())panel.innerHTML=presentation.failure(error);}
      finally{if(current())panel.removeAttribute('aria-busy');}
    }
    panel.addEventListener('click',event=>{
      const target=event.target.closest('button');if(!target||!valid())return;
      if(target.hasAttribute('data-report-retry')){void read();return;}
      const action=target.dataset.osAction;
      if(!['delivery-report-prev','delivery-report-next'].includes(action)||!result||target.disabled)return;
      event.stopPropagation();filters.offset=Math.max(0,result.offset+(action==='delivery-report-next'?result.limit:-result.limit));void read();
    });
    await read();
  }

  async function mount({host,filters,call,allowed,canWrite,canManagePolicy=()=>false,ui,openDetails,openEditor,deliveryOnly=false,creditOnly=false}) {
    if (!host || !allowed()) return;
    const {esc,loading,empty,field,moneyField,selectField,textField,checkField,button,title,money,badge,fmtDate,dateKey,query,metric,routeButton,localISO}=ui;
    const containerUi=window.OrionDeliveryOrderContainers;
    filters.search ??= '';
    filters.state ??= 'all';
    filters.start ??= '';
    filters.end ??= '';
    filters.offset ??= 0;
    let data, stamp=0, lanes={};
    const boardEnabled=!creditOnly&&!deliveryOnly;
    filters.orderView??='list';
    filters.channel=filters.channel||'all';
    const offsets=filters.boardOffsets??={};
    const current = () => allowed() && host.isConnected;
    const when=value=>orderDateTime(value,ui);
    const itemAttr=(name,id)=>orderAttribute(name,id,esc);
    const err=error=>orderError(error,esc);

    host.innerHTML=title(creditOnly?'Vendas a prazo':deliveryOnly?'Entregas':'Pedidos',
      creditOnly?'Controle os vencimentos e os recebimentos confirmados.':deliveryOnly?'Organize os despachos e acompanhe suas entregas.':'Gerencie os pedidos de balcão, retirada, loja e WhatsApp.',
      creditOnly?routeButton('Ver pedidos','pedidos-delivery','os-outline os-small','deliveryReceipt'):
      canWrite()?button('Novo pedido','delivery-new-order','','plus'):'')+
      '<form id="osDeliveryOrderFilters" class="os-filter-row od-compact-filters'+(boardEnabled?' od-orders-filters':'')+'">'+
      '<div class="od-search-line">'+field('Buscar','search','search',filters.search,'maxlength="120" placeholder="Número ou cliente"')+
      (boardEnabled?'<span class="od-search-icon" aria-hidden="true">'+ui.icon('search')+'</span>':
        '<button type="submit" class="os-button os-outline">'+ui.icon('search')+'Filtrar</button>')+'</div>'+
      '<details class="od-advanced"'+(filters.advancedOpen||filters.state!=='all'||filters.channel!=='all'||filters.start||filters.end?' open':'')+'><summary><svg class="os-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false" data-delivery-filter-icon><path d="M3 5h18M6 12h12M10 19h4"/></svg><span>'+ (boardEnabled?'Filtros':'Filtros e visualização') +'</span>'+ui.icon('chevron')+'</summary><div class="od-advanced-grid">'+
      (boardEnabled?'<div class="od-order-view">'+selectField('Visualização','orderView',[['list','Lista'],['board','Kanban']],filters.orderView)+'</div><div class="od-filter-pair">':'')+
      selectField('Status','state',creditOnly?creditStatuses:[['all','Todos'],...Object.entries(statusLabels)],filters.state)+
      (creditOnly?'':selectField('Origem','channel',[['all','Todas'],...Object.entries(salesChannels)],filters.channel))+
      (boardEnabled?'</div><div class="od-filter-pair od-filter-dates">':'')+
      (creditOnly?'':field(deliveryOnly?'Entrega de':'De','start','date',filters.start)+
        field(deliveryOnly?'Entrega até':'Até','end','date',filters.end))+
      (boardEnabled?'</div>':'')+
      '</div><div class="od-filter-footer"><button type="button" class="os-button os-ghost" data-os-action="delivery-order-clear">Limpar filtros</button><button type="submit" class="os-button">Aplicar filtros</button></div></details></form>'+
      '<div id="osDeliveryOrderList" aria-live="polite"></div>';
    window.OrionFields.refresh(host);
    const list=host.querySelector('#osDeliveryOrderList');
    const form=host.querySelector('#osDeliveryOrderFilters');
    const advanced=form.querySelector('.od-advanced');
    advanced.addEventListener('toggle',()=>{filters.advancedOpen=advanced.open;});
    let searchTimer;
    if(boardEnabled){
      const input=form.elements.search;
      const applySearch=()=>{
        clearTimeout(searchTimer);
        if(!current()||input.value===filters.search)return;
        filters.search=input.value;filters.offset=0;
        for(const lane of Object.keys(offsets))delete offsets[lane];
        void load();
      };
      input.addEventListener('input',()=>{
        clearTimeout(searchTimer);
        searchTimer=setTimeout(applySearch,280);
      });
      input.addEventListener('keydown',event=>{
        if(event.key==='Enter'&&!event.isComposing){event.preventDefault();applySearch();}
      });
    }

    function orderCard(order) {
      const actions = itemAttr('order',order.id);
      let controls='',secondary='';
      const details=command(button,'Detalhes','delivery-order-detail','list',actions);
      const primary=(label,action,symbol)=>button(label,action,'os-small od-order-primary',symbol,actions);
      if (canWrite()&&['confirmed','dispatched'].includes(order.status)) {
        controls+=order.mode==='delivery'&&order.status==='confirmed'
          ?(order.assignment_status==='reserved'?command(button,'Liberar reserva','delivery-order-withdraw','close',actions):order.assignment_status==='offered'?command(button,'Retirar solicitação','delivery-order-withdraw','close',actions):
            primary('Despachar','delivery-order-dispatch','deliveryTruck'))
          :order.pix_state==='pending'?'':primary('Concluir','delivery-order-fulfill','check');
        if(order.pix_state==='pending'&&canManagePolicy()){
          if(controls)secondary+=command(button,'Conferir Pix','delivery-order-pix','wallet',actions);
          else controls+=primary('Conferir Pix','delivery-order-pix','wallet');
        }
        if(order.mode==='delivery'&&canManagePolicy())secondary+=command(button,'Link de rastreamento','delivery-order-tracking','external',actions)+command(button,'Ponto de entrega','delivery-order-destination','pin',actions);
        if(order.mode==='delivery')secondary+=order.status==='dispatched'
          ?command(button,'Cliente ausente','delivery-order-absent','users',actions)
          :command(button,'Reagendar','delivery-order-reschedule','calendar',actions);
        secondary+=button('Cancelar pedido','delivery-order-cancel','os-ghost os-small','close',actions);
      }
      const pending=order.receipt_status==='pending';
      const late=pending&&order.payment_due_date<dateKey();
      if (canWrite()&&order.payment_due_date&&pending) {
        controls+=primary('Registrar recebimento','delivery-order-settle','wallet');
      }
      if (canWrite()&&order.status==='fulfilled'&&!creditOnly) {
        secondary+=button('Registrar devolução','delivery-order-return','os-ghost os-small','left',actions);
      }
      if (canWrite()&&!creditOnly) secondary+=button('Repetir pedido','delivery-order-repeat','os-ghost os-small','plus',actions);
      const resolution=order.receipt_status==='refunded'?'Estornado':order.receipt_status==='cancelled'?'Recebimento cancelado':'';
      const payment=(order.payment_due_date?'<p class="os-help">Vencimento '+fmtDate(order.payment_due_date)+'</p>':'')+
        (resolution?badge('cancelled',resolution):order.payment_due_date?
          badge(pending?(late?'expired':'pending'):'paid',pending?(late?'Em atraso':'A receber'):'Recebido'):'');
      const channel=order.sales_channel||'manual';
      return '<article class="os-card os-item-card os-delivery-order-card" data-order-channel="'+esc(channel)+'"><div class="os-delivery-order-head">'+
        '<div class="od-order-identity"><span class="os-square-icon">'+ui.icon(order.mode==='delivery'?'deliveryTruck':'deliveryReceipt')+'</span><div><p class="os-delivery-order-code">Pedido '+esc(code(order))+'</p><h3>'+esc(order.customer_name||'Venda avulsa')+'</h3></div></div>'+
        statusBadge(order.status,badge)+(order.has_delayed_customer_message?badge('pending','Mensagem atrasada no WhatsApp'):'')+'</div><div class="os-delivery-order-meta"><span class="os-delivery-channel" data-channel="'+esc(channel)+'">'+
        ui.icon(channel==='whatsapp'?'phone':channel==='storefront'?'deliveryStorefront':'deliveryReceipt')+esc(salesChannels[channel]||'Painel')+'</span>'+
        '<span>'+esc(modeLabel(order)||'')+'</span><span>'+esc(when(order.created_at))+'</span></div>'+
        (order.pix_state&&order.status!=='cancelled'?'<p>'+ (order.pix_state==='confirmed'?'Pix conferido pelo proprietário':'Pix aguardando conferência')+'</p>':'')+
        (order.courier_name||order.assignment_status==='reserved'&&order.assignment_courier_name?'<p class="os-help">Entregador: '+esc(order.courier_name||order.assignment_courier_name)+'</p>':'')+
        (['offered','reserved','arrived','refused','expired'].includes(order.assignment_status)?'<p class="os-help">'+
          esc(({offered:'Aguardando aceite',reserved:'Separado · aguardando conferência da carga',arrived:'Entregador no endereço',refused:'Solicitação recusada',expired:'Prazo de aceite encerrado'})[order.assignment_status])+'</p>':'')+
        (order.scheduled_at?'<p class="os-help">Agendado para '+esc(when(order.scheduled_at))+'</p>':'')+
        '<div class="os-delivery-order-value"><span>Total do pedido</span><strong>'+money(order.total_cents)+'</strong></div>'+
        payment+(pending?'<p class="os-help">Saldo a receber '+money(order.outstanding_cents??order.total_cents)+'</p>':'')+
        '<div class="os-actions os-delivery-order-actions">'+controls+details+'</div>'+
        (secondary?'<details class="os-delivery-extra-actions"><summary>Mais ações</summary><div class="os-actions">'+secondary+'</div></details>':'')+'</article>';
    }

    function boardColumn(state,result) {
      return '<section class="os-delivery-board-lane" aria-labelledby="deliveryLane-'+state+'">'+
        '<h2 id="deliveryLane-'+state+'">'+esc(statusLabels[state])+'</h2>'+
        (result.items.length?result.items.map(orderCard).join(''):'<p class="os-help">Nenhum pedido.</p>')+
        (result.offset||result.has_more?'<div class="os-actions">'+
          button('Anterior','delivery-board-prev','os-outline os-small','left','data-order-lane="'+state+'" '+(result.offset?'':'disabled'))+
          button('Próxima','delivery-board-next','os-outline os-small','chevron','data-order-lane="'+state+'" '+(result.has_more?'':'disabled'))+
          '</div>':'')+'</section>';
    }

    async function load() {
      const sequence=++stamp;
      if (!list.firstChild) list.innerHTML=loading('Carregando pedidos…');
      list.setAttribute('aria-busy','true');
      try {
        const {search,state,start,end,offset,channel}=filters;
        if(boardEnabled&&filters.orderView==='board'){
          const states=state==='all'?Object.keys(statusLabels):[state];
          const pages=await Promise.all(states.map(lane=>call('/orders?'+query({search,state:lane,start,end,channel,mode:'all',offset:offsets[lane]||0}))));
          if(!current()||sequence!==stamp)return;
          lanes=Object.fromEntries(states.map((lane,i)=>[lane,pages[i]]));
          data={items:pages.flatMap(page=>page.items)};
          list.innerHTML='<div class="os-delivery-board">'+states.map(lane=>boardColumn(lane,lanes[lane])).join('')+'</div>';
          return;
        }
        const suffix=creditOnly?'/credit?'+query({search:filters.search,status:filters.state,offset:filters.offset}):
          '/orders?'+query({search,state,start,end,offset,channel,include_summary:true,mode:deliveryOnly?'delivery':'all',by_delivery_date:deliveryOnly||null});
        const response=await call(suffix);
        if (!current()||sequence!==stamp) return;
        data=response;
        let html=data.items.length?'<div class="od-results-label"><h2>'+ (creditOnly?'Recebimentos':deliveryOnly?'Lista de entregas':'Lista de pedidos')+'</h2><span>'+esc(String(data.items.length))+' nesta página</span></div><div class="od-order-list">'+data.items.map(orderCard).join('')+'</div>':
          '<div class="os-card">'+empty(creditOnly?'deliveryDeferred':deliveryOnly?'deliveryTruck':'deliveryReceipt',creditOnly?'Nenhuma venda a prazo encontrada':deliveryOnly?'Nenhuma entrega encontrada':'Nenhum pedido encontrado',
            creditOnly?'Confira os filtros de cliente e vencimento.':'Confira o filtro ou registre um novo pedido.')+'</div>';
        if(creditOnly) html='<div class="os-metrics">'+metric('A receber',money(data.summary.open_cents),'wallet')+
          metric('Em atraso',money(data.summary.overdue_cents),'clock')+'</div>'+html;
        else if(data.summary)html='<div class="os-delivery-list-summary" aria-label="Resumo dos resultados">'+
          metric(deliveryOnly?'Entregas':'Pedidos',data.summary.orders,'deliveryReceipt')+
          metric('Via WhatsApp',data.summary.whatsapp,'phone')+
          metric(deliveryOnly?'A despachar':'Reservados',data.summary.confirmed,'clock')+
          metric('Em rota',data.summary.dispatched,'deliveryTruck')+
          metric('Concluídos',data.summary.fulfilled,'check')+
          metric('Cancelados',data.summary.cancelled,'close')+'</div>'+html;
        if (data.offset>0||data.has_more) html+='<div class="os-pagination"><span>Página '+(data.offset/data.limit+1)+'</span><div class="os-actions">'+
          command(button,'Anterior','delivery-order-prev','left',data.offset?'':'disabled')+
          command(button,'Próxima','delivery-order-next','chevron',data.has_more?'':'disabled')+'</div></div>';
        list.innerHTML=html;
      } catch (error) {
        if (current()&&sequence===stamp) list.innerHTML=err(error)+command(button,'Tentar novamente','delivery-order-retry','refresh');
      } finally {
        if(current()&&sequence===stamp)list.removeAttribute('aria-busy');
      }
    }

    async function move(order, action) {
      const complete=action==='fulfill';
      const settle=action==='settle';
      const dispatch=action==='dispatch';
      const absent=action==='recipient_absent';
      const reschedule=action==='reschedule';
      const changeDate=absent||reschedule;
      const fullReturn=action==='return';
      const paidCancellation=action==='cancel'&&order.pix_state==='confirmed';
      const refunded=(fullReturn||paidCancellation)&&(order.collected_cents??(order.receipt_status==='paid'?order.total_cents:0))>0;
      const returning=(action==='cancel'||changeDate)&&order.status==='dispatched';
      const hasAmount=order.total_cents>0&&order.pix_state!=='confirmed';
      const methods=payments.filter(([key])=>key!=='pix'||canManagePolicy());
      if (complete && order.total_cents>=2) methods.push(['split','Pagamento misto']);
      if (complete && order.customer_id) methods.push(['on_account','A prazo']);
      const splitFields=complete&&order.total_cents>=2?'<fieldset hidden disabled data-delivery-split><legend>Valor recebido por forma de pagamento</legend>'+
        '<div class="os-form-grid">'+methods.filter(([key])=>key&&!['split','on_account'].includes(key)).map(([key,name])=>moneyField(name,'split_'+key,'text','')).join('')+
        '</div></fieldset>':'';
      let couriers=[];
      if(dispatch) {
        try {couriers=(await call('/logistics/couriers?active_only=true')).items||[];}
        catch {if(!current())return;}
        if(!current())return;
      }
      const courierFields=(couriers.length?selectField('Tipo de despacho','dispatch_kind',[['manual','Despacho manual'],['offer','Solicitar aceite pelo aplicativo']],'manual'):'')+(couriers.length?
        selectField('Entregador cadastrado','courier_id',[['','Digitar o nome'],...couriers.map(person=>[person.id,person.name])],''):'')+
        field('Entregador','courier_name','text','','required maxlength="120"');
      const deferred=complete&&order.customer_id?
        '<fieldset class="hidden" data-delivery-due hidden disabled>'+
        field('Vencimento','payment_due_date','date',dateKey(),'required min="'+dateKey()+'" max="2100-12-31"')+
        checkField('Confirmo que o valor ficará a receber','confirmed_credit')+'</fieldset>':'';
      const content='<p>Pedido '+esc(code(order))+' · '+money(order.total_cents)+'</p>'+
        ((dispatch||complete)?paymentInstructions(order,money):'')+
        ((complete&&hasAmount)||settle?selectField('Forma de pagamento','payment_method',methods,'','required')+
          (settle?moneyField('Valor recebido','received_cents','text',window.OrionFields.moneyDisplay(order.outstanding_cents??order.total_cents)):'')+
          splitFields+'<fieldset data-delivery-received>'+checkField('Confirmo que recebi o pagamento','received')+'</fieldset>'+deferred:
          complete?'<p>Confirme que o cliente recebeu os itens.</p>':
          dispatch?courierFields:
          changeDate?field('Nova data e hora','reschedule_at','datetime-local','',reschedule?'required':'')+
            '<p class="os-help">Horário da empresa</p>'+textField('Observação','note','','maxlength="300"')+
            (returning?checkField('Confirmo que os itens voltaram ao estoque','returned_to_stock'):''):
          fullReturn?checkField('Confirmo que todos os itens voltaram ao estoque','returned_to_stock')+
            (refunded?checkField('Confirmo que já devolvi o valor ao cliente','refunded'):''):
          returning?checkField('Confirmo que os itens voltaram ao estoque','returned_to_stock'):
          '<p>O estoque reservado será liberado.</p>')+(paidCancellation?checkField('Confirmo que já devolvi o Pix ao cliente','refunded'):'')+
          (containerUi?.confirmation(order.has_container_plan,action,ui)||'');
      const label=complete?'Concluir pedido':settle?'Registrar recebimento':dispatch?'Despachar pedido':
        fullReturn?'Registrar devolução':absent?'Registrar cliente ausente':reschedule?'Reagendar entrega':'Cancelar pedido';
      openEditor(label,content,async(form,values,key)=>{
        const credit=values.payment_method==='on_account';
        if ((complete&&hasAmount)||settle) {
          const checked=credit?form.elements.confirmed_credit.checked:form.elements.received.checked;
          if (!checked) throw Error(credit?'Confirme a venda a prazo.':'Confirme que recebeu o pagamento.');
        }
        if(settle){
          const amount_cents=window.OrionFields.parseMoney(values.received_cents,{required:true,min:1,max:order.outstanding_cents??order.total_cents});
          const receipt={amount_cents,payment_method:values.payment_method,expected_revision:order.revision,received:true};
          const saved=await call('/orders/'+encodeURIComponent(order.id)+'/payment-receipts','POST',{...receipt,idempotency_key:key(receipt)});
          if(saved?.status!=='fulfilled')throw Error('Confira o saldo antes de repetir.');
          return;
        }
        const payload={action,expected_revision:order.revision,payment_method:values.payment_method||null};
        if (values.payment_method==='split') {
          payload.payment_method=null;
          payload.tenders=payments.filter(([method])=>method).map(([method])=>({method,
            amount_cents:window.OrionFields.parseMoney(values['split_'+method],{required:false,min:0,max:order.total_cents})||0
          })).filter(t=>t.amount_cents>0);
          if(payload.tenders.length<2)throw Error('Informe os valores de pelo menos duas formas de pagamento.');
          if(payload.tenders.reduce((sum,t)=>sum+t.amount_cents,0)!==order.total_cents)throw Error('A soma dos pagamentos deve corresponder ao total do pedido.');
        }
        if(containerUi?.confirmed(form))payload.containers_confirmed=true;
        if (credit) payload.payment_due_date=values.payment_due_date;
        if (dispatch) {
          if(values.dispatch_kind==='offer'){
            if(!values.courier_id)throw Error('Selecione o entregador que receberá a solicitação.');
            payload.action='offer';
          }
          if(values.courier_id)payload.courier_id=values.courier_id;
          else payload.courier_name=values.courier_name;
        }
        if(changeDate){
          const [day,time]=(values.reschedule_at||'').split('T');
          payload.scheduled_at=day?localISO(day,time):null;
          payload.note=values.note?.trim()||null;
        }
        if (returning||fullReturn) {
          if (!form.elements.returned_to_stock.checked) throw Error('Confirme a devolução antes de liberar o estoque.');
          payload.returned_to_stock=true;
        }
        if (refunded) {
          if (!form.elements.refunded.checked) throw Error('Confirme que devolveu o valor antes de registrar o estorno.');
          payload.refunded=true;
        }
        const saved=await call('/orders/'+encodeURIComponent(order.id)+'/transitions','POST',{...payload,idempotency_key:key(payload)});
        if (saved?.status!==((complete||settle)?'fulfilled':payload.action==='offer'?'confirmed':dispatch?'dispatched':changeDate?'confirmed':'cancelled')) throw Error('Confira o estado do pedido antes de repetir.');
      },complete?'Pedido concluído.':settle?'Recebimento registrado.':dispatch?'Despacho atualizado.':
        fullReturn?'Devolução registrada.':absent?'A entrega voltou para a fila.':reschedule?'Entrega reagendada.':'Pedido cancelado.',{label,bind:dialog=>{
        const form=dialog.querySelector('form');
        form.elements.courier_id?.addEventListener('change',()=>{
          form.elements.courier_name.disabled=Boolean(form.elements.courier_id.value);
        });
        const due=dialog.querySelector('[data-delivery-due]');
        const split=dialog.querySelector('[data-delivery-split]');
        if (!due&&!split) return;
        const received=dialog.querySelector('[data-delivery-received]');
        form.elements.payment_method.addEventListener('change',()=>{
          const credit=form.elements.payment_method.value==='on_account';
          if(due){due.hidden=due.disabled=!credit;due.classList.toggle('hidden',!credit);}
          if(split)split.hidden=split.disabled=form.elements.payment_method.value!=='split';
          received.hidden=received.disabled=credit;
          received.classList.toggle('hidden',credit);
          form.elements.received.checked=false;
          if(form.elements.confirmed_credit)form.elements.confirmed_credit.checked=false;
        });
      }});
    }

    host.addEventListener('change',event=>{
      if(boardEnabled&&event.target.name==='orderView'&&current()){
        filters.orderView=event.target.value;
        void load();
      }
    });
    host.addEventListener('submit',event=>{
      if (event.target.id!=='osDeliveryOrderFilters') return;
      event.preventDefault();
      clearTimeout(searchTimer);
      for(const lane of Object.keys(offsets))delete offsets[lane];
      Object.assign(filters,Object.fromEntries(new FormData(event.target)),{offset:0});
      void load();
    });
    host.addEventListener('click',async event=>{
      const el=event.target.closest('button'), action=el?.dataset.osAction;
      if (!action?.startsWith('delivery-')||!current()) return;
      event.stopPropagation();
      if (action==='delivery-order-retry') {await load();return;}
      if (action==='delivery-order-clear'){
        clearTimeout(searchTimer);
        Object.assign(filters,{search:'',state:'all',channel:'all',start:'',end:'',offset:0});
        for(const lane of Object.keys(offsets))delete offsets[lane];
        for(const name of ['search','state','channel','start','end'])if(form.elements[name])form.elements[name].value=filters[name];
        advanced.open=false;await load();return;
      }
      if(action==='delivery-board-prev'||action==='delivery-board-next'){
        const key=el.dataset.orderLane,lane=lanes[key];
        if(!lane||list.getAttribute('aria-busy')==='true')return;
        offsets[key]=Math.max(0,lane.offset+(action==='delivery-board-next'?lane.limit:-lane.limit));
        await load();return;
      }
      if (action==='delivery-order-prev'||action==='delivery-order-next') {
        filters.offset=Math.max(0,data.offset+(action==='delivery-order-next'?data.limit:-data.limit));
        await load();return;
      }
      if (action==='delivery-new-order'&&canWrite()) {
        openOrderEditor({call,current,ui,openEditor,deliveryOnly,onCreated:()=>{filters.offset=0;}});
        return;
      }
      const order=data?.items?.find(item=>item.id===el.dataset.deliveryOrder);
      if (!order) return;
      if (action==='delivery-order-detail') {
        await showOrderDetail({id:order.id,call,current,openDetails,ui});
      } else if(action==='delivery-order-tracking'&&canManagePolicy()&&order.mode==='delivery'){
        el.disabled=true;
        try{const result=await call('/orders/'+encodeURIComponent(order.id)+'/tracking-link','POST',{});if(current())openDetails('Link de acompanhamento','<p>Envie este link privado ao cliente. Válido por 48 horas. Compartilhe somente com quem fez o pedido.</p><label class="os-field"><span>Link do pedido</span><input type="url" readonly value="'+esc(result.url)+'"></label><a class="os-button os-outline" href="'+esc(result.url)+'" target="_blank" rel="noopener noreferrer">Abrir acompanhamento</a>');}catch(error){if(current())openDetails('Link de acompanhamento',err(error));}finally{el.disabled=false;}
      } else if(action==='delivery-order-destination'&&canManagePolicy()&&order.mode==='delivery'){
        openEditor('Ponto de entrega','<p>Confirme as coordenadas do endereço do cliente (por exemplo, copiadas do mapa). Não use a posição do entregador como destino.</p>'+field('Latitude','tracking_lat','text','','required inputmode="decimal" placeholder="-20.123456"')+field('Longitude','tracking_lon','text','','required inputmode="decimal" placeholder="-54.123456"')+checkField('Confirmei que este é o ponto de entrega do cliente','tracking_confirm'),async(form)=>{
          const latitude=Number(form.elements.tracking_lat.value.trim().replace(',','.')),longitude=Number(form.elements.tracking_lon.value.trim().replace(',','.'));
          if(!form.elements.tracking_confirm.checked||!form.elements.tracking_lat.value.trim()||!form.elements.tracking_lon.value.trim()||!Number.isFinite(latitude)||!Number.isFinite(longitude)||Math.abs(latitude)>90||Math.abs(longitude)>180)throw Error('Informe e confirme coordenadas válidas.');
          await call('/orders/'+encodeURIComponent(order.id)+'/tracking-destination','PUT',{latitude,longitude});
        },'Ponto de entrega confirmado.',{label:'Salvar ponto'});
      } else if(action==='delivery-order-pix'&&canManagePolicy()&&order.pix_state==='pending'){
        openEditor('Conferir Pix','<p>Pedido '+esc(code(order))+' · '+money(order.total_cents)+'</p>'+
          checkField('Conferi no extrato que o valor integral entrou na conta da distribuidora','pix_received'),
          async (form,values,key)=>{
            if(!form.elements.pix_received.checked)throw Error('Confira o extrato antes de registrar o Pix.');
            const payload={expected_revision:order.revision,received:true};
            await call('/orders/'+encodeURIComponent(order.id)+'/pix/confirm','POST',{...payload,idempotency_key:key(payload)});
          },'Pix registrado no Financeiro.',{label:'Confirmar recebimento'});
      } else if(action==='delivery-order-withdraw'&&canWrite()){
        const reserved=order.assignment_status==='reserved';
        openEditor(reserved?'Liberar reserva':'Retirar solicitação',reserved?'<p>Confirme que o pedido ainda está no depósito. Ele voltará à fila disponível sem cancelar a venda.</p>':'<p>O entregador deixará de poder aceitar este pedido.</p>',async(form,values,key)=>{
          const payload={action:'withdraw_offer',expected_revision:order.revision};
          await call('/orders/'+encodeURIComponent(order.id)+'/transitions','POST',{...payload,idempotency_key:key(payload)});
        },reserved?'Reserva liberada.':'Solicitação retirada.',{label:reserved?'Liberar reserva':'Retirar solicitação'});
      } else if(action==='delivery-order-repeat'&&canWrite()){
        el.disabled=true;
        try {
          const original=await call('/orders/'+encodeURIComponent(order.id));
          if(current()&&el.isConnected)openOrderEditor({call,current,ui,openEditor,deliveryOnly,repeat:original,onCreated:()=>{filters.offset=0;}});
        } catch(error) {if(current())openDetails('Repetir pedido',err(error));}
        finally {el.disabled=false;}
      } else if (action==='delivery-order-return'&&canWrite()&&order.status==='fulfilled') {
        move(order,'return');
      } else if (action==='delivery-order-settle'&&canWrite()&&order.receipt_status==='pending') {
        move(order,'settle');
      } else if (canWrite()&&['confirmed','dispatched'].includes(order.status)) {
        const transition={'delivery-order-fulfill':'fulfill','delivery-order-dispatch':'dispatch','delivery-order-cancel':'cancel',
          'delivery-order-reschedule':'reschedule','delivery-order-absent':'recipient_absent'}[action];
        if (transition) move(order,transition);
      }
    });
    await load();
  }
  window.OrionDeliveryOrders=Object.freeze({mount,salesReport,openOrderEditor,showOrderDetail,code,modeLabel,statusBadge});
})();
