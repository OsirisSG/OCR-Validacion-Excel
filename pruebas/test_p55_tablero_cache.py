"""P55 · Regresión real del cliente (Analisis_Ex_v4): O/P/Q/R vacías en las 10 carpetas.

`leer_candidata` hacía `desde_cache += 1` sin `nonlocal`: en la SEGUNDA corrida sobre las mismas
fotos (lecturas en la caché P42) todo el paso del tablero fallaba con UnboundLocalError. Las
pruebas anteriores nunca corrían dos veces con caché y fotos con pista.
"""
from __future__ import annotations

import tablero_integracion as TI
from pruebas.test_p43_integracion_tablero import PISTA, LectorFalso, _caso, _fecha, _fotos, _ruta


def _escenario(tmp_path):
    caso = _caso(base=str(tmp_path))
    nombres = ["NACH/A.JPG", "NACH/B.JPG", "VOR/C.JPG"]
    for n in nombres:
        ruta = tmp_path / caso["nombre"] / "PHOTOS" / n
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(n.encode())
    campos = {**_fecha("2031-03-01"),
              "dashboard_engineering_level": {"valor": "03S", "confianza": .9, "origen": "estampa"}}
    guion = {_ruta(caso, n): {"pista": PISTA, "campos": campos} for n in nombres}
    return caso, _fotos(caso, nombres), guion


def test_segunda_corrida_con_cache_no_rompe_el_tablero(tmp_path):
    caso, fotos, guion = _escenario(tmp_path)
    cache = TI.CacheLecturasP42(tmp_path / "cache.sqlite3")
    resultados = []
    for _ in range(2):
        lector = LectorFalso(guion)
        resultados.append((TI.ejecutar_seguro(caso, fotos, TI.OpcionesTablero(activar=True),
                                               fabrica_lector=lambda: lector, cache=cache), lector))
    cache.cerrar()
    (primera, _), (segunda, lector2) = resultados
    assert primera["estado"] == segunda["estado"] == "procesado", segunda.get("motivo")
    assert segunda["cobertura"]["desde_cache"] > 0
    assert lector2.leidas == [], "la 2.ª corrida no vuelve a leer: sale de la caché"
    for campo in ("dashboard_date", "dashboard_engineering_level"):
        assert segunda["campos"][campo]["valor"] == primera["campos"][campo]["valor"] is not None


class CacheRota(TI.CacheLecturasP42):
    def obtener(self, huella, operacion):
        raise RuntimeError("caché corrupta")


def test_fallo_interno_con_cache_se_reintenta_sin_cache(tmp_path):
    caso, fotos, guion = _escenario(tmp_path)
    cache = CacheRota(tmp_path / "rota.sqlite3")
    resultado = TI.ejecutar_seguro(caso, fotos, TI.OpcionesTablero(activar=True),
                                   fabrica_lector=lambda: LectorFalso(guion), cache=cache)
    cache.cerrar()
    assert resultado["estado"] == "procesado"
    assert resultado["campos"]["dashboard_date"]["valor"] == "2031-03-01"
    assert any(a["codigo"] == "TABLERO_P42_REINTENTO_SIN_CACHE" for a in resultado["alertas"])


def test_ninguna_funcion_anidada_modifica_variables_externas_sin_nonlocal():
    """Detector estático del mismo tipo de fallo en todo el código de producción."""
    import ast
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    hallazgos = []
    for archivo in raiz.rglob("*.py"):
        if {"pruebas", ".git", "vendor", "parches"} & set(archivo.relative_to(raiz).parts):
            continue
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for externa in [n for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            asignadas = {t.id for n in ast.walk(externa) if isinstance(n, ast.Assign)
                         for t in n.targets if isinstance(t, ast.Name)}
            for interna in [n for n in ast.iter_child_nodes(externa)
                            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                declaradas = {x for n in ast.walk(interna) if isinstance(n, (ast.Nonlocal, ast.Global))
                              for x in n.names}
                propias = ({t.id for n in ast.walk(interna) if isinstance(n, ast.Assign)
                            for t in n.targets if isinstance(t, ast.Name)}
                           | {a.arg for a in interna.args.args})
                for n in ast.walk(interna):
                    if (isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name)
                            and n.target.id in asignadas and n.target.id not in declaradas | propias):
                        hallazgos.append(f"{archivo.name}:{n.lineno} {interna.name}() {n.target.id} +=")
    assert not hallazgos, hallazgos
