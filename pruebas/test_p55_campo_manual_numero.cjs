// P55 · «No se pudo iniciar la interfaz: valorManual.trim is not a function»: un campo consolidado
// numérico (semana 23, 2.2 ms) tumbaba la vista de detalle. El formulario manual trabaja con texto.
const fs = require('fs');
const path = require('path');
const assert = require('assert');
const vm = require('vm');
const app = fs.readFileSync(path.join(__dirname, '../dashboard/frontend/app.js'), 'utf8');
const ini = app.indexOf('function textoCampoManual(');
assert(ini > 0, 'falta textoCampoManual');
const ctx = vm.createContext({});
vm.runInContext(app.slice(ini, app.indexOf('\nfunction VistaDetalle(', ini)), ctx);
assert.strictEqual(ctx.textoCampoManual(23), '23');
assert.strictEqual(ctx.textoCampoManual(2.2), '2.2');
assert.strictEqual(ctx.textoCampoManual(null), '');
assert.strictEqual(ctx.textoCampoManual('IT BMG'), 'IT BMG');
assert.ok(!/valorManual\.trim\(\)/.test(app), 'ya no se llama .trim() sobre un valor que puede ser número');
assert.match(app, /setValorManual\(textoCampoManual\(detalle\?\.campos\?\.\[primeraClave\]\?\.valor\)\)/);
console.log('OK: campo manual numérico no tumba la interfaz.');
