/* Controle de Frota uses the shared Orion forms and the Financeiro ledger. */
(() => {
  'use strict';
  const tabs = [['overview','Visão geral'],['vehicles','Veículos'],['expenses','Despesas'],['maintenance','Manutenções']];
  const situations = [['paid','Pago'],['pending','Aguardando pagamento'],['approved','Aprovado'],
    ['quote','Orçamento pendente'],['cancelled','Cancelado']];
  const situationLabels = Object.fromEntries(situations);
  const emptyOption = label => [['',label]];
  const items = value => Array.isArray(value?.items) ? value.items : [];
  const asCount = value => Number(value || 0).toLocaleString('pt-BR');
  const maxFileBytes = 8 * 1024 * 1024;
  const customType = '__custom__';
  function hide(node, hidden) {
    node.hidden = hidden;
    node.classList.toggle('hidden',hidden);
  }

  const labelVehicle = v => v.name + ' · ' + v.plate;
  const situation = row => row.status === 'pending' && ['quote','approved'].includes(row.fleet_phase)
    ? row.fleet_phase : row.status;
  const selectedAmount = filter => ({quote:'quoted_cents',approved:'pending_expense_cents',pending:'pending_expense_cents',
    cancelled:'cancelled_cents'})[filter] || 'expense_cents';
  const validId = id => typeof id === 'string' && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id);
  const pathId = id => encodeURIComponent(id);
  const attachmentLabel = count => 'Anexos'+(Number(count)>0?' ('+asCount(count)+')':'');

  function validDateRange(start, end) {
    const days=(Date.parse(end)-Date.parse(start))/86400000;
    return Number.isInteger(days)&&days>=0&&days<366&&start>='1900-01-01'&&end<='2100-12-31';
  }

  function rememberPeriod(key, filters) {
    if(!key)return;
    const {tab, period, start_date, end_date}=filters;
    try{
      sessionStorage.setItem(key,JSON.stringify({tab,period,start_date,end_date}));
    }catch{}
  }

  function restorePeriod(key, filters) {
    if(!key||filters.tab)return;
    try{
      const saved=JSON.parse(sessionStorage.getItem(key));
      if(tabs.some(([value])=>value===saved?.tab))filters.tab=saved.tab;
      if(['today','week','month','quarter','previous'].includes(saved?.period))filters.period=saved.period;
      if(saved?.period==='custom'&&validDateRange(saved.start_date,saved.end_date)){
        Object.assign(filters,{period:'custom',start_date:saved.start_date,end_date:saved.end_date});
      }
    }catch{}
  }

  function dateRange(preset, today) {
    if (preset === 'today') return {start_date:today,end_date:today};
    if (preset === 'week') {
      const start=new Date(today+'T00:00:00Z');
      start.setUTCDate(start.getUTCDate()-6);
      return {start_date:start.toISOString().slice(0,10),end_date:today};
    }
    if (preset === 'previous') {
      const [year,month] = today.split('-').map(Number);
      const day = d => d.toISOString().slice(0,10);
      return {start_date:day(new Date(Date.UTC(year,month-2,1))),end_date:day(new Date(Date.UTC(year,month-1,0)))};
    }
    if (preset === 'quarter') {
      const [year,month]=today.split('-').map(Number);
      return {start_date:new Date(Date.UTC(year,month-3,1)).toISOString().slice(0,10),end_date:today};
    }
    return {start_date:today.slice(0,7)+'-01',end_date:today};
  }

  function stats(ui, data, filters) {
    const totals = data.totals || {}, key = selectedAmount(filters.situation);
    const categories = data.categories || [], vehicles = data.vehicles || [];
    const amount = row => Number(row?.[key] || 0);
    const byCategory = label => amount(categories.find(row => row.category === label));
    const ranked = vehicles.filter(row => amount(row)>0).sort((a,b) => amount(b)-amount(a));
    const top = ranked[0];
    const periodTitle = key === 'expense_cents' ? 'Total pago no período' : situationLabels[filters.situation];
    const metrics = [
      [key==='expense_cents'?'Total pago':periodTitle,ui.money(amount(totals)),'wallet','revenue'],
      ['Abastecimento',ui.money(byCategory('Abastecimento')),'deliveryTruck','primary'],
      ['Manutenção',ui.money(byCategory('Manutenção')),'settings','violet'],
      ['A pagar',ui.money(totals.pending_expense_cents),'calendarClock','warning'],
    ];
    const secondary=[
      ['Veículos cadastrados',asCount(totals.vehicles)],
      ['Veículos ativos',asCount(totals.active_vehicles)],
      ['Outras despesas',ui.money(byCategory('Outras despesas'))],
      ['Média por veículo',ui.money(totals.vehicles?Math.round(amount(totals)/Number(totals.vehicles)):0)],
      ['Maior custo',top?top.plate+' · '+ui.money(amount(top)):'—'],
      ['Orçamentos pendentes',ui.money(totals.quoted_cents)+' · '+asCount(totals.quote_count)+' registro(s)'],
    ];
    const byMonth=(data.months||[]).map(row=>({date:row.month,amount_cents:amount(row)}));
    const months=byMonth.some(row=>row.amount_cents>0)?'<div class="odd-chart-readout of-fleet-chart-total"><strong>'+
      ui.money(amount(totals))+'</strong><span>'+ui.esc(periodTitle)+'</span></div>'+
      ui.seriesChart(byMonth,[['amount_cents',periodTitle,'primary']],
        day=>new Intl.DateTimeFormat('pt-BR',{month:'short',year:'2-digit',timeZone:'UTC'}).format(new Date(day+'T00:00:00Z'))):
      ui.empty('chart','Sem valores no período','Altere o período ou a situação financeira.');
    const mix=categories.filter(row=>amount(row)>0).sort((a,b)=>amount(b)-amount(a));
    const costs=mix.length?'<div class="os-category-list">'+mix.map(row=>{
      const percent=Math.round(amount(row)/amount(totals)*100);
      return '<div><div class="os-summary-row"><span>'+ui.esc(row.category)+'</span><strong>'+ui.money(amount(row))+
        '</strong></div><div class="of-share"><div class="os-progress"><span style="width:'+percent+
        '%;background:var(--os-primary)"></span></div><small>'+percent+'%</small></div></div>';
    }).join('')+'</div>':ui.empty('chart','Sem despesas para comparar','');
    const panels=[
      ui.deliveryFinancePanel('fleet-months','Evolução mensal','',months),
      ui.deliveryFinancePanel('fleet-categories','Despesas por categoria','Participação no total do período',costs),
      ...(ranked.length?[
        ui.deliveryFinancePanel('fleet-ranking','Veículos com maior custo','Até seis veículos, em ordem de valor',
          ui.categoryTotals(ranked.map(x=>({category:x.plate+' · '+x.vehicle_name,amount_cents:amount(x)})),'expense'),'',true)
      ]:[]),
    ];
    const charts='<div class="os-delivery-dashboard-grid of-fleet-charts">'+panels.join('')+'</div>';
    if(filters.detail)return charts;
    return '<div class="os-delivery-dashboard-metrics of-fleet-metrics" data-fleet-metrics>'+metrics.map(args=>ui.deliveryCompactMetric(...args)).join('')+
      '</div>'+charts+'<details class="os-more-fields of-fleet-summary"><summary>'+ui.icon('list')+
      '<span class="os-disclosure-label">Resumo completo da frota</span></summary><dl class="os-disclosure-body of-fleet-summary-list">'+
      secondary.map(([label,value])=>'<div><dt>'+ui.esc(label)+'</dt><dd>'+ui.esc(value)+'</dd></div>').join('')+'</dl></details>';
  }

  function action(ui, label, name, id='', symbol='', style='os-outline os-small') {
    return ui.button(label,'fleet-'+name,style,symbol,'data-fleet-action="'+name+'"'+(id?' data-fleet-id="'+ui.esc(id)+'"':''));
  }

  function pageControls(ui, result) {
    const {offset,limit,total} = result;
    if (total<=limit && !offset) return '';
    return '<div class="os-pagination"><span>'+asCount(Math.min(offset+1,total))+'–'+asCount(Math.min(offset+limit,total))+
      ' de '+asCount(total)+'</span><div class="os-actions">'+
      (offset ? action(ui,'Anterior','page',String(Math.max(0,offset-limit)),'left') : '')+
      (offset+limit<total ? action(ui,'Próxima','page',String(offset+limit),'chevron') : '')+'</div></div>';
  }

  function table(ui, headings, rows) {
    return '<div class="os-table-scroll os-finance-table-scroll"><table class="os-table os-finance-data-table os-finance-ledger-table">'+
      '<thead><tr>'+headings.map(x => '<th>'+ui.esc(x)+'</th>').join('')+'</tr></thead><tbody>'+
      rows.map(row => '<tr class="os-finance-entry">'+row.map((html,i) => '<td data-label="'+ui.esc(headings[i])+
        '" class="'+(i===0?'os-finance-primary':i===headings.length-1?'os-finance-actions-cell':'')+'">'+html+'</td>').join('')+
      '</tr>').join('')+'</tbody></table></div>';
  }

  function vehiclesTable(view, result) {
    const {ui} = view;
    return (result.items.length ? table(ui,['Veículo','Placa','Situação','Entregador','Total pago','Abastecimento','Manutenção','Ações'],
      result.items.map(vehicle => [
        '<strong>'+ui.esc(vehicle.name)+'</strong><small>'+ui.esc(vehicle.make+' '+vehicle.model)+'</small>',
        ui.esc(vehicle.plate),ui.badge(vehicle.active?'active':'inactive'),ui.esc(vehicle.courier_name||'—'),
        ui.money(vehicle.expense_cents),ui.money(vehicle.fuel_cents),ui.money(vehicle.maintenance_cents),
        '<div class="os-actions">'+action(ui,'Ver veículo','detail',vehicle.id,'chevron')+
          (view.canWrite()&&vehicle.active?action(ui,'Registrar despesa','vehicle-expense',vehicle.id,'plus'):'')+'</div>',
      ])) : ui.empty('deliveryTruck','Nenhum veículo encontrado','Cadastre um veículo ou altere os filtros.')) + pageControls(ui,result);
  }

  function expenseTable(view, result, maintenance=false) {
    const {ui} = view;
    const title = maintenance?'Nenhuma manutenção encontrada':'Nenhuma despesa encontrada';
    return (result.items.length ? table(ui,['Lançamento','Veículo','Data','Fornecedor','Valor','Situação','Ações'],
      result.items.map(row => {
        const subtitle=[row.fleet_expense_type!==row.description?row.fleet_expense_type:null,
          row.fleet_odometer_km!=null?asCount(row.fleet_odometer_km)+' km':null].filter(Boolean).join(' · ');
        return [
        '<strong>'+ui.esc(row.description)+'</strong>'+(subtitle?'<small>'+ui.esc(subtitle)+'</small>':''),
        '<strong>'+ui.esc(row.fleet_vehicle_name)+'</strong><small>'+ui.esc(row.fleet_plate)+'</small>',
        ui.fmtDate(ui.dateKey(new Date(row.occurred_at))),ui.esc(row.fleet_supplier||'—'),ui.money(row.amount_cents),
        '<span class="os-badge '+(row.status==='paid'?'os-success':row.status==='pending'?'os-warning':'os-neutral')+'">'+
          ui.esc(situationLabels[situation(row)])+'</span>',
        '<div class="os-actions">'+action(ui,view.canWrite()?'Editar':'Ver','edit-expense',row.id,view.canWrite()?'edit':'chevron')+
          action(ui,attachmentLabel(row.file_count),'attachments',row.id,'fileCheck')+'</div>',
      ];})) : ui.empty('wallet',title,maintenance?'Registre uma manutenção ou altere os filtros.':'Registre uma despesa ou altere os filtros.')) + pageControls(ui,result);
  }

  function expenseTotals(ui, summary) {
    return '<div class="os-delivery-dashboard-metrics of-fleet-metrics of-fleet-list-metrics">'+
      ui.deliveryCompactMetric('Pago',ui.money(summary.expense_cents),'wallet','revenue')+
      ui.deliveryCompactMetric('A pagar',ui.money(summary.pending_expense_cents),'calendarClock','warning')+
      ui.deliveryCompactMetric('Em orçamento',ui.money(summary.quoted_cents),'fileCheck','violet')+'</div>';
  }

  function filterForm(view, filters, meta, vehicles) {
    const {ui} = view, selectedVehicle = filters.detail || filters.vehicle_id || '';
    const category = filters.tab==='maintenance' ? 'Manutenção' : filters.category;
    const types = category ? (meta.categories[category] || []) : Object.values(meta.categories).flat();
    const period = filters.period || 'month';
    const dates = period==='custom' ? filters : dateRange(period,ui.dateKey());
    const select = (label,name,opts,value,extra='') => ui.selectField(label,name,opts,value,extra);
    const filterMode = filters.tab === 'vehicles' && !filters.detail ? 'vehicles' : 'costs';
    const periodFields = select('Período','period',[['today','Hoje'],['week','7 dias'],['month','Este mês'],['quarter','3 meses'],['previous','Mês anterior'],['custom','Personalizado']],period)+
      '<div class="os-form-grid os-wide'+(period==='custom'?'':' hidden')+'" data-fleet-dates '+(period==='custom'?'':'hidden')+'>'+
      ui.field('De','start_date','date',dates.start_date||'','required')+
      ui.field('Até','end_date','date',dates.end_date||'','required')+'</div>';
    return '<form id="osFleetFilters" class="os-form of-fleet-filters'+(filters.filtersOpen?'':' hidden')+'" data-fleet-filter'+
      (filters.filtersOpen?'':' hidden')+'><div class="os-form-grid of-filter-fields">'+periodFields+
      (filterMode==='vehicles' ?
        ui.field('Buscar veículo','search','search',filters.search||'','maxlength="120" placeholder="Placa, nome, marca ou modelo"')+
        select('Cadastro','vehicle_state',[['all','Todos'],['active','Ativos'],['inactive','Inativos']],filters.vehicle_state||'all')
        : (filters.detail?'':select('Veículo','vehicle_id',emptyOption('Todos os veículos').concat(vehicles.map(v=>[v.id,labelVehicle(v)])),selectedVehicle)+
          ui.field('Placa','plate','text',filters.plate||'','maxlength="12" placeholder="Ex.: ABC1D23"'))+
          (filters.tab==='maintenance'?'':select('Categoria','category',emptyOption('Todas as categorias').concat(Object.keys(meta.categories).map(x=>[x,x])),category||''))+
          select('Tipo de despesa','expense_type',typeOptions(types,'Todos os tipos'),filters.expense_type||'')+
          '<div data-fleet-type-filter class="'+(filters.expense_type===customType?'':'hidden')+'">'+
          ui.field('Tipo informado','expense_type_name','text',filters.expense_type_name||'','maxlength="40" placeholder="Nome do serviço ou despesa"')+'</div>'+
          select('Situação financeira','situation',[['all','Todas'],...situations],filters.situation||'all')+
          ui.field('Fornecedor','supplier','text',filters.supplier||'','maxlength="160"'))+
      '</div><div class="os-form-message" data-fleet-filter-message role="alert"></div><div class="os-form-actions">'+action(ui,'Limpar filtros','reset','','refresh')+
      '<button type="submit" class="os-button os-small">Aplicar filtros</button></div></form>';
  }

  function selectedFilters(view, state, tab=state.tab) {
    const range = state.period==='custom' ? {start_date:state.start_date,end_date:state.end_date} :
      dateRange(state.period || 'month',view.ui.dateKey());
    if (tab==='vehicles' && !state.detail) return range;
    return {...range,vehicle_id:state.detail||state.vehicle_id||'',plate:state.detail?'':state.plate,
      category:tab==='maintenance'?'Manutenção':state.category,expense_type:state.expense_type===customType?state.expense_type_name?.trim():state.expense_type,
      situation:state.situation||'all',supplier:state.supplier};
  }

  function detailHeader(view, vehicle) {
    const {ui} = view;
    const properties = [
      ['Placa',vehicle.plate],['Modelo',vehicle.make+' '+vehicle.model],['Tipo',view.meta.vehicle_types[vehicle.kind]],
      ['Ano',vehicle.model_year],['Cor',vehicle.color],['Quilometragem',vehicle.odometer_km!=null?asCount(vehicle.odometer_km)+' km':null],
      ['Aquisição',vehicle.acquired_on?ui.fmtDate(vehicle.acquired_on):null],['Entregador',vehicle.courier_name],['Observações',vehicle.notes],
    ].filter(([,value]) => value!=null && value!=='');
    return '<section class="os-card"><div class="os-card-header"><div><h2>'+ui.esc(vehicle.name)+'</h2>'+
      ui.badge(vehicle.active?'active':'inactive')+'</div><div class="os-actions">'+
      (view.canWrite()?action(ui,'Editar veículo','edit-vehicle',vehicle.id,'edit'):'')+
      (view.canWrite()&&vehicle.active?action(ui,'Registrar despesa','vehicle-expense',vehicle.id,'plus'):'')+
      action(ui,'Foto do veículo','photo',vehicle.id,'fileCheck')+
      (view.canManagePolicy()?action(ui,vehicle.active?'Desativar veículo':'Reativar veículo','vehicle-state',vehicle.id,'settings'):'')+
      '</div></div><dl class="os-form-grid">'+properties.map(([label,value])=>'<div class="os-field"><dt>'+ui.esc(label)+
        '</dt><dd>'+ui.esc(value)+'</dd></div>').join('')+'</dl></section><div class="os-metrics os-section-gap">'+
      [['Total pago acumulado','lifetime_cents','wallet'],['Pago no mês','month_cents','calendarClock'],
        ['Abastecimento acumulado','fuel_cents','deliveryTruck'],['Manutenções acumuladas','maintenance_cents','settings']]
        .map(([label,key,symbol])=>ui.metric(label,ui.money(vehicle[key]),symbol)).join('')+'</div>';
  }

  async function mount(view) {
    const {ui,host,filters} = view;
    restorePeriod(view.preferenceKey,filters);
    filters.tab ||= 'overview';
    let vehicle = null, result = null, epoch=0;
    const meta = await view.call('/options');
    if (!view.allowed()) return;
    view.meta = meta;

    async function render() {
      const revision=++epoch, filter=selectedFilters(view,filters);
      const active=()=>view.allowed()&&revision===epoch;
      host.innerHTML=ui.loading('Carregando Controle de Frota…');
      const qs=ui.query(filter), offset=filters.offset || 0;
      try {
        const paths=['/vehicle-options?'+ui.query({active_only:'false',selected:filters.detail||filters.vehicle_id})];
        if(filters.detail){
          paths.push('/vehicles/'+pathId(filters.detail),'/expenses?'+ui.query({...filter,offset}),'/overview?'+qs,
            '/expenses?'+ui.query({...filter,category:'Manutenção',situation:'paid',expense_type:''}));
        } else if(filters.tab==='overview') paths.push('/overview?'+qs);
        else if(filters.tab==='vehicles'){
          paths.push('/vehicles?'+ui.query({...filter,search:filters.search,state:filters.vehicle_state||'all',offset}));
        } else paths.push('/expenses?'+ui.query({...filter,offset}));
        const [selection,...data]=await Promise.all(paths.map(path=>view.call(path)));
        if (!active()) return;
        let content;
        if (filters.detail) {
          const [record,expenses,trend,maintenance]=data;
          vehicle=record; result=expenses;
          content=detailHeader(view,record)+
            '<section class="os-card os-section-gap"><div class="os-card-header"><h2>Histórico de despesas</h2>'+
            action(ui,'Exportar CSV','export','','download')+'</div>'+expenseTotals(ui,expenses.summary)+expenseTable(view,expenses)+'</section>'+
            '<section class="os-card os-section-gap"><div class="os-card-header"><h2>Últimas manutenções no período</h2></div>'+
            expenseTable(view,{...maintenance,total:5,offset:0,items:maintenance.items.slice(0,5)},true)+'</section>'+stats(ui,trend,filters);
          result={...expenses,items:[...expenses.items,...maintenance.items.slice(0,5)]};
        } else if (filters.tab==='overview') {
          const [report]=data;
          vehicle=null;result=null;content=stats(ui,report,filters);
        } else if (filters.tab==='vehicles') {
          const [records]=data;
          vehicle=null;result=records;content='<section class="os-card">'+vehiclesTable(view,records)+'</section>';
        } else {
          const [records]=data;
          vehicle=null;result=records;
          content=expenseTotals(ui,records.summary)+'<section class="os-card os-section-gap"><div class="os-card-header"><h2>'+
            (filters.tab==='maintenance'?'Histórico de manutenção':'Lançamentos da frota')+'</h2>'+
            action(ui,'Exportar CSV','export','','download')+'</div>'+expenseTable(view,records,filters.tab==='maintenance')+'</section>';
        }
        let buttons='';
        if(view.canWrite()){
          const onVehicles=filters.tab==='vehicles'&&!filters.detail;
          const create=action(ui,'Novo veículo','new-vehicle','','plus',onVehicles?'':'os-outline os-small');
          const maintenance=filters.tab==='maintenance';
          const register=action(ui,maintenance?'Registrar manutenção':'Registrar despesa','new-expense','',maintenance?'settings':'wallet',onVehicles?'os-outline os-small':'');
          buttons=onVehicles?create+register:register+(filters.tab==='overview'?create:'');
        }
        const nav=filters.detail ? action(ui,'Voltar para veículos','back','','left') :
          '<div class="os-pill-tabs od-tab-strip" role="tablist" aria-label="Controle de Frota">'+tabs.map(([value,label])=>
            '<button type="button" role="tab" class="os-pill-tab" aria-selected="'+String(filters.tab===value)+
            '" tabindex="'+(filters.tab===value?'0':'-1')+'" data-fleet-action="tab" data-fleet-id="'+value+'">'+ui.esc(label)+'</button>').join('')+'</div>';
        const range=(filter.start_date===filter.end_date ? ui.fmtDate(filter.start_date) :
          ui.fmtDate(filter.start_date)+' – '+ui.fmtDate(filter.end_date));
        const presets=ui.deliveryFinanceSegments([['today','Hoje'],['week','7 dias'],['month','Este mês'],['quarter','3 meses']],
          filters.period||'month','fleet-preset','data-fleet-period','Período da frota',true);
        const filterButton=ui.button('Filtros','fleet-toggle-filters','os-ghost os-small','settings',
          'data-fleet-action="toggle-filters" aria-controls="osFleetFilters" aria-expanded="'+String(!!filters.filtersOpen)+'"');
        const period=ui.deliveryFinancePanel('fleet-period','Período',range,
          '<div class="of-fleet-period">'+presets+'</div>'+filterForm(view,filters,meta,items(selection)),filterButton);
        host.innerHTML='<div class="os-delivery-dashboard of-fleet-workspace">'+ui.title('Controle de Frota','',buttons)+nav+period+
          '<div class="of-fleet-content">'+content+'</div></div>';
        window.OrionFields?.refresh(host);
      } catch (error) {
        if (active()) host.innerHTML=ui.title('Controle de Frota','')+
          '<div class="os-notice os-error" role="alert"><p>'+ui.esc(error.message)+'</p>'+
          '<div class="os-actions">'+action(ui,'Tentar novamente','reload','','refresh')+
          action(ui,'Limpar filtros','reset','','settings')+'</div></div>';
      }
    }

    host.onclick=async event=>{
      const button=event.target.closest('[data-fleet-action], [data-fleet-period]');
      if (!button || !view.allowed()) return;
      const {fleetAction: verb,fleetId: id}=button.dataset;
      try {
        if(button.dataset.fleetPeriod){
          Object.assign(filters,{period:button.dataset.fleetPeriod,offset:0});
          rememberPeriod(view.preferenceKey,filters);
          await render();
          host.querySelector('[data-fleet-period][aria-pressed=true]')?.focus({preventScroll:true});
        } else if (verb==='tab' && tabs.some(([tab])=>tab===id)) {
          Object.assign(filters,{tab:id,detail:'',offset:0,category:'',expense_type:''});
          rememberPeriod(view.preferenceKey,filters);
          await render();
          host.querySelector('[data-fleet-action="tab"][aria-selected=true]')?.focus();
        } else if (verb==='detail' && validId(id)) {
          Object.assign(filters,{detail:id,offset:0,category:'',expense_type:'',situation:'all',supplier:''}); await render();
        } else if (verb==='toggle-filters') {
          filters.filtersOpen=!filters.filtersOpen;
          hide(host.querySelector('[data-fleet-filter]'),!filters.filtersOpen);
          button.setAttribute('aria-expanded',String(filters.filtersOpen));
        } else if (verb==='back'||verb==='reset') {
          const tab=verb==='back'?'vehicles':filters.tab, detail=verb==='reset'?filters.detail:'';
          const filtersOpen=filters.filtersOpen;
          for (const field of Object.keys(filters)) delete filters[field];
          Object.assign(filters,{tab,detail,filtersOpen,offset:0});
          rememberPeriod(view.preferenceKey,filters);
          await render();
        } else if (verb==='page') {
          filters.offset=Number(id);await render();
        } else if (verb==='reload') await render();
        else if (verb==='new-expense'||verb==='vehicle-expense') await view.editExpense(null,id||filters.detail||'',filters.tab==='maintenance');
        else if (verb==='edit-expense') {
          const entry=result?.items.find(x=>x.id===id);
          if (entry) await view.editExpense(entry,entry.fleet_vehicle_id);
        } else if (verb==='attachments') {
          await openDocuments(view,'entries',id,count=>{
            for(const item of result?.items||[])if(item.id===id)item.file_count=count;
            for(const link of host.querySelectorAll('[data-fleet-action="attachments"]')){
              if(link.dataset.fleetId===id)link.lastChild.textContent=attachmentLabel(count);
            }
          });
        }
        else if (verb==='photo') await openDocuments(view,'vehicles',id);
        else if (verb==='export') await fetchFile(view,'/expenses/export.csv?'+ui.query(selectedFilters(view,filters)),'orion-despesas-frota.csv');
        else if (verb==='new-vehicle'||verb==='edit-vehicle') await vehicleEditor(view,verb==='edit-vehicle'?vehicle:null);
        else if (verb==='vehicle-state' && vehicle?.id===id && view.canManagePolicy()) await confirmVehicleState(view,vehicle);
      } catch (error) { if(view.allowed())view.notify(error.message,true); }
    };
    host.onkeydown=event=>{
      const tab=event.target.closest('[data-fleet-action="tab"]');
      if(!tab||!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
      const sequence=[...host.querySelectorAll('[data-fleet-action="tab"]')], index=sequence.indexOf(tab);
      const next={Home:0,End:sequence.length-1,ArrowLeft:(index+sequence.length-1)%sequence.length,
        ArrowRight:(index+1)%sequence.length}[event.key];
      event.preventDefault();
      if(next!==index)sequence[next].click();
    };
    host.onchange=event=>{
      const form=event.target.closest('[data-fleet-filter]');
      if (!form) return;
      if (event.target.name==='period') hide(form.querySelector('[data-fleet-dates]'),event.target.value!=='custom');
      if (event.target.name==='category') {
        const types=meta.categories[event.target.value] || Object.values(meta.categories).flat();
        form.elements.expense_type.replaceChildren(...typeOptions(types,'Todos os tipos').map(([value,label])=>new Option(label,value)));
      }
      if(['category','expense_type'].includes(event.target.name))
        hide(form.querySelector('[data-fleet-type-filter]'),form.elements.expense_type.value!==customType);
    };
    host.onsubmit=event=>{
      const form=event.target.closest('[data-fleet-filter]');
      if (!form) return;
      event.preventDefault();
      if(!view.allowed())return;
      const values=Object.fromEntries(new FormData(form));
      if(values.period==='custom'&&!validDateRange(values.start_date,values.end_date)){
        form.querySelector('[data-fleet-filter-message]').textContent='Selecione um período de até 366 dias, com início anterior ou igual ao fim.';
        return;
      }
      Object.assign(filters,values,{offset:0});
      rememberPeriod(view.preferenceKey,filters);
      void render();
    };
    await render();
  }

  function vehiclePayload(values, active) {
    return {name:values.name,make:values.make,model:values.model,plate:values.plate,kind:values.kind,active,
      model_year:values.model_year?Number(values.model_year):null,color:values.color||null,
      odometer_km:values.odometer_km===''?null:Number(values.odometer_km),acquired_on:values.acquired_on||null,
      courier_id:values.courier_id||null,notes:values.notes||null};
  }

  async function vehicleEditor(view, vehicle, canPresent=()=>true) {
    const {ui}=view, v=vehicle||{};
    if (!view.canWrite()) return;
    const couriers=await view.call('/courier-options?'+ui.query({selected:v.courier_id}));
    if (!view.allowed()||!canPresent()) return;
    const content='<div class="os-form of-vehicle-editor">'+ui.field('Identificação','name','text',v.name||'','required maxlength="100" placeholder="Ex.: Moto Start 01"')+
      '<div class="os-form-grid of-vehicle-main">'+
      ui.field('Marca','make','text',v.make||'','required maxlength="80"')+
      ui.field('Modelo','model','text',v.model||'','required maxlength="100"')+
      ui.field('Placa','plate','text',v.plate||'','required maxlength="12" autocapitalize="characters" placeholder="ABC1D23"')+
      ui.selectField('Tipo de veículo','kind',Object.entries(view.meta.vehicle_types),v.kind||'motorcycle','required')+
      '</div><details class="os-more-fields"><summary>'+ui.icon('settings')+
      '<span class="os-disclosure-label">Mais dados do veículo</span></summary><div class="os-disclosure-body os-form-grid">'+
      ui.selectField('Situação','active',[['yes','Ativo'],['no','Inativo']],v.active===false?'no':'yes',
        view.canManagePolicy()?'':'disabled')+
      ui.field('Ano','model_year','number',v.model_year??'','min="1900" max="2100"')+
      ui.field('Cor','color','text',v.color||'','maxlength="60"')+
      ui.field('Quilometragem atual','odometer_km','number',v.odometer_km??'','min="0" max="9999999"')+
      ui.field('Data de aquisição','acquired_on','date',v.acquired_on||'')+
      ui.selectField('Entregador responsável','courier_id',emptyOption('Sem vínculo').concat(items(couriers).map(c=>[c.id,c.name])),v.courier_id||'')+
      ui.textField('Observações','notes',v.notes||'','maxlength="2000"')+
      '<label class="os-field os-wide"><span>Foto do veículo</span><input type="file" data-fleet-vehicle-photo accept="image/jpeg,image/png"></label></div></details></div>';
    let editor, saved=null, savedSignature;
    view.openEditor(vehicle?'Editar veículo':'Novo veículo',content,async(form,values,requestKey)=>{
      const payload=vehiclePayload(values,values.active==null?v.active!==false:values.active==='yes');
      const signature=JSON.stringify(payload), previous=saved?.id?saved:vehicle;
      if (!saved || signature!==savedSignature) {
        saved=await view.call('/vehicles'+(previous?'/'+pathId(previous.id):''),previous?'PUT':'POST',{
          ...payload,...(previous?{expected_version:previous.version}:{idempotency_key:requestKey(payload)}),
        });
        savedSignature=signature;
      }
      const file=editor?.querySelector('[data-fleet-vehicle-photo]')?.files[0];
      if (file&&view.allowed()) {
        try { await upload(view,'vehicles',saved.id,file,'vehicle_photo'); }
        catch(error){throw Error('Veículo salvo. A foto não foi enviada. '+error.message);}
      }
      return saved;
    },'Veículo salvo.',{bind:dialog=>{editor=dialog;}});
  }

  async function confirmVehicleState(view, vehicle) {
    const {ui}=view;
    const label=vehicle.active?'Desativar veículo':'Reativar veículo';
    const message=vehicle.active?'As despesas e os documentos anteriores ficam disponíveis no histórico.':
      'O veículo volta a aparecer na seleção de novos lançamentos.';
    const {name,make,model,plate,kind,model_year,color,odometer_km,acquired_on,courier_id,notes} = vehicle;
    view.openEditor(label,'<p>'+ui.esc(message)+'</p>',() => view.call('/vehicles/'+pathId(vehicle.id),'PUT',{
      name,make,model,plate,kind,model_year,color,odometer_km,acquired_on,courier_id,notes,
      expected_version:vehicle.version,active:!vehicle.active,
    }),vehicle.active?'Veículo desativado.':'Veículo reativado.',{label});
  }

  function documentControls(ui, types, subject) {
    return '<div class="os-form-grid">'+(subject==='vehicles'?'':ui.selectField('Tipo de documento','fleet_doc_kind',
      Object.entries(types),'receipt'))+
      '<label class="os-field"><span>'+(subject==='vehicles'?'Foto do veículo':'Arquivos')+
      '</span><input data-fleet-upload type="file" '+(subject==='vehicles'?'accept="image/png,image/jpeg"':
        'accept="application/pdf,image/png,image/jpeg" multiple')+'></label></div>';
  }

  function encodeFile(file) {
    if (!file.size || file.size>maxFileBytes) return Promise.reject(Error('Selecione um arquivo de até 8 MB.'));
    if (!['application/pdf','image/png','image/jpeg'].includes(file.type)) return Promise.reject(Error('Use PDF, JPG ou PNG.'));
    return new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onerror=()=>reject(Error('Não foi possível ler o arquivo.'));
      reader.onload=()=>resolve(String(reader.result).split(',',2)[1]);
      reader.readAsDataURL(file);
    });
  }

  async function upload(view,subject,id,file,kind) {
    const data_base64=await encodeFile(file);
    if(!view.allowed())return;
    return view.call('/documents/'+subject+'/'+pathId(id),'POST',{kind,filename:file.name,media_type:file.type,data_base64});
  }

  async function fetchFile(view,path,filename,preview=null) {
    const response=await fetch(view.href(path),{credentials:'same-origin',cache:'no-store',redirect:'error'});
    if (!response.ok) throw Error('Arquivo indisponível ou acesso expirado.');
    const blob=await response.blob();
    if(!view.allowed()||preview&&!preview.isConnected)return;
    const url=URL.createObjectURL(blob);
    if(preview&&['image/png','image/jpeg'].includes(blob.type)){
      const img=document.createElement('img');img.src=url;img.alt=filename;img.className='os-delivery-preset-image';
      preview.replaceChildren(img);preview.hidden=false;
    } else {
      const link=document.createElement('a');link.href=url;link.download=filename;
      document.body.append(link);link.click();link.remove();
    }
    setTimeout(()=>URL.revokeObjectURL(url),60000);
  }

  async function openDocuments(view, subject, id, onCount, canPresent=()=>true) {
    const {ui}=view;
    if(!validId(id))return;
    const folder='/documents/'+subject+'/'+pathId(id);
    const [records,meta]=await Promise.all([view.call(folder),view.meta?Promise.resolve(view.meta):view.call('/options')]);
    if(!view.allowed())return;
    const files=items(records);
    onCount?.(files.length);
    if(!canPresent())return;
    const list=files.length ? table(ui,['Documento','Tipo','Ações'],files.map(file=>[
      '<strong>'+ui.esc(file.filename)+'</strong><small>'+asCount(Math.ceil(file.byte_count/1024))+' KB</small>',
      ui.esc(meta.document_types[file.kind]||'Foto do veículo'),
      '<div class="os-actions">'+(file.media_type.startsWith('image/')?action(ui,'Visualizar','view',file.id,'fileCheck'):'')+
        action(ui,'Baixar','download',file.id,'download')+
        (view.canManagePolicy()?action(ui,'Remover','remove',file.id,'trash'):'')+'</div>',
    ])) : ui.empty('fileCheck','Nenhum documento anexado',subject==='vehicles'?'Adicione uma foto do veículo.':'Anexe um orçamento ou comprovante.');
    const content=list+'<div data-fleet-preview hidden></div><p class="os-form-message" data-fleet-doc-status role="status"></p>'+
      (view.canWrite()?'<div class="os-section-gap">'+documentControls(ui,meta.document_types,subject)+
        action(ui,'Enviar arquivos','upload','','plus','')+'</div>':'');
    if (!view.openDetails(subject==='vehicles'?'Foto do veículo':'Anexos da despesa',content))return;
    const dialog=view.dialog();
    let working=false;
    dialog.querySelectorAll('[data-fleet-action]').forEach(button=>button.addEventListener('click',async()=>{
      if(working||!view.allowed())return;
      const status=dialog.querySelector('[data-fleet-doc-status]');
      const file=files.find(x=>x.id===button.dataset.fleetId),verb=button.dataset.fleetAction;
      if(verb!=='upload'&&!file)return;
      working=true;button.disabled=true;
      try {
        if(verb==='upload'){
          const uploadInput=dialog.querySelector('[data-fleet-upload]');
          if(!uploadInput.files.length)throw Error('Selecione pelo menos um arquivo.');
          const selected=[...uploadInput.files];
          if(selected.length>8)throw Error('Selecione até oito arquivos.');
          const kind=subject==='vehicles'?'vehicle_photo':dialog.querySelector('[name="fleet_doc_kind"]').value;
          for(const [i,item] of selected.entries()){
            status.textContent='Enviando arquivo '+String(i+1)+' de '+String(selected.length)+'…';
            await upload(view,subject,id,item,kind);
          }
          if(view.allowed()){
            if(status.isConnected)view.notify('Arquivos salvos.');
            await openDocuments(view,subject,id,onCount,()=>status.isConnected);
          }
        } else if(verb==='remove'&&view.canManagePolicy()){
          if(!button.dataset.fleetConfirmed){
            button.dataset.fleetConfirmed='1';button.textContent='Confirmar remoção';status.textContent='Confirme a remoção de '+file.filename+'.';
            return;
          }
          await view.call(folder+'/'+pathId(file.id),'DELETE');
          if(view.allowed()){
            if(status.isConnected)view.notify('Documento removido.');
            await openDocuments(view,subject,id,onCount,()=>status.isConnected);
          }
        } else await fetchFile(view,folder+'/'+pathId(file.id),file.filename,verb==='view'?dialog.querySelector('[data-fleet-preview]'):null);
      } catch(error){if(status.isConnected)status.textContent=error.message;}
      finally{working=false;button.disabled=false;}
    }));
  }

  async function financeContext(view, record, selected='', maintenance=false) {
    const initial=selected||record?.fleet_vehicle_id||'';
    const [meta, options]=await Promise.all([view.call('/options'),view.call('/vehicle-options?'+view.ui.query({selected:initial}))]);
    return {view,meta,vehicles:items(options),record,initial,maintenance};
  }

  function promptForVehicle(view, meta) {
    const {ui}=view;
    const content=ui.empty('deliveryTruck','Cadastre um veículo ativo',
      'Vincule o lançamento a um veículo para acompanhar seus gastos e manutenções.')+
      '<div class="os-form-actions">'+action(ui,'Novo veículo','new-vehicle','','plus','')+'</div>';
    if(!view.openDetails('Veículo necessário',content))return;
    const button=view.dialog().querySelector('[data-fleet-action="new-vehicle"]');
    button.addEventListener('click',async()=>{
      button.disabled=true;
      try{await vehicleEditor({...view,meta},null,()=>button.isConnected);}
      catch(error){if(view.allowed())view.notify(error.message,true);}
      finally{button.disabled=false;}
    });
  }

  function typeOptions(types, label) {
    return emptyOption(label).concat(types.map(value=>[value,value]),[[customType,'Outros']]);
  }

  function financeFields(config, essentials=null) {
    const {view,meta,record,initial,maintenance,vehicles}=config,{ui}=view;
    const categories=Object.keys(meta.categories),category=record?.fleet_vehicle_id?record.category:
      maintenance?'Manutenção':categories[0];
    const old=situation(record||{status:'paid'});
    const isQuote=record?.fleet_phase==='quote';
    const fixedMaintenance=config.maintenance&&!record;
    const options=isQuote
      ? (view.canManagePolicy()&&record.status!=='cancelled' ? [['quote',situationLabels.quote],['approved',situationLabels.approved],['paid',situationLabels.paid]] : [[old,situationLabels[old]]])
      : situations.filter(([value])=>value!=='approved'&&value!=='cancelled'&&(!record?.fleet_vehicle_id||value!=='quote'));
    if(!options.some(([value])=>value===old))options.push([old,situationLabels[old]]);
    const type=record?.fleet_expense_type||'',isCustom=type&&!meta.categories[category].includes(type);
    const picker='<div data-fleet-picker class="os-form">'+
      (vehicles.length>12?ui.field('Buscar veículo','fleet_vehicle_search','search','','maxlength="120" placeholder="Nome ou placa"'):'')+
      ui.selectField('Veículo','fleet_vehicle_id',emptyOption(config.required?'Selecione o veículo':'Sem vínculo com a frota').concat(vehicles.map(v=>[v.id,labelVehicle(v)])),initial,config.required?'required':'')+
      (config.required&&!vehicles.length?'<p class="os-help">Cadastre um veículo ativo na aba Veículos para registrar o lançamento.</p>':'')+'</div>';
    const categoryField=fixedMaintenance?'<input type="hidden" name="fleet_category" value="Manutenção">':
      ui.selectField(essentials?'Categoria':'Categoria da frota','fleet_category',categories.map(x=>[x,x]),category,'required');
    const serviceType=ui.selectField(fixedMaintenance?'Serviço realizado':'Tipo de despesa','fleet_expense_type',
      typeOptions(meta.categories[category],fixedMaintenance?'Selecione o serviço':'Selecione o tipo'),isCustom?customType:type,'required');
    const custom='<div data-fleet-custom>'+ui.field('Qual foi o serviço ou despesa?','fleet_custom_type','text',
      isCustom?type:'','required maxlength="40" placeholder="Ex.: Ajuste do cavalete"')+'</div>';
    const situationField=ui.selectField('Situação financeira','fleet_situation',options,old);
    const supplemental=ui.field(fixedMaintenance?'Oficina ou fornecedor':'Fornecedor','fleet_supplier','text',record?.fleet_supplier||'','maxlength="160"')+
      ui.field('Quilometragem','fleet_odometer_km','number',record?.fleet_odometer_km??'','min="0" max="9999999"')+
      '<div class="os-form-grid os-wide" data-fleet-fuel>'+
      ui.field('Litros (opcional)','fleet_liters','text',scaledLabel(record?.fleet_fuel_ml),'inputmode="decimal" maxlength="14"')+
      ui.field('Valor por litro (R$, opcional)','fleet_unit_price','text',scaledLabel(record?.fleet_unit_price_mills),'inputmode="decimal" maxlength="14"')+
      '</div>';
    const attachments='<details class="os-more-fields"><summary>'+ui.icon('fileCheck')+'<span class="os-disclosure-label">Anexar documentos</span></summary>'+
      '<div class="os-disclosure-body">'+documentControls(ui,meta.document_types,'entries')+'</div></details></fieldset>';
    if(!essentials)return picker+'<fieldset class="os-form of-expense-fields" data-fleet-linked hidden disabled>'+
      '<div class="os-form-grid">'+categoryField+serviceType+situationField+'</div>'+custom+
      '<div class="os-form-grid">'+supplemental+'</div>'+attachments;
    return '<div class="os-form of-expense-editor"><input type="hidden" name="kind" value="expense">'+picker+
      '<fieldset class="os-form of-expense-fields" data-fleet-linked>'+
      (fixedMaintenance?categoryField+serviceType:'<div class="os-form-grid">'+categoryField+serviceType+'</div>')+custom+
      '<div class="os-form-grid of-expense-amount">'+essentials.amount+essentials.day+'</div>'+
      '<div class="os-form-grid of-expense-payment">'+situationField+essentials.payment+'</div>'+
      '<details class="os-more-fields"><summary>'+ui.icon('settings')+'<span class="os-disclosure-label">Detalhes opcionais</span></summary>'+
      '<div class="os-disclosure-body os-form-grid">'+essentials.description+supplemental+essentials.notes+'</div></details>'+
      attachments+'</div>';
  }

  function scaledLabel(value) {
    return value==null?'':(value/1000).toLocaleString('pt-BR',{maximumFractionDigits:3,useGrouping:false});
  }

  function scaledValue(value,max) {
    if(!value?.trim())return null;
    return Math.round(window.OrionFields.parseDecimal(value,{required:true,min:0.001,max,scale:3})*1000);
  }

  function bindFinance(form,config) {
    const {view,meta,record}=config, fields=form.elements;
    const linked=form.querySelector('[data-fleet-linked]'),picker=form.querySelector('[data-fleet-picker]');
    const category=fields.category?.closest('[data-field-wrapper]'),status=fields.status?.closest('[data-field-wrapper]');
    const fuel=linked.querySelector('[data-fleet-fuel]'),custom=linked.querySelector('[data-fleet-custom]');
    function sync() {
      const isExpense=fields.kind.value==='expense';
      const active=isExpense&&!!fields.fleet_vehicle_id.value;
      hide(picker,!isExpense);
      fields.fleet_vehicle_id.disabled=!isExpense;
      if(fields.fleet_vehicle_search)fields.fleet_vehicle_search.disabled=!isExpense;
      hide(linked,!config.required&&!active);linked.disabled=!config.required&&!active;
      if(category){hide(category,active);fields.category.disabled=active;}
      if(status){hide(status,active);fields.status.disabled=active;}
      hide(custom,fields.fleet_expense_type.value!==customType);
      fields.fleet_custom_type.disabled=custom.hidden;
      hide(fuel,fields.fleet_category.value!=='Abastecimento');
      fields.fleet_liters.disabled=fuel.hidden;
      fields.fleet_unit_price.disabled=fuel.hidden;
    }
    const outer=form.querySelector('fieldset');
    // The original disabled fieldset remains authoritative for read-only dialogs.
    if(outer.disabled){outer.disabled=false;sync();outer.disabled=true;}
    else sync();
    form.addEventListener('change',event=>{
      if(event.target===fields.fleet_category){
        fields.fleet_expense_type.replaceChildren(...typeOptions(meta.categories[fields.fleet_category.value],'Selecione o tipo')
          .map(([value,label])=>new Option(label,value)));
      }
      if([fields.kind,fields.fleet_vehicle_id,fields.fleet_category,fields.fleet_expense_type].includes(event.target))sync();
    });
    let currentSearch=0, timer;
    fields.fleet_vehicle_search?.addEventListener('input',()=>{
      const revision=++currentSearch;
      clearTimeout(timer);
      timer=setTimeout(async()=>{
        const chosen=fields.fleet_vehicle_id.value||record?.fleet_vehicle_id||'';
        try{
          const result=await view.call('/vehicle-options?'+view.ui.query({search:fields.fleet_vehicle_search.value,selected:chosen}));
          if(revision!==currentSearch||!form.isConnected||!view.allowed())return;
          fields.fleet_vehicle_id.replaceChildren(new Option(config.required?'Selecione o veículo':'Sem vínculo com a frota',''),
            ...items(result).map(v=>new Option(labelVehicle(v),v.id,false,v.id===chosen)));
          sync();
        }catch(error){if(form.isConnected)view.notify(error.message,true);}
      },250);
    });
  }

  function ledgerFields(values,record) {
    const selected=values.kind==='expense'&&values.fleet_vehicle_id;
    if(!selected){
      if(record?.fleet_vehicle_id)throw Error('Selecione um veículo para manter o histórico desta despesa.');
      return {};
    }
    const desired=values.fleet_situation;
    const fleet_phase=desired==='quote'?'quote':desired==='approved'||record?.fleet_phase==='approved'||
      (record?.fleet_phase==='quote'&&desired==='paid')?'approved':record?.fleet_phase||'expense';
    const fuel=values.fleet_category==='Abastecimento';
    const type=values.fleet_expense_type===customType?values.fleet_custom_type?.trim():values.fleet_expense_type;
    if(!type)throw Error('Informe qual foi o serviço ou a despesa.');
    return {fleet_vehicle_id:selected,fleet_phase,category:values.fleet_category,
      status:['approved','quote'].includes(desired)?'pending':desired,fleet_expense_type:type,
      fleet_supplier:values.fleet_supplier?.trim()||null,fleet_odometer_km:values.fleet_odometer_km?Number(values.fleet_odometer_km):null,
      fleet_fuel_ml:fuel?scaledValue(values.fleet_liters,10000):null,
      fleet_unit_price_mills:fuel?scaledValue(values.fleet_unit_price,1000):null};
  }

  async function attachSelected(view, form, entry, kind) {
    const files=[...(form.querySelector('[data-fleet-linked] [data-fleet-upload]')?.files||[])];
    if(!files.length)return;
    if(files.length>8)throw Error('A despesa foi salva. Selecione até oito arquivos.');
    for (const [i,file] of files.entries()) {
      const message=form.querySelector('.os-form-message');
      if(message)message.textContent='Enviando arquivo '+String(i+1)+' de '+String(files.length)+'…';
      try{await upload(view,'entries',entry.id,file,kind||'receipt');}
      catch(error){throw Error('A despesa foi salva. Revise os anexos: '+error.message);}
    }
  }

  window.OrionFleetExpenses=Object.freeze({mount,openDocuments,financeContext,promptForVehicle,financeFields,bindFinance,ledgerFields,attachSelected,situationLabels,situation});
})();
