/* Kitagawa PWA — Service Worker (network-first, offline fallback)
   Só guarda a "casca" do app (página, scripts, estilos, imagens e fontes) — nunca dados,
   downloads nem a comunicação do Streamlit (/_stcore/). */
const CACHE = 'kitagawa-v2';
const CASCA = ['document', 'script', 'style', 'image', 'font', 'manifest'];

self.addEventListener('install', () => self.skipWaiting());

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin
      || url.pathname.includes('/_stcore/') || !CASCA.includes(req.destination)) return;
  e.respondWith(
    fetch(req)
      .then(r => {
        if (r.ok) {
          const clone = r.clone();
          caches.open(CACHE).then(c => c.put(req, clone));
        }
        return r;
      })
      .catch(() => caches.match(req))
  );
});
