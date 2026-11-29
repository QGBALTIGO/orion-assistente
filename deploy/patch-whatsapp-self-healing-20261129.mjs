// Apply reviewed source changes only over the preceding immutable release.
import {readFileSync,writeFileSync} from 'node:fs';
const file='/srv/qr/src/channel-manager.mjs';
const edits=[
  [
    "  function retire(c){\n    if(c.stopped)return;\n    c.stopped=true;c.generation++;",
    "  function managedResumeIntent(c){\n    if(!c.device)return false;\n    try{return resumeStore?.list().some(row=>row.id===c.id&&row.key===c.key&&row.tenant===c.tenant&&\n      row.device_id===c.device.id&&row.generation===c.device.generation&&row.device_proxy_fingerprint===proxyFingerprint(c.device))===true;}\n    catch{return false;}\n  }\n  function retire(c){\n    if(c.stopped)return;\n    c.stopped=true;c.generation++;c.cancelOpenWatch?.();"
  ],
  [
    "      let remembered=false;\n      try{remembered=resumeStore?.list().some(row=>row.id===c.id&&row.key===c.key&&row.tenant===c.tenant&&\n        row.device_id===c.device.id&&row.generation===c.device.generation&&row.device_proxy_fingerprint===proxyFingerprint(c.device))===true;}catch{}\n      if(remembered)",
    "      if(managedResumeIntent(c))"
  ],
  [
    "[null,408,428,503].includes(policy.code)",
    "[null,408,428,503,515].includes(policy.code)"
  ],
  [
    "    const health=c.health;try{c.session?.close();}catch{}c.health=health;c.session=null;c.generation++;",
    "    const health=c.health;try{c.session?.close();}catch{}c.health=health;c.session=null;c.generation++;c.cancelOpenWatch?.();"
  ],
  [
    "    try{\n      const session=await createSession({channelId:c.id,tenantId:c.tenant,owner,fence:c.fence,",
    "    // A previously authorized managed device can stall before its socket opens.\n    // Bound construction AND handshake; never create new auth during a restore.\n    const restoreOnly=c.resumeOnly||managedResumeIntent(c);\n    let opening=true,opened=false,rejectOpen,openDeadline;\n    const clearOpenWatch=()=>{if(c.openWatchGeneration!==generation)return;\n      cancel(c.openWatch);c.openWatch=null;c.openWatchGeneration=null;c.cancelOpenWatch=null;};\n    if(c.device&&restoreOnly){\n      openDeadline=new Promise((_,reject)=>{rejectOpen=reject;});openDeadline.catch(()=>{});\n      c.openWatchGeneration=generation;\n      c.cancelOpenWatch=()=>{clearOpenWatch();if(opening)rejectOpen(Error('channel_socket_replaced'));};\n      c.openWatch=timer(()=>{\n        if(!isCurrent()){clearOpenWatch();if(opening)rejectOpen(Error('channel_socket_replaced'));return;}\n        if(!opening&&(opened||c.session?.status?.()==='connected')){clearOpenWatch();return;}\n        console.warn(JSON.stringify({component:'orion-channel-recovery',event:'open_deadline_exceeded',channel_id:c.id,tenant_id:c.tenant,fence:c.fence}));\n        if(opening)rejectOpen(Error('channel_open_timeout'));\n        else disconnected(c,generation,{...disconnectPolicy(408),reason:'network_timeout'});\n      },90000);\n    }\n    try{\n      const creating=Promise.resolve().then(()=>createSession({channelId:c.id,tenantId:c.tenant,owner,fence:c.fence,"
  ],
  [
    "retryCounterCache:c.retryCounterCache||(c.retryCounterCache=makeBoundedCache({max:10000,ttlMs:600000})),resumeOnly:c.resumeOnly,",
    "retryCounterCache:c.retryCounterCache||(c.retryCounterCache=makeBoundedCache({max:10000,ttlMs:600000})),resumeOnly:restoreOnly,"
  ],
  [
    "        onConnected:()=>{if(!isCurrent())return;\n          resumeStore?.remember",
    "        onConnected:()=>{if(!isCurrent())return;\n          opened=true;if(!opening)clearOpenWatch();\n          resumeStore?.remember"
  ],
  [
    "        }});\n      if(!isCurrent()){session?.close();throw Error('channel_lease_lost');}\n      c.session=session;\n    }catch(error){\n      if(error?.message==='channel_auth_unavailable'){resumeStore?.forget(c.id,c.key);retire(c);}\n      else disconnected(c,generation,'error');throw error;}",
    "        }})).then(session=>{\n          if(!isCurrent()){session?.close();throw Error('channel_lease_lost');}\n          return session;\n        });\n      const session=await (openDeadline?Promise.race([creating,openDeadline]):creating);\n      opening=false;\n      if(!isCurrent()){session?.close();throw Error('channel_lease_lost');}\n      c.session=session;\n      if(opened||session?.status?.()==='connected')clearOpenWatch();\n    }catch(error){\n      opening=false;clearOpenWatch();\n      if(!isCurrent())throw error;\n      if(error?.message==='channel_auth_unavailable'){resumeStore?.forget(c.id,c.key);retire(c);}\n      else disconnected(c,generation,error?.message==='channel_open_timeout'?{...disconnectPolicy(408),reason:'network_timeout'}:'error');throw error;}"
  ],
  [
    "          if(contexts.has(row.id))continue;",
    "          if(contexts.has(row.id)||deviceControls.has(row.id)||stopping.has(row.id))continue;"
  ],
  [
    "          catch(error){if([401,403,404,423].includes(error?.status)||\n            ['channel_auth_unavailable','resume_tenant_changed','resume_device_changed'].includes(error?.message))resumeStore.forget(row.id,row.key);}",
    "          catch(error){const terminal=[401,403,404,423].includes(error?.status)||\n            ['channel_auth_unavailable','resume_tenant_changed','resume_device_changed'].includes(error?.message);\n            console.warn(JSON.stringify({component:'orion-channel-recovery',event:terminal?'resume_blocked':'resume_retry',channel_id:row.id,tenant_id:row.tenant,\n              http_status:Number.isInteger(error?.status)?error.status:null}));\n            if(terminal)resumeStore.forget(row.id,row.key);}"
  ]
];
let source=readFileSync(file,'utf8');
for(const [before,after] of edits){
 if(source.split(before).length!==2)throw Error('Unexpected channel manager source anchor');
 source=source.replace(before,after);
}
writeFileSync(file,source);
