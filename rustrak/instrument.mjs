// Point d'entree charge par NODE_OPTIONS=--import /opt/rustrak/instrument.mjs (voir compose.rustrak.yaml).
// Ne leve jamais : sans DSN ou sans @sentry/node, le backend demarre exactement comme avant.
try {
  const { initRustrak } = await import('./rustrak-mailflow.mjs');
  await initRustrak();
} catch {
  // fail-open
}
