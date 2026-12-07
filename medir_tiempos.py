#!/usr/bin/env python3
"""P55 · ¿En qué se fue el tiempo de la corrida? Resumen corto para copiar y pegar.

Lee `validacion_resultados.json` (o el que se indique) y muestra, sin abrir fotos ni hacer OCR:
motor y dispositivo, fotos nuevas / de caché / omitidas por el filtro, segundos de OCR por
foto (mediana y las más lentas), lecturas del motor por foto, regiones por foto y el tiempo de
las etapas del tablero, la etiqueta del módulo y el overlay de los vídeos.

Uso:  .venv\\Scripts\\python.exe medir_tiempos.py  [ruta\\validacion_resultados.json]
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import Counter
from pathlib import Path


def resumir(datos: dict) -> list[str]:
    filas = datos.get("resultados") or []
    imagenes = [i for f in filas for i in f.get("imagenes") or []]
    trazas = [t for f in filas for t in f.get("trazabilidad") or []]
    ocr = [i.get("resultado_ocr") or {} for i in imagenes]
    nuevas = [r for r, t in zip(ocr, trazas) if not t.get("desde_cache")] if len(ocr) == len(trazas) else ocr
    tiempos = [float(r["tiempo_ocr_seg"]) for r in nuevas if isinstance(r.get("tiempo_ocr_seg"), (int, float))]
    regiones = [int(r["numero_regiones"]) for r in nuevas if isinstance(r.get("numero_regiones"), int)]
    lecturas = [int(r["lecturas_ocr_total"]) for r in nuevas if isinstance(r.get("lecturas_ocr_total"), int)]
    estados = Counter(str(i.get("estado_imagen")) for i in imagenes)
    lineas = [f"Carpetas: {len(filas)} · fotos: {len(imagenes)} · vídeos: "
              f"{sum(len(f.get('videos') or []) for f in filas)}",
              "Motor / dispositivo: " + ", ".join(f"{k} ×{v}" for k, v in Counter(
                  f"{r.get('motor')}/{r.get('dispositivo')}" for r in ocr if r.get("motor")).most_common(3)),
              "Estados: " + ", ".join(f"{k} ×{v}" for k, v in estados.most_common()),
              f"Desde caché: {sum(1 for t in trazas if t.get('desde_cache'))} de {len(trazas)}"]
    if tiempos:
        lineas.append(f"OCR por foto nueva: total {sum(tiempos)/60:.1f} min · mediana {statistics.median(tiempos):.2f} s"
                      f" · máximo {max(tiempos):.1f} s")
        lentas = sorted(((float(r.get("tiempo_ocr_seg") or 0), i.get("nombre") or "", r.get("numero_regiones"),
                          r.get("lecturas_ocr_total")) for i, r in zip(imagenes, ocr)), reverse=True)[:5]
        lineas.append("Más lentas: " + "; ".join(f"{n} {t:.1f}s ({g} regiones, {l} lecturas)" for t, n, g, l in lentas))
    if regiones:
        lineas.append(f"Regiones por foto: mediana {statistics.median(regiones)} · máximo {max(regiones)}")
    if lecturas:
        lineas.append(f"Lecturas del motor por foto: mediana {statistics.median(lecturas)} · total {sum(lecturas)}")
    etapas = datos.get("tiempos_etapas_seg") or {}
    if etapas:
        lineas.append("Etapas (s): " + ", ".join(f"{k} {v}" for k, v in sorted(etapas.items())))
    videos = [v for f in filas for v in f.get("videos") or []]
    if videos:
        lineas.append(f"Vídeos desde caché: {sum(1 for v in videos if v.get('desde_cache'))} de {len(videos)}")
    segundas = [((f.get("tablero_p42") or {}).get("segunda_pasada") or {}) for f in filas]
    if any(s.get("ejecutada") for s in segundas):
        lineas.append("Tablero 2.ª búsqueda: " + ", ".join(
            f"{s.get('modo', '?')} {s.get('examinadas', 0)} fotos" for s in segundas if s.get("ejecutada")))
    filtro = [f.get("filtro_visual") for f in filas if f.get("filtro_visual")]
    if filtro:
        lineas.append(f"Filtro visual: {sum(x.get('omitidas', 0) for x in filtro)} omitidas, "
                      f"{sum(x.get('rescatadas', 0) for x in filtro)} rescatadas")
    return lineas


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ruta = Path(argv[0]) if argv else Path(__file__).resolve().parent / "validacion_resultados.json"
    if not ruta.is_file():
        print(f"No encuentro {ruta}. Indica la ruta: medir_tiempos.py ruta\\validacion_resultados.json")
        return 1
    print("\n".join(resumir(json.loads(ruta.read_text(encoding="utf-8")))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
