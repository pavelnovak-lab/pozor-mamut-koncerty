"""Poslechovost Pozor Mamut z last.fm.

Od 1. 12. 2026 chce last.fm na API klíč předplatné Pro (4,99 €/měs.), proto se data plní RUČNĚ:
do data/lastfm.json se přepíšou čísla ze stránky last.fm/music/Pozor+Mamut/+tracks (All time)
a z přehledu umělce (Listeners, Scrobbles). U písničky stačí posluchači ("l"); přehrání ("p")
jen když jsou známá, jinak 0. "zdroj": "ručně". Kdyby někdy byl klíč
(LASTFM_API_KEY v ~/Dropbox/config/lastfm.env), stáhne se vše samo přes API.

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
    elif not os.path.exists(SNIMEK):
        chyba = 'chybí data/lastfm.json i API klíč'
    if os.path.exists(SNIMEK):
        return json.load(open(SNIMEK, encoding='utf-8')), chyba
    raise RuntimeError(chyba)


def cislo(n):
    return f'{n:,}'.replace(',', ' ')


def tabulka(radky, nazev_sl, klic_sl, popisky):
    """klic_sl: 'p' nebo 'l' – podle čeho je pruh; popisky: [(klíč, nadpis)] číselných sloupců."""
    e = html.escape
    nmax = max(r[klic_sl] for r in radky) or 1
    out = ['<div class="tbl"><table class="lfm"><thead><tr><th class="n">#</th><th>' + nazev_sl + '</th>'
           + ''.join(f'<th class="n">{n}</th>' for _, n in popisky) + '<th class="g" aria-hidden="true"></th></tr></thead><tbody>']
    for i, r in enumerate(radky, 1):
        nazev = f'<a href="{e(r["u"])}" target="_blank" rel="noopener">{e(r["n"])}</a>' if r.get('u') else e(r['n'])
        out.append(f'<tr><td class="n">{i}</td><td>{nazev}</td>'
                   + ''.join(f'<td class="n">{cislo(r[k])}</td>' for k, _ in popisky)
                   + f'<td class="g"><span class="t"><i style="width:{r[klic_sl] / nmax * 100:.1f}%"></i></span></td></tr>')
    out.append('</tbody></table></div>')
    return '\n'.join(out)


def sestav():
    d, chyba = data()
    e = html.escape
    sk = [s for s in d['skladby'] if s.get('p') or s.get('l')]
    al = [a for a in d['alba'] if a.get('p')]
    maP = any(s.get('p') for s in sk)  # ručně opsaná data mají jen posluchače
    for s in sk:
        s.setdefault('p', 0); s.setdefault('l', 0)
    sk.sort(key=lambda s: -(s['p'] if maP else s['l']))  # stabilně: při shodě pořadí jako na last.fm
    odkaz = e(d['url'])
    import distrokid
    h = distrokid.sekce() + ['<section>', '<h2>Last.fm</h2>',
         f'<p><a class="lfmbtn" href="{odkaz}" target="_blank" rel="noopener">Pozor Mamut na last.fm ↗</a></p>',
         '<div class="kpis">'
         f'<div class="kpi"><b>{cislo(d["posluchaci"])}</b><span>posluchačů</span></div>'
         f'<div class="kpi"><b>{cislo(d["prehrani"])}</b><span>přehrání (scrobblů)</span></div>'
         + ('' if d.get('zdroj') == 'ručně' else f'<div class="kpi"><b>{len(sk)}</b><span>písniček s poslechem</span></div>')
         + '</div>']
    if sk:
        k = 'p' if maP else 'l'
        top = [s for s in sk if s[k] == sk[0][k]]
        jm = ' a '.join(f'<b>{e(s["n"])}</b>' for s in top) if len(top) < 4 else f'{len(top)} písniček'
        h.append(('Nejvíc ' + ('přehrání' if maP else 'posluchačů') + (' mají ' if len(top) > 1 else ' má ')
                  + jm + f' ({cislo(sk[0][k])}).').join(['<p>', '</p>']))
    h.append('</section>')
    if sk:
        h += ['<section>', '<h2>Písničky na last.fm</h2>',
              '<p class="lead">Za celou dobu, seřazené podle počtu ' + ('přehrání' if maP else 'posluchačů')
              + '. Posluchač = jeden účet na last.fm, který písničku aspoň jednou přehrál.</p>',
              tabulka(sk, 'Písnička', 'p' if maP else 'l',
                      [('p', 'Přehrání'), ('l', 'Posluchači')] if maP else [('l', 'Posluchači')]), '</section>']
    if al:
        h += ['<section>', '<h2>Alba a singly</h2>', tabulka(al, 'Vydání', 'p', [('p', 'Přehrání')]), '</section>']
    rucne = d.get('zdroj') == 'ručně'
    h += ['<section>', '<h2>Co to čísla znamenají</h2>',
          '<p>Last.fm počítá jen poslechy lidí, kteří mají účet na last.fm a zapnuté „scrobblování“ '
          '(odesílání toho, co hrají, ze Spotify, YouTube Music, přehrávače v počítači…). Je to tedy malý vzorek, '
          'ne všechna přehrání. Skutečná přehrání a peníze ukazuje DistroKid, viz <a href="distribuce.html">Vydávání</a>.</p>',
          f'<p><a href="{odkaz}" target="_blank" rel="noopener">Pozor Mamut na last.fm</a> · '
          + (f'opsáno ručně {d["stazeno"][:10]}' if rucne else f'staženo {d["stazeno"]}')
          + (' (starší snímek, nové stažení selhalo)' if chyba and not rucne else '') + '.</p>',
          '</section>']
    return '\n'.join(h), d['stazeno'][:10] if rucne else d['stazeno']


if __name__ == '__main__':
    print(sestav()[0][:2000])
