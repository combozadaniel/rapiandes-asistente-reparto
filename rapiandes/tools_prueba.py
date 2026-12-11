"""
tools_prueba.py - Tools de prueba (P4)
Respuestas fijas en el formato de contratos.py. En la Fase 2 se reemplazan por las reales de P2 y P3.
"""
import json
import unicodedata

from langchain.tools import tool

from rapiandes.contratos import ESCENARIO_ORIGEN, ESCENARIO_PEDIDOS

RESTAURANTES = [p["recogida"] for p in ESCENARIO_PEDIDOS]
DIRECCIONES = [ESCENARIO_ORIGEN] + [p["entrega"] for p in ESCENARIO_PEDIDOS]
PALABRAS_VACIAS = {"av", "avenida", "y", "de", "el", "la", "los", "las", "del", "en", "calle"}


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return t.replace("'", "").replace("´", "")


def _palabras(texto: str) -> set:
    t = _norm(texto)
    for c in "&().,":
        t = t.replace(c, " ")
    return {w for w in t.split() if w not in PALABRAS_VACIAS}


def _mejor(texto: str, candidatos: list):
    buscado = _palabras(texto)
    mejor, puntaje = None, 0.0
    for lugar in candidatos:
        palabras = _palabras(lugar["nombre"])
        p = len(buscado & palabras) / len(palabras)
        if p > puntaje:
            mejor, puntaje = lugar, p
    return mejor if puntaje >= 0.4 else None


@tool
def buscar_restaurante(texto: str) -> str:
    """Busca un restaurante por nombre y devuelve su ubicacion (Lugar).
    Devuelve JSON con estado 'ok' (y el lugar), 'ambiguo' (y las opciones, hay que preguntarle
    al usuario cual es) o 'no_encontrado'."""
    if "mcdonald" in _norm(texto).replace(" ", ""):
        # Coordenadas de relleno: solo para probar la desambiguacion
        opciones = [
            {"nombre": "Mc Donalds (Av. Amazonas)", "lat": -0.19, "lon": -78.49, "parroquia": "Iñaquito", "fuente": "ficha"},
            {"nombre": "Mc Donalds (Av. Naciones Unidas)", "lat": -0.18, "lon": -78.48, "parroquia": "Iñaquito", "fuente": "ficha"},
            {"nombre": "Mc Donalds (Av. 10 de Agosto)", "lat": -0.20, "lon": -78.50, "parroquia": "Mariscal Sucre", "fuente": "ficha"},
        ]
        return json.dumps({"estado": "ambiguo", "opciones": opciones}, ensure_ascii=False)
    lugar = _mejor(texto, RESTAURANTES)
    if lugar is None:
        return json.dumps({"estado": "no_encontrado"}, ensure_ascii=False)
    return json.dumps({"estado": "ok", "lugar": lugar}, ensure_ascii=False)


@tool
def ubicar_direccion(direccion: str) -> str:
    """Convierte una direccion o interseccion de calles de Quito (por ejemplo 'Av. Shyris y Naciones Unidas')
    en un punto del mapa (Lugar). Devuelve JSON con estado 'ok' (y el lugar), 'fuera_de_cobertura'
    o 'no_encontrado'."""
    if "cumbaya" in _norm(direccion):
        return json.dumps({"estado": "fuera_de_cobertura",
                           "motivo": "Cumbaya esta fuera de la zona de cobertura de RapiAndes"}, ensure_ascii=False)
    lugar = _mejor(direccion, DIRECCIONES)
    if lugar is None:
        return json.dumps({"estado": "no_encontrado"}, ensure_ascii=False)
    return json.dumps({"estado": "ok", "lugar": lugar}, ensure_ascii=False)


@tool
def consultar_normativa(pregunta: str) -> str:
    """Responde preguntas sobre las reglas de RapiAndes (politicas, tiempos, pagos) citando documento y seccion.
    Usala para CUALQUIER pregunta sobre reglas; nunca respondas reglas de memoria."""
    p = _norm(pregunta)
    if "contest" in p:
        return "Si el cliente no contesta, espere 5 minutos y llame 2 veces. (Politicas de la Plataforma RapiAndes, seccion 9)"
    return "No tengo esa informacion en la normativa."


@tool
def leer_comanda(ruta_imagen: str) -> str:
    """Lee la imagen de una comanda y devuelve los datos del pedido en JSON (codigo, restaurante, tipo,
    preparacion_min y direccion de entrega)."""
    return json.dumps({"codigo": "RA-2041", "restaurante": "Los Motes De La Cordero", "tipo": "caliente",
                       "preparacion_min": 12, "direccion_entrega": "Av. Amazonas y Av. Colon"}, ensure_ascii=False)


@tool
def registrar_ruta(repartidor: str = "", vehiculo: str = "", pedidos: list[str] | None = None,
                   orden_paradas: list[str] | None = None, km: float = 0, minutos: float = 0,
                   pago_usd: float = 0) -> str:
    """Registra una ruta terminada. Exige: nombre del repartidor, vehiculo (moto o bicicleta), pedidos,
    orden de paradas, km, minutos y pago. Si falta algo, no registra y dice que falta."""
    faltan = []
    if not repartidor:
        faltan.append("nombre del repartidor")
    if vehiculo not in ("moto", "bicicleta"):
        faltan.append("vehiculo (moto o bicicleta)")
    if not pedidos:
        faltan.append("pedidos")
    if not orden_paradas:
        faltan.append("orden de paradas")
    if km <= 0:
        faltan.append("km")
    if minutos <= 0:
        faltan.append("minutos")
    if pago_usd <= 0:
        faltan.append("pago")
    if faltan:
        return "No se registro. Faltan: " + ", ".join(faltan)
    return "Ruta registrada con ID REG-PRUEBA-001 (tool de prueba, no se escribio ningun archivo)."