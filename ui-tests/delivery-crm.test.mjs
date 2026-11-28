import assert from 'node:assert/strict';
import test from 'node:test';
import {defaultResponse,flush,makeSuite,planState} from './harness.mjs';
const ID='54000000-0000-4000-8000-000000000101',ADDR='54000000-0000-4000-8000-000000000102';
const base=planState('none',{delivery_catalog_preview:true}),features=[...base.features,'clients.manage'];
const permissions={...base,features,permissions:Object.fromEntries(features.map(f=>[f,true]))};
const address={id:ADDR,label:'Casa',revision:1,address:{postal_code:'79002000',street:'Rua do teste',number:'42',neighborhood:'Centro',city:'Campo Grande',state:'MS',complement:'Portaria',no_number:false}};
const customer={id:ID,name:'Cliente sintético',phone:'+5567999990012',active:true,version:1,notes:'Entregar na portaria',completed:2,address_count:1,address_neighborhood:'Centro',address_city:'Campo Grande'};
const response={summary:{completed:2,purchased_cents:2000,received_cents:2000,outstanding_cents:0,open_orders:0,average_ticket_cents:1000},
  favorites:[{product:'Água',variant:'20 L',quantity:2}],containers:[],addresses:[address],address_labels:['Casa'],
  items:[{id:ID,status:'fulfilled',created_at:'2026-11-27T12:00:00Z',mode:'delivery',sales_channel:'whatsapp',total_cents:1000,receipt_status:'paid',outstanding_cents:0,products:[{product:'Água mineral',variant:'20 L',quantity:1}]}],offset:0,limit:25,has_more:false};
test('Delivery CRM creates contact and full address, finds CEP, and supports counter sales',async t=>{
  let list=[];
  const h=await makeSuite({initialRoute:'clientes',permissions,respond:(path,method,data)=>{
    if(path.includes('/delivery/crm/customers?'))return {items:list,total:list.length,active_total:list.length,limit:50,offset:0};
    if(path.endsWith('/delivery/crm/customers')&&method==='POST'){list=[customer];return {id:ID,address_id:data.delivery_address?.id||null};}
    if(path.includes('/delivery/cep/'))return {street:'Rua do teste',neighborhood:'Centro',city:'Campo Grande',state:'MS',postal_code:'79002-000'};
    return defaultResponse(path);
  }});
  t.after(()=>h.close());await flush();
  assert.equal(h.document.querySelector('[data-os-action=customer-birthdays]'),null);
  h.click('[data-os-action=new-customer]');const f=h.document.querySelector('#osDialog form');
  assert.equal(f.elements.instagram,undefined);assert.ok(f.querySelector('.od-crm-scroll'));
  assert.ok(f.elements.crm_street);assert.equal(f.elements.crm_save_address.checked,true);assert.equal(f.elements.phone.required,true);
  h.fill('#osDialog [name=name]','Cliente sintético');h.fill('#osDialog [name=phone]','67999990012');
  h.fill('#osDialog [name=crm_postal]','79002000');h.click('[data-crm-cep]');await flush();
  assert.equal(f.elements.crm_street.value,'Rua do teste');assert.equal(f.elements.crm_state.value,'MS');
  h.fill('#osDialog [name=crm_number]','42');h.fill('#osDialog [name=notes]','Entregar na portaria');
  f.querySelector('button[type=submit]').click();await flush();
  const req=h.calls.find(c=>c.method==='POST'&&c.path.endsWith('/delivery/crm/customers'));
  assert.equal(req.data.phone,'+5567999990012');assert.equal(req.data.delivery_address.address.city,'Campo Grande');
  assert.equal(req.data.delivery_address.address.number,'42');assert.equal(req.data.notes,'Entregar na portaria');assert.ok(req.data.idempotency_key);
  assert.ok(h.document.querySelector('.od-crm-card'));
  h.click('[data-os-action=new-customer]');const walk=h.document.querySelector('#osDialog form');
  h.click('#osDialog [name=crm_save_address]');assert.equal(walk.elements.crm_street.disabled,true);assert.equal(walk.elements.phone.required,false);
  h.fill('#osDialog [name=name]','Balcão');walk.querySelector('button[type=submit]').click();await flush();
  assert.equal(h.calls.filter(c=>c.method==='POST'&&c.path.endsWith('/delivery/crm/customers')).at(-1).data.delivery_address,undefined);
  assert.deepEqual(h.errors,[]);
});
test('Delivery CRM profile presents order items and edits addresses and preferences',async t=>{
  const h=await makeSuite({initialRoute:'clientes',permissions,respond:(path,method)=>{
    if(path.includes('/delivery/crm/customers?'))return {items:[customer],total:1,active_total:1,limit:50,offset:0};
    if(path.includes('/profile?'))return response;
    if(path.includes('/addresses/'))return method==='DELETE'?{removed:true}:{...address,revision:2};
    if(path.includes('/management/customers/'))return {...customer,version:2};return defaultResponse(path);
  }});
  t.after(()=>h.close());await flush();h.click('[data-os-customer="'+ID+'"]');await flush();
  assert.match(h.document.querySelector('#osDeliveryCustomerProfile').textContent,/Entregar na portaria/);
  h.click('[data-crm-tab=orders]');assert.match(h.document.querySelector('#osDeliveryCustomerProfile').textContent,/Água mineral/);
  h.click('[data-crm-tab=addresses]');assert.match(h.document.querySelector('#osDeliveryCustomerProfile').textContent,/Rua do teste/);
  h.click('[data-crm-action=edit-address]');const f=h.document.querySelector('#osDialog form');
  assert.equal(f.elements.crm_number.value,'42');h.fill('#osDialog [name=crm_number]','43');f.querySelector('button[type=submit]').click();await flush();
  const update=h.calls.find(c=>c.method==='PUT'&&c.path.includes('/addresses/'));
  assert.equal(update.data.expected_revision,1);assert.equal(update.data.address.number,'43');
  h.click('[data-os-customer="'+ID+'"]');await flush();h.click('[data-crm-action=edit]');
  const edit=h.document.querySelector('#osDialog form');h.fill('#osDialog [name=notes]','Prefere marca A');edit.querySelector('button[type=submit]').click();await flush();
  const change=h.calls.find(c=>c.method==='PATCH'&&c.path.includes('/management/customers/'));
  assert.equal(change.data.notes,'Prefere marca A');assert.equal(change.data.expected_version,1);assert.equal('instagram' in change.data,false);
  assert.deepEqual(h.errors,[]);
});
test('Delivery CRM viewer can consult but never mutate',async t=>{
  const h=await makeSuite({initialRoute:'clientes',role:'viewer',permissions,respond:path=>{
    if(path.includes('/delivery/crm/customers?'))return {items:[customer],total:1,active_total:1,limit:50,offset:0};
    if(path.includes('/profile?'))return response;return defaultResponse(path);
  }});
  t.after(()=>h.close());await flush();
  assert.equal(h.document.querySelector('[data-os-action=new-customer]'),null);
  h.click('[data-os-customer="'+ID+'"]');await flush();h.click('[data-crm-tab=addresses]');
  assert.match(h.document.querySelector('#osDeliveryCustomerProfile').textContent,/Rua do teste/);
  assert.equal(h.document.querySelector('[data-crm-action=new-address]'),null);assert.equal(h.document.querySelector('[data-crm-action=edit]'),null);
  assert.deepEqual(h.errors,[]);
});
