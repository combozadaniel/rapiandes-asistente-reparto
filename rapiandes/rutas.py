"""
rutas.py - Agente de Rutas (P1)
Calcula el orden de recogidas y entregas sobre el grafo de calles.
"""
from pathlib import Path

import osmnx as ox

# ================================================================
# GRAFO DE CALLES
# ================================================================
RAIZ = Path(__file__).resolve().parent.parent
RUTA_GRAFO = RAIZ / "datos" / "datos_mapa" / "grafo_rapiandes_drive.graphml"

G = ox.load_graphml(RUTA_GRAFO)


if __name__ == "__main__":
    print(f"Tipo de grafo: {type(G).__name__}")
    print(f"Nodos (intersecciones): {G.number_of_nodes()}")
    print(f"Aristas (tramos de calle): {G.number_of_edges()}")
    print(f"Sistema de coordenadas: {G.graph['crs']}")

    # Un tramo de ejemplo para ver sus atributos
    u, v, datos = next(iter(G.edges(data=True)))
    print(f"\nTramo de ejemplo: {u} -> {v}")
    print(f"  Calle: {datos.get('name')}")
    print(f"  Largo: {datos['length']:.1f} m")
    print(f"  Sentido unico: {datos.get('oneway')}")