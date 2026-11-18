"""P55 · Filtro visual previo: «¿esta foto coincide con lo que buscamos? sí / no / duda».

Fotos sintéticas: etiqueta (fondo claro con texto) y tela (color liso sin texto).
- no_coincide → no se pasa por el OCR minucioso (se lista con su motivo);
- coincide / duda → análisis completo;
- si a la carpeta le falta un dato, las omitidas se RESCATAN; si sigue faltando, se informa.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

import validacion
from estructura import guardar_estructura, mapear_estructura
from utilidades.filtro_visual import FiltroVisual


def _etiqueta(ruta: Path, texto="2GJ 880 204 J", tono=235):
    img = np.full((600, 900, 3), tono, np.uint8)
    cv2.putText(img, texto, (40, 300), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (20, 20, 20), 6)
    cv2.rectangle(img, (20, 200), (880, 380), (40, 40, 40), 3)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(ruta), img)


def _tela(ruta: Path, color=(60, 80, 60), variacion=0):   # verde grisáceo: fuera de los rangos de ancla
    img = np.zeros((600, 900, 3), np.uint8)
    img[:] = tuple(c + variacion for c in color)        # cambia el brillo, no el tono
    ruta.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(ruta), img)


def _filtro(tmp_path, **cfg):
    return FiltroVisual({"empresarial": {"filtro_visual": {"minimo_ejemplos": 2, **cfg}}}, tmp_path)


def test_decide_no_coincide_coincide_y_aprendiendo(tmp_path):
    filtro = _filtro(tmp_path)
    for i in range(2):
        _etiqueta(tmp_path / f"u{i}.jpg", texto=f"2GJ 880 20{i} J")
        _tela(tmp_path / f"t{i}.jpg", variacion=i * 3)
    filtro.aprender(tmp_path / "u0.jpg", util=True)
    filtro.aprender(tmp_path / "t0.jpg", util=False)
    assert filtro.evaluar(tmp_path / "t1.jpg")["decision"] == "aprendiendo"   # aún pocos ejemplos
    filtro.aprender(tmp_path / "u1.jpg", util=True)
    filtro.aprender(tmp_path / "t1.jpg", util=False)
    _tela(tmp_path / "nueva_tela.jpg", variacion=5)
    _etiqueta(tmp_path / "nueva_etiqueta.jpg", texto="671 ZRZ0539991D")
    assert filtro.evaluar(tmp_path / "nueva_tela.jpg")["decision"] == "no_coincide"
    assert filtro.evaluar(tmp_path / "nueva_etiqueta.jpg")["decision"] == "coincide"


def test_modo_sombra_no_omite_pero_cuenta(tmp_path):
    filtro = _filtro(tmp_path, modo="sombra")
    for i in range(2):
        _etiqueta(tmp_path / f"u{i}.jpg"); filtro.aprender(tmp_path / f"u{i}.jpg", util=True)
        _tela(tmp_path / f"t{i}.jpg", variacion=i); filtro.aprender(tmp_path / f"t{i}.jpg", util=False)
    _tela(tmp_path / "x.jpg", variacion=2)
    evaluacion = filtro.evaluar(tmp_path / "x.jpg")
    assert evaluacion["decision"] == "no_coincide"
    assert filtro.omitir(evaluacion) is False
    assert filtro.contador["sombra_omitiria"] == 1


def test_ejemplos_persisten_y_se_siembran_desde_carpeta(tmp_path):
    filtro = _filtro(tmp_path)
    _tela(tmp_path / "t.jpg"); filtro.aprender(tmp_path / "t.jpg", util=False)
    filtro.guardar()
    _etiqueta(tmp_path / "ejemplos_filtro" / "util" / "mi_etiqueta.jpg")
    nuevo = _filtro(tmp_path)
    assert len(nuevo.ejemplos["sin_datos"]) == 1
    assert len(nuevo.semillas["util"]) == 1


def _lote(tmp_path, fotos_etiqueta, fotos_tela, campos_rescate, ocr_util=True):
    raiz = tmp_path / "Proyecto_1ST"
    caso = raiz / "HT" / "232561 RDW OGL HT"
    for nombre in fotos_etiqueta:
        _etiqueta(caso / "PHOTOS" / "NACH" / nombre)
    for i, nombre in enumerate(fotos_tela):
        _tela(caso / "PHOTOS" / "VOR" / nombre, variacion=i % 4)
    archivo = guardar_estructura(mapear_estructura(raiz), tmp_path / "estructura.json")
    llamadas = []

    def ocr(ruta, config, **kwargs):
        llamadas.append(Path(ruta).name)
        etiqueta = "VOR" not in str(ruta)
        texto = "2GJ 880 204 J" if (etiqueta and ocr_util) else ""
        return {"imagen": ruta, "motor": "simulado", "tokens": [],
                "lineas_texto": [{"texto": texto, "bbox": [1, 2, 30, 8], "confianza": .95}] if texto else [],
                "texto_completo": texto, "confianza_media": .95 if texto else None,
                "dimensiones": [900, 600],
                "estado_imagen": "procesada_con_texto" if texto else "descartada_sin_texto",
                "modo_recorte": "auto", "tiempo_deteccion_seg": .01, "tiempo_ocr_seg": .02}

    config = {"fase1": {}, "ocr": {}, "normalizacion": {}, "empresarial": {
        "archivo_cache": str(tmp_path / "cache.json"),
        "archivo_avance_ids": str(tmp_path / "avance.json"),
        "base_conocimiento": str(tmp_path / "base.json"),
        "filtro_visual": {"minimo_ejemplos": 2, "campos_rescate": campos_rescate}}}
    return archivo, config, ocr, llamadas


def test_lote_omite_tela_parecida_y_lo_informa(monkeypatch, tmp_path):
    etiquetas = ["e1.jpg", "e2.jpg", "e3.jpg"]
    telas = [f"t{i:02d}.jpg" for i in range(10)]
    archivo, config, ocr, llamadas = _lote(tmp_path, etiquetas, telas, ["module_part_number"])
    monkeypatch.setattr(validacion, "extraer_texto_empresarial", ocr)
    salida = validacion.validar_lote_empresarial(archivo, config, archivo_salida=tmp_path / "r.json")
    fila = salida["resultados"][0]
    omitidas = [t for t in fila["trazabilidad"] if t["estado_imagen"] == "omitida_por_filtro_visual"]
    # aprende con las primeras fotos y, en cuanto tiene ejemplos, deja de leer la tela
    assert omitidas, "alguna tela parecida debió omitirse"
    assert len(llamadas) < len(etiquetas) + len(telas)
    assert all(Path(t["ruta_absoluta"]).name.startswith("t") for t in omitidas)
    assert fila["progreso"]["revisadas"] == len(etiquetas) + len(telas)   # todas listadas
    alerta = next(a for a in fila["alertas"] if a["codigo"] == "FILTRO_VISUAL")
    assert "no se analizaron a fondo" in alerta["mensaje"]
    # el dato se encontró: no hubo rescate
    assert "0 se rescataron" in alerta["mensaje"]
    # la decisión de omitir NO se guarda en la caché OCR
    llamadas.clear()
    validacion.validar_lote_empresarial(archivo, config, archivo_salida=tmp_path / "r2.json")
    assert set(llamadas) <= {Path(t["ruta_absoluta"]).name for t in omitidas}


def test_si_falta_un_dato_se_rescatan_las_omitidas_y_se_informa(monkeypatch, tmp_path):
    etiquetas = ["e1.jpg", "e2.jpg", "e3.jpg"]
    telas = [f"t{i:02d}.jpg" for i in range(10)]
    # «module_serial_number» no aparece en ninguna foto: hay que rescatar y luego avisar
    archivo, config, ocr, llamadas = _lote(tmp_path, etiquetas, telas, ["module_serial_number"])
    monkeypatch.setattr(validacion, "extraer_texto_empresarial", ocr)
    salida = validacion.validar_lote_empresarial(archivo, config, archivo_salida=tmp_path / "r.json")
    fila = salida["resultados"][0]
    assert sorted(llamadas) == sorted(etiquetas + telas), "las omitidas se analizaron en el rescate"
    estados = [t["estado_imagen"] for t in fila["trazabilidad"]]
    assert "omitida_por_filtro_visual" not in estados
    assert len(fila["trazabilidad"]) == len(etiquetas) + len(telas)          # sin duplicados
    alerta = next(a for a in fila["alertas"] if a["codigo"] == "FILTRO_VISUAL")
    assert "No encontrado en las fotos: module_serial_number" in alerta["mensaje"]


def test_reprocesar_imagenes_concretas_no_usa_el_filtro(monkeypatch, tmp_path):
    etiquetas = ["e1.jpg", "e2.jpg"]
    telas = [f"t{i:02d}.jpg" for i in range(6)]
    archivo, config, ocr, llamadas = _lote(tmp_path, etiquetas, telas, ["module_part_number"])
    monkeypatch.setattr(validacion, "extraer_texto_empresarial", ocr)
    validacion.validar_lote_empresarial(archivo, config, archivo_salida=tmp_path / "r.json",
                                        solo_errores=True)
    assert len(llamadas) == len(etiquetas) + len(telas)


def test_el_visor_explica_la_foto_omitida_en_tres_idiomas():
    raiz = Path(__file__).resolve().parents[1] / "dashboard" / "frontend"
    app = (raiz / "app.js").read_text(encoding="utf-8")
    i18n = (raiz / "i18n.js").read_text(encoding="utf-8")
    assert 'item.estado_imagen === "omitida_por_filtro_visual"' in app
    clave = '"Esta foto no se analizó a fondo."'
    assert clave in app.replace('t("Esta foto no se analizó a fondo.")', clave)
    assert i18n.count(clave) == 2                     # inglés y alemán


def test_medir_tiempos_resume_la_corrida(monkeypatch, tmp_path):
    import medir_tiempos
    etiquetas = ["e1.jpg", "e2.jpg", "e3.jpg"]
    telas = [f"t{i:02d}.jpg" for i in range(10)]
    archivo, config, ocr, _ = _lote(tmp_path, etiquetas, telas, ["module_part_number"])
    monkeypatch.setattr(validacion, "extraer_texto_empresarial", ocr)
    salida = validacion.validar_lote_empresarial(archivo, config, archivo_salida=tmp_path / "r.json")
    assert salida["resultados"][0]["filtro_visual"]["omitidas"] > 0
    texto = "\n".join(medir_tiempos.resumir(json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))))
    assert "Carpetas: 1" in texto and "Filtro visual:" in texto and "OCR por foto nueva" in texto
    assert medir_tiempos.main([str(tmp_path / "no_existe.json")]) == 1


def test_foto_con_ancla_de_color_nunca_se_omite(tmp_path):
    filtro = _filtro(tmp_path)
    for i in range(2):
        _etiqueta(tmp_path / f"u{i}.jpg"); filtro.aprender(tmp_path / f"u{i}.jpg", util=True)
        _tela(tmp_path / f"t{i}.jpg", variacion=i); filtro.aprender(tmp_path / f"t{i}.jpg", util=False)
    # misma tela «sin datos», pero con la pestaña azul de la fecha del tablero
    img = np.zeros((600, 900, 3), np.uint8); img[:] = (60, 80, 60)
    img[200:420, 600:680] = (255, 0, 0)                       # pestaña azul saturada
    cv2.imwrite(str(tmp_path / "con_ancla.jpg"), img)
    _tela(tmp_path / "sin_ancla.jpg", variacion=2)
    assert filtro.evaluar(tmp_path / "sin_ancla.jpg")["decision"] == "no_coincide"
    evaluacion = filtro.evaluar(tmp_path / "con_ancla.jpg")
    assert evaluacion["decision"] == "coincide" and "pestana_azul" in evaluacion["motivo"]
    # estampa amarilla del nivel del módulo
    img = np.full((600, 900, 3), 230, np.uint8)
    cv2.circle(img, (450, 300), 60, (0, 220, 255), -1)
    cv2.imwrite(str(tmp_path / "estampa.jpg"), img)
    assert "estampa_amarilla" in filtro.evaluar(tmp_path / "estampa.jpg")["motivo"]
