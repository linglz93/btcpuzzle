/**
 * BTCPuzzle feedback relay: receives a message from the desktop app and e-mails it to the author.
 *
 * Deploy it under your own Google account (script.google.com). The recipient address is NOT in
 * this file: set it in Project Settings -> Script Properties, so this file can stay public.
 *
 *   FEEDBACK_TO     the address that receives the messages              (required)
 *   FEEDBACK_TOKEN  any long random string; the app must send the same  (recommended)
 *
 * Deploy -> New deployment -> Web app, "Execute as: Me", "Who has access: Anyone".
 * Setup steps: see "Feedback form" in README.md.
 */

var MAX_PER_HOUR = 20;   // all senders together; protects your Gmail quota from spam
var LIMITS = { name: 80, email: 120, phone: 40, message: 3000 };

function doPost(e) {
  var props = PropertiesService.getScriptProperties();
  var to = props.getProperty('FEEDBACK_TO');
  var token = props.getProperty('FEEDBACK_TOKEN') || '';
  if (!to) return reply_({ ok: false, error: 'not configured' });

  var data;
  try {
    data = JSON.parse(e.postData.contents);
  } catch (err) {
    return reply_({ ok: false, error: 'bad request' });
  }
  if (token && data.token !== token) return reply_({ ok: false, error: 'forbidden' });

  var f = {};
  for (var key in LIMITS) f[key] = String(data[key] || '').trim().slice(0, LIMITS[key]);
  var id = String(data.id || '').replace(/[^A-Za-z0-9-]/g, '').slice(0, 40);
  if (!id || !f.name || !f.message || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email)) {
    return reply_({ ok: false, error: 'invalid fields' });
  }

  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var cache = CacheService.getScriptCache();
    var count = Number(cache.get('count') || 0);
    if (count >= MAX_PER_HOUR) return reply_({ ok: false, error: 'busy, try again later' });
    cache.put('count', String(count + 1), 3600);
  } finally {
    lock.releaseLock();
  }

  var body = [
    '留言编号 / Ticket : ' + id,
    '名字 / Name       : ' + f.name,
    'Email             : ' + f.email,
    '电话 / Phone      : ' + (f.phone || '-'),
    '语言 / Language   : ' + String(data.lang || '').slice(0, 5),
    '版本 / App        : ' + String(data.app || '').slice(0, 20),
    '系统 / OS         : ' + String(data.os || '').slice(0, 40),
    '收到 / Received   : ' + new Date().toISOString(),
    '',
    '留言 / Message:',
    f.message,
  ].join('\n');

  MailApp.sendEmail({
    to: to,
    replyTo: f.email,                       // "Reply" in Gmail answers the sender directly
    subject: '[BTCPuzzle] ' + id + ' ' + f.name,
    body: body,
  });
  return reply_({ ok: true, id: id });
}

function reply_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
