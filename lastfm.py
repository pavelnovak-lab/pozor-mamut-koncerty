"""Poslechovost Pozor Mamut z last.fm (oficiální API, klíč v ~/Dropbox/config/lastfm.env).

sestav() vrátí HTML pro stránku poslechy.html. Každé úspěšné stažení uloží do data/lastfm.json
(když API nejde, použije se poslední uložený stav) a jednou denně připíše řádek do
data/lastfm-historie.csv, aby šel časem ukázat vývoj.
"""
import csv, datetime as dt, html, json, os, urllib.parse, urllib.request

TU = os.path.dirname(os.path.abspath(__file__))
SNIMEK = os.path.join(TU, 'data', 'lastfm.json')
HISTORIE = os.path.join(TU, 'data', 'lastfm-historie.csv')
UMELEC = 'Pozor Mamut'
ENV = os.path.expanduser('~/Dropbox/config/lastfm.env')


def klic():
    if os.environ.get('LASTFM_API_KEY'):
        return os.environ['LASTFM_API_KEY']
    if os.path.exists(ENV):
        for r in open(ENV, encoding='utf-8'):
            if r.strip().startswith('LASTFM_API_KEY='):
                return r.split('=', 1)[1].strip().strip('"\'')
    return None


def api(metoda, **par):
    q = urllib.parse.urlencode(dict(method=metoda, artist=UMELEC, api_key=klic(), format='json', autocorrect=0, **par))
    req = urllib.request.Request('https://ws.audioscrobbler.com/2.0/?' + q, headers={'User-Agent': 'pozor-mamut-web/1.0'})
    d = json.load(urllib.request.urlopen(req, timeout=20))
    if 'error' in d:
        raise RuntimeError(f'last.fm {metoda}: {d.get("message")}')
    return d


def stahni():
    info = api('artist.getInfo')['artist']
    skl = api('artist.getTopTracks', limit=100)['toptracks'].get('track', [])
    alb = api('artist.getTopAlbums', limit=50)['topalbums'].get('album', [])
    return dict(
        stazeno=dt.datetime.now().strftime('%Y-%m-%d %H:%M'),
        url=info.get('url', 'https://www.last.fm/music/Pozor+Mamut'),
        posluchaci=int(info['stats']['listeners']), prehrani=int(info['stats']['playcount']),
        skladby=[dict(n=t['name'], p=int(t['playcount']), l=int(t['listeners']), u=t.get('url', '')) for t in skl],
        alba=[dict(n=a['name'], p=int(a['playcount']), u=a.get('url', '')) for a in alb
              if a.get('name') and a['name'] != '(null)'],
    )


def data():
    """Čerstvá data z API, jinak poslední snímek. Vrací (data, chyba)."""
    chyba = None
    if klic():
        try:
            d = stahni()
            os.makedirs(os.path.dirname(SNIMEK), exist_ok=True)
            json.dump(d, open(SNIMEK, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            dnes = d['stazeno'][:10]
            radky = list(csv.reader(open(HISTORIE, encoding='utf-8'))) if os.path.exists(HISTORIE) else []
            if not radky:
                radky = [['datum', 'posluchaci', 'prehrani']]
            radky = [r for r in radky if r[0] != dnes] + [[dnes, d['posluchaci'], d['prehrani']]]
            csv.writer(open(HISTORIE, 'w', encoding='utf-8', newline='')).writerows(radky)
            return d, None
        except Exception as ex:
            chyba = str(ex)
    else:
        chyba = 'chybí API klíč (LASTFM_API_KEY v ~/Dropbox/config/lastfm.env)'
    if os.path.exists(SNIMEK):
        return json.load(open(SNIMEK, encoding='utf-8')), chyba
    raise RuntimeError(chyba)


def cislo(n):
    return f'{n:,}'.replace(',', ' ')


def tabulka(radky, sloupce, nmax):
    e = html.escape
    out = ['<div class="tbl"><table class="lfm"><thead><tr><th class="n">#</th><th>' + sloupce[0] + '</th>'
           '<th class="n">Přehrání</th><th class="g" aria-hidden="true"></th>'
           + ('<th class="n">Posluchači</th>' if 'l' in sloupce[1] else '') + '</tr></thead><tbody>']
    for i, r in enumerate(radky, 1):
        nazev = f'<a href="{e(r["u"])}" target="_blank" rel="noopener">{e(r["n"])}</a>' if r.get('u') else e(r['n'])
        out.append(f'<tr><td class="n">{i}</td><td>{nazev}</td><td class="n">{cislo(r["p"])}</td>'
                   f'<td class="g"><span class="t"><i style="width:{r["p"] / nmax * 100:.1f}%"></i></span></td>'
                   + (f'<td class="n">{cislo(r["l"])}</td>' if 'l' in sloupce[1] else '') + '</tr>')
    out.append('</tbody></table></div>')
    return '\n'.join(out)


def sestav():
    d, chyba = data()
    sk = [s for s in d['skladby'] if s['p'] > 0]
    al = [a for a in d['alba'] if a['p'] > 0]
    nej = sk[0] if sk else None
    h = ['<section>', '<h2>Celkem</h2>',
         '<div class="kpis">'
         f'<div class="kpi"><b>{cislo(d["posluchaci"])}</b><span>posluchačů</span></div>'
         f'<div class="kpi"><b>{cislo(d["prehrani"])}</b><span>přehrání (scrobblů)</span></div>'
         f'<div class="kpi"><b>{len(sk)}</b><span>písniček s poslechem</span></div>'
         '</div>']
    if nej:
        h.append(f'<p>Nejposlouchanější je <b>{html.escape(nej["n"])}</b> ({cislo(nej["p"])}× přehraná).</p>')
    h.append('</section>')
    if sk:
        h += ['<section>', '<h2>Písničky</h2>',
              '<p class="lead">Za celou dobu, seřazené podle počtu přehrání. Posluchač = jeden účet na last.fm.</p>',
              tabulka(sk, ('Písnička', 'pl'), sk[0]['p']), '</section>']
    if al:
        h += ['<section>', '<h2>Alba a singly</h2>', tabulka(al, ('Vydání', 'p'), al[0]['p']), '</section>']
    h += ['<section>', '<h2>Co to čísla znamenají</h2>',
          '<p>Last.fm počítá jen poslechy lidí, kteří mají účet na last.fm a zapnuté „scrobblování“ '
          '(odesílání toho, co hrají, ze Spotify, YouTube Music, přehrávače v počítači…). Je to tedy malý vzorek, '
          'ne všechna přehrání. Skutečná přehrání a peníze ukazuje DistroKid, viz <a href="distribuce.html">Vydávání</a>.</p>',
          f'<p><a href="{html.escape(d["url"])}" target="_blank" rel="noopener">Pozor Mamut na last.fm</a> · '
          f'staženo {d["stazeno"]}' + (' (starší snímek, nové stažení selhalo)' if chyba else '') + '.</p>',
          '</section>']
    return '\n'.join(h), d['stazeno']


if __name__ == '__main__':
    print(sestav()[0][:2000])
