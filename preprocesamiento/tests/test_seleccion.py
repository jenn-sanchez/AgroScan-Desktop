import unittest

from src import config
from src.seleccion import seleccionar_frames


def _pasos(avance_por_paso, cantidad):
    """Un dron que avanza `avance_por_paso` % del cuadro por cada paso de medición, sin desviarse."""
    paso = config.PASO_MEDICION_FRAMES
    return [
        {"frame": (i + 1) * paso, "confiable": True, "dx": 0.0, "dy": avance_por_paso, "angulo": 0.0, "puntos": 100}
        for i in range(cantidad)
    ]


def _avances(elegidos, avance_por_paso):
    """Cuánto avanza el dron (en % del cuadro) entre cada par de frames elegidos consecutivos."""
    posicion = [e["frame"] / config.PASO_MEDICION_FRAMES * avance_por_paso for e in sorted(elegidos, key=lambda e: e["frame"])]
    return [b - a for a, b in zip(posicion, posicion[1:])]


class TestSeleccionDeFrames(unittest.TestCase):

    def test_sin_pedir_nada_se_usa_el_solape_por_defecto(self):
        pasos = _pasos(10.0, 40)
        self.assertEqual(seleccionar_frames(pasos), seleccionar_frames(pasos, config.SOLAPE_FRONTAL_MINIMO_PCT))

    def test_con_75_las_imagenes_consecutivas_comparten_al_menos_75(self):
        avances = _avances(seleccionar_frames(_pasos(10.0, 40)), 10.0)
        self.assertTrue(avances)
        self.assertLessEqual(max(avances), 25.0 + 1e-9)

    def test_un_solape_mayor_da_mas_imagenes(self):
        pocos = seleccionar_frames(_pasos(4.0, 80), 75)
        muchos = seleccionar_frames(_pasos(4.0, 80), 90)
        self.assertGreater(len(muchos), len(pocos))
        self.assertLessEqual(max(_avances(muchos, 4.0)), 10.0 + 1e-9)

    def test_si_un_solo_paso_avanza_mas_de_lo_permitido_se_reparte(self):
        # Con 16 % por paso, 90 % de solape (10 % de avance) no se puede cumplir tomando solo un cuadro por paso
        for solape in (90, 95):
            elegidos = seleccionar_frames(_pasos(16.0, 30), solape)
            # 1 % de margen: los cuadros intermedios caen en un número entero de frame
            self.assertLessEqual(max(_avances(elegidos, 16.0)), 100 - solape + 1.0, f"solape {solape}")

    def test_sin_repartir_el_caso_normal_no_cambia(self):
        # 16 % por paso con 75 % de solape (25 % de avance): un cuadro por paso
        elegidos = seleccionar_frames(_pasos(16.0, 30), 75)
        self.assertEqual({round(a, 6) for a in _avances(elegidos, 16.0)}, {16.0})

    def test_un_solape_fuera_de_rango_se_rechaza(self):
        for solape in (0, 100, -5, 120):
            with self.assertRaises(ValueError):
                seleccionar_frames(_pasos(10.0, 5), solape)


if __name__ == "__main__":
    unittest.main()
