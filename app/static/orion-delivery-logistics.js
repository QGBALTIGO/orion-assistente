/* Delivery areas, appointment windows and courier registration. */
(function () {
  'use strict';

  const modes=[['manual','Taxa manual'],['areas','Taxa por bairro']];
  const kinds=[['included','Atendido'],['excluded','Excluído']];
  const days=['Segunda-feira','Terça-feira','Quarta-feira','Quinta-feira','Sexta-feira','Sábado','Domingo'];
  const weekdays=days.map((name,index)=>[index,name]);
  const currencyLimit=1000000000;
  const vehicleModels=[['sidecar','Moto com sidecar'],['tricycle','Triciclo de carga'],['motocar','Motocar elétrico'],['pickup','Picape'],['utility','Utilitário'],['light-truck','Caminhão leve'],['medium-truck','Caminhão toco'],['heavy-truck','Caminhão truck'],['tractor-trailer','Carreta']];
  const vehicleLabels=Object.fromEntries(vehicleModels);
  const vehicleImage=kind=>'/panel-assets/delivery-vehicles/'+kind+'.webp';

  async function mount({host,filters,call,allowed,canWrite,canManagePolicy=canWrite,ui,openEditor,couriersOnly=false,livePath=null}) {
    if (!host||!allowed()) return;
    const {esc,loading,button,title,field,moneyField,selectField,checkField,empty,money,badge,query,brazilianStates,routeButton,icon}=ui;
    const current=()=>allowed()&&host.isConnected;
    const command=(label,action,icon,attrs='')=>button(label,action,'os-outline os-small',icon,attrs);
    const error=message=>'<div class="os-notice os-error" role="alert"><p>'+esc(message)+'</p></div>';
    const states=brazilianStates.map(state=>[state,state]);
    const nameAttr=(kind,id)=>'data-os-logistics-'+kind+'="'+esc(id)+'"';
    const number=(value,min,max)=>window.OrionFields.parseDecimal(value,{required:true,scale:0,min,max});
    let policy,couriers,version=0,monitorTimer,monitorRead=0,courierSearchTimer;
    let fleetLive=null,fleetTimer=null,fleetGuard=null,fleetGeneration=0,lastSnapshot=null,lastReceived=0,fleetMode='connecting',fleetMap=null,fleetPaint=null;
    const stopFleet=()=>{fleetGeneration++;fleetLive?.close();fleetLive=null;clearTimeout(fleetTimer);clearInterval(fleetGuard);fleetTimer=null;fleetGuard=null;lastSnapshot=null;lastReceived=0;fleetMap?.destroy();fleetMap=null;fleetPaint=null;};
    const stopMonitor=()=>{clearTimeout(monitorTimer);monitorRead++;};
    filters.search ??= '';
    filters.offset ??= 0;
    filters.active_only ??= false;
    host.innerHTML=(couriersOnly?title('Entregadores','Gerencie a equipe e o acesso ao aplicativo.',canWrite()?button('Novo entregador','logistics-new-courier','','plus'):routeButton('Ver entregas','entregas-delivery','os-outline','deliveryTruck')):title('Logística','Acompanhe a operação, organize as rotas e configure as entregas.',routeButton('Ver entregadores','entregadores-delivery','os-outline','users')))+
      '<div id="osDeliveryLogisticsSections"'+(couriersOnly?'':' aria-live="polite"')+'></div>';
    const output=host.querySelector('#osDeliveryLogisticsSections');

    function table(columns,rows) {
      return '<div class="os-table-scroll"><table class="os-table"><thead><tr>'+
        columns.map(label=>'<th scope="col">'+esc(label)+'</th>').join('')+'</tr></thead><tbody>'+
        rows.map(cells=>'<tr>'+cells.map((cell,index)=>'<td data-label="'+esc(columns[index])+'">'+cell+'</td>').join('')+'</tr>').join('')+
        '</tbody></table></div>';
    }

    function writableActions(options, permitted=canWrite) {
      return permitted()?'<div class="os-actions">'+options.map(args=>command(...args)).join('')+'</div>':'';
    }

    function coverage() {
      const rows=policy.areas.map((area,index)=>{
        const key=nameAttr('area',index);
        const included=area.kind==='included';
        const values=[esc(area.neighborhood),esc(area.city+' / '+area.state),badge(included?'active':'inactive',included?'Atendido':'Excluído'),
          included?[esc(money(area.fee_cents)),area.minimum_cents?'Mínimo '+esc(money(area.minimum_cents)):'',
            area.free_from_cents?'Grátis a partir de '+esc(money(area.free_from_cents)):'',
            area.eta_minutes?'Prazo de '+esc(String(area.eta_minutes))+' min':''].filter(Boolean).join('<br>'):'—'];
        if (canManagePolicy()) values.push(writableActions([['Editar','logistics-edit-area','edit',key],['Remover','logistics-remove-area','trash',key]],canManagePolicy));
        return values;
      });
      const columns=['Bairro','Cidade / UF','Cobertura','Taxa de entrega'];
      if (canManagePolicy()) columns.push('Ações');
      return '<section class="os-card os-section-gap"><div class="os-card-header"><div><h2>Cobertura e taxas</h2>'+
        '<p>'+esc(policy.coverage_mode==='areas'?'Taxa calculada pelo bairro.':'Taxa informada pelo operador.')+'</p></div>'+
        writableActions([['Configurar cobertura','logistics-coverage','settings'],['Novo bairro','logistics-new-area','plus']],canManagePolicy)+
        '</div>'+(rows.length?table(columns,rows):empty('map','Nenhum bairro cadastrado','Cadastre os bairros que a empresa atende.'))+'</section>';
    }

    function scheduling() {
      const rows=policy.windows.map((window,index)=>{
        const key=nameAttr('window',index);
        const values=[esc(days[window.weekday]),esc(window.start),esc(window.end)];
        if (canManagePolicy()) values.push(writableActions([['Editar','logistics-edit-window','edit',key],['Remover','logistics-remove-window','trash',key]],canManagePolicy));
        return values;
      });
      const columns=['Dia','Início','Fim'];
      if (canManagePolicy()) columns.push('Ações');
      const description=(policy.scheduling_enabled?'Agendamentos ativos. ':'Agendamentos desativados. ')+
        'Antecedência de '+policy.lead_minutes+' min, até '+policy.horizon_days+
        ' dia(s). Fuso '+policy.timezone+'.';
      return '<section class="os-card os-section-gap"><div class="os-card-header"><div><h2>Agendamento de entrega</h2>'+
        '<p>'+esc(description)+'</p></div>'+
        writableActions([['Configurar agendamento','logistics-schedule','settings'],['Nova janela','logistics-new-window','plus']],canManagePolicy)+
        '</div>'+(rows.length?table(columns,rows):empty('calendar','Nenhum horário cadastrado','Adicione horários para receber entregas agendadas.'))+'</section>';
    }

    function courierList() {
      const rows=couriers.items.map(courier=>{
        const values=[esc(courier.name),courier.phone?esc(window.OrionFields.phoneDisplay(courier.phone)):'—',
          badge(courier.active?'active':'inactive',courier.active?'Ativo':'Inativo')];
        if (canWrite()) {
          const actions=[['Editar','logistics-edit-courier','edit',nameAttr('courier',courier.id)]];
          if(courier.active&&canManagePolicy())actions.push(['Acesso ao aplicativo','logistics-driver-access','user',nameAttr('courier',courier.id)]);
          values.push(writableActions(actions));
        }
        return values;
      });
      const columns=['Nome','Telefone','Situação'];
      if (canWrite()) columns.push('Ações');
      return '<section class="os-card os-section-gap"><div class="os-card-header"><h2>Entregadores</h2>'+
        writableActions([['Novo entregador','logistics-new-courier','plus']])+'</div>'+
        '<form id="osDeliveryCouriersFilter" class="os-filter-row">'+field('Buscar','logistics_courier_search','search',filters.search,'maxlength="120"')+
        selectField('Situação','logistics_courier_status',[['all','Todos'],['active','Ativos']],filters.active_only?'active':'all')+
        '<button type="submit" class="os-button os-outline">Filtrar</button></form>'+
        (rows.length?table(columns,rows):empty('users','Nenhum entregador encontrado','Confira os filtros ou cadastre um entregador.'))+
        ((couriers.offset||couriers.has_more)?'<div class="os-pagination"><span>Página '+(couriers.offset/couriers.limit+1)+'</span>'+
          '<div class="os-actions">'+command('Anterior','logistics-courier-prev','left',couriers.offset?'':'disabled')+
          command('Próxima','logistics-courier-next','chevron',couriers.has_more?'':'disabled')+'</div></div>':'')+'</section>';
    }

    const gpsIcon='<svg class="os-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 10c0 5.5-8 11-8 11S4 15.5 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></svg>';
    const fitIcon='<svg class="os-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 3H5a2 2 0 0 0-2 2v3m13-5h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m13-5v3a2 2 0 0 1-2 2h-3"/><circle cx="12" cy="12" r="3"/></svg>';
    const zoomIcon=plus=>'<svg class="os-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M6 12h12'+(plus?'M12 6v12':'')+'"/></svg>';
    function courierOverview(){
      const sum=couriers.summary;
      if(!sum)return '';
      return '<div class="od-courier-metrics" aria-label="Resumo da equipe">'+
        [['Entregadores',sum.total,'users'],['Ativos',sum.active,'check'],['Com acesso',sum.authorized,'shieldCheck'],['Em expediente',sum.in_shift,'clock']].map(([label,value,symbol])=>
          '<div class="os-card os-metric"><div class="os-metric-head"><span>'+esc(label)+'</span>'+icon(symbol)+'</div><strong>'+esc(String(value))+'</strong></div>').join('')+'</div>';
    }

    function courierDirectory(){
      const portal=couriers.portal_path;
      return '<div data-courier-overview>'+courierOverview()+'</div>'+(canManagePolicy()?fleetSection():'')+
        '<section class="os-card od-courier-team" aria-labelledby="odCourierTeamHeading">'+
        '<header class="od-courier-toolbar"><h2 id="odCourierTeamHeading">Equipe de entregas</h2>'+
        (portal?'<a class="os-button os-outline os-small od-courier-portal" href="'+esc(portal)+'" target="_blank" rel="noopener noreferrer">'+icon('external')+'Central do entregador</a>':'')+'</header>'+
        '<form id="osDeliveryCouriersFilter" class="od-courier-filters" role="search">'+
        '<div class="od-courier-search">'+field('Buscar','logistics_courier_search','search',filters.search,'maxlength="120" placeholder="'+(canManagePolicy()?'Nome ou contato':'Nome ou telefone')+'"')+
        '<span aria-hidden="true">'+icon('search')+'</span></div>'+
        selectField('Situação','logistics_courier_status',[['all','Todos'],['active','Ativos']],filters.active_only?'active':'all')+
        '<button type="submit" hidden>Buscar</button></form>'+
        '<div data-courier-results aria-live="polite"></div>'+
        '<footer class="od-courier-footer">'+
        (canManagePolicy()?'<details class="od-courier-help"><summary><span class="od-courier-help-label">'+icon('info')+'Como liberar o acesso?</span></summary><p>Cadastre o entregador com o e-mail dele. A Orion envia o convite automaticamente. Em Gerenciar acesso, você também pode copiar o link. Ele confirma o e-mail e define a própria senha, ou usa uma conta Orion existente. Não precisa de outra empresa ou assinatura.</p></details>':'')+
        (canWrite()?routeButton('Ver entregas','entregas-delivery','os-ghost os-small','deliveryTruck'):'')+'</footer></section>';
    }

    function courierResults(){
      const authorized=canManagePolicy();
      const rows=couriers.items.map(c=>{
        const status=!c.active?'Inativo':!authorized?'Ativo':c.shift_started_at?(c.available?'Disponível':'Indisponível'):'Fora do expediente';
        const tone=!c.active?'inactive':!authorized?'active':c.shift_started_at?(c.available?'available':'hold'):'inactive';
        const access=!c.active?'Acesso bloqueado':!c.email?'Sem acesso':c.linked?'Conta vinculada':'Acesso liberado';
        const accessTone=!c.active||!c.email?'inactive':c.linked?'active':'pending';
        const initials=String(c.name||'').trim().split(/\s+/u).filter(Boolean).slice(0,2).map(part=>Array.from(part)[0]).join('').toLocaleUpperCase('pt-BR')||'E';
        const statusIcon=!c.active?'block':!authorized?'check':c.shift_started_at?(c.available?'check':'clock'):'clock';
        const accessIcon=!c.active?'lock':!c.email?'userPlus':c.linked?'check':'clock';
        const compactBadge=(tone,label,symbol)=>badge(tone,label).replace('>'+esc(label)+'</span>','>'+icon(symbol)+'<span>'+esc(label)+'</span></span>');
        const key=nameAttr('courier',c.id);
        let actions=canWrite()?command('Editar','logistics-edit-courier','edit',key):'';
        if(authorized&&c.active)actions+=command(c.email?'Gerenciar acesso':'Criar acesso','logistics-driver-access','lock',key);
        if(canWrite()&&c.active&&c.vehicle_capacity_managed)actions+=command('Carga e veículo','logistics-vehicle-status','deliveryTruck',key);
        return '<article class="od-courier-row'+(authorized?' od-courier-authorized':'')+'" data-live-courier="'+esc(c.id)+'">'+
          '<div class="od-courier-profile"><span class="od-courier-avatar" aria-hidden="true">'+esc(initials)+'</span><div class="od-courier-identity"><h3>'+esc(c.name)+'</h3><p>'+icon('phone')+'<span>'+esc(c.phone?window.OrionFields.phoneDisplay(c.phone):'Telefone não informado')+'</span></p></div>'+
          '<div class="od-courier-status">'+compactBadge(tone,status,statusIcon)+'</div></div>'+
          (authorized?'<div class="od-courier-details"><div class="od-courier-access"><span class="od-courier-label">'+icon('shieldCheck')+'Acesso ao aplicativo</span>'+compactBadge(accessTone,access,accessIcon)+
            (c.email?'<small>'+esc(c.email)+'</small>':'')+(c.active&&c.email&&!c.linked?'<small>Aguardando primeiro acesso</small>':'')+
            '</div><div class="od-courier-orders"><span class="od-courier-label">'+icon('deliveryReceipt')+'Pedidos em aberto</span><strong>'+esc(String(c.open_orders??0))+'</strong></div></div>':'')+
          ((c.vehicles||[]).length?'<div class="od-fleet-summary">'+c.vehicles.map(v=>'<span><img src="'+vehicleImage(v.kind)+'" alt="">'+esc(v.label||vehicleLabels[v.kind])+(v.plate?' · '+esc(v.plate):'')+(String(v.id)===String(c.active_vehicle_id)?' · Em uso':'')+'</span>').join('')+'</div>':'')+
          (authorized?'<div class="od-live-driver" data-live-status><span class="od-live-driver-status">'+gpsIcon+'<span>GPS · Consultando</span></span></div>':'')+
          (actions?'<div class="os-actions od-courier-actions">'+actions+'</div>':'')+'</article>';
      });
      const filtered=!!(filters.search||filters.active_only);
      return '<div class="od-courier-results-heading"><span>'+esc(String(rows.length))+' '+(rows.length===1?'entregador':'entregadores')+' nesta página</span></div>'+
        (rows.length?'<div class="os-delivery-courier-directory">'+rows.join('')+'</div>':
          empty('users','Nenhum entregador encontrado',filtered?'Experimente alterar a busca ou a situação.':'Cadastre sua equipe para começar.'))+
        ((couriers.offset||couriers.has_more)?'<div class="os-pagination"><span>Página '+(couriers.offset/couriers.limit+1)+'</span><div class="os-actions">'+
          command('Anterior','logistics-courier-prev','left',couriers.offset?'':'disabled')+command('Próxima','logistics-courier-next','chevron',couriers.has_more?'':'disabled')+'</div></div>':'');
    }

    function applyCourierFilters(form){
      clearTimeout(courierSearchTimer);
      if(!current()||!form.isConnected)return;
      const names=form.elements,search=names.logistics_courier_search.value.trim(),active_only=names.logistics_courier_status.value==='active';
      if(filters.search===search&&filters.active_only===active_only)return;
      Object.assign(filters,{search,active_only,offset:0});
      void read();
    }

    async function read() {
      const ticket=++version;
      stopMonitor();if(!couriersOnly)stopFleet();
      const previousResults=couriersOnly?output.querySelector('[data-courier-results]'):null;
      if(previousResults)previousResults.setAttribute('aria-busy','true');
      else output.innerHTML=loading(couriersOnly?'Carregando entregadores…':'Carregando logística…');
      try {
        if(couriersOnly){
          couriers=await call('/logistics/couriers'+(canManagePolicy()?'/access-directory':'')+'?'+query(filters));
          if(!current()||ticket!==version)return;
          if(!previousResults){
            output.innerHTML=courierDirectory();
            window.OrionFields.refresh(output);
          }else output.querySelector('[data-courier-overview]').innerHTML=courierOverview();
          const results=output.querySelector('[data-courier-results]');
          results.innerHTML=courierResults();
          results.removeAttribute('aria-busy');
          if(canManagePolicy()){if(fleetPaint&&previousResults)fleetPaint();else{stopFleet();startFleet();}}else stopFleet();
          return;
        }
        const responses=await Promise.all([call('/logistics?include_offering=true'),call('/logistics/couriers?'+query(filters))]);
        if (!current()||ticket!==version) return;
        [policy,couriers]=responses;
        output.innerHTML='<div class="od-logistics-overview">'+
          '<div class="os-card"><span class="os-square-icon">'+icon('map')+'</span><div><small>Cobertura cadastrada</small><strong>'+esc(String(policy.areas.filter(a=>a.kind==='included').length))+' bairros</strong></div></div>'+
          '<div class="os-card"><span class="os-square-icon">'+icon('calendar')+'</span><div><small>Agendamento</small><strong>'+(policy.scheduling_enabled?'Ativo':'Desativado')+'</strong></div></div>'+
          '<div class="os-card"><span class="os-square-icon">'+icon('users')+'</span><div><small>Entregadores nesta página</small><strong>'+esc(String(couriers.items.length))+'</strong></div></div></div>'+
          coverage()+scheduling()+courierList()+
          (canManagePolicy()?'<section class="os-card os-section-gap os-delivery-monitor"><div class="os-card-header"><div><h2>Central operacional</h2><p>Pedidos em andamento e posições recentes dos entregadores disponíveis.</p></div>'+
            command('Consultar operação','logistics-positions','pin')+'</div>'+
            '<label class="os-check"><input type="checkbox" data-logistics-auto checked> Atualizar a cada 5 segundos enquanto esta tela estiver aberta</label>'+
            '<div data-logistics-positions aria-live="polite"><p class="os-help">Carregando a operação em tempo real…</p></div></section>':'')+
          (canManagePolicy()&&policy.offering==='gas_agua'?'<section class="os-card os-section-gap"><div class="os-card-header">'+
            '<h2>Cadastro da revenda de GLP</h2>'+command('Consultar ANP','logistics-registry','search')+
            '</div><div data-logistics-registry aria-live="polite"></div></section>':'');
        window.OrionFields.refresh(output);
        if(canManagePolicy())void readMonitor(output.querySelector('[data-logistics-positions]'));
      } catch (ex) {
        if (current()&&ticket===version) {
          const target=previousResults||output;
          target.innerHTML=error(ex.message)+command('Tentar novamente','logistics-retry','refresh');
          target.removeAttribute('aria-busy');
        }
      }
    }

    function fleetSection(){
      return '<section class="os-card od-live-fleet" aria-labelledby="odLiveFleetHeading">'+
        '<header class="od-live-head"><div class="od-live-title"><span class="os-square-icon">'+gpsIcon+'</span><h2 id="odLiveFleetHeading">Mapa de entregadores</h2></div><span class="od-live-connection" data-live-connection role="status">Conectando</span></header>'+
        '<div class="od-live-metrics" data-live-metrics><div><small>Com GPS</small><strong>—</strong></div><div><small>Sem GPS</small><strong>—</strong></div><div><small>Em rota</small><strong>—</strong></div></div>'+
        '<div class="od-live-map-frame" data-live-frame data-has-points="false"><div class="od-live-map" data-live-map aria-label="Mapa de ruas dos entregadores"></div>'+
        '<div class="od-live-map-tools"><button type="button" class="os-button os-outline os-small" data-live-fit aria-label="Enquadrar todos os entregadores" title="Ver todos">'+fitIcon+'</button><button type="button" class="os-button os-outline os-small" data-live-zoom="1" aria-label="Aumentar zoom">'+zoomIcon(true)+'</button><button type="button" class="os-button os-outline os-small" data-live-zoom="-1" aria-label="Diminuir zoom">'+zoomIcon(false)+'</button></div>'+
        '<div class="od-live-credit"><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap</a></div></div>'+
        '<div class="od-live-selected" data-live-selected hidden></div><div class="od-live-list" data-live-list hidden></div></section>';
    }
    function buildFleetMap(section){
      const box=section.querySelector('[data-live-map]'),frame=section.querySelector('[data-live-frame]'),selected=section.querySelector('[data-live-selected]');
      let tileLayer=document.createElement('div'),markers=document.createElement('div'),placeholder=document.createElement('div');
      tileLayer.className='od-live-tiles';markers.className='od-live-markers';placeholder.className='od-live-empty';
      placeholder.innerHTML='<span class="od-live-empty-icon">'+gpsIcon+'</span><span>Nenhum GPS ativo</span>';
      box.replaceChildren(tileLayer,markers,placeholder);
      let points=[],focus=null,zoom=15,manualZoom=false,center=null,tiles=new Map(),tileError=false;
      const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
      function world(lat,lon,z){
        const s=256*2**z,r=clamp(lat,-85.05112878,85.05112878)*Math.PI/180;
        return [(lon+180)/360*s,(1-Math.asinh(Math.tan(r))/Math.PI)/2*s];
      }
      function validPoint(r){return Number.isFinite(r.latitude)&&Number.isFinite(r.longitude)&&Math.abs(r.latitude)<=85.05112878&&Math.abs(r.longitude)<=180;}
      function draw(){
        const visible=points.filter(validPoint),one=visible.find(r=>String(r.courier_id)===focus);
        if(focus&&!one)focus=null;
        placeholder.hidden=visible.length>0;frame.dataset.hasPoints=String(visible.length>0);
        if(!visible.length){tileLayer.replaceChildren();markers.replaceChildren();tiles.clear();center=null;selected.hidden=true;selected.textContent='';return;}
        const width=box.clientWidth||340,height=box.clientHeight||280;
        const targets=one?[one]:visible;
        if(!manualZoom){
          zoom=one||targets.length===1?16:16;
          for(;zoom>2;zoom--){
            const a=targets.map(r=>world(r.latitude,r.longitude,zoom));
            if(Math.max(...a.map(v=>v[0]))-Math.min(...a.map(v=>v[0]))<width-90&&Math.max(...a.map(v=>v[1]))-Math.min(...a.map(v=>v[1]))<height-80)break;
          }
        }
        const xy=targets.map(r=>world(r.latitude,r.longitude,zoom));
        if(!center||!manualZoom||one)center=[(Math.min(...xy.map(v=>v[0]))+Math.max(...xy.map(v=>v[0])))/2,(Math.min(...xy.map(v=>v[1]))+Math.max(...xy.map(v=>v[1])))/2];
        const x0=center[0]-width/2,y0=center[1]-height/2,n=2**zoom,keys=new Set();
        for(let x=Math.floor(x0/256);x<=Math.floor((x0+width)/256);x++)for(let y=Math.floor(y0/256);y<=Math.floor((y0+height)/256);y++){
          if(y<0||y>=n)continue;const xx=(x%n+n)%n,key=zoom+'/'+x+'/'+y;keys.add(key);
          let img=tiles.get(key);
          if(!img){img=document.createElement('img');img.alt='';img.draggable=false;img.referrerPolicy='origin';img.decoding='async';img.addEventListener('error',()=>{tileError=true;box.dataset.tilesUnavailable='true';});img.src='https://tile.openstreetmap.org/'+zoom+'/'+xx+'/'+y+'.png';tiles.set(key,img);tileLayer.append(img);}
          img.style.left=(x*256-x0)+'px';img.style.top=(y*256-y0)+'px';
        }
        for(const [key,img] of tiles)if(!keys.has(key)){img.remove();tiles.delete(key);}
        markers.replaceChildren();
        visible.forEach((r,i)=>{
          const [x,y]=world(r.latitude,r.longitude,zoom),left=x-x0,top=y-y0;
          if(left<0||left>width||top<0||top>height)return;
          const marker=document.createElement('button');marker.type='button';marker.className='od-live-marker'+(String(r.courier_id)===focus?' is-selected':'');
          marker.textContent=String(i+1);marker.title=r.name;marker.setAttribute('aria-label','Localizar '+r.name);marker.style.left=left+'px';marker.style.top=top+'px';
          marker.onclick=()=>setFocus(String(r.courier_id));markers.append(marker);
        });
        selected.hidden=!one&&!tileError;
        selected.textContent=(one?one.name+' · '+(one.on_route||0)+' em rota':'')+(tileError?(one?' · ':'')+'Mapa de ruas indisponível':'');
      }
      function setFocus(id){focus=id;manualZoom=false;center=null;draw();}
      section.querySelector('[data-live-fit]').onclick=()=>setFocus(null);
      section.querySelectorAll('[data-live-zoom]').forEach(b=>b.onclick=()=>{const old=zoom;zoom=clamp(zoom+Number(b.dataset.liveZoom),2,17);if(center)center=center.map(v=>v*2**(zoom-old));manualZoom=true;draw();});
      const observer=typeof ResizeObserver==='function'?new ResizeObserver(()=>draw()):null;observer?.observe(box);
      let drag=null;
      box.addEventListener('pointerdown',e=>{if(!center||e.target.closest('button'))return;drag={x:e.clientX,y:e.clientY,c:[...center]};box.setPointerCapture?.(e.pointerId);});
      box.addEventListener('pointermove',e=>{if(!drag)return;focus=null;manualZoom=true;center=[drag.c[0]-(e.clientX-drag.x),drag.c[1]-(e.clientY-drag.y)];draw();});
      box.addEventListener('pointerup',()=>drag=null);box.addEventListener('pointercancel',()=>drag=null);
      let lastShape='';
      return {update(rows){const shape=JSON.stringify(rows.map(r=>[r.courier_id,r.name,r.latitude,r.longitude,r.on_route]));points=rows;if(shape!==lastShape){lastShape=shape;draw();}},focus:setFocus,destroy(){observer?.disconnect();tiles.clear();box.replaceChildren();}};
    }
    function startFleet(){
      const section=output.querySelector('.od-live-fleet');if(!section||!current()||!canManagePolicy())return;
      const epoch=++fleetGeneration;fleetMap=buildFleetMap(section);
      const valid=()=>epoch===fleetGeneration&&current()&&section.isConnected&&canManagePolicy();
      const recent=r=>r.available&&!r.stale&&r.location_at&&Number.isFinite(r.latitude)&&Number.isFinite(r.longitude);
      function paint(){
        if(!valid())return;
        const receivedAge=Date.now()-lastReceived;
        const snapshot=receivedAge<=30000?lastSnapshot:null;
        const server=Date.parse(snapshot?.summary?.observed_at);
        const rows=(snapshot?.items||[]).map(r=>({...r,stale:r.stale||!Number.isFinite(server)||!Number.isFinite(Date.parse(r.location_at))||server-Date.parse(r.location_at)+receivedAge>=30000}));
        const fresh=rows.filter(recent),available=rows.filter(r=>r.available);
        const connection=section.querySelector('[data-live-connection]');connection.textContent=snapshot?(fleetMode==='sse'?'Ao vivo':'Atualizado'):(lastReceived?'Reconectando':'Conectando');
        connection.dataset.connected=String(!!snapshot);
        section.querySelector('[data-live-metrics]').innerHTML=[['Com GPS',fresh.length],['Sem GPS',available.length-fresh.length],['Em rota',snapshot?.summary?.on_route??0]].map(([label,n])=>'<div><small>'+esc(label)+'</small><strong>'+esc(snapshot?String(n):'—')+'</strong></div>').join('');
        const list=section.querySelector('[data-live-list]');list.hidden=fresh.length===0;
        const listShape=JSON.stringify(fresh.map(r=>[r.courier_id,r.name]));
        if(list.dataset.shape!==listShape){list.dataset.shape=listShape;list.replaceChildren();
        for(const [i,r] of fresh.entries()){
          const btn=document.createElement('button');btn.type='button';btn.className='os-button os-outline os-small od-live-person';btn.textContent=(i+1)+' · '+r.name;btn.onclick=()=>fleetMap?.focus(String(r.courier_id));list.append(btn);
        }}
        fleetMap?.update(fresh);
        const byId=new Map(rows.map(r=>[String(r.courier_id),r]));
        output.querySelectorAll('[data-live-courier]').forEach(card=>{
          const id=card.dataset.liveCourier,r=byId.get(id),status=card.querySelector('[data-live-status]'),freshPoint=r&&recent(r);if(!status)return;
          const label=!snapshot?'GPS · Consultando':!r?'Fora do expediente':!r.available?'GPS pausado':freshPoint?'GPS ativo':'Sem GPS';
          const detail=freshPoint?new Date(r.location_at).toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'}):'';
          const statusShape=JSON.stringify([label,detail,!!freshPoint]);
          if(status.dataset.shape===statusShape)return;status.dataset.shape=statusShape;
          status.innerHTML='<span class="od-live-driver-status" data-fresh="'+String(!!freshPoint)+'">'+gpsIcon+'<span>'+esc(label)+'</span>'+(detail?'<time datetime="'+esc(r.location_at)+'">'+esc(detail)+'</time>':'')+'</span>'+(freshPoint?'<button type="button" class="os-button os-outline os-small" data-live-focus>'+fitIcon+'Localizar</button>':'');
          const b=status.querySelector('[data-live-focus]');if(b)b.onclick=()=>{fleetMap?.focus(id);section.scrollIntoView?.({block:'nearest',behavior:'smooth'});};
        });
      }
      fleetPaint=paint;
      let snapshots=0,pollBusy=false,streamReceived=0,streamStarted=0,retryAt=0;
      function accept(data,mode){if(!valid()||!Array.isArray(data?.items)||!data.summary)return;snapshots++;lastSnapshot=data;lastReceived=Date.now();fleetMode=mode;paint();}
      async function snapshot(){
        if(!valid()||pollBusy||document.visibilityState==='hidden')return;
        pollBusy=true;const before=snapshots;
        try{const data=await call('/logistics/positions');if(valid()&&snapshots===before)accept(data,'poll');}catch{paint();}finally{pollBusy=false;}
      }
      async function poll(){if(!valid()||fleetLive)return;await snapshot();if(valid()&&!fleetLive)fleetTimer=setTimeout(poll,5000);}
      function fallback(stream){if(!valid()||(stream&&stream!==fleetLive))return;fleetLive?.close();fleetLive=null;clearTimeout(fleetTimer);retryAt=Date.now()+30000;void poll();}
      const tenantMatch=String(couriers?.portal_path||'').match(/^\/entregador\/([0-9a-f-]{36})\/?$/i);
      const streamPath=livePath||(tenantMatch?'/api/v1/tenants/'+encodeURIComponent(tenantMatch[1])+'/delivery/logistics/positions/stream':null);
      function connectStream(){
        if(!valid()||fleetLive||!streamPath||typeof EventSource!=='function')return false;
        clearTimeout(fleetTimer);streamReceived=0;streamStarted=Date.now();
        try{
          const source=new EventSource(streamPath);fleetLive=source;
          source.addEventListener('positions',event=>{if(!valid()||fleetLive!==source)return;try{const data=JSON.parse(event.data);if(!Array.isArray(data?.items))throw Error();streamReceived=Date.now();accept(data,'sse');}catch{fallback(source);}});
          source.addEventListener('access-ended',()=>{if(!valid()||fleetLive!==source)return;stopFleet();section.querySelector('[data-live-connection]').textContent='Acesso encerrado';section.querySelector('[data-live-connection]').dataset.connected='false';section.querySelector('[data-live-list]').replaceChildren();section.querySelector('[data-live-metrics]').replaceChildren();section.querySelector('[data-live-frame]').dataset.hasPoints='false';section.querySelector('[data-live-selected]').hidden=true;output.querySelectorAll('[data-live-status]').forEach(n=>n.textContent='GPS indisponível');});
          source.onerror=()=>fallback(source);
          fleetTimer=setTimeout(()=>{if(valid()&&fleetLive===source&&!streamReceived)fallback(source);},6000);return true;
        }catch{fallback();return true;}
      }
      if(connectStream())void snapshot();else void poll();
      fleetGuard=setInterval(()=>{if(!valid()){stopFleet();return;}if(fleetLive&&Date.now()-(streamReceived||streamStarted)>15000)fallback(fleetLive);else if(!fleetLive&&retryAt&&Date.now()>=retryAt){retryAt=0;connectStream();}paint();},5000);
    }

    function livePositionsPlot(rows){
      const points=rows.filter(r=>r.available&&!r.stale&&r.location_at&&Number.isFinite(r.latitude)&&Number.isFinite(r.longitude));
      if(!points.length)return '';
      const minLat=Math.min(...points.map(r=>r.latitude)),maxLat=Math.max(...points.map(r=>r.latitude)),
        minLon=Math.min(...points.map(r=>r.longitude)),maxLon=Math.max(...points.map(r=>r.longitude));
      const dx=Math.max(maxLon-minLon,0.002),dy=Math.max(maxLat-minLat,0.002);
      const cx=(minLon+maxLon)/2,cy=(minLat+maxLat)/2;
      const markers=points.map((r,i)=>{
        const x=250+(r.longitude-cx)/dx*380,y=125-(r.latitude-cy)/dy*170;
        return '<g><title>'+esc(r.name)+'</title><circle cx="'+x+'" cy="'+y+'" r="12" fill="#2563eb" stroke="white" stroke-width="2"/><text x="'+x+'" y="'+(y+4)+'" fill="white" font-size="11" text-anchor="middle">'+(i+1)+'</text></g>';
      }).join('');
      return '<figure class="os-card"><figcaption>Posições simultâneas · '+points.length+' com GPS recente</figcaption><svg width="100%" viewBox="0 0 500 250" role="img" aria-label="Posições relativas dos entregadores, sem ruas"><rect x="1" y="1" width="498" height="248" rx="12" fill="none" stroke="currentColor" opacity=".3"/><path d="M250 15V235 M15 125H485" stroke="currentColor" stroke-dasharray="4 6" opacity=".2"/><text x="250" y="15" text-anchor="middle" fill="currentColor" font-size="10">Norte</text>'+markers+'</svg><p class="os-help">Visão relativa, sem ruas ou escala de distância. Abra a posição individual no mapa de ruas.</p><ol>'+points.map(r=>'<li>'+esc(r.name)+'</li>').join('')+'</ol></figure>';
    }

    async function readMonitor(region){
      clearTimeout(monitorTimer);
      if(!current()||!region?.isConnected||!canManagePolicy())return;
      const token=++monitorRead,section=region.closest('.os-delivery-monitor');
      const refresh=section.querySelector('[data-os-action=logistics-positions]');
      const auto=section.querySelector('[data-logistics-auto]');
      const valid=()=>current()&&region.isConnected&&canManagePolicy()&&token===monitorRead;
      refresh.disabled=true;
      region.setAttribute('aria-busy','true');
      if(!region.dataset.loaded)region.innerHTML=loading('Consultando operação…');
      const n=value=>new Intl.NumberFormat('pt-BR').format(value);
      const stamp=value=>new Date(value).toLocaleString('pt-BR',{timeZone:policy.timezone});
      try{
        const result=await call('/logistics/positions');
        if(!valid())return;
        const a=result.summary;
        const indicators=[['Aguardando despacho',a.waiting_dispatch,'deliveryReceipt'],['Aguardando aceite',a.waiting_acceptance,'clock'],
          ['Aguardando carga',a.waiting_load??0,'deliveryReceipt'],['Em rota',a.on_route,'deliveryTruck'],['Agendadas para depois',a.scheduled,'calendar'],['Em expediente',a.in_shift,'users'],['Disponíveis',a.available,'check']];
        region.innerHTML='<div class="os-delivery-monitor-metrics">'+indicators.map(([label,value,symbol])=>
          '<div class="os-card os-metric"><div class="os-metric-head"><span>'+esc(label)+'</span>'+icon(symbol)+'</div><strong>'+esc(n(value))+'</strong></div>').join('')+'</div>'+
          (a.scheduled_past_due?'<p class="os-help">Atenção: '+esc(n(a.scheduled_past_due))+' entrega(s) agendada(s) com horário passado e ainda em aberto.</p>':'')+
          (a.unlinked_on_route?'<p class="os-help">'+esc(n(a.unlinked_on_route))+' entrega(s) em rota sem entregador cadastrado vinculado.</p>':'')+
          '<p class="os-help">Consulta em '+esc(stamp(a.observed_at))+' · '+esc(n(a.fresh_positions))+' posição(ões) recente(s).</p>'+
          livePositionsPlot(result.items)+
          (result.items.length?table(['Entregador','Disponibilidade','Em rota','Aguardando aceite','Aguardando carga','Última posição'],result.items.map(row=>[
            esc(row.name)+'<br><small>Expediente desde '+esc(stamp(row.shift_started_at))+'</small>',
            esc(row.available?'Disponível':'Indisponível'),esc(n(row.on_route)),esc(n(row.waiting_acceptance)),esc(n(row.waiting_load??0)),
            row.available&&!row.stale&&row.location_at&&Number.isFinite(row.latitude)&&Number.isFinite(row.longitude)?
              '<span>'+esc('GPS recente · '+stamp(row.location_at))+'</span><br><a rel="noreferrer" target="_blank" href="https://www.openstreetmap.org/?mlat='+encodeURIComponent(row.latitude)+'&amp;mlon='+encodeURIComponent(row.longitude)+'#map=17/'+encodeURIComponent(row.latitude)+'/'+encodeURIComponent(row.longitude)+'">Ver posição no mapa</a>':
              row.stale?'Desatualizada · aguardando GPS':row.available?'Sem localização compartilhada':'GPS pausado'])):'<p class="os-help">Nenhum entregador em expediente.</p>')+
          '<p class="os-help">A posição depende do GPS autorizado. Após 30 segundos sem atualização, as coordenadas são ocultadas. A disponibilidade não comprova capacidade do veículo.</p>'+
          (routeButton?'<div class="os-actions">'+routeButton('Ver entregas','entregas-delivery','os-outline os-small','deliveryTruck')+'</div>':'');
        region.dataset.loaded='true';
      }catch(ex){
        if(valid())region.innerHTML=error(ex.message||'Não foi possível consultar a operação.');
      }finally{
        if(valid()){
          region.removeAttribute('aria-busy');refresh.disabled=false;
          if(auto.checked){
            const tick=()=>{
              if(!current()||!region.isConnected||!auto.checked||!canManagePolicy())return;
              if(document.visibilityState==='hidden'){monitorTimer=setTimeout(tick,5000);return;}
              void readMonitor(region);
            };
            monitorTimer=setTimeout(tick,5000);
          }
        }
      }
    }

    async function savePolicy(changes) {
      const {revision,timezone,offering,...settings}=policy;
      const saved=await call('/logistics','PUT',{...settings,...changes,expected_revision:revision});
      if (!saved?.revision) throw Error('Confira a configuração antes de repetir.');
    }

    function editCoverage() {
      const content=selectField('Cálculo da taxa','logistics_mode',modes,policy.coverage_mode)+
        '<p class="os-help">Com a taxa por bairro, pedidos com entrega só podem ser confirmados para bairros atendidos.</p>';
      openEditor('Configurar cobertura',content,async(form,values)=>{
        await savePolicy({coverage_mode:values.logistics_mode});
      },'Cobertura salva.');
    }

    function editArea(index) {
      const area=policy.areas[index];
      const content='<div class="os-form-grid">'+
        field('Cidade','logistics_city','text',area?.city||'','required maxlength="120"')+
        selectField('UF','logistics_state',[['','Selecione'],...states],area?.state||'','required')+
        field('Bairro','logistics_neighborhood','text',area?.neighborhood||'','required maxlength="120"')+
        selectField('Cobertura','logistics_kind',kinds,area?.kind||'included')+
        moneyField('Taxa de entrega','logistics_fee','text',window.OrionFields.moneyDisplay(area?.fee_cents??0))+
        moneyField('Pedido mínimo em produtos','logistics_minimum','text',window.OrionFields.moneyDisplay(area?.minimum_cents??0))+
        moneyField('Entrega grátis a partir de','logistics_free_from','text',area?.free_from_cents?window.OrionFields.moneyDisplay(area.free_from_cents):'')+
        field('Prazo estimado em minutos','logistics_eta','number',area?.eta_minutes||'','min="1" max="1440" step="1"')+'</div>';
      openEditor(area?'Editar bairro':'Novo bairro',content,async(form,values)=>{
        const kind=values.logistics_kind;
        const data={city:values.logistics_city, state:values.logistics_state, neighborhood:values.logistics_neighborhood,
          kind, fee_cents:kind==='excluded'?0:window.OrionFields.parseMoney(values.logistics_fee,{required:true,min:0,max:currencyLimit})};
        if (kind==='included') {
          data.minimum_cents=window.OrionFields.parseMoney(values.logistics_minimum,{min:0,max:currencyLimit})||0;
          data.free_from_cents=window.OrionFields.parseMoney(values.logistics_free_from,{min:0,max:currencyLimit})||null;
          data.eta_minutes=values.logistics_eta?number(values.logistics_eta,1,1440):null;
        }
        const areas=[...policy.areas];
        if (area) areas[index]=data;
        else areas.push(data);
        await savePolicy({areas});
      },'Bairro salvo.',{bind:dialog=>{
        const form=dialog.querySelector('form'), toggle=()=>{
          const hidden=form.elements.logistics_kind.value==='excluded';
          for (const name of ['logistics_fee','logistics_minimum','logistics_free_from','logistics_eta']) {
            const input=form.elements[name];
            input.closest('[data-field-wrapper]').hidden=hidden;
            input.disabled=hidden;
          }
        };
        form.elements.logistics_kind.addEventListener('change',toggle);
        toggle();
      }});
    }

    function editSchedule() {
      const content=checkField('Aceitar agendamentos','logistics_schedule_enabled',policy.scheduling_enabled)+
        '<div class="os-form-grid">'+
        field('Antecedência mínima em minutos','logistics_lead','number',policy.lead_minutes,'required min="0" max="1440" step="1"')+
        field('Limite em dias','logistics_horizon','number',policy.horizon_days,'required min="1" max="90" step="1"')+'</div>';
      openEditor('Configurar agendamento',content,async(form,values)=>{
        await savePolicy({scheduling_enabled:form.elements.logistics_schedule_enabled.checked,
          lead_minutes:number(values.logistics_lead,0,1440),horizon_days:number(values.logistics_horizon,1,90)});
      },'Agendamento salvo.');
    }

    function editWindow(index) {
      const existing=policy.windows[index];
      const content='<div class="os-form-grid">'+selectField('Dia','logistics_weekday',weekdays,existing?.weekday??0)+
        field('Início','logistics_start','time',existing?.start||'09:00','required step="60"')+
        field('Fim','logistics_end','text',existing?.end||'18:00','required pattern="(?:[01][0-9]|2[0-3]):[0-5][0-9]|24:00" maxlength="5" placeholder="HH:MM"')+
        '</div><p class="os-help">Para encerrar à meia-noite, use 24:00 no fim da janela.</p>';
      openEditor(existing?'Editar janela':'Nova janela',content,async(form,values)=>{
        const data={weekday:Number(values.logistics_weekday),start:values.logistics_start,end:values.logistics_end};
        const windows=[...policy.windows];
        if (existing) windows[index]=data;
        else windows.push(data);
        await savePolicy({windows});
      },'Janela salva.');
    }

    function remove(index,kind,label) {
      openEditor('Remover '+label,'<p>Confirme a remoção de '+esc(kind==='areas'?policy.areas[index].neighborhood:
        days[policy.windows[index].weekday]+' '+policy.windows[index].start+'–'+policy.windows[index].end)+'.</p>',async()=>{
        await savePolicy({[kind]:policy[kind].filter((_,position)=>position!==index)});
      },'Remoção concluída.',{label:'Remover'});
    }

    function invitationSaved(prefix,saved){
      const status=saved?.email_delivery?.status;
      if(status==='queued')return prefix+' Convite por e-mail na fila de envio.';
      if(status==='accepted')return prefix+' Convite aceito pelo serviço de e-mail.';
      if(status==='uncertain')return prefix+' Envio em verificação.';
      if(status&&status!=='manual')return prefix+' Envio indisponível. Confira o convite em Gerenciar acesso.';
      return prefix;
    }
    function vehicleEditor(courier){
      const vehicles=(courier?.vehicles||[]).map(v=>({...v,rules:(v.rules||[]).map(r=>({...r}))})),products=new Map();
      let host,loadingProducts=false,loaded=false,feedback='';
      const html='<section class="od-courier-editor-section"><h3>'+icon('deliveryTruck')+'Veículos do entregador</h3><div class="os-delivery-image-grid" role="group" aria-label="Adicionar veículo">'+vehicleModels.map(([kind,label])=>'<button type="button" class="os-service-option" data-fleet-add="'+kind+'"><img class="os-delivery-preset-image" src="'+vehicleImage(kind)+'" alt="" loading="lazy"><span>'+esc(label)+'</span></button>').join('')+'</div><div data-fleet-vehicles class="od-fleet-vehicles"></div><p class="os-help" data-fleet-feedback role="status"></p></section>';
      const kg=g=>g==null?'':String(g/1000);
      const grams=value=>{const s=String(value||'').trim().replace(',','.');const g=Number(s)*1000;return s&&Number.isFinite(g)&&g>0&&Math.abs(g-Math.round(g))<1e-6?Math.round(g):null;};
      const input=(key,value,label,attrs='')=>'<label class="os-field"><span>'+esc(label)+'</span><input data-fleet-field="'+key+'" value="'+esc(value??'')+'" '+attrs+'></label>';
      const options=id=>[['','Selecione o produto'],...[...products.values()].map(r=>[r.variant_id,[r.name,r.variant_name].filter(Boolean).join(' · ')]),...(id&&!products.has(id)?[[id,'Produto cadastrado anteriormente']]:[])].map(([key,label])=>'<option value="'+esc(key)+'"'+(id===key?' selected':'')+'>'+esc(label)+'</option>').join('');
      function draw(){
        if(!host?.isConnected)return;
        host.querySelector('[data-fleet-feedback]').textContent=feedback||(!vehicles.length?'Nenhum veículo selecionado.':loadingProducts?'Carregando produtos…':'');
        host.querySelector('[data-fleet-vehicles]').innerHTML=vehicles.map((v,i)=>'<section class="os-card od-fleet-vehicle" data-fleet-index="'+i+'"><header class="od-fleet-head"><img src="'+vehicleImage(v.kind)+'" alt=""><div><strong>'+esc(vehicleLabels[v.kind])+'</strong><small>Veículo '+(i+1)+'</small></div><button type="button" class="os-button os-ghost os-small" data-fleet-remove aria-label="Remover veículo '+(i+1)+'">'+icon('trash')+'</button></header><div class="os-form-grid od-fleet-fields">'+input('name',v.name,'Apelido (opcional)','maxlength="80"')+input('plate',v.plate,'Placa (opcional)','maxlength="12" placeholder="ABC1D23"')+input('max_weight_g',kg(v.max_weight_g),'Carga útil disponível (kg)','inputmode="decimal" placeholder="Ex.: 112"')+'</div><h4>Capacidade por produto</h4><div class="od-fleet-rules">'+v.rules.map((r,j)=>'<div class="od-fleet-rule" data-fleet-rule="'+j+'"><div class="od-fleet-rule-top"><label class="os-field"><span>Produto</span><select data-fleet-field="variant_id">'+options(r.variant_id)+'</select></label><button type="button" class="os-button os-ghost os-small" data-fleet-remove-rule="'+j+'" aria-label="Remover produto">'+icon('trash')+'</button></div><div class="os-form-grid od-fleet-fields">'+input('max_units',r.max_units,'Limite (un.)','inputmode="numeric"')+input('unit_weight_g',kg(r.unit_weight_g),'Peso cheio/un. (kg)','inputmode="decimal"')+input('return_weight_g',kg(r.return_weight_g),'Peso vazio (opcional, kg)','inputmode="decimal"')+'</div></div>').join('')+'</div><button type="button" class="os-button os-outline os-small" data-fleet-add-rule>'+icon('plus')+'Adicionar produto</button><label class="os-check"><input data-fleet-field="allow_mixed" type="checkbox" '+(v.allow_mixed?'checked':'')+'> Permitir carga mista compatível</label><label class="os-check"><input data-fleet-field="confirmed" type="checkbox" '+(v.confirmed?'checked':'')+'> Confirmo os limites reais, o espaço, a fixação e a homologação.</label></section>').join('');
      }
      async function loadProducts(){
        if(loaded||loadingProducts||!host?.isConnected)return;
        loadingProducts=true;feedback='';draw();
        try{let offset=0;for(let page=0;page<40;page++){
          const result=await call('/catalog?'+query({state:'active',offset}));
          if(!host?.isConnected)return;
          for(const row of result.items||[])products.set(row.variant_id,row);
          if(!result.has_more){loaded=true;break;}
          offset+=result.limit||25;
        }
        if(!products.size)feedback='Cadastre produtos antes de configurar a carga.';
        else if(!loaded)feedback='Exibindo até 1.000 variações do catálogo.';
        }catch{feedback='Não foi possível consultar produtos. Selecione um veículo novamente para tentar.';}
        finally{loadingProducts=false;draw();}
      }
      function store(node){
        const card=node.closest('[data-fleet-index]'),key=node.dataset.fleetField;if(!card||!key)return;
        const v=vehicles[Number(card.dataset.fleetIndex)],rule=node.closest('[data-fleet-rule]'),target=rule?v.rules[Number(rule.dataset.fleetRule)]:v;
        if(!target)return;
        if(node.type==='checkbox')target[key]=node.checked;
        else if(key.endsWith('_g'))target[key]=grams(node.value);
        else if(key==='max_units')target[key]=/^[1-9]\d*$/.test(node.value)?Number(node.value):null;
        else target[key]=node.value;
        if(!['confirmed','name','plate'].includes(key)){v.confirmed=false;card.querySelector('[data-fleet-field=confirmed]').checked=false;}
      }
      return {html,bind(dialog){
        host=dialog.querySelector('[data-fleet-vehicles]')?.parentElement;if(!host)return;draw();
        host.addEventListener('input',e=>store(e.target));
        host.addEventListener('change',e=>{if(e.target.matches('select,input[type=checkbox]'))store(e.target);});
        host.addEventListener('click',event=>{
          const b=event.target.closest('button');if(!b||!host.contains(b))return;
          const card=b.closest('[data-fleet-index]'),v=card&&vehicles[Number(card.dataset.fleetIndex)];
          if(b.dataset.fleetAdd){
            if(vehicles.length>=12){feedback='Até 12 veículos por entregador.';draw();return;}
            vehicles.push({id:crypto.randomUUID(),kind:b.dataset.fleetAdd,name:'',plate:'',max_weight_g:null,allow_mixed:false,confirmed:false,rules:[{variant_id:'',max_units:null,unit_weight_g:null,return_weight_g:null}]});draw();void loadProducts();
          }else if(b.hasAttribute('data-fleet-remove')&&v){vehicles.splice(Number(card.dataset.fleetIndex),1);draw();}
          else if(b.hasAttribute('data-fleet-add-rule')&&v){if(v.rules.length>=150)return;v.rules.push({variant_id:'',max_units:null,unit_weight_g:null,return_weight_g:null});v.confirmed=false;draw();}
          else if(b.hasAttribute('data-fleet-remove-rule')&&v){v.rules.splice(Number(b.dataset.fleetRemoveRule),1);v.confirmed=false;draw();}
        });
        if(vehicles.length)void loadProducts();
      },value(){
        if(!vehicles.length&&!courier?.vehicle_capacity_managed&&!courier?.vehicles?.length)return undefined;
        if(!vehicles.length)throw Error('Mantenha ao menos um veículo para controlar a capacidade.');
        for(const v of vehicles){
          if(!v.max_weight_g||!v.confirmed||!v.rules.length||v.rules.some(r=>!r.variant_id||!r.unit_weight_g||!r.max_units))throw Error('Confira a capacidade, os produtos, os pesos e a confirmação de cada veículo.');
          if(new Set(v.rules.map(r=>r.variant_id)).size!==v.rules.length)throw Error('Não repita o mesmo produto no veículo.');
        }
        return vehicles.map(v=>({id:v.id,kind:v.kind,name:v.name?.trim()||null,plate:v.plate?.trim()||null,max_weight_g:v.max_weight_g,allow_mixed:!!v.allow_mixed,confirmed:!!v.confirmed,rules:v.rules.map(r=>({variant_id:r.variant_id,unit_weight_g:r.unit_weight_g,max_units:r.max_units,return_weight_g:r.return_weight_g||null}))}));
      }};
    }
    function editCourier(courier) {
      const fleet=vehicleEditor(courier);
      const content=(couriersOnly?'<div class="od-courier-editor">':'')+
        '<div class="'+(couriersOnly?'od-courier-editor-fields':'os-form-grid')+'">'+field('Nome','logistics_courier_name','text',courier?.name||'','required maxlength="120" placeholder="Nome completo"')+
        field('Telefone','logistics_courier_phone','tel',courier?.phone||'','autocomplete="tel" maxlength="40"')+'</div>'+
        checkField('Entregador ativo','logistics_courier_active',courier?.active??true)+fleet.html+
        (!courier&&couriersOnly&&canManagePolicy()?'<section class="od-courier-editor-section"><h3>'+icon('shieldCheck')+'Acesso ao aplicativo</h3>'+field('E-mail do entregador (opcional)','driver_email','email','','maxlength="254" autocomplete="off"')+'<p class="os-help">Ao salvar com e-mail, a Orion envia o convite automaticamente. O entregador confirma o e-mail e cria a própria senha.</p></section>':'')+
        (couriersOnly?'</div>':'');
      openEditor(courier?'Editar entregador':'Novo entregador',content,async(form,values,key)=>{
        const data={name:values.logistics_courier_name,phone:values.logistics_courier_phone||null,
          active:form.elements.logistics_courier_active.checked};
        const vehicles=fleet.value();if(vehicles!==undefined)data.vehicles=vehicles;
        const email=values.driver_email?.trim().toLowerCase();
        if(email&&!data.active)throw Error('Ative o entregador para liberar o acesso.');
        const enrollment={...data,email};
        const saved=courier?await call('/logistics/couriers/'+encodeURIComponent(courier.id),'PUT',
          {...data,expected_revision:courier.revision}):email?await call('/logistics/couriers/enroll','POST',{...enrollment,idempotency_key:key(enrollment)}):await call('/logistics/couriers','POST',{...data,idempotency_key:key(data)});
        if (!saved?.id) throw Error('Confira o cadastro antes de repetir.');
        if (!courier) Object.assign(filters,{search:'',offset:0,active_only:false});
        return saved;
      },saved=>invitationSaved('Entregador salvo.',saved),{bind:dialog=>fleet.bind(dialog)});
    }

    host.addEventListener('submit',event=>{
      if (event.target.id!=='osDeliveryCouriersFilter'||!current()) return;
      event.preventDefault();
      if(couriersOnly){applyCourierFilters(event.target);return;}
      const names=event.target.elements;
      Object.assign(filters,{search:names.logistics_courier_search.value.trim(),offset:0,active_only:names.logistics_courier_status.value==='active'});
      void read();
    });
    host.addEventListener('input',event=>{
      if(!couriersOnly||!current()||!event.target.matches('#osDeliveryCouriersFilter [name=logistics_courier_search]'))return;
      clearTimeout(courierSearchTimer);
      const form=event.target.form;
      courierSearchTimer=setTimeout(()=>applyCourierFilters(form),280);
    });
    host.addEventListener('change',event=>{
      if(couriersOnly&&current()&&event.target.matches('#osDeliveryCouriersFilter [name=logistics_courier_status]')){
        applyCourierFilters(event.target.form);return;
      }
      if(!event.target.matches('[data-logistics-auto]')||!current()||!canManagePolicy())return;
      clearTimeout(monitorTimer);
      if(event.target.checked)void readMonitor(output.querySelector('[data-logistics-positions]'));
    });
    host.addEventListener('click',event=>{
      const node=event.target.closest('button'),action=node?.dataset.osAction;
      if (!action?.startsWith('logistics-')||!current()) return;
      event.stopPropagation();
      if (action==='logistics-retry') {void read();return;}
      if(action==='logistics-driver-access'&&canManagePolicy()){
        const path='/logistics/couriers/'+encodeURIComponent(node.dataset.osLogisticsCourier)+'/portal';
        node.disabled=true;
        void call(path).then(grant=>{
          if(!current()||!node.isConnected)return;
          const link=new URL(grant.portal_path.replace(/\/$/,'')+'/',location.origin),invite=new URL(link.href);
          invite.searchParams.set('primeiro-acesso','1');
          const content='<div class="od-courier-editor">'+field('E-mail do entregador','driver_email','email',grant.email||'','maxlength="254" autocomplete="off"')+
            '<p class="os-help">Ao salvar um novo e-mail, o convite é enviado automaticamente. Para revogar, apague o e-mail e salve.</p>'+
            '<section class="od-courier-editor-section"><h3>'+icon('link')+'Convite de primeiro acesso</h3>'+
            field('Link de primeiro acesso','driver_portal','text',invite.href,'readonly')+
            '<div class="os-actions od-courier-invite-actions"><button class="os-button os-outline" type="button" data-copy-driver>'+icon('copy')+'Copiar convite</button><a class="os-button os-outline" href="'+esc(link.href)+'" target="_blank" rel="noopener noreferrer">'+icon('external')+'Abrir aplicativo</a></div>'+
            '<p class="os-help" data-driver-copy-status aria-live="polite">'+(grant.email?esc(grant.email_delivery?.message||'Convite disponível para o e-mail autorizado.'):'Salve o e-mail antes de compartilhar o convite.')+'</p></section></div>';
          openEditor('Acesso do entregador',content,async(form,values)=>{
            const email=values.driver_email.trim().toLowerCase()||null;
            if(email!==grant.email)return await call(path,'PUT',{email,expected_revision:grant.revision});
          },saved=>invitationSaved('Acesso do entregador salvo.',saved),{label:'Salvar acesso',bind:dialog=>{
            const form=dialog.querySelector('form'),copy=dialog.querySelector('[data-copy-driver]'),status=dialog.querySelector('[data-driver-copy-status]');
            const sync=()=>{copy.disabled=!grant.email||form.elements.driver_email.value.trim().toLowerCase()!==grant.email;};
            form.elements.driver_email.addEventListener('input',sync);sync();
            copy.addEventListener('click',async()=>{
              const message='Seu acesso à Central do Entregador Orion foi liberado. Use o e-mail '+grant.email+' para entrar ou criar sua senha e confirmar o e-mail: '+invite.href;
              try{await navigator.clipboard.writeText(message);status.textContent='Convite copiado. Envie ao entregador.';}
              catch{form.elements.driver_portal.focus();form.elements.driver_portal.select();status.textContent='Copie o link selecionado e informe ao entregador o e-mail autorizado.';}
            });
          }});
        }).catch(ex=>{if(current())node.insertAdjacentHTML('afterend',error(ex.message));}).finally(()=>{node.disabled=false;});
        return;
      }
      if(action==='logistics-positions'&&canManagePolicy()){
        void readMonitor(output.querySelector('[data-logistics-positions]'));
        return;
      }
      if (action==='logistics-registry'&&canManagePolicy()) {
        const panel=output.querySelector('[data-logistics-registry]');
        node.disabled=true;
        panel.innerHTML=loading('Consultando o CNPJ da empresa…');
        void call('/logistics/anp').then(result=>{
          if (!current()||!panel.isConnected) return;
          const labels={company:'Razão social',authorization:'Autorização',published_on:'Publicação',
            distributor:'Distribuidora',storage_class:'Classe de armazenamento',sigaf:'Situação SIGAF'};
          const stamp=new Date(result.checked_at).toLocaleString('pt-BR',{timeZone:policy.timezone});
          panel.innerHTML='<p>Consulta em '+esc(stamp)+' · CNPJ '+esc(result.cnpj)+'</p>'+
            (result.records.length?result.records.map(row=>'<dl>'+Object.entries(labels).map(([key,label])=>
              '<dt>'+label+'</dt><dd>'+esc(row[key]||'Sem informação na resposta')+'</dd>').join('')+'</dl>').join(''):
              '<p>Nenhum registro retornado pela ANP para este CNPJ.</p>');
        }).catch(ex=>{if(current()&&panel.isConnected)panel.innerHTML=error(ex.message);})
          .finally(()=>{node.disabled=false;});
        return;
      }
      if (action==='logistics-courier-prev'||action==='logistics-courier-next') {
        if(output.querySelector('[data-courier-results][aria-busy=true]'))return;
        filters.offset=Math.max(0,couriers.offset+(action==='logistics-courier-next'?couriers.limit:-couriers.limit));
        void read();return;
      }
      const courierAction=action==='logistics-new-courier'||action==='logistics-edit-courier'||action==='logistics-vehicle-status';
      if (!(courierAction?canWrite():canManagePolicy())) return;
      const area=Number(node.dataset.osLogisticsArea),windowIndex=Number(node.dataset.osLogisticsWindow);
      switch (action) {
        case 'logistics-coverage':editCoverage();break;
        case 'logistics-new-area':editArea();break;
        case 'logistics-edit-area':editArea(area);break;
        case 'logistics-remove-area':remove(area,'areas','bairro');break;
        case 'logistics-schedule':editSchedule();break;
        case 'logistics-new-window':editWindow();break;
        case 'logistics-edit-window':editWindow(windowIndex);break;
        case 'logistics-remove-window':remove(windowIndex,'windows','janela');break;
        case 'logistics-vehicle-status':{
          const id=node.dataset.osLogisticsCourier,path='/logistics/couriers/'+encodeURIComponent(id);
          void call(path+'/vehicles').then(data=>{
            if(!current()||!node.isConnected)return;
            const v=data.active_vehicle,kg=g=>g==null?'—':new Intl.NumberFormat('pt-BR',{maximumFractionDigits:3}).format(g/1000)+' kg',pct=n=>n==null?'—':new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1}).format(n)+'%';
            const content='<div class="od-courier-editor"><section class="os-card od-fleet-vehicle">'+(v?'<header class="od-fleet-head"><img src="'+vehicleImage(v.kind)+'" alt=""><div><strong>'+esc(v.label)+'</strong><small>'+esc(v.plate||'Sem placa')+'</small></div></header><div class="os-form-grid od-fleet-fields"><div><small>Carga comprometida</small><br><strong>'+kg(data.weight_g)+'</strong></div><div><small>Peso restante</small><br><strong>'+kg(data.remaining_g)+'</strong></div><div><small>Peso utilizado</small><br><strong>'+pct(data.used_percent)+'</strong></div><div><small>Espaço utilizado</small><br><strong>'+pct(data.space_percent)+'</strong></div></div>':'<p>Selecione o veículo em uso.</p>')+(data.reason?'<p class="os-help">'+esc(data.reason)+'</p>':'')+'</section>'+
              (data.can_switch?selectField('Veículo em uso','fleet_vehicle_id',[['','Selecione'],...data.vehicles.map(v=>[v.id,v.label+(v.plate?' · '+v.plate:'')])],v?.id||''):'<p class="os-help">Conclua os pedidos e confirme a descarga antes de trocar de veículo.</p>')+
              ((data.return_ids||[]).length&&!data.open_orders?checkField('Confirmo a descarga física dos vasilhames recolhidos','fleet_unload',false):'')+'</div>';
            openEditor('Carga e veículo',content,async(form,values)=>{
              if(form.elements.fleet_unload?.checked)await call(path+'/vehicle/unload','POST',{orders:data.return_ids,checked:true});
              if(values.fleet_vehicle_id&&values.fleet_vehicle_id!==v?.id)await call(path+'/vehicle','PUT',{vehicle_id:values.fleet_vehicle_id});
              return {id};
            },'Carga atualizada.');
          }).catch(err=>{if(current())node.insertAdjacentHTML('afterend',error(err.message));});break;
        }
        case 'logistics-new-courier':editCourier();break;
        case 'logistics-edit-courier':editCourier(couriers.items.find(row=>row.id===node.dataset.osLogisticsCourier));break;
      }
    });
    await read();
  }

  window.OrionDeliveryLogistics=Object.freeze({mount});
})();
