import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {defaultResponse,flush,makeSuite,planState} from './harness.mjs';
const source=await readFile(new URL('../app/static/orion-delivery-logistics.js',import.meta.url),'utf8');
const variant='23000000-0000-4000-8000-000000000003',id='23000000-0000-4000-8000-000000000001';
test('selects several illustrated vehicles and saves optional plates and exact capacities',async t=>{
 let saved,rows=[];
 const h=await makeSuite({initialRoute:'entregadores-delivery',permissions:planState('none',{delivery_catalog_preview:true}),configureWindow:w=>w.eval(source),
 respond:(path,method,data)=>{
   if(path.includes('/delivery/catalog?'))return {items:[{variant_id:variant,name:'Gás',variant_name:'P13'}],limit:25,has_more:false};
   if(path.includes('/logistics/couriers/access-directory'))return {items:rows,limit:25,offset:0,has_more:false,summary:{total:rows.length,active:rows.length,authorized:0,in_shift:0}};
   if(path.endsWith('/logistics/couriers')&&method==='POST'){saved=data;const c={...data,id,revision:1,vehicle_capacity_managed:true};rows=[c];return c;}
   return defaultResponse(path);
 }});t.after(()=>h.close());await flush();
 h.click('[data-os-action=logistics-new-courier]');
 h.fill('#osDialog [name=logistics_courier_name]','Entregador sintético');
 assert.equal(h.document.querySelectorAll('[data-fleet-add] img').length,9);
 h.click('[data-fleet-add=sidecar]');await flush();
 h.click('[data-fleet-add=pickup]');await flush();
 const v=(i,key)=>'[data-fleet-index="'+i+'"] [data-fleet-field="'+key+'"]';
 for(const [i,weight,count] of [[0,'112','4'],[1,'250,5','8']]){
   h.fill(v(i,'max_weight_g'),weight);h.fill(v(i,'variant_id'),variant);
   h.fill(v(i,'max_units'),count);h.fill(v(i,'unit_weight_g'),'28');h.fill(v(i,'return_weight_g'),'15');
   h.click(v(i,'confirmed'));
 }
 h.fill(v(0,'plate'),'ABC1D23');
 h.click('#osDialog button[type=submit]');await flush();
 assert.equal(saved.vehicles.length,2);
 assert.equal(saved.vehicles[0].plate,'ABC1D23');assert.equal(saved.vehicles[1].plate,null);
 assert.equal(saved.vehicles[0].max_weight_g,112000);assert.equal(saved.vehicles[1].max_weight_g,250500);
 assert.equal(saved.vehicles[0].rules[0].max_units,4);assert.equal(saved.vehicles[0].rules[0].unit_weight_g,28000);
 assert.equal(h.document.querySelectorAll('.od-fleet-summary img').length,2);
 assert.deepEqual(h.errors,[]);
});
