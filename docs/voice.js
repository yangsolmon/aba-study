// Speech made on the device itself (Supertonic 3, OpenRAIL-M). Runs as a web worker.
// The model files are fetched once from the maker's page and kept on the device; what is said never leaves it.
const ORT = 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/';
const HUB = 'https://huggingface.co/Supertone/supertonic-3/resolve/724fb5abbf5502583fb520898d45929e62f02c0b/';
const KEEP = 'aba-voice-1';
const SIZE = { 'onnx/duration_predictor.onnx': 3700147, 'onnx/text_encoder.onnx': 36416150, 'onnx/vector_estimator.onnx': 256534781, 'onnx/vocoder.onnx': 101424195 };
const SR = 44100;
let base = HUB, S = null, IX = null, VO = {}, CF = null, ep = '', busy = Promise.resolve(), stop = 0;

async function get(f, tick) {
  const c = await caches.open(KEEP).catch(() => null), u = base + f, hit = c && await c.match(u);
  if (hit) { const b = new Uint8Array(await hit.arrayBuffer()); if (!SIZE[f] || b.length === SIZE[f]) { tick && tick(b.length); return b; } await c.delete(u); }
  const r = await fetch(u, { credentials: 'omit', referrerPolicy: 'no-referrer' });
  if (!r.ok) throw Error('net ' + r.status);
  let b;
  if (SIZE[f]) {
    b = new Uint8Array(SIZE[f]); let n = 0; const rd = r.body.getReader();
    for (;;) { const { done, value } = await rd.read(); if (done) break; if (n + value.length > b.length) throw Error('size'); b.set(value, n); n += value.length; tick && tick(value.length); }
    if (n !== b.length) throw Error('cut');
  } else b = new Uint8Array(await r.arrayBuffer());
  if (c) await c.put(u, new Response(new Blob([b]))).catch(() => {});
  return b;
}
const js = async f => JSON.parse(new TextDecoder().decode(await get(f)));

async function init(o) {
  if (S) return;
  if (o.base) base = o.base;
  importScripts(ORT + 'ort.webgpu.min.js');
  ort.env.wasm.wasmPaths = ORT; ort.env.logLevel = 'error';
  const gpu = o.ep !== 'wasm' && self.navigator.gpu && await navigator.gpu.requestAdapter().catch(() => null);
  if (!gpu) ort.env.wasm.numThreads = self.crossOriginIsolated ? 4 : 1;
  ep = gpu ? 'webgpu' : 'wasm';
  const all = Object.values(SIZE).reduce((a, b) => a + b); let n = 0, last = 0;
  const tick = k => { n += k; const p = Math.floor(100 * n / all); if (p !== last) { last = p; postMessage({ t: 'load', p }); } };
  CF = await js('onnx/tts.json'); IX = await js('onnx/unicode_indexer.json');
  const s = {};
  for (const f of Object.keys(SIZE)) {
    const b = await get(f, tick);
    s[f.slice(5, -5)] = await ort.InferenceSession.create(b, { executionProviders: [ep], graphOptimizationLevel: 'all' });
  }
  S = s;
  await say({ id: 1e15, x: '그래.', v: 'F2', s: 1, n: 1 });   // the first run builds the programs: do it before anyone waits for an answer
}
async function voice(v) {
  if (!VO[v]) { const j = await js('voice_styles/' + v + '.json'), t = x => new ort.Tensor('float32', Float32Array.from(x.data.flat(9)), x.dims); VO[v] = { ttl: t(j.style_ttl), dp: t(j.style_dp) }; }
  return VO[v];
}
function ids(t) {
  t = t.normalize('NFKD').replace(/\p{Extended_Pictographic}|[\u{1f1e6}-\u{1f1ff}\ufe0f\u200d]/gu, '').replace(/[–‑—]/g, '-').replace(/[“”]/g, '"').replace(/[‘’´`]/g, "'").replace(/[_[\]|/#→←¯]/g, ' ').replace(/[♥☆♡©\\]/g, '').replace(/ ([,.!?;:'])/g, '$1').replace(/(["'])\1+/g, '$1').replace(/\s+/g, ' ').trim();
  if (!/[.!?;:,'")\]}…。」』】〉》›»]$/.test(t)) t += '.';
  return Array.from('<ko>' + t + '</ko>', c => IX[c.charCodeAt(0)] ?? -1).filter(x => x >= 0);
}
function gauss(n) { const a = new Float32Array(n); for (let i = 0; i < n; i += 2) { const r = Math.sqrt(-2 * Math.log(1 - Math.random())), t = 2 * Math.PI * Math.random(); a[i] = r * Math.cos(t); if (i + 1 < n) a[i + 1] = r * Math.sin(t); } return a; }
async function say(o) {
  const st = await voice(o.v), I = ids(o.x), L = I.length, T = (d, s) => new ort.Tensor('float32', d, s), N = o.n || 8;
  const ti = new ort.Tensor('int64', BigInt64Array.from(I, BigInt), [1, L]), tm = T(new Float32Array(L).fill(1), [1, 1, L]);
  const first = async (m, f) => Object.values(await S[m].run(f))[0];
  const d = (await first('duration_predictor', { text_ids: ti, style_dp: st.dp, text_mask: tm })).data[0] / (o.s || 1.05);
  const em = await first('text_encoder', { text_ids: ti, style_ttl: st.ttl, text_mask: tm });
  const ck = CF.ae.base_chunk_size * CF.ttl.chunk_compress_factor, dim = CF.ttl.latent_dim * CF.ttl.chunk_compress_factor, len = Math.max(1, Math.ceil(Math.floor(d * SR) / ck));
  let x = T(gauss(dim * len), [1, dim, len]); const lm = T(new Float32Array(len).fill(1), [1, 1, len]), tot = T(new Float32Array([N]), [1]);
  for (let i = 0; i < N; i++) { if (o.id < stop) return null; x = await first('vector_estimator', { noisy_latent: x, text_emb: em, style_ttl: st.ttl, text_mask: tm, latent_mask: lm, current_step: T(new Float32Array([i]), [1]), total_step: tot }); }
  let w = (await first('vocoder', { latent: x })).data;
  // trim the silence at both ends and bring every sentence to the same loudness
  let a = 0, b = w.length - 1; while (a < b && Math.abs(w[a]) < .012) a++; while (b > a && Math.abs(w[b]) < .012) b--;
  w = Float32Array.from(w.subarray(Math.max(0, a - 1300), Math.min(w.length, b + 4000)));
  let e = 0, k = 0, mx = 1e-4; for (const v of w) { const m = Math.abs(v); if (m > .02) { e += v * v; k++; } if (m > mx) mx = m; }
  const g = Math.min(.11 / Math.max(1e-4, Math.sqrt(e / Math.max(1, k))), .95 / mx); for (let i = 0; i < w.length; i++) w[i] *= g;
  return w;
}
onmessage = e => { const o = e.data;
  if (o.t === 'stop') { stop = o.id; return; }
  busy = busy.then(async () => {
    try {
      if (o.t === 'init') { await init(o); postMessage({ t: 'ready', ep }); }
      else if (o.t === 'say') { const t0 = performance.now(), w = o.id < stop ? null : await say(o); postMessage({ t: 'wav', id: o.id, w, ms: performance.now() - t0 }, w ? [w.buffer] : []); }
    } catch (x) { postMessage({ t: 'err', id: o.id, of: o.t, m: String(x && x.message || x).slice(0, 200) }); }
  }); };
