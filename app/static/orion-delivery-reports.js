/* Tabbed Delivery reports with the same criteria for the panel and CSV. */
(function () {
  'use strict';

  const modes=[['all','Todos'],['counter','Balcão'],['pickup','Retirada'],['delivery','Entrega']];
  const tabs={
    sales:{label:'Vendas'},
    products:{label:'Produtos', heading:'Vendas por produto', description:'Itens de pedidos concluídos criados no período', mode:true, dated:true, search:'Nome, variação ou SKU'},
    customers:{label:'Clientes', heading:'Vendas por cliente', description:'Pedidos concluídos criados no período', mode:true, dated:true, search:'Nome do cliente'},
    payments:{label:'Recebimentos', heading:'Recebimentos por forma de pagamento', description:'Entradas confirmadas e estornos no período. Não confunde preferências com recebimentos.', dated:true, search:'Cliente ou código do pedido', statusLabel:'Forma de pagamento',
      statuses:[['cash','Dinheiro'],['pix','Pix'],['debit_card','Débito'],['credit_card','Crédito'],['other','Outros / estorno misto']]},
    reorder:{label:'Recompra', heading:'Oportunidades de recompra', description:'Estimativas pelo intervalo entre pelo menos três dias distintos de compras do produto, nos últimos 365 dias. Não são notificações automáticas.', search:'Cliente ou produto', statusLabel:'Oportunidade',
      statuses:[['due','Na janela de recompra'],['soon','Nos próximos 2 dias'],['later','Mais adiante']]},
    inventory:{label:'Estoque', heading:'Posição de estoque', description:'Saldos registrados no momento da consulta', search:'Produto, variação, categoria ou SKU',
      statuses:[['low','Estoque baixo'],['stale','Contagem vencida'],['unknown','Sem contagem'],['inactive','Inativos']]},
    movements:{label:'Movimentações', heading:'Movimentações de estoque', description:'Registros de entrada, saída, reserva e baixa no período', dated:true, search:'Produto, variação ou SKU',
      statuses:[['initial','Saldo inicial'],['purchase','Entrada'],['count','Contagem'],['out','Saída'],['reserved','Reserva'],
        ['released','Liberação'],['sold','Venda'],['sale_returned','Devolução de pedido']]},
    credit:{label:'A receber', heading:'Vendas a prazo por vencimento', description:'Saldo atual dos pedidos com vencimento no período', dated:true, search:'Cliente ou código do pedido',
      statuses:[['pending','A receber'],['overdue','Em atraso'],['paid','Recebidos'],['refunded','Estornados'],['cancelled','Cancelados']]},
    containers:{label:'Vasilhames', heading:'Saldos de vasilhames', description:'Vazios no estoque e unidades com clientes no momento da consulta',
      search:'Nome do vasilhame', statusLabel:'Tipo', statuses:[['cylinder','Botijão'],['jug','Garrafão']]},
    activity:{label:'Atividades', heading:'Rastro de atividades', dated:true, search:'Produto, vasilhame ou código do pedido',
      statusLabel:'Área', statuses:[['orders','Pedidos'],['catalog','Catálogo'],['stock','Estoque'],['packaging','Vasilhames']]},
  };
  const names=Object.keys(tabs);
  const numbers=new Intl.NumberFormat('pt-BR');

  // Reports reuse the Delivery dashboard's compact metric cards, segmented
  // periods and panel surfaces, and the Orders screen's advanced filter form.
  const ranges=[['today','Hoje'],['week','7 dias'],['30','30 dias'],['month','Mês']];
  function makePresentation(ui){
    const {esc,icon,field,fmtDate,dateKey,empty,button}=ui;
    const shift=(day,count)=>{const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+count);return d.toISOString().slice(0,10);};
    const dates=key=>{const end=dateKey();return {start:key==='month'?end.slice(0,8)+'01':shift(end,key==='today'?0:key==='week'?-6:-29),end};};
    function activeRange(values){
      if(!values.start&&!values.end)return 'month';
      const chosen=values.periodChoice;
      if(chosen?.start===values.start&&chosen?.end===values.end)return chosen.key;
      return ranges.find(([key])=>{const d=dates(key);return d.start===values.start&&d.end===values.end;})?.[0]||'custom';
    }
    function filterForm({id='',label,values,dated,search='',fields}){
      const selected=activeRange(values);
      const period=dated?'<div class="od-report-period"><p class="odd-period-date" data-report-period>'+icon('calendar')+'<span></span></p><div class="odd-period-quick" role="group" aria-label="Período do relatório">'+ranges.map(([key,text])=>'<button type="button" data-report-range="'+key+'" aria-pressed="'+(selected===key)+'">'+text+'</button>').join('')+'</div></div>':'';
      return '<form '+(id?'id="'+esc(id)+'" ':'')+'class="os-filter-row od-compact-filters od-report-filters" aria-label="'+esc(label)+'">'+period+
        (search?field('Buscar','search','search',values.search||'','maxlength="120" placeholder="'+esc(search)+'"'):'')+
        '<details class="od-advanced"'+(values.advancedOpen?' open':'')+'><summary>'+icon('settings')+'<span>Filtros<span data-report-filter-count></span></span>'+icon('chevron')+'</summary>'+
        '<div class="od-advanced-grid">'+(dated?'<div class="od-report-date-pair">'+field('De','start','date',values.start||'','min="1900-01-01" max="2100-12-31"')+field('Até','end','date',values.end||'','min="1900-01-01" max="2100-12-31"')+'</div>':'')+fields+'</div>'+
        '<div class="od-filter-footer"><button type="button" class="os-button os-ghost" data-report-clear>Limpar filtros</button><button type="submit" class="os-button">Aplicar filtros</button></div></details>'+
        '<p class="os-help" data-report-form-error role="alert" hidden></p></form>';
    }
    function syncFilter(form,values,dated){
      const caption=form.querySelector('[data-report-period] span');
      if(caption)caption.textContent=values.start&&values.end?(values.start===values.end?fmtDate(values.start):fmtDate(values.start)+' – '+fmtDate(values.end)):'Este mês';
      for(const b of form.querySelectorAll('[data-report-range]'))b.setAttribute('aria-pressed',String(b.dataset.reportRange===activeRange(values)));
      let count=0;
      for(const key of ['mode','state','receipt','channel','status'])if(values[key]&&values[key]!=='all'&&form.elements.namedItem(key))count++;
      if(dated&&activeRange(values)==='custom')count++;
      const total=form.querySelector('[data-report-filter-count]');if(total)total.textContent=count?' · '+count:'';
    }
    function bindFilters(form,values,{dated,defaults,valid,read}){
      const advanced=form.querySelector('.od-advanced'),error=form.querySelector('[data-report-form-error]'),input=form.elements.namedItem('search');
      let timer;
      const resetTimer=()=>clearTimeout(timer);
      const errorText=text=>{error.textContent=text;error.hidden=!text;};
      function updateInputs(){for(const [key,value] of Object.entries(defaults)){const node=form.elements.namedItem(key);if(node)node.value=values[key]??value;}syncFilter(form,values,dated);}
      function apply(){
        resetTimer();if(!valid())return;
        const draft=Object.fromEntries(new FormData(form));
        if(dated&&draft.start&&draft.end){const n=(Date.parse(draft.end)-Date.parse(draft.start))/86400000;if(!Number.isFinite(n)||n<0||n>=366){errorText('Selecione um período válido de até 366 dias.');advanced.open=true;return;}}
        if(!form.reportValidity())return;
        errorText('');Object.assign(values,draft,{offset:0});
        if(dated)values.periodChoice={key:'custom',start:values.start,end:values.end};
        syncFilter(form,values,dated);void read();
      }
      advanced.addEventListener('toggle',()=>{values.advancedOpen=advanced.open;});
      form.addEventListener('submit',event=>{event.preventDefault();apply();});
      form.addEventListener('click',event=>{
        const range=event.target.closest('[data-report-range]'),clear=event.target.closest('[data-report-clear]');
        if(!valid()||(!range&&!clear))return;event.preventDefault();resetTimer();errorText('');
        if(clear){Object.assign(values,defaults,{offset:0,periodChoice:null,advancedOpen:false});advanced.open=false;}
        else if(dated&&ranges.some(([key])=>key===range.dataset.reportRange)){
          Object.assign(values,dates(range.dataset.reportRange),{offset:0});
          values.periodChoice={key:range.dataset.reportRange,start:values.start,end:values.end};
        }else return;
        updateInputs();void read();
      });
      if(input){
        const search=()=>{resetTimer();if(!valid()||input.value===(values.search||''))return;values.search=input.value;values.offset=0;void read();};
        input.addEventListener('input',()=>{resetTimer();timer=setTimeout(search,280);});
        input.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.isComposing){event.preventDefault();search();}});
      }
      syncFilter(form,values,dated);
      return {sync(period,sent){
        if(dated&&period){
          for(const [key,server] of [['start',period.start_date],['end',period.end_date]]){
            if(form.elements[key].value===sent[key])form.elements[key].value=server;
            values[key]=server;
          }
        }
        syncFilter(form,values,dated);
      }};
    }
    function metrics(items){
      if(!items.length)return '';
      return '<div class="os-delivery-dashboard-metrics" data-report-metrics style="--report-cols:'+Math.min(4,items.length)+'" aria-label="Indicadores do relatório">'+items.map(({label,value,symbol,tone='primary'})=>
        '<article class="os-card os-delivery-dashboard-metric" data-density="compact" data-tone="'+esc(tone)+'"><div class="os-delivery-dashboard-metric-label"><span class="os-square-icon">'+icon(symbol)+'</span><span>'+esc(label)+'</span></div><strong>'+esc(value)+'</strong></article>').join('')+'</div>';
    }
    function table(columns,items){
      return '<div class="os-table-scroll od-report-table-scroll" tabindex="0" role="region" aria-label="Tabela de dados"><table class="os-table od-report-table" role="table"><thead role="rowgroup"><tr role="row">'+columns.map(label=>'<th scope="col" role="columnheader">'+esc(label)+'</th>').join('')+'</tr></thead><tbody role="rowgroup">'+items.map(row=>'<tr role="row">'+row.map((value,i)=>'<td role="cell" data-label="'+esc(columns[i])+'">'+value+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
    }
    function result({heading,items,columns,rows,csv,offset,limit,hasMore,prev,next}){
      const navigation=offset||hasMore?'<div class="os-pagination"><span>Página '+(offset/limit+1)+'</span><div class="os-actions">'+button('Anterior',prev,'os-outline os-small','left',offset?'':'disabled')+button('Próxima',next,'os-outline os-small','chevron',hasMore?'':'disabled')+'</div></div>':'';
      return '<section class="os-card os-delivery-dashboard-panel" data-full-width data-report-results><header><div><h2>'+esc(heading)+'</h2><p>'+items.length+' nesta página</p></div><a class="os-button os-outline os-small" href="'+esc(csv)+'" download>'+icon('download')+'Exportar CSV</a></header>'+
        (items.length?table(columns,rows):empty('chart','Nenhum registro encontrado','Confira os filtros selecionados.'))+navigation+'</section>';
    }
    const failure=error=>'<div class="os-notice os-error" role="alert"><p>'+esc(error?.message||'Não foi possível consultar o relatório.')+'</p><button type="button" class="os-button os-outline os-small" data-report-retry>'+icon('refresh')+'Tentar novamente</button></div>';
    return {filterForm,bindFilters,metrics,result,failure};
  }

  async function mount({host,filters,call,allowed,ui,exportPath}) {
    if (!host || !allowed()) return;
    const {esc,fmtDate,dateKey,loading,money,query,selectField,timeLabel,title}=ui;
    const presentation=makePresentation(ui);
    filters.tab=Object.hasOwn(tabs,filters.tab)?filters.tab:'sales';
    filters.views??={};
    if (!filters.views.sales) {
      filters.views.sales=Object.fromEntries(['start','end','mode','state','receipt','channel','offset']
        .filter(key=>Object.hasOwn(filters,key)).map(key=>[key,filters[key]]));
    }
    host.innerHTML=title('Relatórios','Analise vendas, recebimentos e estoque com os mesmos dados da operação.')+
      '<div class="os-delivery-dashboard" data-report-workspace><div class="os-card od-report-picker os-field"><label for="osDeliveryReportSelect">Relatório</label><select id="osDeliveryReportSelect" aria-label="Selecionar relatório">'+names.map(name=>'<option value="'+name+'"'+(filters.tab===name?' selected':'')+'>'+esc(tabs[name].label)+'</option>').join('')+'</select></div>'+
      '<div class="os-pill-tabs od-tab-strip od-report-tabs" role="tablist" aria-label="Relatórios de Delivery">'+names.map(name=>{
      const selected=name===filters.tab;
      return '<button type="button" class="os-pill-tab" id="osDeliveryReportTab-'+name+'" role="tab" aria-controls="osDeliveryReportPanel" '+
        'aria-selected="'+selected+'" tabindex="'+(selected?'0':'-1')+'" data-delivery-report-tab="'+name+'">'+esc(tabs[name].label)+'</button>';
    }).join('')+'</div><section id="osDeliveryReportPanel" role="tabpanel" aria-labelledby="osDeliveryReportTab-'+filters.tab+'"></section></div>';
    const bar=host.querySelector('[role="tablist"]');
    const picker=host.querySelector('#osDeliveryReportSelect');
    const shell=host.querySelector('#osDeliveryReportPanel');
    window.OrionFields.refresh(host);
    let revision=0;
    const current=()=>allowed()&&host.isConnected;

    function cell(style,value) {
      if (value===null||value===undefined||value==='') return '—';
      if (style==='money') return money(value);
      if (style==='number') return numbers.format(value);
      if (style==='date') return fmtDate(value);
      if (style==='datetime') return fmtDate(dateKey(new Date(value)))+' '+timeLabel(value);
      return value;
    }

    function operational(name,work,valid) {
      const view=tabs[name],values=filters.views[name]??={};
      const defaults={search:'',...(view.dated?{start:'',end:''}:{}),...(view.mode?{mode:'all'}:{}),...(view.statuses?{status:'all'}:{})};
      for(const [key,value] of Object.entries(defaults))values[key]??=value;
      values.offset??=0;
      const options=(offset=false)=>{
        const selected=Object.fromEntries(Object.keys(defaults).map(key=>[key,values[key]]));
        if(offset)selected.offset=values.offset;
        return query(selected);
      };
      work.innerHTML='<div class="od-report-heading"><h2>'+esc(view.heading)+'</h2><p>'+esc(view.description||'')+'</p></div>'+
        presentation.filterForm({label:'Filtrar '+view.label.toLowerCase(),values,dated:view.dated,search:view.search,
          fields:(view.mode?selectField('Atendimento','mode',modes,values.mode):'')+
          (view.statuses?selectField(view.statusLabel||'Situação','status',[['all','Todos'],...view.statuses],values.status):'')})+
        '<div class="od-report-results" data-delivery-operational-result aria-live="polite"></div>';
      window.OrionFields.refresh(work);
      const form=work.querySelector('form'),panel=work.querySelector('[data-delivery-operational-result]');
      const controls=presentation.bindFilters(form,values,{dated:view.dated,defaults,valid,read});
      let request=0,result;
      async function read(){
        const attempt=++request,still=()=>valid()&&attempt===request,sent={start:values.start,end:values.end};
        result=null;panel.setAttribute('aria-busy','true');panel.innerHTML=loading('Carregando relatório…');
        try{
          const data=await call('/reports/operational/'+name+'?'+options(true));
          if(!still())return;
          result=data;controls.sync(data.period,sent);
          const csv=exportPath+'/operational/'+name+'/csv?'+options();
          const metrics=presentation.metrics(data.summary.map(({label,style,value,icon},i)=>({label,value:cell(style,value),symbol:icon,tone:style==='money'&&i===0?'revenue':/atraso|baixo|estornado|contagem/i.test(label)?'warning':style==='money'?'success':'primary'})));
          const rows=data.items.map(row=>data.columns.map(({key,style})=>{
            const value=esc(cell(style,row[key]));
            const photo=key==='product'&&window.OrionDeliveryEditor?.picture(row.image_url,esc);
            return photo?'<span class="os-delivery-shop-item-name">'+photo+value+'</span>':value;
          }));
          panel.innerHTML=metrics+presentation.result({heading:'Resultados',items:data.items,columns:data.columns.map(c=>c.label),rows,csv,offset:data.offset,limit:data.limit,hasMore:data.has_more,prev:'delivery-ops-prev',next:'delivery-ops-next'});
        }catch(error){if(still())panel.innerHTML=presentation.failure(error);}
        finally{if(still())panel.removeAttribute('aria-busy');}
      }
      panel.addEventListener('click',event=>{
        if(!valid())return;
        const target=event.target.closest('button');if(!target)return;
        if(target.hasAttribute('data-report-retry')){void read();return;}
        const action=target.dataset.osAction;
        if(!['delivery-ops-prev','delivery-ops-next'].includes(action)||!result||target.disabled)return;
        event.stopPropagation();values.offset=Math.max(0,result.offset+(action==='delivery-ops-next'?result.limit:-result.limit));void read();
      });
      return read();
    }

    function revealActiveTab(tab) {
      const bar=tab?.closest('.od-tab-strip');
      if(!bar||bar.scrollWidth<=bar.clientWidth)return;
      const viewport=bar.getBoundingClientRect(),item=tab.getBoundingClientRect();
      const left=viewport.left+bar.clientLeft,right=left+bar.clientWidth;
      if(item.left<left)bar.scrollLeft+=item.left-left;
      else if(item.right>right)bar.scrollLeft+=item.right-right;
    }

    async function show(name,focus=false) {
      if (!Object.hasOwn(tabs,name)||!current()) return;
      const token=++revision;
      filters.tab=name;picker.value=name;
      for (const tab of bar.querySelectorAll('[role="tab"]')) {
        const selected=tab.dataset.deliveryReportTab===name;
        tab.setAttribute('aria-selected',String(selected));
        tab.tabIndex=selected?0:-1;
        if(selected){
          if(focus)tab.focus({preventScroll:true});
          revealActiveTab(tab);
        }
      }
      shell.setAttribute('aria-labelledby','osDeliveryReportTab-'+name);
      const work=document.createElement('div');
      shell.replaceChildren(work);
      const valid=()=>current()&&revision===token&&work.isConnected;
      if (name==='sales') {
        await window.OrionDeliveryOrders.salesReport({
          host:work,filters:filters.views.sales,call,allowed:valid,ui,presentation,exportPath:exportPath+'/sales.csv',
        });
      } else {
        await operational(name,work,valid);
      }
    }
    picker.addEventListener('change',()=>{if(picker.value!==filters.tab)void show(picker.value);});
    bar.addEventListener('click',event=>{
      const button=event.target.closest('[data-delivery-report-tab]');
      if (button&&button.dataset.deliveryReportTab!==filters.tab) void show(button.dataset.deliveryReportTab,true);
    });
    bar.addEventListener('keydown',event=>{
      if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
      event.preventDefault();
      const from=names.indexOf(filters.tab);
      let next;
      if (event.key==='Home') next=0;
      else if (event.key==='End') next=names.length-1;
      else next=(from+(event.key==='ArrowRight'?1:-1)+names.length)%names.length;
      void show(names[next],true);
    });
    await show(filters.tab);
  }

  window.OrionDeliveryReports=Object.freeze({mount});
})();
