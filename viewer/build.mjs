import { gzipSync } from 'node:zlib'
import { build } from 'esbuild'
import { readFileSync, writeFileSync, readdirSync } from 'node:fs'
const read = (f) => readFileSync(f, 'utf8')
const examples = {}
for (const [name, path] of Object.entries({
  'Market replay': 'samples/adaptive',
  'ALPHA & BETA': '../docs/evidence/phase4/valid',
  'Stealing on': 'samples/on',
  'Stealing off': 'samples/off',
  'Split tasks': 'samples/split',
  'Competing cash': 'samples/competing_cash/dag-trace',
  '500-symbol burst': 'samples/burst500/partition-trace',
  'Serial · Competing cash': 'samples/competing_cash/serial',
  'Serial · 500-symbol burst': 'samples/burst500/serial',
  'Signal mismatch': '../docs/evidence/phase4/mismatch',
  'Interrupted run': '../docs/evidence/phase4/incomplete.partial',
  'Serial · Market replay': 'samples/day-serial',
  'Serial · ALPHA & BETA': '../docs/evidence/phase4/serial',
  'Serial · Burst': 'samples/burst-serial',
})) {
  examples[name] = Object.fromEntries(readdirSync(path).map((f) => [f, read(path + '/' + f)]))
}
const data = JSON.stringify({
  examples,
  breakout: read('../docs/evidence/phase8/summary.csv'),
  scaling: read('../docs/evidence/phase7/summary.csv'),
  summary: read('../docs/evidence/phase6/summary.csv'),
  samples: {
    'two_symbols.csv': read('../fixtures/two_symbols.csv'),
    'competing_cash.csv': read('../fixtures/competing_cash.csv'),
    'burst500.csv': read('../fixtures/burst500.csv'),
    'day.csv': read('samples/day.csv'),
  },
}).replaceAll('<', '\\u003c')
const font = readFileSync(
  'node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2',
).toString('base64')
const js = await build({
  entryPoints: ['app.tsx'],
  write: false,
  platform: 'browser',
  bundle: true,
  minify: true,
  format: 'iife',
  define: { 'process.env.NODE_ENV': '"production"' },
  target: 'es2022',
  legalComments: 'inline',
})
const appearance = `<script>try{document.documentElement.dataset.theme=localStorage.getItem("pt-theme")==="1"?"dark":"light"}catch{}</script>`
const content = js.outputFiles[0].text.replaceAll('</script', '<\\/script')
writeFileSync(
  'index.html',
  '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; connect-src \'self\'; font-src data:; img-src data:"><title>ParallelTrade · Replay analysis</title>' + appearance + '<style>@font-face{font-family:Inter;src:url(data:font/woff2;base64,' +
    font +
    ') format("woff2");font-weight:100 900}' +
    read('style.css') +
    '</style></head><body><div id="root"></div><script>const PACKED=' +
    JSON.stringify(gzipSync(data, {level: 9}).toString('base64')) +
    ';' +
    content +
    '</script></body></html>',
)

const market = await build({
  entryPoints: ['market.tsx'], write: false, bundle: true, minify: true,
  platform: 'browser', format: 'iife', target: 'es2022',
  define: { 'process.env.NODE_ENV': '"production"' }
})
writeFileSync('market.html', `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'">
<title>ParallelTrade · NSE research</title>${appearance}
<style>@font-face{font-family:Inter;src:url(data:font/woff2;base64,${font}) format('woff2');font-weight:100 900}${read('market.css')}</style></head>
<body><div id="root"></div><script>${market.outputFiles[0].text.replaceAll('</script','<\\/script')}</script></body></html>`)
