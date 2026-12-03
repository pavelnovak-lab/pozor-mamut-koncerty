"""Stránka Peníze: Google tabulky z kapelního Disku Kapela/Peníze (kromě faktur) jako HTML tabulky.

Volá make.py. Tabulky se renderují obecně (bloky oddělené prázdnými sloupci), takže nový list nebo
nová tabulka ve složce se objeví sama. Z evidence triček jde na stránku jen tržba, náklad a bilance."""
import datetime as dt, html, io, json, re, subprocess
import openpyxl

SLOZKA = 'Kapela/Peníze/'
VYNECHAT = re.compile(r'objedn|faktur|kluboofk', re.I)   # faktura za Kluboofku a podobné doklady
TRICKA = re.compile(r'evidence trič', re.I)
KONCERT = re.compile(r'koncert', re.I)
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

def sestav(root):
    seznam = json.loads(subprocess.run(['rclone', 'lsjson', root + SLOZKA], check=True, capture_output=True, text=True).stdout)
    sekce = []
    for f in sorted(seznam, key=lambda f: (bool(KONCERT.search(f['Name'])), bool(TRICKA.search(f['Name'])), f['Name'])):  # fond, trička, koncerty na konci
        if f['IsDir'] or f['Size'] != -1 or VYNECHAT.search(f['Name']): continue   # jen Google tabulky, bez faktur
        if not f['Name'].endswith('.xlsx'): continue
        raw = subprocess.run(['rclone', 'cat', '--drive-export-formats', 'xlsx', root + SLOZKA + f['Name']], check=True, capture_output=True).stdout
        wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
        nazev = f['Name'][:-5]
        telo = tricka(wb) if TRICKA.search(nazev) else obecny(wb)
        odkaz = f'https://docs.google.com/spreadsheets/d/{f["ID"].split(chr(9))[0]}/edit'
        sid = re.sub(r'[^a-z0-9]+', '-', nazev.lower()).strip('-')
        sekce.append(f'<section id="{e(sid)}">\n<h2>{e(nazev)}</h2>\n<p class="sub"><a href="{odkaz}" target="_blank" rel="noopener">Otevřít tabulku<span class="lock">*</span></a>'
                     + (' · <a href="https://pavelnovak-lab.github.io/pozor-mamut-merch/">Stav skladu triček</a>' if TRICKA.search(nazev) else '') + '</p>\n' + telo + '\n</section>')
    return '\n'.join(sekce)
