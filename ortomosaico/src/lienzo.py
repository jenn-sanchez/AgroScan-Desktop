"""El lienzo del mosaico: una cuadrícula de píxeles en metros (UTM, norte arriba) y la mezcla de las imágenes sobre ella.

Cada imagen se apoya plana sobre el terreno (cámara mirando al suelo): su centro va donde estaba el dron, girada según su rumbo y
escalada según su altura. El peso de cada imagen baja hacia su borde; en cada punto manda la imagen que lo ve más de frente (la de mayor peso) y
solo en una franja angosta junto a la unión con la vecina se mezclan las dos. Así no hay dos vistas del mismo punto encimadas (hojas dobles).
"""
import math
from collections import OrderedDict
from dataclasses import dataclass

import cv2
import numpy as np

from src import imagen
from src import config
from src.errores import ErrorOrtomosaico
from src.ubicacion import Foto


@dataclass
class Marco:
    """Dónde cae el lienzo: la esquina noroeste en UTM, el tamaño de cada píxel en metros y cuántos píxeles tiene."""
    este0: float
    norte1: float
    g: float
    ancho: int
    alto: int

    def con_resolucion(self, g: float) -> "Marco":
        return Marco(self.este0, self.norte1, g, max(1, math.ceil(self.ancho * self.g / g)), max(1, math.ceil(self.alto * self.g / g)))

    @property
    def este1(self) -> float:
        return self.este0 + self.ancho * self.g

    @property
    def norte0(self) -> float:
        return self.norte1 - self.alto * self.g

    def a_pixel(self, este, norte):
        return (np.asarray(este) - self.este0) / self.g, (self.norte1 - np.asarray(norte)) / self.g


def matriz(foto: Foto, marco: Marco) -> np.ndarray:
    """Transformación 2×3 de un píxel de la imagen (u derecha, v abajo) a un píxel del lienzo.

    Con rumbo 0 (mirando al norte) la imagen queda como está: arriba es norte, derecha es este. Con rumbo 90° (mirando al este) lo que
    queda arriba en la imagen está al este: la imagen se gira hacia la derecha tanto como giró el dron.
    """
    k = foto.gsd / marco.g
    c, s = math.cos(foto.yaw_rad), math.sin(foto.yaw_rad)
    cu, cv = (foto.ancho - 1) / 2, (foto.alto - 1) / 2
    cx, cy = marco.a_pixel(foto.este, foto.norte)
    return np.array([
        [k * c, -k * s, cx - k * (cu * c - cv * s)],
        [k * s, k * c, cy - k * (cu * s + cv * c)],
    ])


def _esquinas(foto: Foto, marco: Marco) -> np.ndarray:
    m = matriz(foto, marco)
    pts = np.array([[0, 0, 1], [foto.ancho - 1, 0, 1], [foto.ancho - 1, foto.alto - 1, 1], [0, foto.alto - 1, 1]], dtype=float)
    return pts @ m.T


def _esquinas_m(foto: Foto) -> list:
    """Las cuatro esquinas del terreno que cubre la imagen, en metros UTM (este, norte)."""
    mitad_x, mitad_y = foto.gsd * (foto.ancho - 1) / 2, foto.gsd * (foto.alto - 1) / 2
    c, s = math.cos(foto.yaw_rad), math.sin(foto.yaw_rad)
    # (derecha, arriba) en la imagen → este = derecha·cos + arriba·sen ; norte = −derecha·sen + arriba·cos
    return [(foto.este + r * c + u * s, foto.norte - r * s + u * c)
            for r, u in ((-mitad_x, mitad_y), (mitad_x, mitad_y), (mitad_x, -mitad_y), (-mitad_x, -mitad_y))]


def recorte_del_lote(fotos: list, lote_utm) -> np.ndarray | None:
    """El contorno del lote (este, norte) con el que recortar el mosaico, o None si no se conoce o no toca lo que cubren las imágenes."""
    if lote_utm is None or len(lote_utm) < 3:
        return None
    esquinas = np.array([p for f in fotos for p in _esquinas_m(f)])
    b = config.RECORTE_BORDE_M
    # Lo que queda de lienzo es el cruce entre lo que cubren las imágenes y el lote más su franja: si es una rendija, no se recorta (y el mosaico dirá cuánto del lote cubre)
    ancho = min(esquinas[:, 0].max(), lote_utm[:, 0].max() + b) - max(esquinas[:, 0].min(), lote_utm[:, 0].min() - b)
    alto = min(esquinas[:, 1].max(), lote_utm[:, 1].max() + b) - max(esquinas[:, 1].min(), lote_utm[:, 1].min() - b)
    if ancho < config.RECORTE_MIN_LADO_M or alto < config.RECORTE_MIN_LADO_M:
        return None
    return np.asarray(lote_utm, float)


def hacer_marco(fotos: list, calidad: str, recorte=None) -> Marco:
    """El lienzo que cubre todas las imágenes, con el tamaño de píxel que pide la [calidad] (y que no pase de MAX_PIXELES).

    Con [recorte] (el contorno del lote) el lienzo no pasa de ese contorno más RECORTE_BORDE_M: no se arma lo que las imágenes ven de más."""
    esquinas = [p for f in fotos for p in _esquinas_m(f)]
    este, norte = [p[0] for p in esquinas], [p[1] for p in esquinas]
    e0, e1 = min(este) - config.MARGEN_M, max(este) + config.MARGEN_M
    n0, n1 = min(norte) - config.MARGEN_M, max(norte) + config.MARGEN_M
    if recorte is not None:
        b = config.RECORTE_BORDE_M
        e0, e1 = max(e0, float(recorte[:, 0].min()) - b), min(e1, float(recorte[:, 0].max()) + b)
        n0, n1 = max(n0, float(recorte[:, 1].min()) - b), min(n1, float(recorte[:, 1].max()) + b)
    nativo = float(np.median([f.gsd for f in fotos]))
    g = nativo * config.FACTOR_RESOLUCION[calidad]
    g = max(g, math.sqrt((e1 - e0) * (n1 - n0) / config.MAX_PIXELES[calidad]))
    marco = Marco(e0, n1, g, math.ceil((e1 - e0) / g), math.ceil((n1 - n0) / g))
    if marco.ancho < 2 or marco.alto < 2:
        raise ErrorOrtomosaico("Las imágenes quedaron todas en el mismo punto: no hay terreno que armar. Revisa el registro de vuelo.")
    return marco


class _Cache:
    """Imágenes ya leídas y reducidas a la resolución del lienzo (leer un JPG grande cuesta más que mezclarlo)."""

    def __init__(self, marco: Marco, max_bytes: int = 700_000_000):
        self.marco, self.max_bytes, self.bytes = marco, max_bytes, 0
        self._d: OrderedDict = OrderedDict()
        self._pesos: dict = {}

    def get(self, foto: Foto):
        """(imagen BGR reducida, transformación de esa imagen hacia el lienzo, peso de cada píxel)."""
        if foto.ruta not in self._d:
            img = imagen.leer(foto.ruta, cv2.IMREAD_COLOR)
            if img is None:
                raise ErrorOrtomosaico(f"No se pudo leer la imagen {foto.ruta.name}: está dañada o no es un JPG. Vuelve a preprocesar su video.")
            k = foto.gsd / self.marco.g
            if k < 0.5:     # reducir antes de girar: mezclar una imagen enorme en un lienzo pequeño es lento y sale con dientes de sierra
                r = max(k, 0.05)
                img = cv2.resize(img, (max(2, round(foto.ancho * r)), max(2, round(foto.alto * r))), interpolation=cv2.INTER_AREA)
            self._d[foto.ruta] = img
            self.bytes += img.nbytes
            while self.bytes > self.max_bytes and len(self._d) > 1:
                _, viejo = self._d.popitem(last=False)
                self.bytes -= viejo.nbytes
        self._d.move_to_end(foto.ruta)
        img = self._d[foto.ruta]
        # La posición es de cada foto (no de su archivo): se calcula siempre, es barato
        sx, sy = img.shape[1] / foto.ancho, img.shape[0] / foto.alto
        m = matriz(foto, self.marco) @ np.array([[1 / sx, 0, 0], [0, 1 / sy, 0], [0, 0, 1]])
        return img, m, self._peso(img.shape[:2])

    def _peso(self, tam) -> np.ndarray:
        if tam not in self._pesos:
            h, w = tam
            v, u = np.mgrid[0:h, 0:w].astype(np.float32)
            # Distancia al centro (euclidiana): siempre hay una imagen más cercana, así la mezcla queda solo en la unión con la vecina.
            # La que manda es la que ve el punto con menos ángulo, que es también la de menos paralaje. 1 en el centro, bajando hacia las esquinas (ver Compositor.region).
            radio = np.hypot(u - (w - 1) / 2, v - (h - 1) / 2) / max(np.hypot((w - 1) / 2, (h - 1) / 2), 1)
            self._pesos[tam] = np.maximum(1.0 - radio, 0.02)
        return self._pesos[tam]


class Compositor:
    """Arma el mosaico por pedazos: así un lote grande no necesita tener el lienzo entero en memoria."""

    def __init__(self, fotos: list, marco: Marco, recorte=None):
        """[recorte]: el contorno del lote (este, norte); fuera de él más RECORTE_BORDE_M no hay mosaico (alfa 0). None = sin recorte."""
        self.marco = marco
        self.recorte = recorte
        self.fotos = fotos
        self.cache = _Cache(marco)
        self.cajas = []
        for f in fotos:
            e = _esquinas(f, marco)
            self.cajas.append((math.floor(e[:, 0].min()), math.floor(e[:, 1].min()), math.ceil(e[:, 0].max()) + 1, math.ceil(e[:, 1].max()) + 1))

    def _dentro_del_recorte(self, x0: int, y0: int, ancho: int, alto: int) -> np.ndarray:
        """1 donde el píxel está dentro del contorno del lote o a menos de RECORTE_BORDE_M de él."""
        px, py = self.marco.a_pixel(self.recorte[:, 0], self.recorte[:, 1])
        pts = np.round(np.column_stack([px - x0, py - y0]) * 16).astype(np.int32)
        m = np.zeros((alto, ancho), np.uint8)
        cv2.fillPoly(m, [pts], 1, lineType=cv2.LINE_8, shift=4)
        grosor = min(32000, int(round(2 * config.RECORTE_BORDE_M / self.marco.g)))
        if grosor >= 1:     # una línea gruesa a lo largo del contorno es la franja de afuera (con las puntas y esquinas redondeadas)
            cv2.polylines(m, [pts], True, 1, thickness=grosor, lineType=cv2.LINE_8, shift=4)
        return m

    def region(self, x0: int, y0: int, ancho: int, alto: int) -> tuple[np.ndarray, np.ndarray]:
        """El rectángulo del lienzo que empieza en el píxel (x0, y0): (BGR uint8, alfa uint8: 255 donde hay imagen).

        Puede salirse del lienzo: lo de afuera queda sin imagen.
        """
        trozos = []
        for foto, (bx0, by0, bx1, by1) in zip(self.fotos, self.cajas):
            rx0, rx1 = max(bx0, x0), min(bx1, x0 + ancho)
            ry0, ry1 = max(by0, y0), min(by1, y0 + alto)
            if rx0 < rx1 and ry0 < ry1:
                trozos.append((foto, rx0, ry0, rx1, ry1))

        def peso_de(foto, rx0, ry0, rx1, ry1):
            """(peso de cada píxel de la imagen sobre el rectángulo, imagen y transformación) ya apoyados en el lienzo."""
            img, m, peso = self.cache.get(foto)
            local = m.copy()
            local[0, 2] -= rx0
            local[1, 2] -= ry0
            tam = (rx1 - rx0, ry1 - ry0)
            return img, local, tam, cv2.warpAffine(peso, local, tam, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

        # Primera pasada: el mayor peso de las imágenes que cubren cada píxel (quién lo ve más de frente, y cuánta imagen hay allí)
        mejor = np.zeros((alto, ancho), np.float32)
        for t in trozos:
            _, _, _, p = peso_de(*t)
            ra, rb, ca, cb = t[2] - y0, t[4] - y0, t[1] - x0, t[3] - x0
            np.maximum(mejor[ra:rb, ca:cb], p, out=mejor[ra:rb, ca:cb])

        # Segunda: cada imagen aporta donde su peso está a menos de MEZCLA_ANCHO del mejor. Con la ganadora siempre en 1, nunca queda un punto cubierto sin color
        acc = np.zeros((alto, ancho, 3), np.float32)
        suma = np.zeros((alto, ancho), np.float32)
        for t in trozos:
            img, local, tam, p = peso_de(*t)
            ra, rb, ca, cb = t[2] - y0, t[4] - y0, t[1] - x0, t[3] - x0
            w = np.clip(1.0 - (mejor[ra:rb, ca:cb] - p) / config.MEZCLA_ANCHO, 0.0, 1.0)
            w[p <= 0.01] = 0.0
            if not w.any():
                continue
            # Bicúbica (no bilineal): con giro y escala casi 1 la bilineal suaviza todo el mosaico; la bicúbica conserva el detalle del cuadro
            color = cv2.warpAffine(img, local, tam, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0).astype(np.float32)
            acc[ra:rb, ca:cb] += color * w[..., None]
            suma[ra:rb, ca:cb] += w
        hay = mejor > 0.01
        if self.recorte is not None:
            hay &= self._dentro_del_recorte(x0, y0, ancho, alto) > 0
        bgr = np.zeros_like(acc)
        bgr[hay] = acc[hay] / suma[hay][:, None]
        return np.clip(bgr + 0.5, 0, 255).astype(np.uint8), (hay * 255).astype(np.uint8)

    def banda(self, y0: int, alto: int) -> tuple[np.ndarray, np.ndarray]:
        """Las filas [y0, y0+alto) del lienzo, de ancho completo."""
        return self.region(0, y0, self.marco.ancho, min(alto, self.marco.alto - y0))

    def todo(self) -> tuple[np.ndarray, np.ndarray]:
        return self.banda(0, self.marco.alto)
