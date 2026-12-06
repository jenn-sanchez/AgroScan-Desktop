"""Rutas que siguen el relieve: la altura del registro es sobre el despegue y no sirve como altura sobre el suelo; se usa `agl_m` del evento `inicio`."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import vuelo_sintetico as vs
from src.entrada import leer_entrada
from src.errores import ErrorOrtomosaico
from src.registro import leer_agl
from src.ubicacion import ubicar


def test_leer_agl_lee_el_evento_inicio(tmp_path):
    f = tmp_path / "eventos.jsonl"
    f.write_text('{"t_ms":1,"evento":"inicio","waypoints":8,"agl_m":40.0,"suelo_despegue_m":1520.5}\n{"t_ms":2,"evento":"marca"}\n', encoding="utf-8")
    assert leer_agl(f) == 40.0


@pytest.mark.parametrize("texto", [
    '{"t_ms":1,"evento":"inicio","waypoints":8}\n',                       # ruta de altura fija: no trae agl_m
    '{"t_ms":1,"evento":"inicio","agl_m":null}\n',
    '{"t_ms":1,"evento":"inicio","agl_m":0}\n',
    'no es json "inicio"\n',
    "",
])
def test_leer_agl_sin_dato_devuelve_none(tmp_path, texto):
    f = tmp_path / "eventos.jsonl"
    f.write_text(texto, encoding="utf-8")
    assert leer_agl(f) is None


def test_leer_agl_de_un_archivo_que_no_existe(tmp_path):
    assert leer_agl(tmp_path / "no_esta.jsonl") is None


def test_un_lote_mas_bajo_que_el_despegue_sin_agl_pierde_todas_las_imagenes(tmp_path):
    """Sin `agl_m`, un lote 24 m más abajo del despegue deja `alt_m` en ~1 m y se descartan todas las imágenes por «muy poca altura»."""
    v = vs.crear(tmp_path / "a", alt_registro_m=1.0)
    with pytest.raises(ErrorOrtomosaico):
        ubicar(leer_entrada(v.entrada))


def test_con_agl_se_usa_la_altura_sobre_el_suelo_aunque_el_registro_diga_otra_cosa(tmp_path):
    v = vs.crear(tmp_path / "b", alt_registro_m=1.0, agl_en_inicio=vs.ALTURA + vs.COPA)
    u = ubicar(leer_entrada(v.entrada))
    assert len(u.fotos) == len(v.verdad) and not u.descartadas
    assert float(np.median([f.altura_m for f in u.fotos])) == pytest.approx(vs.ALTURA, abs=1e-6)       # agl menos la copa


def test_sin_agl_se_sigue_usando_la_altura_del_registro(tmp_path):
    v = vs.crear(tmp_path / "c")
    u = ubicar(leer_entrada(v.entrada))
    assert float(np.median([f.altura_m for f in u.fotos])) == pytest.approx(vs.ALTURA, abs=1e-6)
