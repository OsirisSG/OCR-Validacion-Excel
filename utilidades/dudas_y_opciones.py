"""Cuando el programa duda, no se calla: pide ayuda y ofrece de dónde podría salir el dato.

Cada duda es un campo de un caso que quedó vacío. La duda lleva:

* **por qué** no se llenó (`sin_lectura_valida`, `fuentes_en_conflicto`, …);
* **opciones**: cada valor que podría ir ahí, con la fuente que lo propone, cuánto lo
  respalda y **dónde mirar** para comprobarlo a mano;
* la opción explícita **«no lo tengo»**, para que no llenar sea una decisión y no un olvido.

Las opciones no son inventadas: salen de las imágenes del propio caso (votos), del nombre
de la carpeta, del diagrama, de la barra del vídeo, de la serie de casos y de lo que dicen
las otras filas del libro.
"""
from __future__ import annotations

import re

import json
from datetime import datetime
from pathlib import Path

# Campos del contrato que se pueden rellenar desde OCR.
CAMPOS_RELLENABLES = (
    "week", "test_reason", "test_number", "test_date", "test_place", "temperature_condition",
    "module_part_number", "module_version", "module_serial_number", "module_date",
    "engineering_level", "delay_ms", "inflator_type", "inflator_supplier",
    "dashboard_part_number", "dashboard_serial_number", "dashboard_date",
    "dashboard_engineering_level", "dashboard_supplier", "laser_opening",
)

# Dónde suele estar cada dato, para poder comprobarlo a mano. Sale de lo medido sobre el
# corpus: qué regla y qué imagen produjeron cada campo.
DONDE_BUSCAR: dict[str, list[str]] = {
    "test_number": ["barra inferior del vídeo (… 222509 RdW NT NOM …)",
                    "rótulo del diagrama", "etiqueta del módulo"],
    "module_version": ["barra inferior del vídeo (RdW = 1st, NAR = 2st)",
                       "nombre de la carpeta del caso", "título del diagrama"],
    "temperature_condition": ["nombre de la carpeta (… NT / HT / RT)",
                              "barra inferior del vídeo", "etiqueta TEMPERATURE"],
    "inflator_type": ["nombre de la carpeta (… NOM / OGL / UGL)",
                      "barra inferior del vídeo", "título del diagrama"],
    "module_part_number": ["etiqueta del módulo, bloque PART NUMBER (2GJ.880.204.J)"],
    "module_serial_number": ["etiqueta del módulo, serial impreso (671 ZRZ0539991D)"],
    "dashboard_part_number": ["etiqueta del tablero (2GJ.857.003.G)"],
    "dashboard_serial_number": ["etiqueta del tablero (052 3KVJ008R6E)"],
    "engineering_level": ["etiqueta del módulo: código de tres caracteres (01S / 66K / 69K)"],
    "dashboard_engineering_level": ["etiqueta del tablero (03S)"],
    "inflator_supplier": ["etiqueta del módulo: fabricante del inflador (Autoliv)"],
    "dashboard_supplier": ["etiqueta del tablero: fabricante (FORVIA)"],
    "test_place": ["barra del vídeo o rótulo EDAG Testlab", "cabecera del vídeo"],
    "test_date": ["etiqueta: bloque de fecha", "barra del vídeo (28 MAY 25)"],
    "module_date": ["etiqueta del módulo: fecha de fabricación"],
    "test_reason": ["barra del vídeo (BMG)", "rótulo Versuche Begrundung"],
    "laser_opening": ["etiqueta del módulo: apertura láser (3mm)"],
    "opening_time_ms": ["medición de tiempos: carril diferido"],
}

MOTIVOS = ("sin_lectura_valida", "fuentes_en_conflicto", "valor_no_coherente",
           "fuera_del_alcance_declarado")

FUENTES = ("carpeta", "barra_video", "diagrama", "serie_verificada", "serie_verificada_sin_control",
           "tablero_p42", "lectura_ocr", "serie",
           "otros_casos_del_libro", "no_lo_tengo")

# Orden de preferencia cuando dos fuentes proponen el mismo valor.
PRIORIDAD = {"serie_verificada": 0, "serie_verificada_sin_control": 1, "barra_video": 0, "carpeta": 1, "diagrama": 2, "tablero_p42": 3, "lectura_ocr": 3,
             "serie": 4, "otros_casos_del_libro": 5, "variante_sin_ultimo_caracter": 6,
             "vocabulario_libro": 7, "no_lo_tengo": 9}


def _id(caso: str, campo: str) -> str:
    return f"{caso}::{campo}"


# P48 · a qué pieza física se refiere cada campo (lo que se le muestra a la persona)
PIEZAS: dict[str, str] = {
    "dashboard_part_number": "Tablero · etiqueta / sticker", "dashboard_serial_number": "Tablero · etiqueta (serie)",
    "dashboard_date": "Tablero · sticker de fecha", "dashboard_engineering_level": "Tablero · etiqueta (nivel)",
    "dashboard_supplier": "Tablero · proveedor (no suele estar en fotos)",
    "module_part_number": "Módulo de bolsa de aire · etiqueta", "module_serial_number": "Módulo de bolsa de aire · etiqueta (serie)",
    "module_date": "Módulo de bolsa de aire · etiqueta (fecha)", "engineering_level": "Módulo de bolsa de aire · etiqueta (nivel ZRZ)",
    "inflator_supplier": "Módulo de bolsa de aire · etiqueta (proveedor)", "inflator_type": "Generador · carpeta, pie del vídeo o etiqueta",
    "module_version": "Carpeta del caso / pie del vídeo", "temperature_condition": "Carpeta del caso / pie del vídeo",
    "test_number": "Carpeta del caso / pie del vídeo", "test_date": "Pie del vídeo", "test_place": "Cabecera del vídeo",
    "test_reason": "Pie del vídeo", "week": "Número de prueba + fecha", "delay_ms": "Programa de pruebas (no está en fotos)",
    "laser_opening": "Programa de pruebas (no está en fotos)",
}


def _clave_valor(valor) -> str:
    return re.sub(r"[^0-9A-Z]", "", str(valor or "").upper())


def evidencia_de_opcion(evidencia: dict[str, list[dict]] | None, valor) -> list[dict]:
    """Fotos que respaldan un valor; para la variante sin último carácter, las de la lectura completa."""
    if not evidencia or valor in (None, ""):
        return []
    clave = _clave_valor(valor)
    exacta = evidencia.get(clave) or []
    if exacta:
        return exacta[:4]
    parecidas = [e for k, es in evidencia.items() if k.startswith(clave) and len(k) - len(clave) <= 1
                 for e in es]
    return parecidas[:4]


def _opcion(valor, fuente: str, respaldo: str, confianza: float, donde: list[str]) -> dict:
    return {"valor": valor, "fuente": fuente, "respaldo": respaldo,
            "confianza": round(float(confianza), 2), "donde_mirar": donde}


def _opciones_de_serie(campo: str, numero: str) -> list[dict]:
    try:
        from utilidades.protocolo_identidad import bloque_de_serie
    except Exception:                                     # pragma: no cover
        return []
    bloque = bloque_de_serie(numero)
    if not bloque:
        return []
    if campo == "temperature_condition":
        return [_opcion(bloque["temperatura"], "serie",
                        f"el bloque {bloque['desde']}-{bloque['hasta']} es {bloque['temperatura']}",
                        0.6, DONDE_BUSCAR.get(campo, []))]
    if campo == "inflator_type":
        return [_opcion(bloque["inflador"], "serie",
                        f"el bloque {bloque['desde']}-{bloque['hasta']} es {bloque['inflador']}",
                        0.6, DONDE_BUSCAR.get(campo, []))]
    return []


def _opciones_de_otros_casos(campo: str, caso: str, libro_filas: dict) -> list[dict]:
    """Lo que dicen las demás filas del libro. Solo si es mayoritario, y con confianza baja."""
    valores = [str(f.get(campo)).strip() for otro, f in libro_filas.items()
               if otro != caso and f.get(campo) not in (None, "")]
    if len(valores) < 3:
        return []
    cuenta: dict[str, int] = {}
    for v in valores:
        cuenta[v] = cuenta.get(v, 0) + 1
    valor, votos = max(cuenta.items(), key=lambda par: par[1])
    if votos / len(valores) < 0.6:
        return []
    return [_opcion(valor, "otros_casos_del_libro",
                    f"{votos} de {len(valores)} filas del libro dicen lo mismo", 0.35,
                    DONDE_BUSCAR.get(campo, []))]


CAMPOS_CON_SERIE = ("test_number", "temperature_condition", "inflator_type")


def _estado_serie(caso: str, campo: str, valor) -> str | None:
    """'coherente' / 'fuera_de_serie' / 'incoherente' para ese valor, o None si no aplica."""
    try:
        from utilidades.protocolo_identidad import revisar_serie
    except Exception:                                     # pragma: no cover
        return None
    if campo not in CAMPOS_CON_SERIE or valor in (None, ""):
        return None
    argumentos = {"test_number": None, "temperature_condition": None, "inflator_type": None}
    argumentos[campo] = str(valor)
    return revisar_serie(argumentos["test_number"], argumentos["temperature_condition"],
                         argumentos["inflator_type"])["estado"]


def _filtrar_por_serie(caso: str, campo: str, opciones: list[dict]) -> tuple[list[dict], list[dict]]:
    """Quita las opciones que contradicen la serie cuando otra sí la cumple.

    Medido: en el caso 232561 las imágenes proponían `142025` y `162051` como número de
    prueba (son otros números impresos en la etiqueta). La serie demuestra que el número
    es 232561. Se descartan de la vista, pero quedan en el registro.
    """
    if campo not in CAMPOS_CON_SERIE:
        return opciones, []
    fuertes = [o for o in opciones if o["fuente"] in {"carpeta", "barra_video", "diagrama"}
               and _estado_serie(caso, campo, o["valor"]) == "coherente"]
    if not fuertes:
        return opciones, []
    conservadas, descartadas = [], []
    for opcion in opciones:
        if opcion["valor"] is None or opcion in fuertes:
            conservadas.append(opcion)
            continue
        estado = _estado_serie(caso, campo, opcion["valor"])
        if estado in {"incoherente", "fuera_de_serie"}:
            descartadas.append({**opcion, "motivo_descarte":
                                "la serie de casos no la respalda y hay otra opción que sí"})
        else:
            conservadas.append(opcion)
    return conservadas, descartadas


def _marcar_control(campo: str, opciones: list[dict]) -> list[dict]:
    """P52 · series con dígito de control Code 39 (mod 43): la que lo cumple sube, la que no baja."""
    if campo not in {"module_serial_number", "dashboard_serial_number"}:
        return opciones
    try:
        from tablero_integracion import valida_code39
    except Exception:                                     # pragma: no cover
        return opciones
    salida = []
    for op in opciones:
        valor = op.get("valor")
        if valor in (None, "") or op["fuente"].startswith("serie_verificada"):
            salida.append(op)
        elif valida_code39(str(valor)):
            salida.append(dict(op, confianza=max(op["confianza"], 0.9),
                               respaldo=op["respaldo"] + " · dígito de control válido"))
        elif campo == "module_serial_number":
            salida.append(dict(op, confianza=min(op["confianza"], 0.2),
                               respaldo=op["respaldo"] + " · NO cumple el dígito de control"))
        else:
            salida.append(op)        # tablero: puede ser la forma sin dígito de control
    return salida


def _fusionar(opciones: list[dict]) -> list[dict]:
    """Un valor por opción: se juntan los respaldos y se queda la mejor confianza."""
    por_valor: dict[str, dict] = {}
    for op in opciones:
        clave = "" if op["valor"] in (None, "") else str(op["valor"]).strip().upper()
        if clave not in por_valor:
            por_valor[clave] = dict(op, fuentes=[op["fuente"]], respaldos=[op["respaldo"]])
            continue
        actual = por_valor[clave]
        actual["fuentes"].append(op["fuente"])
        actual["respaldos"].append(op["respaldo"])
        if op["confianza"] > actual["confianza"]:
            actual["confianza"] = op["confianza"]
            actual["fuente"] = op["fuente"]
        actual["donde_mirar"] = sorted(set(actual["donde_mirar"]) | set(op["donde_mirar"]))
    for op in por_valor.values():
        op["fuente"] = min(op["fuentes"], key=lambda f: PRIORIDAD.get(f, 8))
        op["respaldo"] = " · ".join(dict.fromkeys(op["respaldos"]))
    return sorted(por_valor.values(),
                  key=lambda o: (-o["confianza"], PRIORIDAD.get(o["fuente"], 8)))


def construir_dudas(libro_filas: dict[str, dict], lecturas: dict[str, dict],
                    columnas: dict[str, str] | None = None,
                    casos: list[str] | None = None,
                    campos: tuple[str, ...] | None = None) -> list[dict]:
    """Devuelve la cola de dudas, con opciones, para los campos vacíos del libro.

    `libro_filas`: {caso: {campo: valor}} — lo que ya hay escrito en el libro.
    `lecturas`:    {caso: {"ocr": {campo: {valor: nº imágenes}}, "carpeta": {...},
                            "diagrama": {...}, "barra_video": {...}}}
    `columnas`:    {campo: letra} — del informe de cabeceras (opcional, para mostrar la celda).
    """
    columnas = columnas or {}
    campos = campos or CAMPOS_RELLENABLES
    dudas: list[dict] = []
    for caso in sorted(casos or libro_filas):
        fila = libro_filas.get(caso, {})
        fuentes_caso = lecturas.get(caso, {})
        for campo in campos:
            actual = fila.get(campo)
            if actual not in (None, ""):
                continue
            if campo not in columnas and columnas:
                continue          # el libro no tiene columna para ese campo: no es una duda
            opciones: list[dict] = []
            for fuente in ("barra_video", "carpeta", "diagrama"):
                valor = (fuentes_caso.get(fuente) or {}).get(campo)
                if valor:
                    opciones.append(_opcion(valor, fuente, f"leído en {fuente.replace('_', ' ')}",
                                            0.85 if fuente == "barra_video" else 0.8,
                                            DONDE_BUSCAR.get(campo, [])))
            # P08 (regla 7): si el libro tiene la MISMA columna repetida en todos los casos
            # (IT BMG, EDAG, 2GJ.857.003.G…), esa constante es una opción legítima y se
            # confirma una sola vez para todas las filas.
            constante = (fuentes_caso.get("libro_constante") or {}).get(campo)
            if constante:
                opciones.append(_opcion(constante, "libro_constante",
                                        "el libro lo repite igual en todos los casos",
                                        0.75, DONDE_BUSCAR.get(campo, [])))
            # P52 · serie del tablero VERIFICADA con su dígito de control Code 39 (mod 43): las dos
            # formas posibles, la completa recomendada (es lo que trae la etiqueta).
            verificada = (fuentes_caso.get("verificadas") or {}).get(campo)
            if verificada:
                # P53 · la serie verificada puede venir del texto impreso (sin DataMatrix)
                origen = (f"DataMatrix con dígito de control válido ({verificada['datamatrix']})"
                          if verificada.get("datamatrix") else
                          f"serie impresa con dígito de control válido ({verificada.get('impreso', '')})")
                opciones.append(_opcion(verificada["completa"], "serie_verificada", origen,
                                        0.95 if verificada.get("datamatrix") else 0.92,
                                        DONDE_BUSCAR.get(campo, [])))
                opciones.append(_opcion(verificada["sin_control"], "serie_verificada_sin_control",
                                        "la misma serie verificada, sin el dígito de control",
                                        0.9, DONDE_BUSCAR.get(campo, [])))
            # P43 · lecturas P42 del tablero de ESTA corrida (cada valor con sus votos). Son
            # opciones, nunca la respuesta: el motivo de la duda viaja en el detalle.
            for valor, n in sorted(((fuentes_caso.get("tablero_p42") or {}).get(campo) or {}).items(),
                                   key=lambda p: -p[1])[:3]:
                if valor:
                    opciones.append(_opcion(valor, "tablero_p42",
                                            f"{n} lectura(s) P42 del tablero en este caso",
                                            min(0.7, 0.3 + 0.15 * n), DONDE_BUSCAR.get(campo, [])))
            # P45 · la variante de la serie sin el último carácter (regla del usuario: el último
            # carácter a veces se imprime mal) y el vocabulario del libro histórico, como opciones.
            for variante in ((fuentes_caso.get("variantes") or {}).get(campo) or [])[1:]:
                if variante:
                    opciones.append(_opcion(variante, "variante_sin_ultimo_caracter",
                                            "la lectura sin su último carácter (puede ser de control)",
                                            0.35, DONDE_BUSCAR.get(campo, [])))
            for valor, n in sorted(((fuentes_caso.get("vocabulario") or {}).get(campo) or {}).items(),
                                   key=lambda p: -p[1])[:4]:
                opciones.append(_opcion(valor, "vocabulario_libro",
                                        f"aparece {n} vez/veces en el libro histórico (no es lectura)",
                                        0.3, DONDE_BUSCAR.get(campo, [])))
            propuesta = (fuentes_caso.get("propuestas_lote") or {}).get(campo)
            if propuesta and propuesta.get("valor"):
                opciones.insert(0, _opcion(propuesta["valor"], "propuesta_de_la_corrida",
                                           str(propuesta.get("motivo") or "regla de la corrida")[:200],
                                           0.55, DONDE_BUSCAR.get(campo, [])))
                for k, alternativa in enumerate(propuesta.get("alternativas") or []):
                    if alternativa.get("valor") and alternativa["valor"] != propuesta["valor"]:
                        opciones.insert(1 + k, _opcion(alternativa["valor"], "alternativa_de_la_corrida",
                                                       str(alternativa.get("motivo") or "")[:200], 0.4,
                                                       DONDE_BUSCAR.get(campo, [])))
            votos = (fuentes_caso.get("ocr") or {}).get(campo) or {}
            total_imagenes = sum(votos.values()) if votos else 0
            # una sola imagen diciendo algo no es una lectura: es una coincidencia
            candidatos = [(v, n) for v, n in sorted(votos.items(), key=lambda p: -p[1]) if n >= 2]
            if not candidatos and votos:
                candidatos = [max(votos.items(), key=lambda p: p[1])]
            for valor, n in candidatos[:3]:
                opciones.append(_opcion(valor, "lectura_ocr",
                                        f"{n} de las {total_imagenes} lecturas del caso",
                                        min(0.7, 0.25 + 0.15 * n),
                                        DONDE_BUSCAR.get(campo, [])))
            opciones.extend(_opciones_de_serie(campo, caso))
            opciones.extend(_opciones_de_otros_casos(campo, caso, libro_filas))
            opciones = _marcar_control(campo, opciones)
            opciones = _fusionar(opciones)
            opciones, descartadas = _filtrar_por_serie(caso, campo, opciones)
            opciones.append(_opcion(None, "no_lo_tengo", "dejar la celda vacía a propósito",
                                    0.0, DONDE_BUSCAR.get(campo, [])))
            if len(opciones) == 1:
                motivo = "sin_lectura_valida"
                detalle = "ninguna fuente propone un valor para este campo"
            elif any(o["fuente"] == "lectura_ocr" for o in opciones) and any(
                    o["fuente"] in {"carpeta", "barra_video"} for o in opciones):
                valores_ocr = {str(o["valor"]).upper() for o in opciones if o["fuente"] == "lectura_ocr"}
                valores_carpeta = {str(o["valor"]).upper() for o in opciones
                                   if o["fuente"] in {"carpeta", "barra_video"}}
                if valores_ocr - valores_carpeta:
                    motivo = "fuentes_en_conflicto"
                    detalle = ("la carpeta/vídeo y las imágenes no dicen lo mismo; "
                               "elige tú cuál manda")
                else:
                    motivo, detalle = "sin_lectura_valida", "sin una lectura que se pueda dar por buena"
            else:
                motivo, detalle = "sin_lectura_valida", ("hay propuestas, pero ninguna es una "
                                                         "lectura directa del campo")
            # P55 · el «ZRZ 02S» impreso no es el nivel K aunque el OCR lo lea en otro renglón
            if campo == "engineering_level" and fuentes_caso.get("nivel_zrz") and not propuesta:
                impresos = {str(v).upper() for v in fuentes_caso["nivel_zrz"]}
                fuera = [o for o in opciones if o["valor"] not in (None, "") and o["fuente"] == "lectura_ocr"
                         and str(o["valor"]).upper() in impresos]
                opciones = [o for o in opciones if o not in fuera]
                descartadas = descartadas + [{**o, "motivo_descarte": "es el «ZRZ " + str(o["valor"]) +
                                              "» impreso en la etiqueta (igual en todas), no la estampa del nivel"}
                                             for o in fuera]
            # P50 · nomenclatura del usuario: prototipo → ##K, serie → ##S (nivel del módulo)
            tipo = fuentes_caso.get("tipo_pieza")
            if campo == "engineering_level" and tipo in {"prototipo", "serie"}:
                letra = "K" if tipo == "prototipo" else "S"
                fuera = [o for o in opciones if o["valor"] not in (None, "") and not str(o["valor"]).upper().endswith(letra)]
                opciones = [o for o in opciones if o not in fuera]
                descartadas = descartadas + [{**o, "motivo_descarte": f"la etiqueta es de {tipo}: el nivel termina en {letra}"}
                                             for o in fuera]
                detalle = f"{detalle} · etiqueta de {tipo}: nivel ##{letra}"
            evidencia_campo = (fuentes_caso.get("evidencia") or {}).get(campo) or {}
            for opcion in opciones:
                opcion["evidencia"] = evidencia_de_opcion(evidencia_campo, opcion["valor"])
            # P55 · si ninguna opción trae foto propia, se ofrecen las fotos donde buscar
            sin_foto = not any(e.get("ruta") for o in opciones for e in o.get("evidencia") or [])
            sugeridas = list((fuentes_caso.get("fotos_sugeridas") or {}).get(campo) or []) if sin_foto else []
            dudas.append({
                "id": _id(caso, campo), "caso": caso, "campo": campo, "pieza": PIEZAS.get(campo, ""),
                "columna": columnas.get(campo), "motivo": motivo, "detalle": detalle,
                "donde_mirar": DONDE_BUSCAR.get(campo, []),
                "opciones": opciones,
                "opciones_descartadas": descartadas,
                "fotos_sugeridas": sugeridas,
                "opcion_recomendada": next((o["valor"] for o in opciones
                                            if o["valor"] is not None), None),
            })
    return dudas


def resumen_dudas(dudas: list[dict]) -> dict:
    por_motivo: dict[str, int] = {}
    con_opcion: dict[str, int] = {}
    for d in dudas:
        por_motivo[d["motivo"]] = por_motivo.get(d["motivo"], 0) + 1
        utiles = [o for o in d["opciones"] if o["valor"] is not None]
        con_opcion[str(len(utiles))] = con_opcion.get(str(len(utiles)), 0) + 1
    return {"dudas": len(dudas), "casos": len({d["caso"] for d in dudas}),
            "campos": len({d["campo"] for d in dudas}),
            "por_motivo": por_motivo, "dudas_por_numero_de_opciones": con_opcion,
            "con_al_menos_una_opcion": sum(1 for d in dudas
                                           if any(o["valor"] is not None for o in d["opciones"]))}


def _ajustar_tipo(hoja, informe, campo, fila, valor):
    """Devuelve el valor con el tipo que ya usa esa columna en el libro.

    El libro guarda `232561` como número; escribir la cadena `"232561"` rompería los
    filtros y las fórmulas que lo leen. Se respeta lo que ya hay en la columna.
    """
    if not isinstance(valor, str):
        return valor
    letra = informe.resueltos.get(campo)
    if not letra:
        return valor
    from openpyxl.utils import column_index_from_string
    columna = column_index_from_string(letra)
    vecinos = [hoja.cell(f, columna).value for f in range(8, hoja.max_row + 1)
               if hoja.cell(f, columna).value not in (None, "") and f != fila]
    if not vecinos:
        return valor
    numericos = sum(1 for v in vecinos if isinstance(v, (int, float)))
    if numericos / len(vecinos) >= 0.8 and valor.strip().lstrip("-").isdigit():
        return int(valor.strip())
    return valor


def aplicar_decisiones(ruta_libro: str | Path, decisiones: list[dict],
                       ruta_salida: str | Path | None = None,
                       fila_encabezados: int = 7, hoja: str | None = None,
                       diario: str | Path | None = None) -> dict:
    """Escribe las decisiones en el libro y deja constancia de ellas.

    Cada decisión: `{"caso": "232561", "fila": 15, "campo": "inflator_type", "valor": "OGL",
                     "fuente": "serie", "opciones_descartadas": [...]}`

    Se escribe con el mismo adaptador que no toca cabeceras ni fórmulas, y se guarda un
    diario con qué se eligió, de dónde salió y qué se descartó.
    """
    from openpyxl import load_workbook
    from utilidades import cabeceras_excel as ce

    ruta = Path(ruta_libro)
    libro = load_workbook(ruta)
    ws = libro[hoja] if hoja else libro[load_workbook(ruta, read_only=True).sheetnames[0]]
    informe = ce.resolver_cabeceras(ce.leer_cabeceras(ws, fila_encabezados), fila_encabezados)

    escritos, omitidos = [], []
    for decision in decisiones:
        valor = decision.get("valor")
        if valor in (None, ""):
            omitidos.append({**decision, "motivo": "no_lo_tengo: se deja vacío a propósito"})
            continue
        valor = _ajustar_tipo(ws, informe, decision["campo"], int(decision["fila"]), valor)
        resultado = ce.escribir_valores(ws, int(decision["fila"]), {decision["campo"]: valor},
                                        informe, fila_encabezados=fila_encabezados)
        escritos.extend(resultado["escritos"])
        omitidos.extend(resultado["omitidos"])

    salida = Path(ruta_salida) if ruta_salida else ruta
    libro.save(salida)

    registro = {"fecha": datetime.now().isoformat(timespec="seconds"),
                "libro_entrada": str(ruta), "libro_salida": str(salida),
                "decisiones": decisiones, "escritos": escritos, "omitidos": omitidos}
    if diario:
        Path(diario).parent.mkdir(parents=True, exist_ok=True)
        Path(diario).write_text(json.dumps(registro, ensure_ascii=False, indent=1, default=str),
                                encoding="utf-8")
    return registro


def lecturas_desde_base(ruta_base: str | Path, casos: list[str],
                        minimo_confianza: float = 0.0) -> dict[str, dict]:
    """Construye las lecturas de cada caso a partir de la base de aprendizaje.

    Es lo que alimenta las opciones en producción: agrupa el texto OCR guardado por
    carpeta de caso, lo pasa por el extractor y cuenta cuántas imágenes proponen cada
    valor. No inventa nada: si un campo no aparece, no aparece.
    """
    import sqlite3

    import flujo_empresarial as fe

    con = sqlite3.connect(str(ruta_base))
    lecturas: dict[str, dict] = {caso: {"ocr": {}} for caso in casos}
    for ruta, texto in con.execute(
            "select ruta_imagen, texto_ocr from observaciones where texto_ocr is not null"):
        caso = next((c for c in casos if f"{c} " in (ruta or "")), None)
        if not caso:
            continue
        for candidato in fe.extraer_candidatos_texto(str(texto), {"confianza_ocr": minimo_confianza}, {}):
            if candidato.get("valido_catalogo") is False:
                continue
            valor = str(candidato.get("valor_normalizado") or "").strip()
            if not valor:
                continue
            campo = lecturas[caso]["ocr"].setdefault(candidato["clave"], {})
            campo[valor] = campo.get(valor, 0) + 1
    return lecturas


def _linea_que_contiene(resultado_ocr: dict, texto) -> list | None:
    """Caja [x, y, w, h] de la línea OCR que contiene el texto leído (en la foto tal como la
    vio el OCR: decodificada y girada `rotacion_manual_aplicada_grados`)."""
    buscado = _clave_valor(texto)
    if len(buscado) < 3:
        return None
    for unidad in list(resultado_ocr.get("lineas_texto") or []) + list(resultado_ocr.get("tokens") or []):
        caja = unidad.get("bbox") if isinstance(unidad, dict) else None
        if (caja and len(caja) == 4 and float(caja[2]) > 0 and float(caja[3]) > 0
                and buscado in _clave_valor(unidad.get("texto"))):
            return [int(round(float(v))) for v in caja]
    return None


# P55 · ANCLAS DE TEXTO por campo (guía de posición de códigos del usuario): lo impreso junto al
# dato que dice «aquí está». Se buscan en las líneas que el OCR YA leyó (sin OCR nuevo) y el panel
# las dibuja en azul junto al recuadro naranja de la propuesta.
ANCLAS_TEXTO: dict[str, re.Pattern] = {
    "modulo": re.compile(r"ZRZ|AUTOL|VW\s*AG|AIRBAG\s*MOD|MADE\s*IN|2GJ\s*\.?\s*880|P\s*/\s*N\s*CUST|PROTOTYP", re.I),
    "tablero": re.compile(r"N\s*/\s*P|2GJ\s*\.?\s*857|INT\s*316|BARCODE|LUZ\s*MAR", re.I),
    "video": re.compile(r"EDAG|TESTLAB|REC\s*\d{3,}|SCHUTTER|VW\s*316", re.I),
}


# P55 · anclas DÉBILES: también aparecen en otras etiquetas (la del generador, dentro de la bolsa,
# dice «Autoliv … PROTOTYPE»). Solas no prueban que la foto sea la etiqueta buscada: hace falta
# al menos una FUERTE de la misma pieza en la foto.
ANCLAS_DEBILES = re.compile(r"AUTOL|PROTOTYP|BARCODE|LUZ\s*MAR", re.I)


def familia_campo(campo: str) -> str:
    if campo.startswith("dashboard_"):
        return "tablero"
    if campo.startswith("module_") or campo in {"engineering_level", "inflator_supplier", "inflator_type"}:
        return "modulo"
    if campo in {"test_reason", "test_place", "test_date", "test_number", "week", "temperature_condition"}:
        return "video"
    return ""


def anclas_de_texto(resultado_ocr: dict, campo: str, caja_valor=None, maximo: int = 3) -> list[dict]:
    """Cajas [x, y, w, h] de las líneas ancla del campo, las más cercanas al valor primero."""
    patron = ANCLAS_TEXTO.get(familia_campo(campo))
    if patron is None:
        return []
    salida = []
    for unidad in list(resultado_ocr.get("lineas_texto") or []):
        caja = unidad.get("bbox") if isinstance(unidad, dict) else None
        texto = str(unidad.get("texto") or "") if isinstance(unidad, dict) else ""
        if not (caja and len(caja) == 4 and patron.search(texto)):
            continue
        caja = [int(round(float(v))) for v in caja]
        if caja_valor and caja == list(caja_valor):
            continue
        debil = bool(ANCLAS_DEBILES.search(texto)) and not any(
            m for m in patron.finditer(texto) if not ANCLAS_DEBILES.fullmatch(m.group()))
        salida.append({"caja": caja, "texto": texto[:40], "debil": debil})
    if not any(not a["debil"] for a in salida):
        return []                         # sólo anclas débiles: no se sabe si es esta etiqueta
    if caja_valor:
        cx, cy = caja_valor[0] + caja_valor[2] / 2, caja_valor[1] + caja_valor[3] / 2
        radio = 3.5 * (caja_valor[2] ** 2 + caja_valor[3] ** 2) ** 0.5 + 150
        distancia = lambda a: ((a["caja"][0] + a["caja"][2] / 2 - cx) ** 2      # noqa: E731
                               + (a["caja"][1] + a["caja"][3] / 2 - cy) ** 2) ** 0.5
        salida = sorted((a for a in salida if distancia(a) <= radio), key=distancia)
    return [{"caja": a["caja"], "texto": a["texto"]} for a in salida[:maximo]]


def foto_es_de_la_pieza(texto: str, campo: str) -> bool:
    """La foto muestra la etiqueta de la pieza: al menos un ancla FUERTE (no sólo «Autoliv»/«PROTOTYPE»)."""
    patron = ANCLAS_TEXTO.get(familia_campo(campo))
    if patron is None:
        return True
    return any(not ANCLAS_DEBILES.fullmatch(m.group()) for m in patron.finditer(str(texto or "")))


def _evidencia_de_fila(fila: dict, maximo: int = 4) -> dict[str, dict[str, list[dict]]]:
    """P48 · {campo: {VALOR: [{foto, ruta, caja, giro, recorte, fuente, texto}]}} para el panel.

    Solo rutas que ya están en la corrida (las fotos no salen de la computadora). La caja se
    busca en las líneas del OCR de esa foto; si no se encuentra, la foto va sin recuadro.
    """
    fotos = {str(i.get("ruta_relativa")): i for i in fila.get("imagenes") or [] if i.get("ruta_relativa")}
    salida: dict[str, dict[str, list[dict]]] = {}

    def anotar(campo, valor, dato):
        lista = salida.setdefault(campo, {}).setdefault(_clave_valor(valor), [])
        if len(lista) < maximo and not any(d["foto"] == dato["foto"] and d["fuente"] == dato["fuente"]
                                           for d in lista):
            lista.append(dato)

    for candidato in fila.get("candidatos") or []:
        campo, valor = candidato.get("clave"), candidato.get("valor_normalizado")
        if campo not in CAMPOS_RELLENABLES or valor in (None, ""):
            continue
        fuente = str(candidato.get("fuente") or "")
        rel = str(candidato.get("imagen") or "")
        foto = fotos.get(rel) or {}
        resultado = foto.get("resultado_ocr") or {}
        if fuente in {"barra_video", "video"}:
            anotar(campo, valor, {"foto": rel, "ruta": "", "caja": None, "giro": 0, "recorte": "",
                                  "fuente": "pie del vídeo", "texto": str(candidato.get("valor_original") or "")[:120]})
            continue
        if fuente not in {"ocr", "qr", "manual", "etiqueta_modulo"}:
            continue
        caja_valor = (list(candidato["bbox_original"]) if candidato.get("bbox_original")
                      else _linea_que_contiene(resultado, candidato.get("valor_original"))
                      or _linea_que_contiene(resultado, valor))
        anotar(campo, valor, {
            "foto": rel, "ruta": str(candidato.get("imagen_absoluta") or foto.get("ruta") or ""),
            "campo": campo, "anclas": anclas_de_texto(resultado, campo, caja_valor),
            "caja": caja_valor,
            "giro": float(resultado.get("rotacion_manual_aplicada_grados") or 0),
            "recorte": "", "fuente": {"ocr": "lectura OCR", "qr": "código", "manual": "corrección manual",
                                      "etiqueta_modulo": "lector de la etiqueta del módulo"}[fuente],
            "texto": str(candidato.get("valor_original") or "")[:120]})
    tablero = fila.get("tablero_p42") or {}
    for campo, lecturas in (tablero.get("lecturas") or {}).items():
        for lectura in lecturas or []:
            valor, rel = lectura.get("valor"), str(lectura.get("ruta_relativa") or "")
            if campo not in CAMPOS_RELLENABLES or valor in (None, "") or lectura.get("descartada"):
                continue
            foto = fotos.get(rel) or {}
            anotar(campo, valor, {"foto": rel, "ruta": str(foto.get("ruta") or ""), "caja": None,
                                  "giro": float((foto.get("resultado_ocr") or {}).get("rotacion_manual_aplicada_grados") or 0),
                                  "campo": campo, "anclas": anclas_de_texto(foto.get("resultado_ocr") or {}, campo),
                                  "ancla_lector": str(lectura.get("ancla") or ""),
                                  "recorte": str(lectura.get("recorte") or ""),
                                  "fuente": "lector del tablero" + (" (impreso)" if lectura.get("origen") == "impreso_junto_a_datamatrix" else ""),
                                  "texto": str(lectura.get("texto") or "")[:120]})
    return salida


GANCHOS_MODULO_TEXTO = re.compile(r"2GJ\s*\.?\s*880|ZRZ|AIRBAG\s*MOD|AUTOLIV|DACHAU|\b\d{2}\.\d{2}\.\d{2}\b", re.I)
GANCHOS_TABLERO_TEXTO = re.compile(r"2GJ\s*\.?\s*857|N\s*/\s*P|052\s*3K|\b\d{1,2}[/.]\d{1,2}[/.]\d{2,4}\b", re.I)
ESTADOS_PISTA_TABLERO = {"leida_con_lectura", "leida_sin_lectura", "fuera_de_cupo", "segunda_con_fecha",
                         "segunda_sin_fecha", "pendiente_siguiente_corrida", "pendiente_limite_segunda"}


def _fotos_sugeridas(fila: dict, maximo: int = 4) -> dict[str, list[dict]]:
    """P55 · Fotos DONDE BUSCAR cada campo cuando ninguna opción trae foto propia.

    Antes, una duda «sin lectura válida» o propuesta por «otros casos del libro» llegaba al
    panel sin ninguna imagen. Aquí se eligen, sin OCR nuevo, las fotos del caso con más
    probabilidad de mostrar el dato: las que el filtro del tablero marcó con pista (campos del
    tablero), las que tienen texto de la etiqueta del módulo (campos del módulo) y, si no hay,
    las fotos con más texto leído. Sólo rutas de la corrida (lista cerrada por token).
    """
    imagenes = [i for i in fila.get("imagenes") or [] if i.get("ruta") and i.get("ruta_relativa")]
    por_rel = {str(i["ruta_relativa"]): i for i in imagenes}
    textos = {str(t.get("ruta_relativa")): str(t.get("texto_crudo") or "")
              for t in fila.get("trazabilidad") or [] if t.get("ruta_relativa")}

    def dato(rel: str, motivo: str, campo: str = "") -> dict:
        imagen = por_rel[rel]
        resultado = imagen.get("resultado_ocr") or {}
        return {"foto": rel, "ruta": str(imagen["ruta"]), "caja": None,
                "campo": campo, "anclas": anclas_de_texto(resultado, campo) if campo else [],
                "giro": float(resultado.get("rotacion_manual_aplicada_grados") or 0),
                "recorte": "", "fuente": f"dónde buscar · {motivo}", "texto": ""}

    def por_texto(patron) -> list[str]:
        con = [(len(patron.findall(textos.get(rel, ""))), len(textos.get(rel, "")), rel) for rel in por_rel]
        return [rel for n, _, rel in sorted(con, reverse=True) if n]

    con_texto = [rel for _, rel in sorted(((len(re.sub(r"\W", "", textos.get(rel, ""))), rel)
                                           for rel in por_rel), reverse=True) if _ > 0]
    cobertura = ((fila.get("tablero_p42") or {}).get("cobertura") or {}).get("por_foto") or {}
    pista_tablero = [rel for rel, d in sorted(cobertura.items())
                     if rel in por_rel and (d or {}).get("estado") in ESTADOS_PISTA_TABLERO]
    tablero = list(dict.fromkeys(por_texto(GANCHOS_TABLERO_TEXTO) + pista_tablero))
    modulo = list(dict.fromkeys(
        [str(l.get("foto") or l.get("ruta_relativa") or "") for l in
         ((fila.get("etiqueta_modulo") or {}).get("lecturas") or []) if isinstance(l, dict)]
        + por_texto(GANCHOS_MODULO_TEXTO)))
    # P55 · sólo fotos con un ancla FUERTE del módulo (la etiqueta del generador también dice
    # «Autoliv … PROTOTYPE» y no tiene el dato): las del lector dedicado ya la confirmaron
    dedicadas = {str(l.get("foto") or "") for l in ((fila.get("etiqueta_modulo") or {}).get("lecturas") or [])
                 if isinstance(l, dict) and l.get("es_modulo")}
    modulo = [rel for rel in modulo if rel in por_rel
              and (rel in dedicadas or foto_es_de_la_pieza(textos.get(rel, ""), "module_date"))]
    salida: dict[str, list[dict]] = {}
    for campo in CAMPOS_RELLENABLES:
        if campo.startswith("dashboard_"):
            lista, motivo = (tablero, "el filtro del tablero vio una etiqueta") if tablero else (con_texto, "foto con texto")
        elif campo.startswith("module_") or campo in {"engineering_level", "inflator_supplier"}:
            lista, motivo = (modulo, "texto de la etiqueta del módulo") if modulo else (con_texto, "foto con texto")
        else:
            lista, motivo = con_texto, "foto con texto"
        if lista:
            salida[campo] = [dato(rel, motivo, campo) for rel in lista[:maximo]]
    return salida


def lecturas_desde_validacion(validacion: dict, vocabulario: dict | None = None
                              ) -> tuple[dict[str, dict], list[str]]:
    """P43 · `{numero: {"tablero_p42": {campo: {valor: votos}}}}` desde la corrida normal.

    El panel de dudas identifica los casos por el número de la fila del libro. Si un mismo
    número aparece en dos casos de la corrida (p. ej. 1ST y 2ST), NO se mezclan: el número se
    devuelve en la segunda lista y sus lecturas no se ofrecen (identidad ambigua).
    """
    por_numero: dict[str, list[dict]] = {}
    for fila in validacion.get("resultados") or []:
        numero = str(fila.get("test_number") or "").strip()
        if numero:
            por_numero.setdefault(numero, []).append(fila)
    lecturas: dict[str, dict] = {}
    ambiguos: list[str] = []
    # P55 · el nivel impreso tras «ZRZ» (02S) es igual en todas las etiquetas: no es la estampa K.
    nivel_zrz = sorted({str(c.get("valor_normalizado")) for f in validacion.get("resultados") or []
                        for c in f.get("candidatos") or []
                        if c.get("clave") == "_nivel_texto_zrz" and c.get("valor_normalizado")})
    for numero, filas in sorted(por_numero.items()):
        if len({f.get("case_key") for f in filas}) > 1:
            ambiguos.append(numero)
            continue
        fila = filas[0]
        tablero = (fila.get("tablero_p42") or {}).get("campos") or {}
        ocr: dict[str, dict[str, set]] = {}
        for candidato in fila.get("candidatos") or []:
            valor = candidato.get("valor_normalizado")
            clave = candidato.get("clave")
            if (clave in CAMPOS_RELLENABLES and valor not in (None, "")
                    and candidato.get("fuente") in {"ocr", "qr", "barra_video", "video", "etiqueta_modulo"}):
                ocr.setdefault(clave, {}).setdefault(str(valor), set()).add(
                    str(candidato.get("imagen") or candidato.get("fuente")))
        lecturas[numero] = {
            "tipo_pieza": fila.get("tipo_pieza"),
            "evidencia": _evidencia_de_fila(fila),
            "fotos_sugeridas": _fotos_sugeridas(fila),
            "nivel_zrz": nivel_zrz,
            # P55 · propuestas de las reglas de la corrida que NO se publican (p. ej. nivel 01S)
            "propuestas_lote": {c: dict(d["propuesta_lote"]) for c, d in (fila.get("campos") or {}).items()
                                if isinstance(d, dict) and isinstance(d.get("propuesta_lote"), dict)},
            "tablero_p42": {campo: dict(dato.get("votos") or {}) for campo, dato in tablero.items()
                            if dato.get("votos")},
            "variantes": {campo: list(dato.get("variantes") or []) for campo, dato in tablero.items()
                          if dato.get("variantes")},
            "verificadas": {campo: dict(dato["verificada_control"]) for campo, dato in tablero.items()
                            if isinstance(dato.get("verificada_control"), dict)},
            "ocr": {campo: {v: len(imgs) for v, imgs in valores.items()}
                    for campo, valores in ocr.items()},
            "vocabulario": dict(vocabulario or {})}
    return lecturas, ambiguos
