"""Přehrání a výdělky Pozor Mamut z podrobného výpisu DistroKidu (Bank → „See Excruciating Detail“).

Výpis (zip s results.csv) se ukládá do ~/Dropbox/Kapela/Statistiky/excruciating_details_*.zip.
nacti() vezme nejnovější zip, sečte ho a souhrn uloží do data/distrokid.json (surový výpis do repa
nejde); když zip chybí, použije poslední souhrn. sekce() vrátí HTML pro stránku Poslechy.
"""
import collections, csv, glob, html, io, json, os, re, zipfile

TU = os.path.dirname(os.path.abspath(__file__))
SOUHRN = os.path.join(TU, 'data', 'distrokid.json')
VYPISY = os.path.expanduser('~/Dropbox/Kapela/Statistiky/excruciating_details_*.zip')

# skupiny služeb do tabulky (pořadí = priorita při hledání) a do grafu (5 barev, zbytek „Ostatní“)
SLUZBY = [('YouTube a YouTube Music', r'^YouTube'), ('Spotify', r'^Spotify'),
          ('Facebook a Instagram', r'^Facebook'), ('iTunes (koupě)', r'^iTunes$'),
          ('Apple Music', r'^Apple Music|^iTunes Match'), ('Tidal', r'^Tidal'),
          ('Čínské služby (Tencent, NetEase)', r'Tencent|NetEase'), ('Amazon Music', r'^Amazon'),
          ('TikTok', r'^TikTok'), ('Ostatní', r'.')]
GRAF = ['YouTube a YouTube Music', 'Spotify', 'Facebook a Instagram', 'Apple Music']
ZEME = dict(CZ='Česko', SK='Slovensko', US='USA', DE='Německo', CN='Čína', RU='Rusko', ES='Španělsko',
            IN='Indie', HU='Maďarsko', UA='Ukrajina', JP='Japonsko', MX='Mexiko', CA='Kanada', BR='Brazílie',
            EC='Ekvádor', IT='Itálie', CL='Chile', RS='Srbsko', PL='Polsko', TH='Thajsko', EG='Egypt',
            CO='Kolumbie', AR='Argentina', AT='Rakousko', GB='Velká Británie', FR='Francie', NL='Nizozemsko')


def skupina(store):
    return next(n for n, vz in SLUZBY if re.search(vz, store))


def souhrn_z_csv(radky):
    s = dict(prehrani=0, usd=0.0, sluzby={}, pisnicky={}, zeme={}, ctvrtleti={}, koupe_alba=[])
    sl = collections.defaultdict(lambda: [0, 0.0]); pi = collections.defaultdict(lambda: [0, 0.0])
    ze = collections.Counter(); ct = collections.defaultdict(collections.Counter)
    vlozeno, mesice = [], []
    for r in radky:
        q, usd = int(r['Quantity'] or 0), float(r['Earnings (USD)'] or 0)
        g = skupina(r['Store'])
        s['usd'] += usd; sl[g][1] += usd
        vlozeno.append(r['Date Inserted']); mesice.append(r['Sale Month'])
        if r['Source Type'] == 'Album':  # koupě celé desky, ne přehrání
            sl[g][0] += q  # v tabulce služeb jako kus
            s['koupe_alba'].append(dict(mesic=r['Sale Month'], obchod=r['Store'], titul=r['Title'], usd=round(usd, 2)))
            continue
        s['prehrani'] += q; sl[g][0] += q
        pi[r['Title']][0] += q; pi[r['Title']][1] += usd
        ze[r['Country of Sale']] += q
        rok, mes = r['Sale Month'].split('-')
        ct[f'{rok}-Q{(int(mes) - 1) // 3 + 1}'][g if g in GRAF else 'Ostatní'] += q
    s['usd'] = round(s['usd'], 2)
    s['sluzby'] = {k: [v[0], round(v[1], 4)] for k, v in sl.items()}
    s['pisnicky'] = {k: [v[0], round(v[1], 4)] for k, v in pi.items()}
    s['zeme'] = dict(ze)
    s['ctvrtleti'] = {k: dict(v) for k, v in sorted(ct.items())}
    s['od'], s['do'], s['vypis'] = min(mesice), max(mesice), max(vlozeno)
    return s


def nacti():
    zipy = sorted(glob.glob(VYPISY), key=os.path.getmtime)
    if zipy:
        with zipfile.ZipFile(zipy[-1]) as z:
            jmeno = next(n for n in z.namelist() if n.lower().endswith('.csv'))
            radky = list(csv.DictReader(io.TextIOWrapper(z.open(jmeno), encoding='utf-8-sig')))
        s = souhrn_z_csv(radky)
        s['soubor'] = os.path.basename(zipy[-1])
        os.makedirs(os.path.dirname(SOUHRN), exist_ok=True)
        json.dump(s, open(SOUHRN, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        return s
    if os.path.exists(SOUHRN):
        s = json.load(open(SOUHRN, encoding='utf-8'))
        if 'prehrani' in s:
            return s
    return None


def cislo(n):
    return f'{n:,}'.replace(',', ' ')


def usd(x, m=2):
    return f'{x:.{m}f}'.replace('.', ',')


def datum(iso):
    r, m, d = iso.split('-')
    return f'{int(d)}. {int(m)}. {r}'


MESICE = 'leden únor březen duben květen červen červenec srpen září říjen listopad prosinec'.split()
MES_GEN = 'ledna února března dubna května června července srpna září října listopadu prosince'.split()
MES_LOK = 'lednu únoru březnu dubnu květnu červnu červenci srpnu září říjnu listopadu prosinci'.split()


def graf(s):
    """Skládaný sloupcový graf přehrání po čtvrtletích (HTML, žádná knihovna)."""
    e = html.escape
    roky = range(int(s['od'][:4]), int(s['do'][:4]) + 1)
    od_q = (int(s['od'][5:7]) - 1) // 3 + 1
    do_q = (int(s['do'][5:7]) - 1) // 3 + 1
    q = [f'{r}-Q{k}' for r in roky for k in range(1, 5)
         if not (r == roky[0] and k < od_q) and not (r == roky[-1] and k > do_q)]
    vrstvy = GRAF + ['Ostatní']
    tot = {k: sum(s['ctvrtleti'].get(k, {}).values()) for k in q}
    mx = max(tot.values()) or 1
    posl_mes = int(s['do'][5:7])
    sl, popisky = [], []
    for k in q:
        d = s['ctvrtleti'].get(k, {})
        r, c = k.split('-Q')
        nazev = f'{c}. čtvrtletí {r}'
        if k == q[-1] and posl_mes % 3:
            nazev += f' (zatím jen do: {MESICE[posl_mes - 1]})'
        tip = f'{nazev}: {cislo(tot[k])} přehrání' + ''.join(
            f' · {v} {cislo(d[v])}' for v in vrstvy if d.get(v))
        seg = ''.join(f'<i class="s{i}" style="flex:{d[v]}"></i>' for i, v in enumerate(vrstvy) if d.get(v))
        sl.append(f'<div class="qcol" tabindex="0" data-tip="{e(tip)}" aria-label="{e(tip)}">'
                  f'<div class="qstack" style="height:{tot[k] / mx * 100:.1f}%">{seg}</div></div>')
    for r in roky:
        n = sum(1 for k in q if k.startswith(str(r)))
        popisky.append(f'<span style="grid-column:span {n}">{r if n > 1 else str(r)[2:]}</span>')
    legenda = ''.join(f'<span><i class="s{i}"></i>{e(v)}</span>' for i, v in enumerate(vrstvy))
    return (f'<div class="qwrap"><div class="qmax">{cislo(mx)}</div>'
            f'<div class="qgraf" style="--qn:{len(q)}" role="img" aria-label="Přehrání po čtvrtletích">{"".join(sl)}</div>'
            f'<div class="qroky" style="--qn:{len(q)}" aria-hidden="true">{"".join(popisky)}</div></div>'
            f'<p class="qinfo" id="qinfo" aria-live="polite">Najeď nebo ťukni na sloupec.</p>'
            f'<div class="key qkey">{legenda}</div>'
            '<p class="sub">Spotify od dubna 2024 chybí: platí jen za skladby s aspoň 1 000 přehráními za 12 měsíců, '
            'žádná naše na to nemá, a DistroKid proto nic nevykazuje. Poslechy jsou vidět jen ve Spotify for Artists '
            '(<a href="distribuce.html#platby">Jak služby platí</a>).</p>')


def sekce():
    s = nacti()
    if not s:
        return []
    e = html.escape
    zem = {k: v for k, v in s['zeme'].items() if k not in ('OU', 'OT', 'ZZ', '')}
    sl = sorted(s['sluzby'].items(), key=lambda kv: (kv[0].startswith('iTunes (koupě)'), kv[0] == 'Ostatní', -kv[1][0], -kv[1][1]))
    pi = sorted(s['pisnicky'].items(), key=lambda kv: -kv[1][0])
    za1000 = s['usd'] - sum(a['usd'] for a in s['koupe_alba'])
    h = ['<section>', '<h2>Přehrání ze streamovacích služeb</h2>',
         f'<p class="lead">Všechna přehrání desky <i>Super zvíře</i>, za která DistroKid dostal vyúčtování, '
         f'od {MES_GEN[int(s["od"][5:7]) - 1]} {s["od"][:4]} do {MES_GEN[int(s["do"][5:7]) - 1]} {s["do"][:4]}.</p>',
         '<div class="kpis">'
         f'<div class="kpi"><b>{cislo(s["prehrani"])}</b><span>přehrání</span></div>'
         f'<div class="kpi"><b>{usd(s["usd"])}&nbsp;$</b><span>vyděláno</span></div>'
         f'<div class="kpi"><b>{usd(za1000 / s["prehrani"] * 1000)}&nbsp;$</b><span>průměrně za 1&nbsp;000 přehrání</span></div>'
         f'<div class="kpi"><b>{len(zem)}</b><span>zemí</span></div>'
         '</div>', '<h3>Po čtvrtletích</h3>', graf(s), '</section>']
    # služby
    nmax = sl[0][1][0] or 1
    rows = []
    for n, (q, u) in sl:
        koupe = n.startswith('iTunes (koupě)')
        rows.append(f'<tr><td>{e(n)}</td><td class="n">{cislo(q) + (" ks" if koupe else "")}</td>'
                    f'<td class="g" aria-hidden="true"><span class="t"><i style="width:{q / nmax * 100:.1f}%"></i></span></td>'
                    f'<td class="n">{usd(u)}</td>'
                    f'<td class="n">{"–" if koupe or q < 50 else usd(u / q * 1000)}</td></tr>')
    h += ['<section>', '<h2>Podle služeb</h2>',
          '<p class="lead">Nejvíc se Mamut poslouchá na Spotify, nejvíc ale vydělá YouTube: každá služba platí za přehrání jinak. '
          'Sloupec „za 1 000“ je výdělek za tisíc přehrání (u služeb s méně než 50 přehráními nemá smysl).</p>'
          if sl[0][0] == 'Spotify' else '<p class="lead">Každá služba platí za přehrání jinak, viz sloupec „za 1 000“.</p>',
          '<div class="tbl"><table class="lfm dk"><thead><tr><th>Služba</th><th class="n">Přehrání</th>'
          '<th class="g" aria-hidden="true"></th><th class="n">USD</th><th class="n">za 1&nbsp;000</th></tr></thead><tbody>',
          *rows, '</tbody></table></div>']
    for a in s['koupe_alba']:
        spot = s['sluzby'].get('Spotify', [0, 0])
        h.append(f'<p>Celou desku si na {e(a["obchod"])} někdo koupil v {MES_LOK[int(a["mesic"][5:7]) - 1]} {a["mesic"][:4]} '
                 f'za {usd(a["usd"])} $' + (f', víc než všech {cislo(spot[0])} přehrání na Spotify dohromady ({usd(spot[1])} $)'
                                             if a['usd'] > spot[1] else '') + '.</p>')
    h.append('</section>')
    # písničky
    nmax = pi[0][1][0] or 1
    h += ['<section>', '<h2>Písničky</h2>', '<p class="lead">Přehrání ve všech službách dohromady.</p>',
          '<div class="tbl"><table class="lfm dk"><thead><tr><th class="n">#</th><th>Písnička</th><th class="n">Přehrání</th>'
          '<th class="g" aria-hidden="true"></th><th class="n">USD</th></tr></thead><tbody>']
    for i, (n, (q, u)) in enumerate(pi, 1):
        h.append(f'<tr><td class="n">{i}</td><td>{e(n)}</td><td class="n">{cislo(q)}</td>'
                 f'<td class="g" aria-hidden="true"><span class="t"><i style="width:{q / nmax * 100:.1f}%"></i></span></td>'
                 f'<td class="n">{usd(u)}</td></tr>')
    h += ['</tbody></table></div>', '</section>']
    # země
    ze = sorted(s['zeme'].items(), key=lambda kv: -kv[1])
    hlavni = [(k, v) for k, v in ze if k not in ('OU', 'OT', 'ZZ', '')][:6]
    zbytek = s['prehrani'] - sum(v for _, v in hlavni) - sum(v for k, v in ze if k in ('OU', 'OT', 'ZZ', ''))
    nezn = sum(v for k, v in ze if k in ('OU', 'OT', 'ZZ', ''))
    rr = [(ZEME.get(k, k), v) for k, v in hlavni]
    if zbytek: rr.append((f'dalších {len(zem) - len(hlavni)} zemí', zbytek))
    if nezn: rr.append(('neurčeno (služba zemi neuvádí)', nezn))
    h += ['<section>', '<h2>Odkud jsou posluchači</h2>',
          '<div class="tbl"><table class="lfm dk"><thead><tr><th>Země</th><th class="n">Přehrání</th><th class="n">Podíl</th>'
          '<th class="g" aria-hidden="true"></th></tr></thead><tbody>']
    for n, v in rr:
        p = v / s['prehrani'] * 100
        h.append(f'<tr><td>{e(n)}</td><td class="n">{cislo(v)}</td><td class="n">{usd(p, 1)} %</td>'
                 f'<td class="g" aria-hidden="true"><span class="t"><i style="width:{p:.1f}%"></i></span></td></tr>')
    h += ['</tbody></table></div>',
          f'<p class="sub">Podle podrobného výpisu z DistroKidu (Bank → „See Excruciating Detail“), vyúčtování do {datum(s["vypis"])}. '
          'Služby posílají vyúčtování se zpožděním 2–3 měsíců, poslední měsíce proto ještě přibudou.</p>', '</section>']
    return h
