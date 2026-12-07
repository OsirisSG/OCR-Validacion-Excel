// P56 · Traductor del formulario de dudas: traduce frases completas y patrones con valores,
// nunca toca las lecturas OCR y no deja oraciones a medias.
const fs = require('fs'), path = require('path'), assert = require('assert'), vm = require('vm');
const py = fs.readFileSync(path.join(__dirname, '..', 'panel_confirmacion.py'), 'utf8');
const json = py.match(/<script type="application\/json" id="i18n-dudas">([\s\S]*?)<\/script>/)[1];
const ini = py.indexOf('const ESPANOL'), fin = py.indexOf('const NO_TRADUCIR');
assert(ini > 0 && fin > ini, 'no se encontró el traductor en PAGINA');

function traductor(idioma) {
  const ctx = {};
  vm.runInNewContext(`const I18N = ${json}; const IDIOMA = ${JSON.stringify(idioma)};\n${py.slice(ini, fin)}\nthis.T = T;`, ctx);
  return ctx.T;
}
const en = traductor('en'), de = traductor('de'), es = traductor('es');

// Español: intacto.
assert.strictEqual(es('Panel de dudas'), 'Panel de dudas');
// Textos fijos y piezas compuestas con « · ».
assert.strictEqual(en('Módulo de bolsa de aire · etiqueta (serie)'), 'Airbag module · label (serial)');
assert.strictEqual(de('Tablero · sticker de fecha'), 'Instrumententafel · Datumsaufkleber');
// Patrones con valores: el valor (lectura OCR, archivo) se conserva tal cual.
assert.strictEqual(en('leído: «671 ZRZ0539991D de la caja»'), 'read: «671 ZRZ0539991D de la caja»');
assert.strictEqual(de('IMG_0001.JPG · leído: «03S» · 3 fotos: pulsa una miniatura para verla aquí'),
  'IMG_0001.JPG · gelesen: «03S» · 3 Fotos: Miniatur antippen, um sie hier zu sehen');
assert.strictEqual(en('5 de 12 dudas traen propuesta'), '5 of 12 questions have a proposal');
assert.strictEqual(de('libro.xlsx · 5 de 12 dudas traen propuesta'), 'libro.xlsx · 5 von 12 Fragen haben einen Vorschlag');
assert.strictEqual(en('leído en barra video'), 'read in video bar');
assert.strictEqual(de('DataMatrix con dígito de control válido (052 3KVJ008R6E)'), 'DataMatrix mit gültigem Prüfzeichen (052 3KVJ008R6E)');
assert.strictEqual(en(' de 10 · 2 elegidas'), ' of 10 · 2 chosen');
assert.strictEqual(de('hay propuestas, pero ninguna es una lectura directa del campo · etiqueta de prototipo: nivel ##K'),
  'es gibt Vorschläge, aber keiner ist eine direkte Erkennung des Feldes · Prototyp-Etikett: Stand ##K');
// «Pieza · » delante de un valor en <b> (bloque «Aceptar de una vez»): el separador final no estorba.
assert.strictEqual(de('Cabecera del vídeo · '), 'Videokopfzeile · ');
assert.strictEqual(en('Tablero · proveedor (no suele estar en fotos) · '), 'Dashboard · supplier (usually not in photos) · ');
// Singular y plural de verdad, sin «(s)» ni «(en)».
assert.strictEqual(de('· 1 atajo para decidir varias dudas con un clic'), '· 1 Sammelaktion, um mehrere Fragen mit einem Klick zu entscheiden');
assert.strictEqual(de('· 7 atajos para decidir varias dudas con un clic'), '· 7 Sammelaktionen, um mehrere Fragen mit einem Klick zu entscheiden');
assert.strictEqual(en('3 decisiones elegidas, sin guardar.'), '3 decisions chosen, not saved yet.');
assert.strictEqual(en('Guardado: 1 celda escrita en libro.xlsx'), 'Saved: 1 cell written to libro.xlsx');
// Texto alternativo de las miniaturas: la ruta de la foto se conserva.
assert.strictEqual(en('Foto PHOTOS/NACH/A.JPG: ver'), 'Photo PHOTOS/NACH/A.JPG: view');
assert.strictEqual(de('Foto PHOTOS/NACH/A.JPG: ver'), 'Foto PHOTOS/NACH/A.JPG: ansehen');
// Sin mezclas: si un trozo no se conoce, la frase entera se queda en español.
const desconocida = 'regla nueva del lote · leído en carpeta';
assert.strictEqual(en(desconocida), desconocida);

console.log('P56: idiomas del formulario de dudas OK');
