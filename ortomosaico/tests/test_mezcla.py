"""La mezcla de imágenes superpuestas: manda la imagen más central y solo se mezcla en una franja angosta junto a la unión; y el recorte al lote."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, imagen
from src.lienzo import Compositor, hacer_marco, recorte_del_lote
from src.ubicacion import Foto


def _dos_fotos(tmp_path):
    """Dos imágenes lisas (50 y 200 de gris) que se superponen: la de 50 centrada en x=1000, la de 200 en x=1006."""
    a, b = tmp_path / "a.jpg", tmp_path / "b.jpg"
    imagen.escribir_jpg(a, np.full((60, 100, 3), 50, np.uint8), 95)
    imagen.escribir_jpg(b, np.full((60, 100, 3), 200, np.uint8), 95)
    return [Foto(a, 100, 60, 0, 0, 0.0, 10.0, este=1000.0, norte=2000.0, gsd=0.2), Foto(b, 100, 60, 0, 0, 0.0, 10.0, este=1006.0, norte=2000.0, gsd=0.2)]


def test_la_cobertura_es_la_union_de_las_imagenes(tmp_path):
    fotos = _dos_fotos(tmp_path)
    marco = hacer_marco(fotos, "alta")
    _, alfa = Compositor(fotos, marco).todo()
    # dos imágenes de 20 × 12 m, corridas 6 m: cubren 26 × 12 m
    area = (alfa > 0).sum() * marco.g**2
    assert 26 * 12 * 0.98 < area < 26 * 12 * 1.02


def test_en_la_superposicion_manda_una_sola_imagen_y_no_un_promedio(tmp_path):
    fotos = _dos_fotos(tmp_path)
    marco = hacer_marco(fotos, "alta")
    bgr, _ = Compositor(fotos, marco).todo()
    fila = int(round((marco.norte1 - 2000.0) / marco.g))
    # Cerca del centro de la primera imagen (x = 1001) manda la primera (50); cerca del centro de la segunda (x = 1005), la segunda (200)
    x1, x2 = int(round((1001 - marco.este0) / marco.g)), int(round((1005 - marco.este0) / marco.g))
    assert abs(int(bgr[fila, x1, 0]) - 50) <= 2
    assert abs(int(bgr[fila, x2, 0]) - 200) <= 2


def test_solo_hay_mezcla_en_una_franja_angosta_junto_a_la_union(tmp_path):
    fotos = _dos_fotos(tmp_path)
    marco = hacer_marco(fotos, "alta")
    bgr, _ = Compositor(fotos, marco).todo()
    fila = int(round((marco.norte1 - 2000.0) / marco.g))
    # La unión está a medio camino de los dos centros (x = 1003). Los píxeles que no son ni de una imagen ni de la otra (ni 50 ni 200) son pocos
    intermedios = ((bgr[fila, :, 0] > 55) & (bgr[fila, :, 0] < 195)).sum() * marco.g
    assert intermedios < 0.5                          # menos de medio metro de mezcla


def test_cada_punto_cubierto_tiene_color(tmp_path):
    fotos = _dos_fotos(tmp_path)
    marco = hacer_marco(fotos, "alta")
    bgr, alfa = Compositor(fotos, marco).todo()
    assert (bgr[alfa > 0].max(axis=1) > 0).all()


def _lote_en_el_centro():
    """Un lote de 6 × 4 m en el centro de las dos imágenes (que juntas miden 26 × 12 m)."""
    return np.array([[1000.0, 1998.0], [1006.0, 1998.0], [1006.0, 2002.0], [1000.0, 2002.0]])


def test_el_recorte_deja_el_lote_mas_su_franja(tmp_path):
    fotos = _dos_fotos(tmp_path)
    lote = _lote_en_el_centro()
    marco = hacer_marco(fotos, "alta", lote)
    sin = hacer_marco(fotos, "alta")
    assert marco.ancho * marco.g < sin.ancho * sin.g                      # el lienzo es más chico
    assert marco.ancho * marco.g <= 6 + 2 * config.RECORTE_BORDE_M + 0.1  # el lote más la franja a cada lado
    _, alfa = Compositor(fotos, marco, lote).todo()
    cubierto = (alfa > 0).sum() * marco.g**2
    # el lote (24 m²) más una franja de 5 m: entre eso y el rectángulo que lo rodea
    assert 24 + 4 * config.RECORTE_BORDE_M * 5 * 0.5 < cubierto <= (6 + 2 * config.RECORTE_BORDE_M) * (4 + 2 * config.RECORTE_BORDE_M) + 0.5


def test_el_recorte_no_deja_mosaico_lejos_del_lote_y_si_dentro(tmp_path):
    fotos = _dos_fotos(tmp_path)
    lote = np.array([[1000.0, 2003.0], [1002.0, 2003.0], [1002.0, 2005.0], [1000.0, 2005.0]])      # 2 × 2 m en el norte (las imágenes llegan hasta 1994)
    marco = hacer_marco(fotos, "alta")
    _, alfa = Compositor(fotos, marco, lote).todo()
    x = lambda este: int(round((este - marco.este0) / marco.g))
    y = lambda norte: int(round((marco.norte1 - norte) / marco.g))
    b = config.RECORTE_BORDE_M
    assert alfa[y(2004.0), x(1001.0)] > 0                                       # dentro del lote
    assert alfa[y(2004.0), x(1002.0 + b * 0.8)] > 0                             # dentro de la franja
    assert alfa[y(2004.0), x(1002.0 + b * 1.5)] == 0                            # más allá de la franja, aunque haya imagen
    assert alfa[y(2003.0 - b * 0.8), x(1001.0)] > 0
    assert alfa[y(2003.0 - b * 1.5), x(1001.0)] == 0


def test_un_lote_fuera_de_las_imagenes_no_recorta(tmp_path):
    fotos = _dos_fotos(tmp_path)
    lejos = np.array([[5000.0, 5000.0], [5010.0, 5000.0], [5010.0, 5010.0]])
    assert recorte_del_lote(fotos, lejos) is None
    assert recorte_del_lote(fotos, None) is None
    assert recorte_del_lote(fotos, _lote_en_el_centro()) is not None


def test_imagenes_de_pasadas_vecinas_no_se_mezclan_en_franjas_enteras(tmp_path):
    """Dos imágenes con el mismo centro en x y corridas 4 m en y (pasadas vecinas): no se mezclan en franjas enteras, manda siempre la más cercana a su centro."""
    a, b = tmp_path / "a.jpg", tmp_path / "b.jpg"
    imagen.escribir_jpg(a, np.full((60, 100, 3), 50, np.uint8), 95)
    imagen.escribir_jpg(b, np.full((60, 100, 3), 200, np.uint8), 95)
    fotos = [Foto(a, 100, 60, 0, 0, 0.0, 10.0, este=1000.0, norte=2000.0, gsd=0.2), Foto(b, 100, 60, 0, 0, 0.0, 10.0, este=1000.0, norte=2004.0, gsd=0.2)]
    marco = hacer_marco(fotos, "alta")
    bgr, _ = Compositor(fotos, marco).todo()
    x = int(round((1008.5 - marco.este0) / marco.g))
    y = int(round((marco.norte1 - 2001.0) / marco.g))        # más cerca del centro de la primera (a 1 m) que de la segunda (a 3 m)
    assert abs(int(bgr[y, x, 0]) - 50) <= 2
    y = int(round((marco.norte1 - 2003.0) / marco.g))        # y aquí, de la segunda
    assert abs(int(bgr[y, x, 0]) - 200) <= 2
