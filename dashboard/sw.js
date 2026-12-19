/* Service worker del Dashboard: lo hace instalable y abre la página (mapa + marco de carriles) sin red. Red primero (siempre la última versión); la caché es solo de respaldo.
   Carriles tiene el suyo propio; las teselas y las APIs son de otros orígenes y no se tocan. */
const V='dashboard-v2', BASE=['./','./index.html','./manifest.webmanifest','./vendor/leaflet.js','./vendor/leaflet.css','./icon-192.png','./icon-512.png'];
self.addEventListener('install',e=>{ e.waitUntil(caches.open(V).then(c=>c.addAll(BASE)).then(()=>self.skipWaiting())); });
self.addEventListener('activate',e=>{ e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('dashboard-v')&&k!==V).map(k=>caches.delete(k)))).then(()=>self.clients.claim())); });
self.addEventListener('fetch',e=>{ const r=e.request, u=new URL(r.url);
  if(r.method!=='GET'||u.origin!==location.origin||!u.pathname.includes('/dashboard/')) return;   /* solo lo del propio dashboard: carriles y la raíz llevan su propia caché */
  e.respondWith(fetch(r.mode==='navigate'?new Request(r,{cache:'no-cache'}):r).then(res=>{ if(res.ok){ const cp=res.clone(); caches.open(V).then(c=>c.put(r,cp)); } return res; }).catch(()=>caches.match(r).then(m=>m||caches.match('./index.html')))); });
