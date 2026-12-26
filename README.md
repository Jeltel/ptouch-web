<p align="center">
  <img src="app/static/icon.svg" alt="" width="96" height="96">
</p>

<h1 align="center">Label printer for the Brother PT-P750W</h1>

<p align="center"><b>English</b> · <a href="README.nl.md">Nederlands</a></p>

A small web app for designing neat labels and printing them over Wi-Fi, made mainly for use on a phone.

<p align="center">
  <img src="docs/screenshot-en.png" alt="The app in list mode with three labels: Rice, Lentils and Sugar" width="720">
</p>

- Labels with an icon, text, an optional second line and a frame. Instead of an icon you can use a short code of up to 3 characters, such as A1 or B12
- Adjustable space inside the frame, four text sizes (mini to large) and your own fonts
- The preview shows exactly what will be printed, pixel for pixel at 180 dpi
- List mode: one name per line, then print them all at once, optionally all the same length. You can change the icon per line
- Icons are suggested automatically from what you type (salt, rice, screws…), with over 7000 icons to choose from. For the kitchen you can add icons from Icons8 (garlic, onion, flour…)
- With a fixed length, long names automatically wrap onto two lines when that makes the letters bigger
- Saved labels are stored on the server, so you see them on every device
- Asks the printer which tape is loaded and suggests that width
- In English or Dutch: choose with `LANGUAGE` in `.env`
- Experimental: can also print to a DYMO LetraTag 200B over Bluetooth, straight from the phone (see below)

## Installation

1. Make sure the printer is on your Wi-Fi in **infrastructure mode**, not Wireless Direct. Set that up once with Brother's *Printer Setting Tool* or through the printer's menu. Give the printer a fixed IP address in your router.
2. Get the code and create your settings file:

   ```sh
   git clone https://github.com/Jeltel/ptouch-web.git
   cd ptouch-web
   cp .env.example .env
   ```

3. Put the printer's IP address in `.env` at `PRINTER_HOST`.
4. Start the app:

   ```sh
   docker compose up -d --build
   ```

5. Open `http://<ip-of-your-docker-host>:8080` on your phone. Use "Add to Home Screen" to get it as an app. The app has no login of its own, so don't expose it to the internet, or put a reverse proxy with a login in front of it (see below).

The first build takes a few minutes, because it downloads the icons and fonts.

### Behind a reverse proxy

If you run, for example, Nginx Proxy Manager on a Docker network called `proxy`, create a file `docker-compose.override.yaml` next to `docker-compose.yaml`. Docker Compose reads it automatically:

```yaml
services:
  labelprinter:
    ports: !reset []      # no published port
    expose:
      - "8080"
    networks:
      - proxy

networks:
  proxy:
    external: true
    name: proxy
```

In the proxy, create a host with Forward Hostname `labelprinter` and port `8080`, and put something like Authelia in front of it.

## Settings (.env)

| Variable | Default | Description |
|---|---|---|
| `PRINTER_HOST` | – | IP address of the printer |
| `PRINTER_PORT` | `9100` | Raw print port |
| `MARGIN_DOTS` | `14` | Blank space before and after each label, in dots (14 ≈ 2 mm) |
| `FLIP` | `0` | Set to `1` if labels come out upside down |
| `LANGUAGE` | `en` | Interface language: `en` (English) or `nl` (Dutch) |

Saved labels are stored in `./data/labels.json` (at most 500). If that file can't be read, the app moves it aside as `labels.broken-<date>.json`. The last print job sent is kept in `./data/last_job.bin`, which helps when troubleshooting.

## Adding kitchen icons from Icons8

The `icons/` folder is empty in this repository: Icons8 icons may not be redistributed, so you download them yourself. The app works fine without them, using only the Material Design Icons.

The kitchen icons come from [Icons8](https://icons8.com). Their free licence allows PNGs up to 100 px with a link to icons8.com, which the app shows at the bottom. You can download up to 200 per day.

1. On icons8.com, choose icons in a black line style (no colour: every colour becomes black or white on the label). Stick to one style as much as you can.
2. Download them as PNG, 100 px. You can leave the zip as it is.
3. Put the zip (or loose `icons8-…-100.png` files) in the `icons/` folder.
4. Rebuild: `docker compose up -d --build`.

The app takes the largest version of each icon and puts the Icons8 icons at the top under "Kitchen". Which words lead to which icon is set in `EN8` (English) and `NL8` (Dutch) in `tools/build_assets.py`; during the build the script reports names listed there that it can't find. The `icons/` folder must exist, even when empty.

## DYMO LetraTag 200B (experimental)

The app can also print to a DYMO LetraTag 200B. That printer only has Bluetooth, so the browser on your phone talks to it directly (Web Bluetooth) and the server isn't involved. Choose **DYMO LetraTag** under *Printer*.

- Works in **Chrome on Android** and in Chrome or Edge on a computer. It does **not** work on an iPhone or iPad (Safari has no Web Bluetooth); the app says so.
- The app must be opened over **HTTPS** (for example behind the reverse proxy above) or on `localhost`. Over plain `http://<ip>:8080` the browser blocks Bluetooth.
- The first time you print, Chrome asks which printer to use. Switch the LetraTag on, close the lid and choose it in the list. Tap the status button at the top to connect beforehand.
- Only 12 mm tape. The print head has 30 dots at 200 dpi, so the print is only about 4 mm high, even on 12 mm tape (tested: the printer ignores a request for a taller print and always reads 32 rows per column), and much coarser than on a P-touch; the preview shows exactly that. Leave the frame off for bigger letters. Cut the label off with the printer's own cutter.
- Labels upside down? Tick *Turn labels 180°* under *Printer*.

DYMO doesn't publish this protocol. The app follows the open-source driver [ysfchn/dymo-bluetooth](https://github.com/ysfchn/dymo-bluetooth) (MIT) and the notes at [thermal-label.github.io/letratag](https://thermal-label.github.io/letratag/protocol/letratag-bt). It hasn't been tested on every printer, and some details are guesses: the length shown in mm is an estimate, and how wide a label comes out may differ a little. Problems or a print that looks wrong? Please open an issue with a photo.

### Testing on a real LetraTag

This support hasn't been tried on a real printer yet. If you have a LetraTag 200B, you can help:

1. Get the code from this branch and start it. `PRINTER_HOST` can stay empty if you have no Brother:

   ```sh
   git clone -b dymo https://github.com/Jeltel/ptouch-web.git
   cd ptouch-web
   cp .env.example .env
   docker compose up -d --build
   ```

2. Open the app in Chrome:
   - **On a computer with Bluetooth:** open `http://localhost:8080` on the same computer that runs Docker. Bluetooth works on `localhost` without HTTPS. This is the quickest way.
   - **On an Android phone:** the app must be opened over HTTPS, for example behind a reverse proxy (see above).
3. Choose **DYMO LetraTag** under *Printer*, type a word and tap *Print*. Switch the LetraTag on, close the lid and choose it in Chrome's list.

Check these things. They are guesses that only a real print can confirm:

- **Direction:** is the text upside down? Then tick *Turn labels 180°*.
- **Width:** do labels come out stretched or squashed compared with the preview? Each image column is sent twice (`STRETCH` in `app/static/letratag.js`), as DYMO's own app does. Try `1` or `3` if the proportions are off.
- **Length:** measure a label and compare it with the length the app shows. If it's far off, `DPI` in `app/static/letratag.js` is wrong (it only affects the mm values).
- **Short labels:** does a single short word print every time? Very short jobs are sometimes ignored by the printer.
- **Several labels:** does list mode, or more than one copy, print all of them?

Please report what you find in an issue, with a photo of the printed label next to the preview and the message the app showed.

## Your own fonts

Under *More styling* → *Font*, *+ Add font* lets you upload a font file (.ttf, .otf, .woff or .woff2, at most 5 MB). It is stored on the server in `./data/fonts`, so it's available on every device, and you can choose it like the built-in fonts. To delete a font, choose it and tap *Delete this font* twice. Labels that used a deleted font fall back to the standard font.

A font file has one style. If it has no bold version, the browser makes the letters thicker itself when you choose *Bold*. Only upload fonts whose licence allows it.

## Good to know

- A P-touch always wastes a bit of tape (about 2.5 cm) on the first label of a print job, because the cutter sits in front of the print head. So it's better to print several labels at once in list mode. The *Save tape* option leaves the last label attached until the next print, so less is wasted.
- *Half cut* only cuts through the label layer. You get one strip from which you peel the labels.

## Troubleshooting

- **Status says "Offline"**: check the IP address and whether you can open `http://<printer-ip>` in a browser. A printer in Wireless Direct mode can't be reached from your network.
- **Label is upside down or mirrored**: set `FLIP=1` in `.env` and restart with `docker compose up -d`.
- **The printer reports a tape error**: choose the width that is actually loaded in the printer. The app checks this just before printing.

## Testing without a printer

```sh
pip install -r requirements.txt pytest httpx
python -m pytest                       # protocol and server tests
python -m tools.fake_printer 12        # fake printer on port 9100, saves labels as PNG
node --test                            # LetraTag protocol tests (Node 18 or newer)
```

## How it works

- `app/ptouch.py`: the Brother raster protocol (PackBits compression, status request, cut options)
- `app/static/letratag.js`: the LetraTag 200B Bluetooth protocol, used from the browser
- `app/main.py`: the FastAPI server; `app/i18n.py` holds the server's texts
- `app/static/`: the web interface (vanilla JS); labels are drawn in the browser and sent to the server as 1-bit PNGs. The interface texts are in `app/static/i18n.js`
- Icon search words: `EN`/`EN8` and `NL`/`NL8` in `tools/build_assets.py`
- Icons: [Material Design Icons](https://pictogrammers.com/library/mdi/) (Apache 2.0) and [Icons8](https://icons8.com) (free licence with a link, downloaded yourself into `icons/`). Fonts: Inter and Nunito (OFL).

## Licence

MIT, see [LICENSE](LICENSE). This applies to the code; the icons and fonts have their own licences (see above).
