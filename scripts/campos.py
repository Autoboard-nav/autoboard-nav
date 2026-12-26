#!/usr/bin/env python3
"""Base de campos de fútbol de Euskadi (Álava, Bizkaia, Gipuzkoa) a partir de OpenStreetMap (Overpass).

Solo campos de fútbol: sport=soccer con leisure=pitch|stadium (también sports_centre/ground con sport=soccer).
Uso:  campos.py salida.json            descarga de Overpass (se prueban varios espejos)
      campos.py salida.json --in x.json  lee una respuesta de Overpass ya guardada (pruebas)

Salida: {gen, n, c:[[nombre, lat, lon, municipio, tipo]]}   tipo: 'e' estadio, 'c' campo/pista
Los campos sin nombre en OSM se rotulan «Campo de fútbol · <municipio>» con el lugar habitado más cercano (≤ 4 km).
Si la descarga falla o devuelve muy pocos campos se sale con error: no se publica un fichero vacío.
"""
import sys, json, time, math, urllib.request, urllib.parse
from datetime import datetime, timezone

ESPEJOS = ['https://overpass-api.de/api/interpreter',
           'https://overpass.kumi.systems/api/interpreter',
           'https://overpass.private.coffee/api/interpreter']
UA = 'Autoboard-nav campos (+https://github.com/Autoboard-nav/autoboard-nav)'
Q = '''[out:json][timeout:180];
area["ISO3166-2"="ES-PV"]->.a;
(
  nwr["sport"~"(^|;)soccer(;|$)"]["leisure"~"^(pitch|stadium|sports_centre)$"](area.a);
  nwr["sport"~"(^|;)soccer(;|$)"]["landuse"="recreation_ground"](area.a);
);
out center tags;
(
  node["place"~"^(city|town|village|suburb|neighbourhood|hamlet|quarter)$"]["name"](area.a);
);
out center tags;
'''

def descarga():
    ultimo = None
    for u in ESPEJOS:
        for intento in range(2):
            try:
                req = urllib.request.Request(u, data=urllib.parse.urlencode({'data': Q}).encode(), headers={'User-Agent': UA})
                with urllib.request.urlopen(req, timeout=200) as r:
                    d = json.load(r)
                if d.get('elements'): print('Overpass OK:', u, len(d['elements']), 'elementos'); return d
                ultimo = 'respuesta vacía'
            except Exception as e:
                ultimo = f'{type(e).__name__}: {e}'; print('fallo', u, ultimo)
                time.sleep(5)
    raise SystemExit('Overpass no responde: ' + str(ultimo))

def dist(a, b, c, d):
    k = math.cos(math.radians(a)); return math.hypot((c - a) * 111.2, (d - b) * 111.2 * k)

def convierte(d):
    lugares, campos, vistos = [], [], set()
    for e in d['elements']:
        t = e.get('tags', {})
        if 'place' in t and e['type'] == 'node':
            lugares.append((e['lat'], e['lon'], t['name'])); continue
        if e['type'] == 'node': la, lo = e['lat'], e['lon']
        else:
            c = e.get('center');
            if not c: continue
            la, lo = c['lat'], c['lon']
        if t.get('sport', '').find('soccer') < 0: continue
        campos.append((e, t, la, lo))
    out = []
    for e, t, la, lo in campos:
        mun = t.get('addr:city') or t.get('addr:municipality') or ''
        if not mun and lugares:
            best = min(lugares, key=lambda p: (p[0] - la) ** 2 + ((p[1] - lo) * 0.73) ** 2)
            if dist(la, lo, best[0], best[1]) <= 4: mun = best[2]
        nom = (t.get('name') or t.get('name:es') or t.get('name:eu') or t.get('alt_name') or '').strip()
        if not nom:
            nom = 'Campo de fútbol' + (' · ' + mun if mun else '')
        key = (round(la, 4), round(lo, 4))
        if key in vistos: continue
        vistos.add(key)
        out.append([nom, round(la, 5), round(lo, 5), mun, 'e' if t.get('leisure') == 'stadium' else 'c'])
    out.sort(key=lambda r: (r[3] or '~', r[0]))
    return out

def main():
    a = sys.argv[1:]
    if not a: raise SystemExit(__doc__)
    salida = a[0]
    if '--in' in a: d = json.load(open(a[a.index('--in') + 1]))
    else: d = descarga()
    c = convierte(d)
    if len(c) < 50: raise SystemExit(f'Solo {len(c)} campos: demasiado pocos, no se publica')
    import os; os.makedirs(os.path.dirname(os.path.abspath(salida)), exist_ok=True)
    json.dump({'gen': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'n': len(c), 'c': c}, open(salida, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('campos:', len(c), '| con nombre propio:', sum(1 for r in c if not r[0].startswith('Campo de fútbol')))

main()
