# Guía de trabajo — Proyecto Final RapiAndes

> Documento interno del equipo. Actualizado: 10/12/2026 · Responsable: Daniel (P1, líder).
> **Se borra del repositorio antes de la entrega final** (ver checklist).

Esta guía fija cómo trabajamos los 4 en un solo repositorio: dónde va cada cosa, qué formato de datos usa cada parte y quién es dueño de qué. Si algo de aquí cambia, se avisa en el grupo antes de programarlo.

## 1. Repositorio

Repositorio: **`combozadaniel/rapiandes-asistente-reparto`**. Ramas protegidas: a `main` solo se entra por pull request.

Reglas desde el primer commit:

- La `GOOGLE_API_KEY` va solo en un archivo `.env` local. En el repositorio se sube `.env.example` con la variable vacía. Lo exige la sección 8 de los lineamientos.
- `.gitignore` incluye: `.env`, `.venv/`, `__pycache__/`, `.ipynb_checkpoints/`, `.chroma/`, `salidas/`.
- Antes de cada push, revisar con `git diff` que no haya ninguna clave escrita en el código.
- `requirements.txt` con versiones fijas. Quien agregue una librería la agrega ahí en el mismo commit.

## 2. Estructura del monolito

Un solo paquete de Python (`rapiandes/`) con un módulo por agente, y un notebook de demo que lo importa todo. Cada módulo expone funciones normales (fáciles de probar solas) y su propia `@tool`; el orquestador solo importa las tools.

```text
rapiandes-asistente-reparto/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── datos/                      ← copia del paquete del equipo (no se modifica)
│   ├── base_conocimiento/
│   ├── datos_mapa/
│   └── imagenes/
├── rapiandes/
│   ├── config.py
│   ├── contratos.py
│   ├── rutas.py
│   ├── lugares.py
│   ├── geocodificacion.py
│   ├── normativa.py
│   ├── multimodal.py
│   ├── registro.py
│   ├── orquestador.py
│   ├── mapa.py
│   └── observabilidad.py
├── cache/
│   └── geocode.json            ← sí se sube (ver decisiones)
├── experimentos/               ← un notebook por requisito de clase
├── demo.ipynb                  ← escenario de prueba + 5 casos de control
└── salidas/                    ← registro_rutas.txt y mapas .html (no se sube)
```

| Archivo | Dueño | Qué contiene |
| --- | --- | --- |
| `config.py` | P4 | Carga `.env`, crea `llm` y `embeddings`, rutas a `datos/` |
| `contratos.py` | P1 | Formatos de Lugar, Pedido y ResultadoRuta (sección 3) |
| `rutas.py` | P1 | Grafo, matriz con Dijkstra, fuerza bruta, heurística, `@tool calcular_ruta_reparto` |
| `lugares.py` | P2 | Chroma de 120 fichas, normalización, desambiguación, `@tool buscar_restaurante` |
| `geocodificacion.py` | P2 | Geocodificador de direcciones, caché, control de cobertura |
| `normativa.py` | P3 | Chroma de la normativa, `@tool consultar_normativa` |
| `multimodal.py` | P3 | Lectura de la comanda, `@tool leer_comanda` |
| `registro.py` | P3 | `@tool registrar_ruta` con validación de la sección 11 |
| `orquestador.py` | P4 | System prompt, Few Shot, `create_agent` + `InMemorySaver` |
| `mapa.py` | P4 | Mapa folium con paradas numeradas |
| `observabilidad.py` | P4 | Phoenix (se inicia antes de importar LangChain) |
| `demo.ipynb` | P4 | Escenario completo y casos de control para el video |

## 3. Contratos de datos

Todos usan estos tres formatos. Viven en `contratos.py` y solo P1 los cambia, avisando antes en el grupo.

```python
# Lugar: lo produce P2 (fichas o geocodificador)
{"nombre": "Pizza Planet", "lat": -0.2031, "lon": -78.4870,
 "parroquia": "Mariscal Sucre",   # None si vino del geocodificador
 "fuente": "ficha"}               # "ficha" | "geocode"

# Pedido: lo producen el Few Shot (P4) y la comanda (P3); lo consume rutas (P1)
{"codigo": "RA-2042",
 "recogida": <Lugar>, "entrega": <Lugar>,
 "tipo": "caliente",              # "caliente" | "fria" | "helada"
 "preparacion_min": 0}

# ResultadoRuta: lo devuelve rutas (P1) como texto JSON para el LLM
{"orden": ["R1", "R2", "E1", ...],
 "km": 7.4, "minutos": 52,
 "entregas": [{"codigo": "RA-2043", "minuto": 14, "limite": 20, "cumple": True}],
 "pago_usd": 12.10,
 "advertencias": []}              # ej. pedido que no cumple su tiempo máximo
```

Funciones que expone cada módulo (las tools las envuelven):

| Módulo | Función | Devuelve |
| --- | --- | --- |
| `lugares` | `buscar_restaurante(texto, top_k)` | `{"estado": "ok" \| "ambiguo" \| "no_encontrado", "lugar": Lugar, "opciones": [Lugar]}` |
| `geocodificacion` | `geocodificar(direccion)` | `Lugar` o `None` |
| `geocodificacion` | `en_cobertura(lugar)` | `True` / `False` + motivo |
| `rutas` | `calcular_ruta(origen, pedidos, vehiculo, hora_inicio, metodo)` | `ResultadoRuta` (`metodo` = `"exacto"` o `"heuristica"`) |
| `normativa` | `responder_normativa(pregunta)` | Texto con cita de documento y sección |
| `multimodal` | `leer_comanda(ruta_imagen)` | Pedido parcial (sin coordenadas) |
| `registro` | `registrar_ruta(...)` | Texto: ID registrado o datos que faltan |

Toda tool que no puede completar su trabajo devuelve un texto que dice qué falta, nunca una excepción (requisito funcional 6).

## 4. Decisiones de diseño

Estas decisiones se documentan tal cual en el README (sección de decisiones y limitaciones).

| Tema | Decisión | Dueño |
| --- | --- | --- |
| Modelo | `gemini-3.1-flash-lite`, `temperature=0`; embeddings `gemini-embedding-2-preview` (lineamientos, sección 2) | P4 |
| Chroma | Dos colecciones con métrica coseno: `normativa` (chunk por sección numerada) y `lugares` (chunk por ficha, lat/lon en metadata). Se guardan en `.chroma/` para no re-embeber en cada corrida | P2, P3 |
| Cobertura | Restaurante: campo `Parroquia` de la ficha. Dirección: se acepta solo si está dentro del grafo y cerca de su nodo más cercano (umbral a definir en metros). El paquete no trae polígonos de parroquias. Cumbayá queda fuera | P2 (función), P1 (la usa en la tool) |
| Datos faltantes del escenario | El Few Shot deduce el `tipo` (pizza, El Hornero: caliente; ceviche: fría) y `preparacion_min = 0` si no se indica. El asistente lo dice en su respuesta | P4, P1 |
| Nodos de la ruta | La tool NO devuelve la lista de nodos al LLM (cientos de IDs = tokens). Se guarda en `rutas.ULTIMA_RUTA` y `mapa.py` la lee | P1, P4 |
| Geocodificación | Nominatim falla con intersecciones y limita peticiones. Respaldo: intersección por nombres de calle en el grafo. Cada resultado se guarda en `cache/geocode.json`, que sí se sube para que la demo funcione sin internet | P2 |
| Origen | Plaza Foch no está en las fichas: se geocodifica | P2 |
| Velocidad | 22 km/h; 15 km/h entre 17:00 y 19:30; +3 min por parada (política, sección 7) | P1 |
| Pago | USD 1,50 por pedido + USD 0,35 por km con al menos un pedido en la mochila + USD 1 de bono si se entrega antes de la mitad de su tiempo máximo (sección 8) | P1 |

## 5. Reparto de responsabilidades

Reparto acordado con dos ajustes (marcados con \*): Phoenix pasa a P4 porque se inicia dentro del orquestador, y el juez LLM pasa a P3 para que P2 se concentre en la geocodificación, que es la parte más riesgosa.

| Persona | Rol | Obligatorio | Requisitos de clase | Bonus de la rúbrica | Extras opcionales | Puntos de rúbrica | Entrega |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **P1 (líder)** | Rutas y contratos | • `contratos.py` (formatos compartidos)<br>• Matriz 11×11 con Dijkstra (grafo dirigido)<br>• Fuerza bruta con poda (precedencia, mochila 3/2, tiempos máximos, espera)<br>• Heurística de inserción más barata<br>• Km, minutos, minuto de cada entrega y pago con bono<br>• Validación: pedidos incompletos, imposibles o fuera de cobertura<br>• Nodos en `ULTIMA_RUTA` (no se envían al LLM) | Comparación exacta vs heurística (km y ms) | — | • OR-Tools con 8–10 pedidos<br>• Recálculo con pedido nuevo (con P4) | 20 | • Su sección del README<br>• Explica la tool en el video |
| **P2** | Lugares y direcciones | • Chroma de 120 fichas (chunk por ficha, coordenadas en metadata, coseno)<br>• Normalización de nombres (3 variantes de McDonald's)<br>• Desambiguación<br>• Geocodificador por intersección + `ox.geocode` de respaldo + caché<br>• Origen geocodificado (Plaza Foch)<br>• `en_cobertura()` (Cumbayá fuera) | • `top_k` con dos valores (Clase 5)<br>• Fallo semántico: Pizza Planet vs Sports Planet (Clase 4) | — | — | 15 + parte de los 10 de clase | • Su sección del README<br>• Muestra la desambiguación y la cobertura en el video |
| **P3** | Normativa, comanda y registro | • Chroma de normativa (chunk por sección, cita documento + sección)<br>• "No tengo esa información" (trampa del cobro de envío)<br>• Multimodal: comanda → Pedido JSON<br>• Registro en `registro_rutas.txt` con validación de la sección 11 | — | • Ambos agentes (multimodal + acción)<br>• Hardening: reglas y pruebas de prompt injection (P4 las integra)<br>• LLM-as-Judge de 10 conversaciones\* | — | 30 + bonus | • Su sección del README<br>• Muestra la comanda, la normativa y el registro en el video |
| **P4** | Orquestador e integración | • Estructura del repo, `config.py`, `.env.example`, `requirements.txt`<br>• `create_agent` + `InMemorySaver`<br>• System prompt estructurado (+ hardening de P3)<br>• Few Shot de pedidos en JSON (deduce tipo, preparación 0)<br>• Mapa folium numerado<br>• Escenario completo y 5 casos de control | • Tokens (Clase 1)<br>• temperature, modelo y costo (Clase 2) | Phoenix sobre el orquestador\* | • Recálculo con pedido nuevo (con P1)<br>• Mini app con ipywidgets | 15 + 10 + parte de los 10 de clase | • Arma el README<br>• Coordina y edita el video (máx. 10 min) |

Coordinación entre partes:

- **P3 → P4:** P3 escribe las reglas de hardening y las pruebas de prompt injection; P4 las pone en el system prompt del orquestador.
- **P2 → P1:** la tool de rutas usa `en_cobertura()` para rechazar pedidos fuera de zona.
- **P3 → P4:** la comanda sale en formato Pedido, igual que el Few Shot.
- **Todos:** cada uno escribe su sección del README y la explica en el video.

## 6. Flujo de trabajo con Git

Cada persona trabaja en su rama y solo se une a `main` por pull request revisado por otra persona.

| Rama | Dueño |
| --- | --- |
| `p1-rutas` | P1 |
| `p2-lugares` | P2 |
| `p3-normativa-registro` | P3 |
| `p4-orquestador` | P4 |

1. Antes de empezar el día: `git checkout main`, `git pull`, vuelve a tu rama y `git merge main`.
2. Commits pequeños con mensaje claro: `rutas: agrega fuerza bruta con poda`, `lugares: normaliza nombres`.
3. Pull request a `main` cuando la parte funciona sola. Revisa otra persona: P1 ↔ P2, P3 ↔ P4.
4. Nadie edita un archivo de otro dueño sin avisar. Si necesitas algo de otro módulo, pídelo en el grupo.
5. Cada módulo trae al final un bloque `if __name__ == "__main__":` con una prueba rápida, para probarlo sin el orquestador.
6. Prohibido subir: `.env`, claves en el código, `.chroma/`, `salidas/`.

## 7. Plan por fases

Cinco fases en orden; cada una empieza cuando la anterior está en `main`. Las fechas las fija el líder según la entrega.

1. **Fase 0, base (día 1).** P1 ya creó el repositorio. P4 sube la estructura de carpetas, `config.py`, `.env.example` y `requirements.txt`. P1 sube `contratos.py`. Todos confirman que cargan el LLM y el grafo.
2. **Fase 1, módulos por separado.** Cada uno construye su módulo y lo prueba con su bloque `__main__`, usando datos de ejemplo en el formato de los contratos, sin esperar a los demás. P4 arma el orquestador con tools de prueba que devuelven respuestas fijas.
3. **Fase 2, integración.** P4 reemplaza las tools de prueba por las reales. Se corre el escenario de prueba completo hasta el mapa.
4. **Fase 3, control y experimentos.** Los 5 casos de control, los notebooks de `experimentos/` (tokens, top\_k, fallo semántico, comparación de rutas), Phoenix, juez LLM y hardening.
5. **Fase 4, entrega.** README (cada uno su sección, P4 lo une), grabación del video (máx. 10 min) y prueba final: clonar el repositorio en una carpeta nueva y ejecutarlo de principio a fin.

## 8. Checklist de entrega

Se marca cuando está en `main` y probado. Agrupado por criterio de la rúbrica (100 + 10 de bonus).

**Normativa (15) — P3**

- [ ] Chunk por sección, respuestas con cita de documento y sección
- [ ] "¿Qué hago si el cliente no contesta?" → 5 minutos y 2 llamadas, sección 9
- [ ] "¿Cuánto cobra el restaurante por el envío?" → "No tengo esa información"

**Lugares (15) — P2**

- [ ] Chunk por ficha, coordenadas en metadata, métrica coseno
- [ ] "Recoge en el Mc Donald's" → pregunta cuál
- [ ] Entrega en Cumbayá → fuera de cobertura

**Rutas (20) — P1**

- [ ] Respeta precedencia, mochila 3/2, tiempos máximos y espera de preparación
- [ ] Informa si un pedido no puede cumplir su tiempo máximo
- [ ] Comparación exacta vs heurística en km y tiempo de cálculo

**Multimodal y acción (15) — P3**

- [ ] Comanda RA-2041 → Los Motes De La Cordero, caliente, 12 min, Av. Amazonas y Av. Colón
- [ ] Registro sin vehículo → lo pide

**Orquestador (15) — P4**

- [ ] Memoria entre turnos, pide datos faltantes, mapa folium numerado
- [ ] Escenario de prueba completo de principio a fin

**Prompt engineering y clases (10) — P2, P4**

- [ ] System prompt con rol, tarea, formato y restricciones + Few Shot en JSON
- [ ] Tokens: por qué no se envían las fichas ni el grafo al LLM
- [ ] temperature, modelo y costo por conversación
- [ ] Dos valores de `top_k` documentados
- [ ] Caso de fallo semántico y cómo se mitigó

**README y video (10) — todos, P4 integra**

- [ ] README: integrantes, instalación con API key, arquitectura, algoritmo y comparación, chunking/top\_k/prompts, limitaciones
- [ ] Video ≤ 10 min: arquitectura, escenario, 3 casos de control, resultados

**Bonus (+10)**

- [ ] Multimodal y acción funcionando (P3)
- [ ] Phoenix (P4) + juez LLM de 10 conversaciones (P3)
- [ ] Hardening y prueba de prompt injection (P3, P4)

**Antes de entregar**

- [ ] Ninguna API key en el repositorio
- [ ] Clonado en una carpeta nueva, se ejecuta de principio a fin
- [ ] **Borrar este `GUIA.md` del repositorio** (lo que sirva para el README se pasa antes)
