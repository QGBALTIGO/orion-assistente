/** Data-only envelope for the Delivery device. Source media never becomes a button or command. */
export const MAX_ATTACHMENT_BYTES = 2_000_000;
export const ATTACHMENT_TYPES = ['application/pdf', 'image/jpeg', 'image/png', 'image/webp'];

function coordinate(location) {
  const lat = location?.degreesLatitude, lon = location?.degreesLongitude;
  if (!Object.hasOwn(location ?? {}, 'degreesLatitude') || !Object.hasOwn(location, 'degreesLongitude') ||
      !Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat)>90 || Math.abs(lon)>180) return {};
  return {latitude:lat, longitude:lon};
}

export function deliveryInput(message) {
  if (message?.key?.fromMe !== false) return null;
  let content = message.message;
  for (let i=0; content && i<4; i++) {
    if (content.viewOnceMessage || content.viewOnceMessageV2 || content.viewOnceMessageV2Extension)
      return {type:'view_once'};
    const nested = content.ephemeralMessage?.message ?? content.documentWithCaptionMessage?.message;
    if (!nested) break;
    content = nested;
  }
  if (!content) return null;
  if (content.liveLocationMessage || content.locationMessage?.isLive)
    return {type:'live_location'};
  if (content.locationMessage) return {type:'location', ...coordinate(content.locationMessage)};
  if (content.stickerMessage) return {type:'sticker'};
  if (content.audioMessage) return {type:'audio'};
  const field = content.imageMessage ?? content.documentMessage;
  if (!field) return null;
  const type = content.imageMessage ? 'image' : 'document';
  const mime = String(field.mimetype ?? '').split(';')[0].trim().toLowerCase();
  const bytes = Number(field.fileLength);
  const supported = type==='image' ? ATTACHMENT_TYPES.includes(mime) && mime.startsWith('image/') : mime==='application/pdf';
  const result = {type};
  if (typeof field.caption === 'string' && field.caption.trim() && [...field.caption].length<=400)
    result.caption = field.caption.trim();
  if (!supported) return {...result, status:'unsupported'};
  if (typeof field.fileLength==='boolean' || !Number.isSafeInteger(bytes) || bytes<1) return {...result, status:'unreadable'};
  if (bytes>MAX_ATTACHMENT_BYTES) return {...result, status:'too_large'};
  return {...result, mime, bytes};
}

export async function inspectDeliveryAttachment(message, input, {downloadMediaMessage, client, logger, downloadOptions, inspect, guard}) {
  if (!input || !Object.hasOwn(input,'bytes')) return input;
  const {bytes,mime,...metadata} = input;
  const controller = new AbortController(), parts=[];
  const timer = setTimeout(()=>controller.abort(), 14000);
  let stream, buffer;
  try {
    await guard();
    if (typeof inspect !== 'function') return {...metadata, status:'unavailable'};
    stream = await downloadMediaMessage(message,'stream',{options:{...downloadOptions,signal:controller.signal,timeout:7000,maxRedirects:0}},
      {logger,reuploadRequest:client.updateMediaMessage});
    if (Buffer.isBuffer(stream)) buffer=stream;
    else if (stream?.[Symbol.asyncIterator]) {
      let size=0;
      for await (const chunk of stream) {
        const part=Buffer.isBuffer(chunk)?chunk:Buffer.from(chunk);
        parts.push(part);size+=part.length;
        if (size>bytes || controller.signal.aborted) return {...metadata, status:'unreadable'};
      }
      buffer=Buffer.concat(parts);
    }
    if (!Buffer.isBuffer(buffer) || buffer.length!==bytes || controller.signal.aborted)
      return {...metadata,status:'unreadable'};
    await guard();
    const parsed=await inspect({buffer,mediaType:mime,signal:controller.signal});
    if (!['readable','unreadable','unavailable','too_large','unsupported'].includes(parsed?.status))
      return {...metadata,status:'unreadable'};
    const subjects=['receipt','scheduled_receipt','unsettled_receipt','product','address','unknown'];
    if(parsed.status!=='readable')return {...metadata,status:parsed.status};
    const receipt={};
    if(['receipt','scheduled_receipt','unsettled_receipt'].includes(parsed.subject)){
      if(Number.isSafeInteger(parsed.amount_cents)&&parsed.amount_cents>0&&parsed.amount_cents<=99_999_999_999)receipt.amount_cents=parsed.amount_cents;
      if(typeof parsed.payment_date==='string'&&/^20[0-9]{2}-[01][0-9]-[0-3][0-9]$/.test(parsed.payment_date))receipt.payment_date=parsed.payment_date;
      if(typeof parsed.payment_time==='string'&&/^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(parsed.payment_time))receipt.payment_time=parsed.payment_time;
      if(typeof parsed.transfer_digest==='string'&&/^[a-f0-9]{64}$/.test(parsed.transfer_digest))receipt.transfer_digest=parsed.transfer_digest;
    }
    return {...metadata,status:parsed.status,...receipt,...(subjects.includes(parsed.subject)?{subject:parsed.subject}:{}),
      ...(parsed.subject==='product' && ['água','gás','regulador','mangueira'].includes(parsed.product)?{product:parsed.product}:{})};
  } catch {
    return {...metadata,status:'unavailable'};
  } finally {
    clearTimeout(timer);controller.abort();if(Buffer.isBuffer(buffer))buffer.fill(0);
    for(const part of parts)part.fill(0);stream?.destroy?.();
  }
}
