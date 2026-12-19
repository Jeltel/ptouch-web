<p align="center">
  <img src="app/static/icon.svg" alt="" width="96" height="96">
</p>

<h1 align="center">Label printer for the Brother PT-P750W</h1>

<p align="center"><b>English</b> · <a href="README.nl.md">Nederlands</a></p>

A small web app for designing neat labels and printing them over Wi-Fi, made mainly for use on a phone.

<p align="center">
  <img src="docs/screenshot.png" alt="The app (in Dutch) in list mode with three labels: Rijst, Linzen and Suiker" width="720">
</p>

- Labels with an icon, text, an optional second line and a frame
- The preview shows exactly what will be printed, pixel for pixel at 180 dpi
- List mode: one name per line, then print them all at once, optionally all the same length. You can change the icon per line
- Icons are suggested automatically from what you type (salt, rice, screws…), with over 7000 icons to choose from. For the kitchen you can add icons from Icons8 (garlic, onion, flour…)
- With a fixed length, long names automatically wrap onto two lines when that makes the letters bigger
- Saved labels are stored on the server, so you see them on every device
- Asks the printer which tape is loaded and suggests that width
- In English or Dutch: choose with `LANGUAGE` in `.env`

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

The `iconen/` folder is empty in this repository: Icons8 icons may not be redistributed, so you download them yourself. The app works fine without them, using only the Material Design Icons.

The kitchen icons come from [Icons8](https://icons8.com). Their free licence allows PNGs up to 100 px with a link to icons8.com, which the app shows at the bottom. You can download up to 200 per day.

1. On icons8.com, choose icons in a black line style (no colour: every colour becomes black or white on the label). Stick to one style as much as you can.
2. Download them as PNG, 100 px. You can leave the zip as it is.
3. Put the zip (or loose `icons8-…-100.png` files) in the `iconen/` folder.
4. Rebuild: `docker compose up -d --build`.

The app takes the largest version of each icon and puts the Icons8 icons at the top under "Kitchen". Which words lead to which icon is set in `EN8` (English) and `NL8` (Dutch) in `tools/build_assets.py`; during the build the script reports names listed there that it can't find. The `iconen/` folder must exist, even when empty.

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
```

## How it works

- `app/ptouch.py`: the Brother raster protocol (PackBits compression, status request, cut options)
- `app/main.py`: the FastAPI server; `app/i18n.py` holds the server's texts
- `app/static/`: the web interface (vanilla JS); labels are drawn in the browser and sent to the server as 1-bit PNGs. The interface texts are in `app/static/i18n.js`
- Icon search words: `EN`/`EN8` and `NL`/`NL8` in `tools/build_assets.py`
- Icons: [Material Design Icons](https://pictogrammers.com/library/mdi/) (Apache 2.0) and [Icons8](https://icons8.com) (free licence with a link, downloaded yourself into `iconen/`). Fonts: Inter and Nunito (OFL).

## Licence

MIT, see [LICENSE](LICENSE). This applies to the code; the icons and fonts have their own licences (see above).
