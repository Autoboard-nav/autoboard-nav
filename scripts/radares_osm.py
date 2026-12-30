#!/usr/bin/env python3
"""Radares y límites de velocidad de Bizkaia y Cantabria a partir de OpenStreetMap (Overpass).

Genera DOS ficheros en la carpeta de salida:
  radares_osm.json  {gen, n, r:[[lat, lon, max, dir, tipo]], t:[[max, [[lat,lon],[lat,lon],...]]]}
        r = cámaras puntuales:  tipo 'f' fijo (highway=speed_camera / enforcement=maxspeed), 's' semáforo con cámara (enforcement=traffic_signals)
            max = límite en km/h (0 si OSM no lo dice) · dir = rumbo en grados 0-359 hacia el que apunta/controla (-1 si OSM no dice dirección)
        t = tramos de velocidad media (relaciones enforcement=average_speed): límite y los puntos 'device' (entrada, salida...)
  limites_osm.json  {gen, n, w:[[max, [lat,lon, lat,lon, ...]]]}   vías con maxspeed numérico, geometría aligerada (un punto cada ≥12 m)

Uso:  radares_osm.py carpeta_salida                      descarga de Overpass (se prueban varios espejos)
      radares_osm.py carpeta_salida --in-r a.json --in-l b.json   respuestas de Overpass ya guardadas (pruebas)
Si la descarga falla o devuelve muy pocos datos se sale con error: no se publica un fichero vacío.
Ideas tomadas de cómo trabaja Horizon (cámaras desde OSM, dirección por los tags direction/camera:direction), reimplementadas desde cero.
"""
import sys, os, json, time, math, re, urllib.request, urllib.parse
from datetime import datetime, timezone

ESPEJOS = ['https://overpass-api.de/api/interpreter',
           'https://overpass.kumi.systems/api/interpreter',
           'https://overpass.private.coffee/api/interpreter']
UA = 'Autoboard-nav radares (+https://github.com/Autoboard-nav/autoboard-nav)'
AREA = '(area["ISO3166-2"="ES-BI"];area["ISO3166-2"="ES-CB"];)->.a;'   # Bizkaia + Cantabria
Q_RADARES = '[out:json][timeout:180];' + AREA + '''
(
  node["highway"="speed_camera"](area.a);
  node["enforcement"~"^(maxspeed|traffic_signals|average_speed)$"](area.a);
);
out body;
rel["type"="enforcement"]["enforcement"="average_speed"](area.a);
out geom tags;
'''
Q_LIMITES = '[out:json][timeout:240];' + AREA + '''
way["highway"]["maxspeed"~"^[0-9]{2,3}( km/h)?$"](area.a);
out geom tags;
'''
MIN_RADARES = 20      # Bizkaia tiene bastantes más; por debajo de esto algo fue mal
MIN_VIAS = 1000

def descarga(q):
    ultimo = None
    for u in ESPEJOS:
        for intento in range(2):
            try:
                req = urllib.request.Request(u, data=urllib.parse.urlencode({'data': q}).encode(), headers={'User-Agent': UA})
                with urllib.request.urlopen(req, timeout=260) as r:
                    d = json.load(r)
                if d.get('elements'): print('Overpass OK:', u, len(d['elements']), 'elementos'); return d
                ultimo = 'respuesta vacía'
            except Exception as e:
                ultimo = f'{type(e).__name__}: {e}'; print('fallo', u, ultimo)
                time.sleep(5)
    raise SystemExit('Overpass no responde: ' + str(ultimo))

CARD = {'N': 0, 'NNE': 22.5, 'NE': 45, 'ENE': 67.5, 'E': 90, 'ESE': 112.5, 'SE': 135, 'SSE': 157.5,
        'S': 180, 'SSW': 202.5, 'SW': 225, 'WSW': 247.5, 'W': 270, 'WNW': 292.5, 'NW': 315, 'NNW': 337.5}

def rumbo(t):
    """Rumbo en grados (0-359) de la cámara o -1. Acepta 135, '135', 'SE'. forward/backward/both no valen sin la vía: -1."""
    v = (t.get('direction') or t.get('camera:direction') or '').strip().upper()
    if not v: return -1
    if v in CARD: return int(round(CARD[v])) % 360
    m = re.fullmatch(r'(\d{1,3})(\.\d+)?', v)
    if m:
        g = float(v)
        if 0 <= g <= 360: return int(round(g)) % 360
    return -1

def velocidad(t):
    m = re.match(r'^\s*(\d{2,3})', str(t.get('maxspeed') or ''))
    return int(m.group(1)) if m else 0

def radares(d):
    pts, tramos, vistos = [], [], set()
    for e in d['elements']:
        t = e.get('tags', {})
        if e['type'] == 'node':
            if 'lat' not in e or 'lon' not in e: continue      # sin coordenadas no sirve (Overpass con «out tags» no las da)
            enf = t.get('enforcement', '')
            if enf == 'average_speed': continue            # el aparato de un tramo ya va dentro de su relación
            tipo = 's' if enf == 'traffic_signals' else 'f'
            k = (round(e['lat'], 5), round(e['lon'], 5), tipo)
            if k in vistos: continue
            vistos.add(k)
            pts.append([round(e['lat'], 5), round(e['lon'], 5), velocidad(t), rumbo(t), tipo])
        elif e['type'] == 'relation':
            disp = []
            for m in e.get('members', []):
                if m.get('type') == 'node' and m.get('role') in ('device', 'from', 'to', 'section_start', 'section_end', '') and 'lat' in m:
                    disp.append([round(m['lat'], 5), round(m['lon'], 5)])
            if len(disp) >= 2: tramos.append([velocidad(t), disp])
    pts.sort(key=lambda r: (r[0], r[1]))
    return pts, tramos

def aligera(geom, paso_m=12.0):
    """Quita puntos a menos de paso_m del anterior conservado (siempre deja el primero y el último)."""
    if not geom: return []
    k = 111320 * math.cos(math.radians(geom[0]['lat']))
    out = [geom[0]]
    for p in geom[1:-1]:
        q = out[-1]
        if math.hypot((p['lon'] - q['lon']) * k, (p['lat'] - q['lat']) * 110540) >= paso_m: out.append(p)
    if len(geom) > 1: out.append(geom[-1])
    flat = []
    for p in out: flat += [round(p['lat'], 5), round(p['lon'], 5)]
    return flat

def limites(d):
    out = []
    for e in d['elements']:
        if e['type'] != 'way' or not e.get('geometry'): continue
        v = velocidad(e.get('tags', {}))
        if not (20 <= v <= 130): continue
        g = aligera(e['geometry'])
        if len(g) >= 4: out.append([v, g])
    return out

def main():
    a = sys.argv[1:]
    if not a: raise SystemExit(__doc__)
    carpeta = a[0]
    dr = json.load(open(a[a.index('--in-r') + 1])) if '--in-r' in a else descarga(Q_RADARES)
    dl = json.load(open(a[a.index('--in-l') + 1])) if '--in-l' in a else descarga(Q_LIMITES)
    pts, tramos = radares(dr)
    vias = limites(dl)
    if len(pts) < MIN_RADARES: raise SystemExit(f'Solo {len(pts)} radares: demasiado pocos, no se publica')
    if len(vias) < MIN_VIAS: raise SystemExit(f'Solo {len(vias)} vías con límite: demasiado pocas, no se publica')
    os.makedirs(carpeta, exist_ok=True)
    gen = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    json.dump({'gen': gen, 'n': len(pts), 'r': pts, 't': tramos}, open(os.path.join(carpeta, 'radares_osm.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump({'gen': gen, 'n': len(vias), 'w': vias}, open(os.path.join(carpeta, 'limites_osm.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('radares:', len(pts), '| con límite:', sum(1 for r in pts if r[2]), '| con dirección:', sum(1 for r in pts if r[3] >= 0), '| tramos:', len(tramos), '| vías con límite:', len(vias))

if __name__ == '__main__':
    main()
