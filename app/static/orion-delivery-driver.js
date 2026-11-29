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
  const actionKeys=new Map(), selected=new Set(), selectedVersions=new Map();
  let orderFilter='all',orderSort='oldest',orderGroup=false,lastQueueAt=0,queueError=false,queueRefreshBusy=false;
  const orderMarkupCache=new Map();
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
    geoStatus(message||(navigator.onLine?'Sincronizando pausa…':'Pausa aguardando conexão'));if(viewName==='more'&&model)renderSettings();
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
  let lastLoadShape='',lastLoadFingerprint='',routeSuggestion='',lastRouteSummary='',lastReturnsShape='';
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
  // Pix geometry: Simple Icons (Pix brand mark); original geometry, monochrome.
  const icons={settings:'<circle cx="12" cy="12" r="3"/><path d="M9.7 3h4.6l.6 2.6 2.3 1.3 2.5-.8 2.3 4-1.9 1.9v2.6l1.9 1.9-2.3 4-2.5-.8-2.3 1.3-.6 2H9.7l-.6-2-2.3-1.3-2.5.8-2.3-4 1.9-1.9V12L2 10.1l2.3-4 2.5.8 2.3-1.3L9.7 3Z" transform="translate(0 -.5) scale(1 .96)"/>',shield:'<path d="M12 3 4 6v6c0 5 8 9 8 9s8-4 8-9V6zM8.5 12l2.5 2.5 4.5-5"/>',lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3M12 14v3"/>',device:'<rect x="6" y="2" width="12" height="20" rx="3"/><path d="M10 18h4"/>',contrast:'<circle cx="12" cy="12" r="9"/><path d="M12 3v18a9 9 0 0 0 0-18Z" fill="currentColor"/>',activity:'<path d="M2 12h5l3-7 4 14 3-7h5"/>',right:'<path d="m9 18 6-6-6-6"/>',eye:'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',logout:'<path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5m5-12 4 4-4 4m-7-4h11"/>',pix:'<path fill="currentColor" stroke="none" d="M5.283 18.36a3.505 3.505 0 0 0 2.493-1.032l3.6-3.6a.684.684 0 0 1 .946 0l3.613 3.613a3.504 3.504 0 0 0 2.493 1.032h.71l-4.56 4.56a3.647 3.647 0 0 1-5.156 0L4.85 18.36ZM18.428 5.627a3.505 3.505 0 0 0-2.493 1.032l-3.613 3.614a.67.67 0 0 1-.946 0l-3.6-3.6A3.505 3.505 0 0 0 5.283 5.64h-.434l4.573-4.572a3.646 3.646 0 0 1 5.156 0l4.559 4.559ZM1.068 9.422 3.79 6.699h1.492a2.483 2.483 0 0 1 1.744.722l3.6 3.6a1.73 1.73 0 0 0 2.443 0l3.614-3.613a2.482 2.482 0 0 1 1.744-.723h1.767l2.737 2.737a3.646 3.646 0 0 1 0 5.156l-2.736 2.736h-1.768a2.482 2.482 0 0 1-1.744-.722l-3.613-3.613a1.77 1.77 0 0 0-2.444 0l-3.6 3.6a2.483 2.483 0 0 1-1.744.722H3.791l-2.723-2.723a3.646 3.646 0 0 1 0-5.156"/>',card:'<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 10h18M7 15h3"/>',up:'<path d="m6 14 6-6 6 6"/>',down:'<path d="m6 10 6 6 6-6"/>',plus:'<path d="M5 12h14M12 5v14"/>',minus:'<path d="M5 12h14"/>',phone:'<path d="M7 3H4a1 1 0 0 0-1 1c0 9 8 17 17 17a1 1 0 0 0 1-1v-3l-5-2-2 2c-4-2-5-3-7-7l2-2-2-5Z"/>',navigate:'<path d="m3 11 18-8-8 18-2-8-8-2Z"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',spark:'<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3Z"/>',warning:'<path d="M12 3 2 20h20L12 3Z M12 9v5m0 3v.1"/>',home:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',orders:'<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 3h6v4H9zM9 11h6M9 15h6"/>',route:'<circle cx="5" cy="18" r="3"/><circle cx="19" cy="6" r="3"/><path d="M8 18h6a4 4 0 0 0 0-8H9a4 4 0 0 1 0-8h4"/>',cash:'<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="12" cy="12" r="3"/>',more:'<circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/>',pin:'<path d="M20 10c0 6-8 11-8 11S4 16 4 10a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',check:'<path d="m5 12 4 4 10-10"/>',package:'<path d="m3 7 9-4 9 4v10l-9 4-9-4zM3 7l9 5 9-5M12 12v9"/>',sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/>',moon:'<path d="M20.9 13.4a9 9 0 0 1-10.3-10.3 9 9 0 1 0 10.3 10.3Z"/>',truck:'<rect x="2" y="4" width="13" height="13" rx="2"/><path d="M15 8h3l4 4v5h-3M6 17H5a3 3 0 0 0 6 0h4"/><circle cx="18" cy="17" r="3"/>'};
  const icon=n=>'<svg class="icon os-icon" aria-hidden="true" viewBox="0 0 24 24">'+(icons[n]||icons.orders)+'</svg>';
  document.querySelectorAll('[data-icon]').forEach(e=>e.innerHTML=icon(e.dataset.icon));
  let cashPeriod='today',cashMethod='all',cashOffset=0,cashData=null,cashSeq=0,cashBusy=false,cashFailed=false,cashAt=0,cashMarkup='';
  let viewName='home',focusId=null,historyData=null,historySequence=0,historyBusy=false,historyRetryAt=0,loadOrder=[],availableFilter='',lastQueueShape='',lastOfferShape='',lastFocusShape='';
  let theme='auto',contrast=false,navPreference='google',accountInfo=null,profileData=null,profileSeq=0,profileBusy=false,passwordBusy=false,passwordSeq=0,installPrompt=null;
  const navPreferenceKey=()=> 'orion-driver-navigation:'+tenant+':'+personId;
  try{theme=localStorage.getItem('orion-driver-theme')||'auto';contrast=localStorage.getItem('orion-driver-contrast')==='high';}catch{}
  function appearance(){const dark=theme==='dark'||theme==='auto'&&matchMedia('(prefers-color-scheme: dark)').matches;document.documentElement.dataset.theme=dark?'dark':'light';document.documentElement.dataset.contrast=contrast?'high':'normal';el('theme').innerHTML=icon(dark?'sun':'moon');el('theme').setAttribute('aria-label',dark?'Ativar modo claro':'Ativar modo escuro');el('theme').title=el('theme').getAttribute('aria-label');document.querySelectorAll('[data-theme-choice]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.themeChoice===theme)));el('contrast').setAttribute('aria-pressed',String(contrast));document.querySelector('meta[name=theme-color]').content=dark?'#0b0b0b':'#f5f8fc'}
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
  const routeStops=()=>active().slice().sort((a,b)=>(Number(a.route_position)||999)-(Number(b.route_position)||999));
  const nextStop=()=>routeStops().find(o=>o.status==='arrived')||routeStops()[0];
  function currentFocus(){return active().find(o=>o.id===focusId)||nextStop()}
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
  function navigationLink(o,label='Navegar'){
    const p=validRoutePoint(o.route_point)?o.route_point:null,a=o.address||{},destination=p?p.latitude+','+p.longitude:a.street&&a.city&&(a.number||a.no_number)?address(o):'';
    if(!destination)return '';
    const encoded=encodeURIComponent(destination);
    // For Waze address search without coordinates, leave destination selection to the driver.
    const url=navPreference==='waze'?'https://waze.com/ul?'+(p?'ll='+encoded+'&navigate=yes':'q='+encoded)+'&utm_source=orion':navPreference==='apple'?'https://maps.apple.com/?daddr='+encoded+'&dirflg=d':'https://www.google.com/maps/dir/?api=1&destination='+encoded;
    return '<a class="os-button driver-route-link" rel="noreferrer noopener" target="_blank" href="'+esc(url)+'">'+icon('navigate')+esc(label)+'</a>';
  }
  function callLink(o){return /^\+?[0-9]{7,15}$/.test(String(o.phone||''))?'<a class="secondary os-button driver-route-link" href="tel:'+esc(o.phone)+'">'+icon('phone')+'Ligar</a>':'';}
  function routePay(o){return o.pix_state==='confirmed'?'Pix conferido':o.pix_state==='pending'?'Pix a conferir':methods[o.payment_preference]||'Pagamento a combinar';}
  function operationalNotes(o){
    const tags=[];
    if(o.operator_note)tags.push('<div class="driver-route-note"><strong>Observação</strong><p>'+esc(o.operator_note)+'</p></div>');
    const exchanges=(o.container_items||[]).filter(i=>Number(i.exchange)>0);
    if(exchanges.length)tags.push('<div class="driver-route-note">'+icon('package')+'<span>Recolher '+esc(exchanges.map(i=>Number(i.exchange)+'× '+i.name).join(' · '))+'</span></div>');
    if(Number(o.change_for_cents)>Number(o.total_cents)&&o.payment_preference==='cash')tags.push('<div class="driver-route-note">'+icon('cash')+'<span>Levar troco de '+money(Number(o.change_for_cents)-Number(o.total_cents))+'</span></div>');
    if(['debit_card','credit_card'].includes(o.payment_preference)&&!o.pix_state)tags.push('<div class="driver-route-note">'+icon('cash')+'<span>Levar maquininha</span></div>');
    return tags.length?'<div class="driver-route-notes">'+tags.join('')+'</div>':'';
  }
  function focusMarkup(o){
    const position=o.route_position||routeStops().findIndex(x=>x.id===o.id)+1;
    return '<article class="card os-card os-delivery-dashboard-panel focus-card driver-focus-card" data-id="'+esc(o.id)+'">'+
      '<div class="driver-route-kicker"><span class="driver-route-number">'+esc(position)+'</span><div><small>Pedido #'+esc(code(o))+'</small><strong>Parada '+esc(position)+'</strong></div>'+statePill(o)+'</div>'+
      '<div class="focus-summary"><h1>'+esc(o.customer_name||'Cliente')+'</h1><p class="address">'+icon('pin')+'<span>'+esc(address(o)||'Endereço não informado')+'</span></p></div>'+
      '<div class="driver-route-contact">'+navigationLink(o)+callLink(o)+'</div>'+
      '<section class="driver-focus-section"><h2>Mercadorias</h2>'+itemList(o)+'</section>'+
      '<div class="driver-route-payment"><div><small>Valor do pedido</small><strong>'+money(Number(o.total_cents)||0)+'</strong></div><span class="driver-route-payment-method">'+icon('cash')+esc(routePay(o))+'</span></div>'+
      operationalNotes(o)+
      '<div class="focus-actions">'+(o.status==='arrived'?completion(o):actionButton('Cheguei ao endereço','arrive'))+'</div>'+
      '<details class="detail driver-route-exception"><summary>Cliente ausente ou devolução</summary><form data-absent><p class="hint warn">Registre somente após retornar fisicamente todos os produtos ao depósito.</p><label><input type="checkbox" required> Os produtos retornaram ao estoque</label><button class="secondary" type="submit">Registrar tentativa</button></form></details></article>';
  }
  function renderFocus(){const o=currentFocus(),shape=JSON.stringify(o);if(shape===lastFocusShape)return;focusId=o?.id||null;lastFocusShape=shape;el('focus-content').innerHTML=o?focusMarkup(o):empty('Rota concluída','Nenhuma entrega em andamento.',navButton('Voltar ao Dashboard','home'));}
  function showView(name){if(!model||passwordBusy)return;if(name!=='more')closePasswordForm();if(name==='focus'&&!active().length){name='route'}viewName=name;document.body.classList.toggle('focus-mode',name==='focus');document.querySelectorAll('.view').forEach(v=>v.hidden=v.id!=='view-'+name);document.querySelectorAll('.nav button').forEach(b=>{if(b.dataset.view===name||name==='focus'&&b.dataset.view==='route')b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});if(name==='focus')renderFocus();if(name==='cash'){renderCash();void refreshCash();}if(name==='more'){renderSettings();void refreshProfile();void refreshHistory();}if(name==='orders'){renderAvailable();if(!busy&&navigator.onLine)void reconnect();}if(name==='route'){renderRoute();renderLoad();if(!busy&&navigator.onLine)void reconnect();}syncRouteActions();window.scrollTo(0,0)}
  function fleetSelection(list){
    const c=model?.vehicle_capacity;if(!c?.managed)return {allowed:true,weight_g:null,space_percent:null};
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
    return {allowed:true,weight_g:weight,space_percent:space*100};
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
  const queueFresh=()=>navigator.onLine&&networkReady&&!queueError&&lastQueueAt>0&&Date.now()-lastQueueAt<45000;
  const normalize=value=>String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('pt-BR').trim();
  const neighborhood=o=>String(o.address?.neighborhood||'').trim();
  const regionKey=o=>neighborhood(o)?normalize(area(o)):'';
  const timeValue=o=>{const n=Date.parse(o.scheduled_at||o.created_at);return Number.isFinite(n)?n:Number.MAX_SAFE_INTEGER;};
  const oldest=(a,b)=>timeValue(a)-timeValue(b);
  const slotsRemaining=()=>Math.max(0,Number(model?.max_stops||0)-active().length-reserved().length);
  const canFit=o=>o.capacity_eligible!==false&&fleetSelection([o]).allowed;
  const availableNow=()=>model?.state==='available'&&!pendingPause;
  const managedCapacity=()=>!!model?.vehicle_capacity?.managed;
  const selectedOrders=()=>available().filter(o=>selected.has(o.id));
  function orderWeight(o){
    const rules=model?.vehicle_capacity?.active_vehicle?.rules;
    if(!Array.isArray(rules)||!o.items?.length)return null;
    const weights=new Map(rules.map(r=>[String(r.variant_id),Number(r.unit_weight_g)]));let total=0;
    for(const i of o.items){const w=weights.get(String(i.variant_id)),q=Number(i.quantity);if(!Number.isFinite(w)||w<=0||!Number.isFinite(q)||q<=0)return null;total+=w*q;}
    return total;
  }
  const distanceText=band=>({1:'Até 1 km',3:'1–3 km',5:'3–5 km',10:'5–10 km',20:'10–20 km',21:'Mais de 20 km'})[band]||'';
  const scheduledLabel=o=>{const d=Date.parse(o.scheduled_at);return Number.isFinite(d)?'Agendado · '+new Date(d).toLocaleString('pt-BR',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}):'';};
  function waitLabel(o){
    const t=Date.parse(o.created_at);if(!Number.isFinite(t))return '';
    const m=Math.max(0,Math.floor((Date.now()-t)/60000));
    return m<1?'Agora':m<60?'Há '+m+' min':'Há '+Math.floor(m/60)+'h'+(m%60?' '+m%60+'min':'');
  }
  function compatibleGroups(rows){
    const groups=new Map(),result=new Set();
    if(slotsRemaining()<2)return result;
    for(const o of rows){const k=regionKey(o);if(k&&canFit(o)){if(!groups.has(k))groups.set(k,[]);groups.get(k).push(o);}}
    for(const group of groups.values())for(let i=0;i<group.length;i++)for(let j=i+1;j<group.length;j++){
      if(result.has(group[i].id)&&result.has(group[j].id))continue;
      if(fleetSelection([group[i],group[j]]).allowed){result.add(group[i].id);result.add(group[j].id);}
    }
    return result;
  }
  function visibleOrders(rows=available(),groupable=compatibleGroups(rows)){
    const q=normalize(availableFilter);
    return rows.filter(o=>{
      if(q&&!normalize(area(o)+' '+itemsText(o)+' '+code(o)).includes(q))return false;
      if(orderFilter==='fit'&&(!managedCapacity()||!canFit(o)))return false;
      if(orderFilter==='scheduled'&&!o.scheduled_at)return false;
      if(orderFilter==='groupable'&&!groupable.has(o.id))return false;
      return true;
    }).sort((a,b)=>{
      if(orderGroup||orderSort==='area'){const x=area(a).localeCompare(area(b),'pt-BR');if(x)return x;}
      if(orderSort==='distance'){const x=(Number(a.distance_band)||99)-(Number(b.distance_band)||99);if(x)return x;}
      if(orderSort==='value'){const x=Number(b.total_cents)-Number(a.total_cents);if(x)return x;}
      if(orderSort==='weight'){const x=(orderWeight(a)??Infinity)-(orderWeight(b)??Infinity);if(x)return x;}
      return oldest(a,b);
    });
  }
  function clearOrderSelection(){selected.clear();selectedVersions.clear();}
  function selectOrder(o,on=true){
    if(!on){selected.delete(o.id);selectedVersions.delete(o.id);return;}
    if(!canFit(o)||!availableNow()||!slotsRemaining())return;
    selected.add(o.id);selectedVersions.set(o.id,o.revision);
  }
  function reconcileSelection(){
    const rows=available();let changed=false;
    for(const id of selected){const o=rows.find(r=>r.id===id);
      if(!o||!canFit(o)||selectedVersions.get(id)!==o.revision||!availableNow()){selected.delete(id);selectedVersions.delete(id);changed=true;}}
    if(changed)notice('A fila mudou. Confira os pedidos selecionados.');
  }
  function orderHTML(id,markup){
    const n=el(id);if(!n)return;
    const previous=orderMarkupCache.get(id);
    if(previous?.node===n&&previous.markup===markup)return;
    if(id==='claim-rows'){
      const focus=document.activeElement,card=focus?.closest?.('[data-available-id]'),focusId=card?.dataset.availableId,focusType=focus?.matches('input')?'input':focus?.matches('summary')?'summary':focus?.matches('[data-action=claim-one]')?'button[data-action=claim-one]':null;
      const open=new Set([...n.querySelectorAll('[data-available-id] details[open]')].map(d=>d.closest('[data-available-id]').dataset.availableId));
      n.innerHTML=markup;
      for(const c of n.querySelectorAll('[data-available-id]')){if(open.has(c.dataset.availableId)&&c.querySelector('details'))c.querySelector('details').open=true;if(c.dataset.availableId===focusId&&focusType)c.querySelector(focusType)?.focus({preventScroll:true});}
    }else n.innerHTML=markup;
    orderMarkupCache.set(id,{node:n,markup});
  }
  function updateOrdersSync(){
    const n=el('orders-sync');if(!n)return;
    const fresh=queueFresh(),label=!navigator.onLine?'Sem conexão':fresh?'Atualizado':queueError?'Reconectando':'Conectando';
    if(n.textContent!==label)n.textContent=label;n.dataset.fresh=String(fresh);
  }
  function orderMetric(label,value,symbol,filter,tone){
    return '<button type="button" class="os-card os-delivery-dashboard-metric" data-density="compact" data-tone="'+tone+'" data-order-filter="'+filter+'" title="Filtrar: '+esc(label)+'" aria-pressed="'+String(orderFilter===filter)+'"'+(filter==='fit'&&!managedCapacity()?' disabled':'')+'><span class="os-delivery-dashboard-metric-label">'+homeIcon(symbol)+'<span>'+esc(label)+'</span></span><strong>'+esc(value)+'</strong></button>';
  }
  function orderCapacity(){
    const c=model.vehicle_capacity,v=c?.active_vehicle,slots=slotsRemaining();
    const remaining=c?.managed&&v&&c.remaining_g!=null?kg(c.remaining_g):null;
    const slotText=slots+' '+(slots===1?'parada livre':'paradas livres');
    return '<div class="driver-order-capacity"><span class="os-square-icon">'+icon('truck')+'</span><div><strong>'+esc(v?.label||'Capacidade de entregas')+'</strong><small>'+esc(remaining?remaining+' livres · '+slotText:c?.managed&&!v?'Selecione o veículo':slotText+(c?.managed?'':' · Peso não configurado'))+'</small></div>'+(c?.managed&&!v?'<button type="button" class="os-button secondary" data-action="select-vehicle">Selecionar</button>':'')+'</div>';
  }
  function orderCard(o,groupable){
    const eligible=canFit(o),weight=orderWeight(o),grouped=groupable.has(o.id);
    const distance=distanceText(o.distance_band),wait=waitLabel(o),scheduled=scheduledLabel(o),payment=o.pix_state==='confirmed'?'Pix conferido':o.pix_state==='pending'?'Pix a conferir':methods[o.payment_preference]||'A combinar';
    const tags=[scheduled?'<span class="driver-order-tag">'+icon('clock')+esc(scheduled)+'</span>':'',
      distance?'<span class="driver-order-tag" title="Distância aproximada em linha reta">'+icon('pin')+esc(distance)+' aprox.</span>':'',
      grouped?'<span class="driver-order-tag">'+icon('route')+'Mesmo bairro</span>':'',
      Number(o.return_units)>0?'<span class="driver-order-tag">'+icon('package')+'Recolher '+esc(o.return_units)+'</span>':''].join('');
    const items=o.items||[],itemRows=items.slice(0,3).map(i=>'<li><strong>'+esc(i.quantity)+'×</strong><span>'+esc([i.name,i.variant].filter(Boolean).join(' · '))+'</span></li>').join('');
    const extra=items.slice(3);
    return '<article class="card os-card driver-available-card" data-available-id="'+esc(o.id)+'" data-eligible="'+String(eligible)+'">'+
      '<div class="driver-order-card-top"><span class="code">#'+esc(code(o))+'</span>'+(wait?'<small>'+esc(wait)+'</small>':'')+
      '<span class="driver-order-fit" data-tone="'+(eligible&&managedCapacity()?'good':eligible?'neutral':'warn')+'">'+icon(eligible?'check':'warning')+esc(eligible?(managedCapacity()?'Compatível':'Disponível'):'Não cabe')+'</span></div>'+
      '<div class="driver-order-destination"><div><h3>'+esc(neighborhood(o)||'Bairro não informado')+'</h3><small>'+esc([o.address?.city,o.address?.state].filter(Boolean).join(' · '))+'</small></div><div class="driver-order-amount"><small>Valor do pedido</small><strong class="driver-order-value">'+money(Number(o.total_cents)||0)+'</strong></div></div>'+
      '<ul class="driver-order-items">'+(itemRows||'<li>Produtos a conferir</li>')+'</ul>'+
      (extra.length?'<details class="driver-order-details"><summary>Mais '+extra.length+' produto(s)</summary><ul class="driver-order-items">'+extra.map(i=>'<li><strong>'+esc(i.quantity)+'×</strong><span>'+esc([i.name,i.variant].filter(Boolean).join(' · '))+'</span></li>').join('')+'</ul></details>':'')+
      '<div class="driver-order-info"><span>'+icon('cash')+esc(payment)+'</span>'+(weight!=null?'<span>'+icon('truck')+esc(kg(weight))+'</span>':'')+(o.payment_preference==='cash'&&Number(o.change_for_cents)>Number(o.total_cents)?'<span>'+esc('Troco '+money(Number(o.change_for_cents)-Number(o.total_cents)))+'</span>':'')+'</div>'+
      (tags?'<div class="driver-order-tags">'+tags+'</div>':'')+
      (!eligible?'<p class="driver-order-reason">'+esc(o.capacity_reason||fleetSelection([o]).reason||'Capacidade insuficiente.')+'</p>':'')+
      '<div class="driver-order-actions"><label class="driver-order-pick"><input type="checkbox" name="pick" value="'+esc(o.id)+'" aria-label="Selecionar pedido '+esc(code(o))+'"'+(!eligible?' disabled':'')+'>Selecionar</label>'+
      '<button type="button" data-action="claim-one" class="os-button secondary"'+(!eligible?' disabled':'')+'>Assumir</button></div></article>';
  }
  function renderAvailable(){
    if(!model)return;updateOrdersSync();if(!model.route_v2)return;
    const host=el('available-orders'),list=available();
    if(!el('order-metrics')){
      orderMarkupCache.clear();
      host.innerHTML='<div id="order-metrics" class="os-delivery-dashboard-metrics" aria-label="Indicadores dos pedidos"></div>'+
        '<div id="order-capacity"></div><section id="order-controls" class="card os-card driver-order-controls" hidden>'+
        '<div class="driver-orders-toolbar"><h2>Pedidos disponíveis</h2><button type="button" class="os-button secondary" data-action="suggest">'+icon('spark')+'Sugerir pedidos</button></div>'+
        '<label class="driver-order-search">'+icon('search')+'<input id="available-filter" type="search" autocomplete="off" maxlength="120" aria-label="Buscar por bairro, produto ou pedido" placeholder="Buscar bairro ou produto"></label>'+

        '<div class="driver-order-sort"><label><span>Ordenar</span><select id="order-sort"><option value="oldest">Mais antigos</option><option value="distance">Mais próximos</option><option value="value">Maior valor</option><option value="weight">Menor carga</option><option value="area">Por bairro</option></select></label><button type="button" class="secondary" data-action="orders-group" aria-pressed="false">'+icon('route')+'Agrupar</button></div></section>'+
        '<form id="claim-form"><div id="order-result-count" class="driver-order-count" hidden></div><div id="claim-rows"></div><div id="order-selection" class="selection-bar driver-order-selection" hidden><div class="driver-selection-top"><p id="selection-summary" role="status"></p><button type="button" data-action="clear-selection" class="secondary">Limpar</button></div><p id="selection-projection" hidden></p><p id="selection-warning" class="driver-order-reason" role="status" hidden></p><button type="submit" class="os-button" id="claim-button" disabled>Assumir selecionados</button></div></form>';
      el('available-filter').value=availableFilter;el('order-sort').value=orderSort;
    }
    reconcileSelection();
    if(orderFilter==='fit'&&!managedCapacity())orderFilter='all';
    const groupable=compatibleGroups(list),fit=list.filter(canFit).length;
    orderHTML('order-metrics',orderMetric('Disponíveis',list.length,'orders','all','primary')+orderMetric('Compatíveis',managedCapacity()?fit:'—','check','fit','success')+orderMetric('Agendados',list.filter(o=>o.scheduled_at).length,'clock','scheduled','warning')+orderMetric('Agrupáveis',groupable.size,'route','groupable','violet'));
    orderHTML('order-capacity',availableNow()?orderCapacity():'');
    el('order-controls').hidden=!list.length;
    for(const b of host.querySelectorAll('[data-order-filter]')){b.setAttribute('aria-pressed',String(b.dataset.orderFilter===orderFilter));if(b.dataset.orderFilter==='fit')b.disabled=!managedCapacity();}
    const group=host.querySelector('[data-action=orders-group]');group.setAttribute('aria-pressed',String(orderGroup));
    const visible=visibleOrders(list,groupable),count=el('order-result-count');count.hidden=!list.length;
    count.textContent=visible.length+' '+(visible.length===1?'pedido':'pedidos')+(visible.length!==list.length?' de '+list.length:'');
    let markup='',previous=null;
    for(const o of visible){if(orderGroup){const name=area(o)||'Bairro não informado';if(name!==previous){markup+='<h3 class="driver-order-group">'+esc(name)+'</h3>';previous=name;}}markup+=orderCard(o,groupable);}
    if(!markup){const title=list.length?'Nenhum resultado':!queueFresh()?'Fila indisponível':availableNow()?'Nenhum pedido disponível':'Pedidos pausados',desc=list.length?'Experimente outros filtros.':!queueFresh()?'Aguardando conexão para consultar os pedidos.':availableNow()?'Novos pedidos aparecerão automaticamente.':'Fique disponível para receber novas entregas.';
      const action=list.length?'<button type="button" class="os-button secondary" data-action="orders-reset">Limpar filtros</button>':availableNow()?'':navButton('Voltar ao Dashboard','home');
      markup='<div class="card os-card os-delivery-dashboard-panel driver-orders-empty"><div class="os-delivery-dashboard-empty">'+homeIcon('orders')+'<h3>'+title+'</h3><p>'+desc+'</p>'+action+'</div></div>';
    }
    orderHTML('claim-rows',markup);
    updateSelection();
  }
  function updateSelection(){
    updateOrdersSync();const form=el('claim-form');if(!form||!model)return;
    const list=selectedOrders(),units=list.reduce((n,o)=>n+(o.items||[]).reduce((s,i)=>s+Number(i.quantity||0),0),0),fit=fleetSelection(list),slots=slotsRemaining();
    const online=queueFresh()&&availableNow()&&!busy&&!pendingPause,blocked=!online||!slots;
    const warning=!list.length?'':list.length>slots?'Limite de '+slots+' novas paradas.':!fit.allowed?fit.reason:!online?'Aguarde a atualização da fila para confirmar.':'';
    const summary=el('selection-summary'),projection=el('selection-projection'),message=el('selection-warning'),selection=el('order-selection');
    selection.hidden=!list.length;
    summary.textContent=list.length+' selecionado(s) · '+units+' unidade(s) · '+money(list.reduce((n,o)=>n+Number(o.total_cents||0),0))+' em pedidos';
    projection.hidden=!list.length||fit.weight_g==null||!fit.allowed;projection.textContent=projection.hidden?'':'Carga após separar: '+kg(fit.weight_g)+' · '+pct(fit.space_percent)+' do espaço';
    message.hidden=!warning;message.textContent=warning;
    el('claim-button').disabled=!list.length||!!warning||list.some(o=>!canFit(o)||selectedVersions.get(o.id)!==o.revision);
    const suggestButton=el('order-controls')?.querySelector('[data-action=suggest]');if(suggestButton)suggestButton.disabled=blocked||!visibleOrders().some(canFit);
    const byId=new Map(available().map(o=>[o.id,o]));
    for(const card of form.querySelectorAll('[data-available-id]')){
      const o=byId.get(card.dataset.availableId),checked=!!o&&selected.has(o.id),eligible=!!o&&canFit(o);
      card.dataset.selected=String(checked);const pick=card.querySelector('input[name=pick]'),one=card.querySelector('[data-action=claim-one]');
      if(pick){pick.checked=checked;pick.disabled=!eligible||blocked;}
      if(one)one.disabled=!eligible||blocked||(list.length>0&&!checked)||list.length>1;
    }
  }
  function suggest(){
    if(!queueFresh()||busy||!availableNow())return;
    const n=slotsRemaining(),list=visibleOrders().filter(canFit);if(!list.length||!n)return;
    const groups=new Map();for(const o of list){const k=regionKey(o)||'unknown:'+o.id;if(!groups.has(k))groups.set(k,[]);groups.get(k).push(o);}
    let best=[];
    const score=rows=>[rows.length,-Math.min(...rows.map(timeValue)),-rows.reduce((s,o)=>s+(Number(o.distance_band)||99),0)];
    const better=(a,b)=>{if(!b.length)return !!a.length;const x=score(a),y=score(b);return x.some((v,i)=>v!==y[i]&&x.slice(0,i).every((z,j)=>z===y[j])&&v>y[i]);};
    for(const group of groups.values()){
      const sorted=group.slice().sort(oldest);
      for(const seed of sorted.slice(0,12)){
        const candidate=[];
        for(const o of [seed,...sorted.filter(r=>r.id!==seed.id)]){if(candidate.length<n&&fleetSelection([...candidate,o]).allowed)candidate.push(o);}
        if(better(candidate,best))best=candidate;
      }
    }
    clearOrderSelection();for(const o of best)selectOrder(o);updateSelection();
    if(best.length)notice(best.length>1?'Sugestão por bairro, tempo de espera e capacidade. Confira a seleção.':'Pedido sugerido. Confira a seleção.');
  }
  async function claimOrders(rows){
    if(!queueFresh()||busy||!availableNow()||!rows.length||rows.length>slotsRemaining()||rows.some(o=>!canFit(o))||!fleetSelection(rows).allowed)return;
    const ids=rows.map(o=>o.id);let committed=false;
    await perform(async()=>{await batchRequest('/reservations',{orders:rows.map(ref)});committed=true;clearOrderSelection();});
    if(committed&&model&&ids.every(id=>reserved().some(o=>o.id===id)))showView('route');
    else if(committed&&model)notice('Pedido separado. Atualize a fila antes de iniciar a carga.');
  }
  function groupedReserved(){
    const map=new Map();
    for(const o of reserved())for(const i of o.items||[]){const prev=map.get(i.variant_id);map.set(i.variant_id,{name:[i.name,i.variant].filter(Boolean).join(' · '),quantity:(prev?.quantity||0)+Number(i.quantity)});}
    return map;
  }
  function orderedReserved(){const rows=reserved();loadOrder=loadOrder.filter(id=>rows.some(o=>o.id===id));for(const o of rows)if(!loadOrder.includes(o.id))loadOrder.push(o.id);return loadOrder.map(id=>rows.find(o=>o.id===id));}
  function validRoutePoint(p){return !!p&&typeof p.latitude==='number'&&typeof p.longitude==='number'&&Number.isFinite(p.latitude)&&Number.isFinite(p.longitude)&&Math.abs(p.latitude)<=90&&Math.abs(p.longitude)<=180;}
  function directKm(a,b){const r=Math.PI/180,h=Math.sin((b.latitude-a.latitude)*r/2)**2+Math.cos(a.latitude*r)*Math.cos(b.latitude*r)*Math.sin((b.longitude-a.longitude)*r/2)**2;return 6371*2*Math.asin(Math.sqrt(Math.max(0,Math.min(1,h))));}
  function suggestSequence(){
    const rows=orderedReserved();if(rows.length<2||busy)return;
    const origin=model.route_origin,stamp=Date.parse(origin?.observed_at);
    if(rows.length<=5&&validRoutePoint(origin)&&Number.isFinite(stamp)&&Date.now()-stamp<30000&&Date.now()-stamp>-10000&&rows.every(o=>validRoutePoint(o.route_point))){
      let best=[],bestCost=Infinity;
      function visit(left,chosen,from,cost){if(cost>=bestCost)return;if(!left.length){best=chosen;bestCost=cost;return;}for(const o of left)visit(left.filter(x=>x.id!==o.id),[...chosen,o],o.route_point,cost+directKm(from,o.route_point));}
      visit(rows,[],origin,0);
      loadOrder=(best.length===rows.length?best:rows).map(o=>o.id);routeSuggestion='Sequência sugerida por distância em linha reta · '+new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1}).format(bestCost)+' km aprox.';
    }else{
      const groups=new Map();for(const o of rows){const k=neighborhood(o)?regionKey(o):o.id;if(!groups.has(k))groups.set(k,[]);groups.get(k).push(o);}
      loadOrder=[...groups.values()].flat().map(o=>o.id);routeSuggestion='Paradas agrupadas por bairro.';
    }
    const form=el('load-form');if(form)form.elements.checked.checked=false;drawLoadOrder();checkLoad();
  }
  function drawLoadOrder(){
    const n=el('load-sequence');if(!n)return;
    const focus=document.activeElement,moveId=focus?.dataset.move,dir=focus?.dataset.direction,rows=orderedReserved();
    n.innerHTML=rows.map((o,i)=>'<article class="driver-load-stop" data-id="'+esc(o.id)+'">'+
      '<span class="driver-route-number">'+(i+1)+'</span><div class="driver-load-stop-content"><strong>'+esc(o.customer_name||'Cliente')+'</strong><small>'+esc(area(o)||'Endereço a conferir')+'</small><small>'+esc(itemsText(o))+'</small></div>'+
      '<div class="driver-reorder"><button type="button" class="secondary" aria-label="Subir parada '+(i+1)+'" data-move="'+esc(o.id)+'" data-direction="-1" '+(i===0?'disabled':'')+'>'+icon('up')+'</button><button type="button" class="secondary" aria-label="Descer parada '+(i+1)+'" data-move="'+esc(o.id)+'" data-direction="1" '+(i===rows.length-1?'disabled':'')+'>'+icon('down')+'</button></div>'+
      '<details class="driver-load-stop-details"><summary>Detalhes</summary><p class="address">'+icon('pin')+'<span>'+esc(address(o)||'Endereço não informado')+'</span></p>'+operationalNotes(o)+'<button class="secondary" type="button" data-action="release">Liberar pedido</button></details></article>').join('');
    const message=el('route-suggestion');message.hidden=!routeSuggestion;message.textContent=routeSuggestion;
    if(moveId){const controls=[...n.querySelectorAll('[data-move]')].filter(x=>x.dataset.move===moveId&&!x.disabled);(controls.find(x=>x.dataset.direction===dir)||controls[0])?.focus({preventScroll:true});}
    syncRouteActions();
  }
  function routeMetric(label,value,symbol,tone){return '<div class="os-card os-delivery-dashboard-metric" data-density="compact" data-tone="'+tone+'"><span class="os-delivery-dashboard-metric-label">'+homeIcon(symbol)+'<span>'+esc(label)+'</span></span><strong>'+esc(value)+'</strong></div>';}
  function progressSummary(){
    const stops=active(),rows=model?.route_progress;
    if(!stops.length||!Array.isArray(rows)||!rows.length||!stops.every(o=>o.route_batch_id&&rows.some(r=>r.id===o.route_batch_id)))return null;
    const ids=new Set(stops.map(o=>o.route_batch_id)),matched=rows.filter(r=>ids.has(r.id));
    const total=matched.reduce((n,r)=>n+Number(r.total),0),completed=matched.reduce((n,r)=>n+Number(r.completed),0),remaining=matched.reduce((n,r)=>n+Number(r.remaining),0);
    if(!Number.isSafeInteger(total)||!Number.isSafeInteger(completed)||remaining!==stops.length||total<completed+remaining||completed<0||!total)return null;
    return {total,completed,remaining,other:total-completed-remaining};
  }
  function renderRoute(){
    if(!model)return;
    const a=routeStops(),r=reserved(),c=model.vehicle_capacity,progress=progressSummary(),arrived=a.filter(o=>o.status==='arrived').length;
    const label=a.length?'Rota em andamento':r.length?'Preparação da rota':'Nenhuma rota iniciada';
    el('route-state').textContent=label;el('route-state').dataset.active=String(a.length>0);
    const summary=JSON.stringify([r.length,a.length,arrived,progress]);
    if(lastRouteSummary!==summary){el('route-metrics').innerHTML=routeMetric('Separados',r.length,'package','warning')+routeMetric('Restantes',a.length,'route','primary')+routeMetric('No endereço',arrived,'pin','primary')+routeMetric('Concluídas na rota',progress?progress.completed:a.length?'—':0,'check','success');lastRouteSummary=summary;}
    el('focus-button').hidden=true;
    const shape=JSON.stringify([a,r.length>0,progress,model.state,queueFresh()]);
    if(shape!==lastQueueShape){
      const next=nextStop();
      if(a.length&&next){
        const others=a.filter(o=>o.id!==next.id);
        const bar=progress?'<div class="driver-route-progress"><div><strong>'+progress.completed+' de '+progress.total+' entregas concluídas</strong><span>'+Math.round(progress.completed/progress.total*100)+'%</span></div><progress aria-label="Entregas concluídas" value="'+progress.completed+'" max="'+progress.total+'"></progress>'+(progress.other?'<small>'+progress.other+' encerrada(s) sem entrega</small>':'')+'</div>':'';
        el('queue').innerHTML=homePanel('Rota atual',bar+'<article class="driver-route-next" data-id="'+esc(next.id)+'"><div class="driver-route-kicker"><span class="driver-route-number">'+esc(next.route_position||a.indexOf(next)+1)+'</span><div><small>Próxima parada</small><strong>Pedido #'+esc(code(next))+'</strong></div>'+statePill(next)+'</div><h3>'+esc(next.customer_name||'Cliente')+'</h3><p class="address">'+icon('pin')+'<span>'+esc(address(next)||'Endereço a conferir')+'</span></p><p class="driver-route-products">'+esc(itemsText(next))+'</p><div class="driver-route-payment"><div><small>Valor do pedido</small><strong>'+money(Number(next.total_cents)||0)+'</strong></div><span>'+esc(routePay(next))+'</span></div>'+operationalNotes(next)+'<div class="driver-route-contact">'+navigationLink(next)+callLink(next)+'</div><button class="os-button" type="button" data-action="focus">'+(next.status==='arrived'?'Finalizar entrega':'Abrir entrega')+'</button></article>'+
          (others.length?'<div class="driver-route-timeline"><h3>Próximas paradas</h3>'+others.map(o=>'<article class="driver-route-stop" data-id="'+esc(o.id)+'"><span class="driver-route-number">'+esc(o.route_position||a.indexOf(o)+1)+'</span><div><strong>'+esc(o.customer_name||'Cliente')+'</strong><small>'+esc(area(o)||'Endereço a conferir')+'</small><small>'+esc(itemsText(o))+'</small></div><button type="button" class="secondary" data-action="focus" aria-label="Abrir entrega '+esc(code(o))+'">Ver</button></article>').join('')+'</div>':''),'driver-active-panel');
      }else if(r.length)el('queue').replaceChildren();
      else el('queue').innerHTML='<section class="card os-card os-delivery-dashboard-panel driver-route-empty"><div class="os-delivery-dashboard-empty">'+homeIcon('route')+'<h3>'+(queueFresh()?'Nenhuma entrega em rota':'Rota indisponível')+'</h3><p>'+(queueFresh()?'Assuma pedidos para montar sua próxima rota.':'Aguardando atualização da fila.')+'</p>'+navButton('Ver pedidos','orders')+'</div></section>';
      lastQueueShape=shape;
    }
    const returns=JSON.stringify([c?.return_ids,c?.open_orders,c?.return_quantities,a.length,r.length]);
    if(returns!==lastReturnsShape){
      const units=Object.values(c?.return_quantities||{}).reduce((n,v)=>n+Number(v),0);
      el('route-returns').innerHTML=c?.return_ids?.length&&!a.length&&!r.length&&!c.open_orders?homePanel('Retorno ao depósito','<div class="driver-route-note">'+icon('package')+'<span>'+esc(units)+' vasilhame(s) a descarregar</span></div>'+homeAction('Confirmar descarga','unload',true),'driver-route-return'):'';
      lastReturnsShape=returns;
    }
    syncRouteActions();
  }
  function renderLoad(){
    const rows=reserved(),onRoute=active().length>0,c=model.vehicle_capacity,expected=groupedReserved(),v=c?.active_vehicle;
    const fingerprint=JSON.stringify([rows.map(o=>[o.id,o.revision,(o.items||[]).map(i=>[i.variant_id,i.quantity])]),v?.id,c?.full_quantities,c?.return_quantities]);
    const shape=JSON.stringify([rows,onRoute,c?.active_vehicle?.id,c?.allowed,c?.reason,c?.weight_g,c?.space_percent,c?.remaining_g,c?.full_quantities,c?.return_quantities]);
    if(shape===lastLoadShape){checkLoad();return;}
    const old=el('load-form'),same=fingerprint===lastLoadFingerprint,draft=same&&old?Object.fromEntries([...old.querySelectorAll('[data-variant]')].map(i=>[i.dataset.variant,i.value])):{};
    const checked=same&&old?.elements.checked.checked;
    if(!same)routeSuggestion='';
    lastLoadShape=shape;lastLoadFingerprint=fingerprint;
    if(!rows.length){el('route-load').replaceChildren();loadOrder=[];return;}
    const units=[...expected.values()].reduce((n,i)=>n+i.quantity,0);
    const cap=c?.managed&&v?'<div class="driver-route-capacity">'+homeIcon('truck')+'<div><strong>'+esc(v.label)+'</strong><small>'+esc(c.weight_g==null?'Peso não disponível':kg(c.weight_g)+' comprometidos · '+kg(c.remaining_g)+' livres')+'</small></div><span>'+pct(c.space_percent)+'</span></div>':'';
    el('route-load').innerHTML='<section class="card os-card os-delivery-dashboard-panel driver-load-panel"><header><div><h2>Conferir carga</h2><p>'+rows.length+' '+(rows.length===1?'pedido separado':'pedidos separados')+' · '+units+' unidade(s)</p></div><span id="load-count" class="driver-load-count">0/'+expected.size+'</span></header>'+cap+
      (onRoute?'<p class="driver-order-reason">Conclua a rota atual antes de iniciar outra.</p>':'')+
      '<form id="load-form"><div class="driver-load-lines">'+[...expected].map(([id,i])=>'<div class="driver-load-line"><div><strong>'+esc(i.name)+'</strong><small>Esperado: '+i.quantity+'</small><small id="mark-'+esc(id)+'"></small></div><div class="driver-load-stepper"><button type="button" class="secondary" data-load-adjust="-1" data-load-id="'+esc(id)+'" aria-label="Diminuir '+esc(i.name)+'">'+icon('minus')+'</button><input aria-label="Quantidade carregada de '+esc(i.name)+'" name="load" data-variant="'+esc(id)+'" type="number" min="0" max="150000" step="1" inputmode="numeric" required value="'+esc(draft[id]??'')+'"><button type="button" class="secondary" data-load-adjust="1" data-load-id="'+esc(id)+'" aria-label="Aumentar '+esc(i.name)+'">'+icon('plus')+'</button></div></div>').join('')+'</div>'+
      '<div class="driver-load-sequence-header"><h3>Sequência das entregas</h3><button class="secondary" type="button" data-action="suggest-load"'+(rows.length<2?' disabled':'')+'>'+icon('spark')+'Sugerir ordem</button></div><p id="route-suggestion" class="driver-route-suggestion" hidden></p><div id="load-sequence"></div>'+
      '<div class="driver-load-confirm"><label><input type="checkbox" name="checked" required'+(checked?' checked':'')+'> Conferi a carga e a capacidade do veículo.</label><p id="load-warning" class="driver-order-reason" role="status" hidden></p><button id="start-route" class="os-button" type="submit" disabled>Iniciar rota</button></div></form></section>';
    drawLoadOrder();checkLoad();
  }
  function routeCanMutate(){return !!model&&queueFresh()&&!pendingPause&&!busy&&model.state!=='off';}
  function syncRouteActions(){
    const n=el('route-sync');if(n){n.textContent=!navigator.onLine?'Sem conexão':queueFresh()?'Atualizado':queueError?'Reconectando':'Conectando';n.dataset.fresh=String(queueFresh());}
    const disabled=!routeCanMutate();
    document.querySelectorAll('#view-route [data-action="release"],#view-route [data-action="unload"],#view-focus [data-action="arrive"],#view-focus form button[type="submit"],#view-focus form button:not([type])').forEach(b=>{
      const o=model?.orders.find(o=>o.id===b.closest('[data-id]')?.dataset.id);
      b.disabled=disabled||!!(b.closest('[data-delivery-confirm]')&&o?.pix_state==='pending');
    });
  }
  function checkLoad(){
    const f=el('load-form');if(!f||!model)return;
    const expected=groupedReserved(),inputs=[...f.querySelectorAll('[data-variant]')];let confirmed=0;
    for(const i of inputs){const ok=i.value!==''&&Number(i.value)===expected.get(i.dataset.variant)?.quantity,m=el('mark-'+i.dataset.variant);if(ok)confirmed++;if(m){m.textContent=ok?'Conferido':i.value!==''?'Quantidade diferente':'A conferir';m.className=ok?'load-ok':'load-bad';}i.closest('.driver-load-line').dataset.checked=String(ok);}
    el('load-count').textContent=confirmed+'/'+expected.size;
    const valid=expected.size>0&&inputs.length===expected.size&&confirmed===expected.size,fit=fleetSelection([]);
    const warning=active().length?'Conclua a rota em andamento.':!fit.allowed?fit.reason:!routeCanMutate()?'Aguarde a atualização para iniciar a rota.':'';
    const n=el('load-warning');n.hidden=!warning;n.textContent=warning;
    el('start-route').disabled=!valid||!f.elements.checked.checked||!!warning;
    syncRouteActions();
  }
  function renderBatch(){el('batch-workspace').hidden=!model.route_v2;el('orders-legacy').hidden=model.route_v2;if(model.route_v2)renderAvailable();else el('available-orders').replaceChildren();renderLoad();}
  function renderOrders(){let o=offers(),oshape=JSON.stringify(o);if(oshape!==lastOfferShape){el('offers').innerHTML=o.length?'<h2>Pedidos atribuídos</h2>'+o.map(orderMarkup).join(''):'';lastOfferShape=oshape;}renderRoute();renderFocus();syncRouteActions();}
  function setText(id,value){const n=el(id);if(n.textContent!==value)n.textContent=value;}
  function closePasswordForm(){const d=el('settings-password');if(d.open)d.open=false;clearSettingsSecrets();}
  function clearSettingsSecrets(){const f=el('settings-password-form');for(const b of f.querySelectorAll('[data-password-toggle]')){el(b.dataset.passwordToggle).value='';passwordVisibility(b,false);}el('password-feedback').textContent='';el('password-feedback').hidden=true;}
  function passwordBlock(){if(!model||!accountInfo?.email||accountInfo.email_verified!==true||accountInfo.maintenance)return 'Use sua conta pessoal com e-mail verificado.';if(!navigator.onLine)return 'Reconecte para alterar sua senha.';if(pendingPause||!queueFresh())return 'Aguarde a confirmação do expediente.';if(active().length||reserved().length)return 'Conclua ou libere os pedidos antes de alterar a senha.';if(model.state==='available')return 'Pause os pedidos antes de alterar a senha.';return '';}
  function syncPasswordForm(){const msg=passwordBlock(),form=el('settings-password-form');if(msg&&!form.hidden&&!passwordBusy)clearSettingsSecrets();form.hidden=!!msg;setText('password-block',msg);el('password-block').hidden=!msg;el('save-password').disabled=!!msg||passwordBusy||busy;el('password-account-email').value=accountInfo?.email||'';}
  function renderSettings(){
    if(!model)return;
    const name=String(profileData?.name||model.name||accountInfo?.name||'Entregador');
    setText('settings-name',name);setText('settings-avatar',name.trim().split(/\s+/).filter(Boolean).slice(0,2).map(n=>Array.from(n)[0]||'').join('').toLocaleUpperCase('pt-BR'));
    setText('settings-email',accountInfo?.email||'');el('settings-email').hidden=!accountInfo?.email;
    setText('settings-company',profileData?.company_name||'');el('settings-company').hidden=!profileData?.company_name;el('settings-verified').hidden=accountInfo?.email_verified!==true;
    const status=pendingPause?'Pedidos pausados':states[model.state]||'Indisponível';setText('settings-shift',status);el('settings-shift-dot').dataset.active=String(!pendingPause&&model.state==='available');
    const v=model.vehicle_capacity?.active_vehicle;setText('settings-vehicle-label',v?v.label+(v.plate?' · '+v.plate:''):model.vehicle_capacity?.managed?'Selecione seu veículo':'Veículo não cadastrado');
    const done=historyData?(historyData.has_more?'100+':String(historyData.items?.length??0)):null;
    setText('settings-history-label',done===null?'Últimos 7 dias':done+' concluída(s) · 7 dias');
    const phone=profileData?.company_phone,valid=typeof phone==='string'&&/^\+?[0-9]{10,15}$/.test(phone);
    el('settings-contact').hidden=!valid;if(valid){el('settings-contact').href='tel:'+phone;setText('settings-company-phone',phone);}else{el('settings-contact').removeAttribute('href');setText('settings-company-phone','');}el('settings-contact-empty').hidden=!!valid||!profileData;
    const nav=el('settings-navigation');if(nav.value!==navPreference)nav.value=navPreference;
    const standalone=!!navigator.standalone||matchMedia('(display-mode: standalone)').matches;
    const platform=nativeBridge?'Aplicativo nativo':standalone?'Aplicativo web instalado':'Navegador';
    setText('diagnostic-network',navigator.onLine?'Conectada':'Sem conexão');setText('diagnostic-queue',queueFresh()?'Atualizada':navigator.onLine?'Reconectando':'Indisponível');
    setText('settings-connection-label',!navigator.onLine?'Sem conexão':queueFresh()?'Conexão ativa':'Aguardando atualização');
    const gps=model.state!=='available'||pendingPause?'Pausada':!navigator.onLine?'Sem transmissão':lastAck&&Date.now()-lastAck<30000?'GPS recente':gpsMessage||'Aguardando posição';
    setText('diagnostic-gps',gps);setText('diagnostic-platform',platform);
    const install=el('settings-install');install.hidden=!!nativeBridge||standalone;
    setText('settings-install-help',installPrompt?'Instale o aplicativo web neste aparelho.':'No Safari, use Compartilhar e Adicionar à Tela de Início. No Chrome, abra o menu e escolha Instalar aplicativo ou Adicionar à tela inicial. O navegador pode suspender o GPS em segundo plano.');el('settings-install-button').hidden=!installPrompt;
    syncPasswordForm();
  }
  async function refreshProfile(){
    if(!model||!csrf||!navigator.onLine||profileBusy||passwordBusy)return;const seq=++profileSeq;profileBusy=true;
    try{const data=await request(api+'/profile','GET',undefined,12000);if(seq===profileSeq&&model){profileData=data;renderSettings();}}catch(error){if(seq===profileSeq&&[401,403].includes(error.status))fault(error);}finally{if(seq===profileSeq)profileBusy=false;}
  }
  window.addEventListener('beforeinstallprompt',event=>{event.preventDefault();installPrompt=event;if(model)renderSettings();});
  window.addEventListener('appinstalled',()=>{installPrompt=null;if(model)renderSettings();});
  el('settings-install-button').onclick=async()=>{const p=installPrompt;if(!p)return;installPrompt=null;try{await p.prompt();await p.userChoice;}catch{}if(model)renderSettings();};
  el('settings-password').addEventListener('toggle',()=>{if(!el('settings-password').open&&!passwordBusy)clearSettingsSecrets();else if(model)syncPasswordForm();});
  async function changePassword(f){
    if(passwordBusy||busy||queueRefreshBusy||passwordBlock()){if(model)syncPasswordForm();return;}
    const current=f.elements.current_password.value,next=f.elements.new_password.value,confirm=f.elements.confirm_password.value;
    const feedback=el('password-feedback'),say=(message)=>{feedback.textContent=message;feedback.hidden=false;};
    if(next!==confirm){say('As novas senhas não coincidem.');return;}
    if(current===next){say('Escolha uma senha diferente da atual.');return;}
    const seq=++passwordSeq,email=accountInfo.email;passwordBusy=true;feedback.hidden=true;f.setAttribute('aria-busy','true');for(const n of f.querySelectorAll('input,button'))n.disabled=true;
    try{
      const result=await request('/auth/account/password','POST',{current_password:current,new_password:next,confirm_password:confirm},20000);
      if(seq!==passwordSeq)return;
      if(result.ok!==true||result.requires_login!==true)throw Error('Não foi possível confirmar a troca.');
      clearSettingsSecrets();closePasswordForm();fault(Object.assign(new Error('Senha alterada. Entre novamente.'),{status:401}),{quiet:true,sessionProbe:true});el('login').elements.username.value=email;notice('Senha alterada com sucesso. Entre novamente.','success');
    }catch(error){if(seq!==passwordSeq)return;if(error.status===401){clearSettingsSecrets();fault(error);return;}clearSettingsSecrets();say(error.status===403?'Senha atual incorreta ou acesso não autorizado.':error.status===429?'Muitas tentativas. Aguarde alguns minutos.':error.status===422?'Confira os dados da nova senha.':'Não foi possível confirmar a alteração. Se necessário, tente entrar novamente.');}
    finally{if(seq===passwordSeq){passwordBusy=false;f.removeAttribute('aria-busy');for(const n of f.querySelectorAll('input,button'))n.disabled=false;if(model)syncPasswordForm();}}
  }
  async function refreshHistory(){
    if(!model||!csrf||historyBusy||passwordBusy)return;
    const seq=++historySequence;historyBusy=true;historyRetryAt=Date.now()+3000;
    try{const data=await request(api+'/history','GET',undefined,12000);if(seq!==historySequence||!model)return;historyData=data;renderHistory();renderHome();}
    catch(error){if(seq!==historySequence)return;if([401,403].includes(error.status)){fault(error);return;}el('history-content').textContent='Não foi possível consultar o histórico.';}
    finally{if(seq===historySequence)historyBusy=false;}
  }
  function renderHistory(){
    const data=historyData;if(!data)return;
    el('history-content').innerHTML=data.items.length?data.items.map(o=>'<div class="history-row"><div class="row"><strong>Pedido '+esc(code(o))+'</strong><strong>'+money(o.total_cents)+'</strong></div><small>'+esc(new Date(o.completed_at).toLocaleString('pt-BR'))+'</small><small>'+esc((o.payments||[]).map(p=>(methods[p.method]||'Outro')+' '+money(p.amount_cents)).join(' · '))+'</small></div>').join(''):'<p>Nenhuma entrega concluída nos últimos 7 dias.</p>';
    if(viewName==='more')renderSettings();
  }
  const cashMethods=[['cash','Dinheiro','cash'],['pix','Pix','pix'],['credit_card','Crédito','card'],['debit_card','Débito','card']];
  const cashPeriods={today:'Hoje','7d':'Últimos 7 dias','30d':'Últimos 30 dias',all:'Todo o período'};
  function cashLabel(k){return ({all:'Todas as formas',cash:'Dinheiro',pix:'Pix',credit_card:'Cartão de crédito',debit_card:'Cartão de débito',other:'Outros',mixed:'Pagamento misto',unreceived:'Sem recebimento'})[k]||'Outros';}
  const cents=n=>Number.isSafeInteger(Number(n))&&Number(n)>=0?Number(n):0;
  function cashDate(value,zone,dayOnly=false){
    try{return new Intl.DateTimeFormat('pt-BR',{timeZone:zone,day:'2-digit',month:'2-digit',...(dayOnly?{}:{hour:'2-digit',minute:'2-digit'})}).format(new Date(value));}catch{return '—';}
  }
  function cashSync(){
    const n=el('cash-sync');if(!n)return;
    const fresh=!!cashData&&cashData.period===cashPeriod&&cashData.method===cashMethod&&cashData.offset===cashOffset&&!cashFailed&&navigator.onLine&&Date.now()-cashAt<60000;
    const label=!navigator.onLine?'Sem conexão':cashBusy?'Consultando':fresh?'Atualizado':cashFailed||cashData?'Desatualizado':'Conectando';
    if(n.textContent!==label)n.textContent=label;n.dataset.fresh=String(fresh);
    el('cash-content').setAttribute('aria-busy',String(cashBusy));
  }
  function cashWrite(markup){
    const host=el('cash-content');if(cashMarkup===markup&&host.childElementCount)return;
    const focus=document.activeElement,anchor=focus?.closest?.('#cash-content'),key=anchor&&focus?.getAttribute('data-cash-key');
    const opened=new Set([...host.querySelectorAll('details[data-receipt-id][open]')].map(n=>n.dataset.receiptId));
    host.innerHTML=markup;cashMarkup=markup;
    for(const d of host.querySelectorAll('details[data-receipt-id]'))if(opened.has(d.dataset.receiptId))d.open=true;
    if(key)[...host.querySelectorAll('[data-cash-key]')].find(n=>n.dataset.cashKey===key)?.focus({preventScroll:true});
  }
  function renderCash(){
    if(!model)return;cashSync();
    for(const b of el('view-cash').querySelectorAll('[data-cash-period]'))b.setAttribute('aria-pressed',String(b.dataset.cashPeriod===cashPeriod));
    const d=cashData;
    if(!d||d.period!==cashPeriod){
      cashWrite('<section class="card os-card os-delivery-dashboard-panel driver-cash-empty"><div class="os-delivery-dashboard-empty">'+homeIcon('cash')+'<h3>'+(!navigator.onLine?'Sem conexão':cashFailed?'Recebimentos indisponíveis':'Consultando recebimentos')+'</h3><p>'+(!navigator.onLine?'Conecte-se para consultar os valores.':cashFailed?'Não foi possível consultar este período.':'')+'</p>'+(cashFailed&&navigator.onLine?homeAction('Tentar novamente','cash-retry',true):'')+'</div></section>');return;
    }
    const currentPage=d.method===cashMethod&&d.offset===cashOffset;
    const total=cents(d.total_cents),count=cents(d.order_count),unreceived=cents(d.unreceived_count);
    const totals=d.totals||{},known=cashMethods.reduce((n,[k])=>n+cents(totals[k]),0),other=Math.max(0,total-known);
    const metric=(k,label,symbol,amount)=>'<button type="button" class="os-card os-delivery-dashboard-metric driver-cash-metric" data-density="compact" data-cash-method="'+k+'" data-cash-key="metric-'+k+'" aria-pressed="'+String(cashMethod===k)+'"><span class="os-delivery-dashboard-metric-label">'+homeIcon(symbol)+'<span>'+esc(label)+'</span></span><strong>'+money(amount)+'</strong><small><i class="driver-cash-dot" data-method="'+k+'" aria-hidden="true"></i>'+ (total?Math.round(amount/total*100):0)+'% do total</small></button>';
    const periodRange=(d.start_date?d.start_date.slice(8,10)+'/'+d.start_date.slice(5,7)+' – ':'Até ')+(d.end_date?d.end_date.slice(8,10)+'/'+d.end_date.slice(5,7):'');
    const header='<section class="card os-card driver-cash-total"><div class="driver-cash-total-top">'+homeIcon('cash')+'<div><small>Total recebido</small><strong>'+money(total)+'</strong></div><span class="driver-cash-range">'+esc(periodRange)+'</span></div><div class="driver-cash-stats"><div><small>Entregas concluídas</small><strong>'+count+'</strong></div><div><small>Média por entrega</small><strong>'+money(count?Math.round(total/count):0)+'</strong></div></div></section>';
    const cards='<div class="os-delivery-dashboard-metrics driver-cash-methods">'+cashMethods.map(([k,label,symbol])=>metric(k,label,symbol,cents(totals[k]))).join('')+'</div>';
    let barStart=0;
    const distribution=total?'<svg class="driver-cash-distribution" viewBox="0 0 1000 8" preserveAspectRatio="none" role="img" aria-label="Distribuição por forma de pagamento">'+[...cashMethods.map(([k])=>[k,cents(totals[k])]),['other',other]].filter(([,v])=>v>0).map(([k,v])=>{const x=barStart/total*1000,w=v/total*1000;barStart+=v;return '<rect data-method="'+k+'" x="'+x+'" y="0" width="'+w+'" height="8"><title>'+esc(cashLabel(k)+' · '+money(v))+'</title></rect>';}).join('')+'</svg>':'';
    const supplemental=(other||unreceived)?'<div class="driver-cash-extra">'+(other?'<button class="secondary" type="button" data-cash-method="other" data-cash-key="other">Outros <strong>'+money(other)+'</strong></button>':'')+(unreceived?'<button class="secondary" type="button" data-cash-method="unreceived" data-cash-key="unreceived">Sem recebimento <strong>'+unreceived+'</strong></button>':'')+'</div>':'';
    const rows=(currentPage?d.items||[]:[]).map(o=>{
      const pays=Array.isArray(o.payments)?o.payments:[],amount=cents(o.received_cents),distinct=new Set(pays.map(p=>p.method)),label=distinct.size>1?'Pagamento misto':pays.length?cashLabel(pays[0].method):'Sem recebimento';
      return '<details class="driver-cash-receipt" data-receipt-id="'+esc(o.id)+'"><summary data-cash-key="receipt-'+esc(o.id)+'">'+homeIcon(pays.length?'check':'clock')+'<div><strong>Pedido #'+esc(code(o))+'</strong><small>'+esc(cashDate(o.completed_at,d.timezone))+' · '+esc(label)+'</small></div><strong class="driver-cash-receipt-value">'+money(amount)+'</strong>'+icon('down')+'</summary><div class="driver-cash-breakdown">'+(pays.length?pays.map(p=>'<div><span>'+esc(cashLabel(p.method))+'</span><strong>'+money(cents(p.amount_cents))+'</strong></div>').join(''):'<p>Não há pagamento confirmado vinculado a esta entrega.</p>')+'<div><span>Valor do pedido</span><strong>'+money(cents(o.total_cents))+'</strong></div></div></details>';
    }).join('');
    const filter='<label class="driver-cash-filter"><span>Forma de pagamento</span><select id="cash-method" data-cash-key="method">'+['all','cash','pix','credit_card','debit_card','mixed','other','unreceived'].map(k=>'<option value="'+k+'"'+(cashMethod===k?' selected':'')+'>'+cashLabel(k)+'</option>').join('')+'</select></label>';
    const range=d.filtered_count?((d.offset+1)+'–'+(d.offset+(d.items||[]).length)+' de '+d.filtered_count):'0 recebimentos';
    const nav='<div class="driver-cash-page"><span>'+esc(range)+'</span><div><button class="secondary" type="button" data-action="cash-prev" data-cash-key="prev" aria-label="Página anterior"'+(d.offset?'':' disabled')+'>Anterior</button><button class="secondary" type="button" data-action="cash-next" data-cash-key="next"'+(d.has_more?'':' disabled')+'>Próxima</button></div></div>';
    const pageStatus=!navigator.onLine?'Sem conexão':cashFailed?'Não foi possível consultar':'Consultando recebimentos';
    const waiting='<div class="os-delivery-dashboard-empty">'+homeIcon('cash')+'<h3>'+pageStatus+'</h3>'+(cashFailed&&navigator.onLine?homeAction('Tentar novamente','cash-retry',true):'')+'</div>';
    const history='<section class="card os-card os-delivery-dashboard-panel driver-cash-history"><header><h2>Histórico de recebimentos</h2></header>'+filter+(currentPage?(rows||'<div class="os-delivery-dashboard-empty">'+homeIcon('cash')+'<h3>'+ (cashMethod==='all'?'Nenhum recebimento no período':'Nenhum resultado')+'</h3><p>'+ (cashMethod==='all'?'As entregas concluídas aparecerão aqui.':'Selecione outra forma de pagamento.')+'</p></div>')+(d.filtered_count?nav:''):waiting)+'</section>';
    cashWrite(header+cards+distribution+supplemental+history);
  }
  async function refreshCash({force=false}={}){
    if(!model||!csrf||!navigator.onLine){cashSync();return;}
    if(cashBusy&&!force)return;
    const seq=++cashSeq,period=cashPeriod,method=cashMethod,offset=cashOffset;
    cashBusy=true;cashFailed=false;renderCash();
    try{
      const data=await request(api+'/cash?'+new URLSearchParams({period,method,offset:String(offset)}),'GET',undefined,12000);
      if(seq!==cashSeq||!model)return;
      if(data.period!==period||data.method!==method||data.offset!==offset||!Array.isArray(data.items)||!Number.isSafeInteger(data.total_cents)||!Number.isSafeInteger(data.order_count))throw Error('Resposta de caixa inválida.');
      if(offset&&data.filtered_count<=offset){cashOffset=Math.max(0,Math.floor((data.filtered_count-1)/25)*25);void refreshCash({force:true});return;}
      cashData=data;cashAt=Date.now();cashFailed=false;
    }catch(error){if(seq!==cashSeq)return;if([401,403].includes(error.status)){fault(error);return;}cashFailed=true;}
    finally{if(seq===cashSeq){cashBusy=false;renderCash();}}
  }
  function changeCash(period,method='all',offset=0){
    if(cashPeriod!==period)cashData=null;
    cashPeriod=period;cashMethod=method;cashOffset=offset;cashSeq++;cashBusy=false;cashFailed=false;cashAt=0;
    renderCash();void refreshCash({force:true});
  }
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
    let data;try{data=await request(api+'/queue','GET',undefined,12000);}catch(error){if(attempt===sequence){queueError=true;if(model){renderAvailable();renderRoute();checkLoad();}else updateSelection();syncRouteActions();}throw error;}
    if(attempt!==sequence||pendingPause)return;
    networkReady=navigator.onLine;lastQueueAt=Date.now();queueError=false;
    model=data;finishBoot();el('driver-auth').hidden=true;document.body.classList.remove('auth-mode');el('login').hidden=true;el('activation').hidden=true;el('recovery').hidden=true;el('auth-feedback').textContent='';el('workspace').hidden=false;el('logout').hidden=false;el('retry').hidden=true;
    el('person').textContent='Olá, '+data.name.split(' ')[0]+'!';el('shift-state').textContent=states[data.state];
    renderShiftActions();syncTracking();if(viewName==='more')renderSettings();
    const shape=JSON.stringify([data.orders,data.available_orders,data.route_v2,data.state,data.vehicle_capacity,data.max_stops,data.route_progress]);
    if(shape!==lastShape){
      renderOrders();renderBatch();renderVehicle();renderHome();lastShape=shape;
    }
    if(viewName==='orders')renderAvailable();else updateSelection();if(viewName==='route')renderRoute();checkLoad();syncHomeActions();if(viewName==='focus')renderFocus();syncRouteActions();
  }
  function finishBoot(){el('auth-loading').hidden=true;el('auth-loading').setAttribute('aria-busy','false');document.body.classList.remove('auth-booting');}
  function showAuth(view='login'){
    el('driver-auth').hidden=false;document.body.classList.add('auth-mode');
    el('workspace').hidden=true;finishBoot();
    for(const name of ['login','activation','recovery'])el(name).hidden=name!==view;
    el('notice').textContent='';el('retry').hidden=true;el('auth-retry').hidden=true;
    notice('');
  }
  function fault(error,{quiet=false,sessionProbe=false}={}){
    if([401,403].includes(error.status)){
      passwordSeq++;passwordBusy=false;profileSeq++;profileBusy=false;profileData=null;accountInfo=null;clearSettingsSecrets();closePasswordForm();const pf=el('settings-password-form');pf.removeAttribute('aria-busy');for(const n of pf.querySelectorAll('input,button'))n.disabled=false;pf.hidden=true;setText('settings-name','Entregador');setText('settings-avatar','');el('settings-verified').hidden=true;setText('settings-email','');setText('settings-company','');setText('settings-company-phone','');el('settings-contact').removeAttribute('href');el('settings-contact').hidden=true;el('password-account-email').value='';
      stopWatch({forget:true});networkReady=false;lastQueueAt=0;queueError=true;model=null;historySequence++;historyData=null;historyBusy=false;historyRetryAt=0;cashSeq++;cashData=null;cashBusy=false;cashFailed=false;cashAt=0;cashMarkup='';cashPeriod='today';cashMethod='all';cashOffset=0;focusId=null;lastShape='';lastQueueShape='';lastOfferShape='';lastFocusShape='';lastLoadShape='';lastLoadFingerprint='';lastRouteSummary='';lastReturnsShape='';routeSuggestion='';lastVehicleShape='';lastVehicleId=null;homeMarkup.clear();clearOrderSelection();orderMarkupCache.clear();availableFilter='';orderFilter='all';orderSort='oldest';orderGroup=false;loadOrder=[];actionKeys.clear();
      for(const id of ['queue','route-metrics','route-returns','available-orders','route-load','offers','focus-content','history-content','cash-content','stats','next-delivery','home-shortcuts','driver-vehicle','home-shift-actions'])el(id).replaceChildren();
      viewName='home';document.body.classList.remove('focus-mode');csrf='';showAuth('login');el('logout').hidden=true;
      if(!(quiet&&sessionProbe&&error.status===401))notice(error.message||'Não foi possível acessar suas entregas.','error');
      return;
    }
    if(!model){showAuth('login');notice(error.message||'Não foi possível conectar. Tente novamente.','error');el('auth-retry').hidden=false;}
    else{notice(error.message||'Sem conexão. Tente novamente.','error');el('retry').hidden=false;}
  }
  async function start({quiet=false}={}){
    let sessionProbe=true;
    try{const me=await request('/auth/me','GET',undefined,12000);sessionProbe=false;csrf=me.csrf;personId=me.account_id||me.email||'';accountInfo=me;profileData=null;profileSeq++;profileBusy=false;navPreference='google';try{const pref=localStorage.getItem(navPreferenceKey());if(['google','waze','apple'].includes(pref))navPreference=pref;}catch{}consent=false;permissionBlocked=false;pendingPause=null;try{consent=localStorage.getItem(trackingPreference())==='yes'||sessionStorage.getItem(trackingPreference())==='yes';if(consent)localStorage.setItem(trackingPreference(),'yes');const saved=localStorage.getItem(pausePreference());if(saved==='unavailable'||saved==='off')pendingPause=saved;}catch{}el('logout').hidden=false;
      await refresh();showView('home');void refreshHistory();notice('');
    }catch(error){fault(error,{quiet,sessionProbe});}
  }
  async function perform(task){
    if(busy||passwordBusy)return;busy=true;sequence++;syncHomeActions();updateSelection();checkLoad();syncRouteActions();
    try{await task();await refresh();notice('');}
    catch(error){fault(error);if(error.status===409&&model)try{await refresh()}catch(reloadError){fault(reloadError)}}finally{busy=false;updateSelection();checkLoad();syncHomeActions();syncRouteActions();}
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
    if(passwordBusy)return;closePasswordForm();
    try{if(model&&model.state!=='off'){localPause(!active().length&&!reserved().length?'off':'unavailable');await flushPause();if(pendingPause){notice('Reconecte para confirmar a pausa antes de sair.');return;}}else stopWatch({forget:true});
      await request('/auth/logout','POST');location.reload();}catch(error){fault(error);}
  };
  el('workspace').addEventListener('click',event=>{
    const b=event.target.closest('button');if(!b||!model||passwordBusy)return;
    if(b.dataset.view){const historyShortcut=b.dataset.view==='more'&&!!b.closest('#stats');showView(b.dataset.view);if(historyShortcut)el('settings-history').open=true;return}
    if(b.dataset.cashPeriod){changeCash(b.dataset.cashPeriod);return;}
    if(b.dataset.cashMethod){changeCash(cashPeriod,cashMethod===b.dataset.cashMethod?'all':b.dataset.cashMethod);return;}
    if(b.dataset.orderFilter){orderFilter=b.dataset.orderFilter;renderAvailable();return;}
    if(b.dataset.themeChoice){theme=b.dataset.themeChoice;storeAppearance();return}
    if(b.id==='contrast'){contrast=!contrast;storeAppearance();return}
    if(b.dataset.loadAdjust){if(busy)return;const f=el('load-form'),input=[...f.querySelectorAll('[data-variant]')].find(x=>x.dataset.variant===b.dataset.loadId);if(input){input.value=String(Math.max(0,Math.min(150000,(Number(input.value)||0)+Number(b.dataset.loadAdjust))));f.elements.checked.checked=false;checkLoad();}return;}
    if(b.dataset.move){if(busy)return;const i=loadOrder.indexOf(b.dataset.move),j=i+Number(b.dataset.direction);if(i>=0&&j>=0&&j<loadOrder.length){[loadOrder[i],loadOrder[j]]=[loadOrder[j],loadOrder[i]];routeSuggestion='';el('load-form').elements.checked.checked=false;drawLoadOrder();checkLoad();}return}
    const action=b.dataset.action,article=b.closest('article');if(!action)return;
    if(action==='focus'){focusId=article?.dataset.id||null;lastFocusShape='';showView('focus');return}
    if(action==='cash-retry'){void refreshCash({force:true});return;}
    if(action==='cash-prev'||action==='cash-next'){if(!cashBusy&&cashData)changeCash(cashPeriod,cashMethod,Math.max(0,cashOffset+(action==='cash-prev'?-25:25)));return;}
    if(action==='settings-vehicle'){showView('home');const target=el('driver-vehicle');target.scrollIntoView({block:'nearest'});return;}
    if(action==='settings-refresh'){if(navigator.onLine){void reconnect();void refreshProfile();}renderSettings();return;}
    if(action==='history'){void refreshHistory();return}
    if(action==='select-vehicle'){chooseVehicleOnHome();return;}
    if(action==='suggest'){suggest();return}
    if(action==='orders-reset'){availableFilter='';orderFilter='all';orderSort='oldest';orderGroup=false;el('available-filter').value='';el('order-sort').value='oldest';renderAvailable();return;}
    if(action==='orders-group'){orderGroup=!orderGroup;renderAvailable();return;}
    if(action==='clear-selection'){clearOrderSelection();updateSelection();return;}
    if(action==='claim-one'){const o=available().find(r=>r.id===b.closest('[data-available-id]')?.dataset.availableId);if(o&&!b.disabled)void claimOrders([o]);return;}
    if(action==='suggest-load'){suggestSequence();return}
    if(!article&&['unavailable','off'].includes(action)){if(!pendingPause){localPause(action);if(navigator.onLine)void refresh().catch(fault);}return;}
    if(!navigator.onLine||pendingPause){notice('Sem conexão. Reconecte antes de confirmar operações.');return}
    if((article&&['arrive','release'].includes(action)||action==='unload'&&viewName==='route')&&!routeCanMutate()){notice('Aguarde a atualização da rota.');return;}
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
    if(t.id==='available-filter'){availableFilter=t.value;renderAvailable();}
    if(t.name==='load'){if(t.form?.id==='load-form')t.form.elements.checked.checked=false;checkLoad();}else if(t.name==='checked')checkLoad();
    if(t.name==='amount1'){const form=t.form,o=model?.orders.find(x=>x.id===form.closest('article')?.dataset.id);if(o){const a=Math.round(Number(t.value)*100);form.querySelector('[data-split-total]').textContent='Segunda forma: '+money(Math.max(0,o.total_cents-a))}}
  });
  el('workspace').addEventListener('change',event=>{
    const t=event.target;if(t.id==='settings-navigation'){if(!['google','waze','apple'].includes(t.value))return;navPreference=t.value;try{localStorage.setItem(navPreferenceKey(),navPreference);}catch{}lastQueueShape='';lastFocusShape='';renderRoute();renderFocus();syncRouteActions();return;}if(t.id==='cash-method'){changeCash(cashPeriod,t.value);return;}if(t.id==='order-sort'){orderSort=t.value;renderAvailable();return;}
    if(t.name==='pick'){const o=available().find(r=>r.id===t.value);if(o)selectOrder(o,t.checked);updateSelection();}
    if(t.name==='checked')checkLoad();
    if(t.name==='payment'){const box=t.form.querySelector('[data-split]');if(box){const split=t.value==='split';box.hidden=!split;box.querySelectorAll('input,select').forEach(i=>i.required=split)}}
  });
  el('workspace').addEventListener('submit',event=>{
    event.preventDefault();const f=event.target;if(f.id==='settings-password-form'){void changePassword(f);return;}if(!model||!navigator.onLine||passwordBusy){notice('Reconecte para continuar.');return}
    if(f.id==='vehicle-form'){const vehicle_id=f.elements.vehicle_id.value;if(vehicle_id)void perform(()=>request(api+'/vehicle','PUT',{vehicle_id}));return;}
    if(f.id==='claim-form'){updateSelection();if(!el('claim-button').disabled)void claimOrders(selectedOrders());return;}
    if(f.id==='load-form'){checkLoad();if(el('start-route').disabled||!routeCanMutate())return;const orders=orderedReserved().map(ref),load=[...f.querySelectorAll('[data-variant]')].map(i=>({variant_id:i.dataset.variant,quantity:Number(i.value)})),checked=!!f.elements.checked.checked;let committed=false;void perform(async()=>{await batchRequest('/routes/start',{orders,load,checked});committed=true;}).then(()=>{if(committed&&active().length&&!reserved().length){focusId=null;showView('focus')}});return}
    const article=f.closest('article'),o=model.orders.find(r=>r.id===article?.dataset.id);if(!o||!routeCanMutate()){notice('Aguarde a atualização da rota.');return;}
    if(f.hasAttribute('data-absent')){void perform(()=>orderAction(article,'absent',{returned_to_stock:true}));return}
    if(!f.hasAttribute('data-delivery-confirm'))return;
    let method=f.elements.payment?.value||null,tenders=[];
    if(method==='split'){const a=Math.round(Number(f.elements.amount1.value)*100),m1=f.elements.method1.value,m2=f.elements.method2.value;if(!m1||!m2||m1===m2||!Number.isSafeInteger(a)||a<=0||a>=Number(o.total_cents)){notice('Confira os dois pagamentos.');return}tenders=[{method:m1,amount_cents:a},{method:m2,amount_cents:Number(o.total_cents)-a}];method=null}
    void perform(()=>orderAction(article,'complete',{payment_method:method,tenders,received:!!f.elements.received?.checked,containers_confirmed:!!f.elements.containers?.checked})).then(()=>{if(!active().some(x=>x.id===o.id)){focusId=null;renderFocus();void refreshHistory();cashAt=0;if(viewName==='cash')void refreshCash()}});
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
    if(passwordBusy||(busy&&!pendingPause)||queueRefreshBusy)return;
    queueRefreshBusy=true;
    try{await refresh();if(!pendingPause&&trackingAllowed()){syncTracking();geoRead?.();void sendLatest(sharing);}}catch(error){fault(error);}finally{queueRefreshBusy=false;}
  }
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&navigator.onLine){void reconnect();if(viewName==='cash')void refreshCash();}});
  window.addEventListener('online',()=>{networkReady=false;syncHomeActions();void reconnect();if(viewName==='cash')void refreshCash({force:true});if(!historyData)void refreshHistory();if(viewName==='more'){renderSettings();void refreshProfile();}});
  window.addEventListener('offline',()=>{cashSync();networkReady=false;if(model?.state==='available')geoStatus('Sem internet');else if(pendingPause)geoStatus('Pausa aguardando conexão');notice('Sem conexão.');if(model){renderAvailable();renderRoute();}else updateSelection();checkLoad();syncHomeActions();syncRouteActions();if(viewName==='more'&&model)renderSettings();});
  window.addEventListener('storage',event=>{if(!personId||event.key!==pausePreference()||!['off','unavailable'].includes(event.newValue))return;pendingPause=event.newValue;localPause(event.newValue);if(navigator.onLine)void refresh().catch(fault);});
  window.addEventListener('pagehide',()=>{if(!geoNative)stopWatch();});
  window.addEventListener('pageshow',()=>{if(csrf&&navigator.onLine)void reconnect();});
  window.setInterval(()=>{if(viewName==='more'&&model&&!passwordBusy)renderSettings();if(viewName==='cash'){cashSync();if(!document.hidden&&navigator.onLine&&!cashBusy&&Date.now()-cashAt>=30000)void refreshCash();}updateSelection();checkLoad();syncRouteActions();if(!document.hidden&&navigator.onLine&&!busy){if(model||pendingPause){if(['orders','route','focus'].includes(viewName)||Date.now()-lastQueueAt>=15000)void reconnect();}else if(!authBusy&&el('auth-retry').hidden===false)void start({quiet:true});}},5000);
  window.setInterval(()=>{if(model&&csrf&&navigator.onLine&&!document.hidden&&!historyData&&!historyBusy&&Date.now()>=historyRetryAt)void refreshHistory();},2500);
  window.setInterval(()=>{if(trackingAllowed()&&!document.hidden&&!geoActive&&Date.now()>=geoRetryAt)syncTracking();},3000);
  void start({quiet:true});
})();
