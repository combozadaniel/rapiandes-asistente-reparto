"""
mapa.py - Mapa de salida (P4)
Dibuja con folium la ruta de rutas.ULTIMA_RUTA con paradas numeradas.
"""
import folium

from rapiandes import rutas
from rapiandes.config import SALIDAS


def _marcador_numerado(numero: str, color: str) -> folium.DivIcon:
    return folium.DivIcon(
        html=(f"<div style='background:{color};color:white;border-radius:50%;"
              f"width:24px;height:24px;line-height:24px;text-align:center;"
              f"font-weight:bold'>{numero}</div>"),
        icon_size=(24, 24),
        icon_anchor=(12, 12),
    )


def generar_mapa(nombre_archivo: str = "mapa_ruta.html"):
    """Dibuja la ultima ruta calculada y la guarda en salidas/. Devuelve el mapa (o None si no hay ruta)."""
    ultima = rutas.ULTIMA_RUTA
    if not ultima:
        return None

    G = rutas.G
    coords = [(G.nodes[n]["y"], G.nodes[n]["x"]) for n in ultima["nodos"]]  # y = lat, x = lon

    m = folium.Map(location=coords[0], zoom_start=14, tiles=None)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
        attr="Esri, HERE, Garmin, OpenStreetMap contributors",
        name="Calles",
    ).add_to(m)
    folium.PolyLine(coords, weight=5, color="#1d4ed8").add_to(m)
    m.fit_bounds(coords)

    for i, (clave, lugar) in enumerate(ultima["paradas"]):
        if i == 0:
            accion, color = "Inicio", "#16a34a"
        elif clave.startswith("R"):
            accion, color = "Recoger", "#1d4ed8"
        else:
            accion, color = "Entregar", "#dc2626"
        folium.Marker(
            [lugar["lat"], lugar["lon"]],
            icon=_marcador_numerado(str(i), color),
            tooltip=f"{i}. {accion}: {lugar['nombre']}",
        ).add_to(m)

    SALIDAS.mkdir(exist_ok=True)
    m.save(str(SALIDAS / nombre_archivo))
    return m


if __name__ == "__main__":
    import copy

    from rapiandes.contratos import ESCENARIO_ORIGEN, ESCENARIO_PEDIDOS

    print("Calculando la ruta del escenario (puede tardar un poco)...")
    rutas.calcular_ruta(ESCENARIO_ORIGEN, copy.deepcopy(ESCENARIO_PEDIDOS), "moto", "12:45")
    generar_mapa()
    print(f"Mapa guardado en: {SALIDAS / 'mapa_ruta.html'}")
