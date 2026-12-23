"use strict";

// DYMO LetraTag 200B over Bluetooth LE, straight from the browser (Web Bluetooth).
//
// DYMO publishes no documentation for this protocol. This follows the open-source driver
// ysfchn/dymo-bluetooth (MIT), cross-checked against thermal-label.github.io/letratag.
// It has not been tested against a real printer by the author of this app: see the README.
//
// The print head has 30 printable dots across the 12 mm tape. Each image column is sent
// twice (STRETCH), like DYMO's own app does, because the tape advances in half steps.
// An image for this module is laid out the way you read the label: width = length, height = 30.

const LetraTag = (() => {
  const SERVICE = "be3dd650-2b3d-42f1-99c1-f0f749dd0678";
  const TX_PREFIX = "be3dd651"; // print request: we write the job here
  const RX_PREFIX = "be3dd652"; // print reply: the printer notifies the result here

  const HEAD = 30;     // printable rows (dots across the tape)
  const FRAME = 32;    // rows per column on the wire: 4 bytes, with the 30 printable rows from row 1
  const STRETCH = 2;   // every image column is printed this many times
  const DPI = 200;     // one image dot is 1/200 inch both ways (checked on a print: 30 dots ≈ 3.8 mm)
  const MARGIN = 8;    // blank image columns before and after each label (≈ 1 mm); short jobs are sometimes ignored
  const MAX_COLUMNS = 8000; // limit in the reference driver
  const CHUNK = 500;
  const MAGIC = [0x12, 0x34];

  const le32 = (n) => [n & 0xff, (n >>> 8) & 0xff, (n >>> 16) & 0xff, (n >>> 24) & 0xff];

  /**
   * Turn an image into column data: 4 bytes per printed column.
   * black(x, y) says whether a pixel is black; height is centred on the 30 printable rows.
   */
  function encodeImage(width, height, black, { flip = false, margin = MARGIN } = {}) {
    const cols = (width + 2 * margin) * STRETCH;
    if (cols > MAX_COLUMNS) throw Object.assign(new Error("label too long"), { key: "ltTooLong" });
    const data = new Uint8Array(cols * 4);
    const top = Math.floor((HEAD - height) / 2);
    for (let x = 0; x < width; x++) {
      const col = new Uint8Array(4);
      for (let y = 0; y < height; y++) {
        const row = y + top; // 0..29 on the head
        if (row < 0 || row >= HEAD) continue;
        if (!black(flip ? width - 1 - x : x, flip ? height - 1 - y : y)) continue;
        const r = row + 1; // printable rows sit at 1..30 of the 32-row frame
        col[3 - (r >> 3)] |= 0x80 >> (r & 7);
      }
      for (let s = 0; s < STRETCH; s++) data.set(col, ((margin + x) * STRETCH + s) * 4);
    }
    return { cols, data };
  }

  /**
   * EXPERIMENT: a test pattern for a frame of `frame` rows (8 rows per byte), to find out whether
   * the printer can print more than 32 rows. From left to right: a solid bar over all rows, a staircase
   * of steps that are each 8 rows high (step 1 = top 8 rows), and another solid bar.
   * Columns here are printed columns (no STRETCH): 48 columns ≈ 3 mm.
   */
  function testPattern(frame = 64) {
    const bpc = frame / 8, edge = 32, bar = 80, gap = 24, step = 48, steps = bpc;
    const cols = 2 * edge + 2 * bar + 2 * gap + steps * step;
    const data = new Uint8Array(cols * bpc);
    const fill = (from, n, rows) => {
      for (let x = from; x < from + n; x++) for (const r of rows) data[x * bpc + (bpc - 1 - (r >> 3))] |= 0x80 >> (r & 7);
    };
    const all = [...Array(frame).keys()];
    let x = edge;
    fill(x, bar, all); x += bar + gap;
    for (let k = 0; k < steps; k++, x += step) fill(x, step, all.slice(k * 8, k * 8 + 8));
    x += gap;
    fill(x, bar, all);
    return { cols, data, frame };
  }

  /** The whole print job for one label: a 9-byte header and the body. */
  function buildJob({ cols, data, frame = FRAME }) {
    const body = new Uint8Array([
      0x1b, 0x73, 0x9a, 0x02, 0x00, 0x00,                          // ESC s: start, fixed job id
      0x1b, 0x44, 0x01, 0x02, ...le32(cols), ...le32(frame),       // ESC D: 1 bpp, align 2, width, height
      ...data,
      0x1b, 0x45,                                                  // ESC E: feed
      0x1b, 0x41,                                                  // ESC A: report status
      0x1b, 0x51,                                                  // ESC Q: end
    ]);
    const head = [0xff, 0xf0, ...MAGIC, ...le32(body.length)];
    const header = new Uint8Array([...head, head.reduce((a, b) => a + b, 0) & 0xff]);
    return { header, body };
  }

  /** The Bluetooth writes for a job: the header, then numbered pieces of the body. */
  function chunks({ header, body }) {
    const out = [header];
    for (let i = 0, step = 0; step < body.length; i++, step += CHUNK) {
      const piece = body.subarray(step, step + CHUNK);
      const last = step + CHUNK >= body.length;
      const c = new Uint8Array(1 + piece.length + (last ? MAGIC.length : 0));
      c[0] = i >= 27 ? i + 1 : i; // DYMO's app skips number 27, so the reference driver does too
      c.set(piece, 1);
      if (last) c.set(MAGIC, 1 + piece.length);
      out.push(c);
    }
    return out;
  }

  /** What a result code from the printer (ESC R <code>) means. */
  function result(code) {
    switch (code) {
      case 0: case 1: return { ok: true, key: "ltOk" };
      case 3: return { ok: true, key: "ltLowBattery" };
      case 4: return { ok: false, key: "ltCancelled" };
      case 6: return { ok: false, key: "ltBatteryEmpty" };
      case 7: return { ok: false, key: "ltNoCassette" };
      case null: case undefined: return { ok: true, key: "ltNoStatus" };
      default: return { ok: false, key: "ltFailed" };
    }
  }

  // ---------------------------------------------------------------- Bluetooth

  let device = null, tx = null, rx = null, waiter = null;
  let onchange = () => {};

  const fail = (key, extra = {}) => Object.assign(new Error(key), { key, ...extra });

  /** null if Web Bluetooth can be used here, otherwise the key of a text that says why not. */
  function unavailable() {
    if (typeof window === "undefined") return "ltNoBluetooth";
    if (!window.isSecureContext) return "ltNeedsHttps";
    if (!navigator.bluetooth) return "ltNoBluetooth";
    return null;
  }

  const connected = () => !!(device && device.gatt.connected && tx);

  function onReply(e) {
    const v = new Uint8Array(e.target.value.buffer, e.target.value.byteOffset, e.target.value.byteLength);
    if (v.length >= 3 && v[0] === 0x1b && v[1] === 0x52 && waiter) waiter(v[2]);
  }

  async function pick() {
    try {
      return await navigator.bluetooth.requestDevice({
        filters: [{ services: [SERVICE] }, { namePrefix: "Letratag" }, { namePrefix: "DYMO LT" }],
        optionalServices: [SERVICE],
      });
    } catch (e) {
      if (e.name === "NotFoundError") throw fail("ltNoneChosen");
      throw fail("ltConnectFailed", { detail: e.message });
    }
  }

  /** Connect to the printer. With interactive, Chrome may show its device chooser (needs a tap). */
  async function connect(interactive = true) {
    const why = unavailable();
    if (why) throw fail(why);
    if (connected()) return;
    if (!device && navigator.bluetooth.getDevices) {
      // A printer chosen in an earlier visit, if the browser remembers the permission.
      const known = await navigator.bluetooth.getDevices().catch(() => []);
      device = known.find((d) => /^(letratag|dymo lt)/i.test(d.name || "")) || null;
    }
    if (!device) {
      if (!interactive) return;
      device = await pick();
    }
    if (!device.ltListening) {
      device.ltListening = true;
      device.addEventListener("gattserverdisconnected", () => { tx = rx = null; onchange(); });
    }
    try {
      const server = await device.gatt.connect();
      const service = await server.getPrimaryService(SERVICE).catch(() => { throw fail("ltUnexpected"); });
      const chars = await service.getCharacteristics();
      const t = chars.find((c) => c.uuid.startsWith(TX_PREFIX));
      const r = chars.find((c) => c.uuid.startsWith(RX_PREFIX));
      if (!t || !r) throw fail("ltUnexpected");
      await r.startNotifications();
      r.addEventListener("characteristicvaluechanged", onReply);
      tx = t; rx = r;
    } catch (e) {
      tx = rx = null;
      if (!interactive) { onchange(); return; }
      // A remembered printer may be out of reach or renamed: let the user choose again next time.
      device = null;
      throw e.key ? e : fail("ltConnectFailed", { detail: e.message });
    } finally {
      onchange();
    }
  }

  /** Wait for the result notification. The printer first sends 0 or 1 ("printing"), then the result. */
  function awaitResult(timeoutMs) {
    return new Promise((resolve) => {
      let started = false;
      let timer = setTimeout(() => finish(null), timeoutMs);
      function finish(code) { clearTimeout(timer); waiter = null; resolve(code); }
      waiter = (code) => {
        if (!started && (code === 0 || code === 1)) {
          started = true;
          clearTimeout(timer);
          timer = setTimeout(() => finish(code), 15000); // no second message: assume this was it
          return;
        }
        finish(code);
      };
    });
  }

  /**
   * Print one label. image = { width, height, black(x, y) }.
   * Returns { ok, key, code }; key is the text to show (see result()).
   */
  async function print(image, opts = {}) {
    return send(buildJob(encodeImage(image.width, image.height, image.black, opts)));
  }

  /** EXPERIMENT: print testPattern(frame). */
  async function printTest(frame = 64) {
    return send(buildJob(testPattern(frame)));
  }

  async function send(job) {
    await connect(true);
    if (!connected()) throw fail("ltConnectFailed", { detail: "" });
    const done = awaitResult(20000 + job.body.length / 4 * 10); // longer labels take longer
    try {
      for (const c of chunks(job)) {
        if (tx.properties.write) await tx.writeValueWithResponse(c);
        else { await tx.writeValueWithoutResponse(c); await new Promise((r) => setTimeout(r, 20)); }
      }
    } catch (e) {
      waiter = null;
      throw fail("ltLost", { detail: e.message });
    }
    const code = await done;
    return { ...result(code), code };
  }

  return {
    HEAD, DPI, MARGIN, STRETCH, SERVICE,
    encodeImage, testPattern, buildJob, chunks, result,
    unavailable, connect, connected, print, printTest,
    set onchange(fn) { onchange = fn; },
    get name() { return device?.name || null; },
  };
})();

if (typeof module !== "undefined") module.exports = LetraTag;
