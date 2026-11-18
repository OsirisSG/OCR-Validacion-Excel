// P55 · «Bloque exacto que se guardará»: contorno real del renglón, selector y
// texto sincronizados tras recargar, y sin vista de otra zona si falta la foto girada.
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const path = require('path');
const source = fs.readFileSync(path.join(__dirname, '../dashboard/frontend/app.js'), 'utf8');

const ini = source.indexOf('function poligonoRenglonImagen(');
const fin = source.indexOf('\nfunction unidadesOcr(', ini);
assert(ini >= 0 && fin > ini, 'Falta poligonoRenglonImagen en app.js');
const ctx = vm.createContext({});
vm.runInContext(source.slice(ini, fin), ctx);
const f = ctx.poligonoRenglonImagen;

// Renglón leído a 270°: poligono_lectura empieza por la esquina de lectura, no por la de imagen.
const leido270 = {poligono_lectura: [[10, 60], [10, 20], [30, 20], [30, 60]]};
assert.deepStrictEqual(JSON.parse(JSON.stringify(f(leido270, [100, 100]))),
  [[10, 20], [30, 20], [30, 60], [10, 60]], 'Se reordena a sup-izq, sup-der, inf-der, inf-izq de la imagen');
// Renglón inclinado: el contorno es más estrecho que su bbox recto.
const inclinado = f({poligono_lectura: [[10, 30], [90, 10], [94, 26], [14, 46]]}, [200, 100]);
assert.ok(inclinado && inclinado.length === 4, 'Un renglón inclinado conserva sus cuatro esquinas');
// Puntos fuera de la imagen se ajustan al borde; datos inválidos devuelven null.
assert.deepStrictEqual(JSON.parse(JSON.stringify(f({poligono_lectura: [[-3, -2], [50, -1], [50, 20], [-3, 20]]}, [40, 30]))),
  [[0, 0], [39.5, 0], [39.5, 20], [0, 20]]);
assert.strictEqual(f({poligono_lectura: [[1, 1], [1, 1], [1, 1], [1, 1]]}, [40, 30]), null);
assert.strictEqual(f({}, [40, 30]), null);
assert.strictEqual(f({poligono_lectura: [[1, 1], [9, 1], [9, 9], [1, 9]]}, null), null);

// El bloque exacto pasa el contorno a la relectura y a la vista con zoom.
assert.match(source, /bbox=\$\{unidadSeleccionada\.bbox\} poligono=\$\{poligonoRenglonImagen\(unidadSeleccionada, ocrSeleccionado\.dimensiones\)\}/);
assert.match(source, /<\$\{VistaRecorteZona\} item=\$\{item\} bbox=\$\{bbox\} grados=\$\{giroVista\} poligono=\$\{poligonoMemo\} \/>/);
// El polígono se memoriza por contenido: un array nuevo en cada render no reinicia la relectura.
assert.match(source, /const poligonoMemo = useMemo\(\(\) => poligono \|\| null, \[firmaPoligonoEntrada\]\);/);

// Sin vista girada no se cae a la foto original si hubo giro manual.
const vista = source.slice(source.indexOf('function VistaRecorteZona('), source.indexOf('function EditorDimensionBloque('));
assert.ok(!vista.includes('item.ruta_api_orientada || item.ruta_api}'), 'No debe usar la foto sin girar a ciegas');
assert.match(vista, /const vistaNoCoincide = !item\.ruta_api_orientada && Math\.abs\(giroAplicado\) >= \.01;/);
assert.match(vista, /if \(vistaNoCoincide\) return html`<p class="mensaje-error">/);

// Descartar o editar una zona resincroniza selector, texto y referencia a la vez.
const descartar = source.slice(source.indexOf('async function descartarTexto('), source.indexOf('async function descartarTextosMultiples('));
assert.ok(!descartar.includes('setUnidadId("")'), 'Descartar ya no deja la selección vacía con el texto anterior');
assert.match(descartar, /resincronizarSeleccion\(actualizado, imagenSeleccionada\?\.id\)/);
assert.match(source, /onZonaActualizada=\$\{async \(\) => \{[\s\S]{0,300}resincronizarSeleccion\(actualizado/);
const resinc = source.slice(source.indexOf('function resincronizarSeleccion('), source.indexOf('function seleccionarUnidad('));
assert.match(resinc, /actualizarTextoCorrecto\(textoVisible\(nueva\), true\)/);

// Orientación guardada: se olvida y se reprocesa en un solo paso, en español.
assert.match(source, /Olvidar orientación guardada y reprocesar/);
const olvidar = source.slice(source.indexOf('async function olvidarOrientacionRegional('), source.indexOf('async function reprocesar('));
assert.match(olvidar, /grados: null/);
assert.match(olvidar, /await reprocesar\(false, true\)/);
console.log('OK: P55 recorte exacto, sincronización y orientación guardada.');
