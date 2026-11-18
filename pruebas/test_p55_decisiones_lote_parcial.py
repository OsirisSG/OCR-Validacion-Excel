"""P55 · El Excel parcial (corrida detenida) también recibe las decisiones de lote.

Caso real reportado (Excel parcial hasta la carpeta 4): en 232550 la serie del módulo se leyó
«671 ZRZ0539991D» dos veces y «671 ZRZ05399910» una; sólo la primera cumple el dígito de control
Code 39, pero la columna I salió vacía porque las decisiones de lote sólo corrían al final.
"""
from __future__ import annotations

from pathlib import Path

import decisiones_lote as D


def _fila(case_key, lecturas_serie, campos=None):
    return {"case_key": case_key, "test_number": case_key.split("|")[-1], "project_id": "p",
            "tipo_st": "1ST", "campos": dict(campos or {}), "campos_faltantes": ["module_serial_number"],
            "conflictos": [], "trazabilidad": [],
            "candidatos": [{"clave": "module_serial_number", "valor_original": v,
                            "valor_normalizado": v, "fuente": "etiqueta_modulo"}
                           for v in lecturas_serie]}


def test_serie_por_digito_de_control_en_copia_sin_tocar_el_original():
    original = [_fila("p|1ST|232550", ["671 ZRZ0539991D", "671 ZRZ0539991D", "671 ZRZ05399910"])]
    copia, informe = D.aplicar_en_copia(original, {}, None)
    assert copia[0]["campos"]["module_serial_number"]["valor"] == "671 ZRZ0539991D"
    assert copia[0]["campos"]["module_serial_number"]["estado"] == "decision_lote"
    assert informe["total"] >= 1
    # el original (lo que se guarda en validacion.json) no cambia
    assert "module_serial_number" not in original[0]["campos"]
    assert original[0]["campos_faltantes"] == ["module_serial_number"]


def test_valor_humano_o_publicado_no_se_sobrescribe():
    humano = {"module_serial_number": {"valor": "671 ZRZ0000000X", "confirmacion_manual": True}}
    copia, _ = D.aplicar_en_copia(
        [_fila("p|1ST|232550", ["671 ZRZ0539991D"], campos=humano)], {}, None)
    assert copia[0]["campos"]["module_serial_number"]["valor"] == "671 ZRZ0000000X"


def test_desactivado_por_configuracion():
    filas = [_fila("p|1ST|232550", ["671 ZRZ0539991D"])]
    cfg = {"empresarial": {"decisiones_lote": {"activar": False}}}
    copia, informe = D.aplicar_en_copia(filas, cfg, None)
    assert informe.get("omitido") is True
    assert "module_serial_number" not in copia[0]["campos"]


def test_el_excel_parcial_del_dashboard_aplica_las_decisiones():
    fuente = (Path(__file__).resolve().parents[1] / "dashboard/backend/app.py").read_text(encoding="utf-8")
    inicio = fuente.index("def _exportar_excel_parcial_pipeline(")
    bloque = fuente[inicio:fuente.index("\ndef ", inicio + 10)]
    assert "aplicar_en_copia(filas, CONFIG, RAIZ_PROYECTO)" in bloque
    assert bloque.index("aplicar_en_copia") < bloque.index('"resultados": filas')


# ---------------------------------------------------------------- P55 · reglas nuevas sin OCR extra
def _cand(clave, original, normalizado=None, imagen="PHOTOS/VOR/X.JPG", fuente="ocr"):
    return {"clave": clave, "valor_original": original,
            "valor_normalizado": original if normalizado is None else normalizado,
            "imagen": imagen, "fuente": fuente}


def _caso(numero, candidatos, test_date="2025-06-05", tablero=None, campos=None):
    fila = {"case_key": f"p|1ST|{numero}", "test_number": numero, "project_id": "p", "tipo_st": "1ST",
            "campos": {"test_date": {"valor": test_date}, **(campos or {})},
            "campos_faltantes": [], "conflictos": [], "trazabilidad": [], "candidatos": candidatos}
    if tablero:
        fila["tablero_p42"] = {"campos": tablero}
    return fila


def test_232561_fecha_de_etiqueta_ambigua_en_dos_fotos_se_publica():
    fila = _caso("232561", [_cand("_fecha_ambigua", "10.04.25", imagen="VOR/IMG_5214.JPG"),
                            _cand("_fecha_ambigua", "10.04.25", imagen="VOR/IMG_5215.JPG"),
                            _cand("_fecha_ambigua", "61-90-92", imagen="VOR/IMG_5198.JPG")])
    copia, _ = D.aplicar_en_copia([fila], {"empresarial": {"perfil_extraccion": {"formato_fecha_modulo": "DMY"}}})
    campo = copia[0]["campos"]["module_date"]
    assert campo["valor"] == "2025-04-10" and campo["regla"] == "fecha_modulo_formato_etiqueta"


def test_232564_conflicto_de_fechas_lo_desempata_otra_foto_de_la_etiqueta():
    fila = _caso("232564", [
        _cand("module_date", "1/04/2025", "2025-04-01", imagen="VOR/IMG_5202.JPG", fuente="etiqueta_modulo"),
        _cand("module_date", "10.04.25", "2025-04-10", imagen="VOR/IMG_5392.JPG", fuente="etiqueta_modulo"),
        _cand("_fecha_ambigua", "10.04.25", imagen="NACH/IMG_4374.JPG"),
        _cand("_fecha_ambigua", "11/04/2025", imagen="NACH/IMG_4376.JPG"),   # otro formato: no vota
        _cand("_fecha_ambigua", "12.38.17", imagen="VOR/IMG_5373.JPG")])     # mes imposible: no vota
    D.aplicar([fila])
    assert fila["campos"]["module_date"]["valor"] == "2025-04-10"


def test_una_sola_foto_o_empate_no_publica_fecha():
    sola = _caso("1", [_cand("_fecha_ambigua", "10.04.25", imagen="A.JPG"),
                       _cand("_fecha_ambigua", "10.04.25", imagen="A.JPG")])      # misma foto = 1 voto
    empate = _caso("2", [_cand("_fecha_ambigua", "10.04.25", imagen="A.JPG"),
                         _cand("_fecha_ambigua", "11.04.25", imagen="B.JPG")])
    D.aplicar([sola, empate])
    assert "module_date" not in sola["campos"] and "module_date" not in empate["campos"]


def test_fecha_posterior_a_la_prueba_se_rechaza():
    fila = _caso("3", [_cand("_fecha_ambigua", "10.04.25", imagen="A.JPG"),
                       _cand("_fecha_ambigua", "10.04.25", imagen="B.JPG")], test_date="2025-01-01")
    D.aplicar([fila])
    assert fila["campos"].get("module_date", {}).get("valor") in (None, "")


def test_sin_formato_dmy_configurado_no_se_interpreta():
    fila = _caso("4", [_cand("_fecha_ambigua", "10.04.25", imagen="A.JPG"),
                       _cand("_fecha_ambigua", "10.04.25", imagen="B.JPG")])
    copia, _ = D.aplicar_en_copia([fila], {})
    assert "module_date" not in copia[0]["campos"]


def test_nivel_del_tablero_corroborado_por_otra_foto():
    tablero = {"dashboard_engineering_level": {"votos": {"03S": 1}}}
    fila = _caso("232561", [_cand("_nivel_por_identificar", "03S", imagen="VOR/IMG_5197.JPG"),
                            _cand("_nivel_por_identificar", "03S", imagen="VOR/IMG_6467.JPG")],
                 tablero=tablero)
    D.aplicar([fila])
    campo = fila["campos"]["dashboard_engineering_level"]
    assert campo["valor"] == "03S" and campo["regla"] == "nivel_tablero_corroborado"


def test_nivel_no_se_publica_con_lectura_en_contra_o_sin_apoyo():
    tablero = {"dashboard_engineering_level": {"votos": {"03S": 1}}}
    contra = _caso("5", [_cand("_nivel_por_identificar", "03S", imagen="A.JPG"),
                         _cand("_nivel_por_identificar", "04S", imagen="B.JPG")], tablero=tablero)
    sin_apoyo = _caso("6", [], tablero=tablero)
    dos_valores = _caso("7", [_cand("_nivel_por_identificar", "03S", imagen="A.JPG")],
                        tablero={"dashboard_engineering_level": {"votos": {"03S": 1, "02S": 1}}})
    D.aplicar([contra, sin_apoyo, dos_valores])
    for fila in (contra, sin_apoyo, dos_valores):
        assert "dashboard_engineering_level" not in fila["campos"]


def test_nivel_de_partida_01S_aparece_como_opcion_recomendada_en_el_panel():
    from utilidades.dudas_y_opciones import construir_dudas
    fila = {"test_number": "993130", "case_key": "P|1ST|993130", "candidatos": [], "imagenes": [],
            "trazabilidad": [], "campos": {"engineering_level": {"valor": None, "propuesta_lote": {
                "valor": "01S", "regla": "nivel_de_partida_sin_estampa", "motivo": "3 casos igual"}}}}
    lecturas, _ = __import__("utilidades.dudas_y_opciones", fromlist=["x"]).lecturas_desde_validacion(
        {"resultados": [fila]})
    dudas = construir_dudas({"993130": {}}, lecturas, campos=("engineering_level",))
    opcion = dudas[0]["opciones"][0]
    assert opcion["valor"] == "01S" and opcion["fuente"] == "propuesta_de_la_corrida"
    assert dudas[0]["opcion_recomendada"] == "01S"


# ---------------------------------------------------------------- P55 · serie del módulo por DataMatrix
def test_serie_del_modulo_sale_del_datamatrix_de_su_etiqueta():
    """232561 y 222521 quedaban sin serie: el texto vertical no se leyó, pero el DataMatrix del
    módulo la trae (el lector del tablero los descarta a propósito por llevar «ZRZ»)."""
    import modulo_integracion as MI
    from tablero_integracion import valida_code39
    assert valida_code39("671 ZRZ0539959H") and not valida_code39("671 ZRZ0539959A")

    class Lector:
        def leer(self, ruta):
            return {"es_modulo": True, "lineas": [{"texto": "2GJ 880 204 J"}], "part_number": "2GJ.880.204.J"}

    caso = {"case_key": "P|1ST|232561"}
    fotos = [{"ruta": "/f/A.JPG", "ruta_relativa": "PHOTOS/VOR/A.JPG", "fase": "VOR"}]
    textos = {"PHOTOS/VOR/A.JPG": "Airbag Module ZRZ 2GJ 880"}
    r = MI.procesar_caso_modulo(caso, fotos, textos, lector=Lector(),
                                lector_datamatrix=lambda ruta: {"valor": "671 ZRZ0539959H", "payload": "X"})
    series = [c for c in r["candidatos"] if c["clave"] == "module_serial_number"]
    assert series and series[0]["valor_normalizado"] == "671 ZRZ0539959H"
    assert series[0]["regla_aplicada"] == "datamatrix_modulo_control_code39"
    # y la regla del dígito de control la publica
    fila = {"case_key": "P|1ST|232561", "test_number": "232561", "campos": {}, "trazabilidad": [],
            "candidatos": r["candidatos"]}
    D.aplicar([fila])
    assert fila["campos"]["module_serial_number"]["valor"] == "671 ZRZ0539959H"


def test_datamatrix_con_serie_que_no_cumple_el_control_se_ignora(monkeypatch):
    import modulo_integracion as MI
    assert MI.SERIE_EN_DATAMATRIX.search("XX671ZRZ0539959HYY").group(0) == "671ZRZ0539959H"
    assert MI.serie_de_datamatrix_modulo("/no/existe.jpg") == {}


def test_serie_del_modulo_tolera_errores_tipicos_del_ocr():
    from tablero_integracion import valida_code39
    for leido in ('"671 ZRZ0539991D"', "67I 2RZ0539991D", "G71ZR2O539991D", "671 ZRZ.0539991D"):
        formas = D.formas_serie_modulo(leido)
        assert formas == ["671 ZRZ0539991D"] and valida_code39(formas[0]), leido


# ---------------------------------------------------------------- P55 · reglas del usuario 17/11
def _fila_modulo(numero, textos, zrz=None):
    candidatos = [{"clave": "_nivel_texto_zrz", "valor_normalizado": zrz, "fuente": "ocr"}] if zrz else []
    return {"test_number": numero, "case_key": f"P|1ST|{numero}", "campos": {}, "candidatos": candidatos,
            "etiqueta_modulo": {"lecturas": [{"foto": "m", "es_modulo": True}]},
            "trazabilidad": [{"ruta_relativa": f"PHOTOS/{i}.JPG", "texto_crudo": t} for i, t in enumerate(textos)]}


def test_prototipo_por_k_con_plumon_rojo_y_estampa():
    dos = _fila_modulo("1", ["PROTOTYPE AQW X651538300C-01-16 F47AQW 69K",      # plumón rojo
                             "2GJ 880 204 J 10.04.25 ZRZ 69K"])                  # otra foto
    una = _fila_modulo("2", ["PROTOTYPE AQW X651538300C-01-16 66K"])
    D.aplicar([dos, una])
    assert dos["tipo_pieza"] == "prototipo" and dos["campos"]["engineering_level"]["valor"] == "69K"
    assert una["tipo_pieza"] == "prototipo"
    assert una["campos"]["engineering_level"].get("valor") is None              # una sola lectura
    assert una["campos"]["engineering_level"]["valor_propuesto"] == "66K"


def test_k_en_foto_del_tablero_no_cuenta_para_el_modulo():
    fila = _fila_modulo("3", ["N/P: 497653401XPS 2GJ 857 003 G 03S 12K ZRZ"], zrz="02S")
    assert D.niveles_k_en_fotos(fila) == []
    D.aplicar([fila])
    assert fila["tipo_pieza"] == "serie"


def test_serie_sin_k_propone_el_nivel_impreso_tras_zrz_y_01S_como_alternativa():
    from utilidades.dudas_y_opciones import construir_dudas, lecturas_desde_validacion
    fila = _fila_modulo("232550", ["VW AG Made in Mexico ZRZ 02S 2GJ 880 204 J 10.04.25"], zrz="02S")
    D.aplicar([fila])
    propuesta = fila["campos"]["engineering_level"]["propuesta_lote"]
    assert propuesta["valor"] == "02S" and propuesta["alternativas"][0]["valor"] == "01S"
    assert fila["campos"]["engineering_level"].get("valor") is None              # propuesta, no publicado
    lecturas, _ = lecturas_desde_validacion({"resultados": [fila]})
    duda = construir_dudas({"232550": {}}, lecturas, campos=("engineering_level",))[0]
    assert [o["valor"] for o in duda["opciones"]][:2] == ["02S", "01S"]
    assert duda["opcion_recomendada"] == "02S"


def test_serie_del_tablero_pregunta_solo_cuando_el_impreso_dice_otro_cuerpo():
    import tablero_integracion as T

    def resolver(dm, impresos):
        estados = {"dashboard_serial_number": {"estado": "consenso", "valor": dm}}
        lecturas = {"dashboard_serial_number": [{"valor": dm, "origen": "datamatrix", "ruta_relativa": "a"}]
                    + [{"valor": v, "origen": "impreso", "ruta_relativa": f"b{i}"} for i, v in enumerate(impresos)]}
        T.aplicar_regla_ultimo_caracter(estados, lecturas, politica="completa")
        return estados["dashboard_serial_number"]
    # el impreso no trae el último carácter (a veces no se imprime): se publica completa
    assert resolver("052 3KVJ008R4O9", ["052 3KVJ008R4O"])["valor"] == "052 3KVJ008R4O9"
    # sólo el último carácter distinto: manda el DataMatrix verificado
    assert resolver("052 3KVJ008R6YL", ["052 3KVJ008R6YI"])["valor"] == "052 3KVJ008R6YL"
    # otro CUERPO (cero frente a letra O): al formulario, con el DataMatrix recomendado
    duda = resolver("052 3KVJ008R4O9", ["052 3KVJ008R40"])
    assert duda["estado"] == "en_duda" and duda["valor_propuesto"] == "052 3KVJ008R4O9"
    assert "052 3KVJ008R40" in duda["variantes"]
