"""
rutas.py - Agente de Rutas (P1)
Calcula el orden de recogidas y entregas sobre el grafo de calles.
"""
from pathlib import Path
from rapiandes.contratos import Lugar, Pedido, ESCENARIO_ORIGEN, ESCENARIO_PEDIDOS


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
if __name__ == "__main__":
    import time

    paradas = armar_paradas(ESCENARIO_ORIGEN, ESCENARIO_PEDIDOS)
    inicio = time.perf_counter()
    distancias, caminos = matriz_distancias(paradas)
    print(f"Matriz {len(paradas)}x{len(paradas)} en {(time.perf_counter() - inicio) * 1000:.0f} ms\n")

    etiquetas = [e for e, _ in paradas]
    print("km     " + " ".join(f"{e:>5}" for e in etiquetas))
    for e, fila in zip(etiquetas, distancias):
        print(f"{e:>5}  " + " ".join(f"{m / 1000:5.2f}" for m in fila))

    print(f"\nO -> R1: {distancias[0][1] / 1000:.2f} km | R1 -> O: {distancias[1][0] / 1000:.2f} km")
        
