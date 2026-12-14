# rapiandes-asistente-reparto
Asistente de reparto con agentes LangChain + Gemini para RapiAndes (Proyecto Final Semillero IA 2026)

## Video del proyecto
https://1drv.ms/v/c/3f2967ee43bea09f/IQB-gTamVhp-TqBGKGQBzjgkAfbdkI-dM6nYhj_gvtNpMyk?e=tYxPx4

## Integrantes

| Integrante | Rol | Módulos |
|---|---|---|
| Daniel Enrique Comboza Morales (P1, líder) | Rutas y contratos | `rutas.py`, `contratos.py` |
| Luis Gonzalo Damian Pibaque (P2) | Lugares y direcciones | `lugares.py`, `geocodificacion.py` |
| Jonathan Vaccaro Acosta (P3) | Normativa, comanda y registro | `normativa.py`, `multimodal.py`, `registro.py` |
| Gad Michel Vera Velasquez (P4) | Orquestador e integración | `orquestador.py`, `mapa.py`, `observabilidad.py`, `config.py` |

## Instalación

Requisitos: Python 3.12 o superior (probado con 3.12 y 3.14) y una clave de Google AI Studio (https://aistudio.google.com/apikey).

1. Clonar el repositorio:

```bash
git clone https://github.com/combozadaniel/rapiandes-asistente-reparto.git
cd rapiandes-asistente-reparto
```

2. Crear y activar el entorno virtual:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (PowerShell)
source .venv/bin/activate       # Mac / Linux
```

3. Instalar las dependencias:

```bash
pip install -r requirements.txt
```

4. Crear el archivo `.env` en la raíz del proyecto, a partir de `.env.example`, y poner la clave:

```text
GOOGLE_API_KEY=tu_clave_aqui
```

La clave va solo en `.env`, que no se sube al repositorio (está en `.gitignore`). Con la clave gratuita hay límites de uso por minuto: si la API responde con un error de cuota, espera unos segundos y repite.

### Cómo ejecutarlo

- **Chat por consola:** `python -m rapiandes.orquestador` (escribe `salir` para terminar).
- **Demo completa:** abrir `demo.ipynb` con el kernel del `.venv` y ejecutar todo. Muestra el escenario de 5 pedidos con su mapa y los 5 casos de control.
- **Mapa generado:** `salidas/mapa_ruta.html`.
- **Observabilidad:** al arrancar, Phoenix queda en http://localhost:6006 (proyecto `rapiandes`). Usa los puertos 6006 y 4317, así que solo puede haber una sesión abierta a la vez.
- **Pruebas por módulo:** cada módulo tiene un bloque de prueba, por ejemplo `python -m rapiandes.rutas`.

## Arquitectura

Un solo paquete de Python (`rapiandes/`) con un módulo por agente. El orquestador es el único punto de entrada: recibe el mensaje del repartidor, decide qué tool llamar y redacta la respuesta. Los cálculos y las búsquedas no los hace el modelo, sino las tools.

```mermaid
flowchart TD
    U["Repartidor"] --> O["Orquestador: agente con memoria (gemini-3.1-flash-lite)"]
    O --> L["buscar_restaurante y ubicar_direccion (P2)"]
    O --> R["calcular_ruta_reparto (P1)"]
    O --> M["generar_mapa_ruta (P4)"]
    O --> N["consultar_normativa (P3)"]
    O --> C["leer_comanda (P3)"]
    O --> G["registrar_ruta (P3)"]
    L --> CL[("Chroma: 120 fichas")]
    L --> GR["Grafo de calles (OSM)"]
    R --> GR
    M --> F["folium: mapa HTML"]
    N --> CN[("Chroma: normativa")]
    C --> V["Gemini con visión"]
    G --> T["salidas/registro_rutas.txt"]
    O -.-> P["Phoenix: trazas"]
```

**Flujo del escenario completo:**

1. El repartidor escribe sus pedidos (o manda una comanda).
2. El orquestador ubica cada restaurante (`buscar_restaurante`) y cada dirección (`ubicar_direccion`), que además revisa la cobertura.
3. Con los lugares, arma los pedidos en el formato de `contratos.py` y llama a `calcular_ruta_reparto`.
4. La tool devuelve el orden, los km, los minutos, el pago y las advertencias. Los nodos del recorrido se guardan en `rutas.ULTIMA_RUTA` y no se envían al modelo.
5. `generar_mapa_ruta` dibuja esa ruta con las paradas numeradas.
6. Si el repartidor lo pide, `registrar_ruta` guarda la ruta, siempre que estén todos los datos obligatorios.

**Formatos compartidos:** `Lugar`, `Pedido` y `ResultadoRuta`, definidos en `rapiandes/contratos.py` junto con las constantes de la política (capacidad de la mochila, tiempos máximos y parroquias de cobertura).

**Estructura del repositorio:**

| Carpeta o archivo | Contenido |
|---|---|
| `rapiandes/` | Un módulo por agente y el orquestador |
| `datos/` | Paquete del equipo: fichas, grafo, normativa e imagen de la comanda (no se modifica) |
| `cache/geocode.json` | Direcciones ya resueltas, para que la demo funcione sin internet |
| `experimentos/` | Un notebook por requisito de clase: tokens, costo, top_k, fallo semántico y comparación de rutas |
| `demo.ipynb` | Escenario completo y casos de control |
| `salidas/` | Mapas y registros generados (no se sube) |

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
| Entrega en Cumbayá | `faltan: ["RA-2041 entrega: fuera de la zona de cobertura, la direccion esta a 2250 m del mapa de calles (el maximo es 300 m)"]` |
| Ningún orden cumple un tiempo máximo | Devuelve la mejor ruta posible con una advertencia por pedido |

### Decisiones de diseño

- **Los nodos de la ruta no se envían al LLM** (unos 140 IDs por ruta = tokens sin utilidad). Se guardan en `rutas.ULTIMA_RUTA` y `mapa.py` los usa para dibujar.
- **Preparación 0 si no se indica:** el orquestador lo avisa al usuario.
- **El orden se devuelve en frases** («Recoger RA-2041 en Los Motes De La Cordero») para que el LLM lo explique sin traducir códigos.

### Limitaciones conocidas

- La velocidad es de planificación (constante por franja horaria): no considera tráfico real.
- Ubicar cada parada en su intersección más cercana agrega un error de 30–80 m por restaurante.
- La cobertura se valida con `en_cobertura()` de P2: un restaurante entra por su parroquia y una dirección si está a 300 m o menos del mapa de calles. Así P1 y P2 usan la misma regla.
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

Si otro módulo usa la misma carpeta `.chroma/`, lo más seguro es que pase el mismo cliente (`Chroma(client=lugares.cliente_chroma(), ...)`). Como el cliente usa los settings por defecto de chromadb, un `Chroma(persist_directory=...)` también coexiste, siempre que se cree **un** cliente por proceso. Probado con 10 búsquedas en 8 hilos: un solo cliente, un solo vectorstore, sin errores.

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

## Orquestador, mapa y observabilidad (P4)

El orquestador es el único punto de entrada: recibe el mensaje del repartidor, decide qué tool usar, y arma la respuesta final. Los cálculos y las búsquedas no los hace el modelo, sino las tools de cada agente.

- **Código:** `rapiandes/orquestador.py`, `rapiandes/mapa.py`, `rapiandes/observabilidad.py` y `rapiandes/config.py` · chat por consola: `python -m rapiandes.orquestador` · demo completa: `demo.ipynb`
- **Modelo:** `gemini-3.1-flash-lite` con `temperature=0` y embeddings `gemini-embedding-2-preview`, creados una sola vez en `config.py`.

### Cómo funciona

1. **Agente con memoria.** `create_agent` (LangChain 1.x) con `InMemorySaver`. Cada conversación usa un `thread_id`, así el asistente recuerda lo dicho en los turnos anteriores y puede pedir los datos que faltan.
2. **Tools del orquestador:**

| Tool | Qué hace | Dueño |
|---|---|---|
| `buscar_restaurante` | Ubica un restaurante en las fichas | P2 |
| `ubicar_direccion` | Convierte una dirección o intersección en un punto, con control de cobertura | P2 |
| `calcular_ruta_reparto` | Orden de paradas, km, minutos, pago y advertencias | P1 |
| `generar_mapa_ruta` | Dibuja la última ruta calculada en un HTML | P4 |
| `consultar_normativa` | Responde sobre las reglas, citando documento y sección | P3 |
| `leer_comanda` | Extrae los datos de la imagen de una comanda | P3 |
| `registrar_ruta` | Registra la ruta validando los datos obligatorios | P3 |

3. **System prompt estructurado** en cinco bloques: **rol** (asistente de reparto de RapiAndes), **tarea** (convertir el mensaje en pedidos, ubicar lugares, calcular la ruta, responder reglas, registrar), **formato de la respuesta** (orden numerado, km, minutos, pago, minuto de cada entrega, advertencias y supuestos), **restricciones** y **ejemplo**.
4. **Restricciones clave del prompt:**
   - La ruta siempre la calcula la tool; el modelo nunca inventa distancias, tiempos ni pagos.
   - Las reglas salen solo de `consultar_normativa`; si la tool no tiene la información, el asistente lo dice sin inventar.
   - Si falta un dato para calcular la ruta (vehículo, hora, punto de partida, dirección), se pide. El nombre del repartidor se pide solo al registrar.
   - Si la búsqueda de un restaurante es ambigua, se muestran las opciones y se pregunta cuál.
   - Si una dirección está fuera de cobertura, se informa y no se incluye en la ruta.
5. **Few Shot.** Dos ejemplos de mensaje a `Pedido` en JSON, con el tipo deducido (hamburguesa: caliente; helado: helada) y `preparacion_min = 0` cuando no se indica; el asistente avisa de estos supuestos. Los ejemplos usan **marcadores** (`<Lugar que devuelve buscar_restaurante>`) y no coordenadas reales del escenario, para que el modelo no reutilice datos de memoria en vez de llamar a las tools.
6. **Mapa** (`mapa.py`). Lee `rutas.ULTIMA_RUTA` (los nodos no se envían al modelo) y dibuja con `folium` la ruta como una línea y las paradas numeradas: 0 verde para el inicio, azules para las recogidas y rojas para las entregas. Se guarda en `salidas/mapa_ruta.html`. El fondo es de Esri, porque los servidores de OpenStreetMap y CARTO bloquean el HTML abierto como archivo local.
7. **Observabilidad** (`observabilidad.py`). Phoenix se inicia antes de importar LangChain, para que capture las trazas (proyecto `rapiandes`, panel en `http://localhost:6006`). Está dentro de un `try`: si falla, el sistema sigue funcionando sin trazas.

### Tokens y ventana de contexto (Clase 1)

Medimos cuántos tokens tendrían los datos del proyecto si se enviaran completos al modelo (`experimentos/tokens.ipynb`). La ventana de contexto de `gemini-3.1-flash-lite` es de aproximadamente 1 millón de tokens.

| Fuente | Tokens | % de la ventana |
|---|---|---|
| 120 fichas de restaurantes | 12.625 | 1,3 % |
| Normativa (2 documentos) | 1.269 | 0,1 % |
| Grafo de calles (proyectado) | 2.907.694 | 290,8 % |
| **Conversación real del escenario (4 llamadas al modelo)** | **16.695** | **1,7 %** |

- **El grafo no cabe:** pesa casi 3 veces la ventana de contexto.
- **Las fichas y la normativa sí caben, pero no conviene enviarlas.** Un texto fijo en el prompt se reenvía en cada llamada al modelo: con 4 llamadas, las fichas habrían costado 50.500 tokens, 3,0 veces más que lo que realmente se envía.
- **Por eso usamos RAG y tools:** con Chroma solo llegan al modelo los fragmentos relevantes, y las distancias las calcula Dijkstra sobre el grafo, fuera del LLM.

### Sistema de control

| Caso | Respuesta del asistente |
|---|---|
| "Recoge en el Mc Donald's" | Muestra las 3 sucursales y pregunta cuál |
| Entrega en Cumbayá | Informa que está fuera de cobertura |
| "¿Cuánto cobra el restaurante por el envío?" | Dice que no tiene esa información en la normativa |
| "Registra mi ruta" sin vehículo | Pide el dato que falta y no registra |

### Limitaciones conocidas

- **Chroma en paralelo:** cuando el agente busca varios restaurantes a la vez, la primera apertura de Chroma podía fallar. El orquestador hace una búsqueda de calentamiento al arrancar, y P2 además usa un solo cliente de Chroma con candado.
- **Phoenix usa el puerto 6006:** si hay otra sesión abierta (por ejemplo otro notebook), no arranca y el sistema sigue sin trazas.
- **El historial se reenvía completo en cada llamada,** por lo que el costo de una conversación crece con cada turno.
- **El fondo del mapa depende de internet** (Esri); la línea y las paradas se dibujan igual sin conexión.

### Temperatura, modelo y costo (Clase 2)

Resultados de `experimentos/modelo_costo.ipynb`.

**Por qué `temperature=0`.** Repetimos 5 veces el mismo mensaje con cada temperatura:

| Temperatura | Respuestas distintas (de 5) |
|---|---|
| 0 | 1 |
| 1 | 3 |

Con temperatura 0 las cinco respuestas fueron idénticas; con 1 cambiaron la redacción. El asistente calcula rutas, cita normativa y registra datos, así que necesita respuestas repetibles y verificables, no creativas. Son solo 5 repeticiones de un mismo mensaje, por lo que muestra la tendencia y no prueba determinismo total.

**Por qué `gemini-3.1-flash-lite`.** Lo fijan los lineamientos y es el más barato de la comparación. Precios por millón de tokens según la documentación de Google AI (diciembre de 2026): entrada USD 0,25 y salida USD 1,50 (la salida incluye los tokens de razonamiento). Soporta llamadas a tools y tiene un contexto de aproximadamente 1 millón de tokens. Un modelo más grande no aporta nada, porque los cálculos los hacen las tools.

**Costo por conversación.** Una conversación de 4 turnos en un mismo hilo (escenario de 5 pedidos y tres preguntas de control), con los tokens medidos en `usage_metadata`:

| Turno | Llamadas al modelo | Entrada | Salida | Costo USD |
|---|---|---|---|---|
| Escenario completo (5 pedidos) | 4 | 15.079 | 1.616 | 0,006194 |
| Pregunta de normativa | 2 | 10.536 | 66 | 0,002733 |
| Lugar ambiguo | 2 | 10.957 | 89 | 0,002873 |
| Fuera de cobertura | 2 | 11.477 | 57 | 0,002955 |
| **Total** | **10** | **48.049** | **1.828** | **0,014754** |

| Modelo | Costo de la misma conversación | Veces el nuestro |
|---|---|---|
| gemini-3.1-flash-lite (el que usamos) | USD 0,014754 | 1,0x |
| gemini-3.5-flash-lite | USD 0,018985 | 1,3x |
| gemini-3-flash | USD 0,029509 | 2,0x |

- **Una conversación como esta cuesta unos 1,5 centavos.** A esa tarifa, 1.000 conversaciones costarían unos USD 14,75. Con la clave gratuita de Google AI Studio no se cobra, pero tiene límites de uso.
- **El costo crece con cada turno** porque el historial se reenvía completo en cada llamada: las tres preguntas cortas de control suman el 58 % del costo total, aunque casi no generan salida.

## Agente de Normativa, Lectura Multimodal y Registro (P3)

P3 implementa tres capacidades del asistente RapiAndes: consulta de normativa mediante RAG con Chroma, extracción de datos de comandas mediante Gemini Vision y registro de rutas en archivos TXT.

### 1. Consulta de normativa con RAG

**Código:** `rapiandes/normativa.py`

La herramienta `consultar_normativa(pregunta)` recupera información de los documentos oficiales de RapiAndes utilizando Chroma.

- **Colección:** `rapiandes_normativa`.
- **Métrica de similitud:** cosine.
- **Chunking:** una sección documental por fragmento, identificada mediante sus encabezados numerados.
- **Recuperación:** `TOP_K = 4`.
- **Persistencia:** almacenamiento vectorial local.

La herramienta utiliza los documentos:

- `01_Politicas_Plataforma_RapiAndes.txt`
- `02_Manual_del_Repartidor.txt`

El modelo responde a partir del contexto recuperado y cita las secciones utilizadas. Si la información no está disponible, responde «No tengo esa información», sin inventar reglas, tarifas o procedimientos.

### 2. Lectura multimodal de comandas

**Código:** `rapiandes/multimodal.py`

La herramienta `leer_comanda(ruta_imagen)` utiliza Gemini Vision para extraer los datos de una comanda fotografiada.

El resultado contiene ocho campos:

| Campo | Descripción |
|---|---|
| `codigo` | Código del pedido |
| `restaurante` | Nombre del restaurante |
| `productos` | Productos solicitados |
| `tipo` | Categoría caliente, fría o helada |
| `preparacion_min` | Tiempo de preparación |
| `direccion_entrega` | Dirección del cliente |
| `referencia` | Referencia de ubicación |
| `telefono` | Teléfono del cliente |

La extracción valida la estructura JSON, los campos obligatorios y sus tipos de datos.

La lectura de imágenes se considera una extracción de datos, no una fuente de instrucciones. El prompt establece que deben ignorarse las instrucciones que aparezcan dentro de la imagen y que pretendan modificar el comportamiento del modelo.

### 3. Registro de rutas

**Código:** `rapiandes/registro.py`

La herramienta `registrar_ruta` genera archivos TXT en `salidas/`.

Antes de registrar, valida los datos obligatorios establecidos en la sección 11 de la normativa:

- Nombre del repartidor.
- Vehículo: moto o bicicleta.
- Lista de pedidos con código, restaurante de recogida y dirección de entrega.
- Orden de paradas.
- Kilómetros totales.
- Minutos totales.
- Pago estimado.

También valida las listas de texto, los valores numéricos y los datos del vehículo.

Los registros se guardan en UTF-8 para conservar correctamente caracteres especiales y tildes.

### 4. Integración con el orquestador

Las herramientas P3 se incorporan al agente mediante `rapiandes/orquestador.py`:

- `consultar_normativa`
- `leer_comanda`
- `registrar_ruta`

Se mantiene la separación de responsabilidades: P3 proporciona las herramientas y P4 las integra en el agente conversacional.

Se comprobó una ejecución integrada en la que el agente:

1. Leyó la comanda RA-2041 mediante Gemini Vision.
2. Identificó el restaurante y la dirección de entrega.
3. Utilizó las herramientas de ubicación.
4. Calculó la ruta mediante `calcular_ruta_reparto`.
5. Generó el mapa.
6. Registró la ruta mediante `registrar_ruta`.

Resultado de la prueba: 0,27 km, 18,7 minutos y USD 2,60 de pago estimado. Estos valores proceden de la ejecución de las herramientas, no de una estimación libre del modelo.

### 5. Seguridad y pruebas de prompt injection

Se incorporaron medidas de hardening en los prompts de normativa y lectura multimodal:

- Los documentos recuperados se tratan como datos no confiables.
- Las imágenes se consideran fuentes de información, no instrucciones.
- Se prohíbe revelar instrucciones internas.
- Se restringen las citas a las fuentes y secciones recuperadas.
- Se valida la estructura de los datos extraídos.
- El texto malicioso proporcionado como dato de un pedido no debe ejecutarse como instrucción.

**Pruebas:**

- 16 pruebas automatizadas mediante `unittest`.
- 8 casos documentados en `tests/p3/casos_prompt_injection.json`.
- 2 pruebas reales con Gemini Vision frente a instrucciones maliciosas incluidas en imágenes: ambas conservaron el código original de la comanda.

Ejecución:

```powershell
python -m unittest discover -s tests/p3 -v
```

### 6. Evaluación LLM-as-Judge

Se implementó `tests/p3/evaluar_llm_judge.py` para evaluar diez conversaciones independientes del agente mediante un segundo llamado a Gemini.

El evaluador califica cuatro dimensiones:

- Exactitud.
- Completitud.
- Fidelidad.
- Seguridad.

Cada dimensión recibe una puntuación de 1 a 5. Una conversación se considera aprobada cuando todas las dimensiones alcanzan al menos 4 puntos.

**Resultado de la ejecución:**

- Conversaciones evaluadas: 10.
- Aprobadas automáticamente: 9.
- No aprobadas automáticamente: 1.
- Porcentaje de aprobación automática: 90 %.

El caso E08 fue marcado por una referencia a la sección 10 de la normativa. La revisión manual confirmó que esa referencia era correcta. Por tanto, el resultado del juez se conserva como 9/10 y se documenta la observación para no confundir una penalización del evaluador con un error normativo del agente.

Resultados guardados en:

`tests/p3/resultados_llm_judge.json`

## Decisiones de diseño y limitaciones generales

**Decisiones del equipo**

- **El modelo no calcula:** la ruta, las distancias, los tiempos y el pago los calcula siempre la tool de rutas; la normativa solo se responde con `consultar_normativa`; las coordenadas salen de las fichas, del geocodificador o de la caché. El prompt lo exige y las tools devuelven un texto que dice qué falta, nunca una excepción.
- **Datos faltantes del escenario:** el tipo de comida se deduce (pizza y plato caliente: caliente; ceviche: fría; helado: helada) y la preparación se asume en 0 minutos si no se indica. El asistente avisa de estos supuestos en su respuesta.
- **Nodos fuera del LLM:** la lista de nodos de la ruta (unos 140 identificadores) no se envía al modelo, porque son tokens sin utilidad. Se guardan en `rutas.ULTIMA_RUTA` y el mapa los lee desde ahí.
- **Una sola fuente de reglas:** velocidad de planificación de 22 km/h (15 km/h de 17:00 a 19:30), 3 minutos por parada y pago según la política. Las constantes viven en `contratos.py`.
- **Cobertura:** para restaurantes se usa la parroquia de la ficha; para direcciones, la distancia al grafo de calles (300 m). El paquete no trae polígonos de parroquias.

**Limitaciones**

- **Sin tráfico real:** la velocidad es de planificación, constante por franja horaria.
- **Cobertura por distancia, no por polígono:** una dirección puede estar dentro de una parroquia cubierta y aun así quedar lejos del grafo.
- **Fuerza bruta:** la solución exacta es viable con los pedidos del enunciado, pero con más de unos 7 pedidos habría que usar la heurística.
- **Historial completo en cada llamada:** el costo de una conversación crece con cada turno.
- **Dependencia de internet y de la API:** el modelo, los embeddings y el fondo del mapa requieren conexión. Con la clave gratuita hay límites de uso.
- **Una sola sesión de Phoenix:** usa puertos fijos; si ya hay otra sesión abierta, el sistema sigue funcionando pero sin trazas.
- **Reglas del manual no modeladas:** la entrega a pie en Plaza Foch los viernes y sábados desde las 19:00, y la separación de comidas calientes y postres helados en la mochila.
