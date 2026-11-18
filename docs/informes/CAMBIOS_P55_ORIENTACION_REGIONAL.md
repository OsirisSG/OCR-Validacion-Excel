# P55 · Orientación regional, recorte exacto y tiempos por etapa

Base: rama `interfaz-sencilla`, commit `f132ced` (P54). Sin cambios de formato
de persistencia ni de rutas de datos. Único dato nuevo: la clave aditiva
`tiempos_etapas_seg` en la salida de validación y en `resumen.fases` del pipeline.

## Problemas corregidos

| Caso | Causa (evidencia) | Corrección |
|---|---|---|
| IMG_5330: 270° «3 / 2» (88.3 %) gana a 0° «Vu 316/S» (15.9 %) | `_clasificar_informacion_region`: cualquier «d/d» era **fecha** (91.9 puntos) y «Vu 316/S» era **ruido** por la «u» minúscula | Una fecha exige año o mes escrito; la coherencia de mayúsculas se evalúa por palabra (sólo es ruido una palabra que mezcla dígitos con mayúsculas y minúsculas, p. ej. «1CF5Dr»); el caso mixto leve resta 8 puntos |
| IMG_5329: renglón «48», texto «48» o «3» | Lecturas de 1-2 caracteres ganaban por ser «valor/medición» | `_clave_perfil_region`: una lectura de 1-2 caracteres no gana la orientación por su tipo (el tipo «numero» se conserva) |
| Recorte «exacto» con texto vecino o tela (IMG_5331) | El editor releía y mostraba el **bbox recto** del renglón, no su contorno `poligono_lectura` | El bloque exacto envía el contorno (reordenado al marco de la imagen) a la relectura y lo dibuja en la vista con zoom |
| Zoom mostrando otra zona | Sin `ruta_api_orientada` se usaba la foto sin girar sobre el marco OCR girado | Si hubo giro manual y falta la vista girada, se avisa en vez de enseñar otra zona |
| Selector y «Texto correcto» desalineados tras «Esto no es texto» o editar zonas | `setUnidadId("")` sin reiniciar el texto; `onZonaActualizada` sólo recargaba | `resincronizarSeleccion`: selector, texto y referencia persistida se actualizan juntos; si el renglón sigue existiendo se conserva el borrador |
| Orientación regional guardada que sólo produce ruido queda forzada sin aviso | No había forma de detectarla ni olvidarla desde la interfaz | `orientacion_forzada_sospechosa` marca el renglón como dudoso; botón «Olvidar orientación guardada y reprocesar» (usa el endpoint existente con `grados: null`) |

Comprobado y descartado: las cajas SÍ se transforman correctamente al girar
90/180/270° (`_leer_recorte_orientado`), prueba
`test_cajas_vuelven_al_marco_original_en_cada_giro`. El mensaje «Corrección
textual bloqueada temporalmente» ya no existe en P54; si aparece, el navegador
usa un `app.js` antiguo en caché: recargar con Ctrl+F5.

## Lentitud («tarda el doble»): segunda pasada del tablero selectiva

Causa principal: cuando `dashboard_date` no cierra en la primera pasada, la
segunda pasada (`buscar_mas.fechas_de_una_imagen`, 0,4-4 s por foto) leía
**todas** las fotos sin lectura del caso: hasta 400 y hasta
`presupuesto_segunda_s` por caso. Sólo las ordenaba; no excluía ninguna.

P55 (`tablero_integracion.ordenar_segunda_selectiva`) ya no descarta fotos:

1. **Primero lo probable:** fotos cuyo OCR genérico vio fecha o «N/P», con pista
   del tablero, o **parecidas** (≥ 0.80, firma visual de miniatura ≈10 ms, en
   caché) a fotos donde ya apareció la etiqueta — en esta carpeta **o en carpetas
   anteriores de la corrida** (hasta 40 firmas de referencia del lote).
2. **Escalada acotada:** si la fecha sigue sin cerrar, continúa con el resto de
   fotos, de la más parecida a la menos, durante `segunda_escalada_s` (60 s) por
   carpeta. Sin presión de tiempo llega a todas.
3. **Continuidad entre corridas:** lo que no alcance queda
   `pendiente_siguiente_corrida` (el campo queda «búsqueda incompleta», nunca
   «sin dato»). La corrida siguiente vuelve a recorrer la lista: lo ya leído sale
   de la caché sin costo y el tiempo se gasta en fotos nuevas, así que cada
   corrida avanza y ninguna repite trabajo.

Se mantienen la parada al llegar a dos lecturas iguales y los límites
`maximo_fotos_segunda`/`presupuesto_segunda_s`. Para volver al modo anterior:
`config.yaml → empresarial → tablero_p42 → segunda_pasada_modo: exhaustiva`
(ajustables: `segunda_escalada_s`, `segunda_similitud_minima`,
`segunda_sin_indicios_max`).

### Tiempo restante honesto

La pantalla calculaba lo que falta con UNA mediana de las últimas 12
duraciones mezclando fotos de caché (ms), fotos nuevas (s) y vídeos (decenas de
s): al salir de carpetas ya leídas la cifra saltaba. `validacion.EstimadorRestante`
usa medianas separadas (fotos nuevas, vídeos) y suma el tiempo por carpeta de
tablero/módulo/overlay; mientras no hay muestras de un tipo conserva la
estimación anterior.

### Otras etapas añadidas en P43-P52

P43-P52 añadieron a cada corrida pasadas de OCR que antes no existían
(`config.yaml → empresarial`): `tablero_p42` (con `segunda_pasada` de hasta
400 fotos y 300 s por caso), `etiqueta_modulo` (hasta 6+6 fotos),
`overlay_video` (4 vídeos × 3 muestras) y, desde P47,
`aprendizaje.imagenes_sin_datos: solo_con_motivo` vuelve a leer las fotos
marcadas «sin datos» sin motivo. Salvo la segunda pasada (arriba), P55 no cambia esos valores (decisiones de
P43-P52); sólo **mide** cada etapa: `resumen.fases.tiempos_etapas_seg` indica
los segundos de `ocr_generico`, `deteccion_generica`, `tablero_p42`,
`etiqueta_modulo`, `overlay_video` y cuántas imágenes vinieron de caché.

## Excel parcial con las decisiones de lote

Hasta P54 `decisiones_lote.aplicar` sólo corría al terminar la corrida completa.
Al detener la corrida, el Excel parcial salía sin la serie del módulo por
dígito de control, el proveedor por N/P, el motivo del pie del vídeo ni el
tablero en lote, aunque las lecturas estaban en la Trazabilidad. Ejemplo real
(232550): «671 ZRZ0539991D» ×2 y «671 ZRZ05399910» ×1; sólo la primera cumple
el control Code 39 y la columna I salió vacía. Ahora
`decisiones_lote.aplicar_en_copia` aplica las mismas reglas sobre una COPIA al
generar el Excel parcial (no escribe `validacion.json`; respeta valores
humanos y publicados; cada valor lleva su regla). Prueba:
`pruebas/test_p55_decisiones_lote_parcial.py`.

## Reglas nuevas sin OCR adicional (≈0.07 s para 200 casos)

Del Excel parcial real (carpetas 232550-232566):

- **`fecha_modulo_formato_etiqueta` (J).** El mismo «10.04.25» se aceptaba como
  fecha del módulo en unas fotos y quedaba «fecha ambigua» en otras. Cada foto
  distinta vota: fechas ya asignadas al módulo + ambiguas con el formato exacto
  de la etiqueta (dd.mm.yy) si `formato_fecha_modulo: DMY`. Se publica con ≥2
  fotos y mayoría estricta; nunca posterior a la prueba. 232561: «10.04.25» ×2
  → 2025-04-10. 232564: 2025-04-10 (2 fotos) gana a 2025-04-01 (1 foto).
- **`nivel_tablero_corroborado` (R).** El lector del tablero leyó «03S» una vez
  (pedía 2) y el OCR general vio «03S» en otras fotos como nivel sin
  componente. Se publica si coinciden, en otra foto, sin ninguna lectura en
  contra en el caso.

Ambas sólo llenan celdas vacías, respetan valores humanos y dejan su regla en
la Trazabilidad.

## Modo sencillo: nombre del Excel de salida

El modo sencillo enviaba siempre `nombre_excel: null` (se usaba
`fase3.archivo_salida`, `resultado_maestro.xlsx`) sin preguntarlo. Ahora tiene
el paso 5 «Nombre del Excel de salida» con los mismos textos y la misma
advertencia que «Procesar carpeta»: opcional (vacío = `resultado_maestro.xlsx`)
y casilla «Sobrescribir el Excel si ya existe» desactivada por defecto (se
conserva el anterior y se crea `<nombre>_1.xlsx`). El nombre se recuerda entre
corridas. Validación en el backend sin cambios (`validar_nombre_excel`).

## Filtro visual previo («¿coincide con lo que buscamos? sí / no / duda»)

Propuesta del usuario: comparar cada foto con ejemplos ANTES del OCR minucioso.
`utilidades/filtro_visual.py` (≈22 ms por foto de 12 MP: una decodificación a 1/8,
sin OCR) compara colores, zonas claras tipo etiqueta y densidad de bordes con
dos bibliotecas de ejemplos: **útiles** (el OCR dio algún dato del libro) y
**sin datos**. Se aprenden solas en cada corrida, se guardan en
`.cache_ocr/filtro_visual.json` (junto a la caché OCR) y se pueden sembrar con
fotos propias en `ejemplos_filtro/util` y `ejemplos_filtro/sin_datos`.

- **no coincide** (muy parecida a fotos sin datos y claramente menos a las
  útiles) → no pasa por el OCR minucioso; queda listada como
  `omitida_por_filtro_visual` con su motivo y el visor lo explica.
- **coincide / duda** → análisis completo. Con menos de 8 ejemplos de cada
  tipo todo se analiza (aprendizaje).
- **Rescate:** si a la carpeta le falta un dato que suele salir de fotos
  (`module_part_number`, `module_serial_number`, `module_date`,
  `inflator_supplier`), se analizan las omitidas, primero las más parecidas a
  fotos útiles, hasta 90 s por carpeta. Lo encontrado enseña al filtro.
- **Aviso por carpeta** `FILTRO_VISUAL`: cuántas se omitieron, cuántas se
  rescataron y qué dato no se encontró.
- No se aplica al reprocesar imágenes concretas ni al reintentar errores; un
  resultado omitido nunca se guarda en la caché OCR.

Configurable en `config.yaml → empresarial → filtro_visual`: `modo`
(`activo` · `sombra` = sólo cuenta lo que omitiría · `desactivado`),
`minimo_ejemplos`, `similitud_sin_datos` (0.90), `margen` (0.06), `rescate_s`,
`campos_rescate`.

## Panel de dudas: «Fotos donde buscar»

Una duda sin ninguna lectura con foto (p. ej. «Tablero · sticker de fecha · SIN
LECTURA VÁLIDA» propuesta sólo por «otros casos del libro») llegaba al panel sin
imagen. `dudas_y_opciones._fotos_sugeridas` elige, sin OCR nuevo, las fotos del
caso donde buscar el dato (pista del tablero, texto de la etiqueta del módulo o,
si no hay, las fotos con más texto) y el panel las muestra como foto grande y
miniaturas. Mismo esquema de seguridad: lista cerrada por token, sin rutas.

## Menos lecturas por región (poda de orientaciones)

Cada región se leía en 0/90/180/270 (+ variante de contraste + ajuste fino):
hasta ~20 lecturas del motor. En la corrida (no en el editor, que sigue pidiendo
las cuatro) `_orientaciones_por_forma` prueba sólo 0°/180° en cajas claramente
horizontales y 90°/270° en verticales; las casi cuadradas siguen con las cuatro.
Con `salida_temprana_orientacion`, un código o fecha claro a la primera no lee
la opuesta. `config.yaml → ocr`: `orientacion_por_forma`,
`relacion_forma_orientacion` (2.0), `salida_temprana_orientacion`. Cada foto
guarda `lecturas_ocr_total` para medirlo.

## RapidOCR sin internet

El lector del tablero y el de la etiqueta del módulo están escritos para
RapidOCR; sin él (no está en requirements) usan EasyOCR por el adaptador P47,
más lento. `PARCHE_P55\rapidocr_offline` trae los paquetes de PyPI para Windows
x64 y Python 3.10-3.13 (onnxruntime 1.20.1, rapidocr_onnxruntime 1.4.4 / 1.2.3,
etc.) con su SHA-256. `INSTALAR_RAPIDOCR.ps1` instala en `.venv_ocr` con
`--no-index --no-deps` (no toca OpenCV ni lo ya instalado), hace una prueba real
de lectura con el mismo camino del tablero y, si falla, desinstala lo que puso.
`REVERTIR_P55` también lo quita. La primera corrida relee el tablero (la caché
P42 incluye el motor en su firma).

## Medir la corrida

`medir_tiempos.py` resume `validacion_resultados.json`: motor/dispositivo,
fotos nuevas/caché/omitidas, OCR por foto (mediana, más lentas, regiones,
lecturas del motor) y tiempos por etapa.

## Anclas de la guía de posición de códigos

Panel de dudas: cada foto marca en **azul «ANCLA»** lo que dice dónde está el
dato y en **naranja «PROPUESTA»** el valor leído. Sin OCR nuevo:
- anclas de texto ya leídas por el OCR, por pieza (`dudas_y_opciones.ANCLAS_TEXTO`):
  módulo «ZRZ», «Autoliv», «VW AG», «Airbag Module», «2GJ 880», «P/N Cust»,
  «PROTOTYPES»; tablero «N/P», «2GJ 857», «INT 316»; vídeo/pizarra «EDAG»,
  «Testlab», «VW 316»;
- anclas visuales de `tablero_anclas` sobre la foto reducida: pestaña azul
  (fecha del tablero), estampa de color (nivel del tablero), DataMatrix (serie y
  N/P) y la estampa amarilla del nivel del módulo.

Filtro visual: una foto con ancla de color (pestaña azul, estampa magenta o
amarilla) se analiza SIEMPRE; se comprueba en la misma miniatura a 1/8.

## Comparación con el paquete P50 del usuario

- La LÓGICA del P50 ya está completa en P54 (archivos iguales o ampliados por
  P51-P54: motivo entre comillas, protocolos aislados, control Code 39 de la
  serie). No se copia nada del P50 encima.
- Lo que P50 traía y P54 no: sus RUEDAS. Además de RapidOCR, **zxing-cpp**, el
  decodificador del DataMatrix (`tablero_campos`: «sin la librería, el lector
  sigue como en P40»). Sin él la serie del tablero (columna P) sólo sale del
  texto impreso. `rapidocr_offline` ahora incluye zxing-cpp (3.1.1 para Python
  3.12/3.13, el mismo SHA-256 que el P50 y PyPI; 2.3.0 para 3.10/3.11) y
  `prueba_rapidocr.py` prueba RapidOCR y zxing-cpp por separado: si sólo uno
  falla, sólo ése se deshace.

## Corrida real del 17/11 (Analisis_Ex_v4) · medida contra el Book corregido (sólo evaluación)

Con las referencias de `mediciones_actuales` (mismas 10 carpetas): 101 coinciden,
46 huecos, **1 distinta**. Causas y correcciones:

1. **O/P/Q/R vacías en las 10 carpetas (40 celdas).** Fallo latente desde P44:
   `leer_candidata` hacía `desde_cache += 1` sin `nonlocal`; en cuanto una lectura
   del tablero salía de la caché (2.ª corrida sobre las mismas fotos) todo el paso
   fallaba con UnboundLocalError. Corregido; además, un fallo interno con caché se
   reintenta una vez sin caché (alerta `TABLERO_P42_REINTENTO_SIN_CACHE`). Pruebas
   `test_p55_tablero_cache.py`, incluido un detector estático del mismo patrón en
   todo el código.
2. **K = 01S en 232561, que es 66K (dato publicado mal).** La regla P50 «nivel de
   partida 01S» suponía «serie» al no ver estampa ni PROTOTYPE (5 de 6 bien). Ahora
   es una PROPUESTA recomendada en el panel (`propuesta_de_la_corrida`, aceptable
   en bloque); `decisiones_lote.nivel_partida_01S: publicar` restaura lo anterior.
3. **Serie del módulo sin leer (222521, 232561).** El DataMatrix de la etiqueta
   del módulo trae la serie «…ZRZ…» (el lector del tablero los descarta a
   propósito). `modulo_integracion.serie_de_datamatrix_modulo` lo decodifica
   (zxing-cpp con búsqueda profunda y CLAHE) y sólo acepta series con dígito de
   control Code 39 válido.

## Corrida v5 y revisión del panel (17/11)

Medición v5 (mismas referencias, sólo evaluación): **133 coinciden** (v4: 101),
**11 huecos** (v4: 46), **4 distintas**, todas en la serie del tablero (P): los 4
valores publicados cumplen el dígito de control Code 39 del DataMatrix; el Book
mezcla series con y sin el carácter de control (R56Z, R4I3, R6J6, R52V, R40S,
R69S con; R6E, R6R, R5D sin). Mandar a dudas cuando impreso y DataMatrix difieren
en el último carácter arreglaría 3 y rompería 4: no se aplica.

Revisión del usuario sobre el panel:
- Anclas **ocultables** (botón «Ocultar anclas», tecla A, recordado en el navegador;
  `/api/foto/...?anclas=0`).
- Anclas **débiles** («Autoliv», «PROTOTYPE»: también en la etiqueta del generador)
  no valen solas: hace falta un ancla fuerte de la pieza; sólo se dibujan las
  cercanas a la propuesta. La foto del generador ya no se sugiere para el módulo.
- La «estampa amarilla» exige forma redonda y llena: el **conector amarillo** ya no
  se marca.
- Nivel del módulo (K): las opciones iguales al «ZRZ 02S» impreso (aunque el OCR
  lo parta en dos renglones) se descartan con su motivo.
- Serie del módulo «671 ZRZ…»: tolera «67I», «G71», «2RZ», «ZR2», comillas; el
  dígito de control sigue siendo el filtro.

## Reglas del usuario del 17/11 (serie del tablero, nivel del módulo) y error de la interfaz

- **«No se pudo iniciar la interfaz: valorManual.trim is not a function».** El
  formulario «Corregir campo consolidado» recibía números (semana 23, 2.2 ms).
  `textoCampoManual` lo convierte a texto. Prueba `test_p55_campo_manual_numero.cjs`.
- **Serie del tablero (P): lleva el carácter de control.** Se publica completa
  la del DataMatrix verificado, aunque el impreso no traiga el último carácter.
  Si el texto impreso dice OTRO CUERPO (R40 frente a R4O, R413 frente a R4I3) va
  al formulario con el DataMatrix como recomendada
  (`datamatrix_e_impreso_con_otro_cuerpo`).
- **Nivel del módulo (K):** prototipo ⇔ aparece un ##K (estampa amarilla o texto
  con plumón rojo) en fotos del módulo; fotos con anclas del tablero no cuentan.
  Dos lecturas independientes → se publica; una → propuesta. Sin ##K la pieza es
  de serie y se PROPONE el ##S impreso tras «ZRZ» (02S) con 01S como alternativa:
  el Book de la muestra dice 01S en esos casos; falta que el usuario confirme
  cuál es el verdadero antes de publicarlo solo.

## Pruebas

- `pruebas/test_p55_orientacion_regional_unittest.py` (13 pruebas).
- `pruebas/test_p55_recorte_exacto.cjs`.
- `pruebas/test_p55_segunda_pasada_selectiva.py` (9 pruebas).
- `pruebas/test_p55_decisiones_lote_parcial.py` (11 pruebas).
- `pruebas/test_p55_sencillo_nombre_excel.cjs`.
- `pruebas/test_p55_filtro_visual.py` (9 pruebas).
- `pruebas/test_p55_tablero_cache.py` (3 pruebas).
- `pruebas/test_p55_campo_manual_numero.cjs`.
- `pruebas/test_p55_panel_fotos_sugeridas.py` (3 pruebas).

## Reversión

`REVERTIR_P55.bat` restaura el respaldo `respaldos_parches/P55_<fecha>`, o
`git apply -R cambios_P55.patch` en un checkout.
