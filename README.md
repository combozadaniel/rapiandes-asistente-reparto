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

## Agente de Lugares y Direcciones - `buscar_restaurante` y `ubicar_direccion` (P2)

Convierte lo que escribe el repartidor (un nombre de restaurante, una dirección) en un `Lugar` con coordenadas del mapa. **El LLM nunca inventa coordenadas**: o salen de una ficha, del geocodificador o de la caché.

- **Tools para el orquestador:** `buscar_restaurante` y `ubicar_direccion` (las dos devuelven texto JSON, nunca lanzan excepción). En Python la primera se importa como `buscar_restaurante_reparto`, para no chocar con la función `buscar_restaurante`.
- **Funciones del módulo:** `buscar_restaurante(texto, top_k=3)` y `geocodificar(direccion)` + `en_cobertura(lugar)`, usadas por las tools y por los notebooks.
- **Código:** `rapiandes/lugares.py` y `rapiandes/geocodificacion.py` · pruebas: `python -m rapiandes.lugares` y `python -m rapiandes.geocodificacion`

### Cómo funciona: fichas y Chroma

1. **Chunking: una ficha = un chunk.** Las 120 fichas del paquete vienen separadas por `---`; la cabecera del archivo se descarta. Se respeta la estructura del documento, igual que en el taller de RAG con un artículo por chunk: cortar por tamaño partiría una ficha por la mitad y mezclaría dos restaurantes en un mismo vector. Ver `rapiandes/lugares.leer_fichas()`.
2. **Qué se embebe y qué va en metadata.** El texto que se vectoriza es nombre, tipo, categoría, parroquia y dirección. `LATITUD`, `LONGITUD`, `ID`, `Parroquia` y `direccion` van en la **metadata**, no en el texto (las coordenadas no aportan significado y ensucian el embedding).
3. **Colección `lugares`** en Chroma, persistida en `.chroma/`, con `collection_metadata={"hnsw:space": "cosine"}`. La primera vez se indexan las 120 fichas de a 10, con una pausa de medio segundo para no pasar el límite del nivel gratuito de la API; las siguientes corridas solo abren la colección.

### Chroma con búsquedas en paralelo

El cliente se crea **una sola vez** (`lugares.cliente_chroma()`) y el vectorstore también, con un candado (`threading.RLock`). Si cada llamada construye su propio `Chroma(persist_directory=...)`, chromadb abre varios clientes sobre la misma carpeta y, cuando el orquestador lanza varias búsquedas a la vez, falla con `Could not connect to tenant default_tenant`.

Si otro módulo usa `.chroma/`, tiene que pasar el mismo cliente (`Chroma(client=lugares.cliente_chroma(), ...)`) o mover el helper a `config.py`. Probado con 10 búsquedas en 8 hilos: un solo cliente, un solo vectorstore, sin errores.

### Normalización y desambiguación

Los nombres del catastro no están escritos igual entre sí. `normalizar()` pasa a minúsculas y quita tildes, apóstrofos y signos:

| Texto en la ficha | Normalizado |
|---|---|
| `Mc Donald´S` (RES-013) | `mc donalds` |
| `Mc Donald'S` (RES-020) | `mc donalds` |
| `Mc Donalds` (RES-063) | `mc donalds` |
| `Domino´S Pizza` | `dominos pizza` |

Con eso, las tres sucursales de McDonald's quedan con el mismo nombre y la búsqueda devuelve `estado: "ambiguo"` con las opciones para que el asistente pregunte **cuál** (cada opción lleva parroquia y dirección). `top_k` se pide siempre con un mínimo de 2 porque la desambiguación compara el primero con el segundo: si la diferencia de similitud es menor o igual a **0.03**, o si los dos nombres normalizados son iguales, se pregunta.

### Los dos valores de `top_k`

`top_k = 3` es el valor del módulo. En `experimentos/top_k.ipynb` se lanza el mismo conjunto de consultas con **1, 3 y 8** y se mide en qué posición aparece el restaurante esperado y cuántos resultados irrelevantes entran. Resultado: con 1 se pierde la alternativa para preguntar; con 8 entra ruido de otras parroquias y otros tipos de comida. **3 alcanza para desambiguar sin inflar el contexto.**

### Fallo semántico y cómo se mitigó

El embedding compara el significado completo de la ficha, no el nombre carácter por carácter. `Pizza Planet` (RES-031, Mariscal Sucre) y `Sports Planet` (RES-003, Rumipamba) comparten la palabra *Planet* y el resto del texto es muy parecido, así que quedan a distancia mínima y el primero puede ganar en una búsqueda del otro. Detalle medido en `experimentos/fallo_semantico.ipynb`.

**Mitigación (dos capas):**

1. **Comparación de nombres normalizados sobre los resultados:** si el texto del usuario contiene el nombre completo de una ficha, esa gana aunque el vector no la haya puesto primera.
2. **Desambiguación por empate:** si no hay nombre completo pero los dos primeros están empatados, el asistente pregunta en vez de elegir.

Además, la consulta vaga (`"un lugar para comer algo rico"`) reproduce el otro límite de los embeddings: puntajes mediocres y parecidos entre sí, porque el embedding es tan bueno como el texto que lo origina.

### Geocodificación y cobertura

`geocodificar(direccion)` resuelve en tres pasos: **caché → Nominatim → intersección en el grafo**.

1. `cache/geocode.json` (sí se sube) guarda cada dirección ya resuelta, con la dirección normalizada como llave. Así la demo funciona sin internet y el resultado es siempre el mismo.
2. `ox.geocode("<dirección>, Quito, Ecuador")` es el respaldo normal, pero falla con intersecciones del tipo "Av. A y Av. B" y tiene límite de peticiones.
3. **Respaldo propio:** se separan las dos calles por " y ", se buscan sus nodos en las aristas del grafo por nombre (sin tildes) y se toma el nodo donde se cruzan. Si hay varios cruces, el más cercano al centro de todos. `fuente: "interseccion"`.

`en_cobertura(lugar)` devuelve `(True/False, motivo)`:

- **Fichas:** manda el campo `Parroquia`; dentro de las cuatro parroquias de la política (Mariscal Sucre, Iñaquito, Belisario Quevedo, Rumipamba).
- **Direcciones:** la dirección entra solo si está a **300 m o menos** del mapa de calles (`MAX_METROS_AL_GRAFO`, el mismo umbral que usa `rutas.py`). **Cumbayá queda fuera** (~2 250 m).

#### Dónde falla `ox.geocode` (medido)

Nominatim resolvió `Plaza Foch, Quito` sin problema, pero **falló en las cinco intersecciones del escenario**: `Av. Amazonas y Av. Colón`, `Av. 6 de Diciembre y Av. Eloy Alfaro`, `Av. República de El Salvador y Portugal`, `Av. Shyris y Naciones Unidas` y `Av. Orellana y Av. 12 de Octubre` (todas devolvieron `InsufficientResponseError`). Por eso el respaldo por grafo no es opcional: con él las cinco se resuelven y quedan a **5–14 m** de las coordenadas que usa `rutas.py`. La caché guarda esas cinco para que la demo no vuelva a depender de internet.

### Sistema de control

Las dos tools devuelven texto, nunca excepciones:

| Caso | Respuesta |
|---|---|
| "Recoge en el Mc Donald's" | `estado: "ambiguo"` con las 3 sucursales (parroquia y dirección) |
| Entrega en Cumbayá | `en_cobertura: false`, `motivo: "…2250 m del mapa de calles…"` |
| Restaurante que no existe | `estado: "no_encontrado"`
| Dirección que no se puede ubicar | `{"error": "No se pudo ubicar la direccion", "falta": [...]}` |

### Limitaciones conocidas

- **Cobertura por distancia, no por polígono.** El paquete no trae polígonos de parroquias: para direcciones se usa la cercanía al grafo (300 m). Una dirección puede estar dentro de una parroquia cubierta y aun así quedar lejos del grafo (o al revés).
- **`ox.geocode` falla con intersecciones** y con direcciones del catastro sin numeración normalizada; de ahí el respaldo por grafo. Las direcciones donde falla quedan anotadas en el notebook de top_k.
- **Las tres McDonald's son locales distintos**, no un error de datos: el catastro las registra por separado y por eso hay que preguntar a cuál va el repartidor.
- **La caché es estática:** si cambia una dirección, hay que borrar su entrada de `cache/geocode.json` para que se vuelva a resolver.

### Coordinación con P1

- `en_cobertura(lugar)` devuelve `(bool, motivo)`. Hoy `rutas.py` valida con su propio `MAX_METROS_AL_GRAFO = 300`; cuando P1 la integre, puede reemplazar esa validación por esta función sin cambiar el contrato `Lugar`.
- Los `Lugar` de fichas llevan `parroquia`; los de dirección la llevan en `None` y `fuente: "geocode"` o `"interseccion"`.
- Las opciones de una búsqueda ambigua llevan un campo extra `direccion` (fuera del contrato `Lugar`) solo para que el asistente pueda preguntar cuál. `rutas.py` no lo usa.