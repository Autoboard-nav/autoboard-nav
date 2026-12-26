#!/usr/bin/env python3
"""Descarga las incidencias oficiales (DATEX II) y las deja en un JSON pequeño para Carriles.

Fuentes (públicas, sin clave):
  eus  Gobierno Vasco / Trafikoa, alojado por la DGT:  http://infocar.dgt.es/datex2/dt-gv/SituationPublication/all/content.xml
  dgt  DGT red estatal (sin País Vasco ni Cataluña), DATEX II v3:  https://infocar.dgt.es/datex2/v3/dgt/SituationPublication/incidencias.xml

Salida: {gen, fuentes:{eus:n,dgt:n}, inc:[{id,f,t,x,n,v,d,h,p:[[lat,lon],...]}]}
  t: 'cierre' | 'obra' | 'accidente' | 'otro'   x: 1 si corta la carretera   n: texto   v: vía (BI-636…)
  d/h: inicio/fin en epoch (0 = sin dato)   p: puntos (1 = puntual, >1 = tramo)

El parser es tolerante: ignora espacios de nombres y busca por nombre local, porque las dos versiones de DATEX II difieren.
Si una fuente falla se conserva el resto; si fallan todas se sale con error (no se publica un fichero vacío).
"""
import sys, os, json, time, re, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

# cada fuente tiene varias URLs: se prueban en orden y vale la primera que responde.
# infocar.dgt.es devuelve 502 a los servidores de GitHub; nap.dgt.es es el Punto de Acceso Nacional (el que usa el Worker de Cloudflare) y el Worker es el último recurso.
FUENTES = {
    'eus': ['https://nap.dgt.es/datex2/dt-gv/SituationPublication/all/content.xml',
            'https://autoboard-nav.haymadre9.workers.dev/?src=gv',
            'http://infocar.dgt.es/datex2/dt-gv/SituationPublication/all/content.xml'],
    'dgt': ['https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml',
            'https://autoboard-nav.haymadre9.workers.dev/?src=dgt',
            'https://infocar.dgt.es/datex2/v3/dgt/SituationPublication/incidencias.xml'],
}
UA = 'Mozilla/5.0 (Autoboard-nav incidencias; +https://github.com/Autoboard-nav/autoboard-nav)'

def baja(url, intentos=2):
    ult = None
    for i in range(intentos):
        try:
            rq = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/xml,text/xml,*/*'})
            with urllib.request.urlopen(rq, timeout=40) as r:
                return r.read()
        except Exception as e:
            ult = e; time.sleep(3 * (i + 1))
    raise RuntimeError('%s: %s' % (url, ult))

def loc(tag): return tag.rsplit('}', 1)[-1] if '}' in tag else tag

def hijos(el, nombre): return [c for c in el.iter() if loc(c.tag) == nombre]

def texto(el):
    return (el.text or '').strip() if el is not None else ''

def fecha(s):
    s = (s or '').strip()
    if not s: return 0
    try:
        s2 = s.replace('Z', '+00:00')
        d = datetime.fromisoformat(s2)
        if d.tzinfo is None: d = d.replace(tzinfo=timezone.utc)
        return int(d.timestamp())
    except Exception:
        return 0

def puntos(rec):
    """Coordenadas del registro: listas gml pos/posList (lat lon) si las hay; si no, pares latitude/longitude hermanos."""
    par, gml = [], []
    for p in rec.iter():
        n = loc(p.tag)
        la = [c for c in p if loc(c.tag) == 'latitude']; lo = [c for c in p if loc(c.tag) == 'longitude']
        if la and lo:
            try: par.append([float(texto(la[0])), float(texto(lo[0]))])
            except ValueError: pass
        if n in ('posList', 'pos'):
            v = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', texto(p))]
            for i in range(0, len(v) - 1, 2): gml.append([v[i], v[i + 1]])
    out = []
    for q in (gml or par):
        q = [round(q[0], 5), round(q[1], 5)]
        if not (35 < q[0] < 45 and -10 < q[1] < 5): continue          # fuera de la península: descartar
        if not out or out[-1] != q: out.append(q)
    return out

def clasifica(tipo, rec):
    t = tipo.lower(); todo = ' '.join(loc(c.tag) + ':' + texto(c) for c in rec.iter() if texto(c) and len(texto(c)) < 60).lower()
    cierre = 'roadclosed' in todo or 'carriagewayclosures' in todo and 'carriageway' in todo and 'closed' in todo
    cierre = cierre or ('roadclosed' in t)
    if 'accident' in t: return 'accidente', cierre
    if any(k in t for k in ('roadwork', 'maintenancework', 'constructionwork')): return ('cierre' if cierre else 'obra'), cierre
    if 'abnormaltraffic' in t or 'traffic' in t and 'condition' in t: return None, False      # las retenciones ya las da TomTom
    if cierre: return 'cierre', True
    if any(k in t for k in ('obstruction', 'roadorcarriagewayorlanemanagement', 'networkmanagement', 'environmental', 'poorenvironment', 'weather', 'animal', 'vehicleobstruction')):
        return 'otro', cierre
    return 'otro', cierre

def descr(rec):
    for c in rec.iter():
        if loc(c.tag) in ('value', 'comment') and texto(c) and len(texto(c)) > 3: return re.sub(r'\s+', ' ', texto(c))[:140]
    return ''

def via(rec):
    for c in rec.iter():
        if loc(c.tag) in ('roadNumber', 'roadName') and texto(c): return texto(c)[:12]
    return ''

def parsea(xml, f, ahora):
    raiz = ET.fromstring(xml); out = []
    for rec in raiz.iter():
        if loc(rec.tag) != 'situationRecord': continue
        tipo = ''
        for k, v in rec.attrib.items():
            if loc(k) == 'type': tipo = v.split(':')[-1]
        k, cierre = clasifica(tipo, rec)
        if k is None: continue
        d = h = 0
        for c in rec.iter():
            if loc(c.tag) in ('overallStartTime', 'startOfPeriod') and not d: d = fecha(texto(c))
            if loc(c.tag) in ('overallEndTime', 'endOfPeriod') and not h: h = fecha(texto(c))
        if h and h < ahora: continue                                   # ya terminó
        if d and d > ahora + 6 * 3600: continue                        # empieza dentro de más de 6 h
        p = puntos(rec)
        if not p: continue
        if len(p) > 40: p = p[::max(1, len(p) // 40)] + [p[-1]]
        out.append({'id': rec.attrib.get('id', ''), 'f': f, 't': k, 'x': 1 if (cierre or k == 'cierre') else 0, 'n': descr(rec), 'v': via(rec), 'd': d, 'h': h, 'p': p})
    return out

def main(sal):
    ahora = int(time.time()); inc = []; cuenta = {}; fallos = 0
    for f, urls in FUENTES.items():
        L = None
        for url in urls:
            try:
                L = parsea(baja(url), f, ahora); print('%s: %d incidencias (%s)' % (f, len(L), url.split('/')[2])); break
            except Exception as e:
                print('%s: FALLO %s' % (f, e), file=sys.stderr)
        if L is None: fallos += 1; cuenta[f] = -1
        else: cuenta[f] = len(L); inc += L
    if fallos == len(FUENTES):
        print('todas las fuentes han fallado: no se publica', file=sys.stderr); return 1
    os.makedirs(os.path.dirname(os.path.abspath(sal)), exist_ok=True)
    json.dump({'gen': ahora, 'fuentes': cuenta, 'inc': inc}, open(sal, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('escrito %s (%d incidencias, %d bytes)' % (sal, len(inc), len(open(sal, 'rb').read()))); return 0

if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--xml':      # prueba local: --xml fichero.xml etiqueta
        print(json.dumps(parsea(open(sys.argv[2], 'rb').read(), sys.argv[3] if len(sys.argv) > 3 else 'eus', int(time.time())), ensure_ascii=False, indent=1)); sys.exit(0)
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'incidencias.json'))
