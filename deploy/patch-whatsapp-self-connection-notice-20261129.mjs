// Apply only reviewed anchors to the exact immutable production bridge.
import {readFileSync,writeFileSync} from 'node:fs';
const edits={
  "/srv/qr/src/connection-alert.mjs": [
    [
      "export const CONNECTION_CONFIRMATION_TEXT =\n  \"🎉 Dispositivo Conectado com Sucesso\\n\\n\" +\n  \"O Orion foi conectado ao seu WhatsApp! ✅\\n\\n\" +\n  \"Você já pode acompanhar o estado da conexão e testar as conversas no painel. \" +\n  \"Se o WhatsApp desconectar temporariamente, o Orion tentará se reconectar automaticamente.\\n\\n\" +\n  \"Esta é uma mensagem de confirmação enviada pelo dispositivo vinculado.\";",
      "export const CONNECTION_CONFIRMATION_TEXT = \"🎉 Orion Conectado com Sucesso\";"
    ]
  ],
  "/srv/qr/src/channel-manager.mjs": [
    [
      "notifySelf:!c.device&&!c.resumeOnly&&!c.legacyTransport&&process.env.ORION_NOTIFY_SELF_ON_LINK!=='0',",
      "notifySelf:!c.resumeOnly&&!c.legacyTransport&&process.env.ORION_NOTIFY_SELF_ON_LINK!=='0',"
    ]
  ],
  "/srv/qr/src/channel-session.mjs": [
    [
      "const notifyNewLink=context.notifySelf===true&&context.resumeOnly!==true&&newLinkNotice.pending===true;",
      "const notifyNewLink=context.notifySelf===true&&newLinkNotice.pending===true;"
    ],
    [
      "if(deviceRuntime){void deviceRuntime.onConnected().catch(()=>{});return;}\n          if(assistantIngress)void replayAssistantIngress();",
      "if(deviceRuntime)void deviceRuntime.onConnected().catch(()=>{});\n          else if(assistantIngress)void replayAssistantIngress();"
    ],
    [
      "await queue;await guarded();newLinkNotice.pending=false;\n              await sendConnectionNoticeOnce({authDir:path.join(context.directory,'auth'),client,isCurrent:current,",
      "await queue;await guarded();\n              const result=await sendConnectionNoticeOnce({authDir:path.join(context.directory,'auth'),client,isCurrent:()=>current()&&state==='connected',"
    ],
    [
      "const phone=normalizeFromJid(jid),ownCurrent=()=>current()&&normalizeFromJid(client.user?.id)===phone;",
      "const phone=normalizeFromJid(jid),ownCurrent=()=>current()&&state==='connected'&&normalizeFromJid(client.user?.id)===phone;"
    ],
    [
      "relay:async(to,body,options)=>{await guarded();return client.relayMessage(to,body,options);}});\n                  });\n                }});\n            }catch{/* Preserve the receipt; never retry an ambiguous notice. */}",
      "relay:async(to,body,options)=>{await guarded();if(!ownCurrent())throw Error('connection_notice_revoked');return client.relayMessage(to,body,options);}});\n                  });\n                }});\n              if(current()&&['sent','already_attempted','delivery_uncertain'].includes(result.state))newLinkNotice.pending=false;\n              console.info(JSON.stringify({component:'orion-connection-notice',state:result.state}));\n            }catch{console.warn(JSON.stringify({component:'orion-connection-notice',state:'unavailable'}));}"
    ]
  ],
  "/srv/qr/src/server.mjs": [
    [
      "connectionNotice:process.env.ORION_NOTIFY_SELF_ON_LINK===\"1\" ? noticeState(authDir) : \"disabled\",",
      "connectionNotice:process.env.ORION_NOTIFY_SELF_ON_LINK!==\"0\" ? noticeState(authDir) : \"disabled\","
    ],
    [
      "if(notifyNewLink && process.env.ORION_NOTIFY_SELF_ON_LINK===\"1\" && notifiedGeneration!==mine){",
      "if(notifyNewLink && process.env.ORION_NOTIFY_SELF_ON_LINK!==\"0\" && notifiedGeneration!==mine){"
    ],
    [
      "            if(newLinkNoticeAuthDir===authDir)newLinkNoticeAuthDir=null;\n            const result=await sendConnectionNoticeOnce({",
      "            const noticeAuthDir=authDir;\n            const result=await sendConnectionNoticeOnce({"
    ],
    [
      "            console.info(\"Orion QR: confirmação para a própria conta: \"+result.state);",
      "            if(mine===generation&&newLinkNoticeAuthDir===noticeAuthDir&&['sent','already_attempted','delivery_uncertain'].includes(result.state))newLinkNoticeAuthDir=null;\n            console.info(\"Orion QR: confirmação para a própria conta: \"+result.state);"
    ],
    [
      "classifyPairedAuth(state.creds,{Curve,proto})==='unlinked'&&process.env.ORION_NOTIFY_SELF_ON_LINK===\"1\"",
      "classifyPairedAuth(state.creds,{Curve,proto})==='unlinked'&&process.env.ORION_NOTIFY_SELF_ON_LINK!==\"0\""
    ]
  ]
};
for(const [file,pairs] of Object.entries(edits)){
 let source=readFileSync(file,'utf8');
 for(const [before,after] of pairs){if(source.split(before).length!==2)throw Error('Unexpected production source anchor: '+file+' '+before.slice(0,80));source=source.replace(before,after);}
 writeFileSync(file,source);
}
