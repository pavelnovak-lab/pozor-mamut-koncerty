"""Tempo písniček (BPM) z nahrávek na Disku, od 2026-12-14.

Pro každou písničku se změří nejnovější studiová nahrávka, jinak nejnovější ze zkušebny.
Výsledek se ukládá do data/tempa.json podle ID souboru na Disku, takže se každá nahrávka
stahuje a počítá jen jednou. Ručně ověřená tempa (TEMPO_RUCNE) mají přednost před měřením.

Měření: obálka nástupů (kopák 40–120 Hz + činely/virbl 1,5–5 kHz), autokorelace pro hrubé
tempo, pak sledování dob a ořezaný průměr rozestupů (medián by kvantoval po 5 ms). Měří se 2 minuty od 20. sekundy.
Hrubé tempo se hledá v rozsahu 90–200 BPM; pomalé písničky (pod 90) proto vyjdou dvojnásobně
— takové opravit v TEMPO_RUCNE.
"""
import json, os, subprocess, tempfile
import numpy as np, scipy.signal as sg

TU = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(TU, 'data', 'tempa.json')
FPS = 200
# ručně ověřené (klíč = název písničky bez háčků a mezer, viz make.klic_pisne)
TEMPO_RUCNE = {'anarchoturista': 135, 'devadesatky': 166, 'geronimo': 147, 'jespravnejcas': 173}


def _nacti(cesta, ss=20, t=120, sr=11025):
    cmd = ['ffmpeg', '-v', 'error', '-ss', str(ss), '-t', str(t), '-i', cesta, '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-']
    x = np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.float32).astype(float)
    if len(x) < sr * 20 and ss:  # krátká nahrávka → od začátku
        return _nacti(cesta, 0, t, sr)
    return x, sr


def _obalka(x, sr):
    hop = sr // FPS
    f, _, Z = sg.stft(x, sr, nperseg=512, noverlap=512 - hop)
    M = np.log1p(1000 * np.abs(Z))
    def fl(lo, hi):
        d = np.maximum(0, np.diff(M[(f >= lo) & (f < hi)], axis=1)).sum(0)
        return d / (np.percentile(d, 99.5) + 1e-9)
    e = fl(40, 120) + fl(1500, 5000)
    return np.maximum(e - sg.medfilt(e, 41), 0)


def _hrube(e):
    s = e - e.mean(); ac = np.correlate(s, s, 'full')[len(s) - 1:]
    lag = np.arange(len(ac)) / FPS; ok = (lag >= 60 / 200) & (lag <= 60 / 90)
    return 60 * FPS / np.where(ok)[0][np.argmax(ac[ok])]


def _doby(e, bpm, alpha=100):
    P = 60 * FPS / bpm; n = len(e); sc = e.copy(); bp = -np.ones(n, int); lo, hi = int(P / 2), int(2 * P)
    for t in range(hi, n):
        p = np.arange(t - hi, t - lo); c = sc[p] - alpha * np.log((t - p) / P) ** 2
        j = np.argmax(c); sc[t] = e[t] + c[j]; bp[t] = p[j]
    t = int(np.argmax(sc[-int(P):])) + n - int(P); B = []
    while t >= 0: B.append(t); t = bp[t]
    return np.array(B[::-1]) / FPS


def zmer(cesta):
    x, sr = _nacti(cesta)
    if len(x) < sr * 10: return None
    e = _obalka(x, sr); b0 = _hrube(e); B = _doby(e, b0)
    d = np.diff(B); d = d[(d > 0.7 * 60 / b0) & (d < 1.3 * 60 / b0)]
    from scipy.stats import trim_mean
    return round(float(60 / trim_mean(d, 0.15)), 1) if len(d) > 20 else round(float(b0), 1)


def tempa(vyber, root):
    """vyber: {klíč písničky: soubor z rclone lsjson (ID, Path) nebo None}, root: rclone remote včetně složky.
    Vrátí {klíč: dict(bpm, zdroj, rucne)}; chybějící měření dopočítá a uloží do cache."""
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    zmena = False; out = {}
    for k, (f, slozka) in vyber.items():
        if k in TEMPO_RUCNE:
            out[k] = dict(bpm=TEMPO_RUCNE[k], zdroj='ověřeno', rucne=True); continue
        if not f: continue
        if f['ID'] not in cache:
            with tempfile.TemporaryDirectory() as td:
                cil = os.path.join(td, 'a' + os.path.splitext(f['Name'])[1])
                r = subprocess.run(['rclone', 'copyto', root + slozka + '/' + f.get('Plna', f['Path']), cil], capture_output=True)
                bpm = zmer(cil) if r.returncode == 0 else None
            cache[f['ID']] = dict(bpm=bpm, soubor=f['Path']); zmena = True
            print(f'tempo: {f["Path"]} → {bpm}')
        if cache[f['ID']]['bpm']:
            out[k] = dict(bpm=round(cache[f['ID']]['bpm']), zdroj=f['Path'], rucne=False)
    if zmena: json.dump(cache, open(CACHE, 'w'), ensure_ascii=False, indent=1, sort_keys=True)
    return out
