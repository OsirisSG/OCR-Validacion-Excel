// P56 · Selectores de idioma con banderitas: SVG en línea (Windows no dibuja los emoji de bandera
// y el cliente no tiene red), las mismas formas en el dashboard y en el formulario de dudas.
const fs = require('fs'), path = require('path'), assert = require('assert');
const leer = (r) => fs.readFileSync(path.join(__dirname, '..', r), 'utf8');
const sencillo = leer('dashboard/frontend/sencillo.js'), app = leer('dashboard/frontend/app.js');
const css = leer('dashboard/frontend/sencillo.css'), index = leer('dashboard/frontend/index.html');
const panel = leer('panel_confirmacion.py');
const EMOJI_BANDERA = /[\u{1F1E6}-\u{1F1FF}]/u;

for (const [nombre, texto] of [['sencillo.js', sencillo], ['app.js', app], ['panel_confirmacion.py', panel]]) {
  assert(!EMOJI_BANDERA.test(texto), `${nombre}: sin emoji de bandera`);
}
// Dashboard: una sola función, usada en el modo sencillo y en los idiomas del Excel avanzado.
assert(/function banderaIdioma\(codigo\)/.test(sencillo) && /window\.banderaIdioma = banderaIdioma/.test(sencillo));
assert(sencillo.includes('${banderaIdioma(codigo)}${nombre}'));
assert(app.includes('${window.banderaIdioma?.(codigo)} ${nombre}'));
assert(/\.bandera \{ width: 18px; height: 12px;/.test(css));
assert(/sencillo\.js\?v=16\.\d+\.\d+-p56/.test(index) && /sencillo\.css\?v=16\.\d+\.\d+-p56/.test(index), 'caché renovada');
// Formulario de dudas: tres botones, cada uno con su bandera y su código visible.
const botones = [...panel.matchAll(/<button type="button" data-lang="(es|en|de)">(<svg class="bandera"[^]*?<\/svg>)(ES|EN|DE)<\/button>/g)];
assert.deepStrictEqual(botones.map(b => b[1] + b[3]), ['esES', 'enEN', 'deDE']);
assert(botones.every(b => b[2].includes('aria-hidden="true"')), 'la bandera es decorativa: el lector de pantalla lee el código');
// Mismas formas en los dos sitios (colores de cada bandera).
for (const color of ['#AA151B', '#F1BF00', '#012169', '#C8102E', '#FFCE00']) {
  assert(sencillo.includes(color) && panel.includes(color), color);
}
console.log('P56: banderitas de idioma OK');
