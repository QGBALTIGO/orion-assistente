import {AsyncLocalStorage} from 'node:async_hooks';
import {makeBoundedCache} from './bounded-cache.mjs';
import {lookupRecipient} from './recipient-lookup.mjs';

const proofs=new WeakMap(),caches=new WeakSet(),errors=new WeakMap();
const pn=/^[1-9]\d{7,14}$/,primaryLid=/^\d{1,30}@lid$/;
const ownAddress=/^([1-9]\d{7,14}):(\d{1,5})@s\.whatsapp\.net$/;
function fail(reason){
  const error=Error('Não foi possível confirmar a identidade do destinatário. Nenhuma mensagem foi enviada.');
  errors.set(error,reason);
  return error;
}
export const recipientFailureReason=error=>errors.get(error);

// A bare identifier is meaningful only in a field explicitly typed LID by
// the provider. Never derive a phone number from it.
function lookupLid(value){
  if(typeof value!=='string')return null;
  if(primaryLid.test(value))return value;
  return /^\d{1,30}$/.test(value)?value+'@lid':null;
}
function registration(rows,phone){
  if(!Array.isArray(rows)||rows.length!==1||rows[0]?.jid!==phone+'@s.whatsapp.net'||rows[0].exists!==true)
    throw fail('registration_unconfirmed');
  return rows[0];
}

export function makePilotDeviceCache(base=makeBoundedCache()){
  const scope=new AsyncLocalStorage();
  const cache={
    get(key){const active=scope.getStore();active?.guard?.();const devices=active?.devices;return devices?.has(key)?devices.get(key):base.get(key);},
    set(key,value){return base.set(key,value);},
    getVerifiedSelfLid(){const active=scope.getStore();active?.guard?.();return active?.selfUser;},
    run(devices,work,selfUser,guard){return scope.run({devices,selfUser,guard},work);}
  };
  caches.add(cache);
  return cache;
}

function checkedDevices(rows,{ownPn,selfUser,ownDevice,phone,recipientUser}){
  if(!Array.isArray(rows)||rows.length>200)throw fail('device_list_invalid');
  const snapshot=new Map([[ownPn,[]],[recipientUser,[]]]);
  const seen=new Set();
  for(const row of rows){
    const user=row?.user,index=row?.device;
    if(!Number.isSafeInteger(index)||index<=0||index>65535)throw fail('device_list_invalid');
    // USync strips the domain. Both aliases must have been proved first and
    // the two sets must be disjoint, before mapping to the SDK's cache keys.
    const owner=user===ownPn||user===selfUser?ownPn:user===phone||user===recipientUser?recipientUser:null;
    if(!owner)throw fail('device_owner_unconfirmed');
    if(owner===ownPn&&index===ownDevice){
      if(user===selfUser&&user!==ownPn)continue; // SDK filters own PN, not its LID alias.
      throw fail('device_list_invalid');
    }
    const id=owner+':'+index;
    if(!seen.has(id)){seen.add(id);snapshot.get(owner).push(Object.freeze({user:owner,device:index}));}
  }
  for(const list of snapshot.values())Object.freeze(list);
  return snapshot;
}

export async function resolvePilotRecipient({phone,pilotPhone,enabled=false,socket,deviceCache,isCurrent=()=>true,
  inboundEvidence,lookupResults,deviceLookupTimeoutMs=5000,schedule=setTimeout,cancel=clearTimeout}){
  if(typeof phone!=='string'||!pn.test(phone))throw fail('recipient_invalid');
  const normal={jid:phone+'@s.whatsapp.net',phone,kind:'pn'};
  if(!enabled||phone!==pilotPhone)return normal;
  const account=socket?.user?.id,initialLid=socket?.user?.lid,own=ownAddress.exec(account);
  if(!own||own[1]===phone||typeof socket?.onWhatsApp!=='function'||typeof socket?.getUSyncDevices!=='function'||!caches.has(deviceCache))
    throw fail('account_unconfirmed');
  let ownLid=typeof initialLid==='string'?lookupLid(initialLid.replace(/:\d{1,5}(?=@lid$)/,'')):null;
  if(initialLid!=null&&!ownLid)throw fail('account_lid_invalid');
  const current=()=>isCurrent()&&socket.user?.id===account&&socket.user?.lid===initialLid;
  const guard=()=>{if(!current())throw fail('scope_changed');};
  const lookup=async number=>{
    try{return await lookupRecipient(socket,number,{isCurrent:current,schedule,cancel});}
    catch{guard();throw fail('registration_unavailable');}
  };
  guard();
  const row=registration(lookupResults===undefined?await lookup(phone):lookupResults,phone);
  guard();
  const inbound=()=>inboundEvidence?.get(phone,account);
  const observed=inbound(),listed=lookupLid(row.lid);
  if((row.lid!=null&&!listed)||observed===false||(listed&&observed&&observed!==listed))throw fail('recipient_mapping_conflict');
  const jid=listed||observed;
  if(!jid||!primaryLid.test(jid))throw fail('recipient_mapping_missing');
  const ownPn=own[1],ownDevice=Number(own[2]);
  if(!ownLid){
    ownLid=lookupLid(registration(await lookup(ownPn),ownPn).lid);guard();
    if(!ownLid)throw fail('account_lid_missing');
  }
  const selfUser=ownLid.split('@')[0],recipientUser=jid.split('@')[0];
  if([ownPn,selfUser].some(user=>user===phone||user===recipientUser))throw fail('identity_overlap');
  if(!Number.isSafeInteger(deviceLookupTimeoutMs)||deviceLookupTimeoutMs<1)throw fail('device_list_invalid');
  let timer,devices;
  try{
    devices=await Promise.race([
      Promise.resolve().then(()=>socket.getUSyncDevices([account,jid],false,true)),
      new Promise((_,reject)=>{timer=schedule(()=>reject(fail('device_lookup_timeout')),deviceLookupTimeoutMs);})
    ]);
  }catch(error){guard();throw errors.has(error)?error:fail('device_lookup_unavailable');}
  finally{cancel(timer);}
  const stillVerified=()=>{guard();const seen=inbound();if(seen===false||(seen&&seen!==jid)||(!listed&&seen!==jid))throw fail('recipient_mapping_changed');};
  stillVerified();
  const snapshot=checkedDevices(devices,{ownPn,selfUser,ownDevice,phone,recipientUser});
  const proof=Object.freeze({jid,phone,kind:'lid'});
  proofs.set(proof,{deviceCache,snapshot,selfUser,stillVerified});
  return proof;
}
export function isVerifiedPilotLid(proof,jid){
  return !!proof&&proofs.has(proof)&&proof.jid===jid&&primaryLid.test(jid);
}
export function withVerifiedPilotDevices(proof,work){
  const verified=proofs.get(proof);
  if(!verified)return work();
  verified.stillVerified();
  return verified.deviceCache.run(verified.snapshot,work,verified.selfUser,verified.stillVerified);
}
