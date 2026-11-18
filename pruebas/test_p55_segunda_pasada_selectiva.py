"""P55 · Segunda pasada del tablero: primero lo probable, luego escalada acotada; nada se descarta.

Antes (P44-P54) la segunda pasada leía TODAS las fotos sin lectura (hasta 400, con
hasta 300-900 s por caso) cuando dashboard_date no cerraba. Ahora lee las fotos con
indicios o parecidas a las que ya mostraron la etiqueta, y unas pocas del resto.
Lector y firmas visuales sintéticos (sin fotos privadas ni OCR real).
"""
from __future__ import annotations

import tablero_integracion as TI
from pruebas.test_p43_integracion_tablero import (PISTA, LectorFalso, _caso, _fecha, _fotos,
                                                  _ruta)

ETIQUETA = {"hist": [1.0] + [0.0] * 47, "gris": [1.0] + [0.0] * 255}
TELA = {"hist": [0.0] * 47 + [1.0], "gris": [0.0] * 255 + [1.0]}


def _escenario(numero_tela=30):
    caso = _caso()
    nombres = (["NACH/ETIQ_A.JPG", "NACH/ETIQ_B.JPG", "NACH/PARECIDA.JPG"]
               + [f"VOR/TELA_{i:02d}.JPG" for i in range(numero_tela)])
    fotos = _fotos(caso, nombres)
    guion = {
        # 1.ª pasada: dos fechas distintas → dashboard_date queda en duda → hay 2.ª pasada
        _ruta(caso, "NACH/ETIQ_A.JPG"): {"pista": PISTA, "campos": _fecha("2031-03-01")},
        _ruta(caso, "NACH/ETIQ_B.JPG"): {"pista": PISTA, "campos": _fecha("2031-03-09")},
        # la foto parecida a la etiqueta es la que tiene la fecha buena
        _ruta(caso, "NACH/PARECIDA.JPG"): {"fechas": [{"valor": "2031-03-01", "clase": "tablero"}]},
    }
    firmas = {_ruta(caso, n): (ETIQUETA if n.startswith("NACH") else TELA) for n in nombres}
    return caso, fotos, guion, firmas


class Reloj:
    """Reloj sintético: cada consulta avanza `paso` segundos."""
    def __init__(self, paso=0.0):
        self.t, self.paso = 0.0, paso

    def __call__(self):
        self.t += self.paso
        return self.t


def _procesar(modo, reloj=None, escalada_s=60.0, referencias_lote=None, **extra):
    caso, fotos, guion, firmas = _escenario(**extra)
    lector = LectorFalso(guion)
    resultado = TI.procesar_caso_tablero(
        caso, fotos, TI.OpcionesTablero(activar=True, segunda_pasada_modo=modo,
                                        segunda_sin_indicios_max=2, segunda_escalada_s=escalada_s),
        fabrica_lector=lambda: lector, firmador=lambda ruta: firmas.get(ruta),
        reloj=reloj or Reloj(), referencias_lote=referencias_lote)
    return caso, resultado, lector


def test_selectiva_lee_primero_lo_parecido():
    caso, resultado, lector = _procesar("selectiva")
    segunda = resultado["segunda_pasada"]
    assert segunda["modo"] == "selectiva"
    assert lector.segunda[0] == _ruta(caso, "NACH/PARECIDA.JPG")
    assert segunda["probables"] == 3            # 1 parecida + 2 «sin indicios» de cortesía


def test_ninguna_foto_se_descarta_si_hay_tiempo():
    # Sin presión de tiempo, la escalada llega a TODAS las fotos: nada queda sin leer por regla.
    _, resultado, lector = _procesar("selectiva", reloj=Reloj(0.0))
    assert len(lector.segunda) == 31
    estados = {d["estado"] for d in resultado["cobertura"]["por_foto"].values()}
    assert "pendiente_siguiente_corrida" not in estados and "no_examinada_sin_indicios" not in estados


def test_escalada_acotada_deja_lo_demas_pendiente_para_la_siguiente_corrida():
    _, resultado, lector = _procesar("selectiva", reloj=Reloj(10.0), escalada_s=25.0)
    segunda = resultado["segunda_pasada"]
    assert segunda["escalada_agotada"] is True
    assert 3 < len(lector.segunda) < 31
    pendientes = segunda["pendientes_siguiente_corrida"]
    assert pendientes == 31 - len(lector.segunda)
    assert resultado["campos"]["dashboard_date"]["estado"] != "sin_dato_tras_busqueda"
    motivos = {d["motivo"] for d in resultado["cobertura"]["por_foto"].values()
               if d["estado"] == "pendiente_siguiente_corrida"}
    assert any("próxima corrida continúa" in m for m in motivos)


def test_exhaustiva_conserva_el_comportamiento_anterior():
    _, resultado, lector = _procesar("exhaustiva")
    assert resultado["segunda_pasada"]["modo"] == "exhaustiva"
    assert len(lector.segunda) == 31


def test_lo_aprendido_en_una_carpeta_ordena_la_siguiente():
    referencias = []
    _procesar("selectiva", referencias_lote=referencias)
    assert referencias, "las fotos con tablero de la carpeta 1 quedan como referencia"
    # Carpeta 2: ninguna foto propia con lectura; la de aspecto de etiqueta va primero gracias al lote.
    caso = _caso("232999")
    nombres = [f"VOR/TELA_{i}.JPG" for i in range(5)] + ["NACH/Z_ETIQUETA.JPG"]
    firmas = {_ruta(caso, n): (ETIQUETA if "ETIQUETA" in n else TELA) for n in nombres}
    lector = LectorFalso({})
    TI.procesar_caso_tablero(
        caso, _fotos(caso, nombres),
        TI.OpcionesTablero(activar=True, segunda_pasada_modo="selectiva", segunda_sin_indicios_max=0),
        fabrica_lector=lambda: lector, firmador=lambda ruta: firmas.get(ruta), reloj=Reloj(),
        referencias_lote=referencias)
    assert lector.segunda[0] == _ruta(caso, "NACH/Z_ETIQUETA.JPG")


def test_segunda_corrida_continua_donde_se_quedo(tmp_path):
    """Con la caché real, lo leído en la corrida 1 no cuesta en la 2 y la búsqueda avanza más."""
    caso = _caso(base=str(tmp_path))
    nombres = [f"VOR/F_{i:02d}.JPG" for i in range(12)]
    for n in nombres:
        destino = tmp_path / caso["nombre"] / "PHOTOS" / n
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(n.encode())
    fotos = _fotos(caso, nombres)
    cache = TI.CacheLecturasP42(tmp_path / "cache.sqlite3")
    opciones = TI.OpcionesTablero(activar=True, segunda_pasada_modo="selectiva",
                                  segunda_sin_indicios_max=0, segunda_escalada_s=25.0)

    def correr():
        lector = LectorFalso({})
        # el tiempo sólo avanza con lecturas REALES (10 s cada una); un acierto de caché no cuesta
        resultado = TI.procesar_caso_tablero(caso, fotos, opciones, fabrica_lector=lambda: lector,
                                             firmador=lambda ruta: None, cache=cache,
                                             reloj=lambda: 10.0 * len(lector.segunda))
        return resultado, lector
    primera, lector1 = correr()
    segunda, lector2 = correr()
    leidas_1 = set(lector1.segunda)
    assert primera["segunda_pasada"]["pendientes_siguiente_corrida"] > 0
    assert not leidas_1 & set(lector2.segunda), "lo ya leído sale de la caché"
    assert (segunda["segunda_pasada"]["pendientes_siguiente_corrida"]
            < primera["segunda_pasada"]["pendientes_siguiente_corrida"])
    cache.cerrar()


def test_indicio_de_texto_obliga_a_leer_aunque_no_se_parezca():
    pendientes = ["a", "b", "c", "d"]
    firmas = {"ref": ETIQUETA, "a": TELA, "b": TELA, "c": TELA, "d": ETIQUETA}
    leer, omitidas, sim = TI.ordenar_segunda_selectiva(
        pendientes, ["ref"], {"b": 2}, {"c"}, firmas.get, 0.8, 0)
    assert leer == ["b", "d", "c"]  # texto de fecha, luego lo más parecido, luego la pista
    assert omitidas == ["a"]
    assert sim["d"] == 1.0


def test_desde_config_usa_selectiva_por_defecto_y_permite_volver():
    assert TI.OpcionesTablero.desde_config({}).segunda_pasada_modo == "selectiva"
    cfg = {"empresarial": {"tablero_p42": {"segunda_pasada_modo": "exhaustiva"}}}
    assert TI.OpcionesTablero.desde_config(cfg).segunda_pasada_modo == "exhaustiva"


def test_firma_visual_real_es_barata_y_distingue(tmp_path):
    import cv2
    import numpy as np
    blanca = np.full((400, 600, 3), 235, np.uint8)
    cv2.putText(blanca, "10.04.25", (40, 200), cv2.FONT_HERSHEY_SIMPLEX, 3, (20, 20, 20), 6)
    tela = np.zeros((400, 600, 3), np.uint8); tela[:] = (40, 60, 160)
    for nombre, img in (("etiqueta.jpg", blanca), ("etiqueta2.jpg", blanca), ("tela.jpg", tela)):
        cv2.imwrite(str(tmp_path / nombre), img)
    a, b, c = (TI.firma_visual(tmp_path / n) for n in ("etiqueta.jpg", "etiqueta2.jpg", "tela.jpg"))
    assert TI.similitud_visual(a, b) > 0.95
    assert TI.similitud_visual(a, c) < 0.5
    assert TI.firma_visual(tmp_path / "no_existe.jpg") is None
