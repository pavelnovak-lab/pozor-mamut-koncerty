"""Nejbližší akce z kapelního Google kalendáře „Kapelní akce“ pro stránku Zkušebna.

Čte přes gog (Google CLI, heslo ke klíčence v ~/Dropbox/config/gog.env). Poslední úspěšný výsledek
uloží do data/kalendar.json; když gog selže (třeba propadlý token), použije ho. Repo je veřejné,
proto se ukazuje jen datum, čas, název a místo (bez popisu a účastníků).
"""
import datetime, html, json, os, subprocess

TU = os.path.dirname(os.path.abspath(__file__))
SNIMEK = os.path.join(TU, 'data', 'kalendar.json')
KALENDAR = 'ras1gl6plcck5cuqpftleba5m0@group.calendar.google.com'
DNY = ['pondělí', 'úterý', 'středa', 'čtvrtek', 'pátek', 'sobota', 'neděle']


def nacti(pocet=3):
    env = dict(os.environ)
    try:
        for r in open(os.path.expanduser('~/Dropbox/config/gog.env'), encoding='utf-8'):
            if '=' in r and not r.lstrip().startswith('#'):
                k, v = r.strip().split('=', 1); env.setdefault(k, v.strip('"\''))
        out = subprocess.run(['gog', '-j', '--results-only', '--no-input', 'calendar', 'events', KALENDAR,
                              '--from', 'today', '--days', '365', '--max', str(pocet)],
                             capture_output=True, text=True, timeout=90, env=env, check=True).stdout
        akce = [dict(nazev=e.get('summary', ''), misto=(e.get('location') or '').split(',')[0],
                     od=e['start'].get('dateTime') or e['start'].get('date'),
                     do=e['end'].get('dateTime') or e['end'].get('date')) for e in json.loads(out)]
        json.dump(dict(akce=akce, kdy=datetime.datetime.now().isoformat(timespec='minutes')),
                  open(SNIMEK, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    except Exception as ex:
        print('kalendář se nepodařilo načíst, beru poslední snímek:', ex)
    d = json.load(open(SNIMEK, encoding='utf-8'))
    dnes = datetime.date.today().isoformat()
    return [a for a in d['akce'] if a['do'][:10] >= dnes][:pocet]


def sestav():
    e = html.escape
    akce = nacti()
    if not akce:
        return '<p class="sub">V kalendáři teď nic naplánovaného není.</p>'
    radky = []
    for a in akce:
        if 'T' in a['od']:
            od = datetime.datetime.fromisoformat(a['od']); do = datetime.datetime.fromisoformat(a['do'])
            kdy = f'{DNY[od.weekday()]} {od.day}. {od.month}. {od.year}'
            cas = f'{od:%H:%M}–{do:%H:%M}' if do.date() == od.date() else f'od {od:%H:%M}'
        else:
            od = datetime.date.fromisoformat(a['od'])
            kdy, cas = f'{DNY[od.weekday()]} {od.day}. {od.month}. {od.year}', 'celý den'
        radky.append(f'<tr><td>{e(kdy)}</td><td class="n">{e(cas)}</td><td><b>{e(a["nazev"])}</b></td><td>{e(a["misto"])}</td></tr>')
    return ('<div class="tbl"><table class="dtbl"><thead><tr><th>Kdy</th><th class="n">Čas</th><th>Co</th><th>Kde</th></tr></thead><tbody>'
            + ''.join(radky) + '</tbody></table></div>')
