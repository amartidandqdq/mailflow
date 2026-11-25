// Instrumentation Rustrak de mailflow-backend (code tiers, sans fork) : erreurs seulement.
//
// - Charge par NODE_OPTIONS=--import /opt/rustrak/instrument.mjs (dossier monte en lecture seule).
// - No-op si RUSTRAK_DSN est vide ; ne leve jamais (fail-open), meme si @sentry/node est absent.
// - Aucune integration par defaut (pas d'HTTP, pas d'OpenTelemetry, pas de breadcrumbs, pas de traces).
// - Captures : exceptions non attrapees, et les deux console.error du backend qui signalent une erreur
//   de route Express ("Unhandled route error:") ou un rejet non gere ("Unhandled promise rejection:").
// - beforeSend : erreurs IMAP/DNS bruyantes ignorees ; requete, en-tetes, cookies, breadcrumbs, extra,
//   user, variables et contexte source retires ; adresses mail et jetons masques dans les textes.

const MARKERS = new Map([
  ['Unhandled route error:', 'route'],
  ['Unhandled promise rejection:', 'unhandled_rejection'],
]);

const NOISY_CODES = new Set([
  'ENOTFOUND', 'EAI_AGAIN', 'ECONNRESET', 'ETIMEDOUT', 'ECONNREFUSED', 'EHOSTUNREACH',
  'ENETUNREACH', 'EPIPE', 'ETIMEOUT', 'ESOCKET', 'ECONNECTION', 'NoConnection', 'ClosedAfterConnectTLS',
]);
const NOISY_RX = [
  /\bgetaddrinfo\b/i,
  /Connection not available/i,
  /socket hang up/i,
  /Socket timeout/i,
  /Unexpected close/i,
  /\bE(?:NOTFOUND|AI_AGAIN|CONNRESET|TIMEDOUT|CONNREFUSED|HOSTUNREACH|NETUNREACH)\b/,
];

const ALLOWED_TAGS = new Set(['source']);
const FRAME_KEYS = ['filename', 'abs_path', 'function', 'module', 'lineno', 'colno', 'in_app'];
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

export function isNoisy(err) {
  try {
    if (!err) return false;
    const code = typeof err === 'object' ? err.code : undefined;
    if (typeof code === 'string' && NOISY_CODES.has(code)) return true;
    const text = typeof err === 'string' ? err : `${err.message ?? ''}`;
    return NOISY_RX.some((rx) => rx.test(text));
  } catch {
    return false;
  }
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
    out.stacktrace = { frames: v.stacktrace.frames.map(scrubFrame).filter(Boolean) };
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
    for (const k of ['event_id', 'timestamp', 'level', 'platform', 'sdk', 'release', 'environment', 'fingerprint', 'type']) {
      if (k in event) out[k] = event[k];
    }
    // Un message libre peut contenir un objet ou un extrait de mail : jamais transmis.
    if (event.message !== undefined) out.message = '[redacted]';
    if (event.tags && typeof event.tags === 'object') {
      out.tags = Object.fromEntries(Object.entries(event.tags).filter(([k]) => ALLOWED_TAGS.has(k)));
    }
    if (values.length) out.exception = { values: values.map(scrubExceptionValue).filter(Boolean) };
    const rt = event.contexts && event.contexts.runtime;
    if (rt && typeof rt === 'object') out.contexts = { runtime: { name: rt.name, version: rt.version } };
    return out;
  } catch {
    return null;
  }
}

export function hookConsoleError(consoleObj, capture) {
  if (!consoleObj || consoleObj[HOOKED]) return false;
  const original = consoleObj.error;
  consoleObj.error = function rustrakConsoleError(...args) {
    const result = original.apply(this, args);
    try {
      const source = typeof args[0] === 'string' ? MARKERS.get(args[0]) : undefined;
      if (source) capture(args[1], source);
    } catch {
      // fail-open : jamais d'erreur vers l'application
    }
    return result;
  };
  consoleObj[HOOKED] = true;
  return true;
}

export async function initRustrak({
  env = process.env,
  load = () => import('@sentry/node'),
  consoleObj = console,
  extraOptions = {},
} = {}) {
  try {
    const dsn = `${env.RUSTRAK_DSN ?? ''}`.trim();
    if (!dsn) return false;
    const Sentry = await load();
    Sentry.init({
      dsn,
      environment: env.RUSTRAK_ENVIRONMENT || 'production',
      release: env.RUSTRAK_RELEASE || undefined,
      sendDefaultPii: false,
      tracesSampleRate: 0,
      maxBreadcrumbs: 0,
      sendClientReports: false,
      defaultIntegrations: false,
      skipOpenTelemetrySetup: true,
      registerEsmLoaderHooks: false,
      integrations: [
        Sentry.onUncaughtExceptionIntegration(),
        Sentry.linkedErrorsIntegration(),
        Sentry.dedupeIntegration(),
      ],
      beforeSend: scrubEvent,
      beforeSendTransaction: () => null,
      ...extraOptions,
    });
    hookConsoleError(consoleObj, (err, source) => {
      if (isNoisy(err)) return;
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
