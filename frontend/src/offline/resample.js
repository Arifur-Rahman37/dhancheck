// Resizing the way Pillow does it, so the phone sees the same pixels the server would (docs/OFFLINE_BN.md).
// A browser canvas resizes differently (other filter, other edge rule) and tiny pixel differences can flip a photo
// across the "blurry" line or the "not sure" line. Images here are {data, width, height, ch}: interleaved Uint8ClampedArray.
// Ported from Pillow's Resample.c (precompute_coeffs, bilinear and bicubic with a = -0.5), Image.reduce and Image.thumbnail.
// Pillow uses fixed-point weights and rounds half up; this uses floats, so a pixel can differ by one grey level in rare ties.

const FILTERS = {
  bilinear: { support: 1, f: (x) => { x = Math.abs(x); return x < 1 ? 1 - x : 0; } },
  bicubic: {
    support: 2,
    f: (x) => {
      const a = -0.5;
      x = Math.abs(x);
      if (x < 1) return ((a + 2) * x - (a + 3)) * x * x + 1;
      if (x < 2) return (((x - 5) * x + 8) * x - 4) * a;
      return 0;
    },
  },
};

function coeffs(inSize, in0, in1, outSize, filt) {
  const scale = (in1 - in0) / outSize;
  const fscale = Math.max(scale, 1);
  const support = filt.support * fscale;
  const ksize = Math.ceil(support) * 2 + 1;
  const start = new Int32Array(outSize), count = new Int32Array(outSize), k = new Float64Array(outSize * ksize);
  const ss = 1 / fscale;
  for (let xx = 0; xx < outSize; xx++) {
    const center = in0 + (xx + 0.5) * scale;
    let xmin = Math.trunc(center - support + 0.5);
    if (xmin < 0) xmin = 0;
    let xmax = Math.trunc(center + support + 0.5);
    if (xmax > inSize) xmax = inSize;
    xmax -= xmin;
    let ww = 0;
    for (let x = 0; x < xmax; x++) { const w = filt.f((x + xmin - center + 0.5) * ss); k[xx * ksize + x] = w; ww += w; }
    if (ww !== 0) for (let x = 0; x < xmax; x++) k[xx * ksize + x] /= ww;
    start[xx] = xmin; count[xx] = xmax;
  }
  return { start, count, k, ksize };
}

/** Pillow's Image.resize(size, filter, box). `box` = [x0, y0, x1, y1] in source pixels (may be fractional). */
export function resample({ data, width: sw, height: sh, ch }, dw, dh, filter = "bilinear", box = [0, 0, sw, sh]) {
  const filt = FILTERS[filter];
  const needH = dw !== sw || box[0] !== 0 || box[2] !== sw;
  const needV = dh !== sh || box[1] !== 0 || box[3] !== sh;
  let cur = data, cw = sw;
  const ver = needV ? coeffs(sh, box[1], box[3], dh, filt) : null;
  const rowFirst = needV ? ver.start[0] : 0;
  let rowLast = sh;
  if (needV) { rowLast = 0; for (let y = 0; y < dh; y++) rowLast = Math.max(rowLast, ver.start[y] + ver.count[y]); }
  if (needH) {
    const hor = coeffs(sw, box[0], box[2], dw, filt);
    const rows = rowLast - rowFirst;
    const out = new Uint8ClampedArray(dw * rows * ch);
    for (let y = 0; y < rows; y++) {
      const srow = (y + rowFirst) * sw * ch;
      for (let x = 0; x < dw; x++) {
        const s = hor.start[x], n = hor.count[x], kb = x * hor.ksize;
        for (let c = 0; c < ch; c++) {
          let acc = 0;
          for (let i = 0; i < n; i++) acc += data[srow + (s + i) * ch + c] * hor.k[kb + i];
          out[(y * dw + x) * ch + c] = acc;
        }
      }
    }
    cur = out; cw = dw;
  }
  if (!needV) return { data: cur, width: cw, height: sh, ch };
  const base = needH ? rowFirst : 0;      // rows of `cur` start at rowFirst after the horizontal pass, at 0 otherwise
  const out = new Uint8ClampedArray(cw * dh * ch);
  for (let y = 0; y < dh; y++) {
    const s = ver.start[y] - base, n = ver.count[y], kb = y * ver.ksize;
    for (let x = 0; x < cw; x++) {
      for (let c = 0; c < ch; c++) {
        let acc = 0;
        for (let i = 0; i < n; i++) acc += cur[((s + i) * cw + x) * ch + c] * ver.k[kb + i];
        out[(y * cw + x) * ch + c] = acc;
      }
    }
  }
  return { data: out, width: cw, height: dh, ch };
}

/** Pillow's Image.reduce((fx, fy)): average blocks of fx x fy pixels (the last block may be smaller). */
export function reduceBox({ data, width: sw, height: sh, ch }, fx, fy) {
  const dw = Math.ceil(sw / fx), dh = Math.ceil(sh / fy);
  const out = new Uint8ClampedArray(dw * dh * ch);
  for (let y = 0; y < dh; y++) {
    const y0 = y * fy, y1 = Math.min(y0 + fy, sh);
    for (let x = 0; x < dw; x++) {
      const x0 = x * fx, x1 = Math.min(x0 + fx, sw), n = (x1 - x0) * (y1 - y0);
      for (let c = 0; c < ch; c++) {
        let sum = 0;
        for (let yy = y0; yy < y1; yy++) for (let xx = x0; xx < x1; xx++) sum += data[(yy * sw + xx) * ch + c];
        out[(y * dw + x) * ch + c] = Math.floor((sum + n / 2) / n);
      }
    }
  }
  return { data: out, width: dw, height: dh, ch };
}

/** Pillow's Image.thumbnail((m, m)) with its defaults (bicubic, reducing_gap 2.0). Never makes an image bigger. */
export function thumbnail(img, m) {
  const { width: w, height: h } = img;
  let x = m, y = m;
  if (x >= w && y >= h) return img;
  const aspect = w / h;
  const roundAspect = (num, key) => Math.max([Math.floor(num), Math.ceil(num)].reduce((a, b) => (key(b) < key(a) ? b : a)), 1);
  if (x / y >= aspect) x = roundAspect(y * aspect, (n) => Math.abs(aspect - n / y));
  else y = roundAspect(x / aspect, (n) => (n === 0 ? 0 : Math.abs(aspect - x / n)));
  if (x === w && y === h) return img;
  const fx = Math.trunc(w / x / 2.0) || 1, fy = Math.trunc(h / y / 2.0) || 1;
  let cur = img, box = [0, 0, w, h];
  if (fx > 1 || fy > 1) { cur = reduceBox(img, fx, fy); box = [0, 0, w / fx, h / fy]; }
  return resample(cur, x, y, "bicubic", box);
}

export function crop({ data, width: sw, ch }, x0, y0, cw, chh) {
  const out = new Uint8ClampedArray(cw * chh * ch);
  for (let y = 0; y < chh; y++) out.set(data.subarray(((y0 + y) * sw + x0) * ch, ((y0 + y) * sw + x0 + cw) * ch), y * cw * ch);
  return { data: out, width: cw, height: chh, ch };
}
