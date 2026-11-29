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
 assert.match(doc.querySelector('.os-fin-pending-impact').textContent,/140,00/);
 assert.match(doc.querySelector('.os-fin-result').textContent,/Não é o saldo bancário/);
 assert.doesNotMatch(doc.querySelector('.os-fin-delivery-metrics').textContent,/Ticket médio|9\.999,99/);
 assert.match(doc.querySelector('.os-fin-category').textContent,/Pix/i);
 assert.ok(doc.querySelector('[data-os-route=vendas-prazo-delivery]'));
 assert.equal(h.calls.filter(c=>c.method!=='GET').length,0);
 assert.deepEqual(h.errors,[]);
});
test('four period shortcuts update the backend, chart changes are local and quick filters remain real',async t=>{
 const h=await fixture(t),doc=h.document;
 const requests=()=>h.calls.filter(c=>c.path.includes('/management/finance?'));
 const params=()=>new URL(requests().at(-1).path,'https://orion.test').searchParams;
 assert.equal(doc.querySelectorAll('.os-fin-period-choices button').length,4);
 for(const [range,days] of [['today',1],['week',7],['30',30]]){
   h.click('[data-finance-range='+range+']');await flush();
   const q=params();assert.equal((Date.parse(q.get('end_date'))-Date.parse(q.get('start_date')))/86400000+1,days);
   assert.equal(doc.querySelector('[data-finance-range='+range+']').getAttribute('aria-pressed'),'true');
 }
 h.click('[data-finance-range=month]');await flush();
 assert.ok(doc.querySelector('#osFinanceMonth'));
 const before=requests().length;
 h.click('[data-finance-group=day]');await flush();
 assert.equal(requests().length,before);
 h.click('.os-fin-cash-point');await flush();
 assert.match(doc.getElementById('osFinanceChartDetail').textContent,/Entradas:.*Saídas:/);
 assert.equal(doc.querySelector('.os-fin-cash-point').getAttribute('aria-pressed'),'true');
 h.click('[data-finance-filter=pending]');await flush();assert.equal(params().get('status'),'pending');
 h.click('[data-finance-filter=income]');await flush();assert.equal(params().get('kind'),'income');assert.notEqual(params().get('status'),'pending');
 h.click('[data-os-action=new-expense]');await flush();assert.ok(doc.querySelector('#osDialog [data-os-form=finance]'));
 assert.deepEqual(h.errors,[]);
});
test('empty cash does not invent trends and viewer cannot launch mutations',async t=>{
 const h=await fixture(t,{empty:true,role:'viewer'});
 assert.match(h.document.querySelector('.os-fin-chart-empty').textContent,/Nenhuma movimentação liquidada/);
 assert.equal(h.document.querySelectorAll('.os-fin-cash-point').length,0);
 assert.equal(h.document.querySelector('[data-os-action=new-expense]').disabled,true);
 assert.equal(h.calls.filter(c=>c.method!=='GET').length,0);
 assert.deepEqual(h.errors,[]);
});
