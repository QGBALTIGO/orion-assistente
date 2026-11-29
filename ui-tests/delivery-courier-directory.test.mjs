import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {defaultResponse,flush,makeSuite,planState} from './harness.mjs';
const source=await readFile(new URL('../app/static/orion-delivery-logistics.js',import.meta.url),'utf8');
const preview=planState('none',{delivery_catalog_preview:true});
const ID='23000000-0000-4000-8000-000000000001',PORTAL='/entregador/23000000-0000-4000-8000-000000000002/';

test('owner finds dedicated Entregadores and enrolls verified-email access in one action',async t=>{
  let rows=[],enrollment=null;
  const h=await makeSuite({initialRoute:'entregadores-delivery',permissions:preview,
    configureWindow:w=>w.eval(source),
    respond:(url,method,data)=>{
      const path=url.split('?')[0];
      if(path.endsWith('/logistics/couriers/enroll')&&method==='POST'){
        enrollment=data;const c={id:ID,name:data.name,phone:data.phone,active:true,revision:1,email:data.email,access_revision:1,linked:false,open_orders:0};
        rows=[c];return {...c,email_delivery:{status:'queued',message:'Convite na fila de envio de e-mail.'}};
      }
      if(path.endsWith('/logistics/couriers/access-directory'))return {items:rows,offset:0,limit:25,has_more:false,portal_path:PORTAL,summary:{total:rows.length,active:rows.length,authorized:rows.length,in_shift:0}};
      if(path.endsWith('/logistics/couriers/'+ID+'/portal'))return {email:rows[0].email,revision:1,portal_path:PORTAL};
      return defaultResponse(url);
    }});
  t.after(()=>h.close());await flush();
  assert.ok(h.document.querySelector('#osNav [data-os-route=entregadores-delivery]'));
  assert.equal(h.document.querySelector('#osPageBody h1').textContent,'Entregadores');
  assert.ok(h.document.querySelector('a[href="'+PORTAL+'"]'));
  h.click('[data-os-action=logistics-new-courier]');
  h.fill('#osDialog [name=logistics_courier_name]','Entregador teste');
  h.fill('#osDialog [name=driver_email]','motorista@example.test');
  h.document.querySelector('#osDialog button[type=submit]').click();await flush();
  assert.equal(enrollment.email,'motorista@example.test');
  assert.equal(enrollment.name,'Entregador teste');
  assert.match(h.document.querySelector('#osToastRegion').textContent,/Convite por e-mail na fila de envio/);
  assert.match(h.document.querySelector('#osDeliveryLogisticsSections').textContent,/Acesso liberado/);
  h.click('[data-os-action=logistics-driver-access]');await flush();
  assert.match(h.document.querySelector('#osDialog [name=driver_portal]').value,/\?primeiro-acesso=1$/);
  assert.equal(h.document.querySelector('#osDialog [data-copy-driver]').disabled,false);
  assert.deepEqual(h.errors,[]);
});

test('viewer can see roster but cannot create or view access grants',async t=>{
  const h=await makeSuite({initialRoute:'entregadores-delivery',role:'viewer',permissions:preview,
    configureWindow:w=>w.eval(source),
    respond:url=>url.includes('/logistics/couriers?')?{items:[{id:ID,name:'Pessoa teste',active:true,revision:1}],offset:0,limit:25,has_more:false}:defaultResponse(url)});
  t.after(()=>h.close());await flush();
  assert.match(h.document.querySelector('#osDeliveryLogisticsSections').textContent,/Pessoa teste/);
  assert.equal(h.document.querySelector('[data-os-action=logistics-new-courier]'),null);
  assert.equal(h.document.querySelector('[data-os-action=logistics-driver-access]'),null);
  assert.equal(h.calls.some(c=>c.path.includes('/access-directory')),false);
  assert.equal(h.document.querySelector('.od-courier-status .os-badge').textContent,'Ativo');
  assert.equal(h.document.querySelector('.od-courier-access'),null);
});

test('courier directory keeps search and focus, distinguishes access and availability, and pages server results',async t=>{
  const people=[
    {id:ID,name:'Ana Souza',active:true,phone:'+5567999999901',email:'ana@example.test',linked:true,shift_started_at:'2026-11-28T12:00:00Z',available:true,open_orders:2,revision:1},
    {id:ID+'-2',name:'Bruno Lima',active:true,email:'bruno@example.test',linked:false,shift_started_at:null,available:false,open_orders:0,revision:1},
    {id:ID+'-3',name:'Carlos <teste>',active:false,email:null,revision:1}
  ];
  const h=await makeSuite({initialRoute:'entregadores-delivery',permissions:preview,configureWindow:w=>w.eval(source),
    respond:url=>{
      if(url.includes('/logistics/couriers/access-directory?')){
        const p=new URL(url,'https://orion.test').searchParams;
        const rows=people.filter(c=>(p.get('active_only')!=='true'||c.active)&&c.name.toLowerCase().includes((p.get('search')||'').toLowerCase()));
        return {items:rows,offset:Number(p.get('offset')||0),limit:25,has_more:false,portal_path:PORTAL,summary:{total:3,active:2,authorized:2,in_shift:1}};
      }
      return defaultResponse(url);
    }});
  t.after(()=>h.close());await flush();
  const doc=h.document;
  assert.equal(doc.querySelectorAll('.od-courier-metrics .os-metric').length,4);
  assert.equal(doc.querySelectorAll('.od-courier-row').length,3);
  assert.deepEqual([...doc.querySelectorAll('.od-courier-status .os-badge')].map(e=>e.textContent),['Disponível','Fora do expediente','Inativo']);
  assert.equal(doc.querySelector('.od-courier-avatar').textContent,'AS');
  assert.equal(doc.querySelectorAll('.od-courier-row h3')[2].textContent,'Carlos <teste>');
  assert.equal(doc.querySelector('.od-courier-help').open,false);
  assert.equal(doc.querySelectorAll('[data-os-action=logistics-new-courier]').length,1);
  const input=doc.querySelector('[name=logistics_courier_search]');
  input.focus();h.fill('[name=logistics_courier_search]','Ana');
  await new Promise(r=>setTimeout(r,360));await flush();
  assert.equal(doc.querySelector('[name=logistics_courier_search]'),input);
  assert.equal(doc.activeElement,input);
  assert.equal(doc.querySelectorAll('.od-courier-row').length,1);
  assert.equal(doc.querySelector('.od-courier-identity h3').textContent,'Ana Souza');
  assert.equal(doc.querySelector('.od-courier-metrics .os-metric strong').textContent,'3');
  h.fill('[name=logistics_courier_search]','');
  const status=doc.querySelector('[name=logistics_courier_status]');
  status.value='active';status.dispatchEvent(new h.window.Event('change',{bubbles:true}));await flush();
  assert.equal(doc.querySelectorAll('.od-courier-row').length,2);
  assert.ok(h.calls.filter(c=>c.path.includes('/logistics/couriers/access-directory')).at(-1).path.includes('active_only=true'));
  assert.equal(doc.querySelector('[data-courier-results]').hasAttribute('aria-busy'),false);
  assert.deepEqual(h.errors,[]);
});


test('live fleet receives two couriers together, focuses a marker and removes a paused position',async t=>{
  let connection;
  const people=[{id:ID,name:'Ana',active:true,linked:true,available:true,shift_started_at:new Date().toISOString(),open_orders:1,revision:1},{id:ID+'-2',name:'Bruno',active:true,linked:true,available:true,shift_started_at:new Date().toISOString(),open_orders:2,revision:1}];
  const h=await makeSuite({initialRoute:'entregadores-delivery',permissions:preview,configureWindow:w=>{
    w.EventSource=class{constructor(url){this.url=url;this.handlers={};connection=this;}addEventListener(name,fn){this.handlers[name]=fn;}close(){this.closed=true;}};
    w.eval(source);
  },respond:url=>url.includes('/logistics/couriers/access-directory?')?{items:people,offset:0,limit:25,has_more:false,portal_path:PORTAL,summary:{total:2,active:2,authorized:2,in_shift:2}}:defaultResponse(url)});
  t.after(()=>h.close());await flush();assert.ok(connection.url.endsWith('/logistics/positions/stream'));
  const now=new Date().toISOString(),items=people.map((p,i)=>({courier_id:p.id,name:p.name,available:true,location_at:now,stale:false,latitude:-20.45+i*.001,longitude:-54.6,on_route:i+1}));
  const send=()=>connection.handlers.positions({data:JSON.stringify({items,summary:{observed_at:new Date().toISOString(),on_route:3}})});
  send();
  assert.equal(h.document.querySelectorAll('.od-live-marker').length,2);
  assert.equal(h.document.querySelector('[data-live-frame]').dataset.hasPoints,'true');
  assert.equal(h.document.querySelector('.od-live-credit a').textContent,'© OpenStreetMap');
  assert.doesNotMatch(h.document.querySelector('.od-live-fleet').textContent,/posição expira|corrigir mapa|GPS autorizado/);
  assert.equal(h.document.querySelectorAll('[data-live-status] [data-fresh=true]').length,2);
  assert.match(h.document.querySelector('[data-live-connection]').textContent,/Ao vivo/);
  h.document.querySelector('.od-live-marker').click();assert.match(h.document.querySelector('[data-live-selected]').textContent,/Ana/);
  items[0]={...items[0],available:false,latitude:null,longitude:null,location_at:null};send();
  assert.equal(h.document.querySelectorAll('.od-live-marker').length,1);
  assert.match(h.document.querySelector('[data-live-courier="'+ID+'"] [data-live-status]').textContent,/GPS pausado/);
  items[1]={...items[1],available:true,latitude:null,longitude:null,location_at:null};send();
  assert.equal(h.document.querySelector('[data-live-frame]').dataset.hasPoints,'false');
  assert.equal(h.document.querySelectorAll('.od-live-marker').length,0);
  assert.equal(h.document.querySelector('[data-live-list]').hidden,true);
  assert.match(h.document.querySelector('.od-live-empty').textContent,/Nenhum GPS ativo/);
  assert.deepEqual(h.errors,[]);
});