/* Service worker de Carriles: hace la app instalable y la abre sin red. Red primero (siempre la última versión); caché solo de respaldo.
   Las APIs (TomTom, Overpass, MapTiler) son de otros orígenes y no se tocan. */
const V='carriles-v4', BASE=['./vendor/coche3d.js','./','./index.html','./manifest.webmanifest','./icon-192.png','./icon-512.png'];
self.addEventListener('install',e=>{ e.waitUntil(caches.open(V).then(c=>c.addAll(BASE)).then(()=>self.skipWaiting())); });
self.addEventListener('activate',e=>{ e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('carriles-v')&&k!==V).map(k=>caches.delete(k)))).then(()=>self.clients.claim())); });
self.addEventListener('fetch',e=>{ const r=e.request, u=new URL(r.url);
  if(r.method!=='GET'||u.origin!==location.origin||u.pathname.includes('/osm-cache/')) return;
  const fresco=r.mode==='navigate'||BASE.some(b=>u.pathname.endsWith(b.replace('./','')||'/'));   /* la página y el visor se revalidan siempre: GitHub Pages las deja 10 min en la caché HTTP del navegador */
  e.respondWith(fetch(fresco?new Request(r,{cache:'no-cache'}):r).then(res=>{ if(res.ok&&(r.mode==='navigate'||BASE.some(b=>u.pathname.endsWith(b.replace('./','')||'/')))){ const cp=res.clone(); caches.open(V).then(c=>c.put(r,cp)); } return res; }).catch(()=>caches.match(r).then(m=>m||caches.match('./index.html')))); });
