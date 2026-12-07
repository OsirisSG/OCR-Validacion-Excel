// P56 · Revisión de inglés y alemán: el traductor no mezcla idiomas y los textos que salían en
// español (dashboard avanzado, editor de vídeo, cola del Excel) ya tienen EN y DE.
const fs = require('fs'), path = require('path'), assert = require('assert'), vm = require('vm');
const fuente = fs.readFileSync(path.join(__dirname, '..', 'dashboard/frontend/i18n.js'), 'utf8')
  .replace('const D = {', 'const D = globalThis.__D = {');

function cargar(idioma) {
  const ctx = { localStorage: { getItem: () => idioma, setItem() {} }, addEventListener() {}, document: {}, NodeFilter: {}, location: {} };
  ctx.window = ctx; ctx.globalThis = ctx;
  vm.runInNewContext(fuente, ctx);
  return { t: ctx.OCR_I18N.t, D: ctx.__D };
}
const en = cargar('en'), de = cargar('de');
const ESPANOL = /[ñ¿¡áéíóú]|\b(el|los|las|del|que|para|con|una|por|más|está|carpeta|resultados|imagen)\b/i;

// 1. Nunca una oración a medias: antes «carpeta» se cambiaba dentro de frases sin traducir.
for (const { t } of [en, de]) {
  const frase = 'La carpeta de pruebas sigue en el servidor antiguo.';   // no está en el diccionario
  assert.strictEqual(t(frase), frase, 'una frase desconocida debe quedarse entera, no mezclada');
}
// antes: «Ergebniss abgeschlossens durante el procesamiento» (sufijos españoles pegados)
assert.strictEqual(de.t('Resultados completados durante el procesamiento'),
  'Während der Verarbeitung abgeschlossene Ergebnisse');
assert.strictEqual(de.t('Resultados nuevos del lote'), 'Resultados nuevos del lote', 'sin traducción parcial dentro de palabras');

// 2. Los textos dinámicos conocidos siguen traduciéndose con su valor.
assert.strictEqual(en.t('Procesar carpeta 2'), 'Process folder 2');
assert.strictEqual(de.t('Cámara: CAM1'), 'Kamera: CAM1');
assert.strictEqual(en.t('Excel (EN)'), en.t('Excel (EN)'));          // códigos EN/DE no bloquean

// 3. Muestras de cada zona que antes salían en español o mezcladas.
const muestras = [
  'La carpeta original ya no está disponible en este equipo.',
  'El archivo Excel parece estar bloqueado por otra aplicación. Ciérralo y la cola volverá a intentarlo.',
  'MODO RECUPERACIÓN: el registro de inconsistencias no es fiable',
  '↻ Recalcular este video', '◎ Marcar zona de interés', 'Tiempo de apertura por lote',
  'Olvidar orientación guardada y reprocesar', 'No se pudo iniciar la interfaz',
  'Lectura aceptada provisionalmente; no es una corrección humana verificada ni una etiqueta de oro entrenable.',
];
for (const texto of muestras) for (const [id, { t }] of [['en', en], ['de', de]]) {
  const r = t(texto);
  assert.notStrictEqual(r, texto, `${id}: sin traducir: ${texto}`);
  assert(!ESPANOL.test(r.replace(/\bLos\b/g, '')), `${id}: queda español en «${r}»`);
}

// 4. Diccionarios parejos y alemán con un solo trato (sin «du»).
const soloEn = Object.keys(en.D.en).filter((k) => !(k in de.D.de));
const soloDe = Object.keys(de.D.de).filter((k) => !(k in en.D.en));
assert.deepStrictEqual([soloEn, soloDe], [[], []], 'cada clave debe tener inglés y alemán');
const tuteo = Object.values(de.D.de).filter((v) => /\b(du|dich|dir|dein\w*)\b|\bnutze\b|\bsuchst\b/.test(v));
assert.deepStrictEqual(tuteo, [], 'el alemán usa «Sie» o infinitivo, nunca «du»');
assert(!('Regeln' in de.D.de), 'la clave debe ser la española «Reglas»');

// 5. Los spans .mono con texto de interfaz se pueden traducir de forma explícita.
const app = fs.readFileSync(path.join(__dirname, '..', 'dashboard/frontend/app.js'), 'utf8');
assert(app.includes('<span class="mono" data-traducir>Cámara:'), 'falta data-traducir en «Cámara:»');
assert(fuente.includes('[data-traducir]'), 'traducirTexto debe respetar data-traducir');

// Contadores «3 de 10 …»: el «de» entre cifras se traduce (alemán con barra, sin problema de dativo).
const cifras = [
  ['0 de — carpetas listas', '0 of — folders ready', '0/— Ordner fertig'],
  ['12 de 40 imágenes', '12 of 40 images', '12/40 Bilder'],
  ['Página 2 de 7', 'Page 2 of 7', 'Seite 2/7'],
  ['3 de 9 orientaciones visibles', '3 of 9 orientations visible', '3/9 Ausrichtungen sichtbar'],
  ['Sin tiempo confirmado · 2 de 4 con soporte', 'No confirmed time · 2 of 4 with supporting evidence', 'Keine bestätigte Zeit · 2/4 mit Beleg'],
];
for (const [es, ingles, aleman] of cifras) {
  assert.strictEqual(en.t(es), ingles);
  assert.strictEqual(de.t(es), aleman);
}
// Un sustantivo español desconocido tras la cifra no deja «3 of 9 orientaciones» a medias.
assert.strictEqual(en.t('3 de 9 combinaciones raras'), '3 de 9 combinaciones raras');
// Texto partido en varias líneas dentro del HTML.
assert.strictEqual(de.t('Perfil de\n          rendimiento'), 'Leistungsprofil');
// Atributos del propio nodo añadido/actualizado (antes sólo se miraban los descendientes).
assert(fuente.includes('root.matches?.("[title],[placeholder],[aria-label]")'), 'el nodo raíz también traduce sus atributos');
// Los contadores ya no se parten en varios nodos de texto («0», « de », «—», …).
assert(!app.includes('<span>${estado.procesadas || 0} de ${'), 'contador de carpetas partido');
assert(!app.includes('<span>Página ${pagina + 1} de ${'), 'paginación partida');

console.log('P56: revisión de inglés y alemán OK');
