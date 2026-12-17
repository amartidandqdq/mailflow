// Tests de l'instrumentation Rustrak de mailflow-backend.
// Lancement : cd rustrak && npm ci --omit=dev --ignore-scripts && npm test
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  initRustrak,
  scrubEvent,
  hookConsoleError,
  redact,
} from '../rustrak-mailflow.mjs';

function fakeSentry() {
  const calls = { init: [], captured: [] };
  const integration = (name) => () => ({ name });
  return {
    calls,
    init: (opts) => calls.init.push(opts),
    onUncaughtExceptionIntegration: integration('OnUncaughtException'),
    linkedErrorsIntegration: integration('LinkedErrors'),
    dedupeIntegration: integration('Dedupe'),
    withScope: (fn) => fn({ setTag: () => {} }),
    captureException: (err) => calls.captured.push(err),
  };
}

function fakeConsole() {
  const lines = [];
  return { lines, error: (...args) => lines.push(args) };
}

test('init est un no-op sans DSN et ne charge pas le SDK', async () => {
  let loaded = false;
  const ok = await initRustrak({ env: { RUSTRAK_DSN: '' }, load: async () => { loaded = true; }, consoleObj: fakeConsole() });
  assert.equal(ok, false);
  assert.equal(loaded, false);
});

test('init ne leve jamais, meme si le SDK est introuvable', async () => {
  const ok = await initRustrak({
    env: { RUSTRAK_DSN: 'http://k@rustrak:8080/13' },
    load: async () => { throw new Error('Cannot find package @sentry/node'); },
    consoleObj: fakeConsole(),
  });
  assert.equal(ok, false);
});

test('options de confidentialite : erreurs seulement, aucune donnee par defaut', async () => {
  const S = fakeSentry();
  const ok = await initRustrak({ env: { RUSTRAK_DSN: 'http://k@rustrak:8080/13' }, load: async () => S, consoleObj: fakeConsole() });
  assert.equal(ok, true);
  const o = S.calls.init[0];
  assert.equal(o.dsn, 'http://k@rustrak:8080/13');
  assert.equal(o.sendDefaultPii, undefined);
  assert.equal(o.tracesSampleRate, undefined);
  assert.equal(o.maxBreadcrumbs, 0);
  assert.equal(o.sendClientReports, false);
  assert.equal(o.defaultIntegrations, false);
  assert.equal(o.enableOpenTelemetrySetup, false);
  assert.equal(o.enableRuntimeChannelInjection, false);
  assert.equal(o.skipOpenTelemetrySetup, undefined);
  assert.equal(o.registerEsmLoaderHooks, undefined);
  assert.equal(o.beforeSendTransaction, undefined);
  assert.equal(o.beforeSendSpan({ type: 'span' }), null);
  assert.deepEqual(o.dataCollection, {
    userInfo: false,
    cookies: false,
    httpHeaders: false,
    httpBodies: [],
    urlQueryParams: false,
    graphQL: { document: false, variables: false },
    genAI: { inputs: false, outputs: false },
    mcp: { inputs: false, outputs: false },
    databaseQueryData: false,
    queues: false,
    stackFrameVariables: false,
    frameContextLines: 0,
  });
  assert.deepEqual(o.integrations.map((i) => i.name).sort(), ['Dedupe', 'LinkedErrors', 'OnUncaughtException']);
});

test('hook console.error : capture les erreurs de route et rejets non geres, toujours transmis', async () => {
  const S = fakeSentry();
  const c = fakeConsole();
  await initRustrak({ env: { RUSTRAK_DSN: 'http://k@rustrak:8080/13' }, load: async () => S, consoleObj: c });
  const e1 = new Error('db down');
  const e2 = new Error('rejet');
  c.error('Unhandled route error:', e1);
  c.error('Unhandled promise rejection:', e2);
  c.error('Backfill a***@outlook.com: autre chose', new Error('pas capture'));
  assert.equal(c.lines.length, 3, 'chaque appel est transmis au console.error d origine');
  assert.deepEqual(S.calls.captured, [e1, e2]);
});

test('hook console.error : fail-open si la capture echoue, et idempotent', () => {
  const c = fakeConsole();
  hookConsoleError(c, () => { throw new Error('boom'); });
  const once = c.error;
  hookConsoleError(c, () => {});
  assert.equal(c.error, once);
  c.error('Unhandled route error:', new Error('x'));
  assert.equal(c.lines.length, 1);
});

test('erreurs IMAP/DNS bruyantes ignorees', () => {
  const event = (value) => ({ exception: { values: [{ type: 'Error', value }] } });
  const withCode = (message, code) => Object.assign(new Error(message), { code });
  const dropped = [
    [event('getaddrinfo ENOTFOUND imap.example.com'), withCode('getaddrinfo ENOTFOUND imap.example.com', 'ENOTFOUND')],
    [event('x'), withCode('x', 'EAI_AGAIN')],
    [event('write failed'), withCode('write failed', 'EPIPE')],
    [event('Connection not available'), new Error('Connection not available')],
    [event('read ECONNRESET'), undefined],
    [event('write EPIPE'), undefined],
    [event('request aborted'), withCode('request aborted', 'ECONNABORTED')],
    [event('request aborted'), undefined],
  ];
  for (const [ev, err] of dropped) {
    assert.equal(scrubEvent(ev, { originalException: err }), null, ev.exception.values[0].value);
  }
  const real = new Error('relation "messages" does not exist');
  assert.notEqual(scrubEvent(event(real.message), { originalException: real }), null);
});

test('redact : adresses, jetons, requetes', () => {
  const s = redact('send to jean.dupont@exemple.ch Bearer abc.def https://h/x?token=zz /bot123:AAA/ ' + 'a'.repeat(40));
  assert.doesNotMatch(s, /jean\.dupont|abc\.def|token=zz|123:AAA|aaaaaaaaaaaaaaaa/);
});

test('scrubEvent retire requete, breadcrumbs, extra, user, variables et contenu de mail', () => {
  const ev = {
    message: 'Mail de alice@ex.com: Objet confidentiel',
    request: { url: 'https://mailflow/api/mail?q=1', headers: { cookie: 'connect.sid=s', authorization: 'Bearer t' }, data: 'corps' },
    breadcrumbs: [{ message: 'IMAP alice@ex.com' }],
    extra: { body: 'texte du mail' },
    user: { email: 'alice@ex.com', ip_address: '1.2.3.4' },
    server_name: 'host',
    tags: { source: 'route', subject: 'Objet confidentiel' },
    contexts: { runtime: { name: 'node', version: 'v22' }, imap: { user: 'alice@ex.com' } },
    exception: { values: [{
      type: 'Error',
      value: 'Invalid recipient bob@ex.org with token ' + 'x'.repeat(40),
      stacktrace: { frames: [{ filename: '/app/src/x.js', function: 'f', lineno: 1, vars: { pw: 'p' }, context_line: 'const pw = "p"', pre_context: ['a'], post_context: ['b'] }] },
    }] },
  };
  const out = scrubEvent(ev, {});
  const dump = JSON.stringify(out);
  for (const leak of ['alice@ex.com', 'bob@ex.org', 'connect.sid', 'Bearer t', 'corps', 'texte du mail', '1.2.3.4', 'Objet confidentiel', 'const pw', '"pw"', 'xxxxxxxxxxxxxxxx', 'q=1']) {
    assert.ok(!dump.includes(leak), `fuite: ${leak}`);
  }
  assert.equal(out.exception.values[0].type, 'Error');
  assert.equal(out.exception.values[0].stacktrace.frames[0].function, 'f');
  assert.deepEqual(out.tags, { source: 'route' });
  assert.deepEqual(out.contexts, { runtime: { name: 'node', version: 'v22' } });
});

test('scrubEvent ne leve jamais : un objet qui leve fait abandonner l evenement', () => {
  const throwing = { get code() { throw new Error('x'); } };
  assert.equal(scrubEvent({ exception: { values: [] } }, { originalException: throwing }), null);
  assert.equal(scrubEvent({ get exception() { throw new Error('x'); } }, {}), null);
});

test('bout en bout avec le vrai @sentry/node : l evenement envoye est nettoye', async () => {
  const Sentry = await import('@sentry/node');
  const sent = [];
  const transport = (options) => Sentry.createTransport(options, async (req) => {
    sent.push(String(req.body));
    return { statusCode: 200 };
  });
  const c = fakeConsole();
  const ok = await initRustrak({
    env: { RUSTRAK_DSN: 'http://k@127.0.0.1:9/13' },
    load: async () => ({ ...Sentry, init: (options) => Sentry.init({ ...options, transport }) }),
    consoleObj: c,
  });
  assert.equal(ok, true);
  c.error('Unhandled route error:', Object.assign(new Error('read ECONNRESET'), { code: 'ECONNRESET' }));
  c.error('Unhandled route error:', new Error('boom pour carol@ex.com'));
  await Sentry.flush(2000);
  assert.equal(sent.length, 1);
  assert.match(sent[0], /boom pour <email>/);
  assert.doesNotMatch(sent[0], /carol@ex\.com/);
  await Sentry.close(100);
});
