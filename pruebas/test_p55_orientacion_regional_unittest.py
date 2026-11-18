"""P55 · orientación regional: la lectura plausible gana a fragmentos con alta confianza.

Reproduce los casos reportados en IMG_5329/IMG_5330/IMG_5331 con un motor
simulado (las fotos reales no están en el repositorio):
- 270° leía "3 / 2" con 88.3 % y se clasificaba como FECHA (91.9 puntos);
  0° leía "Vu 316/S" con 15.9 % y se marcaba RUIDO por la "u" minúscula.
- "48" o "3" (1-2 caracteres) ganaban por ser "valor/medición".
- Una orientación guardada que sólo produce ruido quedaba forzada sin aviso.
"""
import unittest
from pathlib import Path

import numpy as np

from ocr_engine import (_clasificar_informacion_region, _leer_recorte_orientado,
                        _perfil_congruencia_region)


def _imagen_marcada():
    """Cada esquina tiene un valor distinto: la sup-izq identifica el giro aplicado."""
    img = np.zeros((40, 120, 3), np.uint8)
    img[0, 0] = (1, 0, 0)
    img[0, -1] = (2, 0, 0)
    img[-1, -1] = (3, 0, 0)
    img[-1, 0] = (4, 0, 0)
    return img


# valor de la esquina sup-izq tras _rotar_recto: 0°→1, 90°→4, 180°→3, 270°→2
GIRO_A_MARCA = {0: 1, 90: 4, 180: 3, 270: 2}


class MotorPorGiro:
    nombre = "simulado"

    def __init__(self, lecturas):
        self.por_marca = {GIRO_A_MARCA[g]: v for g, v in lecturas.items()}

    def leer_texto_completo(self, vista):
        if vista.ndim != 3:
            return []
        texto, conf = self.por_marca.get(int(vista[0, 0, 0]), ("", 0))
        return ([{"texto": texto, "confianza": conf,
                  "bbox": [0, 0, vista.shape[1], vista.shape[0]]}] if texto else [])

    leer = leer_texto_completo


def _lectura(texto, conf=.8):
    return [{"texto": texto, "bbox": (4, 4, 80, 14), "confianza": conf}]


class ClasificadorP55(unittest.TestCase):
    def test_dos_numeros_sueltos_no_son_fecha(self):
        for texto in ("3 / 2", "3/2", "12-4"):
            self.assertNotEqual(_clasificar_informacion_region(texto, .9)["tipo_informacion"],
                                "fecha", texto)

    def test_fechas_reales_se_conservan(self):
        for texto in ("16/MAY/2026", "10.04.25", "3/2/2025", "12/MAY"):
            self.assertEqual(_clasificar_informacion_region(texto, .7)["tipo_informacion"],
                             "fecha", texto)

    def test_palabra_de_caso_mixto_no_vuelve_ruido_al_codigo(self):
        vu = _clasificar_informacion_region("Vu 316/S", .159)
        vw = _clasificar_informacion_region("VW 316/S", .159)
        self.assertEqual(vu["tipo_informacion"], "codigo")
        self.assertLess(vu["score_informacion"], vw["score_informacion"])

    def test_mezcla_de_caso_dentro_de_un_codigo_sigue_siendo_ruido(self):
        self.assertEqual(_clasificar_informacion_region("1CF5Dr", .97)["tipo_informacion"], "ruido")

    def test_valor_corto_no_supera_a_texto_completo(self):
        corto = _perfil_congruencia_region(_lectura("48", .99), .99)
        texto = _perfil_congruencia_region(_lectura("Airbag Module", .40), .40)
        self.assertEqual(corto["tipo_informacion"], "numero")  # el tipo no cambia
        self.assertGreater(texto["clave"], corto["clave"])


class OrientacionRegionalP55(unittest.TestCase):
    def test_img_5330_lectura_plausible_gana_a_fragmento_confiado(self):
        motor = MotorPorGiro({0: ("Vu 316/S", .159), 90: ("x", .2), 270: ("3 / 2", .883)})
        _, info = _leer_recorte_orientado(_imagen_marcada(), motor, ajuste_fino=False)
        self.assertEqual(info["orientacion_recomendada_grados"], 0)
        recomendada = next(c for c in info["candidatos_orientacion"] if c["recomendada"])
        self.assertEqual(recomendada["texto"], "Vu 316/S")

    def test_img_5329_valor_de_dos_digitos_no_elige_la_orientacion(self):
        motor = MotorPorGiro({0: ("VW 316/S", .30), 90: ("48", .97), 180: ("3", .98)})
        _, info = _leer_recorte_orientado(_imagen_marcada(), motor, ajuste_fino=False)
        self.assertEqual(info["orientacion_recomendada_grados"], 0)

    def test_orientacion_guardada_que_produce_ruido_queda_dudosa(self):
        motor = MotorPorGiro({270: ("3 / 2", .883), 0: ("VW 316/S", .5)})
        lecturas, info = _leer_recorte_orientado(_imagen_marcada(), motor,
                                                 orientacion_forzada=270, ajuste_fino=False)
        self.assertTrue(info["orientacion_confirmada"])
        self.assertTrue(info["orientacion_forzada_sospechosa"])
        self.assertTrue(info["orientacion_dudosa"])

    def test_orientacion_guardada_correcta_no_queda_dudosa(self):
        motor = MotorPorGiro({0: ("VW 316/S", .5)})
        _, info = _leer_recorte_orientado(_imagen_marcada(), motor,
                                          orientacion_forzada=0, ajuste_fino=False)
        self.assertFalse(info["orientacion_forzada_sospechosa"])
        self.assertFalse(info["orientacion_dudosa"])

    def test_cajas_vuelven_al_marco_original_en_cada_giro(self):
        # H1 descartada: con cualquier giro ganador la caja del renglón cubre el recorte original.
        for giro in (90, 180, 270):
            motor = MotorPorGiro({giro: ("ABC12345", .9)})
            lecturas, info = _leer_recorte_orientado(_imagen_marcada(), motor, ajuste_fino=False)
            self.assertEqual(info["orientacion_grados"], giro)
            x, y, w, h = lecturas[0]["bbox"]
            self.assertEqual((x, y), (0, 0), giro)
            self.assertEqual((w, h), (120, 40), giro)


class TiemposEtapasP55(unittest.TestCase):
    def test_validacion_expone_tiempos_por_etapa(self):
        fuente = (Path(__file__).resolve().parents[1] / "validacion.py").read_text(encoding="utf-8")
        for etapa in ("tablero_p42", "etiqueta_modulo", "overlay_video"):
            self.assertIn(f'tiempos_etapas["{etapa}"]', fuente)
        self.assertIn("tiempos_etapas[_clave]", fuente)
        self.assertIn('salida["tiempos_etapas_seg"]', fuente)


if __name__ == "__main__":
    unittest.main()


class EstimadorRestanteP55(unittest.TestCase):
    def test_fotos_de_cache_no_hunden_ni_disparan_la_estimacion(self):
        from validacion import EstimadorRestante
        eta = EstimadorRestante(total_fotos=100, total_videos=10, total_casos=10)
        for _ in range(40):
            eta.registrar("foto_cache", 0.002)          # carpetas ya leídas
        self.assertEqual(eta.restante(999.0), 999.0)    # sin muestras nuevas: no inventa
        for _ in range(5):
            eta.registrar("foto", 4.0)
        for _ in range(2):
            eta.registrar("video", 60.0)
        # 55 fotos × 4 s + 8 vídeos × 60 s; las de caché ya cuentan como hechas
        self.assertAlmostEqual(eta.restante(0.0), 55 * 4.0 + 8 * 60.0)

    def test_etapas_por_carpeta_se_suman_a_lo_que_falta(self):
        from validacion import EstimadorRestante
        eta = EstimadorRestante(total_fotos=10, total_videos=0, total_casos=4)
        for _ in range(4):
            eta.registrar("foto", 2.0)
        eta.registrar_caso(30.0)
        eta.registrar_caso(0.01)                         # carpeta salida de caché: no es muestra
        self.assertAlmostEqual(eta.restante(0.0), 6 * 2.0 + 2 * 30.0)


class PodaOrientacionP55(unittest.TestCase):
    def test_forma_de_la_caja_decide_las_orientaciones_plausibles(self):
        from ocr_engine import _orientaciones_por_forma
        ancha, alta, cuadrada = (np.zeros((40, 120, 3), np.uint8), np.zeros((120, 40, 3), np.uint8),
                                 np.zeros((60, 70, 3), np.uint8))
        self.assertEqual(_orientaciones_por_forma(ancha, {}), [0, 180])
        self.assertEqual(_orientaciones_por_forma(alta, {}), [90, 270])
        self.assertIsNone(_orientaciones_por_forma(cuadrada, {}))
        self.assertIsNone(_orientaciones_por_forma(ancha, {"orientacion_por_forma": False}))
        # una estrategia humana aprendida para la región nunca se poda
        aprendida = {"auto_aplicable": True, "orientacion_base": 270}
        self.assertEqual(_orientaciones_por_forma(ancha, {}, aprendida), [0, 180, 270])

    def test_img_5330_la_poda_descarta_270_en_un_renglon_horizontal(self):
        motor = MotorPorGiro({0: ("Vu 316/S", .159), 90: ("x", .2), 270: ("3 / 2", .883)})
        _, info = _leer_recorte_orientado(_imagen_marcada(), motor, ajuste_fino=False,
                                          orientaciones_candidatas=[0, 180])
        self.assertEqual(info["orientaciones_probadas"], [0, 180])
        self.assertEqual(info["orientacion_recomendada_grados"], 0)

    def test_salida_temprana_ahorra_la_orientacion_opuesta_sin_cambiar_el_resultado(self):
        motor = MotorPorGiro({0: ("S4054664", .93), 180: ("b99bS0bS", .40)})
        _, completo = _leer_recorte_orientado(_imagen_marcada(), motor, ajuste_fino=False,
                                              orientaciones_candidatas=[0, 180])
        _, rapido = _leer_recorte_orientado(_imagen_marcada(), motor, ajuste_fino=False,
                                            orientaciones_candidatas=[0, 180], salida_temprana=True)
        self.assertEqual(rapido["orientacion_recomendada_grados"], completo["orientacion_recomendada_grados"])
        self.assertLess(rapido["lecturas_ocr"], completo["lecturas_ocr"])
        self.assertEqual(rapido["orientaciones_probadas"], [0, 180])

    def test_sin_lectura_clara_no_hay_salida_temprana(self):
        motor = MotorPorGiro({0: ("3", .97), 180: ("VW 316/S", .5)})
        _, info = _leer_recorte_orientado(_imagen_marcada(), motor, ajuste_fino=False,
                                          orientaciones_candidatas=[0, 180], salida_temprana=True)
        self.assertEqual(info["orientacion_recomendada_grados"], 180)

    def test_el_editor_sigue_viendo_las_cuatro_orientaciones(self):
        fuente = (Path(__file__).resolve().parents[1] / "dashboard/backend/app.py").read_text(encoding="utf-8")
        inicio = fuente.index("def _leer_variantes_caja_exacta(")
        bloque = fuente[inicio:fuente.index("\ndef ", inicio + 10)]
        self.assertNotIn("orientaciones_candidatas", bloque)
