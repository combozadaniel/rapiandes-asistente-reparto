"""
geocodificacion.py - Direcciones y cobertura (P2)
Convierte una direccion en un Lugar del mapa, con cache y respaldo por interseccion de calles.
"""
import json
import math
import re
import unicodedata

import osmnx as ox
from langchain.tools import tool

from rapiandes.config import RAIZ
from rapiandes.contratos import Lugar, PARROQUIAS_COBERTURA

# osmnx, por defecto, guarda su propia cache de respuestas en ./cache; esa carpeta
# es la nuestra y ahi vive geocode.json, asi que se desactiva.
ox.settings.use_cache = False

# ---------------- Rutas y constantes ----------------
RUTA_CACHE = RAIZ / "cache" / "geocode.json"
MAX_METROS_AL_GRAFO = 300   # mismo umbral que usa rutas.py para validar cobertura
MAX_METROS_INTERSECCION = 150   # dos calles sin nodo comun (rotondas) se aceptan si estan cerca

# El grafo se toma una sola vez, cuando se necesita
_grafo = None
_indice_calles = None


# ================================================================
# GRAFO
# ================================================================
def grafo():
    """Devuelve el grafo de calles que ya carga rutas.py: uno solo en memoria.

    El import va dentro de la funcion a proposito: si rutas.py importa
    en_cobertura() desde este modulo, un import en la cabecera haria un ciclo.
    """
    global _grafo
    if _grafo is None:
        from rapiandes.rutas import G
        _grafo = G
        print(f"Grafo reutilizado de rutas.py: {len(_grafo.nodes)} nodos, {len(_grafo.edges)} tramos")
    return _grafo


def nodo_cercano(lugar: Lugar):
    """Devuelve el nodo del grafo mas cercano al lugar y la distancia en metros."""
    nodo, metros = ox.distance.nearest_nodes(
        grafo(), X=lugar["lon"], Y=lugar["lat"], return_dist=True
    )
    return nodo, metros


# ================================================================
# CACHE (cache/geocode.json, si se sube al repositorio)
# ================================================================
def normalizar_direccion(texto: str) -> str:
    """Minusculas y sin tildes ni signos: la direccion queda como llave de la cache."""
    texto = str(texto).lower()
    # Los apostrofos y comillas se quitan antes de descomponer las tildes
    for simbolo in ["´", "'", "’", "`", '"']:
        texto = texto.replace(simbolo, " ")
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    for abreviatura in ["n.", "av.", "av ", "avenida "]:
        texto = texto.replace(abreviatura, " ")
    texto = re.sub(r"[^a-z0-9 ]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def cargar_cache() -> dict:
    """Lee la cache de direcciones ya resueltas (vacia si todavia no existe)."""
    if not RUTA_CACHE.exists():
        return {}
    return json.loads(RUTA_CACHE.read_text(encoding="utf-8"))


def guardar_cache(cache: dict):
    """Escribe la cache ordenada, para que el diff de git sea legible."""
    RUTA_CACHE.parent.mkdir(parents=True, exist_ok=True)
    RUTA_CACHE.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def sembrar_cache_escenario() -> int:
    """Copia a la cache los lugares del escenario de prueba, para que la demo no dependa de internet."""
    from rapiandes.contratos import ESCENARIO_ORIGEN, ESCENARIO_PEDIDOS

    cache = cargar_cache()
    lugares = [ESCENARIO_ORIGEN]
    lugares += [p["recogida"] for p in ESCENARIO_PEDIDOS]
    lugares += [p["entrega"] for p in ESCENARIO_PEDIDOS]

    nuevos = 0
    for lugar in lugares:
        llave = normalizar_direccion(lugar["nombre"])
        if llave not in cache:
            cache[llave] = dict(lugar)
            nuevos += 1
    guardar_cache(cache)
    return nuevos


# ================================================================
# INTERSECCION DE CALLES (respaldo cuando Nominatim falla)
# ================================================================
PALABRAS_GENERICAS = {
    "calle", "avenida", "av", "de", "del", "la", "las", "los", "el",
    "y", "sn", "sin", "n", "s", "piso",
}


def palabras_de_calle(texto: str) -> list:
    """Las palabras que identifican la calle, sin genericos ni conectores."""
    palabras = []
    for palabra in normalizar_direccion(texto).split():
        if palabra in PALABRAS_GENERICAS:
            continue
        if len(palabra) >= 3 or palabra.isdigit():
            palabras.append(palabra)
    return palabras


def indice_calles() -> list:
    """Indexa el grafo por nombre de calle: [(palabras, {nodos...}), ...]."""
    global _indice_calles
    if _indice_calles is None:
        indice = {}
        for nodo_a, nodo_b, datos in grafo().edges(data=True):
            nombre = datos.get("name") or datos.get("name:en")
            for calle in (nombre if isinstance(nombre, list) else [nombre]):
                if not calle:
                    continue
                clave = frozenset(palabras_de_calle(calle))
                if clave:
                    indice.setdefault(clave, set()).update([nodo_a, nodo_b])
        _indice_calles = list(indice.items())
    return _indice_calles


def nodos_de_calle(texto_calle: str) -> set:
    """Nodos de las calles cuyas palabras incluyen TODAS las que se buscaron.
    Exigir todas evita que 'Calle Que No Existe' termine apuntando a cualquier calle."""
    buscadas = set(palabras_de_calle(texto_calle))
    nodos = set()
    if not buscadas:
        return nodos
    for palabras, nodos_calle in indice_calles():
        if buscadas <= palabras:
            nodos.update(nodos_calle)
    return nodos


def centro_de_nodos(nodos: set):
    """Promedio de las coordenadas de un grupo de nodos."""
    lats = [grafo().nodes[n]["y"] for n in nodos]
    lons = [grafo().nodes[n]["x"] for n in nodos]
    return sum(lats) / len(lats), sum(lons) / len(lons)


def par_mas_cercano(nodos_a: set, nodos_b: set):
    """El par de nodos (uno de cada calle) mas cercano, para rotondas sin nodo compartido."""
    mejor_a, mejor_b, menor = None, None, float("inf")
    for nodo_a in nodos_a:
        lat_a, lon_a = grafo().nodes[nodo_a]["y"], grafo().nodes[nodo_a]["x"]
        for nodo_b in nodos_b:
            lat_b, lon_b = grafo().nodes[nodo_b]["y"], grafo().nodes[nodo_b]["x"]
            distancia = (lat_a - lat_b) ** 2 + (lon_a - lon_b) ** 2
            if distancia < menor:
                mejor_a, mejor_b, menor = nodo_a, nodo_b, distancia

    # grados a metros (1 grado de latitud son ~111 320 m)
    metros = math.sqrt(menor) * 111320
    return mejor_a, mejor_b, metros


def interseccion_en_grafo(direccion: str):
    """'Av. Amazonas y Av. Colon' -> el punto donde se cruzan esas dos calles."""
    partes = re.split(r"\s+y\s+|\s*&\s*", direccion, flags=re.IGNORECASE)
    if len(partes) != 2:
        return None

    nodos_a = nodos_de_calle(partes[0])
    nodos_b = nodos_de_calle(partes[1])
    if not nodos_a or not nodos_b:
        return None

    cruces = nodos_a & nodos_b
    if cruces:
        lat, lon = centro_de_nodos(cruces)
    else:
        nodo_a, nodo_b, metros = par_mas_cercano(nodos_a, nodos_b)
        if nodo_a is None or metros > MAX_METROS_INTERSECCION:
            return None
        lat = (grafo().nodes[nodo_a]["y"] + grafo().nodes[nodo_b]["y"]) / 2
        lon = (grafo().nodes[nodo_a]["x"] + grafo().nodes[nodo_b]["x"]) / 2

    return {
        "nombre": direccion,
        "lat": round(lat, 7),
        "lon": round(lon, 7),
        "parroquia": None,
        "fuente": "interseccion",
    }


# ================================================================
# GEOCODIFICACION
# ================================================================
def geocodificar(direccion: str):
    """Devuelve el Lugar de una direccion: primero la cache, despues Nominatim, despues el grafo."""
    llave = normalizar_direccion(direccion)
    cache = cargar_cache()
    if llave in cache:
        return cache[llave]

    lugar = geocodificar_nominatim(direccion) or interseccion_en_grafo(direccion)
    if lugar is None:
        print(f"No se pudo ubicar la direccion: {direccion}")
        return None

    cache[llave] = lugar
    guardar_cache(cache)
    return lugar


def geocodificar_nominatim(direccion: str):
    """Consulta OpenStreetMap (Nominatim) a traves de osmnx."""
    try:
        lat, lon = ox.geocode(f"{direccion}, Quito, Ecuador")
    except Exception as error:
        # Sin internet o sin resultados: se intenta el respaldo por interseccion
        print(f"ox.geocode no encontro '{direccion}': {error}")
        return None
    return {
        "nombre": direccion,
        "lat": round(lat, 7),
        "lon": round(lon, 7),
        "parroquia": None,
        "fuente": "geocode",
    }


# ================================================================
# COBERTURA
# ================================================================
def en_cobertura(lugar: Lugar):
    """Devuelve (True/False, motivo). Restaurante: su parroquia. Direccion: distancia al grafo."""
    parroquia = lugar.get("parroquia")
    if parroquia:
        if parroquia in PARROQUIAS_COBERTURA:
            return True, f"{parroquia} esta dentro de las parroquias de cobertura"
        return False, f"{parroquia} no esta dentro de las parroquias de cobertura"

    if lugar.get("lat") is None or lugar.get("lon") is None:
        return False, "la direccion no tiene coordenadas"

    _, metros = nodo_cercano(lugar)
    if metros <= MAX_METROS_AL_GRAFO:
        return True, f"la direccion esta a {metros:.0f} m del mapa de calles"
    return False, (
        f"la direccion esta a {metros:.0f} m del mapa de calles "
        f"(el maximo es {MAX_METROS_AL_GRAFO} m)"
    )


# ================================================================
# TOOL PARA EL ORQUESTADOR
# ================================================================
@tool("ubicar_direccion")
def ubicar_direccion(direccion: str) -> str:
    """Convierte una direccion de Quito (ej. 'Av. Amazonas y Av. Colon') en un lugar con
    coordenadas del mapa de RapiAndes. Usala siempre que el usuario diga una direccion de
    entrega. Devuelve JSON con el lugar y si esta dentro de la zona de cobertura; si no
    puede ubicarla, dice que falta en vez de fallar."""
    try:
        lugar = geocodificar(direccion)
    except Exception as error:
        return json.dumps(
            {"error": "No se pudo ubicar la direccion", "detalle": str(error)[:200]},
            ensure_ascii=False,
        )

    if lugar is None:
        return json.dumps(
            {"error": "No se pudo ubicar la direccion", "falta": [direccion]},
            ensure_ascii=False,
        )

    dentro, motivo = en_cobertura(lugar)
    return json.dumps(
        {"lugar": lugar, "en_cobertura": dentro, "motivo": motivo}, ensure_ascii=False
    )


# ================================================================
if __name__ == "__main__":
    print(f"Direcciones nuevas en cache/geocode.json: {sembrar_cache_escenario()}")

    print("\n1) Direcciones del escenario (salen de la cache, sin internet):")
    for direccion in [
        "Plaza Foch (Reina Victoria y Mariscal Foch)",
        "Av. Amazonas y Av. Colón",
        "Av. Shyris y Naciones Unidas",
    ]:
        lugar = geocodificar(direccion)
        print(f"  {direccion}: {lugar}")

    print("\n2) Cobertura:")
    for direccion in ["Av. Amazonas y Av. Colón", "Cumbayá"]:
        lugar = geocodificar(direccion)
        print(f"  {direccion}: {en_cobertura(lugar) if lugar else 'sin coordenadas'}")

    print("\n3) Tool ubicar_direccion:")
    print("  " + ubicar_direccion.invoke({"direccion": "Av. Amazonas y Av. Colón"}))
    print("  " + ubicar_direccion.invoke({"direccion": "Cumbayá"}))

    print("\n4) Direccion inventada (no debe lanzar excepcion):")
    print("  " + ubicar_direccion.invoke({"direccion": "Calle Que No Existe y Otra Tampoco"}))
