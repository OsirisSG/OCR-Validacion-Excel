// P55 · el modo sencillo pide el nombre del Excel de salida, con la misma advertencia que «Procesar carpeta».
const fs = require('fs');
const path = require('path');
const assert = require('assert');
const leer = (f) => fs.readFileSync(path.join(__dirname, '../dashboard/frontend', f), 'utf8');
const sencillo = leer('sencillo.js'), app = leer('app.js'), i18n = leer('i18n.js');

// Campo, ayuda y casilla con los MISMOS textos que el modo avanzado (y sus traducciones).
for (const texto of ['Nombre del Excel de salida', 'Opcional. Si lo omites se usará',
  'Sobrescribir el Excel si ya existe', 'Si está desactivado, se conserva el anterior y se crea, por ejemplo,']) {
  assert.ok(app.includes(texto), `el modo avanzado ya usa «${texto}»`);
  assert.ok(sencillo.includes(`t("${texto}")`), `el modo sencillo muestra «${texto}» traducible`);
  assert.ok(i18n.includes(`"${texto}"`), `«${texto}» tiene traducción`);
}
assert.match(sencillo, /id="sen-nombre-excel"[\s\S]{0,200}placeholder="resultado_maestro\.xlsx"/);

// Se envía al backend (vacío = nombre por defecto) y se recuerda.
assert.match(sencillo, /nombre_excel: nombreExcel\.trim\(\) \|\| null, sobrescribir_excel: sobrescribirExcel,/);
assert.ok(!sencillo.includes('nombre_excel: null, sobrescribir_excel: false'), 'ya no se fuerza el nombre por defecto');
assert.match(sencillo, /nombre_excel: nombreExcel\.trim\(\), idiomas_exportacion/);
assert.match(sencillo, /guardarBorrador\(\{ ruta, laboratorio, conVideo, etapa, nombreExcel, sobrescribirExcel \}\)/);
// Por defecto NO sobrescribe (igual que el modo avanzado).
assert.match(sencillo, /useState\(\(\) => borrador\.sobrescribirExcel === true\)/);
console.log('OK: modo sencillo pide nombre del Excel con la misma advertencia.');
