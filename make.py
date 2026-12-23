#!/usr/bin/env python3
"""Sestaví index.html se statistikami koncertů Pozor Mamut.

Zdroje:
  - Google tabulka „Koncerty/Pozor Mamut – evidence koncertů“ (stáhne se přes rclone jako xlsx),
  - souhrny cest z ~/Dropbox/Kapela/pozor-mamut-cesty.tsv (soukromé; na stránku jdou
    jen součty a rekordy, žádné časy ani místa jednotlivých cest),
  - GeoNames CZ.txt (souřadnice obcí), data/cz_obrys.json (obrys ČR, Natural Earth).
Použití:  python3 make.py [--xlsx soubor.xlsx] [--geonames CZ.txt]
"""
import argparse, base64, collections, csv, datetime as dt, hashlib, io, json, math, os, re, subprocess, sys, time
import openpyxl

TU = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~')
REMOTE = 'gdrive,root_folder_id=1Ns75usanWOJoy2fHk7KD8EFYv58sNub_:Koncerty/Pozor Mamut – evidence koncertů.xlsx'
CESTY = HOME + '/Dropbox/Kapela/pozor-mamut-cesty.tsv'
LOGO = TU + '/data/logo_1barva.svg'  # 2b bílá plná v barvě písma (currentColor); výstražný trojúhelník z 2a v --logo-troj s vnitřním lemem, okno, oči a kly v barvě písma, obrysy v --band

ap = argparse.ArgumentParser()
ap.add_argument('--xlsx'); ap.add_argument('--geonames', default=TU + '/data/CZ.txt')
a = ap.parse_args()

raw = open(a.xlsx, 'rb').read() if a.xlsx else subprocess.run(['rclone', 'cat', REMOTE], check=True, capture_output=True).stdout
wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)

def datum(v):
    if isinstance(v, dt.datetime): return v.date()
    if isinstance(v, dt.date): return v
    s = str(v or '').strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    return dt.date(*map(int, m.groups())) if m else s  # neúplné datum zůstane textem

# --- koncerty ---
ws = wb['Koncerty']; H = [c.value for c in ws[1]]
kon, plan = [], []
for r in ws.iter_rows(min_row=2, values_only=True):
    x = dict(zip(H, r))
    if not x.get('Datum'): continue
    d = datum(x['Datum']); stav = (x.get('Stav') or '').strip()
    rec = dict(d=d, mesto=(x.get('Město') or '').strip(), akce=(x.get('Klub / akce') or '').strip(),
               kapely=[k.strip() for k in re.split(r',\s*', x.get('Hráli s námi') or '') if k.strip()],
               sestava=(x.get('Sestava / kdo chyběl') or '').strip(),
               odkazy=[dict(t=a.strip(), url=b.strip()) for a, b in (o.split('|', 1) for o in re.split(r';\s*', x.get('Odkazy') or '') if '|' in o)])
    if stav == 'odehráno': kon.append(rec)
    elif stav == 'plánováno': plan.append(rec)

def rok(r): return r['d'].year if isinstance(r['d'], dt.date) else int(str(r['d'])[:4])

# --- concerts.csv pro kapelní web pozormamut.cz (čte ho z GitHub Pages, ne z FTP) ---
# Jediný zdroj je evidence: koncerty za posledních 365 dní a budoucí, se stavem odehráno/plánováno.
# Soukromé akce (narozeniny, svatby) na veřejný web nejdou; ručně jde řádek vyřadit sloupcem „Na web“ = ne,
# zvýraznit sloupcem „Zvýraznit“ (ano). Den v týdnu si web počítá sám z data.
# zvýraznění převzaté z ručně psaného concerts.csv na serveru (23. 12. 2026), dokud evidence nemá sloupec „Zvýraznit“
ZVYRAZNIT_DRIV = {'2026-04-11', '2026-09-17', '2026-10-03', '2026-11-07', '2027-02-06'}
def concerts_csv():
    dnes = dt.date.today(); out = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        x = dict(zip(H, r)); d = datum(x.get('Datum'))
        if not isinstance(d, dt.date) or (x.get('Stav') or '').strip() not in ('odehráno', 'plánováno'): continue
        if d < dnes - dt.timedelta(days=365): continue
        akce = (x.get('Klub / akce') or '').strip()
        if str(x.get('Na web') or '').strip().lower() in ('ne', 'n', 'x', '0'): continue
        if not x.get('Na web') and re.search(r'narozenin|svatb|soukrom', akce + ' ' + str(x.get('Poznámka') or ''), re.I): continue
        odk = [o.split('|', 1)[1].strip() for o in re.split(r';\s*', x.get('Odkazy') or '') if '|' in o]
        zv = 'ano' if str(x.get('Zvýraznit') or '').strip().lower() in ('ano', 'a', 'x', '1', 'true') or ('Zvýraznit' not in H and str(d) in ZVYRAZNIT_DRIV) else ''
        out.append((d, [d.strftime('%d.%m.%Y'), akce, (x.get('Město') or '').strip(), (x.get('Hráli s námi') or '').strip(), zv, odk[0] if odk else '']))
    buf = io.StringIO(); w = csv.writer(buf, delimiter=';', lineterminator='\r\n')
    w.writerow(['datum', 'místo', 'město', 'popis', 'zvýraznit', 'odkaz'])
    for _, radek in sorted(out, key=lambda t: t[0]): w.writerow(radek)
    open(TU + '/concerts.csv', 'w', encoding='utf-8-sig', newline='').write(buf.getvalue())
    return len(out)

# --- obce: souřadnice z GeoNames ---
# Jmenovců je hodně (Švihov 5×, Mostiště 2×). Přednost má obec v kraji Vysočina (kód 80),
# kde kapela hraje nejčastěji; výjimky mimo Vysočinu určuje okres (kód GeoNames admin2).
OKRES = {'Švihov': '0531',   # Švihov u Miřetic, okres Chrudim
         'Opatov': '0632',   # Opatov u Jihlavy (podle časové osy)
         'Nemojov': '0525',  # (Dolní) Nemojov u Dvora Králové – časová osa: ze zkušebny přes Brod, Chrudim, Hradec, přespání, návrat do zkušebny
         'Chválkov': '0633'}  # Chválkov u Kamenice nad Lipou (Kravín fest)
obce = {}
def lepsi(n, nove, stare):
    if n in OKRES: return nove[4] == OKRES[n] and stare[4] != OKRES[n]
    if (nove[3] == '80') != (stare[3] == '80'): return nove[3] == '80'
    return nove[2] > stare[2]
for r in csv.reader(open(a.geonames, encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
    if r[6] != 'P': continue
    x = (float(r[4]), float(r[5]), int(r[14] or 0), r[10], r[11])
    if r[1] not in obce or lepsi(r[1], x, obce[r[1]]): obce[r[1]] = x
obce.setdefault('Praha', (50.0880, 14.4208, 1300000))
obce.setdefault('Rounek', (49.4275, 15.4790, 0))  # část Vyskytné nad Jihlavou, v GeoNames chybí
def cisti_mesto(m):
    m = re.sub(r'\s*\(.*?\)', '', m).strip()
    return {'Škrovád': 'Slatiňany', 'Horní Pohleď': 'Pohleď', 'Vyskytná nad Jihlavou': 'Vyskytná nad Jihlavou'}.get(m, m)

mista = collections.OrderedDict()
for r in kon:
    m = cisti_mesto(r['mesto'])
    if not m: continue
    mista.setdefault(m, 0); mista[m] += 1
bez_souradnic = [m for m in mista if m not in obce]
if bez_souradnic: print('bez souřadnic:', bez_souradnic, file=sys.stderr)
mapa = [dict(m=m, n=n, la=obce[m][0], lo=obce[m][1]) for m, n in mista.items() if m in obce]

# --- kapely ---
ALIAS = {'bermudskéj kvádr': 'Bermudskej kvádr', 'bermudský kvádr': 'Bermudskej kvádr', 'bermudskej kvádr': 'Bermudskej kvádr',
         'hak mak': 'Hakmak', 'hakmak': 'Hakmak', 'exploze jádra': 'Exploze jádra',
         'paní kolombová': 'Mrs Columbo', 'paní colombová': 'Mrs Columbo', 'mrs columbo': 'Mrs Columbo', 'mrs. columbo': 'Mrs Columbo'}
kap = collections.Counter(); kap_jmeno = {}
for r in kon:
    for k in r['kapely']:
        k0 = re.sub(r'\s*\(.*?\)', '', k).strip()
        key = k0.lower()
        jm = ALIAS.get(key, k0)
        kap[jm.lower()] += 1; kap_jmeno.setdefault(jm.lower(), jm)
kapely = [dict(k=kap_jmeno[k], n=n) for k, n in kap.most_common() if n >= 2]

# --- roky, dny, měsíce ---
roky = collections.Counter(rok(r) for r in kon)
r0, r1 = min(roky), max(roky)
po_letech = [dict(r=y, n=roky.get(y, 0)) for y in range(r0, r1 + 1)]
DNY = ['po', 'út', 'st', 'čt', 'pá', 'so', 'ne']
dny = collections.Counter(r['d'].weekday() for r in kon if isinstance(r['d'], dt.date))
po_dnech = [dict(d=DNY[i], n=dny.get(i, 0)) for i in range(7)]

# --- materiály na Disku: plakáty, playlisty, fotky, videa (párují se podle data RRRR-MM-DD v názvu) ---
ROOT = 'gdrive,root_folder_id=1Ns75usanWOJoy2fHk7KD8EFYv58sNub_:'
def lsjson(cesta, cas=False):
    """Výpis složky z Disku; při chybě (občasný výpadek API/sítě) ještě 2× zkusí znovu, pak skončí s hláškou rclone."""
    prikaz = ['rclone', 'lsjson', '-R'] + ([] if cas else ['--no-modtime']) + [ROOT + cesta]
    for pokus in range(3):
        r = subprocess.run(prikaz, capture_output=True, text=True)
        if r.returncode == 0: return json.loads(r.stdout)
        if pokus < 2: time.sleep(60)
    chyba = (r.stderr.strip().splitlines() or ['?'])[-1]
    sys.exit(f'rclone lsjson "{cesta}" selhal 3× (exit {r.returncode}): {chyba}')
DATUM = re.compile(r'(\d{4}-\d{2}-\d{2})')
OBR = re.compile(r'\.(jpe?g|png|webp|heic|pdf|gif)$', re.I); VID = re.compile(r'\.(mp4|mov|avi|mkv|m4v)$', re.I)
mat = collections.defaultdict(lambda: dict(plakaty=[], playlist=[], fotky=None, videa=None, pozvanky=[], pisne=[], zdroj={}))
os.makedirs(TU + '/obrazky', exist_ok=True)
def nahled(cesta, cil, sirka):
    """Zmenšenina souboru z Disku do repa (veřejná); stáhne se jen jednou."""
    if os.path.exists(TU + '/' + cil): return cil
    data = subprocess.run(['rclone', 'cat', ROOT + cesta], check=True, capture_output=True).stdout
    if cesta.lower().endswith('.gif'):  # animovaný plakát → animované WebP
        subprocess.run(['convert', 'gif:-', '-coalesce', '-resize', f'{sirka}x{sirka}>', '-quality', '70', TU + '/' + cil], input=data, check=True)
        return cil
    vstup = '-[0]' if cesta.lower().endswith(('.pdf', '.heic')) else '-'
    subprocess.run(['convert', '-density', '110', vstup, '-auto-orient', '-resize', f'{sirka}x{sirka}>', '-quality', '82', TU + '/' + cil],
                   input=data, check=True)
    return cil
def otisk(f):  # cache náhledu podle celé cesty a velikosti: přejmenování nebo nová verze = nový náhled
    return hashlib.md5(f"{f['Path']}|{f['Size']}".encode()).hexdigest()[:8]
def bezpecne(s): return re.sub(r'[^a-z0-9]+', '-', s.lower().encode('ascii', 'ignore').decode()).strip('-')[:60]

for f in lsjson('Koncerty'):
    if f['IsDir'] or 'Pracovní' in f['Path'] or 'Videopozvánky' in f['Path'] or not OBR.search(f['Name']): continue
    m = DATUM.match(f['Name']) or DATUM.search(f['Path'].split('/')[1] if '/' in f['Path'] else '')
    if not m or not re.search(r'plakát|program|line-up|plakat', f['Path'], re.I): continue
    d = m.group(1); jm = f'{d}-plakat-{bezpecne(f["Name"])[:40]}-{otisk(f)}'
    mat[d]['plakaty'].append(dict(mal=nahled('Koncerty/' + f['Path'], f'obrazky/{jm}-m.webp', 360),
                                  vel=nahled('Koncerty/' + f['Path'], f'obrazky/{jm}.webp', 1400), gif=f['Name'].lower().endswith('.gif'), src=f['Path']))
for m in mat.values():  # když existuje animovaný plakát, ukáže se jen on (ostatní jsou jeho statické verze)
    if any(p['gif'] for p in m['plakaty']): m['plakaty'] = [p for p in m['plakaty'] if p['gif']]
    for p in m['plakaty']: p.pop('gif')
# videopozvánky: Koncerty/Videopozvánky/RRRR-MM-DD Místo, akce – videopozvánka (autor) NN.mp4
for f in sorted(lsjson('Koncerty/Videopozvánky'), key=lambda f: f['Name']):
    m = DATUM.match(f['Name'])
    if f['IsDir'] or not m or not VID.search(f['Name']): continue
    mat[m.group(1)]['pozvanky'].append(dict(url='https://drive.google.com/file/d/{}/view'.format(f['ID']), src=f['Name']))
lsjson_cache_pl = lsjson('Písničky/Playlisty')
playlist_necitelne = []  # .odt, .docx, .heic… web neumí přečíst → hlásí se na konci (a v noci na ntfy)
for f in lsjson_cache_pl:
    if f['IsDir']: continue
    if not re.search(r'\.(txt|jpe?g|png|webp)$', f['Name'], re.I):
        if not any(g['Name'][:10] == f['Name'][:10] and re.search(r'\.(txt|jpe?g|png|webp)$', g['Name'], re.I)
                   for g in lsjson_cache_pl): playlist_necitelne.append(f['Name'])
        continue
    for d in DATUM.findall(f['Name']):
        if f['Name'].lower().endswith('.txt'):
            text = subprocess.run(['rclone', 'cat', ROOT + 'Písničky/Playlisty/' + f['Path']], check=True, capture_output=True, text=True).stdout
            mat[d]['pisne'] = [re.sub(r'^\s*\d+\s*[.)/:-]?\s*', '', l).strip() for l in text.splitlines()
                               if l.strip() and not l.lstrip().startswith('#')]
        elif re.search(r'\.(jpe?g|png|webp)$', f['Name'], re.I):
            jm = f'{d}-playlist-{bezpecne(f["Name"])[:40]}-{otisk(f)}'
            mat[d]['playlist'].append(dict(vel=nahled('Písničky/Playlisty/' + f['Path'], f'obrazky/{jm}.webp', 1400), src=f['Name']))
DRIVE_F = 'https://drive.google.com/file/d/{}/view'; DRIVE_D = 'https://drive.google.com/drive/folders/{}'
fv = lsjson('Fotky a videa')
for f in fv:
    casti = f['Path'].split('/')
    m = DATUM.match(casti[-1])
    if not m or casti[0] == 'Mimo pódium': continue  # hospody, cesty, oslavy: ke koncertům nepatří
    d = m.group(1)
    if f['IsDir'] and len(casti) == 2:  # složka akce: RRRR/RRRR-MM-DD Místo, akce/
        uvnitr = [g['Name'] for g in fv if g['Path'].startswith(f['Path'] + '/')]
        if any(OBR.search(x) for x in uvnitr): mat[d]['fotky'] = DRIVE_D.format(f['ID']); mat[d]['zdroj']['fotky'] = casti[-1]
        if any(VID.search(x) for x in uvnitr): mat[d]['videa'] = DRIVE_D.format(f['ID']); mat[d]['zdroj']['videa'] = casti[-1]
    elif not f['IsDir'] and len(casti) == 2:  # jednotlivý soubor přímo v roce
        klic = 'videa' if VID.search(f['Name']) else 'fotky' if OBR.search(f['Name']) else None
        if klic and not mat[d][klic]: mat[d][klic] = DRIVE_F.format(f['ID']); mat[d]['zdroj'][klic] = casti[-1]
# co se na web nedostane: v roční složce bez celého data na začátku názvu
# (záměrně nezařazené „RRRR-MM …“ a Zkušebna a studio se nehlásí)
nezarazene = sorted({'/'.join(f['Path'].split('/')[:2]) for f in fv
                     if re.fullmatch(r'\d{4}', f['Path'].split('/')[0]) and len(f['Path'].split('/')) >= 2
                     and not DATUM.match(f['Path'].split('/')[1]) and not re.match(r'\d{4}-\d{2} ', f['Path'].split('/')[1])})

# --- playlisty (pořadí písniček na koncertě): list v tabulce + TXT soubory v Písničky/Playlisty ---
PISEN_ALIAS = {'jaro': 'Jaro (Sněženky u popelnic)', 'sněženky u popelnic': 'Jaro (Sněženky u popelnic)'}
sl = collections.Counter(); sl_koncerty = set(); z_tabulky = collections.defaultdict(list)
listy = [n for n in ('Playlisty', 'Setlisty') if n in wb.sheetnames]
if listy:
    w2 = wb[listy[0]]; H2 = [c.value for c in w2[1]]
    for r in w2.iter_rows(min_row=2, values_only=True):
        x = dict(zip(H2, r))
        if x.get('Písnička'):
            z_tabulky[str(datum(x.get('Datum')))].append((x.get('Pořadí') or 0, x['Písnička'].strip()))
for d, p in z_tabulky.items():
    if not mat[d]['pisne']: mat[d]['pisne'] = [s for _, s in sorted(p)]
for d, m in mat.items():
    if m['pisne']:
        sl_koncerty.add(d)
        m['pisne'] = [PISEN_ALIAS.get(s.lower(), s) for s in m['pisne']]
        for s in m['pisne']: sl[s] += 1
# --- nahrávky písniček: nejnovější ze zkušebny a ze studia (jen pro kapelu, odkazy na Disk) ---
# Zkušebna: Písničky/Zkušebna/RRRR/RRRR-MM-DD Název písničky[ N].ext
# Studio:   Písničky/Studio a desky/RRRR[-MM] Název nahrávání/…/[NN-]Název písničky[ - studio RR - mix N].ext
#           nebo o úroveň hlouběji v souhrnné složce desky: Studio a desky/RRRR … deska/RRRR[-MM] Název nahrávání/…
# Název souboru bez data a čísla stopy = název písničky; varianty názvů ve VARIANTY.
def fmt(d):
    return d.strftime('%-d. %-m. %Y') if isinstance(d, dt.date) else str(d)
def bez_hacku(t): return re.sub(r'[^a-z0-9]', '', __import__('unicodedata').normalize('NFKD', t).encode('ascii', 'ignore').decode().lower())
AUDIO = re.compile(r'\.(mp3|wav|m4a|aac|flac|ogg|opus)$', re.I)
def kmen(nazev):  # „2024-02-10_Jihlavská Ganga.aac“ → „jihlavskaganga“
    n = AUDIO.sub('', nazev); n = re.sub(r'^\d{4}(-\d{2}){0,2}[ _]*', '', n); n = re.sub(r'^\d{1,2}\s*-\s*', '', n)
    return bez_hacku(n.replace('_', ' '))
def verze(nazev):
    c = re.findall(r'(?:mix|verze)?\s*(\d+)\.?\s*(?:mix|verze)?', AUDIO.sub('', re.sub(r'^\d{4}(-\d{2}){0,2}|^\d{1,2}\s*-', '', nazev)))
    return int(c[-1]) if c else 1
nahravky_zk = [f for f in lsjson('Písničky/Zkušebna', cas=True) if not f['IsDir'] and AUDIO.search(f['Name'])
               and DATUM.match(f['Name'][:7] + '-01') and not re.search(r'K určení|Celá zkouška', f['Path'])]
nahravky_st = [f for f in lsjson('Písničky/Studio a desky') if not f['IsDir'] and AUDIO.search(f['Name'])
               and not re.search(r'STOPY|mixdown', f['Path'], re.I)]
# souhrnná složka desky („2026 rozpracovaná 2. deska/2024 1. dvojsingl – …/WAV/…“): nahrávání je až podsložka
# s rokem na začátku, souhrnnou úroveň z cesty vynechá; plnou cestu nechá v 'Plna' (stahování v tempa.py)
for f in nahravky_st:
    c = f['Path'].split('/')
    if len(c) > 2 and 'deska' in c[0].lower() and re.match(r'\d{4}', c[1]): f['Plna'] = f['Path']; f['Path'] = '/'.join(c[1:])
# při stejném dni a verzi má přednost bezztrátový WAV (Disk ho přehraje) před kopií v Opusu a dalšími formáty
zk_klic = lambda f: (f['Name'][:10], verze(f['Name']), f['Name'].lower().endswith('.wav'))
# novější nahrávání; finální stopy (přímo ve složce nahrávání nebo v WAV/MP3) před pracovními mixy v jiných podsložkách
st_klic = lambda f: (f['Path'].split('/')[0][:7], len(f['Path'].split('/')) == 2 or f['Path'].split('/')[1] in ('WAV', 'MP3'), verze(f['Name']), f['Name'].lower().endswith('.mp3'))

# --- katalog písniček: playlisty + nahrávky ze zkušebny a ze studia + texty + videoklipy ---
# Název písničky z názvu souboru: bez data, čísla stopy, verze, mixu, závorek a „[přepis whisper]“.
# Různé názvy téže písničky sjednotí VARIANTY (klíč = název bez háčků a mezer).
VARIANTY = {'jaro': 'Jaro (Sněženky u popelnic)', 'snezenkyupopelnic': 'Jaro (Sněženky u popelnic)',
            'titanivtartaru': 'Titáni', 'gember': 'Gambler', 'spravnejcas': 'Je správnej čas',
            'blinky': 'Blinky 182', 'reggae': 'Sluneční reggae', 'slavaslavaslunci': 'Sluneční reggae', 'houby': 'Otrávená', 'zitrauzlidinebudou': 'Lachtan', 'jeronimo': 'Geronimo'}
MESICE = 'leden|únor|březen|duben|květen|červen|červenec|srpen|září|říjen|listopad|prosinec'
def nazev_pisne(nazev):
    n = re.sub(r'\.[A-Za-z0-9]{2,5}$', '', nazev).replace('_', ' ')
    n = re.sub(r'^\d{4}(-\d{2}){0,2}\s*', '', n); n = re.sub(r'^\d{1,2}\s*-\s*', '', n)
    n = re.sub(r'^\[[^]]*\]\s*|^(Pozor\s+)?mamut\s*-\s*', '', n, flags=re.I)
    n = re.sub(r'\s*-?\s*mastered$', '', n, flags=re.I)  # MAMUT - SOUSTRUZNICE 2 Mastered → Soustružnice
    n = re.sub(r'\s+[–-]\s+videoklip.*$', '', n, flags=re.I)
    n = re.sub(r'\s*\(.*?\)', '', n); n = re.sub(r'\s+-\s+studio.*$|\s+mix\s*\d+$|\s+\d+\.?\s*(mix|verze)$', '', n, flags=re.I)
    n = re.sub(rf'\s+({MESICE})\s+\d{{4}}$', '', n, flags=re.I); n = re.sub(r'\s+\d+$', '', n).strip(' -')
    return n[:1].upper() + n[1:]
# veřejné odkazy a poznámky k písničkám (ručně)
PISNE_EXTRA = {
    'Prior': dict(pozn='Nahráno na desce Aftu', odkazy=[('YouTube (AFT)', 'https://www.youtube.com/watch?v=fSoc_gfuWu8')]),
    'Eskymačka': dict(pozn='Nahráno na desce Aftu', odkazy=[('YouTube (AFT)', 'https://www.youtube.com/watch?v=Tr0LODnu8Lc')]),
}
# jedna nahrávka se dvěma písničkami za sebou → přiřadí se oběma
VICE_PISNI = {'atvladnezenstvozitrauzlidistejnenebudou': ['Ať vládnou ženy', 'Lachtan']}
def pisne_souboru(nazev): n = nazev_pisne(nazev); return VICE_PISNI.get(bez_hacku(n), [n])
def klic_pisne(n): return bez_hacku(VARIANTY.get(bez_hacku(n), n))
katalog = {}
def pisen(n, priorita):  # vrátí záznam; vyhrává jméno s nejvíc diakritikou, při shodě z lepšího zdroje (playlist > text > nahrávka)
    k = klic_pisne(n); jm = VARIANTY.get(bez_hacku(n), n)
    z = katalog.setdefault(k, dict(p=jm, pr=priorita, n=0, hrano=[], zk=[], st=[], text=None, koncept=None, klip=None, text_d=''))
    diakr = lambda x: sum(not c.isascii() for c in x)  # víc diakritiky = pečlivěji napsané jméno, pak lepší zdroj
    lepsi = (diakr(jm), priorita) > (diakr(z['p']), z['pr'])
    if lepsi: z['p'], z['pr'] = jm, priorita
    return z
po_koncertech = {str(r['d']): r for r in kon}
for d, m in mat.items():
    for s_ in m['pisne']:
        z = pisen(s_, 3); z['n'] += 1; z['hrano'].append(d)
for f in nahravky_zk:
    for n in pisne_souboru(f['Name']): pisen(n, 1)['zk'].append(f)
for f in nahravky_st:
    for n in pisne_souboru(f['Name']): pisen(n, 0)['st'].append(f)
for f in lsjson('Písničky/Texty', cas=True):
    if f['IsDir']: continue
    # „Geronimo_text_všechny_verze.md“ → Geronimo
    z = pisen(re.sub(r'\s+(text|všechny verze)\b.*$', '', nazev_pisne(f['Name']), flags=re.I), 2)
    # Google dokument / docx se otevře v Dokumentech, txt, md, pdf i obrázek (fotka textu) v náhledu Disku
    doc = f['Name'].lower().endswith('.docx')
    url = ('https://docs.google.com/document/d/{}/edit' if doc else DRIVE_F).format(f['ID'])
    druh = 'koncept' if 'Koncept' in f['Path'] else 'pro DistroKid' if 'DistroKid' in f['Path'] else 'fotka' if OBR.search(f['Name']) else 'text'
    z.setdefault('texty', []).append(dict(t=f['Name'], url=url, druh=druh))
    if 'Koncept' in f['Path']: z['koncept'] = url; z['koncept_d'] = f['Name'][:10]
    else:
        # nejnovější datovaná verze vyhrává; mezi nedatovanými má přednost dokument před md, txt a fotkou
        kl = (f['Name'][:10] if DATUM.match(f['Name']) else '', doc)
        if not z['text'] or kl > z['text_kl']: z['text'] = url; z['text_kl'] = kl
        # datum textu: z názvu, jinak poslední úprava dokumentu
        z['text_d'] = max(z['text_d'], DATUM.match(f['Name']).group(1) if DATUM.match(f['Name']) else f['ModTime'][:10])
for f in lsjson('Písničky/Videoklipy'):
    if not f['IsDir'] and VID.search(f['Name']) and '/' not in f['Path']: pisen(nazev_pisne(f['Name']), 1)['klip'] = DRIVE_F.format(f['ID'])
def koncert_kratce(d):
    r = po_koncertech.get(d); return f"{fmt(r['d'])} {cisti_mesto(r['mesto'])}" if r else d
# --- videa z koncertů u písniček ---
# Fotky a videa/RRRR/RRRR-MM-DD Místo, akce/RRRR-MM-DD Místo, akce – (nebo -) Písnička[ + Písnička] [(asi)] [(kus)] (autor) NN.mp4
# Za pomlčkou písnička (víc v jednom videu přes „ + “), „(asi)“ = nejisté, „(kus)“/„(útržek)“ = jen část písničky.
# Druh místo písničky (sestřih, koncert, rozhovor…) se k písničkám nepřiřazuje, video jiné kapely (jméno z evidence koncertů) se vynechá. Video bez písničky jde do „K určení“.
# covery, které nehrajeme pravidelně: do katalogu písniček nejdou (ve střípku playlistu ano)
COVERY = {'personaljesus', 'padesat'}
# video jiné kapely z koncertu („2025-03-22 Praha – Duhaj (Jana J.) 09.mov“): na web nepatří vůbec
# (písnička stejného jména jako kapela má přednost)
CIZI_KAPELY = ({bez_hacku(k) for k in kap} | {bez_hacku(k) for k in ALIAS}) - set(katalog)
DRUHY_VIDEA = {'sestrih', 'koncert', 'celykoncert', 'rozhovor', 'videopozvanka', 'zaznam', 'atmosfera', 'publikum'}
ZNACKY_VIDEA = {'asi', 'kus', 'útržek', 'utrzek', 'celá', 'cela'}
videa_neznama, videa_nepoznana = collections.defaultdict(list), []
stripky = collections.defaultdict(list)  # koncert bez playlistu: písničky z názvů videí (číslo videa, písnička, asi)
for f in fv:
    casti = f['Path'].split('/')
    if f['IsDir'] or not VID.search(f['Name']) or not re.fullmatch(r'\d{4}', casti[0]): continue
    m = DATUM.match(f['Name']) or (len(casti) > 2 and DATUM.match(casti[1]))
    if not m: continue
    d = m.group(1); jm = VID.sub('', f['Name'])
    zav = [z.strip() for z in re.findall(r'\(([^)]*)\)', jm)]
    autor = next((z for z in reversed(zav) if z.lower() not in ZNACKY_VIDEA), '')
    bez_zav = re.sub(r'\s*\([^)]*\)', '', jm).strip()
    nn = (re.search(r'\s(\d{1,3})$', bez_zav) or [None, ''])[1]
    # oddělovač písničky: pomlčka „ – “ i obyčejný spojovník „ - “ (tak se to píše na klávesnici)
    za = re.split(r'\s[–-]\s', bez_zav, maxsplit=1)
    za = re.sub(r'\s+\d{1,3}$', '', za[1]).strip() if len(za) > 1 else ''
    v = dict(url=DRIVE_F.format(f['ID']), s=d, k=koncert_kratce(d), nn=nn, autor='' if autor in ('neznámý', '') else autor,
             asi='asi' in [z.lower() for z in zav], kus=bool({'kus', 'útržek', 'utrzek'} & {z.lower() for z in zav}))
    if not za: videa_neznama[d].append(v); continue
    if bez_hacku(za) in DRUHY_VIDEA or bez_hacku(za) in CIZI_KAPELY: continue
    for n in za.split(' + '):
        stripky[d].append((int(nn) if nn else 999, n.strip(), v['asi']))
        if bez_hacku(n) in COVERY: continue
        if klic_pisne(n) in katalog: katalog[klic_pisne(n)].setdefault('videa', []).append(v)
        else: videa_nepoznana.append(f['Name'])
k_urceni = [dict(k=koncert_kratce(d), s=d, slozka=mat[d]['videa'], pisne=mat[d]['pisne'], videa=sorted(v, key=lambda x: x['nn']))
            for d, v in sorted(videa_neznama.items(), reverse=True)]
# obaly vydaných dvojsinglů: obrazky/obal-RRRR-MM-N-….jpg, ke kterým písničkám patří
OBALY = {bez_hacku(n): 'obrazky/' + o for o, ns in {
    'obal-2026-12-1-ganga-vstat.jpg': ['Jihlavská Ganga', 'Vstát a jít'],
    'obal-2026-12-2-kopretina-kladivarka.jpg': ['Poslední kopretina', 'Kladivářka'],
    'obal-2026-12-3-cas-muzy.jpg': ['Je správnej čas', 'Múzy']}.items() for n in ns if os.path.exists(TU + '/obrazky/' + o)}
katalog_web = []; detail = {}; vyber_tempa = {}
for kl, z in katalog.items():
    zk = max(z['zk'], key=zk_klic) if z['zk'] else None; st = max(z['st'], key=st_klic) if z['st'] else None
    vyber_tempa[kl] = (st, 'Písničky/Studio a desky') if st else (zk, 'Písničky/Zkušebna')
    hr = sorted(z['hrano'])
    # poslední záznam: nahrávka ze zkušebny, studio (měsíc nahrávání), text; koncepty z přepisu se nepočítají.
    # Nahrávka ze zkušebny se řadí stejně jako text podle toho, kdy přibyla na Disk (pozdější z data v názvu
    # a poslední úpravy), aby nově vybrané nahrávky posunuly písničku nahoru; zobrazí se ale datum zkoušky.
    dat = lambda t: re.match(r'\d{4}(-\d{2}){0,2}', t).group(0)
    zaznamy = [(max(dat(f['Name']), f.get('ModTime', '')[:10]), 'zkušebna', dat(f['Name'])) for f in z['zk']] \
              + [(dat(f['Path']), 'studio', dat(f['Path'])) for f in z['st']] \
              + ([(z['text_d'], 'text', z['text_d'])] if z['text_d'] else [])
    posl = max(zaznamy, default=('', '', ''))
    katalog_web.append(dict(p=z['p'], n=z['n'], prvne=hr and koncert_kratce(hr[0]), naposled=hr and koncert_kratce(hr[-1]),
        zk=zk and DRIVE_F.format(zk['ID']), zk_t=zk and zk['Name'], zk_n=len(z['zk']),
        st=st and DRIVE_F.format(st['ID']), st_t=st and st['Path'], st_rok=st and st['Path'].split('/')[0][:4],
        text=z['text'], koncept=z['koncept'], koncept_nov=bool(z['koncept'] and z.get('koncept_d', '') > z['text_d']), klip=z['klip'], zaznam=posl[0], zaznam_co=posl[1], zaznam_d=posl[2],
        videa=sorted(z.get('videa', []), key=lambda v: v['s'], reverse=True), obal=OBALY.get(bez_hacku(z['p'])),
        pozn=PISNE_EXTRA.get(z['p'], {}).get('pozn'), verejne=[dict(t=t, url=u) for t, u in PISNE_EXTRA.get(z['p'], {}).get('odkazy', [])]))
    katalog_web[-1]['id'] = kl
    # detail písničky (jen stránka Písničky): všechny koncerty, nahrávky, texty
    def misto_v_playlistu(d):
        ps = [klic_pisne(x) for x in mat[d]['pisne']]
        return [ps.index(kl) + 1, len(ps)] if kl in ps else None
    detail[kl] = dict(
        hrano=[dict(s=d, k=koncert_kratce(d), por=misto_v_playlistu(d), pl=[x['vel'] for x in mat[d]['playlist']],
                    fotky=mat[d]['fotky'], videa=mat[d]['videa']) for d in sorted(set(z['hrano']), reverse=True)],
        zk=[dict(s=dat(f['Name']), t=f['Name'], url=DRIVE_F.format(f['ID'])) for f in sorted(z['zk'], key=zk_klic, reverse=True)],
        st=[dict(r=f['Path'].split('/')[0], t='/'.join(f['Path'].split('/')[1:]), url=DRIVE_F.format(f['ID']),
                 fin=len(f['Path'].split('/')) == 2 or f['Path'].split('/')[1] in ('WAV', 'MP3')) for f in sorted(z['st'], key=st_klic, reverse=True)],
        texty=sorted(z.get('texty', []), key=lambda t: (['text', 'fotka', 'pro DistroKid', 'koncept'].index(t['druh']), t['t'])))
# tempo (BPM) z nejnovější studiové, jinak zkušebnové nahrávky; měření v cache data/tempa.json (viz tempa.py)
import tempa
TEMPA = tempa.tempa(vyber_tempa, ROOT)
for x in katalog_web:
    t = TEMPA.get(x['id']); x['bpm'] = t and t['bpm']; x['bpm_z'] = t and ('ověřeno ručně' if t['rucne'] else 'změřeno z nahrávky ' + t['zdroj'])
katalog_web.sort(key=lambda x: (-x['n'], bez_hacku(x['p'])))  # pro žebříček; stránka si řadí sama podle posledního záznamu
pisne = [x for x in katalog_web if x['n']]

# --- cesty: jen souhrny ---
cesty = dict(km=None)
if os.path.exists(CESTY):
    c = list(csv.DictReader(open(CESTY, encoding='utf-8'), delimiter='\t'))
    km = lambda x: (int(x['km_tam'] or 0), int(x['km_zpet'] or 0))
    tot = sum(sum(km(x)) for x in c)
    nej = max(c, key=lambda x: km(x)[0])
    benz = collections.Counter()
    for x in c:
        for z in re.findall(r'⛽ ([^,]+),', x['zastavky_tam'] + ';' + x['zastavky_zpet']): benz[z.strip()] += 1
    def odjezd_h(x):  # odjezd z koncertu v hodinách po poledni dne koncertu
        m = re.match(r'(\d+)\. (\d+):(\d+)', x['odjezd_z_koncertu'])
        if not m: return None
        den, h, mi = map(int, m.groups())
        return (h + mi / 60) + (24 if den != int(x['datum'][8:10]) else 0)
    pozde = max((x for x in c if odjezd_h(x) and odjezd_h(x) < 31), key=odjezd_h)
    def jm(x): return x['koncert'].split(' – ')[0] + ', ' + dt.date.fromisoformat(x['datum']).strftime('%-d. %-m. %Y')
    h = odjezd_h(pozde) % 24
    cesty = dict(km=round(tot, -2), n=len(c), nej_km=km(nej)[0] + km(nej)[1], nej=jm(nej),
                 pozde=f'{int(h)}:{int(round(h % 1 * 60)):02d}', pozde_kde=jm(pozde),
                 benz=benz.most_common(1)[0][0] if benz else None, benz_n=sum(benz.values()))
    # pro legraci: do kterého velkého města je z Jihlavy vzdušnou čarou podobně daleko
    MESTA = [('Lisabonu', 38.72, -9.14), ('Reykjavíku', 64.15, -21.94), ('Moskvy', 55.76, 37.62), ('Istanbulu', 41.01, 28.98),
             ('Káhiry', 30.04, 31.24), ('Teheránu', 35.69, 51.39), ('Dubaje', 25.20, 55.27), ('Almaty', 43.24, 76.89),
             ('Lagosu', 6.52, 3.38), ('Dillí', 28.61, 77.21), ('Nairobi', -1.29, 36.82), ('Bombaje', 19.08, 72.88),
             ('New Yorku', 40.71, -74.01), ('Montrealu', 45.50, -73.57), ('Pekingu', 39.90, 116.40), ('Bangkoku', 13.76, 100.50),
             ('Kapského Města', -33.92, 18.42), ('Tokia', 35.68, 139.69), ('Rio de Janeira', -22.91, -43.17), ('Los Angeles', 34.05, -118.24)]
    def vzd(la, lo, la2=49.3961, lo2=15.5912):
        f1, f2, dl = map(math.radians, (la, la2, lo2 - lo))
        return 6371 * math.acos(min(1, math.sin(f1) * math.sin(f2) + math.cos(f1) * math.cos(f2) * math.cos(dl)))
    mesto, km_m = min(((m, vzd(la, lo)) for m, la, lo in MESTA), key=lambda t: abs(t[1] - tot))
    mesto2, km_m2 = min(((m, vzd(la, lo)) for m, la, lo in MESTA), key=lambda t: abs(2 * t[1] - tot))
    cesty.update(srov=mesto, srov_km=int(round(km_m, -2)), srov2=mesto2, srov2_km=int(round(km_m2, -2)))

def sestava_web(t):
    # na web jen odchylky od běžné sestavy
    t = re.sub(r'^s Ivkou(\s*\(asi\))?[;,]?\s*', '', t)
    t = t.replace('bez Ivky', 'nehrála Ivka').replace('místo Pavla bubnoval Vorel', 'nehrál Pavel, bubnoval Vorel')
    t = t.replace('bez Zdeňka J. (sax)', 'nehrál Zdeněk J. (saxofon)').replace('(basa Vóďa)', '').replace('bez saxofonu (Zdeněk J.)', 'nehrál Zdeněk J. (saxofon)')
    t = t.strip()
    return t[:1].upper() + t[1:] if t else ''
from PIL import Image
def dhash(cesta):
    g = Image.open(TU + '/' + cesta).convert('L').resize((9, 8)); px = list(g.getdata())
    return sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] < px[(i // 8) * 9 + i % 8 + 1])
def bez_hacku(t): return re.sub(r'[^a-z0-9]', '', __import__('unicodedata').normalize('NFKD', t).encode('ascii', 'ignore').decode().lower())
def klice(r):  # podle čeho se pozná, že soubor patří k tomuto koncertu: město a začátek názvu akce
    k = [cisti_mesto(r['mesto'])] + [re.split(r'[–(,]', r['akce'])[0]]
    return [bez_hacku(x) for x in k if len(bez_hacku(x)) >= 3]
def materialy(r):
    d = str(r['d']); m = mat.get(d)
    if not m: return {}
    souse = [k for k in kon if str(k['d']) == d]
    def patri(src):  # víc koncertů v jeden den: soubor patří tomu, jehož místo nebo akce je v názvu
        if len(souse) < 2: return True
        s = bez_hacku(src); kdo = [k for k in souse if any(x in s for x in klice(k))]
        return not kdo or r in kdo
    plak, otisky = [], []
    for p in sorted((p for p in m['plakaty'] if patri(p['src'])), key=lambda p: -os.path.getsize(TU + '/' + p['vel'])):
        h = dhash(p['mal'])
        if any(bin(h ^ o).count('1') <= 6 for o in otisky): continue  # stejný plakát v jiné verzi: nechá se největší
        otisky.append(h); plak.append(dict(mal=p['mal'], vel=p['vel']))
    out = dict(plakaty=plak, playlist=[dict(vel=p['vel']) for p in m['playlist'] if patri(p['src'])],
               pisne=m['pisne'] if patri('') or len(souse) < 2 else m['pisne'],
               fotky=m['fotky'] if patri(m['zdroj'].get('fotky', '')) else None,
               videa=m['videa'] if patri(m['zdroj'].get('videa', '')) else None,
               pozvanky=[p['url'] for p in m['pozvanky'] if patri(p['src'])])
    # střípek playlistu z názvů videí (jen když papírový playlist chybí); pořadí podle čísel videí
    if not m['pisne'] and stripky.get(d) and patri(m['zdroj'].get('videa', '')):
        vid = {}
        for nn, n, asi in sorted(stripky[d]):
            jm = katalog[klic_pisne(n)]['p'] if klic_pisne(n) in katalog else n
            vid[jm] = vid.get(jm, True) and asi
        out['strip'] = [dict(p=n, asi=a) for n, a in vid.items()]
    return {k: v for k, v in out.items() if v}
seznam = [dict(d=fmt(r['d']), r=rok(r), s=str(r['d']), mesto=r['mesto'], akce=r['akce'], kapely=', '.join(r['kapely']), sestava=sestava_web(r['sestava']), odkazy=r['odkazy'], m=materialy(r))
          for r in sorted(kon, key=lambda r: str(r['d']), reverse=True)]
budouci = [dict(d=fmt(r['d']), mesto=r['mesto'], akce=r['akce']) for r in sorted(plan, key=lambda r: str(r['d']))
           if isinstance(r['d'], dt.date) and r['d'] >= dt.date.today()]

SESTAVA = [  # kdo kdy přišel a odešel; první koncerty podle evidence; bývalí členové na konci
    dict(j='Koks', n='kytara', od='od začátku'),
    dict(j='Zenk', n='zpěv', od='od začátku'),
    dict(j='Pavel', n='bicí', od='od začátku'),
    dict(j='Olda', n='basa', od='od 3. 3. 2018', pozn='první koncert v Pelhřimově'),
    dict(j='Zdeněk J.', n='saxofon', od='od prosince 2022', pozn='poprvé se o jeho přidání mluvilo na koncertě ve Zborné 10. 12. 2022'),
    dict(j='Ivka', n='pozoun', od='od 7. 6. 2025', pozn='první koncert na Pikniku na Keťásku v Jihlavě'),
    dict(j='Vóďa', n='basa', od='6. 8. 2016 – 5. 5. 2018', pozn='první basák, na rozlučce v Bezvědomí hrál půl koncertu; ještě jednou na svých narozeninách v Jamném 17. 5. 2025'),
]
prvni = min((r for r in kon if isinstance(r['d'], dt.date)), key=lambda r: r['d'])
DATA = dict(sestava=SESTAVA, prvni=dict(akce=re.split(r' – ', prvni['akce'])[0], mesto=cisti_mesto(prvni['mesto'])), n=len(kon), mest=len(mista), kapel=len(kap), od=r0, roky=po_letech, dny=po_dnech, mapa=mapa,
            kapely=kapely[:15], pisne=pisne, playlistu=len(sl_koncerty), cesty=cesty, seznam=seznam,
            budouci=budouci, aktualizace=dt.date.today().strftime('%-d. %-m. %Y'),
            nejvic=dict(n=max(x['n'] for x in po_letech), r=[x['r'] for x in po_letech if x['n'] == max(y['n'] for y in po_letech)]))

obrys = json.load(open(TU + '/data/cz_obrys.json'))
logo = open(LOGO, encoding='utf-8').read()
ikona = '<link rel="icon" href="data:image/webp;base64,' + base64.b64encode(open(TU + '/data/logo.webp', 'rb').read()).decode() + '">\n'
STRANKY = [('index.html', 'Koncerty'), ('pisnicky.html', 'Písničky'), ('diskografie.html', 'Diskografie'), ('distribuce.html', 'Vydávání'),
           ('penize.html', 'Peníze'), ('zkusebna.html', 'Zkušebna'), ('poslechy.html', 'Poslechy'), ('katalog.html', 'Katalog'), ('https://pavelnovak-lab.github.io/pozor-mamut-merch/', 'Trička')]
import lastfm
if not (lastfm.klic() or os.path.exists(lastfm.SNIMEK)):  # Poslechy v menu, až budou data z last.fm
    STRANKY = [s for s in STRANKY if s[0] != 'poslechy.html']
# motiv: světlý ve dne / tmavý v noci podle slunce, telefon s tmavým režimem vždy tmavý (motiv.js, kopie v merch/template.html);
# skript v <head> (bez probliknutí) obsluhuje i kliknutí na tlačítko .motiv v menu
MOTIV_HEAD = '<script>\n' + open(TU + '/motiv.js', encoding='utf-8').read() + '</script>\n'
MOTIV_BTN = '<button class="motiv" type="button" title="Přepnout světlý a tmavý motiv" aria-label="Přepnout světlý a tmavý motiv"><svg class="mesic" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg><svg class="slunce" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>'
MOTIV_JS = ''
def nav(sablona):
    tady = {'template.html': 'index.html', 'template-pisnicky.html': 'pisnicky.html', 'template-distribuce.html': 'distribuce.html', 'template-diskografie.html': 'diskografie.html', 'template-penize.html': 'penize.html', 'template-zkusebna.html': 'zkusebna.html', 'template-poslechy.html': 'poslechy.html', 'template-katalog.html': 'katalog.html'}[sablona]
    return ('<nav class="podstr" aria-label="Stránky">' + ''.join(
        f'<a href="{u}"' + (' aria-current="page"' if u == tady else '') + f'>{t}</a>' for u, t in STRANKY) + MOTIV_BTN + '</nav>')
def stranka(sablona, data):
    html = open(TU + '/' + sablona, encoding='utf-8').read().replace('__NAV__', nav(sablona))
    html = html.replace('__STYLE__', styl).replace('__DATA__', json.dumps(data, ensure_ascii=False)).replace('__OBRYS__', json.dumps(obrys)).replace('__LOGO__', logo)
    hlava, telo = html.split('<header', 1)
    return html, ('<!doctype html>\n<html lang="cs">\n<head>\n<meta charset="utf-8">\n'
                  '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
                  + MOTIV_HEAD + ikona + hlava + '</head>\n<body>\n<header' + telo + '\n' + MOTIV_JS + '</body>\n</html>\n')
styl = re.search(r'<style>(.*?)</style>', open(TU + '/template.html', encoding='utf-8').read(), re.S).group(1)
html, cela = stranka('template.html', DATA)
open(TU + '/nahled.html', 'w', encoding='utf-8').write(html)  # fragment pro náhled v Artifactu
open(TU + '/index.html', 'w', encoding='utf-8').write(cela)
open(TU + '/pisnicky.html', 'w', encoding='utf-8').write(stranka('template-pisnicky.html', dict(
    katalog=katalog_web, detail=detail, playlistu=len(sl_koncerty), k_urceni=k_urceni, aktualizace=DATA['aktualizace']))[1])
open(TU + '/distribuce.html', 'w', encoding='utf-8').write(stranka('template-distribuce.html', {})[1])  # ručně psaný obsah
open(TU + '/diskografie.html', 'w', encoding='utf-8').write(stranka('template-diskografie.html', {})[1])  # ručně psaný obsah
import penize  # tabulky z Disku Kapela/Peníze; při chybě stránku nechá být, ať nespadne celý web
try:
    open(TU + '/penize.html', 'w', encoding='utf-8').write(stranka('template-penize.html', {})[1]
        .replace('__PENIZE__', penize.sestav(ROOT)).replace('__AKT__', DATA['aktualizace']))
except Exception as ex:
    print('penize.html se nepodařilo sestavit:', ex)
import kalendar  # nejbližší akce z kapelního kalendáře (gog); bez spojení vezme poslední snímek
try:
    open(TU + '/zkusebna.html', 'w', encoding='utf-8').write(stranka('template-zkusebna.html', {})[1]
        .replace('__AKCE__', kalendar.sestav()).replace('__AKT__', DATA['aktualizace']))
except Exception as ex:
    print('zkusebna.html se nepodařilo sestavit:', ex)
# lastfm: poslechovost z last.fm; bez klíče a bez snímku stránku vynechá
try:
    obsah, kdy = lastfm.sestav()
    open(TU + '/poslechy.html', 'w', encoding='utf-8').write(stranka('template-poslechy.html', {})[1]
        .replace('__POSLECHY__', obsah).replace('__AKT__', kdy))
except Exception as ex:
    print('poslechy.html se nepodařilo sestavit:', ex)
# katalog: filmy, alba, knihy, noty z Disku s hodnoceními (generátor a data v ~/Dropbox/Kapela/katalog, mimo repo);
# jen seznam titulů, žádné odkazy ke stažení. Při chybě nechá poslední katalog.html být.
try:
    sys.path.insert(0, os.path.expanduser('~/Dropbox/Kapela/katalog'))
    import katalog
    open(TU + '/katalog.html', 'w', encoding='utf-8').write(katalog.stranka(katalog.sestav(tise=True), nav('template-katalog.html')))
except Exception as ex:
    print('katalog.html se nepodařilo sestavit:', ex)
print(f'concerts.csv: {concerts_csv()} koncertů pro pozormamut.cz')
print(f'index.html: {len(kon)} koncertů, {len(mista)} míst, {len(kap)} kapel, km {cesty.get("km")}; pisnicky.html: {len(katalog_web)} písniček')
bez_koncertu = sorted({m['zdroj'][k] for d, m in mat.items() for k in ('fotky', 'videa')
                       if m['zdroj'].get(k) and d not in {str(r['d']) for r in kon}
                       and not re.search(r'zkušebn|nahrávání|studio', m['zdroj'][k], re.I)})
if playlist_necitelne:
    print('\nNa web se nedostalo (Playlisty):')
    for p in playlist_necitelne: print('  playlist web nepřečte (chce .txt nebo fotku), chybí .txt ani fotka se stejným datem:', p)
if videa_nepoznana:
    print('\nVideo s písničkou, kterou web nezná (překlep? nebo doplnit VARIANTY):')
    for p in videa_nepoznana: print('  ', p)
if nezarazene or bez_koncertu:
    print('\nNa web se nedostalo (Fotky a videa):')
    for p in nezarazene: print('  název nezačíná datem RRRR-MM-DD:', p)
    for p in bez_koncertu: print('  datum není v tabulce koncertů:', p)
