#!/usr/bin/env python3
"""Koncerty z kapelního kalendáře → evidence koncertů (Google tabulka), od 2026-12-24.

Pouští ho noční mamut-web před make.py. Bere budoucí akce kalendáře „Kapelní akce“ s názvem
„Koncert Pozor Mamut“ nebo „Koncert Pozor Mamut (zatím nepotvrzeno)“ (dohoda s Pavlem):
  - akce, jejíž datum v evidenci ještě není, přidá jako nový řádek: Datum, Město a Klub z místa akce,
    Hráli s námi z řádku „Hrají: …“ v popisu, Stav „plánováno“ (nepotvrzená bez stavu, tedy ne na web),
    Zdroj „kalendář (automaticky)“;
  - u řádků, které sám přidal, později dopíše zpřesněné místo, kapely, potvrzení i přesunuté datum,
    ale jen v buňkách, které od té doby nikdo nepřepsal (co opraví člověk, platí);
  - řádky, které do evidence napsal člověk, nikdy nemění; z evidence nikdy nemaže;
  - zmizí-li akce z kalendáře, jen to ohlásí.
Změny hlásí na ntfy. Stav (co kdy zapsal) je v ~/Dropbox/Kapela/pozor-mamut-kalendar-evidence.json.

    python3 kalendar_evidence.py              ostrý běh
    python3 kalendar_evidence.py --nanecisto  jen vypíše, co by udělal
"""
import base64, datetime as dt, json, os, re, subprocess, sys, urllib.request

EVIDENCE = '1dOmgmKaVa_PUvLK5xsVWgj16uFG3HmGJehqh8xcXoa8'
KALENDAR = 'ras1gl6plcck5cuqpftleba5m0@group.calendar.google.com'
STAV = os.path.expanduser('~/Dropbox/Kapela/pozor-mamut-kalendar-evidence.json')
TOPIC = 'git-pavel-q1r9h9'
ZDROJ = 'kalendář (automaticky)'
NAZEV = re.compile(r'^\s*koncert\s+pozor\s+mamut\b(.*)$', re.I)
NANECISTO = '--nanecisto' in sys.argv
POPISKY = {'d': 'datum', 'mesto': 'město', 'klub': 'klub', 'kapely': 'kapely', 'stav': 'stav'}
SLOUPCE = {'d': 'A', 'mesto': 'C', 'klub': 'D', 'kapely': 'E', 'stav': 'F'}


def gog(*args):
    env = dict(os.environ)
    for r in open(os.path.expanduser('~/Dropbox/config/gog.env'), encoding='utf-8'):
        if '=' in r and not r.lstrip().startswith('#'):
            k, v = r.strip().split('=', 1); env.setdefault(k, v.strip('"\''))
    env.setdefault('GOG_KEYRING_BACKEND', 'file')
    env['PATH'] = os.path.expanduser('~/.npm-global/bin') + ':' + env.get('PATH', '')
    return subprocess.run(['gog', '--no-input', *args], capture_output=True, text=True, timeout=120, env=env, check=True).stdout


def misto(loc):
    """„Gogo music klub, Pražská 1599/19, 669 02 Znojmo-Znojmo 2, Česko“ → (Znojmo, Gogo music klub)."""
    casti = [c.strip() for c in (loc or '').split(',') if c.strip() and c.strip() not in ('Česko', 'Czechia', 'Česká republika')]
    if not casti: return '', ''
    psc = next((m for c in casti for m in [re.match(r'^\d{3}\s?\d{2}\s+(.+)$', c)] if m), None)
    if psc:
        mesto = re.sub(r'\s+\d+$', '', psc.group(1).split('-')[0]).strip()
        klub = casti[0] if not re.match(r'^\d{3}\s?\d{2}\s', casti[0]) and not re.search(r'\d', casti[0]) else ''
        return mesto, klub
    if len(casti) == 1: return casti[0], ''
    return casti[-1], casti[0]


def kapely(popis):
    """Řádek „Hrají: Basement Waste (crossover) a Pozor Mamut (ska punk).“ → „Basement Waste“."""
    m = re.search(r'^\s*(?:.*?\.\s*)?Hrají:\s*(.+?)\s*$', popis or '', re.M | re.I)
    if not m: return ''
    seznam = re.split(r',\s*|\s+a\s+', re.sub(r'\.$', '', m.group(1)))
    return ', '.join(k for k in (re.sub(r'\s*\([^)]*\)', '', k).strip() for k in seznam) if k and 'pozor mamut' not in k.lower())


def datum_z_bunky(s):
    """„24. 4. 2027“ i „2027-04-24“ (tak Tabulky ukážou datum zapsané skriptem do nenaformátované buňky)."""
    iso = re.match(r'^\s*(\d{4})-(\d{2})-(\d{2})', s or '')
    if iso: return iso[0].strip()
    m = re.match(r'^\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})', s or '')
    return dt.date(int(m[3]), int(m[2]), int(m[1])).isoformat() if m else None


def ntfy(text):
    print(text)
    if NANECISTO: return
    titul = '=?UTF-8?B?' + base64.b64encode('Koncerty z kalendáře'.encode()).decode() + '?='  # hlavička HTTP nesnese „ř“
    try:
        urllib.request.urlopen(urllib.request.Request(f'https://ntfy.sh/{TOPIC}', data=text.encode(), headers={'Title': titul}), timeout=30)
    except OSError as ex:
        print('ntfy se nepodařilo odeslat:', ex)  # evidence i stav už jsou zapsané


def uloz(stav):
    if not NANECISTO:
        with open(STAV + '.tmp', 'w', encoding='utf-8') as f: json.dump(stav, f, ensure_ascii=False, indent=1)
        os.replace(STAV + '.tmp', STAV)


def zapis_datum(radek, d):
    """Datum do sloupce A, zobrazené jako v ostatních řádcích."""
    if not NANECISTO:
        gog('sheets', 'update', EVIDENCE, f'Koncerty!A{radek}', '--values-json', json.dumps([[d]]), '--input', 'USER_ENTERED')
        gog('sheets', 'number-format', EVIDENCE, f'Koncerty!A{radek}', '--type', 'DATE', '--pattern', 'd. m. yyyy')


def zapis(radek, sloupec, hodnota):
    if not NANECISTO:
        gog('sheets', 'update', EVIDENCE, f'Koncerty!{sloupec}{radek}', '--values-json', json.dumps([[hodnota]], ensure_ascii=False), '--input', 'USER_ENTERED')


def main():
    stav = json.load(open(STAV, encoding='utf-8')) if os.path.exists(STAV) else {}
    akce = json.loads(gog('-j', '--results-only', 'calendar', 'events', KALENDAR, '--from', 'today', '--days', '730', '--max', '500'))
    radky = json.loads(gog('-j', 'sheets', 'get', EVIDENCE, 'Koncerty!A1:J1000')).get('values', [])
    data_v_evidenci = {datum_z_bunky(r[0]) for r in radky[1:] if r}
    def najdi(d):  # řádek, který jsme přidali (podle data a značky ve Zdroji)
        for i, r in enumerate(radky[1:], 2):
            if r and datum_z_bunky(r[0]) == d and len(r) > 6 and r[6] == ZDROJ: return i, r
        return None, None
    zpravy, videne = [], set()
    for e in akce:
        m = NAZEV.match(e.get('summary', ''))
        if not m: continue
        eid = e['id']; videne.add(eid)
        nove = dict(d=(e['start'].get('date') or e['start'].get('dateTime'))[:10])
        nove['mesto'], nove['klub'] = misto(e.get('location'))
        nove['kapely'] = kapely(e.get('description'))
        nove['stav'] = '' if 'nepotvrz' in m.group(1).lower() else 'plánováno'
        popis = f"{dt.date.fromisoformat(nove['d']):%-d. %-m. %Y} {nove['mesto']}{', ' + nove['klub'] if nove['klub'] else ''}"
        if eid not in stav:
            i, r = najdi(nove['d'])
            if i:  # řádek je náš, jen se minule neuložil stav: převezmeme ho a dál spravujeme
                b = lambda n: r[n] if len(r) > n else ''
                stav[eid] = dict(d=nove['d'], mesto=b(2), klub=b(3), kapely=b(4), stav=b(5))
                uloz(stav)
        if eid not in stav:
            if nove['d'] in data_v_evidenci: continue  # koncert už v evidenci je (zapsal ho člověk)
            n = len(radky) + 1
            if not NANECISTO:
                zapis_datum(n, nove['d'])
                gog('sheets', 'update', EVIDENCE, f'Koncerty!C{n}:G{n}', '--values-json',
                    json.dumps([[nove['mesto'], nove['klub'], nove['kapely'], nove['stav'], ZDROJ]], ensure_ascii=False), '--input', 'RAW')
            radky.append([f"{dt.date.fromisoformat(nove['d']):%-d. %-m. %Y}", '', nove['mesto'], nove['klub'], nove['kapely'], nove['stav'], ZDROJ])
            data_v_evidenci.add(nove['d'])
            stav[eid] = nove
            uloz(stav)
            zpravy.append(f"přidáno: {popis}" + ('' if nove['stav'] else ' (nepotvrzeno, bez stavu)'))
            continue
        stare = stav[eid]; stare.pop('zmizelo', None)
        radek, r = najdi(stare['d'])
        if not radek:
            continue  # řádek někdo smazal nebo mu změnil Zdroj: dál ho nespravujeme
        zmeny = []
        for k, sl in SLOUPCE.items():
            if nove[k] == stare.get(k): continue
            idx = {'A': 0, 'C': 2, 'D': 3, 'E': 4, 'F': 5}[sl]
            ted = r[idx] if len(r) > idx else ''
            if k == 'd': ted = datum_z_bunky(ted) or ted
            if ted != (stare.get(k) or ''):
                continue  # buňku přepsal člověk: necháme ji
            zapis_datum(radek, nove[k]) if k == 'd' else zapis(radek, sl, nove[k])
            zmeny.append(f"{POPISKY[k]} → {nove[k] or '(prázdné)'}")
            stare[k] = nove[k]
        if zmeny: zpravy.append(f"upraveno {popis}: " + ', '.join(zmeny))
    dnes = dt.date.today().isoformat()
    for eid, s in stav.items():
        if eid not in videne and s['d'] >= dnes and not s.get('zmizelo'):
            zpravy.append(f"z kalendáře zmizel koncert {s['d']} {s.get('mesto', '')}: v evidenci zůstává, zkontroluj stav (zrušeno?)")
            s['zmizelo'] = True
    uloz(stav)
    if zpravy: ntfy('\n'.join(zpravy))
    else: print('kalendář → evidence: beze změny')


if __name__ == '__main__':
    main()
