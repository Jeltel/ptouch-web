<p align="center">
  <img src="app/static/icon.svg" alt="" width="96" height="96">
</p>

<h1 align="center">Labelprinter voor de Brother PT-P750W</h1>

<p align="center"><a href="README.md">English</a> · <b>Nederlands</b></p>

Een kleine webapp om nette labels te maken en via wifi te printen, vooral bedoeld voor de telefoon.

<p align="center">
  <img src="docs/screenshot-nl.png" alt="De app in lijstmodus met drie labels: Rijst, Linzen en Suiker" width="720">
</p>

- Labels met icoon, tekst, een eventuele tweede regel en een kader. In plaats van een icoon kan er een korte code van maximaal 3 tekens staan, zoals A1 of B12
- Instelbare ruimte binnen het kader, vier tekstgroottes (mini tot groot) en eigen lettertypes
- De preview toont exact wat er geprint wordt, pixel voor pixel op 180 dpi
- Lijstmodus: één naam per regel, en dan alles in één keer printen, desgewenst allemaal even lang. Per regel kun je het icoon wijzigen
- Iconen worden automatisch voorgesteld op basis van wat je typt (zout, rijst, moeren…), met ruim 7000 iconen om uit te zoeken. Voor de keuken zijn er daarnaast iconen van Icons8 (knoflook, ui, bloem…)
- Lange namen gaan bij een vaste lengte automatisch over twee regels als de letters daardoor groter worden
- Bewaarde labels staan op de server, dus je ziet ze op elk apparaat
- Vraagt de printer welke tape erin zit en stelt die breedte voor
- In het Engels of Nederlands: kies met `LANGUAGE` in `.env`
- Experimenteel: kan ook via Bluetooth printen naar een DYMO LetraTag 200B, rechtstreeks vanaf de telefoon (zie hieronder)

## Installeren

1. Zorg dat de printer op je wifi zit, in **infrastructuurmodus** en niet in Wireless Direct. Stel dat eenmalig in met Brothers *Printer Setting Tool*, of via het menu van de printer. Geef de printer in je router een vast IP-adres.
2. Haal de code op en maak je instellingenbestand:

   ```sh
   git clone https://github.com/Jeltel/ptouch-web.git
   cd ptouch-web
   cp .env.example .env
   ```

3. Zet het IP-adres van de printer in `.env` bij `PRINTER_HOST`, en `LANGUAGE=nl` voor een Nederlandse app.
4. Start de app:

   ```sh
   docker compose up -d --build
   ```

5. Open `http://<ip-van-je-docker-machine>:8080` op je telefoon. Via "Zet op beginscherm" krijg je hem als app. De app heeft zelf geen login; zet hem dus niet open naar internet, of zet er een reverse proxy met login voor (zie hieronder).

De eerste build duurt een paar minuten, omdat dan de iconen en lettertypes worden opgehaald.

### Achter een reverse proxy

Draai je bijvoorbeeld Nginx Proxy Manager in een Docker-netwerk `proxy`, maak dan naast `docker-compose.yaml` een bestand `docker-compose.override.yaml`. Docker Compose leest dat automatisch in:

```yaml
services:
  labelprinter:
    ports: !reset []      # geen poort naar buiten
    expose:
      - "8080"
    networks:
      - proxy

networks:
  proxy:
    external: true
    name: proxy
```

Maak in de proxy een host met Forward Hostname `labelprinter` en poort `8080`, en zet er bijvoorbeeld Authelia voor.

## Instellingen (.env)

| Variabele | Standaard | Uitleg |
|---|---|---|
| `PRINTER_HOST` | – | IP-adres van de printer |
| `PRINTER_PORT` | `9100` | Raw-printpoort |
| `MARGIN_DOTS` | `14` | Witruimte voor en na elk label, in dots (14 ≈ 2 mm) |
| `FLIP` | `0` | Zet op `1` als de labels ondersteboven uit de printer komen |
| `LANGUAGE` | `en` | Taal van de app: `en` (Engels) of `nl` (Nederlands) |

Bewaarde labels staan in `./data/labels.json` (maximaal 500). Is dat bestand onleesbaar, dan zet de app het apart als `labels.broken-<datum>.json`. De laatst verstuurde printopdracht staat in `./data/last_job.bin`; die is handig bij problemen.

## Keukeniconen van Icons8 toevoegen

De map `icons/` is in deze repository leeg: de iconen van Icons8 mogen niet verspreid worden, dus die download je zelf. Zonder die iconen werkt de app gewoon, met alleen de Material Design Icons.

De keukeniconen komen van [Icons8](https://icons8.com). Gratis mag dat als PNG tot 100 px, met een link naar icons8.com; die staat onderaan in de app. Je kunt er maximaal 200 per dag downloaden.

1. Kies op icons8.com iconen in een zwarte lijnstijl (geen kleur: elke kleur wordt op het label zwart of wit). Houd zoveel mogelijk dezelfde stijl aan.
2. Download ze als PNG, 100 px. De zip mag je zo laten.
3. Zet de zip (of losse `icons8-…-100.png`-bestanden) in de map `icons/`.
4. Bouw opnieuw: `docker compose up -d --build`.

De app neemt per icoon de grootste versie en zet de Icons8-iconen bovenaan bij "Keuken". Welke woorden bij welk icoon horen, staat in `NL8` (Nederlands) en `EN8` (Engels) in `tools/build_assets.py`; bij het bouwen meldt het script namen die daar genoemd worden maar niet gevonden zijn. De map `icons/` moet bestaan, ook als hij leeg is.

## DYMO LetraTag 200B (experimenteel)

De app kan ook printen naar een DYMO LetraTag 200B. Die printer heeft alleen Bluetooth, dus de browser op je telefoon praat er rechtstreeks mee (Web Bluetooth) en de server doet niet mee. Kies **DYMO LetraTag** bij *Printer*.

- Werkt in **Chrome op Android** en in Chrome of Edge op een computer. Werkt **niet** op een iPhone of iPad (Safari heeft geen Web Bluetooth); de app meldt dat.
- De app moet via **HTTPS** geopend zijn (bijvoorbeeld achter de reverse proxy hierboven) of op `localhost`. Via gewone `http://<ip>:8080` blokkeert de browser Bluetooth.
- De eerste keer printen vraagt Chrome welke printer je wilt gebruiken. Zet de LetraTag aan, doe de klep dicht en kies hem in de lijst. Je kunt ook vooraf op de statusknop bovenaan tikken om te verbinden.
- Alleen 12 mm tape. De printkop heeft 30 puntjes op 200 dpi, dus de print is maar ongeveer 4 mm hoog, ook op 12 mm tape (getest: de printer negeert een verzoek om hoger te printen en leest altijd 32 rijen per kolom), en veel grover dan op een P-touch; de preview laat precies dat zien. Laat het kader weg voor grotere letters. Snijd het label af met de snijder van de printer zelf.
- Labels op z'n kop? Vink *Labels 180° draaien* aan bij *Printer*.

DYMO publiceert dit protocol niet. De app volgt de open-source driver [ysfchn/dymo-bluetooth](https://github.com/ysfchn/dymo-bluetooth) (MIT) en de aantekeningen op [thermal-label.github.io/letratag](https://thermal-label.github.io/letratag/protocol/letratag-bt). Het is niet op elke printer getest en een paar details zijn aannames: de lengte in mm is een schatting, en hoe breed een label uitkomt kan iets afwijken. Problemen of ziet een print er vreemd uit? Open dan graag een issue met een foto.

### Testen op een echte LetraTag

Deze ondersteuning is nog niet op een echte printer geprobeerd. Heb je een LetraTag 200B, dan kun je helpen:

1. Haal de code van deze branch op en start hem. `PRINTER_HOST` mag leeg blijven als je geen Brother hebt:

   ```sh
   git clone -b dymo https://github.com/Jeltel/ptouch-web.git
   cd ptouch-web
   cp .env.example .env
   docker compose up -d --build
   ```

2. Open de app in Chrome:
   - **Op een computer met Bluetooth:** open `http://localhost:8080` op dezelfde computer waarop Docker draait. Op `localhost` werkt Bluetooth ook zonder HTTPS. Dit is de snelste manier.
   - **Op een Android-telefoon:** de app moet via HTTPS geopend zijn, bijvoorbeeld achter een reverse proxy (zie hierboven).
3. Kies **DYMO LetraTag** bij *Printer*, typ een woord en tik op *Printen*. Zet de LetraTag aan, doe de klep dicht en kies hem in de lijst van Chrome.

Let op deze punten. Het zijn aannames die alleen een echte print kan bevestigen:

- **Richting:** staat de tekst op z'n kop? Vink dan *Labels 180° draaien* aan.
- **Breedte:** komen labels uitgerekt of samengedrukt uit vergeleken met de preview? Elke pixelkolom wordt twee keer verstuurd (`STRETCH` in `app/static/letratag.js`), zoals DYMO's eigen app doet. Probeer `1` of `3` als de verhoudingen niet kloppen.
- **Lengte:** meet een label en vergelijk het met de lengte die de app toont. Wijkt dat veel af, dan klopt `DPI` in `app/static/letratag.js` niet (dat bepaalt alleen de mm-waarden).
- **Korte labels:** komt één kort woord elke keer goed uit? Heel korte opdrachten worden soms door de printer genegeerd.
- **Meerdere labels:** print de lijstmodus, of meer dan één exemplaar, ze allemaal?

Meld wat je vindt graag in een issue, met een foto van het geprinte label naast de preview en de melding die de app gaf.

## Eigen lettertypes

Bij *Meer opmaak* → *Lettertype* kun je met *+ Font toevoegen* een fontbestand uploaden (.ttf, .otf, .woff of .woff2, maximaal 5 MB). Het wordt op de server bewaard in `./data/fonts`, dus het staat op elk apparaat, en je kiest het net als de ingebouwde lettertypes. Verwijderen doe je door het font te kiezen en twee keer op *Dit font verwijderen* te tikken. Labels met een verwijderd font vallen terug op het standaardlettertype.

Een fontbestand heeft één stijl. Heeft het geen vette versie, dan maakt de browser de letters zelf dikker als je *Vet* kiest. Upload alleen fonts waarvan de licentie dat toestaat.

## Goed om te weten

- Een P-touch verspilt bij de eerste label van een printopdracht altijd een stukje tape (ongeveer 2,5 cm), omdat de snijder voor de printkop zit. Print daarom liever meerdere labels tegelijk in de lijstmodus. De optie *Tape sparen* laat het laatste label vastzitten tot de volgende print, zodat je minder verspilt.
- *Halve snede* snijdt alleen door de labellaag. Je krijgt dan één strip waar je de labels los van trekt.

## Problemen oplossen

- **Status zegt "Offline"**: controleer het IP-adres en of je `http://<printer-ip>` in de browser kunt openen. Een printer in Wireless Direct-modus is niet bereikbaar vanaf je netwerk.
- **Label staat ondersteboven of gespiegeld**: zet `FLIP=1` in `.env` en herstart met `docker compose up -d`.
- **De printer geeft een fout over de tape**: kies in de app de breedte die echt in de printer zit. De app controleert dat vlak voor het printen.

## Testen zonder printer

```sh
pip install -r requirements.txt pytest httpx
python -m pytest                       # tests van protocol en server
python -m tools.fake_printer 12        # nep-printer op poort 9100, slaat labels op als PNG
node --test                            # tests van het LetraTag-protocol (Node 18 of nieuwer)
```

## Techniek

- `app/ptouch.py`: het Brother-rasterprotocol (PackBits-compressie, statusverzoek, snij-opties)
- `app/static/letratag.js`: het Bluetooth-protocol van de LetraTag 200B, gebruikt vanuit de browser
- `app/main.py`: de FastAPI-server; `app/i18n.py` bevat de teksten van de server
- `app/static/`: de webinterface (vanilla JS); de labels worden in de browser getekend en als 1-bit PNG naar de server gestuurd. De teksten staan in `app/static/i18n.js`
- Zoekwoorden voor iconen: `NL`/`NL8` en `EN`/`EN8` in `tools/build_assets.py`
- Iconen: [Material Design Icons](https://pictogrammers.com/library/mdi/) (Apache 2.0) en [Icons8](https://icons8.com) (gratis licentie met link, zelf gedownload in `icons/`). Lettertypes: Inter en Nunito (OFL).

## Licentie

MIT, zie [LICENSE](LICENSE). Dat geldt voor de code; voor de iconen en lettertypes gelden hun eigen licenties (zie hierboven).
