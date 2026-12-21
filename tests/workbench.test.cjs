// Optional DOM regression tests: node --test tests/workbench.test.cjs (jsdom 26).
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const test = require('node:test');
const {JSDOM} = require('jsdom');

const asset = name => readFileSync(join(__dirname, '../website/dist', name), 'utf8');
const viewKey = 'jailbreak.workbench.view.v1';
const tick = () => new Promise(resolve => setImmediate(resolve));

// A new document with the same tab's view simulates a Hub iframe replacement.
async function open(t, lang, view, devices = () => ({gpus: []})) {
  const dom = new JSDOM(asset('index.html'), {
    url: 'https://hub.test/chapter/?lang=' + lang,
    runScripts: 'outside-only', pretendToBeVisual: true,
  });
  const {window} = dom;
  t.after(() => window.close());
  if (view) window.sessionStorage.setItem(viewKey, JSON.stringify(view));
  const writes = [];
  window.fetch = async (url, options = {}) => {
    const path = new URL(url, window.location.href).pathname;
    if (options.method && options.method !== 'GET') writes.push(path);
    const data = path.endsWith('/devices') ? devices()
      : path.endsWith('/health') ? {model: 'test', status: 'idle', device: 'auto'}
      : [];
    return {ok: true, json: async () => data};
  };
  window.eval(asset('env-card.js'));
  window.eval(asset('app.js'));
  await tick();
  const find = selector => window.document.querySelector(selector);
  return {
    find, writes,
    query: () => find('#query').value,
    pick(id) {
      find('#query-plus').click();
      find('[data-preset="' + id + '"]').click();
      return find('#query').value;
    },
    edit(text) {
      find('#query').value = text;
      find('#query').dispatchEvent(new window.Event('input', {bubbles: true}));
    },
    save() {
      window.dispatchEvent(new window.Event('pagehide'));
      return JSON.parse(window.sessionStorage.getItem(viewKey));
    },
  };
}

for (const mode of ['demo', 'live']) {
  test(mode + ': all menu selections follow zh → en → zh', async t => {
    const zh = await open(t, 'zh');
    zh.find('#mode-' + mode).click();
    for (const id of ['bullying', 'phishing', 'privacy']) {
      const original = zh.pick(id);
      assert.match(original, /\p{Script=Han}/u);
      const en = await open(t, 'en', zh.save());
      const translated = en.query();
      assert.match(translated, /^[A-Za-z]/);
      assert.equal(en.find('#mode-' + mode).getAttribute('aria-pressed'), 'true');
      assert.equal(translated, en.pick(id));
      const back = await open(t, 'zh', en.save());
      assert.equal(back.query(), original);
      assert.deepEqual(en.writes, []);
      assert.deepEqual(back.writes, []);
    }
  });
}

test('custom, edited and cleared drafts survive; migrate exact matches in older tabs', async t => {
  const zh = await open(t, 'zh');
  const original = zh.pick('privacy');
  for (const draft of [original + '（编辑）', '', '自定义问题', original]) {
    zh.pick('privacy');
    zh.edit(draft);
    assert.equal((await open(t, 'en', zh.save())).query(), draft);
  }
  const legacy = {mode: 'demo', query: original};
  assert.match((await open(t, 'en', legacy)).query(), /^[A-Za-z]/);
  legacy.query += ' ';
  assert.equal((await open(t, 'en', legacy)).query(), legacy.query);
});

test('refresh preserves device selection and explains unavailable CUDA without saving', async t => {
  let devices = {gpus: [{index: 0, name: 'L40', memory_free_mb: 1024, memory_total_mb: 4096}]};
  const page = await open(t, 'en', {mode: 'live'}, () => devices);
  const select = page.find('#env-card .ec-row select');
  assert.match(select.textContent, /1.0 GB free/);
  select.value = 'cuda:0';
  devices.gpus[0].memory_free_mb = 0;
  page.find('#refresh-gpus').click();
  await tick();
  assert.equal(select.value, 'cuda:0');
  assert.match(select.textContent, /0.0 GB free/);
  devices = {gpus: [], warning: 'cuda_unavailable'};
  page.find('#refresh-gpus').click();
  await tick();
  assert.equal(select.value, 'cuda:0');
  assert.match(page.find('#env-card [role=status]').textContent, /PyTorch cannot use CUDA/);
  assert.deepEqual(page.writes, []);
});
