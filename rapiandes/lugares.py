"""
lugares.py - Agente de Lugares (P2)
Chroma de las 120 fichas, normalizacion, desambiguacion y @tool buscar_restaurante.
"""
import json
import re
import threading
import time
import unicodedata

import chromadb
from langchain.tools import tool
from langchain_chroma import Chroma

from rapiandes.config import CHROMA_DIR, DATOS_MAPA, embeddings

RUTA_FICHAS = DATOS_MAPA / "fichas_restaurantes_centro_norte.txt"
COLECCION = "lugares"
TOP_K_POR_DEFECTO = 3

# Debajo de esta similitud el resultado no es un restaurante del catalogo
UMBRAL_RELEVANTE = 0.52
# Si los dos primeros resultados estan mas cerca que esto, se pregunta cual es
UMBRAL_AMBIGUEDAD = 0.03


# ================================================================
# FICHAS
# ================================================================
def leer_fichas() -> list:
    """Lee el .txt del equipo y devuelve una ficha por restaurante (120 en total)."""
    texto = RUTA_FICHAS.read_text(encoding="utf-8")
    fichas = []

    for bloque in texto.split("\n---"):
        campos = {}
        for linea in bloque.strip().splitlines():
            if ": " in linea:
                clave, valor = linea.split(": ", 1)
                campos[clave.strip()] = valor.strip()

        # La cabecera del archivo y los bloques vacios no tienen ID y se descartan
        if "ID" not in campos or "Nombre" not in campos:
            continue

        fichas.append({
            "id": campos["ID"],
            "nombre": campos["Nombre"],
            "tipo": campos.get("Tipo", ""),
            "categoria": campos.get("Categoría", ""),
            "parroquia": campos.get("Parroquia", ""),
            "direccion": campos.get("Dirección", ""),
            "lat": float(campos["LATITUD"]),
            "lon": float(campos["LONGITUD"]),
        })
    return fichas


def texto_ficha(ficha: dict) -> str:
    """Texto que se embebe: nombre, tipo, categoria, parroquia y direccion (sin coordenadas)."""
    return (
        f"{ficha['nombre']}. {ficha['tipo']}. Categoria {ficha['categoria']}. "
        f"Parroquia {ficha['parroquia']}. Direccion {ficha['direccion']}."
    )


def normalizar(nombre: str) -> str:
    """Minusculas, sin tildes, apostrofos ni espacios dobles.
    Asi 'Mc Donald´S', 'Mc Donald'S' y 'Mc Donalds' caen en el mismo nombre."""
    texto = str(nombre).lower()
    # Los apostrofos se quitan ANTES de normalizar: '´' al descomponerse deja un espacio
    for simbolo in ["´", "'", "’", "`", '"']:
        texto = texto.replace(simbolo, "")
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-z0-9 ]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


# ================================================================
# CHROMA
# ================================================================
# Un solo cliente y un solo vectorstore para todo el proceso. Sin esto, cuando el
# orquestador lanza varias busquedas en paralelo, cada hilo abre su propio cliente
# sobre la misma carpeta y Chroma falla con "Could not connect to tenant default_tenant".
_cliente = None
_coleccion = None
_cerrojo = threading.RLock()   # RLock: coleccion() llama a cliente_chroma() y los dos lo toman


def cliente_chroma():
    """Devuelve el cliente de Chroma del proceso, creandolo la primera vez.

    Usa los settings por defecto de chromadb a proposito: asi, si otro modulo abre
    la misma carpeta con `Chroma(persist_directory=...)`, chromadb reutiliza el mismo
    sistema y no falla con "already exists with different settings".
    """
    global _cliente
    if _cliente is None:
        with _cerrojo:
            if _cliente is None:
                CHROMA_DIR.mkdir(parents=True, exist_ok=True)
                _cliente = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return _cliente


def coleccion():
    """Abre la coleccion de fichas (creandola la primera vez) con metrica coseno.
    Se abre una sola vez por proceso y despues se reutiliza."""
    global _coleccion
    if _coleccion is not None:
        return _coleccion

    cliente = cliente_chroma()
    with _cerrojo:
        if _coleccion is None:
            vectorstore = Chroma(
                collection_name=COLECCION,
                embedding_function=embeddings,
                client=cliente,
                collection_metadata={"hnsw:space": "cosine"},
            )
            indexar(vectorstore)   # solo agrega las fichas que todavia falten
            _coleccion = vectorstore
    return _coleccion


MAX_INTENTOS = 3
PAUSA_ENTRE_LOTES = 8        # segundos entre lotes (limite del nivel gratuito: 100 pedidos/min)
PAUSA_TRAS_ERROR = 30        # espera si la API responde 429


def indexar(vectorstore):
    """Embebe las fichas que falten, de a 10.

    Si la corrida se corta por el limite de la API, la proxima vez sigue donde quedo:
    no vuelve a embeber lo que ya esta en Chroma.
    """
    ya_indexadas = set(vectorstore._collection.get()["ids"])
    pendientes = [f for f in leer_fichas() if f["id"] not in ya_indexadas]
    print(f"Fichas en el catalogo: {len(ya_indexadas)} | faltan por indexar: {len(pendientes)}")

    for inicio in range(0, len(pendientes), 10):
        lote = pendientes[inicio:inicio + 10]
        for intento in range(1, MAX_INTENTOS + 1):
            try:
                agregar_lote(vectorstore, lote)
                print(f"  {inicio + len(lote)}/{len(pendientes)} fichas indexadas")
                break
            except Exception as error:
                print(f"  la API fallo ({error}); reintento {intento}/{MAX_INTENTOS}")
                time.sleep(PAUSA_TRAS_ERROR)
        else:
            print("  no se pudo indexar este lote; se retoma en la proxima corrida")
            break
        time.sleep(PAUSA_ENTRE_LOTES)


def agregar_lote(vectorstore, lote: list):
    """Agrega 10 fichas a Chroma: texto para el embedding y el resto en metadata."""
    vectorstore.add_texts(
        texts=[texto_ficha(f) for f in lote],
        ids=[f["id"] for f in lote],
        metadatas=[{
            "ID": f["id"],
            "nombre": f["nombre"],
            "LATITUD": f["lat"],
            "LONGITUD": f["lon"],
            "Parroquia": f["parroquia"],
            "direccion": f["direccion"],
        } for f in lote],
    )


def lugar_desde_metadata(metadatos: dict) -> dict:
    """Arma el Lugar del contrato a partir de los metadatos guardados en Chroma."""
    return {
        "nombre": metadatos["nombre"],
        "lat": metadatos["LATITUD"],
        "lon": metadatos["LONGITUD"],
        "parroquia": metadatos["Parroquia"],
        "fuente": "ficha",
        "direccion": metadatos["direccion"],   # extra, solo para poder preguntar cual
    }


# ================================================================
# BUSQUEDA
# ================================================================
def buscar_restaurante(texto: str, top_k: int = TOP_K_POR_DEFECTO) -> dict:
    """Busca un restaurante por nombre.

    Devuelve {"estado": "ok" | "ambiguo" | "no_encontrado", "lugar": Lugar o None,
    "opciones": [Lugar, ...]}. Si hay varios con nombre parecido, estado "ambiguo".
    """
    # Siempre se piden al menos 2 resultados, porque hay que comparar el primero con el segundo
    resultados = coleccion().similarity_search_with_score(texto, k=max(top_k, 2))

    candidatos = []
    for documento, distancia in resultados:
        # Chroma con metrica coseno devuelve DISTANCIA, por eso: similitud = 1 - distancia
        similitud = 1 - distancia
        if similitud >= UMBRAL_RELEVANTE:
            candidatos.append({
                "lugar": lugar_desde_metadata(documento.metadata),
                "similitud": round(similitud, 3),
            })

    if not candidatos:
        return {"estado": "no_encontrado", "lugar": None, "opciones": []}

    # Si el usuario escribio el nombre completo de un restaurante, ese gana. Pero si hay
    # varias sucursales con ese mismo nombre, hay que preguntar a cual va.
    buscado = normalizar(texto)
    con_nombre = []
    for candidato in candidatos:
        nombre_normalizado = normalizar(candidato["lugar"]["nombre"])
        if nombre_normalizado and nombre_normalizado in buscado:
            con_nombre.append(candidato)

    if len(con_nombre) == 1:
        return {"estado": "ok", "lugar": con_nombre[0]["lugar"], "opciones": []}
    if len(con_nombre) > 1:
        return {
            "estado": "ambiguo",
            "lugar": None,
            "opciones": [c["lugar"] for c in con_nombre],
        }

    if len(candidatos) >= 2:
        primero, segundo = candidatos[0], candidatos[1]
        mismo_nombre = normalizar(primero["lugar"]["nombre"]) == normalizar(segundo["lugar"]["nombre"])
        diferencia = primero["similitud"] - segundo["similitud"]
        if mismo_nombre or diferencia <= UMBRAL_AMBIGUEDAD:
            # Todos los que estan casi empatados con el primero, para que el asistente pregunte
            empatados = [
                c["lugar"] for c in candidatos
                if primero["similitud"] - c["similitud"] <= UMBRAL_AMBIGUEDAD
            ]
            return {"estado": "ambiguo", "lugar": None, "opciones": empatados}

    return {"estado": "ok", "lugar": candidatos[0]["lugar"], "opciones": []}


# ================================================================
# TOOL PARA EL ORQUESTADOR
# ================================================================
@tool("buscar_restaurante")
def buscar_restaurante_reparto(texto: str) -> str:
    """Busca el restaurante donde el repartidor debe recoger un pedido, por su nombre.
    Devuelve JSON con estado "ok" (y el lugar), "ambiguo" (y las opciones para preguntar
    cual es) o "no_encontrado". Nunca falla: si no lo encuentra, lo dice."""
    try:
        return json.dumps(buscar_restaurante(texto), ensure_ascii=False)
    except Exception as error:
        return json.dumps(
            {"error": "No se pudo consultar el catalogo de restaurantes",
             "detalle": str(error)[:200]},
            ensure_ascii=False,
        )


# ================================================================
if __name__ == "__main__":
    fichas = leer_fichas()
    print(f"Fichas leidas: {len(fichas)}")
    print(f"  ejemplo: {fichas[0]['id']} - {fichas[0]['nombre']} ({fichas[0]['parroquia']})")

    print("\nNormalizacion de nombres:")
    for nombre in ["Mc Donald´S", "Mc Donald'S", "Mc Donalds", "Domino´S Pizza", "Dominos Pizza"]:
        print(f"  {nombre!r} -> {normalizar(nombre)!r}")

    print("\n1) Busqueda clara:")
    print("  " + json.dumps(buscar_restaurante("Pizza Planet"), ensure_ascii=False))

    print("\n2) Ambigua (tres McDonald's en el catalogo):")
    print("  " + json.dumps(buscar_restaurante("Recoge en el Mc Donald's"), ensure_ascii=False))

    print("\n3) Fallo semantico (Pizza Planet vs Sports Planet):")
    print("  " + json.dumps(buscar_restaurante("Sports Planet"), ensure_ascii=False))

    print("\n4) No encontrado:")
    print("  " + json.dumps(buscar_restaurante("Farmacia San Rafael"), ensure_ascii=False))

    print("\n5) Tool buscar_restaurante_reparto:")
    print("  " + buscar_restaurante_reparto.invoke({"texto": "El Hornero"}))
