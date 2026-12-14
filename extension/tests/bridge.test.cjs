const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
function bridge(data, active = 42, text = '') {
  const context = { console, location: { href: 'https://example.test', hostname: 'example.test' },
    document: { title: 'Fixture', body: { innerText: text } }, setTimeout: fn => fn(),
    chrome: { runtime: { id: 'test', sendMessage: (msg, cb) => cb(data) } }, __ACTIVE_COMMAND__: active };
  context.self = context;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../shared/bridge.js'), 'utf8'), context);
  return context.ApplyBridge;
}
test('lost command ownership closes submit gate', async () => {
  const b = bridge({ok: true, data: { active_command_id: 43, allow_submit: true }});
  const res = await b.heartbeat();
  assert.equal(res.data.allow_submit, false);
  assert.equal(res.data.kill_switch, true);
});
test('owned command retains live gate', async () => {
  const b = bridge({ok: true, data: { active_command_id: 42, allow_submit: true }});
  assert.equal((await b.heartbeat()).data.allow_submit, true);
});
test('API failure closes submit gate', async () => {
  assert.equal((await bridge({ok: false}).heartbeat()).data.allow_submit, false);
});
test('submission requires visible confirmation', async () => {
  assert.equal(await bridge({}, 42, 'Review your application').confirmSubmission(), false);
  assert.equal(await bridge({}, 42, 'Your application was sent').confirmSubmission(), true);
});
test('DOM fill accepts a label that is not a CSS selector', () => {
  const el = { tagName: 'SELECT', labels: [{textContent:'Country?'}], value:'', options:[{text:'Saudi Arabia',value:'SA'}],
    focus(){},dispatchEvent(){},getAttribute(){return null},getBoundingClientRect(){return {width:100,height:20}} };
  const context = {document:{querySelector(){throw new Error('invalid selector')}, querySelectorAll(){return [el]}},
    window:{getComputedStyle(){return {display:'block',visibility:'visible',opacity:'1'}}},Event:class Event{}};
  context.self=context;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../shared/dom.js'),'utf8'),context);
  assert.equal(context.ApplyDom.fill('Country?', 'Saudi Arabia').ok,true);
  assert.equal(el.value,'SA');
  assert.equal(context.ApplyDom.fill('Country?', 'Unknown').ok,false);
});
