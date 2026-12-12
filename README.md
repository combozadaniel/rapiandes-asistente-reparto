# rapiandes-asistente-reparto
Asistente de reparto con agentes LangChain + Gemini para RapiAndes (Proyecto Final Semillero IA 2026)

## Agente de Rutas — `calcular_ruta_reparto` (P1)

Calcula el mejor orden para recoger y entregar los pedidos de un repartidor, respetando las reglas de la política de RapiAndes. **La ruta siempre la calcula esta tool**: el LLM nunca inventa distancias, tiempos ni pagos.

- **Entrada:** origen (`Lugar`), lista de `Pedido`, vehículo (`moto` o `bicicleta`) y hora de inicio (`HH:MM`).
- **Salida (JSON):** orden de paradas, km, minutos, minuto de entrega de cada pedido, pago en USD y advertencias. Si falta algún dato, devuelve qué falta.
- **Código:** `rapiandes/rutas.py` · prueba rápida: `python -m rapiandes.rutas`

### Cómo funciona

1. **Grafo de calles:** `grafo_rapiandes_drive.graphml` de OpenStreetMap (4 974 intersecciones, 10 427 tramos), cargado con `osmnx`. Es un grafo **dirigido**: respeta el sentido de las calles.
2. **Ubicación en el grafo:** cada parada se asocia a su intersección más cercana con `ox.distance.nearest_nodes` (los restaurantes del escenario quedan a 29–78 m).
3. **Matriz de distancias:** Dijkstra (`nx.single_source_dijkstra`) desde cada parada, con una matriz de 11×11 (origen + 5 recogidas + 5 entregas) en unos 200 ms. No es simétrica: de Plaza Foch a Los Motes son 0.34 km, y de regreso 0.66 km.
4. **Simulación de cada orden** (`evaluar_orden`), con las reglas de la política:

| Regla | Sección |
|---|---|
| Recoger antes de entregar | 4 |
| Mochila: moto 3, bicicleta 2 | 3 |
| Velocidad 22 km/h (15 km/h de 17:00 a 19:30), bicicleta 14 km/h; +3 min por parada | 7 |
| Espera si el pedido aún no está listo | 6 |
| Tiempo máximo desde la recogida: caliente 30, fría 45, helada 20 min | 5 |
| Pago: USD 1,50 por pedido + USD 0,35 por km con carga + USD 1 de bono si llega antes de la mitad del tiempo máximo | 8 |

5. **Búsqueda del mejor orden:** fuerza bruta con poda (búsqueda en profundidad con backtracking). Se descartan ramas que entregan antes de recoger, que exceden la mochila o que ya superan los km de la mejor solución. Criterio: primero menos pedidos fuera de tiempo, después menos km.

### Comparación: exacto vs heurística

Alternativa comparada: **heurística de inserción más barata** (inserta en cada ronda el pedido y las posiciones que menos km agregan). Ambos métodos usan la misma `evaluar_orden()`. Detalle en `experimentos/comparacion_rutas.ipynb`.

| Escenario (5 pedidos) | Exacto | Heurística |
|---|---|---|
| Moto | **10.67 km**, 70.2 min, ~20 ms | 15.05 km (+41 %), 71.1 min, ~2 ms |
| Bicicleta | **13.42 km**, 87.5 min, ~8 ms | 14.47 km (+8 %), 92.0 min, ~2 ms |

| Pedidos | Órdenes posibles | Evaluados por el exacto | Heurística vs óptimo |
|---|---|---|---|
| 3 | 90 | 3 | +0 % |
| 4 | 2 520 | 15 | +77 % |
| 5 | 113 400 | 182 | +41 % |

**Conclusión:** con la cantidad de pedidos del enunciado, la solución exacta es viable (milisegundos) y es la que usa la tool. La heurística es más rápida pero llegó a recorrer 77 % más. Sería la alternativa si la cantidad de pedidos creciera, porque las órdenes posibles crecen como (2n)! / 2ⁿ.

### Sistema de control

La tool no falla ni inventa: si un dato falta o no es válido, responde qué falta.

| Caso | Respuesta |
|---|---|
| Sin vehículo | `faltan: ["vehiculo (moto o bicicleta)"]` |
| Pedido sin lugar de entrega | `faltan: ["pedidos.1.entrega"]` |
| Entrega en Cumbayá | `faltan: ["RA-2041 entrega: fuera de la zona de cobertura (2250 m del mapa de calles)"]` |
| Ningún orden cumple un tiempo máximo | Devuelve la mejor ruta posible con una advertencia por pedido |

### Decisiones de diseño

- **Los nodos de la ruta no se envían al LLM** (unos 140 IDs por ruta = tokens sin utilidad). Se guardan en `rutas.ULTIMA_RUTA` y `mapa.py` los usa para dibujar.
- **Preparación 0 si no se indica:** el orquestador lo avisa al usuario.
- **El orden se devuelve en frases** («Recoger RA-2041 en Los Motes De La Cordero») para que el LLM lo explique sin traducir códigos.

### Limitaciones conocidas

- La velocidad es de planificación (constante por franja horaria): no considera tráfico real.
- Ubicar cada parada en su intersección más cercana agrega un error de 30–80 m por restaurante.
- La cobertura se valida temporalmente por distancia al grafo (300 m); <!-- actualizar cuando se integre en_cobertura() de P2 -->
- La fuerza bruta crece explosivamente: con más de unos 7 pedidos dejaría de ser práctica y habría que usar la heurística.
- No se modelan dos reglas del Manual del Repartidor: la entrega a pie en Plaza Foch los viernes y sábados desde las 19:00, ni la separación de comidas calientes y postres helados en la mochila.
- Con lluvia fuerte la plataforma puede reducir la mochila a 2 pedidos (Manual): la tool usa la capacidad normal; en ese caso se puede calcular como bicicleta o agregar un parámetro de capacidad.