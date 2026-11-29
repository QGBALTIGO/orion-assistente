import test from 'node:test';
import assert from 'node:assert/strict';
import {makeSuite,defaultResponse,flush,planState} from './harness.mjs';
const base=planState('none',{delivery_catalog_preview:true});
const features=[...base.features,'finance.basic'];
const permissions={...base,features,permissions:Object.fromEntries(features.map(x=>[x,true]))};
const id='57000000-0000-4000-8000-000000000002';
const entry={id,kind:'income',description:'Pedido pago',amount_cents:14000,category:'Produtos',payment_method:'pix',status:'paid',occurred_at:'2026-11-29T14:00:00Z',version:1};
async function fixture(t,{empty=false,role='owner'}={}){
  const h=await makeSuite({initialRoute:'financeiro',role,permissions,respond:(path)=>{
    if(path.includes('/management/finance/summary')){
      const params=new URL(path,'https://orion.test').searchParams;
      const day=params.get('start_date');
      return {summary:{income_cents:empty?0:14000,expense_cents:empty?0:2000,balance_cents:empty?0:12000,
        pending_income_cents:empty?0:5000,pending_expense_cents:empty?0:3000,count:empty?0:1,average_ticket_cents:999999,
        daily:empty?[]:[{date:day,income_cents:14000,expense_cents:2000}],
        by_category:empty?[]:[{category:'Produtos',income_cents:14000,expense_cents:0},{category:'Combustível',income_cents:0,expense_cents:2000}],
        by_payment_method:empty?[]:[{payment_method:'pix',income_cents:14000,expense_cents:0}]}};}
    if(path.includes('/management/finance?')){const params=new URL(path,'https://orion.test').searchParams;
      const items=empty||params.get('status')==='pending'||params.get('kind')==='expense'?[]:[entry];return {items,total:items.length};}
    if(/\/professionals|\/appointments\/series|\/finance\/receipts/.test(path))throw Error('Delivery must not use appointment dependencies');
    return defaultResponse(path);
  }});t.after(()=>h.close());await flush();return h;
}
test('real cash summary, pending values, correct terminology, payment and categories',async t=>{
 const h=await fixture(t),doc=h.document;
 assert.match(doc.querySelector('[data-finance-kpi=balance_cents]').textContent,/120,00/);
 assert.match(doc.querySelector('[data-finance-kpi=pending_income_cents]').textContent,/50,00/);
 assert.match(doc.querySelector('[data-finance-kpi=pending_expense_cents]').textContent,/30,00/);
 assert.match(doc.querySelector('[data-finance-pending-impact]').textContent,/140,00/);
 assert.equal(doc.querySelector('[data-finance-kpi=balance_cents] .os-delivery-dashboard-metric-label>span:last-child').textContent,'Resultado');
 assert.doesNotMatch(doc.querySelector('[data-finance-metrics]').textContent,/Ticket médio|9\.999,99/);
 assert.match(doc.querySelector('[data-delivery-section=payment]').textContent,/Pix/i);
 assert.ok(doc.querySelector('[data-os-route=vendas-prazo-delivery]'));
 assert.equal(h.calls.filter(c=>c.method!=='GET').length,0);
 assert.deepEqual(h.errors,[]);
});
test('four period shortcuts update the backend, chart changes are local and quick filters remain real',async t=>{
 const h=await fixture(t),doc=h.document;
 const requests=()=>h.calls.filter(c=>c.path.includes('/management/finance?'));
 const params=()=>new URL(requests().at(-1).path,'https://orion.test').searchParams;
 assert.equal(doc.querySelectorAll('[aria-label="Período financeiro"] button').length,4);
 for(const [range,days] of [['today',1],['week',7],['30',30]]){
   h.click('[data-finance-range='+range+']');await flush();
   const q=params();assert.equal((Date.parse(q.get('end_date'))-Date.parse(q.get('start_date')))/86400000+1,days);
   assert.equal(doc.querySelector('[data-finance-range='+range+']').getAttribute('aria-pressed'),'true');
 }
 h.click('[data-finance-range=month]');await flush();
 assert.equal(doc.querySelector('#osFinanceMonth,.os-month-picker'),null);
 assert.equal(params().get('start_date').slice(-2),'01');
 assert.equal(doc.querySelector('[data-finance-range=month]').getAttribute('aria-pressed'),'true');
 const before=requests().length;
 h.click('[data-finance-group=day]');await flush();
 assert.equal(requests().length,before);
 const plot=doc.querySelector('[data-finance-plot]');
 assert.ok(plot);
 plot.getBoundingClientRect=()=>({left:0,width:600});
 plot.dispatchEvent(new h.window.MouseEvent('pointermove',{bubbles:true,clientX:12}));
 assert.match(doc.getElementById('osFinanceChartDetail').textContent,/Entradas:.*Saídas:/);
 assert.equal(plot.dataset.financeIndex,'0');
 plot.dispatchEvent(new h.window.KeyboardEvent('keydown',{bubbles:true,key:'End'}));
 assert.equal(Number(plot.dataset.financeIndex),Number(new URL(requests().at(-1).path,'https://orion.test').searchParams.get('end_date').slice(-2))-1);
 assert.equal(requests().length,before);
 h.click('[data-finance-filter=pending]');await flush();assert.equal(params().get('status'),'pending');
 h.click('[data-finance-filter=income]');await flush();assert.equal(params().get('kind'),'income');assert.notEqual(params().get('status'),'pending');
 h.click('[data-os-action=new-expense]');await flush();assert.ok(doc.querySelector('#osDialog [data-os-form=finance]'));
 assert.deepEqual(h.errors,[]);
});
test('empty cash does not invent trends and viewer cannot launch mutations',async t=>{
 const h=await fixture(t,{empty:true,role:'viewer'});
 assert.match(h.document.querySelector('[data-delivery-section=cash] .os-empty').textContent,/Nenhuma movimentação liquidada/);
 assert.equal(h.document.querySelectorAll('[data-finance-plot]').length,0);
 assert.equal(h.document.querySelector('[data-os-action=new-expense]').disabled,true);
 assert.equal(h.calls.filter(c=>c.method!=='GET').length,0);
 assert.deepEqual(h.errors,[]);
});

test('Financeiro uses the shared Delivery header, KPI cards, segmented filters and SVG plot instead of its old isolated UI',async t=>{
 const h=await fixture(t),doc=h.document;
 assert.ok(doc.querySelector('.os-title-row.os-delivery-title .os-delivery-kicker svg'));
 const cards=[...doc.querySelectorAll('[data-finance-metrics]>.os-delivery-dashboard-metric.os-card')];
 assert.equal(cards.length,6);
 assert.ok(cards.every(card=>card.querySelector('.os-delivery-dashboard-metric-label .os-square-icon svg')));
 assert.equal(cards[0].dataset.tone,'revenue');
 assert.ok(doc.querySelector('[data-finance-workspace].os-delivery-dashboard [aria-label="Período financeiro"].odd-period-quick'));
 assert.ok(doc.querySelector('[data-finance-layout].os-delivery-dashboard-grid'));
 assert.ok(doc.querySelector('[data-delivery-section=cash].os-delivery-dashboard-panel .odd-plot svg[data-finance-plot]'));
 assert.ok(doc.querySelector('.os-finance-tabs.os-pill-tabs.od-tab-strip'));
 assert.equal(doc.querySelector('[class*="os-fin-delivery-"],[class*="os-fin-cash-"],[class*="os-fin-period-"]'),null);
});

test('Delivery has a single custom date selector and the current month shortcut still works',async t=>{
 const h=await fixture(t),doc=h.document;
 const reads=()=>h.calls.filter(c=>c.path.includes('/management/finance?'));
 const params=()=>new URL(reads().at(-1).path,'https://orion.test').searchParams;
 const absent=()=>assert.equal(doc.querySelector('#osFinanceMonth,.os-month-picker,[data-os-action=finance-prev],[data-os-action=finance-next]'),null);
 absent();
 const period=doc.querySelector('[data-delivery-section=period]');
 assert.equal(period.querySelectorAll('[data-os-action=custom-period]').length,1);
 for(const key of ['today','week','30','month']){
   h.click('[data-finance-range='+key+']');await flush();absent();
 }
 const monthStart=params().get('start_date'),monthEnd=params().get('end_date');
 assert.match(monthStart,/^\d{4}-\d{2}-01$/);
 assert.equal(monthStart.slice(0,7),monthEnd.slice(0,7));
 h.click('[data-delivery-section=period] [data-os-action=custom-period]');await flush();
 assert.ok(doc.querySelector('#osDialog[open] #osPeriodForm'));
 h.fill('#osPeriodStart','2026-10-03');h.fill('#osPeriodEnd','2026-10-18');
 h.submit('#osPeriodForm');await flush();
 assert.equal(params().get('start_date'),'2026-10-03');
 assert.equal(params().get('end_date'),'2026-10-18');
 assert.equal(doc.querySelector('[data-os-action=custom-period]').getAttribute('aria-pressed'),'true');
 absent();
 h.click('[data-finance-range=month]');await flush();
 assert.equal(params().get('start_date'),monthStart);
 assert.equal(params().get('end_date'),monthEnd);
 absent();
 assert.equal(h.calls.filter(c=>c.method!=='GET').length,0);
 assert.deepEqual(h.errors,[]);
});

test('custom period uses the shared modal form, aligned date group and a single footer',async t=>{
 const h=await fixture(t),doc=h.document;
 const read=()=>new URL(h.calls.filter(c=>c.path.includes('/management/finance?')).at(-1).path,'https://orion.test').searchParams;
 h.click('[data-finance-range=30]');await flush();
 const start=read().get('start_date'),end=read().get('end_date');
 h.click('[data-delivery-section=period] [data-os-action=custom-period]');await flush();
 const dialog=doc.querySelector('#osDialog.os-period-dialog[open]');
 assert.ok(dialog);
 const form=dialog.querySelector('#osPeriodForm.os-form');
 assert.ok(form);
 assert.deepEqual([...form.querySelectorAll('.os-period-dates label')].map(el=>el.textContent),['De','Até']);
 assert.deepEqual([...form.querySelectorAll('.os-period-dates input')].map(el=>el.type),['date','date']);
 assert.deepEqual([...form.querySelectorAll('.os-form-actions button')].map(el=>el.textContent),['Este mês','Aplicar']);
 assert.equal(dialog.querySelectorAll('[data-os-action=close-dialog]').length,1);
 h.fill('#osPeriodStart','2026-10-03');h.fill('#osPeriodEnd','2026-10-18');
 h.click('#osDialog [data-os-action=close-dialog]');await flush();
 assert.equal(read().get('start_date'),start);assert.equal(read().get('end_date'),end);
 h.click('[data-delivery-section=period] [data-os-action=custom-period]');await flush();
 h.fill('#osPeriodStart','2026-10-18');h.fill('#osPeriodEnd','2026-10-03');
 const before=h.calls.filter(c=>c.path.includes('/management/finance?')).length;
 h.submit('#osPeriodForm');await flush();
 assert.equal(h.calls.filter(c=>c.path.includes('/management/finance?')).length,before);
 assert.ok(doc.querySelector('#osDialog[open] #osPeriodForm'));
 h.click('#osPeriodForm [data-os-action=period-month]');await flush();
 assert.equal(doc.querySelector('#osDialog[open]'),null);
 assert.equal(doc.querySelector('[data-finance-range=month]').getAttribute('aria-pressed'),'true');
 assert.equal(read().get('start_date').slice(-2),'01');
 assert.equal(doc.querySelector('#osFinanceMonth,.os-month-picker'),null);
 assert.deepEqual(h.errors,[]);
});

test('finance KPIs show only labels, SVGs and accurate values, without extra captions or previous-period requests',async t=>{
 for(const empty of [false,true]){
   const h=await fixture(t,{empty}),doc=h.document;
   const cards=[...doc.querySelectorAll('[data-finance-metrics]>.os-delivery-dashboard-metric')];
   assert.equal(cards.length,6);
   const labels=['Entradas','Saídas','Resultado','A receber','A pagar','Margem de caixa'];
   assert.deepEqual(cards.map(card=>card.querySelector('.os-delivery-dashboard-metric-label>span:last-child').textContent),labels);
   assert.ok(cards.every(card=>card.dataset.density==='compact'&&card.children.length===2&&card.querySelector('svg')&&card.querySelector(':scope>strong')&&!card.querySelector('p,small')));
   assert.doesNotMatch(doc.querySelector('[data-finance-metrics]').textContent,/Pendências do caixa|Sem mudança|período anterior|saldo bancário|Recebidas|Pagas|lançamento\(s\)/);
   const vals=cards.map(card=>card.querySelector(':scope>strong').textContent.replace(/\s/g,''));
   assert.deepEqual(vals,empty?['R$0,00','R$0,00','R$0,00','R$0,00','R$0,00','—']:['R$140,00','R$20,00','R$120,00','R$50,00','R$30,00','85,7%']);
   const summaries=()=>h.calls.filter(c=>c.path.includes('/management/finance/summary?'));
   const initial=summaries().length;
   assert.equal(initial,1);
   h.click('[data-finance-range=today]');await flush();
   assert.equal(summaries().length,initial+1);
   assert.deepEqual(h.errors,[]);
 }
});
