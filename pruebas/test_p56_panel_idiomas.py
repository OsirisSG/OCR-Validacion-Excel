"""P56 · El formulario de dudas en inglés y alemán: todo texto que manda el servidor tiene traducción,
los dos idiomas tienen las mismas claves y el formulario abre en el idioma de la corrida."""
from __future__ import annotations

import json
import re

import panel_confirmacion as pc
from utilidades import dudas_y_opciones as DO


def _diccionario() -> dict:
    m = re.search(r'<script type="application/json" id="i18n-dudas">(.*?)</script>', pc.PAGINA, re.S)
    assert m, "falta el diccionario del formulario"
    return json.loads(m.group(1))


def test_la_pagina_trae_selector_y_traductor():
    html = pc.PAGINA
    for pieza in ('class="idiomas"', 'data-lang="en"', 'data-lang="de"', "dudas_idioma", "get('lang')",
                  "function T(", "data-traducir>Otro texto", "NO_TRADUCIR_ATRIB", "'alt'"):
        assert pieza in html, pieza
    # el buscador es un <input>: su placeholder también se traduce
    atrib = re.search(r"const NO_TRADUCIR_ATRIB = '([^']*)'", html).group(1)
    assert "input" not in atrib and "textarea" not in atrib
    # en español no cambia nada: el traductor sólo actúa con EN/DE
    assert "if (IDIOMA === 'es' || texto == null) return texto;" in html


def test_ingles_y_aleman_tienen_las_mismas_claves_y_sin_tuteo():
    d = _diccionario()
    assert set(d["en"]) == set(d["de"])
    assert all(v.strip() for v in [*d["en"].values(), *d["de"].values()])
    tuteo = [v for v in d["de"].values() if re.search(r"\b(du|dich|dir|dein\w*)\b", v)]
    assert not tuteo, tuteo
    for p in d["patrones"]:
        assert p["en"] and p["de"] and "\\" not in p["re"]
        re.compile(p["re"])


def test_textos_del_servidor_cubiertos():
    d = _diccionario()["en"]
    faltan = []
    for pieza in DO.PIEZAS.values():
        faltan += [t for t in pieza.split(" · ") if t not in d]
    for lugares in DO.DONDE_BUSCAR.values():
        faltan += [t for t in lugares if t not in d]
    for codigo in (*DO.FUENTES, *DO.MOTIVOS, *DO.PRIORIDAD):
        legible = codigo.replace("_", " ")
        if legible not in d:
            faltan.append(legible)
    assert not faltan, faltan


def test_el_formulario_abre_en_el_idioma_de_la_corrida(tmp_path, monkeypatch):
    from utilidades import abrir_panel as ap

    class _Reloj:                                    # sin esperar los 3 s del navegador
        def __init__(self, _s, f):
            self.f = f

        def start(self):
            self.f()
    monkeypatch.setattr(ap.threading, "Timer", _Reloj)
    libro, val = tmp_path / "l.xlsx", tmp_path / "v.json"
    libro.write_bytes(b"x"); val.write_text("{}")
    for idioma, sufijo in (("de", "/?lang=de"), ("en", "/?lang=en"), ("es", ""), (None, "")):
        abiertas = []
        r = ap.abrir_panel_dudas(libro, val, {}, lanzar=lambda _o: None, abrir_navegador=abiertas.append, idioma=idioma)
        assert r["abierto"] and abiertas == [r["url"] + sufijo]
