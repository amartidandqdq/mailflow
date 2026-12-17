// Instrumentation Rustrak de mailflow-backend (code tiers, sans fork) : erreurs seulement.
//
// - Ne leve jamais (fail-open) : le backend doit demarrer meme sans DSN ni @sentry/node.
// - MARKERS : les deux console.error du backend qui signalent une erreur de route Express
//   et un rejet non gere ; le backend les journalise sans les relancer.

const MARKERS = new Map([
  ['Unhandled route error:', 'route'],
  ['Unhandled promise rejection:', 'unhandled_rejection'],
]);

const NOISY_CODES = new Set([
  'ENOTFOUND', 'EAI_AGAIN', 'ECONNRESET', 'ETIMEDOUT', 'ECONNREFUSED', 'EHOSTUNREACH',
  'ENETUNREACH', 'EPIPE', 'ETIMEOUT', 'ESOCKET', 'ECONNECTION', 'NoConnection', 'ClosedAfterConnectTLS',
  'ECONNABORTED',
]);
const NOISY_MSG_RX = /\bgetaddrinfo\b|Connection not available|socket hang up|Socket timeout|Unexpected close|\brequest aborted\b/i;
const NOISY_CODE_RX = new RegExp(`\\b(?:${[...NOISY_CODES].join('|')})\\b`);

const ALLOWED_TAGS = ['source'];
const EVENT_KEYS = ['event_id', 'timestamp', 'level', 'platform', 'sdk', 'release', 'environment', 'fingerprint', 'type'];
const FRAME_KEYS = ['filename', 'abs_path', 'function', 'module', 'lineno', 'colno', 'in_app'];

// SDK 11 : toute la collecte est autorisee par defaut. Tout desactiver explicitement.
const DATA_COLLECTION = {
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
};
const SDK_PRIVACY_OPTIONS = {
  dataCollection: DATA_COLLECTION,
  tracesSampleRate: undefined,
  maxBreadcrumbs: 0,
  sendClientReports: false,
  defaultIntegrations: false,
  enableOpenTelemetrySetup: false,
  enableRuntimeChannelInjection: false,
  beforeSendSpan: () => null,
};
const HOOKED = Symbol.for('rustrak.mailflow.consoleHooked');

const REDACTIONS = [
  [/Bearer\s+\S+/gi, 'Bearer [REDACTED]'],
  [/\/bot\d+:[A-Za-z0-9_-]+/g, '/bot[REDACTED]'],
  [/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g, '<email>'],
  [/([?&])[^\s#]*/g, '$1[REDACTED]'],
  [/[A-Za-z0-9_\-+/=]{32,}/g, '[REDACTED]'],
];

export function redact(value, max = 300) {
  if (typeof value !== 'string') return value;
  let s = value;
  for (const [rx, rep] of REDACTIONS) s = s.replace(rx, rep);
  return s.length > max ? `${s.slice(0, max)}…` : s;
}

function isNoisy(err) {
  if (!err) return false;
  const code = typeof err === 'object' ? err.code : undefined;
  if (typeof code === 'string' && NOISY_CODES.has(code)) return true;
  const text = typeof err === 'string' ? err : `${err.message ?? ''}`;
  return NOISY_MSG_RX.test(text) || NOISY_CODE_RX.test(text);
}

function scrubFrame(frame) {
  if (!frame || typeof frame !== 'object') return null;
  const out = {};
  for (const k of FRAME_KEYS) if (k in frame) out[k] = frame[k];
  return out;
}

function scrubExceptionValue(v) {
  if (!v || typeof v !== 'object') return null;
  const out = { type: typeof v.type === 'string' ? v.type.slice(0, 100) : 'Error', value: redact(v.value) };
  if (v.mechanism && typeof v.mechanism === 'object') {
    out.mechanism = { type: v.mechanism.type, handled: v.mechanism.handled };
  }
  if (v.stacktrace && Array.isArray(v.stacktrace.frames)) {
    const frames = [];
    for (const f of v.stacktrace.frames) {
      const sf = scrubFrame(f);
      if (sf) frames.push(sf);
    }
    out.stacktrace = { frames };
  }
  return out;
}

export function scrubEvent(event, hint) {
  try {
    if (!event || typeof event !== 'object') return null;
    const original = hint && hint.originalException;
    if (isNoisy(original)) return null;
    const values = event.exception && Array.isArray(event.exception.values) ? event.exception.values : [];
    if (values.some((v) => v && isNoisy(`${v.value ?? ''}`))) return null;

    const out = {};
    for (const k of EVENT_KEYS) {
      if (k in event) out[k] = event[k];
    }
    // Un message libre peut contenir un objet ou un extrait de mail : jamais transmis.
    if (event.message !== undefined) out.message = '[redacted]';
    if (event.tags && typeof event.tags === 'object') {
      const tags = {};
      for (const k of ALLOWED_TAGS) {
        if (k in event.tags) tags[k] = event.tags[k];
      }
      out.tags = tags;
    }
    if (values.length) {
      const scrubbed = [];
      for (const v of values) {
        const sv = scrubExceptionValue(v);
        if (sv) scrubbed.push(sv);
      }
      out.exception = { values: scrubbed };
    }
    const rt = event.contexts && event.contexts.runtime;
    if (rt && typeof rt === 'object') out.contexts = { runtime: { name: rt.name, version: rt.version } };
    return out;
  } catch {
    return null;
  }
}

export function hookConsoleError(consoleObj, capture) {
  if (consoleObj[HOOKED]) return;
  const original = consoleObj.error;
  consoleObj.error = function rustrakConsoleError(...args) {
    const result = original.apply(this, args);
    try {
      const source = typeof args[0] === 'string' ? MARKERS.get(args[0]) : undefined;
      if (source) capture(args[1], source);
    } catch {}
    return result;
  };
  consoleObj[HOOKED] = true;
}

export async function initRustrak({
  env = process.env,
  load = () => import('@sentry/node'),
  consoleObj = console,
} = {}) {
  try {
    const dsn = `${env.RUSTRAK_DSN ?? ''}`.trim();
    if (!dsn) return false;
    const Sentry = await load();
    Sentry.init({
      dsn,
      environment: env.RUSTRAK_ENVIRONMENT || 'production',
      release: env.RUSTRAK_RELEASE || undefined,
      ...SDK_PRIVACY_OPTIONS,
      integrations: [
        Sentry.onUncaughtExceptionIntegration(),
        Sentry.linkedErrorsIntegration(),
        Sentry.dedupeIntegration(),
      ],
      beforeSend: scrubEvent,
    });
    hookConsoleError(consoleObj, (err, source) => {
      Sentry.withScope((scope) => {
        scope.setTag('source', source);
        Sentry.captureException(err);
      });
    });
    return true;
  } catch {
    return false;
  }
}
