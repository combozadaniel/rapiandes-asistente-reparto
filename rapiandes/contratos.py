"""
Contratos de datos compartidos del proyecto RapiAndes.

Todos los modulos usan estos formatos para pasarse informacion.
Duenio: P1. Cualquier cambio se avisa en el grupo ANTES de subirlo.
"""
from typing import Literal, TypedDict

# ================================================================
# TIPOS BASICOS
# ================================================================
Fuente = Literal["ficha", "geocode", "interseccion"]
TipoComida = Literal["caliente", "fria", "helada"]
Vehiculo = Literal["moto", "bicicleta"]


# ================================================================
# LUGAR - lo produce P2 (lugares.py / geocodificacion.py)
# ================================================================
class Lugar(TypedDict):
    nombre: str
    lat: float
    lon: float
    parroquia: str | None   # None si no viene de una ficha
    fuente: Fuente          # "ficha" | "geocode" | "interseccion"


# ================================================================
# PEDIDO - lo producen el Few Shot (P4) y la comanda (P3)
#          lo consume rutas.py (P1)
# ================================================================
class Pedido(TypedDict):
    codigo: str             # ej. "RA-2041"
    recogida: Lugar         # restaurante
    entrega: Lugar          # direccion del cliente
    tipo: TipoComida
    preparacion_min: int    # 0 si no se indica (decision de la GUIA)


# ================================================================
# RESULTADO DE LA RUTA - lo devuelve rutas.py (P1) como texto JSON
# Los nodos del grafo NO van aqui: se guardan en rutas.ULTIMA_RUTA
# ================================================================
class EntregaResultado(TypedDict):
    codigo: str
    minuto: float           # minuto de entrega contado desde hora_inicio
    limite: int             # tiempo maximo de su tipo (min)
    cumple: bool            # entregado dentro del limite desde la recogida


class ResultadoRuta(TypedDict):
    orden: list[str]        # ["R1: Recoger RA-2041 en Los Motes De La Cordero", "E1: Entregar RA-2041 en ...", ...]
    km: float
    minutos: float
    entregas: list[EntregaResultado]
    pago_usd: float
    advertencias: list[str] # ej. pedido que no cumple su tiempo maximo


# ================================================================
# CONSTANTES DE LA POLITICA (01_Politicas_Plataforma_RapiAndes.txt)
# ================================================================
PARROQUIAS_COBERTURA = {"Mariscal Sucre", "Iñaquito", "Belisario Quevedo", "Rumipamba"}  # seccion 2
CAPACIDAD_MOCHILA = {"moto": 3, "bicicleta": 2}                                           # seccion 3
TIEMPO_MAXIMO_MIN = {"caliente": 30, "fria": 45, "helada": 20}                            # seccion 5
MINUTOS_POR_PARADA = 3                                                                     # seccion 7


# ================================================================
# ESCENARIO DE PRUEBA (Enunciado, seccion 5)
# Restaurantes: coordenadas de las fichas.
# Entregas y origen: interseccion de calles en el grafo (nodo OSM indicado).
# ================================================================
ESCENARIO_ORIGEN: Lugar = {
    "nombre": "Plaza Foch (Reina Victoria y Mariscal Foch)",
    "lat": -0.2028979, "lon": -78.4910542,          # nodo 4679496590
    "parroquia": None, "fuente": "interseccion",
}
ESCENARIO_VEHICULO: Vehiculo = "moto"
ESCENARIO_HORA_INICIO = "12:45"

ESCENARIO_PEDIDOS: list[Pedido] = [
    {
        "codigo": "RA-2041",
        "recogida": {"nombre": "Los Motes De La Cordero", "lat": -0.200654, "lon": -78.492491,
                     "parroquia": "Mariscal Sucre", "fuente": "ficha"},
        "entrega": {"nombre": "Av. Amazonas y Av. Colon", "lat": -0.2002464, "lon": -78.4909987,
                    "parroquia": None, "fuente": "interseccion"},        # nodo 264270346
        "tipo": "caliente", "preparacion_min": 12,                       # dato de la comanda
    },
    {
        "codigo": "RA-2042",
        "recogida": {"nombre": "Pizza Planet", "lat": -0.207944, "lon": -78.491485,
                     "parroquia": "Mariscal Sucre", "fuente": "ficha"},
        "entrega": {"nombre": "Av. 6 de Diciembre y Av. Eloy Alfaro", "lat": -0.1868714, "lon": -78.479608,
                    "parroquia": None, "fuente": "interseccion"},        # nodo 2817313594
        "tipo": "caliente", "preparacion_min": 0,                        # tipo deducido (pizza)
    },
    {
        "codigo": "RA-2043",
        "recogida": {"nombre": "Crepes & Waffles", "lat": -0.197866, "lon": -78.488435,
                     "parroquia": "Mariscal Sucre", "fuente": "ficha"},
        "entrega": {"nombre": "Av. Republica de El Salvador y Portugal", "lat": -0.1817404, "lon": -78.4802095,
                    "parroquia": None, "fuente": "interseccion"},        # nodo 264968246
        "tipo": "helada", "preparacion_min": 0,                          # postre helado (enunciado)
    },
    {
        "codigo": "RA-2044",
        "recogida": {"nombre": "El Hornero", "lat": -0.202216, "lon": -78.494401,
                     "parroquia": "Mariscal Sucre", "fuente": "ficha"},
        "entrega": {"nombre": "Av. Shyris y Naciones Unidas", "lat": -0.1768358, "lon": -78.4809463,
                    "parroquia": None, "fuente": "interseccion"},        # nodo 267187127
        "tipo": "caliente", "preparacion_min": 0,                        # tipo deducido
    },
    {
        "codigo": "RA-2045",
        "recogida": {"nombre": "Los Ceviches De La 10", "lat": -0.204025, "lon": -78.498139,
                     "parroquia": "Mariscal Sucre", "fuente": "ficha"},
        "entrega": {"nombre": "Av. Orellana y Av. 12 de Octubre", "lat": -0.202348, "lon": -78.4811752,
                    "parroquia": None, "fuente": "interseccion"},        # nodo 2483734989 (redondel Plaza Abraham Lincoln)
        "tipo": "fria", "preparacion_min": 0,                            # tipo deducido (ceviche)
    },
]


if __name__ == "__main__":
    print(f"Origen: {ESCENARIO_ORIGEN['nombre']}")
    for p in ESCENARIO_PEDIDOS:
        print(f"  {p['codigo']}: {p['recogida']['nombre']} -> {p['entrega']['nombre']} "
              f"({p['tipo']}, listo en {p['preparacion_min']} min)")
