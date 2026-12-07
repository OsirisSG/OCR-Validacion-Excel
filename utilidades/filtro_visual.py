"""P55 · Filtro visual previo: decide qué fotos merecen el OCR minucioso.

Idea del usuario (17/11): «estas son las imágenes de ejemplo y las características que buscamos;
esta imagen coincide sí/no… y luego realiza el análisis. Si no lo encontró, lo menciona; si hay
dudas, continuamos». Así no se gasta OCR completo (detección + 4 orientaciones por región) en
fotos que se parecen a las que nunca dieron datos (tela, bolsa desplegada, fondo…).

Cómo decide, por foto y ANTES del OCR (≈10 ms: miniatura a 1/8, sin OCR):

- Compara su firma visual con dos bibliotecas de ejemplos:
  * ``util``: fotos donde el OCR SÍ dio algún dato del libro;
  * ``sin_datos``: fotos donde el OCR no dio ningún dato.
  Las bibliotecas se aprenden solas en cada corrida (y se guardan para la siguiente) y pueden
  sembrarse con fotos propias en ``ejemplos_filtro/util`` y ``ejemplos_filtro/sin_datos``.
- ``no_coincide`` (se omite el OCR) SÓLO si la foto se parece mucho a un ejemplo sin datos y
  claramente menos a cualquier ejemplo útil. ``coincide`` y ``duda`` → análisis completo.
- Mientras haya pocos ejemplos de alguno de los dos tipos, todo se analiza (fase de aprendizaje).

Nada se pierde: la foto omitida queda listada con su motivo y puntuaciones; si al terminar la
carpeta falta un dato que se suele leer en fotos, se RESCATAN (análisis completo) empezando por
las más parecidas a fotos útiles. Nunca se guarda en la caché OCR un resultado «omitido».
"""
from __future__ import annotations

import json
import time
from pathlib import Path

VERSION = "p55-filtro-1"
EXTENSIONES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}


def firma_foto(ruta: str | Path):
    """Firma visual barata: UNA decodificación a 1/8 (sin OCR).

    ``hist``: tono/saturación; ``blanco``: zonas claras poco saturadas (pegatinas, etiquetas);
    ``bordes``: densidad de bordes finos (texto, códigos). ``None`` si la foto no se abre.
    """
    import cv2
    import numpy as np
    try:
        datos = np.fromfile(str(ruta), dtype=np.uint8)   # rutas no ASCII en Windows
        imagen = cv2.imdecode(datos, cv2.IMREAD_REDUCED_COLOR_8)
        if imagen is None:
            imagen = cv2.imdecode(datos, cv2.IMREAD_COLOR)
    except Exception:                                   # noqa: BLE001
        return None
    if imagen is None or not imagen.size:
        return None
    hsv = cv2.cvtColor(imagen, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [12, 4], [0, 180, 0, 256]).flatten()
    hist = hist / max(float(hist.sum()), 1.0)
    blanco = float(((hsv[..., 2] > 180) & (hsv[..., 1] < 50)).mean())
    bordes = float((cv2.Canny(cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY), 80, 160) > 0).mean())
    return {"hist": [round(float(v), 5) for v in hist], "blanco": round(blanco, 4), "bordes": round(bordes, 4),
            "anclas_color": anclas_de_color(hsv)}


# P55 · ANCLAS de color de la guía de posición de códigos (mismos rangos HSV que
# `tablero_anclas`): pestaña azul de la fecha del tablero, estampa magenta del nivel del tablero
# y estampa amarilla del nivel del módulo. Una foto con alguna NUNCA se omite.
RANGOS_ANCLA = {
    "pestana_azul": ((95, 80, 50), (135, 255, 255)),
    "estampa_magenta": ((135, 70, 70), (178, 255, 255)),
    "estampa_amarilla": ((18, 110, 110), (35, 255, 255)),
}


def anclas_de_color(hsv, minimo_pixeles: int = 30) -> list[str]:
    """Anclas de color presentes en la miniatura (1/8): basta una mancha compacta del color."""
    import cv2
    salida = []
    for nombre, (bajo, alto) in RANGOS_ANCLA.items():
        mascara = cv2.inRange(hsv, bajo, alto)
        if int(cv2.countNonZero(mascara)) < minimo_pixeles:
            continue
        n, _, stats, _ = cv2.connectedComponentsWithStats(mascara, connectivity=8)
        if any(int(stats[i, cv2.CC_STAT_AREA]) >= minimo_pixeles for i in range(1, n)):
            salida.append(nombre)
    return salida


def similitud(a: dict | None, b: dict | None) -> float:
    """0..1 por TIPO de foto, no por composición: colores (60 %) + zona clara y bordes (40 %).

    La miniatura posicional de `firma_visual` sirve para reconocer la MISMA etiqueta; aquí dos
    fotos de tela tomadas desde ángulos distintos deben parecerse, así que no se usa.
    """
    if not a or not b:
        return 0.0
    hist = sum(min(x, y) for x, y in zip(a.get("hist") or [], b.get("hist") or []))
    if "blanco" not in a or "blanco" not in b:
        return round(max(0.0, min(1.0, hist)), 4)
    rasgos = 1.0 - min(1.0, abs(a["blanco"] - b["blanco"]) * 2.5 + abs(a["bordes"] - b["bordes"]) * 5.0)
    return round(max(0.0, min(1.0, 0.6 * hist + 0.4 * max(0.0, rasgos))), 4)


class FiltroVisual:
    def __init__(self, config: dict | None, raiz_proyecto: str | Path):
        cfg = ((config or {}).get("empresarial") or {}).get("filtro_visual") or {}
        self.modo = str(cfg.get("modo", "activo")).strip().lower()      # activo | sombra | desactivado
        self.minimo_ejemplos = int(cfg.get("minimo_ejemplos", 8))
        self.similitud_sin_datos = float(cfg.get("similitud_sin_datos", 0.90))
        self.margen = float(cfg.get("margen", 0.06))
        self.maximo_ejemplos = int(cfg.get("maximo_ejemplos", 400))
        self.rescate_s = float(cfg.get("rescate_s", 90.0))
        # Campos cuya fuente principal es el OCR de fotos. El número de prueba sale de la ruta y
        # el nivel del módulo de la estampa (etapa del módulo, después): no disparan el rescate.
        self.campos_rescate = set(cfg.get("campos_rescate") or (
            "module_part_number", "module_serial_number", "module_date", "inflator_supplier"))
        raiz = Path(raiz_proyecto)
        self.ruta = raiz / str(cfg.get("archivo", ".cache_ocr/filtro_visual.json"))
        self.carpeta_ejemplos = raiz / str(cfg.get("carpeta_ejemplos", "ejemplos_filtro"))
        self.ejemplos = {"util": [], "sin_datos": []}
        self.semillas = {"util": [], "sin_datos": []}
        self._firmas: dict[str, dict | None] = {}
        self.contador = {"analizadas": 0, "omitidas": 0, "rescatadas": 0, "sombra_omitiria": 0}
        if self.activo:
            self._cargar()

    @property
    def activo(self) -> bool:
        return self.modo in {"activo", "sombra"}

    # ------------------------------------------------------------------ persistencia
    def _cargar(self) -> None:
        try:
            dato = json.loads(self.ruta.read_text(encoding="utf-8"))
            if dato.get("version") == VERSION:
                for tipo in self.ejemplos:
                    self.ejemplos[tipo] = [e for e in dato.get(tipo) or [] if isinstance(e, dict)]
        except (OSError, ValueError):
            pass
        for tipo in self.semillas:
            carpeta = self.carpeta_ejemplos / tipo
            if carpeta.is_dir():
                for archivo in sorted(carpeta.iterdir())[:200]:
                    if archivo.suffix.lower() in EXTENSIONES:
                        firma = firma_foto(archivo)
                        if firma:
                            self.semillas[tipo].append(firma)

    def guardar(self) -> None:
        if not self.activo:
            return
        from utilidades.persistencia import escribir_json_seguro
        escribir_json_seguro(self.ruta, {"version": VERSION, "actualizado_en": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                         **{t: v[-self.maximo_ejemplos:] for t, v in self.ejemplos.items()}})

    # ------------------------------------------------------------------ decisión
    def firma(self, ruta: str | Path):
        clave = str(ruta)
        if clave not in self._firmas:
            self._firmas[clave] = firma_foto(ruta)
        return self._firmas[clave]

    def _referencias(self, tipo: str) -> list[dict]:
        return self.semillas[tipo] + self.ejemplos[tipo]

    def evaluar(self, ruta: str | Path) -> dict:
        """{'decision': coincide|duda|no_coincide|aprendiendo|sin_firma, 'util':…, 'sin_datos':…}."""
        if not self.activo:
            return {"decision": "desactivado"}
        firma = self.firma(ruta)
        if not firma:
            return {"decision": "sin_firma"}
        if firma.get("anclas_color"):
            # P55 · ancla de la guía visible: la foto se analiza siempre, sin comparar ejemplos
            return {"decision": "coincide", "motivo": "ancla: " + ", ".join(firma["anclas_color"])}
        utiles, vacias = self._referencias("util"), self._referencias("sin_datos")
        if len(utiles) < self.minimo_ejemplos or len(vacias) < self.minimo_ejemplos:
            return {"decision": "aprendiendo", "ejemplos_util": len(utiles), "ejemplos_sin_datos": len(vacias)}
        s_util = max(similitud(firma, f) for f in utiles)
        s_vacia = max(similitud(firma, f) for f in vacias)
        if s_vacia >= self.similitud_sin_datos and s_util <= s_vacia - self.margen:
            decision = "no_coincide"
        elif s_util >= s_vacia + self.margen:
            decision = "coincide"
        else:
            decision = "duda"
        return {"decision": decision, "util": round(s_util, 4), "sin_datos": round(s_vacia, 4)}

    def omitir(self, evaluacion: dict) -> bool:
        if evaluacion.get("decision") != "no_coincide":
            return False
        if self.modo == "sombra":
            self.contador["sombra_omitiria"] += 1
            return False
        return True

    def aprender(self, ruta: str | Path, util: bool) -> None:
        if not self.activo:
            return
        firma = self.firma(ruta)
        if firma:
            lista = self.ejemplos["util" if util else "sin_datos"]
            lista.append(firma)
            del lista[:-self.maximo_ejemplos]

    @staticmethod
    def resultado_omitido(ruta: str | Path, evaluacion: dict) -> dict:
        return {"imagen": str(ruta), "tokens": [], "lineas_texto": [], "texto_completo": "",
                "estado_imagen": "omitida_por_filtro_visual", "modo_recorte": "filtro_visual",
                "filtro_visual": dict(evaluacion),
                "motivo_omision": ("se parece a fotos que nunca dieron datos "
                                   f"(sin datos {evaluacion.get('sin_datos')}, útil {evaluacion.get('util')}); "
                                   "se analiza si a la carpeta le falta algún dato")}

    def faltan_campos(self, evidencias: list[dict]) -> set[str]:
        """Campos que suelen leerse en fotos y que la carpeta todavía no tiene."""
        presentes = {str(e.get("clave")) for e in evidencias
                     if e.get("clave") and not str(e.get("clave")).startswith("_")}
        return self.campos_rescate - presentes
