// Apply only reviewed, exact anchors to the immutable running image; fail closed if its code differs.
import {readFileSync,writeFileSync} from 'node:fs';
const edits={
  "connection-health.mjs": [
    [
      "lastSampleAt=null,staleSamples=0,syncSamples=0,observedFrames=0",
      "lastSampleAt=null,staleSamples=0,syncSamples=0,syncPendingSince=null,observedFrames=0"
    ],
    [
      "    if(state==='connected'||state==='degraded'){\n      if(socket.isOpen===false)",
      "    if(state==='connected'||state==='degraded'){\n      // Measure the current uninterrupted buffering episode, not socket age.\n      // A completed sync or delayed sampling turn cannot contribute to a later episode.\n      const buffering=isSyncPending()===true;\n      if(!buffering){syncPendingSince=null;syncSamples=0;}\n      else if(syncPendingSince===null||delayed){syncPendingSince=at;syncSamples=0;}\n      if(socket.isOpen===false)"
    ],
    [
      "else if(Number.isFinite(connectedAt)&&at-connectedAt>syncTimeoutMs&&isSyncPending()===true){",
      "else if(buffering&&syncPendingSince!==null&&at-syncPendingSince>syncTimeoutMs){"
    ],
    [
      "state='connecting';reconnectAt=null;action=null;syncSamples=0;record('connecting');",
      "state='connecting';reconnectAt=null;action=null;syncSamples=0;syncPendingSince=null;record('connecting');"
    ],
    [
      "connected(){state='connected';connectedAt=now();lastSampleAt=now();recoveredAt=",
      "connected(){state='connected';connectedAt=now();syncSamples=0;syncPendingSince=isSyncPending()===true?connectedAt:null;lastSampleAt=now();recoveredAt="
    ]
  ],
  "channel-manager.mjs": [
    [
      "    const policy=original?original.retry===false?original:disconnectPolicy(original.code,c.attempts,{random,sessionAttempts:c.sessionRecoveryAttempts}):",
      "    let policy=original?original.retry===false?original:disconnectPolicy(original.code,c.attempts,{random,sessionAttempts:c.sessionRecoveryAttempts}):"
    ],
    [
      "    if(policy.code===500)c.sessionRecoveryAttempts++;\n    c.health=",
      "    // A finite fast retry budget is not permission to discard an already paired,\n    // explicitly remembered subscription device on a transient transport failure.\n    // Slow retries still use the same encrypted intent and fresh broker lease.\n    // Logout, ownership conflicts, auth/storage faults and bad sessions stay terminal.\n    if(policy.reason==='reconnect_exhausted'&&original?.retry!==false&&c.device&&\n        [null,408,428,503].includes(policy.code)){\n      let remembered=false;\n      try{remembered=resumeStore?.list().some(row=>row.id===c.id&&row.key===c.key&&row.tenant===c.tenant&&\n        row.device_id===c.device.id&&row.generation===c.device.generation&&row.device_proxy_fingerprint===proxyFingerprint(c.device))===true;}catch{}\n      if(remembered)policy={...policy,retry:true,reason:original?.reason||'transport_interrupted',action:null,delayMs:Math.round(300000*(.9+.2*random()))};\n    }\n    if(policy.code===500)c.sessionRecoveryAttempts++;\n    c.health="
    ],
    [
      "        onConnectionHealth:value=>{if(isCurrent())c.health=value;},",
      "        onConnectionHealth:value=>{if(!isCurrent())return;c.health=value;\n          // Reset on proven healthy samples BEFORE a later buffer/stale event\n          // changes sync_pending. A brief socket open never resets the budget.\n          if(value?.state==='connected'&&sustainedRecovery(value)){c.attempts=0;c.sessionRecoveryAttempts=0;}\n        },"
    ]
  ]
};
for(const [file,changes] of Object.entries(edits)){
  const path='/srv/qr/src/'+file;
  let source=readFileSync(path,'utf8');
  for(const [before,after] of changes){
    if(source.split(before).length!==2)throw Error('Unexpected source anchor in '+file);
    source=source.replace(before,after);
  }
  writeFileSync(path,source);
}
