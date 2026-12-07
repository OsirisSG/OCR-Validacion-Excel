"""
pipeline.py — Orquestador de las Fases 0 a 3 en una sola ejecución.

Uso:
    python pipeline.py <ruta_raiz>

Ejecuta: mapeo de estructura → validación cruzada → Excel maestro, usando los
artefactos y rutas de config.yaml. Retorna/imprime un resumen por fase (doc §11).
"""

from __future__ import annotations

import argparse
import functools
import inspect
import json
import os
import time
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Callable

from configuracion import RAIZ_PROYECTO, cargar_config
from estructura import carpetas_hoja, guardar_estructura, mapear_estructura
from generar_excel import generar_excel
from inventario import cargar_inventario, crear_inventario, estructura_desde_inventario
from recursos import detectar_recursos
from validacion import validar_lote, validar_lote_empresarial
from utilidades.persistencia import escribir_json_seguro
from utilidades.persistencia_documento import persistir_documento_completo


def _bloqueo_pipeline(func):
    """Impide que dos procesos escriban simultáneamente el mismo caché/salida."""
    @functools.wraps(func)
    def protegido(*args, **kwargs):
        ruta_bloqueo = RAIZ_PROYECTO / ".cache_ocr" / "pipeline.lock"
        ruta_bloqueo.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(ruta_bloqueo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            try:
                pid = int(ruta_bloqueo.read_text(encoding="ascii").strip())
                os.kill(pid, 0)
            except (OSError, ValueError):
                ruta_bloqueo.unlink(missing_ok=True)
                descriptor = os.open(ruta_bloqueo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            else:
                raise RuntimeError(
                    "Ya existe otro pipeline activo sobre este proyecto. Espera a que termine.") from exc
        try:
            os.write(descriptor, str(os.getpid()).encode())
            os.close(descriptor)
            return func(*args, **kwargs)
        finally:
            try:
                os.close(descriptor)
            except OSError:
                pass
            ruta_bloqueo.unlink(missing_ok=True)
    return protegido


def _persistir_validacion(validacion: dict) -> bool:
    """V15.9.1 (A6): guarda la validación ya enriquecida en TODOS los perfiles.

    Antes de esta corrección sólo el perfil empresarial reescribía el JSON tras
    la exportación, de modo que la instantánea de criterios de la ejecución y
    los metadatos añadidos se perdían en el recorrido legacy. La escritura es
    atómica y segura: nunca deja un archivo parcial y, si falla, conserva la
    versión previa y anota la advertencia en memoria. Devuelve True si guardó.
    """
    destino = validacion.get("archivo_salida")
    if not destino:
        validacion.setdefault("advertencias_persistencia", []).append(
            "Sin archivo_salida definido; la instantánea de la ejecución no se guardó.")
        return False
    # R15.2 (CRÍTICO-02): el documento sólo se escribe por la autoridad
    # compartida: lock con el backend, revisión heredada del disco (nunca
    # desaparece ni retrocede) y escritura atómica verificada.
    guardado = persistir_documento_completo(
        destino, validacion,
        al_error=lambda mensaje: validacion.setdefault(
            "advertencias_persistencia", []).append(str(mensaje)))
    return bool(guardado)


@_bloqueo_pipeline
def ejecutar_pipeline(ruta_raiz: str | Path, config: dict | None = None,
                      al_progreso: Callable[[str, str, dict | None], None] | None = None,
                      nombre_excel: str | None = None,
                      sobrescribir_excel: bool = False,
                      control: Callable[[], None] | None = None,
                      tipo_st: str | None = None,
                      ruta_plantilla: str | Path | None = None,
                      plantilla_id: str | None = None,
                      casos_filtrados: set[str] | None = None,
                      imagenes_filtradas: set[str] | None = None,
                      casos_omitidos: set[str] | None = None,
                      solo_errores: bool = False,
                      modo_recorte: str | None = None,
                      roi_manual: dict[str, float] | None = None,
                      modo_ejecucion: str = "completo",
                      ruta_inventario: str | Path | None = None,
                      zoom_forzado: float | None = None,
                      idiomas_exportacion: list[str] | None = None,
                      ejecucion_id: str | None = None,
                      perfil_rendimiento: str | None = None,
                      contenido: str = "todo",
                      criterios_apertura: dict | None = None,
                      proyecto: dict | None = None,
                      tablero_p42: bool | None = None,
                      dir_artefactos: str | Path | None = None,
                      limpiar_artefactos: bool = False) -> dict:
    """Corre las Fases 0-3 y retorna un dict con artefactos y resumen por fase.

    P43: ``tablero_p42`` activa/desactiva la lectura P42 del tablero para ESTA ejecución
    (None = lo que diga config.yaml). Los artefactos de la corrida (recortes, informe de
    cobertura, dudas) van a un directorio único creado con ``tempfile.mkdtemp`` dentro de
    ``dir_artefactos`` (por defecto ``.cache_ocr/corridas``). ``limpiar_artefactos`` borra
    los recortes al terminar, pero conserva los informes JSON/TXT.
    """
    config = deepcopy(config or cargar_config())
    if tablero_p42 is not None:
        config.setdefault("empresarial", {}).setdefault("tablero_p42", {})["activar"] = bool(tablero_p42)
    # V15.9.2 (C7): el proyecto declarado por el usuario aplica SOLO a esta
    # ejecución: ``config`` es una copia local y nunca se escribe la
    # configuración global ni se cambia el proyecto elegido por otra fuente.
    if isinstance(proyecto, dict) and proyecto:
        config.setdefault("empresarial", {})["proyecto"] = dict(proyecto)
    from gestor_recursos import normalizar_perfil, obtener_gestor_recursos
    perfil_rendimiento = normalizar_perfil(
        perfil_rendimiento or config.get("fase1", {}).get("rendimiento", {}).get("perfil_sop", "alto"))
    config.setdefault("fase1", {}).setdefault("rendimiento", {})["perfil_sop"] = perfil_rendimiento
    gestor_recursos = obtener_gestor_recursos(perfil_rendimiento)
    # Las métricas son por ejecución; no mezclar throughput de un lote anterior.
    gestor_recursos.iniciar_ejecucion(perfil_rendimiento)
    ejecucion_id = str(ejecucion_id or uuid.uuid4().hex)
    recursos = detectar_recursos(config.get("fase1", {}).get("dispositivo", "auto"))
    recursos["perfil_sop"] = perfil_rendimiento
    recursos["limites_sop"] = gestor_recursos.limites
    resumen: dict = {"raiz": str(ruta_raiz), "fases": {}, "recursos": recursos,
                     "ejecucion_id": ejecucion_id}

    def progreso(fase: str, mensaje: str, detalle: dict | None = None) -> None:
        if al_progreso:
            al_progreso(fase, mensaje, detalle)

    modo_ejecucion = str(modo_ejecucion or "completo").lower()
    if modo_ejecucion not in {"completo", "inventario", "reanudar"}:
        raise ValueError("Modo inválido: usa completo, inventario o reanudar.")
    t0 = time.time()
    t_descubrimiento = time.monotonic()
    if control:
        control()
    progreso("fase_a", "Analizando la estructura de carpetas", {
        "porcentaje": 2, "recursos": recursos})
    casos_detectados = []

    def caso_detectado(caso: dict) -> None:
        casos_detectados.append(caso)
        progreso("fase_a", f"Caso detectado: {caso.get('nombre')}", {
            "porcentaje": 4, "caso_detectado": caso,
            "casos_detectados": len(casos_detectados),
        })

    inventario = None
    if modo_ejecucion == "reanudar":
        ruta_inventario = ruta_inventario or RAIZ_PROYECTO / "inventario_proyecto.json"
        inventario = cargar_inventario(ruta_inventario, ruta_raiz)
        # P04 (C7): la reanudación conserva el proyecto inicial del checkpoint.
        # Cambiarlo no se acepta en silencio: exige migración explícita.
        proyecto_checkpoint = (inventario or {}).get("proyecto") or {}
        if proyecto_checkpoint.get("project_id") and isinstance(proyecto, dict) and proyecto:
            from utilidades.identidad import resolver_identidad_proyecto
            declarada = resolver_identidad_proyecto(declarado=proyecto)
            if (declarada["project_id"] != proyecto_checkpoint["project_id"]
                    and not proyecto.get("migracion_explicita")):
                raise ValueError(
                    f"El checkpoint pertenece al proyecto "
                    f"«{proyecto_checkpoint.get('nombre_proyecto') or proyecto_checkpoint['project_id']}» "
                    f"y se intenta reanudar con "
                    f"«{declarada.get('nombre_proyecto') or declarada['project_id']}». "
                    "El cambio exige migración explícita (con historial y respaldo); "
                    "no se acepta en silencio.")
        estructura = estructura_desde_inventario(inventario)
        total_archivos_inv = (inventario.get("fotografias", 0) if contenido != "videos" else 0) + \
                             (inventario.get("videos", 0) if contenido != "fotos" else 0)
        progreso("fase_a", "Inventario existente recuperado", {
            "porcentaje": 7, "casos_detectados": inventario["casos_encontrados"],
            "imagenes_total": total_archivos_inv,
        })
    else:
        parametros_mapeo = inspect.signature(mapear_estructura).parameters
        extras_mapeo = {}
        if "tipo_st" in parametros_mapeo:
            extras_mapeo["tipo_st"] = tipo_st
        if "al_descubrir_caso" in parametros_mapeo:
            extras_mapeo["al_descubrir_caso"] = caso_detectado
        estructura = mapear_estructura(ruta_raiz, config, **extras_mapeo)
    # C7: instantánea de identidad autoritativa de ESTA ejecución.
    from datetime import datetime as _dt_identidad
    from utilidades.identidad import resolver_identidad_proyecto
    identidad = estructura.get("proyecto")
    if not isinstance(identidad, dict) or not identidad.get("project_id"):
        identidad = resolver_identidad_proyecto(
            declarado=proyecto, raiz=ruta_raiz,
            configurado=(config.get("empresarial", {}) or {}).get("proyecto_id"),
            checkpoint=(inventario or {}).get("proyecto"))
    resumen["proyecto_ejecucion"] = {
        **identidad,
        "ejecucion_id": ejecucion_id,
        "fecha": _dt_identidad.now().isoformat(timespec="seconds"),
        "responsable": identidad.get("responsable")
        or (proyecto.get("usuario") if isinstance(proyecto, dict) else None),
    }
    ruta_estructura = guardar_estructura(estructura)
    if estructura.get("casos_empresariales") and estructura.get("requiere_seleccion_tipo_st"):
        raise ValueError(
            "No fue posible determinar si el proyecto corresponde a 1ST o 2ST. "
            "Selecciona 1ST, 2ST o usa el recorrido tradicional.")
    usar_empresarial = bool(estructura.get("casos_empresariales"))
    if usar_empresarial and inventario is None:
        ruta_inv = ruta_inventario or RAIZ_PROYECTO / "inventario_proyecto.json"
        total_inv = max(len(estructura.get("casos_empresariales", [])), 1)
        vistos_inv = 0

        def caso_inventariado(caso: dict) -> None:
            nonlocal vistos_inv
            vistos_inv += 1
            progreso("fase_a", f"Inventariando {caso.get('nombre')}", {
                "porcentaje": round(4 + (vistos_inv / total_inv) * 3, 1),
                "casos_detectados": vistos_inv,
            })

        inventario = crear_inventario(
            estructura, ruta_inv,
            calcular_hash=bool(config.get("empresarial", {}).get("inventario_hash", False)),
            al_caso=caso_inventariado,
        )
    from plantilla_empresarial import detectar_plantilla_automatica
    seleccion_plantilla = detectar_plantilla_automatica(
        ruta_raiz, estructura, config, explicita=ruta_plantilla,
        plantilla_id=plantilla_id)
    ruta_plantilla = seleccion_plantilla.get("ruta")
    if usar_empresarial and ruta_plantilla:
        from plantilla_empresarial import cargar_contrato
        contrato = cargar_contrato(Path(ruta_plantilla))
        config = deepcopy(config)
        requeridos = [clave for clave, regla in contrato["esquema"].items()
                      if str(regla.get("requerido") or "").lower() in {"sí", "si"}]
        config.setdefault("empresarial", {})["campos_requeridos"] = requeridos
        config.setdefault("empresarial", {})["claves_plantilla"] = list(
            contrato["claves"])
        config.setdefault("fase3", {})["plantilla_empresarial"] = str(ruta_plantilla)
    total_hojas = (len(estructura.get("casos_empresariales", [])) if usar_empresarial
                   else len(carpetas_hoja(estructura)))
    resumen["fases"]["fase0"] = {
        "artifacto": str(ruta_estructura),
        "total_carpetas": estructura["total_carpetas"],
        "patron_dominante": estructura["patron_dominante"],
        "anomalias": len(estructura["anomalias"]),
        "hojas": total_hojas,
        "perfil": "empresarial" if usar_empresarial else "legacy",
        "tipo_st": estructura.get("tipo_st"),
        "tipos_st": estructura.get("tipos_st", []),
        "casos_validos": estructura.get("casos_validos", 0),
        "casos_incompletos": estructura.get("casos_incompletos", 0),
        "plantilla": seleccion_plantilla,
    }
    gestor_recursos.registrar_etapa("descubrimiento", time.monotonic() - t_descubrimiento)
    resumen["fases"]["fase_a"] = {
        "artifacto": inventario.get("archivo_salida") if inventario else str(ruta_estructura),
        "casos": inventario.get("casos_encontrados", total_hojas) if inventario else total_hojas,
        "fotografias": inventario.get("fotografias") if inventario else None,
        "videos": inventario.get("videos") if inventario else None,
        "contenido": contenido,
        "modo": modo_ejecucion,
    }
    if modo_ejecucion == "inventario":
        resumen["duracion_segundos"] = round(time.time() - t0, 1)
        resumen["metricas_rendimiento"] = gestor_recursos.snapshot(forzar=True)
        progreso("completado", "Inventario terminado; OCR no ejecutado", {
            "porcentaje": 100, "eta_segundos": 0, "restantes": 0,
        })
        return resumen

    progreso("fase2", "Ejecutando OCR y validación cruzada", {
        "porcentaje": 8, "procesadas": 0, "total": total_hojas,
        "restantes": total_hojas,
    })

    def resultado_listo(procesadas: int, total: int, fila: dict,
                        eta_segundos: float | None) -> None:
        progreso(
            "fase2",
            f"Carpeta {procesadas} de {total} terminada",
            {
                "procesadas": procesadas,
                "total": total,
                "restantes": max(total - procesadas, 0),
                "resultado": fila,
            },
        )

    def imagen_lista(procesadas: int, total: int, ruta_imagen: str,
                     eta_segundos: float | None) -> None:
        avance = procesadas / total if total else 1.0
        progreso(
            "fase2", f"Imagen {procesadas} de {total}: {Path(ruta_imagen).name}",
            {
                "porcentaje": round(8 + avance * 84, 1),
                "imagenes_procesadas": procesadas,
                "imagenes_total": total,
                "imagenes_restantes": max(total - procesadas, 0),
                "eta_segundos": eta_segundos,
                "imagen_actual": Path(ruta_imagen).name,
            },
        )

    argumentos_validacion = {
        "al_resultado": resultado_listo,
        "al_imagen": imagen_lista,
        "ejecucion_id_aprendizaje": ejecucion_id,
        "contenido": contenido,
    }
    if control is not None:
        argumentos_validacion["control"] = control
    if usar_empresarial:
        argumentos_validacion["al_caso"] = lambda caso: progreso(
            "fase2", f"Procesando ID {caso.get('nombre')}", {"caso_actualizado": caso})
        argumentos_validacion.update({
            "casos_filtrados": casos_filtrados,
            "casos_omitidos": casos_omitidos,
            "imagenes_filtradas": imagenes_filtradas,
            "solo_errores": solo_errores,
            "modo_recorte": modo_recorte,
            "roi_manual": roi_manual,
            "zoom_forzado": zoom_forzado,
        })
    dir_corrida = None
    if usar_empresarial and ((config.get("empresarial") or {}).get("tablero_p42") or {}).get("activar"):
        import tempfile
        base_artefactos = Path(dir_artefactos) if dir_artefactos else RAIZ_PROYECTO / ".cache_ocr" / "corridas"
        base_artefactos.mkdir(parents=True, exist_ok=True)
        dir_corrida = Path(tempfile.mkdtemp(prefix=f"corrida_{ejecucion_id[:12]}_", dir=str(base_artefactos)))
        argumentos_validacion["dir_corrida"] = dir_corrida
        resumen["dir_corrida"] = str(dir_corrida)
    t_validacion = time.monotonic()
    if usar_empresarial:
        firma_validador = inspect.signature(validar_lote_empresarial).parameters
        args_emp = {k: v for k, v in argumentos_validacion.items() if k in firma_validador}
        validacion = validar_lote_empresarial(
            ruta_estructura, config, **args_emp)
    else:
        # Conserva compatibilidad con integraciones/pruebas que sustituyen el
        # validador legacy con la firma anterior.
        firma_validador = inspect.signature(validar_lote).parameters
        if casos_omitidos and "casos_omitidos" in firma_validador:
            argumentos_validacion["casos_omitidos"] = casos_omitidos
        args_legacy = {k: v for k, v in argumentos_validacion.items() if k in firma_validador}
        validacion = validar_lote(ruta_estructura, config, **args_legacy)
    conteo: dict[str, int] = {}
    for fila in validacion["resultados"]:
        conteo[fila["comparacion"]["resultado"]] = conteo.get(fila["comparacion"]["resultado"], 0) + 1
    gestor_recursos.registrar_etapa("ocr_validacion", time.monotonic() - t_validacion)
    resumen["fases"]["fase2"] = {
        "artifacto": validacion["archivo_salida"],
        "carpetas_procesadas": validacion["carpetas_procesadas"],
        "resultados": conteo,
        "aprendizaje": validacion.get("aprendizaje"),
    }
    if validacion.get("informe_tablero_p42"):
        resumen["fases"]["tablero_p42"] = dict(validacion["informe_tablero_p42"])
    if validacion.get("tiempos_etapas_seg"):
        resumen["fases"]["tiempos_etapas_seg"] = dict(validacion["tiempos_etapas_seg"])

    # C7: la identidad autoritativa se persiste con los resultados y viaja a
    # los generadores Excel (ES/EN/DE) para identificación coherente (P07).
    validacion["proyecto_ejecucion"] = dict(resumen["proyecto_ejecucion"])
    progreso("fase3", "Generando el Excel maestro", {"porcentaje": 95, "eta_segundos": None})
    t_excel = time.monotonic()
    if control:
        control()
    nombre = str(nombre_excel or config.get("fase3", {}).get(
        "archivo_salida", "resultado_maestro.xlsx")).strip()
    if Path(nombre).name != nombre or nombre in {".", ".."}:
        raise ValueError("El nombre del Excel no debe contener carpetas.")
    if not nombre.lower().endswith(".xlsx"):
        nombre = (Path(nombre).with_suffix(".xlsx").name if Path(nombre).suffix
                  else nombre + ".xlsx")

    permitidos = {"es": "ES", "en": "EN", "de": "DE"}
    idiomas = []
    for idioma in (idiomas_exportacion or config.get("fase3", {}).get(
            "idiomas_exportacion_default", ["es"])):
        codigo = str(idioma).lower().strip()
        if codigo not in permitidos:
            raise ValueError(f"Idioma de exportación no válido: {idioma}")
        if codigo not in idiomas:
            idiomas.append(codigo)
    if not idiomas:
        idiomas = ["es"]

    # Elegimos una base libre una sola vez para que ES/EN/DE pertenezcan a la
    # misma instantánea y compartan el mismo sufijo de versión.
    base_solicitada = RAIZ_PROYECTO / nombre
    def destinos_para(base: Path) -> dict[str, Path]:
        if len(idiomas) == 1 and idiomas[0] == "es":
            return {"es": base}
        return {idioma: base.with_name(
            f"{base.stem}_{permitidos[idioma]}{base.suffix}") for idioma in idiomas}

    ruta_base = base_solicitada
    destinos = destinos_para(ruta_base)
    if not sobrescribir_excel and any(r.exists() for r in destinos.values()):
        indice = 1
        while True:
            candidata = base_solicitada.with_name(
                f"{base_solicitada.stem}_{indice}{base_solicitada.suffix}")
            candidatos = destinos_para(candidata)
            if not any(r.exists() for r in candidatos.values()):
                ruta_base, destinos = candidata, candidatos
                break
            indice += 1

    firma_excel = inspect.signature(generar_excel).parameters
    extras_excel = ({"datos_validacion": validacion}
                    if "datos_validacion" in firma_excel else {})
    soporta_idioma = "idioma" in firma_excel
    # V15.9: la instantánea de rangos de la ejecución viaja con los datos y
    # colorea el Excel igual que la matriz mostrada durante el procesamiento.
    if criterios_apertura:
        validacion["criterios_apertura_ejecucion"] = dict(criterios_apertura)
        if "criterios_apertura" in firma_excel:
            extras_excel["criterios_apertura"] = dict(criterios_apertura)
    archivos_excel: dict[str, str] = {}
    archivos_borrador: dict[str, str] = {}
    from utilidades.identidad_excel import es_borrador_no_publicable
    # `validacion` no se modifica entre idiomas: las tres salidas nacen de una
    # única instantánea posterior al OCR y a las correcciones vigentes.
    for idioma in idiomas:
        destino = destinos[idioma]
        extras_iter = dict(extras_excel)
        if soporta_idioma:
            extras_iter["idioma"] = idioma
        ruta_generada = (generar_excel(None, destino, config,
                                      ruta_plantilla=ruta_plantilla, **extras_iter)
                         if ruta_plantilla else generar_excel(
                             None, destino, config, **extras_iter))
        # V15.9.4 (ALTA-N6): un borrador bloqueado por identidad NO cuenta
        # como Excel oficial: se registra aparte y se anuncia por separado.
        if es_borrador_no_publicable(ruta_generada):
            archivos_borrador[idioma] = str(ruta_generada)
        else:
            archivos_excel[idioma] = str(ruta_generada)
    ruta_excel = Path(archivos_excel.get(idiomas[0])
                      or next(iter(archivos_excel.values()), None)
                      or next(iter(archivos_borrador.values())))
    # P50 · el formulario de dudas se abre solo al terminar (nunca tumba la corrida)
    try:
        from utilidades.abrir_panel import abrir_panel_dudas
        validacion["panel_dudas"] = abrir_panel_dudas(ruta_excel, validacion.get("archivo_salida"), config,
                                                       idioma=idiomas[0])
    except Exception as exc:                                     # noqa: BLE001
        validacion["panel_dudas"] = {"abierto": False, "motivo": f"{type(exc).__name__}: {exc}"[:200]}
    validacion["idiomas_exportacion"] = idiomas
    validacion["archivos_excel"] = archivos_excel
    validacion["nombre_excel_base"] = str(ruta_base)
    if archivos_borrador:
        validacion["archivos_excel_borrador"] = archivos_borrador
    validacion["excel_publicable"] = bool(archivos_excel) and not archivos_borrador
    # V15.9.5 (ALTA-N9): tres estados distintos — confirmado/publicable,
    # sin asignar/pendiente y bloqueado por contradicción. «Sin asignar»
    # publica como PENDIENTE (decisión confirmada), nunca como identidad
    # de proyecto verificada.
    pendiente_sin_asignar = bool(
        (validacion.get("proyecto_ejecucion") or {}).get("sin_asignar"))
    validacion["excel_pendiente_sin_asignar"] = (pendiente_sin_asignar
                                                 and bool(archivos_excel))
    if validacion.get("perfil") == "empresarial":
        # ``archivo_excel`` sólo apunta a una salida OFICIAL publicada.
        if idiomas[0] in archivos_excel:
            validacion["archivo_excel"] = str(Path(archivos_excel[idiomas[0]]))
        validacion["ruta_plantilla"] = str(ruta_plantilla) if ruta_plantilla else None
    # V15.9.1 (A6): la instantánea de criterios de ESTA ejecución (y el resto
    # de metadatos añadidos tras el OCR) se persiste en TODOS los perfiles.
    _persistir_validacion(validacion)
    gestor_recursos.registrar_etapa("exportacion_excel", time.monotonic() - t_excel)
    resumen["fases"]["fase3"] = {
        "artifacto": str(ruta_excel), "archivos": archivos_excel,
        "borradores": archivos_borrador,
        "publicable": bool(archivos_excel) and not archivos_borrador,
        "idiomas": idiomas, "plantilla": seleccion_plantilla}
    if dir_corrida is not None and limpiar_artefactos:
        import shutil
        shutil.rmtree(Path(dir_corrida) / "tablero_p42", ignore_errors=True)
        resumen["artefactos_limpiados"] = True
    resumen["duracion_segundos"] = round(time.time() - t0, 1)
    resumen["metricas_rendimiento"] = gestor_recursos.snapshot(forzar=True)
    # V15.9.4 (ALTA-N6): OCR terminado NO implica Excel publicado. El mensaje
    # final distingue la exportación bloqueada y entrega las rutas borrador.
    if archivos_borrador and not archivos_excel:
        mensaje_final = ("OCR terminado; exportación Excel BLOQUEADA (identidad "
                         "del proyecto no verificable): borrador no publicable")
    elif archivos_borrador:
        mensaje_final = ("Resultados actualizados; exportación Excel BLOQUEADA "
                         "en algún idioma (borrador no publicable)")
    elif pendiente_sin_asignar and archivos_excel:
        mensaje_final = ("Resultados actualizados; Excel publicado como "
                         "PENDIENTE («Sin asignar» por decisión del usuario; "
                         "identidad de proyecto NO verificada)")
    else:
        mensaje_final = "Resultados y Excel actualizados"
    progreso("completado", mensaje_final, {
        "porcentaje": 100, "eta_segundos": 0, "restantes": 0,
        "archivos_borrador": archivos_borrador or None,
        "excel_publicable": bool(archivos_excel) and not archivos_borrador,
        "excel_pendiente_sin_asignar": bool(
            validacion.get("excel_pendiente_sin_asignar")),
    })
    return resumen


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipeline completo Fases 0-3.")
    parser.add_argument("ruta_raiz", help="Carpeta raíz del lote a procesar.")
    parser.add_argument("--excel", default=None, help="Nombre del Excel de salida.")
    parser.add_argument("--sobrescribir", action="store_true",
                        help="Reemplaza el Excel si ya existe.")
    parser.add_argument("--tipo-st", choices=["1ST", "2ST", "LEGACY"], default=None,
                        help="Fuerza el tipo de proyecto o el recorrido tradicional.")
    parser.add_argument("--plantilla", default=None,
                        help="Plantilla .xlsx empresarial con las 36 claves estables.")
    parser.add_argument("--modo", choices=["completo", "inventario", "reanudar"],
                        default="completo", help="Ejecuta ambas fases, solo inventario o lo reanuda.")
    parser.add_argument("--inventario", default=None,
                        help="Ruta del inventario persistente de Fase A.")
    parser.add_argument("--zoom", type=float, default=None,
                        help="Fuerza el zoom OCR dentro de los límites configurados.")
    parser.add_argument("--idioma-exportacion", action="append", choices=["es", "en", "de"],
                        help="Idioma del Excel. Repite la opción para generar varios desde la misma instantánea.")
    parser.add_argument("--perfil-rendimiento", choices=["estable", "alto", "maximo"],
                        default=None, help="Perfil SOP. Por defecto usa ALTO desde config.yaml.")
    parser.add_argument("--tablero-p42", choices=["config", "si", "no"], default="config",
                        help="Lectura P42 del tablero en esta corrida (por defecto, lo que diga config.yaml).")
    parser.add_argument("--dir-artefactos", default=None,
                        help="Carpeta donde crear el directorio ÚNICO de artefactos de la corrida.")
    parser.add_argument("--limpiar-artefactos", action="store_true",
                        help="Borra los recortes del tablero al terminar (conserva informes).")
    args = parser.parse_args()
    resumen = ejecutar_pipeline(
        args.ruta_raiz.strip().strip('"\''), nombre_excel=args.excel,
        sobrescribir_excel=args.sobrescribir, tipo_st=args.tipo_st,
        ruta_plantilla=args.plantilla, modo_ejecucion=args.modo,
        ruta_inventario=args.inventario, zoom_forzado=args.zoom,
        idiomas_exportacion=args.idioma_exportacion,
        perfil_rendimiento=args.perfil_rendimiento,
        tablero_p42={"config": None, "si": True, "no": False}[args.tablero_p42],
        dir_artefactos=args.dir_artefactos, limpiar_artefactos=args.limpiar_artefactos)
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
