// Tests for the LetraTag 200B protocol in app/static/letratag.js. Run from the repository root with: node --test
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const LT = createRequire(import.meta.url)("../app/static/letratag.js");

/** An image of the given size with the listed [x, y] pixels black. */
const image = (width, height, black = []) => {
  const set = new Set(black.map(([x, y]) => `${x},${y}`));
  return [width, height, (x, y) => set.has(`${x},${y}`)];
};
const column = (enc, i) => [...enc.data.subarray(i * 4, i * 4 + 4)];

test("printable rows sit at rows 1..30 of the 32-row frame", () => {
  const enc = LT.encodeImage(...image(4, 30, [[0, 0], [1, 6], [2, 7], [3, 29]]), { margin: 0 });
  assert.equal(enc.cols, 8); // every column twice
  assert.deepEqual(column(enc, 0), [0, 0, 0, 0x40]); // row 0 -> frame row 1
  assert.deepEqual(column(enc, 2), [0, 0, 0, 0x01]); // row 6 -> frame row 7
  assert.deepEqual(column(enc, 4), [0, 0, 0x80, 0]); // row 7 -> frame row 8
  assert.deepEqual(column(enc, 6), [0x02, 0, 0, 0]); // row 29 -> frame row 30
});

test("each column is sent twice, with blank margins around the label", () => {
  const enc = LT.encodeImage(...image(1, 30, [[0, 0]]), { margin: 2 });
  assert.equal(enc.cols, (1 + 2 * 2) * LT.STRETCH);
  const cols = Array.from({ length: enc.cols }, (_, i) => column(enc, i).some(Boolean));
  assert.deepEqual(cols, [false, false, false, false, true, true, false, false, false, false]);
});

test("a shorter image is centred on the head", () => {
  const enc = LT.encodeImage(...image(1, 28, [[0, 0]]), { margin: 0 });
  assert.deepEqual(column(enc, 0), [0, 0, 0, 0x20]); // row 0 of 28 -> head row 1 -> frame row 2
});

test("flip turns the label 180 degrees", () => {
  const enc = LT.encodeImage(...image(2, 30, [[0, 0]]), { margin: 0, flip: true });
  assert.deepEqual(column(enc, 0), [0, 0, 0, 0]);
  assert.deepEqual(column(enc, 2), [0x02, 0, 0, 0]); // ends up at the last column, bottom row
});

test("job header and body", () => {
  const job = LT.buildJob(LT.encodeImage(...image(1, 30, [[0, 0]]), { margin: 0 }));
  assert.deepEqual([...job.header], [0xff, 0xf0, 0x12, 0x34, 32, 0, 0, 0, 0x55]);
  assert.deepEqual([...job.body], [
    0x1b, 0x73, 0x9a, 0x02, 0x00, 0x00,
    0x1b, 0x44, 0x01, 0x02, 2, 0, 0, 0, 32, 0, 0, 0,
    0, 0, 0, 0x40, 0, 0, 0, 0x40,
    0x1b, 0x45, 0x1b, 0x41, 0x1b, 0x51,
  ]);
});

test("chunks: numbered, number 27 skipped, magic after the last one", () => {
  const body = new Uint8Array(30 * 500 + 7).map((_, i) => i & 0xff);
  const header = new Uint8Array(9);
  const out = LT.chunks({ header, body });
  assert.equal(out[0], header);
  const parts = out.slice(1);
  assert.equal(parts.length, 31);
  assert.deepEqual(parts.map((c) => c[0]), [...Array(27).keys(), 28, 29, 30, 31]);
  assert.ok(parts.every((c) => c.length <= 503));
  const last = parts.at(-1);
  assert.deepEqual([...last.subarray(-2)], [0x12, 0x34]);
  assert.equal(last.length, 1 + 7 + 2);
  const joined = parts.flatMap((c, i) => [...c.subarray(1, i === parts.length - 1 ? -2 : undefined)]);
  assert.deepEqual(joined, [...body]);
});

test("a body of exactly one chunk gets the magic too", () => {
  const out = LT.chunks({ header: new Uint8Array(9), body: new Uint8Array(500) });
  assert.equal(out.length, 2);
  assert.equal(out[1].length, 503);
});

test("result codes", () => {
  assert.deepEqual(LT.result(0), { ok: true, key: "ltOk" });
  assert.deepEqual(LT.result(3), { ok: true, key: "ltLowBattery" });
  assert.deepEqual(LT.result(null), { ok: true, key: "ltNoStatus" });
  assert.equal(LT.result(2).ok, false);
  assert.equal(LT.result(5).ok, false);
  assert.equal(LT.result(7).key, "ltNoCassette");
});

test("too long labels are refused", () => {
  assert.throws(() => LT.encodeImage(...image(5000, 30)), (e) => e.key === "ltTooLong");
});

test("no Web Bluetooth outside a browser", () => {
  assert.equal(LT.unavailable(), "ltNoBluetooth");
});

test("experiment: 64-row test pattern", () => {
  const enc = LT.testPattern(64);
  assert.equal(enc.frame, 64);
  assert.equal(enc.data.length, enc.cols * 8); // 8 bytes per column
  const col = (x) => [...enc.data.subarray(x * 8, x * 8 + 8)];
  assert.deepEqual(col(0), [0, 0, 0, 0, 0, 0, 0, 0]);                 // blank edge
  assert.deepEqual(col(32), Array(8).fill(0xff));                      // solid bar
  const stairs = 32 + 80 + 24;
  for (let k = 0; k < 8; k++) {
    const expected = Array(8).fill(0);
    expected[7 - k] = 0xff;                                             // step k = rows 8k..8k+7
    assert.deepEqual(col(stairs + k * 48), expected, `step ${k + 1}`);
  }
  const job = LT.buildJob(enc);
  assert.deepEqual([...job.body.subarray(6, 18)], [0x1b, 0x44, 0x01, 0x02, ...[enc.cols & 0xff, enc.cols >> 8, 0, 0], 64, 0, 0, 0]);
});

test("experiment: a 32-row test pattern matches the normal frame layout", () => {
  const enc = LT.testPattern(32);
  assert.equal(enc.data.length, enc.cols * 4);
  const job = LT.buildJob(enc);
  assert.deepEqual([...job.body.subarray(14, 18)], [32, 0, 0, 0]);
});
