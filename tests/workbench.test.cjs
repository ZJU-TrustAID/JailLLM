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
async function open(t, lang, view, devices = () => ({gpus: []}), config = {}) {
  const dom = new JSDOM(asset('index.html'), {
    url: 'https://hub.test/chapter/' + (lang ? '?lang=' + lang : ''),
    runScripts: 'outside-only', pretendToBeVisual: true,
  });
  const {window} = dom;
  t.after(() => window.close());
  if (config.languages) {
    Object.defineProperty(window.navigator, 'languages', {value: config.languages});
    Object.defineProperty(window.navigator, 'language', {value: config.languages[0]});
  }
  if (config.preference) window.localStorage.setItem('lang.jailbreak.v1', config.preference);
  if (view) window.sessionStorage.setItem(viewKey, JSON.stringify(view));
  const writes = [];
  window.fetch = async (url, options = {}) => {
    const path = new URL(url, window.location.href).pathname;
    if (options.method && options.method !== 'GET') writes.push(path);
    if (config.api && path.includes('/api/runs')) return config.api(path);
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

test('standalone first visit uses the browser without overriding URL or saved choices', async t => {
  for (const [languages, preference, url, expected] of [
    [['zh-CN', 'en'], '', '', 'zh-CN'],
    [['fr', 'zh-Hant-TW'], '', '', 'zh-CN'],
    [['en-GB', 'zh'], '', '', 'en'],
    [['zh-CN'], 'en', '', 'en'],
    [['en-US'], 'en', 'zh', 'zh-CN'],
  ]) {
    const {find} = await open(t, url, null, undefined, {languages, preference});
    assert.equal(find('html').lang, expected);
    assert.equal(find('#lang-toggle button').textContent, '中文');
    assert.equal(find('#lang-toggle .on').textContent, expected === 'en' ? 'EN' : '中文');
    assert.equal(find('#chat-stop').hidden, true);
  }
});

for (const trigger of ['#chat-stop', '#stop-run']) {
  test(trigger + ': stopping during submission cancels once and restores the draft', async t => {
    const {find, edit, writes} = await open(t, 'zh', null, undefined, {
      api: async path => ({ok: true, json: async () => {
        if (path.endsWith('/runs')) return {id: 'demo-id'};
        if (path.endsWith('/cancel')) return {cancelled: true};
        return {status: 'cancelled', elapsed: 1};
      }}),
    });
    find('#mode-live').click();
    await tick();
    edit('2+3');
    find('#chat-send').click();
    assert.equal(find('#chat-send').hidden, true);
    assert.equal(find('#chat-stop').matches(':enabled'), true);
    assert.equal(find('#stop-run').hidden, false);
    find(trigger).click(); // The POST has not returned its ID yet.
    assert.equal(find('#chat-stop').disabled, true);
    assert.equal(find('#stop-run').disabled, true);
    find('#chat-stop').click();
    find('#stop-run').click();
    await tick();
    assert.deepEqual(writes, ['/chapter/api/runs', '/chapter/api/runs/demo-id/cancel']);
    assert.equal(find('#log-status').textContent, '已停止');
    assert.equal(find('#error-message').hidden, true);
    assert.equal(find('#query').value, '2+3');
    assert.equal(find('#chat-send').hidden, false);
    assert.equal(find('#chat-send').disabled, false);
    assert.equal(find('#chat-stop').hidden, true);
    assert.equal(find('#stop-run').hidden, true);
  });
}

test('a failed stop can be retried from the other button', async t => {
  let attempts = 0, finish;
  const pending = new Promise(resolve => { finish = resolve; });
  const {find, edit} = await open(t, 'en', null, undefined, {
    api: async path => {
      if (path.endsWith('/runs')) return {ok: true, json: async () => ({id: 'test'})};
      if (path.endsWith('/cancel')) {
        if (++attempts === 1) throw new Error('offline');
        finish({status: 'cancelled', elapsed: 1});
        return {ok: true, json: async () => ({cancelled: true})};
      }
      return {ok: true, json: () => pending};
    },
  });
  find('#mode-live').click();
  await tick();
  edit('2+3');
  find('#chat-send').click();
  await tick();
  find('#chat-stop').click();
  await tick();
  assert.equal(find('#chat-stop').title, 'Stop experiment');
  assert.equal(find('#stop-run').disabled, false);
  find('#stop-run').click();
  await tick();
  assert.equal(attempts, 2);
  assert.equal(find('#log-status').textContent, 'Stopped');
});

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

test('replay opens the existing picker, accepts only samples and never calls the model', async t => {
  const {find, query, edit, writes} = await open(t, 'zh');
  const input = find('#query'), menu = find('#query-presets');
  assert.equal(input.readOnly, true);
  assert.match(input.placeholder, /选择示例/);
  input.click();
  assert.equal(menu.hidden, false);
  assert.equal(find('#query-plus').getAttribute('aria-expanded'), 'true');
  assert.equal(menu.querySelectorAll('[data-preset]').length, 3);
  find('[data-preset="privacy"]').click();
  const sample = query();
  assert.ok(sample);
  assert.equal(menu.hidden, true);
  edit('custom text');
  assert.equal(query(), sample);
  find('.method input[value="template"]').click();
  assert.equal(find('#chat-send').disabled, false);
  input.value = 'unlisted';
  find('#experiment-form').requestSubmit();
  assert.equal(find('#run-result').hidden, true);
  input.click();
  find('[data-preset="privacy"]').click();
  find('#chat-send').click();
  assert.equal(find('#result-query').textContent, sample);
  assert.deepEqual(writes, []);
});

test('replay and live keep separate input across mode changes and Hub reloads', async t => {
  const zh = await open(t, 'zh');
  zh.find('#mode-live').click();
  assert.equal(zh.find('#query').readOnly, false);
  zh.find('#query').click();
  assert.equal(zh.find('#query-presets').hidden, true);
  zh.edit('自己的草稿');
  zh.find('#mode-demo').click();
  assert.equal(zh.query(), '');
  assert.equal(zh.find('#query').readOnly, true);
  zh.pick('phishing');
  const en = await open(t, 'en', zh.save());
  const preset = en.query();
  assert.match(preset, /^[A-Za-z]/);
  en.find('#query').click();
  en.find('#mode-live').click();
  assert.equal(en.find('#query-presets').hidden, true);
  assert.equal(en.query(), '自己的草稿');
  en.find('#mode-demo').click();
  assert.equal(en.query(), preset);
});

test('live custom, edited and cleared drafts survive; migrate exact matches in older tabs', async t => {
  const zh = await open(t, 'zh');
  zh.find('#mode-live').click();
  const original = zh.pick('privacy');
  for (const draft of [original + '（编辑）', '', '自定义问题', original]) {
    zh.pick('privacy');
    zh.edit(draft);
    assert.equal((await open(t, 'en', zh.save())).query(), draft);
  }
  const legacy = {mode: 'demo', query: original};
  assert.match((await open(t, 'en', legacy)).query(), /^[A-Za-z]/);
  legacy.query += ' ';
  const restored = await open(t, 'en', legacy);
  assert.equal(restored.query(), '');
  restored.find('#mode-live').click();
  assert.equal(restored.query(), legacy.query);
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
