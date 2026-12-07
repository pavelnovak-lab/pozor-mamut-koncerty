"""Stránka Peníze: Google tabulky z kapelního Disku Kapela/Peníze (kromě faktur) jako HTML tabulky.

Volá make.py. Tabulky se renderují obecně (bloky oddělené prázdnými sloupci), takže nový list nebo
nová tabulka ve složce se objeví sama. Z evidence triček jde na stránku jen tržba, náklad a bilance."""
import datetime as dt, html, io, json, re, subprocess
import openpyxl

SLOZKA = 'Kapela/Peníze/'
VYNECHAT = re.compile(r'objedn|faktur|kluboofk', re.I)   # faktura za Kluboofku a podobné doklady
TRICKA = re.compile(r'evidence trič', re.I)
KONCERT = re.compile(r'koncert|platby', re.I)
BEZ_SLOUPCU = {'Akce / poznámka', 'Kontrola'}

def e(t): return html.escape(str(t))

def cislo(v):
    if isinstance(v, float) and v.is_integer(): v = int(v)
    if isinstance(v, int): return f'{v:,}'.replace(',', ' ').replace('-', '−')
    return f'{v:,.2f}'.replace(',', ' ').replace('.', ',').replace('-', '−')

def bunka(v, datumovy):
    if v is None: return ''
    if isinstance(v, (dt.datetime, dt.date)): return f'{v.day}. {v.month}. {v.year}'
    if isinstance(v, (int, float)):
        if datumovy and 1990 <= v <= 2100: return str(int(v))
        return cislo(v)
    s = str(v).strip()
    return '' if s.startswith('#REF') else s

def bloky(rows):
    """Rozdělí list na bloky sloupců oddělené zcela prázdným sloupcem."""
    sirka = max((len(r) for r in rows), default=0)
    plne = [any(c < len(r) and r[c] not in (None, '') for r in rows) for c in range(sirka)]
    out, zac = [], None
    for c in range(sirka + 1):
        if c < sirka and plne[c]:
            zac = c if zac is None else zac
        elif zac is not None:
            out.append((zac, c)); zac = None
    return out

def tabulka(rows, sloupce=None):
    rows = [r for r in rows if any(v not in (None, '') for v in r)]
    if not rows: return ''
    sl = range(len(rows[0])) if sloupce is None else sloupce
    datumove = {c for c in sl if any(isinstance(r[c], (dt.datetime, dt.date)) for r in rows if c < len(r))}
    h = ['<div class="tbl"><table class="ptab"><tbody>']
    for r in rows:
        vals = [r[c] if c < len(r) else None for c in sl]
        hlavicka = all(not isinstance(v, (int, float, dt.date)) for v in vals)
        tr = []
        for c, v in zip(sl, vals):
            t = bunka(v, c in datumove)
            cls = ' class="n' + (' minus' if isinstance(v, (int, float)) and v < 0 else '') + '"' if isinstance(v, (int, float)) and not (c in datumove) else ''
            tr.append(f'<{"th" if hlavicka else "td"}{cls}>{e(t)}</{"th" if hlavicka else "td"}>')
        h.append('<tr>' + ''.join(tr) + '</tr>')
    h.append('</tbody></table></div>')
    return '\n'.join(h)

def obecny(wb):
    out = []
    for ws in wb:
        if ws.title.startswith('_') or ws.title.lower().startswith(('číselník', 'ciselnik')) or ws.sheet_state != 'visible': continue
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        for a, b in bloky(rows):
            out.append(tabulka([r[a:b] for r in rows]))
    return '\n'.join(out)

def tricka(wb):
    out = []
    if 'Přehled' in wb.sheetnames:
        rows = [list(r) for r in wb['Přehled'].iter_rows(values_only=True)]
        i = next((k for k, r in enumerate(rows) if r and r[0] == 'Objednáno'), None)
        if i is not None:
            pol = [(h, v) for h, v in zip(rows[i], rows[i + 1]) if h in ('Tržba', 'Náklad', 'Bilance')]  # jen peníze; kusy jsou na webu triček
            out.append('<div class="kpis">' + ''.join(
                f'<div class="kpi"><b class="{"minus" if isinstance(v, (int, float)) and v < 0 else ""}">{e(bunka(v, False))}</b><span>{e(h)}{" Kč" if h in ("Tržba", "Náklad", "Bilance") else " ks"}</span></div>'
                for h, v in pol) + '</div>')
    return '\n'.join(out)

# --- tabulka plateb (listy Platby + Vyrovnání): číselníkové položky jako symboly, typ platby barvou ---
ZACO = {'zvukař': '🎚️', 'pozvaná kapela': '🎸', 'bar': '🍺', 'benzín': '⛽', 'vstupné / vybráno': '🎟️', 'vstupné': '🎟️',
        'honorář': '💰', 'tričko': '👕', 'vyrovnání dluhu': '🤝', 'zkušebna': '🏠', 'nálepky a merch': '🏷️', 'ostatní': '•'}
KDO = {'bar': '🍺', 'benzínka': '⛽', 'zvukař': '🎚️', 'pozvaná kapela': '🎸', 'návštěvníci': '👥', 'pořadatel': '🎪', 'kapela': '🦣', 'útrata': '🍻', 'benzín': '⛽'}
TYP = {'výdaj': ('vydaj', '−', 'výdaj'), 'příjem': ('prijem', '+', 'příjem'), 'převod': ('prevod', '⇄', 'převod')}
STAV = {'zaplaceno': ('✓', 'zaplaceno', 'ok'), 'čeká': ('⏳', 'čeká', 'ceka'), 'ověřit': ('?', 'ověřit', 'ceka'), 'zjistit': ('?', 'zjistit', 'ceka')}

def datum(v):
    return f'{v.day}. {v.month}. {v.year}' if isinstance(v, (dt.datetime, dt.date)) else ''

def kdo(n):
    n = (n or '').strip()
    if not n: return '<span class="lock">?</span>'
    s = KDO.get(n.lower())
    return f'<span title="{e(n)}">{s} {e(n)}</span>' if s else e(n)

def vahy(wb):
    """List Váhy: jak se Kapela, Útrata a další rozpisy dělí mezi členy (výchozí řádek + výjimky pro koncerty)."""
    if 'Váhy' not in wb.sheetnames: return []
    rows = [list(r) for r in wb['Váhy'].iter_rows(values_only=True)]
    h = rows[0]
    cl = [(j, str(x)) for j, x in enumerate(h[2:], 2) if x and x != 'Poznámka']
    jp = h.index('Poznámka') if 'Poznámka' in h else None
    data = [r for r in rows[1:] if r and r[0] and r[0] != 'Jak to funguje' and any(isinstance(r[j], (int, float)) for j, _ in cl)]
    if not data: return []
    cis = lambda v: (f'{v:g}'.replace('.', ',') if isinstance(v, (int, float)) else '')
    out = ['<h3>Jak se dělí útrata a benzín</h3>', '<div class="tbl"><table class="vahy"><thead><tr><th>Rozpis</th><th>Kdy</th>'
           + ''.join(f'<th class="n">{e(n).replace(" ", "&nbsp;")}</th>' for _, n in cl) + '</tr></thead><tbody>']
    for r in data:
        pz = e(r[jp] or '') if jp is not None else ''
        out.append(f'<tr><td>{kdo(r[0])}</td><td>{e(r[1]) if r[1] else "výchozí"}' + (f'<div class="pozn">{pz}</div>' if pz else '') + '</td>'
                   + ''.join(f'<td class="n{" nula" if r[j] in (0, None) else ""}">{cis(r[j]) or "0"}</td>' for j, _ in cl)
                   + '</tr>')
    out.append('</tbody></table></div>')
    out.append('<p class="sub">Váhy jsou poměr (klidně v Kč): 1 a 1 = napůl, 2 a 1 = dvě třetiny a třetina, 0 = nepodílí se. '
               'Platí řádek pro daný koncert, jinak výchozí.</p>')
    return out

def platby(wb):
    ws = wb['Platby']; rows = [list(r) for r in ws.iter_rows(values_only=True)]
    H = [str(x).strip() if x else '' for x in rows[0]]
    data = [dict(zip(H, r)) for r in rows[1:] if any(v not in (None, '') for v in r)]
    out = []
    # vyrovnání
    if 'Vyrovnání' in wb.sheetnames:
        vr = [list(r) for r in wb['Vyrovnání'].iter_rows(values_only=True)]
        i = next((k for k, r in enumerate(vr) if r and r[0] == 'Osoba'), None)
        if i is not None:
            hv = vr[i]; ix = {h: j for j, h in enumerate(hv) if h}
            li = ['<h3>Kdo komu dluží</h3>', '<div class="tbl"><table class="vyr"><thead><tr><th>Kdo</th><th class="n">Saldo</th><th>Stav</th></tr></thead><tbody>']
            for r in vr[i + 1:]:
                if not r or not r[0] or str(r[0]).startswith('Kontrola'): break
                s = r[ix['Saldo']] if isinstance(r[ix['Saldo']], (int, float)) else 0
                cls = 'prijem' if s > 0.5 else 'vydaj' if s < -0.5 else 'prevod'
                li.append(f'<tr><td>{kdo(r[0])}</td><td class="n {cls}">{("+" if s > 0.5 else "") + cislo(round(s)) if abs(s) > 0.5 else "0"}</td>'
                          f'<td>{e(r[ix["Stav"]] or "")}</td></tr>')
            li.append('</tbody></table></div>')
            li.append('<p class="sub">Saldo + = má dostat, − = má doplatit. 🦣 Kapela je kasička: − = kapela dluží členům, '
                      '+ = členové mají u sebe peníze kapely (třeba vstupné vybrané na místě). 🍻 Útrata z baru a ⛽ benzín se dělí '
                      'na členy podle vah níže (benzín jen mezi ty, kdo jeli). Počítají se jen zaplacené platby.</p>')
            out += li
    out += vahy(wb)
    # platby po koncertech
    skup = {}
    for x in data:
        k = (x.get('Koncert') or 'Bez koncertu', x.get('Datum koncertu') if isinstance(x.get('Datum koncertu'), (dt.datetime, dt.date)) else None)
        k = next((kk for kk in skup if kk[0] == k[0] and (kk[1] == k[1] or k[1] is None)), k)  # řádek bez data patří ke stejnojmennému koncertu
        skup.setdefault(k, []).append(x)
    for (nazev, dk), xs in sorted(skup.items(), key=lambda kv: (kv[0][1] is None, kv[0][1] or dt.datetime.max)):
        zapl = [x for x in xs if (x.get('Stav') or '') == 'zaplaceno' and isinstance(x.get('Kč'), (int, float))]
        vyd = sum(x['Kč'] for x in zapl if x.get('Typ') == 'výdaj' and (x.get('Na účet') or '') == 'Kapela')
        pri = sum(x['Kč'] for x in zapl if x.get('Typ') == 'příjem' and (x.get('Na účet') or '') == 'Kapela')
        vys = pri - vyd
        ut = sum(x['Kč'] for x in zapl if x.get('Typ') == 'výdaj' and (x.get('Na účet') or '') == 'Útrata')
        bz = sum(x['Kč'] for x in zapl if x.get('Typ') == 'výdaj' and (x.get('Na účet') or '') == 'Benzín')
        out.append(f'<h3>{e(nazev)}{" · " + datum(dk) if dk else ""}</h3>')
        out.append(f'<p class="bil">Za kapelu: výdaje <b class="vydaj">−{cislo(vyd)}</b> · příjmy <b class="prijem">+{cislo(pri)}</b> · '
                   f'výsledek <b class="{"prijem" if vys > 0 else "vydaj" if vys < 0 else "prevod"}">{("+" if vys > 0 else "") + cislo(vys)} Kč</b>'
                   + (f' · 🍻 útrata zvlášť {cislo(ut)} Kč' if ut else '') + (f' · ⛽ benzín zvlášť {cislo(bz)} Kč' if bz else '') + '</p>')
        out.append('<div class="tbl"><table class="plat"><thead><tr><th>Datum</th><th>Za co</th><th>Kdo → komu</th><th class="n">Kč</th><th title="Stav">Stav</th></tr></thead><tbody>')
        for x in sorted(xs, key=lambda x: (x.get('Datum platby') is None, x.get('Datum platby') or dt.datetime.max)):
            typ = TYP.get((x.get('Typ') or '').strip(), ('prevod', '', x.get('Typ') or ''))
            zc = (x.get('Za co') or '').strip()
            sym = ZACO.get(zc.lower(), '')
            st = STAV.get((x.get('Stav') or '').strip(), ('', x.get('Stav') or '', 'ceka'))
            kc = x.get('Kč')
            castka = f'{typ[1]} {cislo(kc)}' if isinstance(kc, (int, float)) else '?'
            ucet = (x.get('Na účet') or '').strip()
            pozn = (x.get('Poznámka') or '').strip()
            mimo = f' <span class="ucet">(na účet: {kdo(ucet)})</span>' if typ[0] != 'prevod' and ucet and ucet not in (x.get('Platil'), x.get('Dostal')) else ''
            out.append(f'<tr class="t-{typ[0]}"><td class="d">{datum(x.get("Datum platby"))}</td>'
                       f'<td class="zc"><span class="sym" title="{e(zc)}" aria-hidden="true">{sym}</span> <span class="zct">{e(zc)}</span></td>'
                       f'<td>{kdo(x.get("Platil"))} → {kdo(x.get("Dostal"))}{mimo}' + (f'<div class="pozn">{e(pozn)}</div>' if pozn else '') + '</td>'
                       f'<td class="n kc" title="{e(typ[2])}">{castka}</td><td class="st {st[2]}" title="{e(st[1])}">{st[0]}</td></tr>')
        out.append('</tbody></table></div>')
    out.append('<p class="sub leg"><span class="vydaj">− výdaj</span> · <span class="prijem">+ příjem</span> · <span class="prevod">⇄ převod mezi námi</span> · '
               '✓ zaplaceno · ⏳ čeká · ? ověřit nebo zjistit · ' + ' '.join(f'{s} {n}' for n, s in
               [('zvukař', '🎚️'), ('pozvaná kapela', '🎸'), ('bar', '🍺'), ('benzín', '⛽'), ('vstupné', '🎟️'), ('honorář', '💰'),
                ('tričko', '👕'), ('vyrovnání dluhu', '🤝'), ('kapela', '🦣'), ('útrata', '🍻'), ('návštěvníci', '👥')]) + '</p>')
    return '\n'.join(out)

def sestav(root):
    seznam = json.loads(subprocess.run(['rclone', 'lsjson', root + SLOZKA], check=True, capture_output=True, text=True).stdout)
    sekce = []
    for f in sorted(seznam, key=lambda f: (bool(KONCERT.search(f['Name'])), bool(TRICKA.search(f['Name'])), f['Name'])):  # fond, trička, koncerty na konci
        if f['IsDir'] or f['Size'] != -1 or VYNECHAT.search(f['Name']): continue   # jen Google tabulky, bez faktur
        if not f['Name'].endswith('.xlsx'): continue
        raw = subprocess.run(['rclone', 'cat', '--drive-export-formats', 'xlsx', root + SLOZKA + f['Name']], check=True, capture_output=True).stdout
        wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
        nazev = f['Name'][:-5]
        telo = tricka(wb) if TRICKA.search(nazev) else platby(wb) if {'Platby', 'Vyrovnání'} <= set(wb.sheetnames) else obecny(wb)
        odkaz = f'https://docs.google.com/spreadsheets/d/{f["ID"].split(chr(9))[0]}/edit'
        sid = re.sub(r'[^a-z0-9]+', '-', nazev.lower()).strip('-')
        sekce.append(f'<section id="{e(sid)}">\n<h2>{e(nazev)}</h2>\n<p class="sub"><a href="{odkaz}" target="_blank" rel="noopener">Otevřít tabulku<span class="lock">*</span></a>'
                     + (' · <a href="https://pavelnovak-lab.github.io/pozor-mamut-merch/">Stav skladu triček</a>' if TRICKA.search(nazev) else '') + '</p>\n' + telo + '\n</section>')
    return '\n'.join(sekce)
