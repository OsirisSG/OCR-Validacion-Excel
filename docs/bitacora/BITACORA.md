# Bitácora de trabajo

Registro corto de cada tarea hecha en el repo: qué se pidió, qué se cambió, cómo se comprobó y si salió bien. Sirve para retomar sin releer todo el código ni el historial.

**Cómo se usa**
- Antes de empezar: leer la entrada más reciente y la tabla «Pendientes».
- Al terminar cada tarea: añadir una entrada arriba de las anteriores, con el mismo formato.
- Resultado: ✅ comprobado · ⚠️ hecho pero sin comprobar en el cliente · ❌ falló o se revirtió.
- Línea base de pruebas en Mac: Python 65 fallos históricos (63 en el cliente) y **0 nuevos permitidos**; Node todo en verde.

## Pendientes

| Pendiente | Desde | Notas |
|---|---|---|
| Revisar y fusionar el PR #4 en `main`; después cerrar #2 y #3, que quedan de sobra | 07/12 | El PR junta P42 r3 → P56 |
| Saber qué es la «matriz de confusión» que ve Osiris | 17/11 | Candidatas: ventana de rangos, «Matriz de tiempo de apertura», hoja «Matriz de cumplimiento» |
| Elegir convención de la serie del tablero (`completa` / `sin_control` / `preguntar`) | 16/11 | P55 ya escribe la serie completa por defecto |
| Sustituir las constantes provisionales FORVIA y `3mm ¨C¨` | 16/11 | Deben salir de lecturas reales |
| Corrida real de P53–P55 en la PC del cliente | 16/11 | En el Mac falta EasyOCR |
| Ver en EN/DE las vistas que sólo salen con resultados (editor de vídeo, recuperación, cola del Excel) | 06/12 | Sólo pasaron por el script de auditoría |

---

## 2026-12-07 · Commit de P56 y un solo PR con todos los parches ✅

- **Pedido:** «haz el commit y súbelo y júntalo con los parches que tenemos en la otra conversación».
- **Qué se buscó:** ninguna otra sesión de la app trata del OCR y en Descargas no hay zips de parches posteriores a P55. En GitHub, las ramas de parches (`actualizacion-v16.0.52-p42-r3` del PR #2, `parche-p52` del PR #3, `interfaz-sencilla`, `limpieza`) ya estaban todas dentro de `parche-p55`; sólo quedan fuera dos ramas viejas de agosto y septiembre (`codex/mejoras-ocr-integrales`, `feature/analizador-excel`), que no se tocaron.
- **Hecho:** rama `parche-p56` (sale de `parche-p55`), commit `33123a8` con P56, subida a GitHub, y PR #4 hacia `main` con P42 r3 → P56 juntos. Los PR #2 y #3 siguen abiertos.
- **Comprobado sobre el commit:** `node --test pruebas/*.cjs` 61/61; Python 1807 pasan, 65 fallan (los mismos de la base), 0 nuevos.
- **Ojo:** el repo en GitHub es público; se revisó que el commit no llevara tokens ni datos personales.

## 2026-12-06 · Revisión de inglés y alemán (P56) ✅

- **Pedido:** «No está todo bien en inglés y alemán», revisar todo; llevar esta bitácora; buscar una skill de memoria tipo red neuronal.
- **Rama:** `parche-p55`.
- **Skills usadas:** `unslop` (redacción natural en DE/EN/ES), `impeccable harden` (textos en alemán ~30 % más largos: revisar desbordes), skill del repo `.agents/skills/v-matrix-video-zoom-ux` (regla: todo texto visible pasa por `t()` en ES/EN/DE).
- **Skills buscadas:** no hay una skill «red neuronal» como tal; lo más cercano son plugins de memoria en grafo (Cognee Memory, en modo local) y uno de traducciones (i18n Sync). Se ofrecieron para instalar; esta bitácora cubre la parte de control mientras tanto.
- **Diagnóstico (script de auditoría que pasa cada texto de la interfaz por el traductor real):**
  - Dashboard: ~250 textos sin EN/DE (editor de vídeo, modo recuperación, cola del Excel, editor de regiones) y ~40 mezclados.
  - Causa de los mezclados: `translateValue` reemplazaba trozos dentro de palabras y frases (p. ej. «La Ordner original ya no está disponible», «Ergebniss abgeschlossens durante…»).
  - Alemán con dos tratos («du» en 2 textos, «Sie»/infinitivo en el resto); clave rota `"Regeln":"Regeln"`; 6 claves sólo en un idioma.
  - Formulario de dudas: no tiene traducción ninguna (todo en español).
  - Excel: diccionarios ES/EN/DE completos; sólo la hoja opcional `utilidades/matriz_excel_dinamica_v1510.py` (no la usa la corrida) escribe en español. Se deja.
- **Hecho (dashboard) ✅:** `translateValue` sólo reemplaza frases completas y, si queda español alrededor, deja la frase entera sin mezclar; bloque `P56` en `i18n.js` con 267 textos en inglés y 270 en alemán; alemán sin «du»; `data-traducir` para dos `span.mono` con texto de interfaz.
  - Contadores «3 de 10 …»: el «de» entre cifras se traduce aparte (EN «3 of 10», DE «3/10»: con «von» haría falta el dativo «Bildern»). Cuatro contadores que React partía en varios nodos de texto ahora son una sola cadena (`app.js`: carpetas, imágenes, página, orientaciones).
  - La protección contra mezclas también reconoce terminaciones españolas (‑ciones, ‑mentos, ‑idades): antes salía «3 of 9 orientaciones visible».
  - Texto partido en varias líneas del HTML: se busca con los espacios normalizados.
  - Error encontrado al revisar: los atributos (`aria-label`, `title`, `placeholder`) sólo se traducían en los descendientes del nodo añadido, nunca en el propio nodo. Por eso «Notificaciones de actividad» salía en español en inglés y no en alemán (dependía del orden de pintado).
- **Hecho (formulario de dudas) ✅:** selector ES/EN/DE en la cabecera; diccionario de 161 textos y 35 patrones dentro de `PAGINA` (sin barras invertidas); traduce frases completas, patrones que conservan las lecturas OCR y piezas «A · B» sólo si se conocen todas; también `placeholder`, `aria-label`, `title` y `alt`. Abre en el idioma del dashboard (`&lang=` desde `sencillo.js`) y en el de la corrida (`abrir_panel_dudas(..., idioma=)` desde `pipeline.py`). Singular y plural explícitos en vez de «(s)»/«(en)».
- **Banderitas (pedido de Osiris a mitad de la tarea) ✅:** bandera junto a cada idioma en el formulario de dudas, en el paso 3 del modo sencillo y en «Idiomas del Excel» del modo avanzado, con el mismo estilo de cada selector. SVG en línea: Windows no dibuja los emoji de bandera y el cliente no tiene red. Inglés = Reino Unido. `sencillo.js/css` pasan a `?v=16.0.52-p56`.
- **Pruebas nuevas:** `test_p56_i18n_revision.cjs`, `test_p56_panel_idiomas.cjs`, `test_p56_banderas_idioma.cjs`, `test_p56_panel_idiomas.py`.
- **Comprobado:** Node 61/61; Python 1807 pasan, 65 fallan (los mismos de la base a436e89), 0 nuevos. En el navegador, con datos sintéticos: formulario de dudas en DE y EN sin restos en español (salvo el nombre del archivo y el aviso `<noscript>`), sin desbordes a 375 px; modo sencillo en DE a escritorio y 375 px; vistas carga, resumen, tabla y detalle en DE y EN sin restos.
- **No comprobado ⚠️:** corrida real en Windows; vistas que sólo aparecen con resultados (editor de vídeo, recuperación, cola del Excel), revisadas sólo con el script de auditoría; el texto alternativo «Cuadro N de vídeo» sigue en español (el dashboard no traduce `alt`).
- **Ojo:** `app.js` e `i18n.js` siguen en `?v=16.0.52`, así que tras instalar hace falta Ctrl+F5 para ver las traducciones nuevas.

## 2026-11-17 · P55 de Osiris integrado ✅

- **Qué:** `PARCHE_P55_orientacion_regional.zip` aplicado en la rama nueva `parche-p55` (sale de `limpieza`). Los 29 archivos coincidían con su base P54 del manifiesto.
- **Commits:** `358f806` (P55 tal cual), `a436e89` (versión de caché de `sencillo.js/css`).
- **Comprobado:** Node 58/58; Python 1803 pasan, 65 fallan (los mismos de siempre), 0 nuevos. Modo sencillo con el paso 5 «Nombre del Excel».
- **Ojo:** `app.js` e `i18n.js` no admiten sufijo en `?v=` (tres pruebas exigen la misma versión `16.x.y` en los archivos base), así que tras instalar hace falta Ctrl+F5.
- **No comprobado:** instalador en Windows, rapidocr/zxing-cpp, corrida real.

## 2026-11-17 · Etapa 1ST/2ST en el modo sencillo ✅

- **Qué:** el modo sencillo mandaba siempre `tipo_st: null` y la corrida se paraba si la carpeta no decía 1ST/2ST. Se añadió «Etapa: Detectar · 1ST · 2ST».
- **Commit:** `f132ced` (rama `interfaz-sencilla`, fusionado en `limpieza`).
- **Comprobado:** Node en verde; en el navegador se envía `tipo_st: "2ST"`.

## 2026-11-17 · Limpieza del repo ✅

- **Qué:** 29 scripts e instaladores sin uso quitados; documentos de la raíz movidos a `docs/historial/raiz_p42/`.
- **Commit:** `92175c5` (rama `limpieza`).
- **Comprobado:** 0 fallos nuevos tras arreglar un enlace roto.

## 2026-11-17 · P54: modo sencillo y formulario de dudas guiado ✅

- **Qué:** pantalla de inicio de 4 pasos con «Análisis avanzado»; formulario de dudas «una a una», girar fotos, «Otro texto», modo noche.
- **Commits:** rama `interfaz-sencilla` (`f5caab5` y anteriores).
- **Comprobado:** pruebas en verde; navegador en claro, oscuro, 375 px y alemán.
- **No comprobado:** «Revisar dudas» con una corrida real.

## 2026-11-16 · P52 y P53 ✅

- **Qué:** P52 aplicado; P53 con decisiones más robustas (dígito de control en la serie impresa, freno de fechas, protocolos aislados) y formulario de dudas nuevo.
- **Commits:** `f571815` (P52), `5342bd8` (P53), rama `parche-p52`, PR #3 abierto.
- **Arreglo destacado:** «No lo tengo» devolvía 422 por una clase `Decision` duplicada.
