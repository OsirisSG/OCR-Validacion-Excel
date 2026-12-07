"""P55 · Panel de dudas: una duda sin ninguna lectura con foto trae «Fotos donde buscar».

Reportado: «en la parte de las dudas no carga las imágenes» — p. ej. «Tablero · sticker de
fecha · SIN LECTURA VÁLIDA» con la única propuesta «otros casos del libro». Datos sintéticos
(número 993102, año 2031); el libro es una copia de la plantilla con la fila vaciada.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from utilidades.dudas_y_opciones import _fotos_sugeridas, lecturas_desde_validacion

RAIZ = Path(__file__).resolve().parent.parent
PLANTILLA = RAIZ / "plantillas" / "reporte_bmg_1st_2st.xlsx"


def _foto(ruta: Path, texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    imagen = np.full((500, 700, 3), 230, np.uint8)
    cv2.putText(imagen, texto, (40, 260), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (20, 20, 20), 3)
    ok, datos = cv2.imencode(".jpg", imagen)
    datos.tofile(str(ruta))


def _validacion(tmp: Path) -> dict:
    base = tmp / "caso 993102" / "PHOTOS"
    fotos = {"NACH/TELA.JPG": "", "NACH/STICKER.JPG": "17/05/2031 N/P 2GJ 857",
             "VOR/MODULO.JPG": "2GJ 880 204 J ZRZ 10.04.31", "VOR/PISTA.JPG": "..."}
    for rel, texto in fotos.items():
        _foto(base / rel, texto or "x")
    return {"resultados": [{
        "case_key": "P|1ST|993102", "test_number": "993102",
        "imagenes": [{"ruta_relativa": f"PHOTOS/{rel}", "ruta": str(base / rel),
                      "resultado_ocr": {"rotacion_manual_aplicada_grados": 0}} for rel in fotos],
        "trazabilidad": [{"ruta_relativa": f"PHOTOS/{rel}", "texto_crudo": texto} for rel, texto in fotos.items()],
        "candidatos": [],
        "tablero_p42": {"campos": {}, "cobertura": {"por_foto": {
            "PHOTOS/VOR/PISTA.JPG": {"estado": "fuera_de_cupo"},
            "PHOTOS/NACH/TELA.JPG": {"estado": "sin_pista"}}}}}]}


def test_fotos_sugeridas_por_tipo_de_pieza(tmp_path):
    fila = _validacion(tmp_path)["resultados"][0]
    sugeridas = _fotos_sugeridas(fila)
    tablero = [d["foto"] for d in sugeridas["dashboard_date"]]
    assert tablero[0] == "PHOTOS/NACH/STICKER.JPG"             # texto con fecha y N/P del tablero
    assert "PHOTOS/VOR/PISTA.JPG" in tablero                   # pista del filtro del tablero
    assert "PHOTOS/NACH/TELA.JPG" not in tablero
    assert sugeridas["module_serial_number"][0]["foto"] == "PHOTOS/VOR/MODULO.JPG"
    assert all(d["fuente"].startswith("dónde buscar") for d in sugeridas["dashboard_date"])


@pytest.mark.skipif(not PLANTILLA.is_file(), reason="falta la plantilla BMG")
def test_panel_sirve_fotos_donde_buscar_sin_exponer_rutas(tmp_path):
    pytest.importorskip("fastapi")
    from openpyxl import load_workbook

    import panel_confirmacion as pc
    libro = tmp_path / "libro.xlsx"
    shutil.copy2(PLANTILLA, libro)
    wb = load_workbook(libro)
    ws = wb["Versuchsmatrix"]
    ws.cell(8, 3).value = 993102
    for columna in range(4, 21):
        ws.cell(8, columna).value = None
    wb.save(libro)
    lecturas, _ = lecturas_desde_validacion(_validacion(tmp_path))
    anterior = pc.ESTADO
    pc.ESTADO = pc.Estado(libro, lecturas, "Versuchsmatrix")
    try:
        respuesta = pc.api_dudas()
        duda = next(d for d in respuesta["dudas"] if d["caso"] == "993102" and d["campo"] == "dashboard_date")
        assert duda["sugeridas"], "la duda sin foto propia trae fotos donde buscar"
        assert "caso 993102" not in str(respuesta)                    # sin rutas de disco
        r = pc.api_foto(duda["sugeridas"][0]["token"], "grande")
        assert r.media_type == "image/jpeg" and len(r.body) > 1000
    finally:
        pc.ESTADO = anterior
    html = (RAIZ / "panel_confirmacion.py").read_text(encoding="utf-8")
    assert "Fotos donde buscar" in html and "d.sugeridas" in html


def test_foto_marca_anclas_en_azul_y_propuesta_en_naranja(tmp_path):
    """Guía de posición de códigos: el panel enmarca el ancla («ZRZ…», «Autoliv») y el valor propuesto."""
    pytest.importorskip("fastapi")
    import panel_confirmacion as pc
    from utilidades.dudas_y_opciones import anclas_de_texto
    foto = tmp_path / "MODULO.JPG"
    _foto(foto, "10.04.31")
    lineas = {"lineas_texto": [{"texto": "10.04.31", "bbox": [40, 210, 330, 70]},
                               {"texto": "ZRZ 02S 2GJ 880 204 J", "bbox": [40, 380, 600, 60]},
                               {"texto": "texto cualquiera", "bbox": [40, 40, 200, 40]}]}
    anclas = anclas_de_texto(lineas, "module_date", [40, 210, 330, 70])
    assert [a["texto"] for a in anclas] == ["ZRZ 02S 2GJ 880 204 J"]       # sólo anclas del campo
    assert anclas_de_texto(lineas, "dashboard_date") == []                  # otra pieza, otras anclas
    pc.FOTOS["prueba_anclas"] = {"ruta": str(foto), "caja": [40, 210, 330, 70], "giro": 0,
                                 "campo": "module_date", "anclas": anclas}
    try:
        for tam in ("grande", "mini"):
            r = pc.api_foto("prueba_anclas", tam)
            img = cv2.imdecode(np.frombuffer(r.body, np.uint8), cv2.IMREAD_COLOR)
            naranja = (img[:, :, 2] > 200) & (img[:, :, 1] > 100) & (img[:, :, 1] < 180) & (img[:, :, 0] < 60)
            azul = (img[:, :, 0] > 200) & (img[:, :, 1] > 120) & (img[:, :, 1] < 200) & (img[:, :, 2] < 80)
            assert naranja.sum() > 30, f"propuesta en naranja ({tam})"
            assert azul.sum() > 30, f"ancla en azul ({tam})"
    finally:
        pc.FOTOS.pop("prueba_anclas", None)
        pc._CACHE_FOTOS.clear()


# ---------------------------------------------------------------- P55 · revisión del usuario (17/11)
def test_conector_amarillo_no_es_estampa_y_la_estampa_redonda_si():
    import panel_confirmacion as pc
    img = np.full((400, 600, 3), 30, np.uint8)
    cv2.circle(img, (150, 200), 60, (0, 215, 255), -1)                  # estampa: redonda y llena
    cv2.rectangle(img, (380, 120), (470, 280), (0, 215, 255), -1)        # conector: rectangular
    cv2.rectangle(img, (380, 120), (470, 150), (0, 120, 255), -1)        # con tapa naranja
    assert pc._es_estampa_redonda(img, [88, 138, 125, 125]) is True
    assert pc._es_estampa_redonda(img, [378, 118, 95, 165]) is False


def test_anclas_solo_debiles_no_valen_y_las_lejanas_no_se_dibujan():
    from utilidades.dudas_y_opciones import anclas_de_texto, foto_es_de_la_pieza
    generador = {"lineas_texto": [{"texto": "Autoliv", "bbox": [660, 780, 80, 40]},
                                  {"texto": "PROTOTYPE", "bbox": [750, 720, 150, 50]}]}
    assert anclas_de_texto(generador, "module_date") == []
    assert not foto_es_de_la_pieza("DOT-SP 11650 Autoliv PROTOTYPE", "module_date")
    assert foto_es_de_la_pieza("ZRZ 02S 2GJ 880 204 J", "module_serial_number")
    etiqueta = {"lineas_texto": [{"texto": "ZRZ 02S 2GJ 880 204 J", "bbox": [100, 200, 500, 50]},
                                 {"texto": "VW AG", "bbox": [2400, 2400, 300, 90]}]}
    assert [a["texto"] for a in anclas_de_texto(etiqueta, "module_date", [100, 100, 200, 50])] == \
        ["ZRZ 02S 2GJ 880 204 J"]


def test_foto_del_generador_no_se_sugiere_para_campos_del_modulo(tmp_path):
    base = tmp_path / "caso" / "PHOTOS"
    fotos = {"NACH/GENERADOR.JPG": "DOT-SP 11650 Autoliv PROTOTYPE",
             "VOR/ETIQUETA.JPG": "VW AG Made in Mexico ZRZ 02S 2GJ 880 204 J 10.04.25"}
    for rel in fotos:
        _foto(base / rel, "x")
    fila = {"imagenes": [{"ruta_relativa": f"PHOTOS/{r}", "ruta": str(base / r), "resultado_ocr": {}} for r in fotos],
            "trazabilidad": [{"ruta_relativa": f"PHOTOS/{r}", "texto_crudo": t} for r, t in fotos.items()]}
    sugeridas = _fotos_sugeridas(fila)
    assert [d["foto"] for d in sugeridas["module_serial_number"]] == ["PHOTOS/VOR/ETIQUETA.JPG"]


def test_las_anclas_se_pueden_ocultar(tmp_path):
    pytest.importorskip("fastapi")
    import panel_confirmacion as pc
    foto = tmp_path / "M.JPG"
    _foto(foto, "10.04.31")
    pc.FOTOS["ocultar"] = {"ruta": str(foto), "caja": [40, 210, 330, 70], "giro": 0, "campo": "module_date",
                           "anclas": [{"caja": [40, 380, 600, 60], "texto": "ZRZ"}]}
    try:
        def azules(anclas):
            img = cv2.imdecode(np.frombuffer(pc.api_foto("ocultar", "grande", anclas).body, np.uint8), cv2.IMREAD_COLOR)
            return int(((img[:, :, 0] > 200) & (img[:, :, 2] < 80) & (img[:, :, 1] > 120)).sum())
        assert azules(1) > 30 and azules(0) == 0
    finally:
        pc.FOTOS.pop("ocultar", None)
        pc._CACHE_FOTOS.clear()
    html = (RAIZ / "panel_confirmacion.py").read_text(encoding="utf-8")
    assert "Ocultar anclas" in html and "dudas_anclas" in html and "<kbd>A</kbd> anclas" in html


def test_el_zrz_02s_impreso_no_se_propone_como_nivel_del_modulo():
    from utilidades.dudas_y_opciones import construir_dudas
    filas = [{"test_number": n, "case_key": f"P|1ST|{n}", "imagenes": [], "trazabilidad": [], "campos": {},
              "candidatos": [{"clave": "_nivel_texto_zrz", "valor_normalizado": "02S", "fuente": "ocr"},
                             *[{"clave": "engineering_level", "valor_normalizado": v, "fuente": "ocr", "imagen": i}
                               for v, i in (("02S", "a"), ("02S", "b"), ("69K", "c"), ("69K", "d"))]]}
             for n in ("993140",)]
    lecturas, _ = lecturas_desde_validacion({"resultados": filas})
    duda = construir_dudas({"993140": {}}, lecturas, campos=("engineering_level",))[0]
    valores = [o["valor"] for o in duda["opciones"] if o["valor"]]
    assert "02S" not in valores and "69K" in valores
    assert any("ZRZ 02S" in d["motivo_descarte"] for d in duda["opciones_descartadas"])
