// Baileys 6.7.24 splits its own LID at ":" inside the encrypted relay. A
// primary JID has no device suffix. Use the identity proved for this relay
// or decode the SDK's own stored JID, without changing persisted credentials.
import {readFileSync,writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const pkg=require('@whiskeysockets/baileys/package.json');
if(pkg.version!=='6.7.24')throw Error('Review self LID handling for this Baileys version');
const path=require.resolve('@whiskeysockets/baileys/lib/Socket/messages-send.js');
const original="const jid = jidEncode(isMe && isLid ? authState.creds?.me?.lid.split(':')[0] || user : user, isLid ? 'lid' : 's.whatsapp.net', device);";
const fixed=[
  "const targetUser = isMe && isLid ? (userDevicesCache.getVerifiedSelfLid?.() ?? jidDecode(authState.creds?.me?.lid)?.user) : user;",
  "                    if (!targetUser) throw new Error('Own LID unavailable for encrypted relay');",
  "                    const jid = jidEncode(targetUser, isLid ? 'lid' : 's.whatsapp.net', device);"
].join('\n');
const source=readFileSync(path,'utf8');
if(source.split(fixed).length===2&&!source.includes(original))process.exit(0);
if(source.split(original).length!==2||source.includes(fixed))throw Error('Unexpected Baileys relay source');
writeFileSync(path,source.replace(original,fixed));
