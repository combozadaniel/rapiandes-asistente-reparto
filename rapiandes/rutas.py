"""
rutas.py - Agente de Rutas (P1)
Calcula el orden de recogidas y entregas sobre el grafo de calles.
"""
from pathlib import Path
from rapiandes.contratos import Lugar, Pedido, ESCENARIO_ORIGEN, ESCENARIO_PEDIDOS, CAPACIDAD_MOCHILA, TIEMPO_MAXIMO_MIN, MINUTOS_POR_PARADA

import osmnx as ox
import networkx as nx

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
if __name__ == "__main__":
    import time

    paradas = armar_paradas(ESCENARIO_ORIGEN, ESCENARIO_PEDIDOS)
    etiquetas = [e for e, _ in paradas]
    distancias, caminos = matriz_distancias(paradas)

    for vehiculo in ("moto", "bicicleta"):
        inicio = time.perf_counter()
        orden, r, contador = mejor_orden_exacto(ESCENARIO_PEDIDOS, distancias, vehiculo, "12:45")
        ms = (time.perf_counter() - inicio) * 1000

        print(f"\n=== {vehiculo.upper()} - exacto en {ms:.0f} ms ===")
        print(f"Evaluados: {contador['evaluados']} | Ramas podadas: {contador['podados']}")
        print("Orden: " + " -> ".join(etiquetas[p] for p in orden))
        print({k: v for k, v in r.items() if k != "entregas"})
        for e in r["entregas"]:
            print("  ", e)