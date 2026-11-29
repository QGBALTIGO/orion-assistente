(function(){
  'use strict';
  const root=location.pathname.replace(/\/$/,''),tenant=root.split('/').pop(),api='/api/v1/entregador/'+encodeURIComponent(tenant);
  const manifest=document.createElement('link');manifest.rel='manifest';manifest.href=root+'/manifest.webmanifest';document.head.append(manifest);
  if('serviceWorker' in navigator) navigator.serviceWorker.register(root+'/sw.js',{scope:root+'/'}).catch(()=>{});
  const el=id=>document.getElementById(id), notice=(msg,tone='info')=>{const auth=!el('driver-auth').hidden;const target=el(auth?'auth-feedback':'notice');target.textContent=msg;target.dataset.tone=tone;};
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const money=n=>new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL'}).format(n/100);
  const methods={cash:'Dinheiro',pix:'Pix',credit_card:'Cartão de crédito',debit_card:'Cartão de débito'};
  const states={off:'Fora do expediente',available:'Disponível para pedidos',unavailable:'Indisponível para novos pedidos'};
  const labels={offered:'Aguardando seu aceite',reserved:'Separado · aguardando conferência',accepted:'Em rota',arrived:'No endereço'};
  let csrf='',personId='',model=null,busy=false,sequence=0,watch=null,lastUpload=0,lastShape='',sharing=0;
  const actionKeys=new Map(), selected=new Set();
  let geoStarting=false,geoKey=null,geoTimer=null,lastFix=0,geoInFlight=false,geoRead=null,geoNative=false,nativeSince=0;
  let consent=false,permissionBlocked=false,pendingPause=null,pauseFlight=null,networkReady=navigator.onLine,latestFix=null,geoRetryAt=0,geoBackoff=2000,geoActive=false,lastSentStamp=0,lastAck=0,gpsMessage='';
  const nativeBridge=window.OrionNativeLocation||window.webkit?.messageHandlers?.OrionNativeLocation;
  const nativePost=message=>{if(!nativeBridge?.postMessage)return false;try{nativeBridge.postMessage(JSON.stringify(message));return true;}catch{return false;}};
  const trackingPreference=()=> 'orion-driver-tracking:'+tenant+':'+personId;
  const pausePreference=()=> 'orion-driver-pause:'+tenant+':'+personId;
  const keyPreference=()=> 'orion-driver-gps-key:'+tenant+':'+personId;
  function geoStatus(message=''){
    gpsMessage=message;
    for(const id of ['geo-status','home-geo-status']){const n=el(id);if(n.textContent!==message)n.textContent=message;n.hidden=!message;}
    el('shift-state').dataset.gps=message?'warning':'normal';
  }
  function allowTracking(){
    if(consent)return true;
    if(!confirm('Ao ficar disponível, sua localização será compartilhada com a empresa e, de forma aproximada, com o cliente da próxima entrega. Pausar pedidos interrompe a coleta. Continuar?'))return false;
    consent=true;try{localStorage.setItem(trackingPreference(),'yes')}catch{}
    return true;
  }
  const trackingAllowed=()=>!!(csrf&&model?.state==='available'&&consent&&!pendingPause&&!permissionBlocked);
  const transmitAllowed=()=>trackingAllowed()&&navigator.onLine&&networkReady;
  function rememberPause(state){
    pendingPause=state;
    try{if(state)localStorage.setItem(pausePreference(),state);else localStorage.removeItem(pausePreference());}catch{}
  }
  function clearLocalKey(){try{sessionStorage.removeItem(keyPreference())}catch{}}
  function requestKey(){
    try{const existing=sessionStorage.getItem(keyPreference());if(existing&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(existing))return existing;}catch{}
    const key=crypto.randomUUID();
    try{sessionStorage.setItem(keyPreference(),key)}catch{}
    return key;
  }
  function stopWatch({forget=false}={}){
    const wasNative=geoNative,key=geoKey;geoNative=false;geoActive=false;
    sharing++;if(watch!==null)navigator.geolocation?.clearWatch(watch);watch=null;
    lastUpload=0;lastFix=0;lastAck=0;lastSentStamp=0;latestFix=null;geoStarting=false;geoInFlight=false;geoKey=null;
    clearInterval(geoTimer);geoTimer=null;geoRead=null;geoRetryAt=0;geoBackoff=2000;
    if(forget)clearLocalKey();
    if(wasNative)nativePost({type:'stop',sharing_key:key});
  }
  function scheduleRecovery(message='GPS · Reconectando'){
    geoRetryAt=Date.now()+geoBackoff;geoBackoff=Math.min(30000,geoBackoff*2);geoStatus(message);
  }
  function localPause(state='unavailable',message=''){
    rememberPause(state);networkReady=false;sequence++;stopWatch({forget:true});
    if(model){if(model.state!=='off')model={...model,state:'unavailable',available_orders:[]};lastShape='';renderOrders();renderBatch();renderHome();renderShiftActions();syncHomeActions();}
    geoStatus(message||(navigator.onLine?'Sincronizando pausa…':'Pausa aguardando conexão'));
  }
  async function flushPause(){
    if(!pendingPause||!csrf||!navigator.onLine)return;
    if(pauseFlight)return pauseFlight;
    const state=pendingPause;
    pauseFlight=(async()=>{
      try{
        try{await request(api+'/shift','PUT',{state},12000);}
        catch(error){if(state!=='off'||error.status!==409)throw error;await request(api+'/shift','PUT',{state:'unavailable'},12000);notice('Pedidos pausados. Conclua ou libere as entregas antes de encerrar o expediente.');}
        if(pendingPause===state){rememberPause(null);if(!permissionBlocked)geoStatus('');}
      }finally{pauseFlight=null;}
    })();
    return pauseFlight;
  }
  function pauseForPermission(message){
    if(!trackingAllowed())return;
    permissionBlocked=true;localPause('unavailable',message);
    if(navigator.onLine)void refresh().catch(fault);
  }
  function receiveNative(value){
    if(!geoNative||!trackingAllowed())return;
    let data;try{data=typeof value==='string'?JSON.parse(value):value;}catch{return;}
    const state=data?.state;
    if(state==='active'){lastAck=Date.now();geoBackoff=2000;geoStatus('');}
    else if(state==='network')geoStatus('GPS · Sem conexão');
    else if(state==='waiting'||state==='starting'||state==='permission'){if(Date.now()-nativeSince>15000)geoStatus('GPS · Aguardando sinal');}
    else if(state==='denied'||state==='no-gps')pauseForPermission('Permita a localização para ficar disponível.');
    else if(state==='stopped'&&Date.now()-nativeSince>15000){localPause();if(navigator.onLine)void refresh().catch(fault);}
    else if(state==='session-ended'){geoNative=false;stopWatch({forget:true});scheduleRecovery('GPS · Reconectando');if(navigator.onLine)void refresh().catch(fault);}
  }
  if(window.OrionNativeLocation)window.OrionNativeLocation.onmessage=e=>receiveNative(e.data);
  window.OrionNativeLocationReceive=receiveNative;
  function syncTracking(){
    if(pendingPause){if(geoActive||geoKey||geoStarting)stopWatch({forget:true});return;}
    if(!model||model.state!=='available'){if(geoActive||geoKey||geoStarting)stopWatch({forget:true});if(!permissionBlocked)geoStatus('');return;}
    if(!consent){if(!navigator.onLine)return;if(!allowTracking()){localPause();void refresh().catch(fault);return;}}
    if(!permissionBlocked&&!geoActive&&Date.now()>=geoRetryAt)void startTracking();
  }
  let lastLoadShape='';
  async function request(path,method='GET',body,timeout=0){
    const controller=timeout?new AbortController():null,timer=controller?setTimeout(()=>controller.abort(),timeout):null;
    try{
      const response=await fetch(path,{method,credentials:'same-origin',cache:'no-store',headers:{
        'Content-Type':'application/json','X-Orion-CSRF':csrf},body:body===undefined?undefined:JSON.stringify(body),...(controller?{signal:controller.signal}:{})});
      const result=await response.json().catch(()=>({}));
      if(!response.ok){const err=new Error(typeof result.detail==='string'?result.detail:result.detail?.message||'Não foi possível concluir a operação.');err.status=response.status;err.detail=result.detail;throw err;}
      return result;
    }finally{if(timer!==null)clearTimeout(timer);}
  }
  function actionButton(text,action,secondary=false){
    return '<button type="button" data-action="'+action+'"'+(secondary?' class="secondary"':'')+'>'+text+'</button>';
  }
  const icons={home:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',orders:'<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 3h6v4H9zM9 11h6M9 15h6"/>',route:'<circle cx="5" cy="18" r="3"/><circle cx="19" cy="6" r="3"/><path d="M8 18h6a4 4 0 0 0 0-8H9a4 4 0 0 1 0-8h4"/>',cash:'<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="12" cy="12" r="3"/>',more:'<circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/>',pin:'<path d="M20 10c0 6-8 11-8 11S4 16 4 10a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',check:'<path d="m5 12 4 4 10-10"/>',package:'<path d="m3 7 9-4 9 4v10l-9 4-9-4zM3 7l9 5 9-5M12 12v9"/>',sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/>',moon:'<path d="M20.9 13.4a9 9 0 0 1-10.3-10.3 9 9 0 1 0 10.3 10.3Z"/>',truck:'<rect x="2" y="4" width="13" height="13" rx="2"/><path d="M15 8h3l4 4v5h-3M6 17H5a3 3 0 0 0 6 0h4"/><circle cx="18" cy="17" r="3"/>'};
  const icon=n=>'<svg class="icon os-icon" aria-hidden="true" viewBox="0 0 24 24">'+(icons[n]||icons.orders)+'</svg>';
  document.querySelectorAll('[data-icon]').forEach(e=>e.innerHTML=icon(e.dataset.icon));
  let viewName='home',focusId=null,historyData=null,historySequence=0,loadOrder=[],availableFilter='',lastQueueShape='',lastOfferShape='',lastFocusShape='';
  let theme='auto',contrast=false;
  try{theme=localStorage.getItem('orion-driver-theme')||'auto';contrast=localStorage.getItem('orion-driver-contrast')==='high';}catch{}
  function appearance(){const dark=theme==='dark'||theme==='auto'&&matchMedia('(prefers-color-scheme: dark)').matches;document.documentElement.dataset.theme=dark?'dark':'light';document.documentElement.dataset.contrast=contrast?'high':'normal';el('theme').innerHTML=icon(dark?'sun':'moon');document.querySelectorAll('[data-theme-choice]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.themeChoice===theme)));el('contrast').setAttribute('aria-pressed',String(contrast));document.querySelector('meta[name=theme-color]').content=dark?'#0b0b0b':'#f5f8fc'}
  function storeAppearance(){try{localStorage.setItem('orion-driver-theme',theme);localStorage.setItem('orion-driver-contrast',contrast?'high':'normal')}catch{}appearance()}
  appearance();matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change',appearance);
  el('theme').onclick=()=>{theme=document.documentElement.dataset.theme==='dark'?'light':'dark';storeAppearance()};
  const active=()=>model?.orders.filter(o=>['accepted','arrived'].includes(o.status))||[];
  const reserved=()=>model?.orders.filter(o=>o.status==='reserved')||[];
  const offers=()=>model?.orders.filter(o=>o.status==='offered')||[];
  const available=()=>model?.available_orders||[];
  const area=o=>[o.address?.neighborhood,o.address?.city,o.address?.state].filter(Boolean).join(' · ');
  const address=o=>{const a=o.address||{};return [a.street,a.no_number?'sem número':a.number,a.neighborhood,a.city,a.state,a.complement].filter(Boolean).join(', ')};
  const code=o=>o.id.slice(0,8).toUpperCase();
  const itemsText=o=>(o.items||[]).map(i=>i.quantity+' × '+[i.name,i.variant].filter(Boolean).join(' · ')).join(' · ');
  const itemList=o=>'<ul class="order-items">'+(o.items||[]).map(i=>'<li><strong>'+esc(i.quantity)+'×</strong><span>'+esc([i.name,i.variant].filter(Boolean).join(' · '))+'</span></li>').join('')+'</ul>';
  const empty=(t,d='',action='')=>'<div class="card empty">'+icon('check')+'<h3>'+esc(t)+'</h3>'+(d?'<p>'+esc(d)+'</p>':'')+action+'</div>';
  const navButton=(t,v)=>'<button type="button" data-view="'+v+'">'+esc(t)+'</button>';
  const statePill=o=>'<span class="pill '+(o.status==='arrived'?'good':o.status==='reserved'?'warn':'')+'">'+esc(labels[o.status])+'</span>';
  function currentFocus(){return active().find(o=>o.id===focusId)||active().find(o=>o.status==='arrived')||active()[0]}
  function paymentOptions(){return '<option value="">Selecione</option>'+Object.entries(methods).filter(([key])=>key!=='pix').map(([key,label])=>'<option value="'+key+'">'+label+'</option>').join('')}
  function completion(o){
    const total=Number(o.total_cents);
    return '<form data-delivery-confirm>'+
      (o.pix_state?'<p class="hint '+(o.pix_state==='pending'?'warn':'')+'">'+(o.pix_state==='confirmed'?'Pix conferido pelo proprietário.':'Aguardando o proprietário conferir o Pix.')+'</p>':
      total?'<label>Pagamento recebido<select name="payment" required>'+paymentOptions()+'<option value="split">Pagamento misto (sem Pix)</option></select></label><div data-split hidden><p class="hint">Informe duas formas distintas. Pix permanece sob conferência da empresa.</p><label>Primeira forma<select name="method1">'+paymentOptions()+'</select></label><label>Valor (R$)<input name="amount1" type="number" min="0.01" step="0.01" inputmode="decimal"></label><label>Segunda forma<select name="method2">'+paymentOptions()+'</select></label><p data-split-total></p></div><label><input type="checkbox" name="received" required> Confirmo o recebimento de '+money(total)+'</label>':'')+
      (o.containers?'<div class="hint"><strong>Vasilhames</strong><ul class="order-items">'+(o.container_items||[]).map(i=>'<li>'+esc(i.name)+' · '+esc(i.exchange)+' troca(s) · '+esc(i.loan)+' empréstimo(s)</li>').join('')+'</ul></div><label><input type="checkbox" name="containers" required> Conferi os vasilhames conforme o pedido.</label>':'')+
      '<button type="submit"'+(o.pix_state==='pending'?' disabled':'')+'>Concluir entrega</button></form>';
  }
  function orderMarkup(o){
    const offered=o.status==='offered', held=o.status==='reserved';
    return '<article data-id="'+esc(o.id)+'"><div class="row"><span class="code">'+(o.route_position?'Parada '+esc(o.route_position)+' · ':'')+'Pedido '+esc(code(o))+'</span>'+statePill(o)+'</div>'+
      '<h3>'+esc(offered?area(o)||'Localização a conferir':o.customer_name||'Cliente')+'</h3>'+
      (!offered?'<p class="address">'+icon('pin')+'<span>'+esc(address(o)||'Endereço a conferir')+'</span></p>':'')+
      '<p>'+esc(itemsText(o))+'</p><div class="row"><span class="muted">'+esc(methods[o.payment_preference]||'Pagamento a combinar')+'</span><strong class="price">'+money(o.total_cents)+'</strong></div>'+
      '<div class="actions">'+(offered?actionButton(model.route_v2?'Separar pedido':'Aceitar','accept')+actionButton('Recusar','refuse',true):held?actionButton('Liberar pedido','release',true):actionButton('Abrir entrega','focus'))+'</div></article>';
  }
  function focusMarkup(o){
    const a=active(),position=o.route_position||a.findIndex(x=>x.id===o.id)+1;
    return '<article class="focus-card" data-id="'+esc(o.id)+'"><div class="row"><span class="code">Parada '+esc(position)+' · '+a.length+' restante(s)</span>'+statePill(o)+'</div><div class="focus-summary"><h1>'+esc(o.customer_name||'Cliente')+'</h1><p class="address">'+icon('pin')+'<span>'+esc(address(o)||'Endereço não informado')+'</span></p>'+(o.operator_note?'<p class="hint">'+esc(o.operator_note)+'</p>':'')+'</div>'+
      '<div class="actions">'+(address(o)?'<a rel="noreferrer noopener" target="_blank" href="https://www.google.com/maps/dir/?api=1&amp;destination='+encodeURIComponent(address(o))+'">Navegar</a>':'')+(o.phone?'<a href="tel:'+esc(o.phone)+'">Ligar</a>':'')+'</div>'+
      '<h2>Mercadorias</h2>'+itemList(o)+'<div class="payment-total row"><div><small>A receber · '+esc(methods[o.payment_preference]||'A combinar')+'</small><div class="price">'+money(o.total_cents)+'</div></div>'+icon('cash')+'</div>'+
      (o.change_for_cents!=null?'<p class="hint">Troco para '+money(o.change_for_cents)+' · levar '+money(Math.max(0,o.change_for_cents-o.total_cents))+'</p>':'')+
      (['debit_card','credit_card'].includes(o.payment_preference)?'<p class="hint">Levar maquininha.</p>':'')+
      '<details class="detail"><summary>Cliente ausente ou devolução</summary><form data-absent><p class="hint warn">Registre somente após retornar fisicamente todos os produtos ao depósito.</p><label><input type="checkbox" required> Os produtos retornaram ao estoque</label><button class="secondary">Registrar tentativa</button></form></details>'+
      '<div class="focus-actions">'+(o.status==='arrived'?completion(o):actionButton('Cheguei ao endereço','arrive'))+'</div></article>';
  }
  function renderFocus(){const o=currentFocus(),shape=JSON.stringify(o);if(shape===lastFocusShape)return;focusId=o?.id||null;lastFocusShape=shape;el('focus-content').innerHTML=o?focusMarkup(o):empty('Rota concluída','Nenhuma entrega em andamento.',navButton('Voltar ao Dashboard','home'));}
  function showView(name){if(!model)return;if(name==='focus'&&!active().length){name='route'}viewName=name;document.body.classList.toggle('focus-mode',name==='focus');document.querySelectorAll('.view').forEach(v=>v.hidden=v.id!=='view-'+name);document.querySelectorAll('.nav button').forEach(b=>{if(b.dataset.view===name||name==='focus'&&b.dataset.view==='route')b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});if(name==='focus')renderFocus();if(name==='cash'||name==='more')void refreshHistory();window.scrollTo(0,0)}
  function fleetSelection(list){
    const c=model?.vehicle_capacity;if(!c?.managed)return {allowed:true};
    const v=c.active_vehicle;if(!v)return {allowed:false,reason:c.reason||'Selecione um veículo.'};
    const rules=new Map(v.rules.map(r=>[r.variant_id,r])),full={...c.full_quantities},empty={...c.return_quantities};
    for(const o of list)for(const i of o.items||[])full[i.variant_id]=(full[i.variant_id]||0)+i.quantity;
    let weight=0,space=0,types=0;
    for(const id of new Set([...Object.keys(full),...Object.keys(empty)])){
      const qty=(full[id]||0)+(empty[id]||0);if(!qty)continue;
      const r=rules.get(id);if(!r)return {allowed:false,reason:'Produto sem capacidade configurada.'};
      types++;weight+=(full[id]||0)*r.unit_weight_g+(empty[id]||0)*(r.return_weight_g||r.unit_weight_g);
      space+=qty/r.max_units;
      if(qty>r.max_units)return {allowed:false,reason:'Limite por produto atingido.'};
    }
    if(weight>v.max_weight_g||space>1+1e-10||types>1&&!v.allow_mixed)return {allowed:false,reason:'A seleção excede a capacidade do veículo.'};
    return {allowed:true};
  }
  // Home uses the exact shared Delivery metric and dashboard-panel selectors.
  // Memoize individual surfaces so history/polling do not steal button focus.
  const homeMarkup=new Map();
  let lastVehicleShape='',lastVehicleId=null;
  function updateHome(id,markup){
    if(homeMarkup.get(id)===markup)return;
    el(id).innerHTML=markup;homeMarkup.set(id,markup);
  }
  const kg=g=>g==null||!Number.isFinite(Number(g))?'—':new Intl.NumberFormat('pt-BR',{maximumFractionDigits:3}).format(Number(g)/1000)+' kg';
  const pct=n=>n==null||!Number.isFinite(Number(n))?'—':new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1}).format(Number(n))+'%';
  const homePanel=(title,body,cls='')=>'<section class="card os-card os-delivery-dashboard-panel '+cls+'"><header><div><h2>'+esc(title)+'</h2></div></header>'+body+'</section>';
  const homeIcon=name=>'<span class="os-square-icon">'+icon(name)+'</span>';
  const homeAction=(label,action,secondary=false)=>'<button type="button" class="os-button'+(secondary?' secondary':'')+'" data-action="'+action+'">'+esc(label)+'</button>';
  function chooseVehicleOnHome(){
    showView('home');
    const f=el('vehicle-form');if(!f)return;
    const details=f.closest('details');if(details)details.open=true;
    f.elements.vehicle_id.focus({preventScroll:true});f.scrollIntoView({block:'nearest'});
  }
  function renderVehicle(){
    const c=model?.vehicle_capacity,host=el('driver-vehicle');
    const shape=JSON.stringify(c||null);if(shape===lastVehicleShape)return;
    const v=c?.active_vehicle,previous=host.querySelector('#vehicle-form select'),wasOpen=!!host.querySelector('details[open]'),draft=previous?.value;
    const restore=previous===document.activeElement;
    const sameVehicle=lastVehicleId===(v?.id||null);
    lastVehicleShape=shape;lastVehicleId=v?.id||null;
    if(!c?.managed){
      host.innerHTML=homePanel('Veículo','<div class="driver-home-inline">'+homeIcon('truck')+'<span>Veículo não cadastrado</span></div>');return;
    }
    const picker=c.can_switch&&c.vehicles?.length?'<form id="vehicle-form"><label>Veículo em uso<select name="vehicle_id" required><option value="">Selecione</option>'+c.vehicles.map(vv=>'<option value="'+esc(vv.id)+'"'+(v?.id===vv.id?' selected':'')+'>'+esc(vv.label+(vv.plate?' · '+vv.plate:''))+'</option>').join('')+'</select></label><button type="submit" class="os-button">Confirmar veículo</button></form>':'';
    const meter=(label,n)=>'<div class="driver-capacity-meter"><div><span>'+label+'</span><strong>'+pct(n)+'</strong></div>'+(n!=null&&Number.isFinite(Number(n))?'<progress aria-label="'+label+'" max="100" value="'+Math.min(100,Math.max(0,Number(n)))+'"'+(Number(n)>=100?' data-full':'')+'></progress>':'')+'</div>';
    const loads=v?'<div class="fleet-heading"><img src="'+esc(v.image_url)+'" alt="" width="80" height="66"><div><strong>'+esc(v.label)+'</strong>'+(v.plate?'<small>'+esc(v.plate)+'</small>':'')+'</div></div>'+
      '<div class="driver-load-values"><div><span>Carga comprometida</span><strong>'+kg(c.weight_g)+'</strong></div><div><span>Capacidade restante</span><strong>'+kg(c.remaining_g)+'</strong></div></div>'+
      '<div class="driver-capacity-meters">'+meter('Peso utilizado',c.used_percent)+meter('Espaço utilizado',c.space_percent)+'</div>':'';
    const returned=Object.values(c.return_quantities||{}).reduce((n,q)=>n+Number(q),0),holds=c.return_ids||[];
    const returns=holds.length?'<div class="driver-return-hold"><div class="driver-home-inline">'+homeIcon('package')+'<span><strong>'+esc(returned||holds.length)+'</strong> '+(returned?'vasilhame(s) a descarregar':'entrega(s) com descarga pendente')+'</span></div>'+(!c.open_orders?homeAction('Confirmar descarga','unload',true):'')+'</div>':'';
    host.innerHTML=homePanel('Veículo e carga',loads+
      (c.reason?'<p class="hint warn" role="status">'+esc(c.reason)+'</p>':'')+
      (picker?(v?'<details class="detail driver-vehicle-switch"><summary>Trocar veículo</summary>'+picker+'</details>':picker):'')+returns,'driver-home-vehicle-panel');
    const f=el('vehicle-form');if(f&&sameVehicle){
      if(wasOpen&&f.closest('details'))f.closest('details').open=true;
      if(draft&&[...f.elements.vehicle_id.options].some(o=>o.value===draft))f.elements.vehicle_id.value=draft;
      if(restore)f.elements.vehicle_id.focus({preventScroll:true});
    }
  }
  function renderHome(){
    if(!model)return;
    const c=model.vehicle_capacity,isOn=model.state==='available',off=model.state==='off';
    const needsVehicle=c?.managed&&!c.active_vehicle;
    const status=el('shift-state');
    status.textContent=pendingPause?'Pedidos pausados':states[model.state]||'Situação não informada';status.dataset.state=pendingPause?'pending':model.state;status.dataset.gps=gpsMessage?'warning':'normal';
    const action=pendingPause?'unavailable':isOn?'unavailable':needsVehicle?'select-vehicle':'available';
    const label=pendingPause?'Pedidos pausados':isOn?'Pausar pedidos':needsVehicle?'Selecionar veículo':off?'Iniciar expediente':'Ficar disponível';
    updateHome('home-shift-actions',homeAction(label,action,isOn&&!needsVehicle));
    const allowance=Math.max(0,(model.max_stops||0)-active().length-reserved().length);
    const ready=isOn?(model.route_v2&&allowance?available().filter(o=>o.capacity_eligible!==false).length:0):0;
    const done=historyData?(historyData.has_more?'100+':String(historyData.items?.length??0)):'—';
    const cards=[['Disponíveis',ready,'orders','orders','primary'],['Separados',reserved().length,'package','route','warning'],
      ['Em rota',active().length,'route','route','primary'],['Concluídas (7 dias)',done,'check','more','success']];
    updateHome('stats',cards.map(([label,value,symbol,view,tone])=>'<button type="button" class="os-card os-delivery-dashboard-metric" data-density="compact" data-tone="'+tone+'" data-view="'+view+'"><span class="os-delivery-dashboard-metric-label">'+homeIcon(symbol)+'<span>'+esc(label)+'</span></span><strong>'+esc(value)+'</strong></button>').join(''));
    const o=currentFocus();
    let next='';
    if(o)next=homePanel('Próxima entrega','<div class="driver-next-heading"><div><small>Pedido '+esc(code(o))+'</small><h3>'+esc(o.customer_name||'Cliente')+'</h3></div>'+statePill(o)+'</div><p class="address">'+icon('pin')+'<span>'+esc(address(o)||'Endereço a conferir')+'</span></p><p class="driver-next-items">'+esc(itemsText(o))+'</p><div class="driver-next-footer"><strong class="price">'+money(o.total_cents)+'</strong>'+homeAction('Continuar entrega','focus')+'</div>');
    else if(reserved().length)next=homePanel('Carga a conferir','<div class="driver-home-inline">'+homeIcon('package')+'<span>'+reserved().length+' pedido(s) separado(s)</span></div>'+navButton('Conferir carga','route'));
    else if(offers().length)next=homePanel('Pedidos atribuídos','<div class="driver-home-inline">'+homeIcon('orders')+'<span>'+offers().length+' aguardando aceite</span></div>'+navButton('Ver pedidos','orders'));
    else if(ready)next=homePanel('Próximas entregas','<div class="driver-home-inline">'+homeIcon('orders')+'<span>'+ready+' pedido(s) disponível(is)</span></div>'+navButton('Ver pedidos','orders'));
    else next=homePanel('Próximas entregas','<div class="driver-home-inline">'+homeIcon('route')+'<span>'+(off?'Nenhuma rota em andamento':isOn?'Nenhum pedido disponível':'Recebimento de pedidos pausado')+'</span></div>');
    updateHome('next-delivery',next);
    // Caixa already has a dedicated, persistent navigation destination.
    updateHome('home-shortcuts','');
    syncHomeActions();
  }
  function syncHomeActions(){
    const disabled=busy||!navigator.onLine||!!pendingPause;
    for(const b of document.querySelectorAll('#home-shift-actions button,#shift-actions button,#driver-vehicle button,#next-delivery button[data-action]')){
      if(b.dataset.action==='unavailable'&&model?.state==='available'&&!pendingPause){b.disabled=false;continue;}
      if(b.dataset.action==='select-vehicle'&&!pendingPause)continue;b.disabled=disabled;
    }
  }
  function renderAvailable(){
    const list=available(),open=active().length+reserved().length,allowance=Math.max(0,model.max_stops-open);
    for(const id of selected)if(!list.some(o=>o.id===id&&o.capacity_eligible!==false))selected.delete(id);
    const query=availableFilter.toLocaleLowerCase('pt-BR'),visible=list.filter(o=>(area(o)+' '+itemsText(o)+' '+code(o)).toLocaleLowerCase('pt-BR').includes(query));
    const rows=visible.map(o=>'<label class="claim-row"><input type="checkbox" name="pick" value="'+esc(o.id)+'" '+(selected.has(o.id)?'checked ':'')+(allowance&&o.capacity_eligible!==false?'':'disabled ')+'><span><strong>'+esc(area(o)||'Localização a conferir')+'</strong><small>'+esc(code(o)+' · '+itemsText(o))+'</small>'+(o.capacity_eligible===false?'<small class="load-bad">'+esc(o.capacity_reason||'Sem capacidade')+'</small>':'')+'</span><strong>'+money(o.total_cents)+'</strong></label>').join('');
    el('available-orders').innerHTML=list.length?'<div class="card"><div class="row"><span class="pill">'+list.length+' disponíveis</span>'+actionButton('Sugerir pedidos','suggest',true)+'</div><label>Buscar por bairro ou produto<input id="available-filter" value="'+esc(availableFilter)+'" placeholder="Buscar pedidos"></label><small>Limite de '+allowance+' novo(s) pedido(s). Endereços completos após a reserva.</small><form id="claim-form"><div id="claim-rows">'+(rows||'<p>Nenhum resultado.</p>')+'</div><div class="selection-bar"><p id="selection-summary" role="status"></p><button type="submit" id="claim-button" disabled>Assumir selecionados</button></div></form></div>':empty('Nenhum pedido disponível',model.state==='available'?'Novos pedidos aparecerão aqui.':'Fique disponível para assumir pedidos.');
    updateSelection();
  }
  function updateSelection(){const f=el('claim-form');if(!f)return;const list=available().filter(o=>selected.has(o.id));const units=list.reduce((n,o)=>n+(o.items||[]).reduce((s,i)=>s+i.quantity,0),0),fit=fleetSelection(list);el('selection-summary').textContent=list.length+' selecionado(s) · '+units+' unidade(s) · '+money(list.reduce((n,o)=>n+Number(o.total_cents),0))+(list.length&&!fit.allowed?' · '+fit.reason:'');el('claim-button').disabled=!list.length||list.some(o=>o.capacity_eligible===false)||!fit.allowed||active().length+reserved().length+list.length>model.max_stops||!navigator.onLine||busy;}
  function suggest(){
    const list=available().filter(o=>o.capacity_eligible!==false),n=Math.max(0,model.max_stops-active().length-reserved().length);if(!list.length||!n)return;
    const first=list[0],same=o=>area(o)===area(first);selected.clear();const suggested=[];for(const o of [...list.filter(same),...list.filter(o=>!same(o))]){if(suggested.length<n&&fleetSelection([...suggested,o]).allowed){suggested.push(o);selected.add(o.id);}}renderAvailable();notice('Sugestão por bairro e tempo de espera. Confirme a seleção.');
  }
  function groupedReserved(){const map=new Map();for(const o of reserved())for(const i of o.items||[]){const prev=map.get(i.variant_id);map.set(i.variant_id,{name:[i.name,i.variant].filter(Boolean).join(' · '),quantity:(prev?.quantity||0)+i.quantity})}return map}
  function orderedReserved(){const rows=reserved();loadOrder=loadOrder.filter(id=>rows.some(o=>o.id===id));for(const o of rows)if(!loadOrder.includes(o.id))loadOrder.push(o.id);return loadOrder.map(id=>rows.find(o=>o.id===id))}
  function drawLoadOrder(){const n=el('load-sequence');if(!n)return;n.innerHTML=orderedReserved().map((o,i)=>'<div class="receipt-row"><span>'+String(i+1)+'. '+esc(o.customer_name||'Cliente')+'<br><small>'+esc(area(o))+'</small></span><div class="actions"><button type="button" class="secondary" aria-label="Subir parada '+(i+1)+'" data-move="'+esc(o.id)+'" data-direction="-1" '+(i===0?'disabled':'')+'>↑</button><button type="button" class="secondary" aria-label="Descer parada '+(i+1)+'" data-move="'+esc(o.id)+'" data-direction="1" '+(i===loadOrder.length-1?'disabled':'')+'>↓</button></div></div>').join('');}
  function renderLoad(){
    const rows=reserved(),onRoute=active().length>0,shape=JSON.stringify([rows,onRoute]);if(shape===lastLoadShape)return;
    lastLoadShape=shape;el('route-load').innerHTML=rows.length?'<div class="card"><h2>Conferir carga</h2><p>'+rows.length+' pedido(s) separados. Informe a quantidade carregada de cada produto.</p>'+(onRoute?'<p class="hint warn">Conclua a rota atual antes de iniciar outra.</p>':'')+
    '<form id="load-form">'+[...groupedReserved()].map(([id,i])=>'<label class="load-line"><span>'+esc(i.name)+'<small>Esperado: '+i.quantity+'</small><small id="mark-'+esc(id)+'"></small></span><input aria-label="Quantidade carregada de '+esc(i.name)+'" name="load" data-variant="'+esc(id)+'" type="number" min="1" step="1" inputmode="numeric" required></label>').join('')+
    '<label><input type="checkbox" name="checked" required> Conferi a carga e a capacidade do veículo.</label><div class="row"><h3>Sequência das entregas</h3>'+actionButton('Agrupar por bairro','suggest-load',true)+'</div><div id="load-sequence"></div><button id="start-route" type="submit" disabled>Iniciar rota</button></form></div>':'';
    drawLoadOrder();checkLoad();
  }
  function checkLoad(){const f=el('load-form');if(!f)return;const expected=groupedReserved();const valid=[...f.querySelectorAll('[data-variant]')].every(i=>{const ok=i.value!==''&&Number(i.value)===expected.get(i.dataset.variant)?.quantity,m=el('mark-'+i.dataset.variant);if(m){m.textContent=ok?'Quantidade conferida':'Pendente';m.className=ok?'load-ok':'load-bad'}return ok});el('start-route').disabled=!valid||!f.elements.checked.checked||active().length>0||!navigator.onLine||busy;}
  function renderBatch(){el('batch-workspace').hidden=!model.route_v2;el('orders-legacy').hidden=model.route_v2;if(model.route_v2)renderAvailable();else el('available-orders').replaceChildren();renderLoad();}
  function renderOrders(){let o=offers(),r=reserved(),a=active(),oshape=JSON.stringify(o),qshape=JSON.stringify([r,a]);if(oshape!==lastOfferShape){el('offers').innerHTML=o.length?'<h2>Pedidos atribuídos</h2>'+o.map(orderMarkup).join(''):'';lastOfferShape=oshape}if(qshape!==lastQueueShape){el('queue').innerHTML=r.length||a.length?[...a,...r].map(orderMarkup).join(''):empty('Nenhuma entrega em rota','Assuma um pedido para começar.',navButton('Ver pedidos','orders'));lastQueueShape=qshape}el('focus-button').hidden=!a.length;renderFocus();}
  async function refreshHistory(){if(!model||!csrf)return;const seq=++historySequence;try{const data=await request(api+'/history');if(seq!==historySequence||!model)return;historyData=data;renderHistory();renderHome()}catch(error){if(seq!==historySequence)return;if([401,403].includes(error.status)){fault(error);return}el('cash-content').innerHTML=empty('Não foi possível consultar recebimentos','Tente novamente com conexão.',actionButton('Tentar novamente','history',true));}}
  function renderHistory(){const data=historyData;if(!data)return;const total=Object.values(data.totals||{}).reduce((a,b)=>a+Number(b),0);el('cash-content').innerHTML='<section class="card"><small>Recebimentos registrados '+(data.has_more?'nas últimas 100 entregas':'nos últimos 7 dias')+'</small><div class="price">'+money(total)+'</div><div class="amount-grid">'+['cash','pix','credit_card','debit_card'].map(k=>'<div class="cash-amount"><small>'+methods[k]+'</small><strong>'+money(data.totals?.[k]||0)+'</strong></div>').join('')+'</div><p class="hint">Pix é conferido pela distribuidora. Valores não representam saldo de acerto de caixa.</p></section>';el('history-content').innerHTML=data.items.length?data.items.map(o=>'<div class="history-row"><div class="row"><strong>Pedido '+esc(code(o))+'</strong><strong>'+money(o.total_cents)+'</strong></div><small>'+esc(new Date(o.completed_at).toLocaleString('pt-BR'))+'</small><small>'+esc((o.payments||[]).map(p=>(methods[p.method]||'Outro')+' '+money(p.amount_cents)).join(' · '))+'</small></div>').join(''):'<p>Nenhuma entrega concluída nos últimos 7 dias.</p>';}
  async function batchRequest(path,data){
    const signature=JSON.stringify([tenant,personId,path,data]);
    if(!actionKeys.has(signature))actionKeys.set(signature,crypto.randomUUID());
    await request(api+path,'POST',{...data,idempotency_key:actionKeys.get(signature)});
  }
  const ref=o=>({order_id:o.id,expected_revision:o.revision});
  function renderShiftActions(){
    if(!model)return;
    el('shift-actions').innerHTML=pendingPause?actionButton('Pedidos pausados','unavailable',true):model.state==='off'?actionButton('Iniciar expediente','available'):
      actionButton(model.state==='available'?'Pausar pedidos':'Ficar disponível',model.state==='available'?'unavailable':'available',true)+actionButton('Encerrar expediente','off',true);
  }
  async function refresh(){
    const attempt=++sequence;
    if(pendingPause){await flushPause();if(pendingPause)return;}
    const data=await request(api+'/queue','GET',undefined,12000);
    if(attempt!==sequence||pendingPause)return;
    networkReady=navigator.onLine;
    model=data;el('driver-auth').hidden=true;document.body.classList.remove('auth-mode');el('login').hidden=true;el('activation').hidden=true;el('recovery').hidden=true;el('auth-feedback').textContent='';el('workspace').hidden=false;el('logout').hidden=false;el('retry').hidden=true;
    el('person').textContent='Olá, '+data.name.split(' ')[0]+'!';el('shift-state').textContent=states[data.state];
    renderShiftActions();syncTracking();
    const shape=JSON.stringify([data.orders,data.available_orders,data.route_v2,data.state,data.vehicle_capacity,data.max_stops]);
    if(shape!==lastShape){
      renderOrders();renderBatch();renderVehicle();renderHome();lastShape=shape;
    }
    syncHomeActions();if(viewName==='focus')renderFocus();
  }
  function showAuth(view='login'){
    el('driver-auth').hidden=false;document.body.classList.add('auth-mode');
    el('workspace').hidden=true;el('auth-loading').hidden=true;
    for(const name of ['login','activation','recovery'])el(name).hidden=name!==view;
    el('notice').textContent='';el('retry').hidden=true;el('auth-retry').hidden=true;
    notice('');
  }
  function fault(error,{quiet=false,sessionProbe=false}={}){
    if([401,403].includes(error.status)){
      stopWatch({forget:true});networkReady=false;model=null;historySequence++;historyData=null;focusId=null;lastShape='';lastQueueShape='';lastOfferShape='';lastFocusShape='';lastLoadShape='';lastVehicleShape='';lastVehicleId=null;homeMarkup.clear();selected.clear();loadOrder=[];actionKeys.clear();
      for(const id of ['queue','available-orders','route-load','offers','focus-content','history-content','cash-content','stats','next-delivery','home-shortcuts','driver-vehicle','home-shift-actions'])el(id).replaceChildren();
      viewName='home';document.body.classList.remove('focus-mode');csrf='';showAuth('login');el('logout').hidden=true;
      if(!(quiet&&sessionProbe&&error.status===401))notice(error.message||'Não foi possível acessar suas entregas.','error');
      return;
    }
    if(!model){showAuth('login');notice(error.message||'Não foi possível conectar. Tente novamente.','error');el('auth-retry').hidden=false;}
    else{notice(error.message||'Sem conexão. Tente novamente.','error');el('retry').hidden=false;}
  }
  async function start({quiet=false}={}){
    let sessionProbe=true;
    try{const me=await request('/auth/me','GET',undefined,12000);sessionProbe=false;csrf=me.csrf;personId=me.account_id||me.email||'';consent=false;permissionBlocked=false;pendingPause=null;try{consent=localStorage.getItem(trackingPreference())==='yes'||sessionStorage.getItem(trackingPreference())==='yes';if(consent)localStorage.setItem(trackingPreference(),'yes');const saved=localStorage.getItem(pausePreference());if(saved==='unavailable'||saved==='off')pendingPause=saved;}catch{}el('logout').hidden=false;
      await refresh();showView('home');void refreshHistory();notice('');
    }catch(error){fault(error,{quiet,sessionProbe});}
  }
  async function perform(task){
    if(busy)return;busy=true;sequence++;syncHomeActions();
    try{await task();await refresh();notice('');}
    catch(error){fault(error);if(error.status===409&&model)try{await refresh()}catch(reloadError){fault(reloadError)}}finally{busy=false;updateSelection();checkLoad();syncHomeActions();}
  }
  async function orderAction(article,action,extra={}){
    const row=model?.orders.find(o=>o.id===article.dataset.id);if(!row)return;
    const data={action,expected_revision:row.revision,...extra};
    const signature=JSON.stringify([tenant,personId,row.id,data]);
    if(!actionKeys.has(signature))actionKeys.set(signature,crypto.randomUUID());
    await request(api+'/orders/'+row.id+'/actions','POST',{...data,idempotency_key:actionKeys.get(signature)});
  }
  const inviteMode=new URLSearchParams(location.search).get('primeiro-acesso')==='1';
  el('first-access').hidden=!inviteMode;
  function passwordVisibility(button,visible){
    const field=el(button.dataset.passwordToggle);if(!field)return;
    field.type=visible?'text':'password';button.setAttribute('aria-pressed',String(visible));button.setAttribute('aria-label',visible?'Ocultar senha':'Mostrar senha');
    button.innerHTML=visible?'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="m3 3 18 18M10.6 10.6a2 2 0 0 0 2.8 2.8M9.5 5.2A11.5 11.5 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.5 4.2M6 6C3.5 8.2 2 12 2 12s4 7 10 7a10 10 0 0 0 4-1"/></svg>':'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
  }
  document.querySelectorAll('[data-password-toggle]').forEach(button=>button.addEventListener('click',()=>passwordVisibility(button,el(button.dataset.passwordToggle).type==='password')));
  function clearPasswords(){
    document.querySelectorAll('#driver-auth [data-password-toggle]').forEach(button=>{el(button.dataset.passwordToggle).value='';passwordVisibility(button,false);});
  }
  function showActivation(verifyEmail=''){
    showAuth('activation');el('activate-form').hidden=!!verifyEmail;el('activate-verify').hidden=!verifyEmail;
    if(verifyEmail)el('activate-verify').elements.email.value=verifyEmail;
  }
  function showRecovery(email='',reset=false){
    showAuth('recovery');el('recovery-form').hidden=reset;el('recovery-reset').hidden=!reset;
    el(reset?'recovery-reset':'recovery-form').elements.email.value=email;
  }
  let authBusy=false;
  async function authTask(control,task){
    if(authBusy)return;authBusy=true;const buttons=[...el('driver-auth').querySelectorAll('button')].filter(b=>!b.disabled);
    buttons.forEach(b=>b.disabled=true);
    if(control)control.setAttribute('aria-busy','true');
    notice('');
    try{await task()}catch(error){notice(error.message||'Não foi possível concluir. Tente novamente.','error');}
    finally{authBusy=false;buttons.forEach(b=>b.disabled=false);if(control)control.removeAttribute('aria-busy');}
  }
  el('activate-link').onclick=()=>authTask(el('activate-link'),async()=>{
    const info=await request('/auth/features');
    if(!info.registration){notice('A criação de conta está temporariamente indisponível. Use uma conta Orion existente ou fale com a distribuidora.','error');return}
    const email=el('login').elements.username.value.trim();clearPasswords();showActivation();el('activate-form').elements.email.value=email;
  });
  el('activate-back').onclick=()=>{clearPasswords();showAuth('login');};
  el('forgot-link').onclick=()=>authTask(el('forgot-link'),async()=>{
    const info=await request('/auth/features');
    if(!info.passwordRecovery){notice('A recuperação de senha está temporariamente indisponível. Tente novamente mais tarde.','error');return}
    const email=el('login').elements.username.value.trim();clearPasswords();showRecovery(email);
  });
  el('recovery-back').onclick=()=>{clearPasswords();showAuth('login');};
  el('activate-form').addEventListener('submit',event=>{
    event.preventDefault();const f=event.target;
    void authTask(f.querySelector('button[type=submit]'),async()=>{
      const email=f.elements.email.value.trim().toLowerCase();
      await request('/auth/register','POST',{name:f.elements.name.value,email,password:f.elements.password.value});
      clearPasswords();showActivation(email);notice('Confirme o código enviado ao seu e-mail.','success');
    });
  });
  el('activate-verify').addEventListener('submit',event=>{
    event.preventDefault();const f=event.target;
    void authTask(f.querySelector('button[type=submit]'),async()=>{
      const email=f.elements.email.value.trim().toLowerCase();
      await request('/auth/verify','POST',{email,code:f.elements.code.value});
      f.elements.code.value='';clearPasswords();showAuth('login');el('login').elements.username.value=email;
      notice('E-mail confirmado. Entre com sua senha.','success');
    });
  });
  el('activate-resend').onclick=()=>{
    const f=el('activate-verify');if(!f.elements.email.reportValidity())return;
    void authTask(el('activate-resend'),async()=>{await request('/auth/verify/resend','POST',{email:f.elements.email.value.trim().toLowerCase()});notice('Solicitação recebida. Confira o e-mail.','success');});
  };
  el('recovery-form').addEventListener('submit',event=>{
    event.preventDefault();const f=event.target;
    void authTask(f.querySelector('button[type=submit]'),async()=>{
      const email=f.elements.email.value.trim().toLowerCase();
      await request('/auth/password/forgot','POST',{email});showRecovery(email,true);
      notice('Se o e-mail estiver cadastrado, você receberá um código.','success');
    });
  });
  el('recovery-resend').onclick=()=>{
    const f=el('recovery-reset');if(!f.elements.email.reportValidity())return;
    void authTask(el('recovery-resend'),async()=>{await request('/auth/password/forgot','POST',{email:f.elements.email.value.trim().toLowerCase()});notice('Se o e-mail estiver cadastrado, você receberá um código.','success');});
  };
  el('recovery-reset').addEventListener('submit',event=>{
    event.preventDefault();const f=event.target;
    void authTask(f.querySelector('button[type=submit]'),async()=>{
      const email=f.elements.email.value.trim().toLowerCase();
      await request('/auth/password/reset','POST',{email,code:f.elements.code.value,password:f.elements.password.value});
      f.elements.code.value='';clearPasswords();showAuth('login');el('login').elements.username.value=email;
      notice('Senha atualizada. Entre novamente.','success');
    });
  });
  el('login').addEventListener('submit',event=>{
    event.preventDefault();const form=event.target;
    void authTask(form.querySelector('button[type=submit]'),async()=>{
      try{await request('/auth/login','POST',{username:form.username.value,password:form.password.value});clearPasswords();await start();}
      catch(error){if(error.detail?.code==='email_confirmation_required'){clearPasswords();showActivation(form.username.value.trim().toLowerCase());notice('Confirme seu e-mail para entrar.');}else throw error;}
    });
  });
  el('retry').onclick=()=>start();
  el('auth-retry').onclick=()=>start({quiet:true});
  el('logout').onclick=async()=>{
    try{if(model&&model.state!=='off'){localPause(!active().length&&!reserved().length?'off':'unavailable');await flushPause();if(pendingPause){notice('Reconecte para confirmar a pausa antes de sair.');return;}}else stopWatch({forget:true});
      await request('/auth/logout','POST');location.reload();}catch(error){fault(error);}
  };
  el('workspace').addEventListener('click',event=>{
    const b=event.target.closest('button');if(!b||!model)return;
    if(b.dataset.view){showView(b.dataset.view);return}
    if(b.dataset.themeChoice){theme=b.dataset.themeChoice;storeAppearance();return}
    if(b.id==='contrast'){contrast=!contrast;storeAppearance();return}
    if(b.dataset.move){const i=loadOrder.indexOf(b.dataset.move),j=i+Number(b.dataset.direction);if(i>=0&&j>=0&&j<loadOrder.length){[loadOrder[i],loadOrder[j]]=[loadOrder[j],loadOrder[i]];drawLoadOrder()}return}
    const action=b.dataset.action,article=b.closest('article');if(!action)return;
    if(action==='focus'){focusId=article?.dataset.id||null;lastFocusShape='';showView('focus');return}
    if(action==='history'){void refreshHistory();return}
    if(action==='select-vehicle'){chooseVehicleOnHome();return;}
    if(action==='suggest'){suggest();return}
    if(action==='suggest-load'){loadOrder=orderedReserved().slice().sort((a,b)=>area(a).localeCompare(area(b),'pt-BR')).map(o=>o.id);drawLoadOrder();notice('Paradas agrupadas por bairro. Confira a sequência.');return}
    if(!article&&['unavailable','off'].includes(action)){if(!pendingPause){localPause(action);if(navigator.onLine)void refresh().catch(fault);}return;}
    if(!navigator.onLine||pendingPause){notice('Sem conexão. Reconecte antes de confirmar operações.');return}
    if(action==='unload'){const c=model.vehicle_capacity;if(c?.return_ids?.length&&!c.open_orders&&confirm('Confirma que os vasilhames foram descarregados fisicamente?'))void perform(()=>request(api+'/vehicle/unload','POST',{orders:c.return_ids,checked:true}));return;}
    if(action==='available'&&model.vehicle_capacity?.managed&&!model.vehicle_capacity.active_vehicle){chooseVehicleOnHome();notice('Selecione e confirme o veículo em uso.');return;}
    if(action==='release'&&article){const o=model.orders.find(r=>r.id===article.dataset.id);if(o&&confirm('Liberar o pedido para outros entregadores?'))void perform(()=>batchRequest('/reservations/release',{orders:[ref(o)]}));return;}
    if(!article&&action==='available'){
      if(busy||pendingPause||!allowTracking())return;
      permissionBlocked=false;geoStatus('');clearLocalKey();geoRetryAt=0;
      void perform(()=>request(api+'/shift','PUT',{state:'available'},12000));return;
    }
    void perform(async()=>{if(article){await orderAction(article,action)}else await request(api+'/shift','PUT',{state:action})});
  });
  el('workspace').addEventListener('input',event=>{
    const t=event.target;
    if(t.id==='available-filter'){availableFilter=t.value;const pos=t.selectionStart;renderAvailable();const n=el('available-filter');if(n){n.focus();n.setSelectionRange(pos,pos)}}
    if(t.name==='load'||t.name==='checked')checkLoad();
    if(t.name==='amount1'){const form=t.form,o=model?.orders.find(x=>x.id===form.closest('article')?.dataset.id);if(o){const a=Math.round(Number(t.value)*100);form.querySelector('[data-split-total]').textContent='Segunda forma: '+money(Math.max(0,o.total_cents-a))}}
  });
  el('workspace').addEventListener('change',event=>{
    const t=event.target;if(t.name==='pick'){if(t.checked)selected.add(t.value);else selected.delete(t.value);updateSelection()}
    if(t.name==='checked')checkLoad();
    if(t.name==='payment'){const box=t.form.querySelector('[data-split]');if(box){const split=t.value==='split';box.hidden=!split;box.querySelectorAll('input,select').forEach(i=>i.required=split)}}
  });
  el('workspace').addEventListener('submit',event=>{
    event.preventDefault();const f=event.target;if(!model||!navigator.onLine){notice('Reconecte para continuar.');return}
    if(f.id==='vehicle-form'){const vehicle_id=f.elements.vehicle_id.value;if(vehicle_id)void perform(()=>request(api+'/vehicle','PUT',{vehicle_id}));return;}
    if(f.id==='claim-form'){const orders=available().filter(o=>selected.has(o.id)).map(ref);if(!orders.length||el('claim-button').disabled)return;void perform(async()=>{await batchRequest('/reservations',{orders});selected.clear();});return}
    if(f.id==='load-form'){if(el('start-route').disabled)return;const orders=orderedReserved().map(ref),load=[...f.querySelectorAll('[data-variant]')].map(i=>({variant_id:i.dataset.variant,quantity:Number(i.value)}));void perform(async()=>{await batchRequest('/routes/start',{orders,load,checked:!!f.elements.checked.checked})}).then(()=>{if(active().length&&!reserved().length){focusId=null;showView('focus')}});return}
    const article=f.closest('article'),o=model.orders.find(r=>r.id===article?.dataset.id);if(!o)return;
    if(f.hasAttribute('data-absent')){void perform(()=>orderAction(article,'absent',{returned_to_stock:true}));return}
    if(!f.hasAttribute('data-delivery-confirm'))return;
    let method=f.elements.payment?.value||null,tenders=[];
    if(method==='split'){const a=Math.round(Number(f.elements.amount1.value)*100),m1=f.elements.method1.value,m2=f.elements.method2.value;if(!m1||!m2||m1===m2||!Number.isSafeInteger(a)||a<=0||a>=Number(o.total_cents)){notice('Confira os dois pagamentos.');return}tenders=[{method:m1,amount_cents:a},{method:m2,amount_cents:Number(o.total_cents)-a}];method=null}
    void perform(()=>orderAction(article,'complete',{payment_method:method,tenders,received:!!f.elements.received?.checked,containers_confirmed:!!f.elements.containers?.checked})).then(()=>{if(!active().some(x=>x.id===o.id)){focusId=null;renderFocus();void refreshHistory()}});
  });
  async function ensureKey(epoch){
    if(geoKey)return geoKey;
    if(geoStarting||!transmitAllowed()||Date.now()<geoRetryAt)return null;
    geoStarting=true;
    try{
      const result=await request(api+'/location','POST',{sharing_key:requestKey()},10000);
      if(epoch!==sharing||!transmitAllowed())return null;
      geoKey=result.sharing_key;geoRetryAt=0;geoBackoff=2000;return geoKey;
    }catch(error){
      if(epoch===sharing){
        if([401,403].includes(error.status))fault(error);
        else if(error.detail?.code==='gps_in_use'){geoRetryAt=Date.now()+35000;geoStatus('GPS ativo em outro dispositivo');}
        else if(error.status===409){scheduleRecovery();if(navigator.onLine&&!busy)void refresh().catch(fault);}
        else scheduleRecovery();
      }
      return null;
    }finally{if(epoch===sharing)geoStarting=false;}
  }
  async function sendLatest(epoch){
    if(epoch!==sharing||!transmitAllowed()||geoInFlight||!latestFix||Date.now()<geoRetryAt)return;
    const now=Date.now(),fix=latestFix;
    if(fix.stamp<now-25000||fix.stamp>now+10000||fix.stamp<=lastSentStamp||now-lastUpload<5000)return;
    geoInFlight=true;
    try{
      const key=await ensureKey(epoch);
      if(!key||epoch!==sharing||!transmitAllowed())return;
      lastUpload=Date.now();
      await request(api+'/location','PUT',{sharing_key:key,latitude:fix.latitude,longitude:fix.longitude,observed_at:new Date(fix.stamp).toISOString()},10000);
      if(epoch!==sharing||!transmitAllowed())return;
      lastSentStamp=fix.stamp;lastAck=Date.now();geoBackoff=2000;geoRetryAt=0;geoStatus('');
    }catch(error){
      if(epoch!==sharing)return;
      if([401,403].includes(error.status)){fault(error);return;}
      if(error.status===409){geoKey=null;clearLocalKey();scheduleRecovery();if(!busy)void refresh().catch(fault);}
      else if(error.status===422){latestFix=null;geoStatus('GPS · Aguardando nova posição');geoRead?.();}
      else scheduleRecovery('GPS · Sem confirmação');
    }finally{if(epoch===sharing)geoInFlight=false;}
  }
  async function startTracking(){
    if(!trackingAllowed()||geoActive||Date.now()<geoRetryAt)return;
    if(!nativeBridge&&!navigator.geolocation){pauseForPermission('Localização indisponível neste navegador.');return;}
    if(nativeBridge&&!transmitAllowed())return;
    geoActive=true;
    const epoch=++sharing,startedAt=Date.now();
    if(nativeBridge){
      const key=await ensureKey(epoch);
      if(epoch!==sharing||!trackingAllowed())return;
      if(!key){geoActive=false;return;}
      geoNative=true;nativeSince=Date.now();
      if(!nativePost({type:'start',tenant,sharing_key:key,csrf})){geoNative=false;stopWatch();scheduleRecovery();return;}
      geoTimer=setInterval(()=>{if(!document.hidden)nativePost({type:'status'});},3000);
      return;
    }
    const collect=position=>{
      if(epoch!==sharing||!trackingAllowed())return;
      const now=Date.now(),stamp=Number(position.timestamp),coords=position.coords;
      if(!Number.isFinite(stamp)||stamp<now-25000||stamp>now+10000||!Number.isFinite(coords?.latitude)||!Number.isFinite(coords?.longitude)||!Number.isFinite(coords?.accuracy)||coords.accuracy<0||coords.accuracy>150)return;
      lastFix=now;
      if(!latestFix||stamp>latestFix.stamp)latestFix={stamp,latitude:coords.latitude,longitude:coords.longitude};
      if(navigator.onLine)void sendLatest(epoch);
    };
    const fail=error=>{
      if(epoch!==sharing||!trackingAllowed())return;
      if(error.code===1)pauseForPermission('Permita a localização para ficar disponível.');
      else if(!lastAck||Date.now()-lastAck>15000)geoStatus(navigator.onLine?'GPS · Aguardando sinal':'Sem internet');
    };
    const options={enableHighAccuracy:true,maximumAge:0,timeout:15000};
    let readBusy=false;
    geoRead=()=>{if(readBusy||epoch!==sharing||!trackingAllowed())return;readBusy=true;navigator.geolocation.getCurrentPosition(p=>{readBusy=false;collect(p);},e=>{readBusy=false;fail(e);},options);};
    try{
      watch=navigator.geolocation.watchPosition(collect,fail,options);
      geoRead();
      geoTimer=setInterval(()=>{
        if(epoch!==sharing||!trackingAllowed())return;
        if(!document.hidden&&Date.now()-lastFix>=10000)geoRead?.();
        if(navigator.onLine)void sendLatest(epoch);
        if(navigator.onLine&&geoKey&&Date.now()-(lastAck||startedAt)>20000)geoStatus('GPS · Aguardando sinal');
      },3000);
    }catch(error){stopWatch();pauseForPermission('Localização indisponível neste navegador.');}
  }
  async function reconnect(){
    if(!csrf){if(!authBusy)await start({quiet:true});return;}
    if(busy&&!pendingPause)return;
    try{await refresh();if(!pendingPause&&trackingAllowed()){syncTracking();geoRead?.();void sendLatest(sharing);}}catch(error){fault(error);}
  }
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&navigator.onLine)void reconnect();});
  window.addEventListener('online',()=>{networkReady=false;syncHomeActions();void reconnect();});
  window.addEventListener('offline',()=>{networkReady=false;if(model?.state==='available')geoStatus('Sem internet');else if(pendingPause)geoStatus('Pausa aguardando conexão');notice('Sem conexão.');updateSelection();checkLoad();syncHomeActions();});
  window.addEventListener('storage',event=>{if(!personId||event.key!==pausePreference()||!['off','unavailable'].includes(event.newValue))return;pendingPause=event.newValue;localPause(event.newValue);if(navigator.onLine)void refresh().catch(fault);});
  window.addEventListener('pagehide',()=>{if(!geoNative)stopWatch();});
  window.addEventListener('pageshow',()=>{if(csrf&&navigator.onLine)void reconnect();});
  window.setInterval(()=>{if(!document.hidden&&navigator.onLine&&!busy){if(model||pendingPause)void reconnect();else if(!authBusy&&el('auth-retry').hidden===false)void start({quiet:true});}},15000);
  window.setInterval(()=>{if(trackingAllowed()&&!document.hidden&&!geoActive&&Date.now()>=geoRetryAt)syncTracking();},3000);
  void start({quiet:true});
})();
