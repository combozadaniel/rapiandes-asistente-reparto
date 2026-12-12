"""
rutas.py - Agente de Rutas (P1)
Calcula el orden de recogidas y entregas sobre el grafo de calles.
"""
from pathlib import Path
from rapiandes.contratos import Lugar, Pedido, ESCENARIO_ORIGEN, ESCENARIO_PEDIDOS, CAPACIDAD_MOCHILA, TIEMPO_MAXIMO_MIN, MINUTOS_POR_PARADA

import osmnx as ox
import networkx as nx
from langchain.tools import tool
import json

# ================================================================
# GRAFO DE CALLES
# ================================================================
RAIZ = Path(__file__).resolve().parent.parent
RUTA_GRAFO = RAIZ / "datos" / "datos_mapa" / "grafo_rapiandes_drive.graphml"

G = ox.load_graphml(RUTA_GRAFO)

# ================================================================
# Convencion de indices: 0 = origen, 1..n = recogidas, n+1..2n = entregas
# ================================================================
def nodo_cercano(lugar: Lugar) -> tuple[int, float]:
    """Devuelve el nodo del grafo mas cercano al lugar y la distancia en metros."""
    nodo, metros = ox.distance.nearest_nodes(G, X=lugar["lon"], Y=lugar["lat"], return_dist=True)
    return nodo, metros


def armar_paradas(origen: Lugar, pedidos: list[Pedido]) -> list[tuple[str, Lugar]]:
    """Lista de paradas en orden fijo: origen, recogidas R1..Rn, entregas E1..En."""
    paradas = [("O", origen)]
    paradas += [(f"R{i}", p["recogida"]) for i, p in enumerate(pedidos, start=1)]
    paradas += [(f"E{i}", p["entrega"]) for i, p in enumerate(pedidos, start=1)]
    return paradas

# ================================================================
# MATRIZ DE DISTANCIAS (Dijkstra sobre el grafo dirigido)
# ================================================================
def matriz_distancias(paradas: list[tuple[str, Lugar]]) -> tuple[list[list[float]], dict]:
    """Distancias en metros entre todas las paradas y los caminos de nodos para el mapa."""
    nodos = [nodo_cercano(lugar)[0] for _, lugar in paradas]
    n = len(nodos)
    distancias = [[0.0] * n for _ in range(n)]
    caminos = {}
    for i in range(n):
        largos, rutas = nx.single_source_dijkstra(G, nodos[i], weight="length")
        for j in range(n):
            if i == j:
                continue
            distancias[i][j] = largos.get(nodos[j], float("inf"))
            caminos[(i, j)] = rutas.get(nodos[j], [])
    return distancias, caminos


# ================================================================
#   SIMULAR UN ORDEN DE PARADAS
# ================================================================
PAGO_POR_PEDIDO = 1.50       # seccion 8
PAGO_POR_KM_CARGADO = 0.35   # seccion 8
BONO_RAPIDO = 1.00           # seccion 8


def a_minutos(hora: str) -> int:
    """'12:45' -> 765 (minutos desde la medianoche)."""
    h, m = hora.split(":")
    return int(h) * 60 + int(m)


def velocidad_kmh(vehiculo: str, minuto_del_dia: float) -> int:
    """Velocidad de planificacion (seccion 7)."""
    if vehiculo == "bicicleta":
        return 14
    if a_minutos("17:00") <= minuto_del_dia < a_minutos("19:30"):
        return 15
    return 22


def evaluar_orden(orden: list[int], pedidos: list[Pedido], distancias: list[list[float]],
                  vehiculo: str, hora_inicio: str) -> dict:
    """Simula el recorrido. orden = indices de parada (1..n recogidas, n+1..2n entregas)."""
    n = len(pedidos)
    inicio = a_minutos(hora_inicio)
    t = 0.0                    # minutos desde hora_inicio
    actual = 0                 # empieza en el origen
    mochila = set()
    recogido_en = {}           # pedido -> minuto en que se recogio
    km_total = km_cargado = espera = 0.0
    entregas = []

    for parada in orden:
        # 1. Viajar de la parada actual a la siguiente
        km = distancias[actual][parada] / 1000
        t += km / velocidad_kmh(vehiculo, inicio + t) * 60
        km_total += km
        if mochila:
            km_cargado += km

        # 2a. Recogida
        if parada <= n:
            i = parada
            listo = pedidos[i - 1]["preparacion_min"]
            if t < listo:
                espera += listo - t
                t = listo
            mochila.add(i)
            if len(mochila) > CAPACIDAD_MOCHILA[vehiculo]:
                return {"valido": False, "motivo": f"Mochila llena al recoger R{i}"}
            recogido_en[i] = t

        # 2b. Entrega
        else:
            i = parada - n
            if i not in recogido_en:
                return {"valido": False, "motivo": f"E{i} antes de R{i}"}
            mochila.discard(i)
            pedido = pedidos[i - 1]
            demora = t - recogido_en[i]
            limite = TIEMPO_MAXIMO_MIN[pedido["tipo"]]
            entregas.append({"codigo": pedido["codigo"], "minuto": round(t, 1),
                             "demora": round(demora, 1), "limite": limite,
                             "cumple": demora <= limite, "bono": demora <= limite / 2})

        # 3. Tiempo de la parada
        t += MINUTOS_POR_PARADA
        actual = parada

    bonos = sum(e["bono"] for e in entregas)
    pago = PAGO_POR_PEDIDO * len(entregas) + PAGO_POR_KM_CARGADO * km_cargado + BONO_RAPIDO * bonos
    return {"valido": True, "km": round(km_total, 2), "km_cargado": round(km_cargado, 2),
            "minutos": round(t, 1), "espera": round(espera, 1),
            "incumplidos": sum(not e["cumple"] for e in entregas),
            "entregas": entregas, "pago_usd": round(pago, 2)}
    
 # ================================================================
#    FUERZA BRUTA CON PODA (solucion exacta)
# ================================================================
def mejor_orden_exacto(pedidos: list[Pedido], distancias: list[list[float]],
                       vehiculo: str, hora_inicio: str):
    """Prueba todos los ordenes validos con poda. Mejor = menos incumplidos, luego menos km."""
    n = len(pedidos)
    capacidad = CAPACIDAD_MOCHILA[vehiculo]
    mejor = {"orden": None, "resultado": None, "clave": (float("inf"), float("inf"))}
    contador = {"evaluados": 0, "podados": 0}

    def explorar(orden, actual, km, recogidos, entregados):
        # Poda por km: esta rama ya es peor que la mejor solucion que cumple todo
        if mejor["clave"][0] == 0 and km >= mejor["clave"][1]:
            contador["podados"] += 1
            return

        # Orden completo: se evalua con todas las reglas
        if len(orden) == 2 * n:
            contador["evaluados"] += 1
            r = evaluar_orden(orden, pedidos, distancias, vehiculo, hora_inicio)
            if r["valido"]:
                clave = (r["incumplidos"], r["km"])
                if clave < mejor["clave"]:
                    mejor.update(orden=list(orden), resultado=r, clave=clave)
            return

        # Siguiente parada posible (poda por precedencia y por mochila)
        en_mochila = len(recogidos) - len(entregados)
        for i in range(1, n + 1):
            if i not in recogidos and en_mochila < capacidad:
                siguiente, nuevos_r, nuevos_e = i, recogidos | {i}, entregados
            elif i in recogidos and i not in entregados:
                siguiente, nuevos_r, nuevos_e = n + i, recogidos, entregados | {i}
            else:
                continue
            orden.append(siguiente)
            explorar(orden, siguiente, km + distancias[actual][siguiente] / 1000, nuevos_r, nuevos_e)
            orden.pop()

    explorar([], 0, 0.0, frozenset(), frozenset())
    return mejor["orden"], mejor["resultado"], contador
       
# ================================================================
#   HEURISTICA DE INSERCION MAS BARATA
# ================================================================
def mejor_orden_heuristica(pedidos: list[Pedido], distancias: list[list[float]],
                           vehiculo: str, hora_inicio: str):
    """Arma la ruta insertando en cada ronda el pedido y los huecos que dejan menos km."""
    n = len(pedidos)
    ruta = []
    pendientes = list(range(1, n + 1))
    evaluados = 0

    while pendientes:
        mejor = None
        for i in pendientes:
            for a in range(len(ruta) + 1):                # hueco para R_i
                for b in range(a + 1, len(ruta) + 2):     # hueco para E_i, siempre despues de R_i
                    candidata = ruta[:a] + [i] + ruta[a:]
                    candidata = candidata[:b] + [n + i] + candidata[b:]
                    r = evaluar_orden(candidata, pedidos, distancias, vehiculo, hora_inicio)
                    evaluados += 1
                    if not r["valido"]:
                        continue
                    clave = (r["incumplidos"], r["km"])
                    if mejor is None or clave < mejor[0]:
                        mejor = (clave, i, candidata)

        if mejor is None:
            return None, {"valido": False, "motivo": "No se pudo insertar ningun pedido"}, evaluados
        _, i, ruta = mejor
        pendientes.remove(i)

    return ruta, evaluar_orden(ruta, pedidos, distancias, vehiculo, hora_inicio), evaluados
 
# ================================================================
#       VALIDACION, TOOL Y ULTIMA_RUTA
# ================================================================
MAX_METROS_AL_GRAFO = 300   # temporal hasta tener en_cobertura() de P2
ULTIMA_RUTA = {}            # nodos y paradas de la ultima ruta, para el mapa (P4). No va al LLM.


def validar_entrada(origen: Lugar, pedidos: list[Pedido], vehiculo: str, hora_inicio: str) -> list[str]:
    """Devuelve la lista de datos que faltan o no son validos (vacia si todo esta bien)."""
    faltan = []
    if vehiculo not in CAPACIDAD_MOCHILA:
        faltan.append("vehiculo (moto o bicicleta)")
    try:
        a_minutos(hora_inicio)
    except (ValueError, AttributeError):
        faltan.append("hora_inicio en formato HH:MM")
    if not pedidos:
        faltan.append("al menos un pedido")

    lugares = [("origen", origen)]
    for p in pedidos:
        codigo = p.get("codigo") or "pedido sin codigo"
        if p.get("tipo") not in TIEMPO_MAXIMO_MIN:
            faltan.append(f"{codigo}: tipo (caliente, fria o helada)")
        for campo in ("recogida", "entrega"):
            if not p.get(campo):
                faltan.append(f"{codigo}: lugar de {campo}")
            else:
                lugares.append((f"{codigo} {campo}", p[campo]))

    for nombre, lugar in lugares:
        if lugar.get("lat") is None or lugar.get("lon") is None:
            faltan.append(f"{nombre}: coordenadas")
            continue
        _, metros = nodo_cercano(lugar)
        if metros > MAX_METROS_AL_GRAFO:
            faltan.append(f"{nombre}: fuera de la zona de cobertura ({metros:.0f} m del mapa de calles)")
    return faltan


def calcular_ruta(origen: Lugar, pedidos: list[Pedido], vehiculo: str, hora_inicio: str,
                  metodo: str = "exacto") -> dict:
    """Valida, calcula el mejor orden y guarda los nodos en ULTIMA_RUTA."""
    faltan = validar_entrada(origen, pedidos, vehiculo, hora_inicio)
    if faltan:
        return {"error": "Datos incompletos o invalidos", "faltan": faltan}

    paradas = armar_paradas(origen, pedidos)
    distancias, caminos = matriz_distancias(paradas)
    buscar = mejor_orden_exacto if metodo == "exacto" else mejor_orden_heuristica
    orden, r, _ = buscar(pedidos, distancias, vehiculo, hora_inicio)
    if orden is None:
        return {"error": "No existe un orden posible con esa mochila"}

    # Nodos de toda la ruta, uniendo los caminos de cada tramo (sin repetir el nodo de union)
    nodos = []
    anterior = 0
    for parada in orden:
        tramo = caminos[(anterior, parada)]
        nodos += tramo if not nodos else tramo[1:]
        anterior = parada
    ULTIMA_RUTA.clear()
    ULTIMA_RUTA.update(nodos=nodos, paradas=[paradas[0]] + [paradas[p] for p in orden])

    n = len(pedidos)

    def describir(p):
        if p <= n:
            return f"R{p}: Recoger {pedidos[p - 1]['codigo']} en {pedidos[p - 1]['recogida']['nombre']}"
        return f"E{p - n}: Entregar {pedidos[p - n - 1]['codigo']} en {pedidos[p - n - 1]['entrega']['nombre']}"

    advertencias = [f"{e['codigo']} llega en {e['demora']} min y su maximo es {e['limite']} min"
                    for e in r["entregas"] if not e["cumple"]]
    return {"orden": [describir(p) for p in orden], "km": r["km"], "minutos": r["minutos"],
            "entregas": [{k: e[k] for k in ("codigo", "minuto", "limite", "cumple")} for e in r["entregas"]],
            "pago_usd": r["pago_usd"], "advertencias": advertencias}


@tool
def calcular_ruta_reparto(origen: Lugar, pedidos: list[Pedido], vehiculo: str, hora_inicio: str) -> str:
    """Calcula el mejor orden para recoger y entregar los pedidos de un repartidor de RapiAndes.
    Usala SIEMPRE que el usuario pida una ruta u orden de entregas; nunca inventes distancias.
    origen: lugar donde esta el repartidor. pedidos: lista de pedidos con recogida, entrega, tipo
    (caliente, fria o helada) y preparacion_min. vehiculo: moto o bicicleta. hora_inicio: HH:MM.
    Devuelve JSON con el orden de paradas, km, minutos, minuto de cada entrega, pago y advertencias,
    o la lista de datos que faltan."""
    return json.dumps(calcular_ruta(origen, pedidos, vehiculo, hora_inicio), ensure_ascii=False)


def _faltantes(error) -> str:
    """Si el LLM manda campos faltantes o con tipo incorrecto, devuelve cuales en vez de fallar."""
    campos = sorted({".".join(str(x) for x in e["loc"]) for e in error.errors()})
    return json.dumps({"error": "Datos incompletos o invalidos", "faltan": campos}, ensure_ascii=False)


calcular_ruta_reparto.handle_validation_error = _faltantes
 
# ================================================================
if __name__ == "__main__":
    import copy

    base = {"origen": ESCENARIO_ORIGEN, "pedidos": copy.deepcopy(ESCENARIO_PEDIDOS),
            "vehiculo": "moto", "hora_inicio": "12:45"}

    print("1) Escenario completo:")
    print(json.dumps(json.loads(calcular_ruta_reparto.invoke(base)), indent=2, ensure_ascii=False))
    print(f"ULTIMA_RUTA: {len(ULTIMA_RUTA['nodos'])} nodos, {len(ULTIMA_RUTA['paradas'])} paradas")

    print("\n2) Sin vehiculo:")
    print(calcular_ruta_reparto.invoke({**base, "vehiculo": ""}))

    print("\n3) Pedido sin lugar de entrega:")
    sin_entrega = copy.deepcopy(ESCENARIO_PEDIDOS)
    del sin_entrega[1]["entrega"]
    print(calcular_ruta_reparto.invoke({**base, "pedidos": sin_entrega}))

    print("\n4) Entrega en Cumbaya (fuera de cobertura):")
    cumbaya = copy.deepcopy(ESCENARIO_PEDIDOS)
    cumbaya[0]["entrega"] = {"nombre": "Cumbaya", "lat": -0.2016, "lon": -78.4340,
                             "parroquia": None, "fuente": "geocode"}
    print(calcular_ruta_reparto.invoke({**base, "pedidos": cumbaya}))