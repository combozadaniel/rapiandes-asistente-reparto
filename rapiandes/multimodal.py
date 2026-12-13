
"""
multimodal.py - Agente Multimodal de RapiAndes (P3).

Lee la imagen de una comanda con Gemini Vision y extrae sus datos
en formato JSON, sin completar información ilegible o enmascarada.
"""

import base64
import json
import re
from pathlib import Path

from PIL import Image
from langchain.tools import tool
from langchain_core.messages import HumanMessage

from rapiandes.config import IMAGENES, llm


IMAGEN_PRUEBA = IMAGENES / "comanda_RA-2041.png"

PROMPT_EXTRACCION = """
Eres un agente especializado en lectura de comandas de RapiAndes.

Analiza la imagen y extrae exclusivamente la información visible.
Devuelve un objeto JSON válido, sin explicaciones ni bloques Markdown.

Utiliza exactamente estas claves:
{
    "codigo": "código del pedido",
    "restaurante": "nombre del restaurante",
    "productos": ["lista de productos visibles"],
    "tipo": "caliente, fria o helada",
    "preparacion_min": 0,
    "direccion_entrega": "dirección visible",
    "referencia": "referencia visible o null",
    "telefono": "teléfono tal como aparece o null"
}

REGLAS:
- No inventes, completes ni deduzcas datos que no sean legibles.
- Si un dato no aparece o no puede leerse, utiliza null.
- Conserva los asteriscos u otros caracteres que oculten dígitos
  del teléfono. Nunca intentes reconstruirlos.
- No confundas la dirección de entrega con la dirección
  del restaurante.
- El tiempo de preparación debe ser un número entero en minutos.
- El tipo de comida debe corresponder a caliente, fria o helada.
- Los productos deben aparecer como una lista de textos.
- Devuelve únicamente el JSON.
"""


def _obtener_texto_respuesta(respuesta) -> str:
    """Convierte la respuesta de Gemini en texto plano."""

    contenido = respuesta.content

    if isinstance(contenido, str):
        return contenido

    if isinstance(contenido, list):
        partes = []

        for elemento in contenido:
            if isinstance(elemento, dict) and elemento.get("type") == "text":
                partes.append(elemento.get("text", ""))

        return "\n".join(partes)

    return str(contenido)


def _extraer_json(texto: str) -> dict:
    """Obtiene el objeto JSON de la respuesta del modelo."""

    texto = texto.strip()

    # Elimina posibles delimitadores Markdown.
    texto = re.sub(r"^```(?:json)?\s*", "", texto)
    texto = re.sub(r"\s*```$", "", texto)

    inicio = texto.find("{")
    fin = texto.rfind("}")

    if inicio == -1 or fin == -1:
        raise ValueError("Gemini no devolvió un objeto JSON válido.")

    return json.loads(texto[inicio:fin + 1])


def extraer_datos_comanda(ruta_imagen: str | Path = IMAGEN_PRUEBA) -> dict:
    """
    Lee una imagen de comanda y devuelve sus datos estructurados.
    """

    ruta = Path(ruta_imagen)

    if not ruta.is_absolute():
        ruta = (Path.cwd() / ruta).resolve()

    if not ruta.exists():
        raise FileNotFoundError(f"No existe la imagen: {ruta}")

    # Comprueba que el archivo sea una imagen válida.
    with Image.open(ruta) as imagen:
        imagen.verify()

    extension = ruta.suffix.lower()

    tipos_mime = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }

    mime_type = tipos_mime.get(extension)

    if mime_type is None:
        raise ValueError(f"Formato de imagen no admitido: {extension}")

    # Codifica la imagen para enviarla a Gemini.
    imagen_bytes = ruta.read_bytes()
    imagen_base64 = base64.b64encode(imagen_bytes).decode("utf-8")
    imagen_data_uri = f"data:{mime_type};base64,{imagen_base64}"

    mensaje = HumanMessage(
        content=[
            {
                "type": "text",
                "text": PROMPT_EXTRACCION,
            },
            {
                "type": "image_url",
                "image_url": {
                    "url": imagen_data_uri,
                },
            },
        ]
    )

    respuesta = llm.invoke([mensaje])
    texto = _obtener_texto_respuesta(respuesta)
    datos = _extraer_json(texto)

    campos_esperados = {
        "codigo",
        "restaurante",
        "productos",
        "tipo",
        "preparacion_min",
        "direccion_entrega",
        "referencia",
        "telefono",
    }

    faltantes = campos_esperados - datos.keys()

    if faltantes:
        raise ValueError(
            f"Faltan campos en la respuesta de Gemini: {sorted(faltantes)}"
        )

    return datos


@tool
def leer_comanda(ruta_imagen: str = str(IMAGEN_PRUEBA)) -> str:
    """
    Lee una fotografía de una comanda de RapiAndes y extrae
    código, restaurante, productos, tipo de comida, preparación,
    dirección de entrega, referencia y teléfono.
    No inventa información que no sea visible.
    """

    try:
        datos = extraer_datos_comanda(ruta_imagen)

        return json.dumps(
            {
                "estado": "correcto",
                "datos_comanda": datos,
            },
            ensure_ascii=False,
            indent=2,
        )

    except FileNotFoundError as error:
        return f"No se pudo leer la comanda: {error}"

    except Exception as error:
        return f"No se pudo completar la lectura de la comanda: {error}"


if __name__ == "__main__":
    print("=" * 60)
    print("PRUEBA DEL AGENTE MULTIMODAL - RAPIANDES")
    print("=" * 60)

    resultado = leer_comanda.invoke({})

    print("\nResultado de la extracción:")
    print(resultado)
