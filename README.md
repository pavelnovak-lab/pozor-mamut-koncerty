# Mamut naživo

Statistiky koncertů kapely [Pozor Mamut](https://pozormamut.cz/) (punk, Jihlava) od roku 2016.

Stránka `index.html` je vygenerovaná skriptem `make.py` z kapelní Google tabulky s evidencí koncertů
(stáhne ji přes `rclone`). Úpravy vzhledu patří do `template.html`, ne do `index.html`.

```
python3 make.py            # stáhne tabulku a sestaví index.html, pisnicky.html a distribuce.html
```

Souřadnice obcí: [GeoNames](https://www.geonames.org/) (`data/CZ.txt`, CC BY 4.0, v repu není –
stáhnout z https://download.geonames.org/export/dump/CZ.zip). Obrys ČR: Natural Earth (public domain).

## Odkud se berou materiály u koncertů

Skript páruje soubory na kapelním Disku podle data `RRRR-MM-DD` na začátku názvu:

- `Koncerty/RRRR/RRRR-MM-DD Místo, akce – plakát (autor).jpg` → zmenšenina v `obrazky/` (veřejná),
- `Písničky/Playlisty/RRRR-MM-DD Místo, akce – playlist.txt` → pořadí písniček (jedna na řádek,
  čísla na začátku se odstraní, řádek začínající `#` je poznámka); fotka papíru `….jpg` → `obrazky/`,
- `Fotky a videa/RRRR/RRRR-MM-DD Místo, akce/` → odkaz na složku na Disku (jen pro kapelu).
- `Písničky/Texty/Název písničky.docx` → odkaz „text“ u písničky (jen pro kapelu). Text může být
  dokument (`.docx`, otevře se v Dokumentech), `.md`, `.txt`, `.pdf` i obrázek (`.jpg`, `.png`, třeba
  fotka papíru s textem, otevře se v náhledu Disku). Slovo „text“ za názvem se ignoruje
  (`Pozitivní myšlení text.jpg`). Datovaná verze `RRRR-MM-DD Název…` má přednost, mezi nedatovanými
  dokument před ostatními. Podsložka `Koncepty z přepisu (k opravě)/` → odkaz „koncept textu“.

## Detail písničky

Na `pisnicky.html` je název písničky tlačítko: rozbalí všechno, co k ní je – koncerty, kde se hrála (s pořadím
v playlistu, fotkou papíru s playlistem, fotkami a videi z koncertu), videa z koncertů, všechny studiové nahrávky
(finální i pracovní mixy), nahrávky ze zkušebny, texty (opravený text, fotka, verze pro DistroKid, koncept),
videoklip a obal. Odkaz na písničku: `pisnicky.html#p-<klíč>` (název bez háčků a mezer, např. `#p-jihlavskaganga`).
Datum koncertu vede na `index.html#k-RRRR-MM-DD`, kde se koncert zvýrazní a rozbalí playlist; písničky
v playlistech u koncertů odkazují zpátky na detail písničky.

## Studiové nahrávky
`Písničky/Studio a desky/RRRR[-MM] Název nahrávání/…` – hotové desky (`2020 Super zvíře`). Rozpracovaná deska má souhrnnou
složku se slovem „deska“ a v ní nahrávání jako podsložky s rokem na začátku (`2026 rozpracovaná 2. deska/2024 1. dvojsingl – …/WAV|MP3|Obal`);
`make.py` souhrnnou úroveň z cesty vynechá. Finální stopy = přímo ve složce nahrávání nebo ve `WAV`/`MP3`.

## Vydávání hudby

`distribuce.html` je ručně psaná stránka o distributorech (`template-distribuce.html`, jen sdílí styl).
Podklad a hlavní verze jsou v kapelních poznámkách; při změně upravit šablonu a pustit `make.py`.

## Peníze

`penize.html` sestavuje `penize.py` (volá ho `make.py`) z Google tabulek ve složce `Kapela/Peníze`
na kapelním Disku. Faktury a objednávky (`objedn|faktur|kluboofk` v názvu, i soubory, které nejsou
Google tabulka) vynechá. Z evidence triček ukáže jen tržbu, náklad a bilanci; vyúčtování koncertů je na konci.
Nová tabulka ve složce se na stránce objeví sama.

## Poslechy (last.fm)
`poslechy.html` sestavuje `lastfm.py` z `data/lastfm.json`. Last.fm od 1. 12. 2026 chce na API předplatné Pro,
proto se čísla opisují ručně ze stránky last.fm/music/Pozor+Mamut/+tracks (All time) a z přehledu umělce:
`posluchaci`, `prehrani` a u písniček `l` (posluchači), případně `p` (přehrání). Pak `python3 make.py`.
Přehrání a výdělky bere `distrokid.py` z nejnovějšího podrobného výpisu DistroKidu
(Bank → „See Excruciating Detail“) uloženého jako `~/Dropbox/Kapela/Statistiky/excruciating_details_*.zip`.
Do repa jde jen souhrn `data/distrokid.json`, surový výpis ne. Nový výpis stačí uložit do té složky,
noční běh ho sám zpracuje.

## Videa z koncertů u písniček
Video ve `Fotky a videa/RRRR/…` se přiřadí k písničce podle názvu: `RRRR-MM-DD Místo, akce – Písnička[ + Písnička] [(asi)] [(kus)] (autor) NN.mp4`.
Druh místo písničky (`sestřih`, `koncert`, `rozhovor`) se nepřiřazuje. Video jiné kapely (za pomlčkou jméno kapely z evidence koncertů, např. `– Duhaj`) se na web nedostane vůbec. Video bez písničky je na `pisnicky.html` v sekci
„Videa k určení“ s playlistem koncertu. Neznámý název písničky noční běh nahlásí. Obaly dvojsinglů: `obrazky/obal-RRRR-MM-N-….jpg`, ke kterým písničkám patří, určuje slovník `OBALY` v make.py.
