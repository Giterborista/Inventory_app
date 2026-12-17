// Run with Node 22.18+ using: node --test scripts/graph-png.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { crc32, inflateSync } from "node:zlib";
import { pngExportScale, renderGraphPng } from "../src/features/workbench/graph-png.ts";

test("PNG scale stays economical for small projects and never shrinks large graphs", () => {
  assert.equal(pngExportScale(920, 112, 1), 1);
  assert.equal(pngExportScale(2000, 1000, 12), 2);
  assert.equal(pngExportScale(13912, 42193, 79), 1);
  assert.equal(pngExportScale(50000, 500, 80), 1);
});

test("PNG stitches partial tiles and strips in order, with valid chunk checksums", async (t) => {
  const width = 8301;
  const height = 503;
  const progress = [];
  const canvas = { getContext: () => context };
  const context = {
    canvas,
    getImageData(x, y, w, h) {
      const data = new Uint8ClampedArray(w * h * 4);
      for (let i = 0; i < w * h; i++) {
        data[i * 4] = (this.left + i % w) % 251;
        data[i * 4 + 1] = (this.top + Math.floor(i / w)) % 251;
        data[i * 4 + 3] = 255;
      }
      return { data };
    },
  };
  globalThis.document = { createElement: () => canvas };
  t.after(() => { delete globalThis.document; });
  const blob = await renderGraphPng(width, height, async (ctx, x, y) => {
    ctx.left = x;
    ctx.top = y;
  }, (value) => progress.push(value));
  assert.equal(progress.at(-1), 100);
  assert.ok(progress.length > 1);
  const png = Buffer.from(await blob.arrayBuffer());
  assert.equal(png.readUInt32BE(16), width);
  assert.equal(png.readUInt32BE(20), height);
  const payload = [];
  for (let offset = 8; offset < png.length;) {
    const end = offset + 8 + png.readUInt32BE(offset);
    assert.equal(crc32(png.subarray(offset + 4, end)), png.readUInt32BE(end));
    if (png.toString("ascii", offset + 4, offset + 8) === "IDAT") {
      payload.push(png.subarray(offset + 8, end));
    }
    offset = end + 4;
  }
  const pixels = inflateSync(Buffer.concat(payload));
  const stride = width * 4 + 1;
  assert.equal(pixels.length, height * stride);
  for (let y = 0; y < height; y++) {
    assert.equal(pixels[y * stride], 0);
    for (const x of [0, 8191, 8192, width - 1]) {
      const offset = y * stride + 1 + 4 * x;
      assert.deepEqual([...pixels.subarray(offset, offset + 4)], [x % 251, y % 251, 0, 255]);
    }
  }
});
