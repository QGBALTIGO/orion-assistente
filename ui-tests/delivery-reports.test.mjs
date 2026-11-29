import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {defaultResponse,flush,makeSuite,planState} from './harness.mjs';

const sources=await Promise.all(['orion-delivery-orders.js','orion-delivery-reports.js'].map(file=>
  readFile(new URL('../app/static/'+file,import.meta.url),'utf8')));
const permissions=planState('none',{delivery_catalog_preview:true});
const period={start_date:'2026-11-01',end_date:'2026-11-27',timezone:'America/Cuiaba'};

test('report tabs preserve criteria and export the filtered set without pagination',async t=>{
  const h=await makeSuite({
    initialRoute:'relatorio-delivery',
    permissions,
    configureWindow:window=>sources.forEach(source=>window.eval(source)),
    respond:path=>{
      if(path.includes('/delivery/reports/sales?')) {
        return {period,items:[],offset:0,limit:25,summary:{orders:0,cancelled:0,paid_cents:0,pending_cents:0}};
      }
      if(path.includes('/delivery/reports/operational/')) {
        const params=new URL(path,'https://orion.test').searchParams;
        const offset=Number(params.get('offset')||0);
        return {
          period:path.includes('/reorder?')?null:period,columns:[{key:'product',label:'Produto',style:'text'}],
          items:[{product:params.get('search')||'Água sintética'}],
          summary:[{label:'Variações vendidas',style:'number',value:1,icon:'box'}],
          limit:25,offset,has_more:offset===0,
        };
      }
      return defaultResponse(path);
    },
  });
  t.after(()=>h.close());
  await flush();
  assert.match(h.document.querySelector('#osDeliveryReportPanel').textContent,/Relatório de vendas/);
  h.click('[data-delivery-report-tab="products"]');
  await flush();
  assert.match(h.document.querySelector('#osDeliveryReportPanel').textContent,/Água sintética/);
  h.fill('#osDeliveryReportPanel [name="search"]','<Caixa de teste>');
  h.fill('#osDeliveryReportPanel [name="mode"]','pickup');
  h.submit('#osDeliveryReportPanel form');
  await flush();
  assert.equal(h.document.querySelector('#osDeliveryReportPanel tbody td').textContent,'<Caixa de teste>');
  assert.equal(h.document.querySelector('#osDeliveryReportPanel tbody td').children.length,0);
  const link=h.document.querySelector('#osDeliveryReportPanel a[download]');
  assert.match(link.pathname,/\/reports\/operational\/products\/csv$/);
  const criteria=new URL(link.href).searchParams;
  assert.equal(criteria.get('search'),'<Caixa de teste>');
  assert.equal(criteria.get('mode'),'pickup');
  assert.equal(criteria.get('start'),period.start_date);
  assert.equal(criteria.has('offset'),false);

  h.click('#osDeliveryReportPanel [data-os-action="delivery-ops-next"]');
  await flush();
  const last=h.calls.filter(call=>call.path.includes('/reports/operational/products?')).at(-1);
  assert.equal(new URL(last.path,'https://orion.test').searchParams.get('offset'),'25');
  h.document.querySelector('[data-delivery-report-tab="products"]')
    .dispatchEvent(new h.window.KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
  await flush();
  assert.equal(h.document.querySelector('[role="tab"][aria-selected="true"]').textContent,'Clientes');
  h.click('[data-delivery-report-tab="products"]');
  await flush();
  assert.equal(h.document.querySelector('#osDeliveryReportPanel [name="search"]').value,'<Caixa de teste>');
  h.click('[data-delivery-report-tab="activity"]');
  await flush();
  assert.match(h.document.querySelector('#osDeliveryReportPanel .od-report-heading h2').textContent,/Rastro de atividades/);
  h.fill('#osDeliveryReportPanel [name="status"]','orders');
  h.submit('#osDeliveryReportPanel form');
  await flush();
  const activity=h.document.querySelector('#osDeliveryReportPanel a[download]');
  assert.equal(new URL(activity.href).searchParams.get('status'),'orders');
  h.click('[data-delivery-report-tab="payments"]');await flush();
  assert.match(h.document.querySelector('#osDeliveryReportPanel .od-report-heading h2').textContent,/Recebimentos/);
  h.fill('#osDeliveryReportPanel [name=status]','cash');h.submit('#osDeliveryReportPanel form');await flush();
  assert.equal(new URL(h.document.querySelector('#osDeliveryReportPanel a[download]').href).searchParams.get('status'),'cash');
  h.click('[data-delivery-report-tab="reorder"]');await flush();
  assert.match(h.document.querySelector('#osDeliveryReportPanel .od-report-heading h2').textContent,/recompra/);
  assert.deepEqual(h.errors,[]);
});

test('all ten reports use shared compact KPIs, filters, responsive navigation and consistent CSV criteria',async t=>{
 const salesRow={id:'a0000000-0000-4000-8000-000000000001',created_at:'2026-11-29T14:00:00Z',customer_name:'<Cliente>',mode:'delivery',sales_channel:'whatsapp',status:'fulfilled',receipt_status:'paid',total_cents:1750};
 const today='2026-11-29';
 const h=await makeSuite({initialRoute:'relatorio-delivery',permissions,configureWindow:w=>sources.forEach(source=>w.eval(source)),respond:path=>{
   if(!path.includes('/delivery/reports/'))return defaultResponse(path);
   const url=new URL(path,'https://orion.test'),q=url.searchParams;
   const range={start_date:q.get('start')||today.slice(0,8)+'01',end_date:q.get('end')||today,timezone:'America/Campo_Grande'};
   if(path.includes('/reports/sales?'))return {period:range,items:[salesRow],offset:Number(q.get('offset')||0),limit:25,has_more:true,summary:{orders:1,cancelled:0,paid_cents:1750,pending_cents:0}};
   return {period:/\/(inventory|reorder|containers)\?/.test(path)?null:range,columns:[{key:'product',label:'Produto',style:'text'},{key:'amount',label:'Valor',style:'money'}],items:[{product:'<Água>',amount:1750}],summary:[{label:'Total',style:'money',value:1750,icon:'wallet'}],offset:Number(q.get('offset')||0),limit:25,has_more:true};
 }});t.after(()=>h.close());await flush();
 const doc=h.document,report=()=>doc.querySelector('#osDeliveryReportPanel'),select=doc.querySelector('#osDeliveryReportSelect');
 const reads=()=>h.calls.filter(c=>c.path.includes('/delivery/reports/'));
 const last=()=>new URL(reads().at(-1).path,'https://orion.test');
 const choose=async name=>{select.value=name;select.dispatchEvent(new h.window.Event('change',{bubbles:true}));await flush();};
 assert.equal(select.options.length,10);
 assert.equal(report().querySelector('.od-advanced').open,false);
 assert.equal(report().querySelectorAll('[data-report-range]').length,4);
 h.click('[data-report-range=week]');await flush();
 let q=last().searchParams;assert.equal((Date.parse(q.get('end'))-Date.parse(q.get('start')))/86400000+1,7);
 assert.equal(report().querySelector('[data-report-range=week]').getAttribute('aria-pressed'),'true');
 const form=report().querySelector('form');
 form.querySelector('.od-advanced').open=true;
 h.fill('[name=mode]','delivery');h.fill('[name=channel]','whatsapp');
 h.submit('#osDeliverySalesFilters');await flush();
 q=last().searchParams;assert.equal(q.get('channel'),'whatsapp');assert.equal(q.get('mode'),'delivery');assert.equal(q.has('advancedOpen'),false);
 const exportQ=new URL(report().querySelector('a[download]').href).searchParams;
 for(const key of ['start','end','channel','mode','state','receipt'])assert.equal(exportQ.get(key),q.get(key));
 assert.equal(exportQ.has('offset'),false);
 h.click('[data-os-action=delivery-report-next]');await flush();assert.equal(last().searchParams.get('offset'),'25');
 await choose('products');assert.equal(report().querySelector('.od-advanced').open,false);
 const input=report().querySelector('[name=search]');
 input.value='Água';input.dispatchEvent(new h.window.Event('input',{bubbles:true}));
 await new Promise(r=>setTimeout(r,320));await flush();assert.equal(last().searchParams.get('search'),'Água');
 assert.equal(new URL(report().querySelector('a[download]').href).searchParams.get('search'),'Água');
 for(const name of ['sales','products','customers','payments','reorder','inventory','movements','credit','containers','activity']){
   await choose(name);
   assert.equal(doc.querySelector('[role=tab][aria-selected=true]').dataset.deliveryReportTab,name);
   assert.ok(report().querySelector('[data-report-metrics]>.os-delivery-dashboard-metric[data-density=compact]'));
   assert.equal(report().querySelectorAll('[data-report-metrics] p,[data-report-metrics] small').length,0);
   assert.ok(report().querySelector('[data-report-results].os-delivery-dashboard-panel a[download]'));
   assert.ok(report().querySelector('table.od-report-table tbody td[data-label]'));
   assert.equal(report().querySelectorAll('[data-report-range]').length,['reorder','inventory','containers'].includes(name)?0:4);
 }
 await choose('sales');assert.equal(report().querySelector('[name=channel]').value,'whatsapp');
 h.click('[data-report-clear]');await flush();assert.equal(last().searchParams.get('channel'),'all');assert.equal(last().searchParams.get('offset'),'0');assert.equal(report().querySelector('.od-advanced').open,false);
 assert.equal(h.calls.filter(c=>c.method!=='GET').length,0);
 assert.deepEqual(h.errors,[]);
});
