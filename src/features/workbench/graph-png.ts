// Spend extra pixels on detail when practical, but never shrink labels below
// their native size just to fit a single canvas.
export function pngExportScale(width: number, height: number, activityCount: number) {
  const preferred = activityCount <= 2 ? 1 : activityCount <= 8 ? 1.5 : 2;
  return Math.max(1, Math.min(preferred, Math.sqrt(24_000_000 / (width * height))));
}

const crcTable = Uint32Array.from({ length: 256 }, (_, n) => {
  let crc = n;
  for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  return crc;
});

// PNG chunks contain a big-endian length, type, payload and CRC of type + payload.
function pngChunk(type: string, data: Uint8Array) {
  const bytes = new Uint8Array(data.length + 12);
  const view = new DataView(bytes.buffer);
  view.setUint32(0, data.length);
  bytes.set(new TextEncoder().encode(type), 4);
  bytes.set(data, 8);
  let crc = 0xffffffff;
  for (let i = 4; i < bytes.length - 4; i++) {
    crc = crcTable[(crc ^ bytes[i]) & 255] ^ (crc >>> 8);
  }
  view.setUint32(bytes.length - 4, crc ^ 0xffffffff);
  return bytes;
}

const TILE_WIDTH = 8192;
const STRIP_PIXELS = 4_000_000;

export async function renderGraphPng(
  width: number,
  height: number,
  drawTile: (context: CanvasRenderingContext2D, x: number, y: number) => Promise<void>,
  progress: (percent: number) => void,
) {
  const canvas = document.createElement("canvas");
  canvas.width = Math.min(width, TILE_WIDTH);
  canvas.height = Math.min(height, Math.max(1, Math.floor(STRIP_PIXELS / width)));
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("Canvas not available");
  try {
    if (canvas.width === width && canvas.height === height) {
      await drawTile(context, 0, 0);
      return await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("PNG encoding failed")), "image/png");
      });
    }

    // Stream one zlib payload across all strips. A full-size canvas would
    // require several GB for large inventories and can silently render blank.
    const header = new Uint8Array(13);
    const view = new DataView(header.buffer);
    view.setUint32(0, width);
    view.setUint32(4, height);
    header.set([8, 6], 8); // 8-bit RGBA
    const parts: BlobPart[] = [new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]), pngChunk("IHDR", header)];
    const stride = width * 4 + 1; // one zero filter byte before every scanline
    let y = 0;
    const strips = new ReadableStream<Uint8Array<ArrayBuffer>>({
      async pull(controller) {
        const rows = Math.min(canvas.height, height - y);
        const strip = new Uint8Array(stride * rows);
        for (let x = 0; x < width; x += canvas.width) {
          const columns = Math.min(canvas.width, width - x);
          await drawTile(context!, x, y);
          const { data } = context!.getImageData(0, 0, columns, rows);
          for (let row = 0; row < rows; row++) {
            strip.set(data.subarray(row * columns * 4, (row + 1) * columns * 4), row * stride + 1 + x * 4);
          }
        }
        controller.enqueue(strip);
        y += rows;
        progress(Math.floor(100 * y / height));
        if (y === height) controller.close();
      },
    });
    await strips.pipeThrough(new CompressionStream("deflate")).pipeTo(new WritableStream({
      write(data) { parts.push(pngChunk("IDAT", data)); },
    }));
    parts.push(pngChunk("IEND", new Uint8Array()));
    return new Blob(parts, { type: "image/png" });
  } finally {
    canvas.width = canvas.height = 0;
  }
}
