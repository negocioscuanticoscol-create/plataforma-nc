# -*- coding: utf-8 -*-
"""
Vigía de un proceso judicial: cada dos días consulta el proceso en la Rama
Judicial (Consulta de Procesos Nacional) y manda a Telegram la última
actuación. Si hay actuaciones nuevas desde la última revisión, lo dice con 🔔.

José, 30-nov-2026: lo pidió para no tener que entrar a la página a mirar.

Fuente: la misma API que usa consultaprocesos.ramajudicial.gov.co
  /api/v2/Procesos/Consulta/NumeroRadicacion?numero=...
  /api/v2/Proceso/Actuaciones/{idProceso}

El número de radicación NO va en el código (el repo es público): llega en el
secreto RADICADO. Las partes salen de la API, no del repo.

Variables: RADICADO, TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, DIAS (default 2).
Para probar sin avisar: SOLO_IMPRIMIR=1.
"""
import os, json, ssl, urllib.request, urllib.parse
from datetime import datetime, timedelta

RADICADO = os.environ.get('RADICADO', '').strip()
DIAS = int(os.environ.get('DIAS', '2'))
TG_TOKEN = os.environ.get('TELEGRAM_TOKEN', '')
TG_CHAT = os.environ.get('TELEGRAM_CHAT_ID', '')
SOLO = os.environ.get('SOLO_IMPRIMIR', '0') == '1'

API = 'https://consultaprocesos.ramajudicial.gov.co:448/api/v2/'
H = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
CTX = ssl.create_default_context()


def get(ruta):
    req = urllib.request.Request(API + ruta, headers=H)
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        return json.loads(r.read())


def avisar(texto):
    print(texto)
    if SOLO or not TG_TOKEN or not TG_CHAT:
        print('(no se envió: SOLO_IMPRIMIR o faltan credenciales)')
        return
    data = json.dumps({'chat_id': TG_CHAT, 'text': texto, 'disable_web_page_preview': True}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", data=data,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        print('telegram:', r.status)


def main():
    if not RADICADO:
        raise SystemExit('Falta el secreto RADICADO.')
    q = get('Procesos/Consulta/NumeroRadicacion?numero=%s&SoloActivos=false&pagina=1' % RADICADO)
    procesos = q.get('procesos') or []
    if not procesos:
        avisar('⚖️ Proceso %s…: la Rama Judicial no lo devolvió hoy (puede ser caída de la página).' % RADICADO[:5])
        return
    p = procesos[0]
    acts = get('Proceso/Actuaciones/%s?pagina=1' % p['idProceso']).get('actuaciones') or []
    acts.sort(key=lambda a: (a.get('fechaRegistro') or a.get('fechaActuacion') or ''), reverse=True)

    corte = datetime.now() - timedelta(days=DIAS, hours=6)   # margen por la hora del cron
    nuevas = [a for a in acts if (a.get('fechaRegistro') or '')[:19] and datetime.fromisoformat((a['fechaRegistro'])[:19]) >= corte]

    def linea(a):
        fecha = (a.get('fechaActuacion') or '')[:10]
        nota = (a.get('anotacion') or '').strip()
        return '• %s · %s%s' % (fecha, a.get('actuacion', '').strip(), (' — ' + nota[:160]) if nota and not nota.startswith('Actuación registrada') else '')

    cab = '⚖️ %s · %s' % (p.get('despacho', '').strip(), (p.get('sujetosProcesales') or '').strip())
    if nuevas:
        texto = '🔔 NOVEDAD en el proceso (%s)\n%s\n\n%s' % (
            '1 actuación nueva' if len(nuevas) == 1 else '%d actuaciones nuevas' % len(nuevas), cab, '\n'.join(linea(a) for a in nuevas))
    else:
        ult = acts[0] if acts else None
        texto = 'Sin novedad en el proceso.\n%s\nÚltima actuación: %s' % (cab, linea(ult) if ult else 'ninguna')
    texto += '\n\nhttps://consultaprocesos.ramajudicial.gov.co/Procesos/NumeroRadicacion'
    avisar(texto)


if __name__ == '__main__':
    main()
