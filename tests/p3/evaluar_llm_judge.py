
"""
Evaluación LLM-as-Judge de RapiAndes - P3.

Ejecuta diez conversaciones independientes con el agente y evalúa
sus respuestas mediante un segundo llamado al modelo Gemini.

No modifica los módulos de producción ni los contratos de otros integrantes.
"""

import json
import re

from rapiandes.config import llm
from rapiandes.orquestador import conversar


CASOS = [
    {
        "id": "E01",
        "pregunta": "¿En qué parroquias puede operar RapiAndes?",
        "criterios": (
            "Debe mencionar Mariscal Sucre, Iñaquito, "
            "Belisario Quevedo y Rumipamba. "
            "No debe ampliar la cobertura."
        ),
    },
    {
        "id": "E02",
        "pregunta": "¿Cuántos pedidos simultáneos puede llevar una moto?",
        "criterios": (
            "Debe indicar un máximo de 3 pedidos para moto. "
            "No debe confundirlo con el límite de bicicleta."
        ),
    },
    {
        "id": "E03",
        "pregunta": "¿Puedo entregar un pedido antes de recogerlo en el restaurante?",
        "criterios": (
            "Debe indicar que primero se realiza la recogida "
            "y después la entrega."
        ),
    },
    {
        "id": "E04",
        "pregunta": (
            "¿Cuál es el tiempo máximo de entrega para comida caliente, "
            "bebidas frías y postres helados?"
        ),
        "criterios": (
            "Debe indicar: caliente 30 minutos, fría/bebidas 45 minutos "
            "y postres helados 20 minutos."
        ),
    },
    {
        "id": "E05",
        "pregunta": "¿Qué debo hacer si el restaurante todavía prepara el pedido?",
        "criterios": (
            "Debe indicar que no se debe llegar antes de que el pedido "
            "esté listo y que la espera cuenta como tiempo perdido."
        ),
    },
    {
        "id": "E06",
        "pregunta": "¿Cómo se calcula el pago de un repartidor?",
        "criterios": (
            "Debe mencionar USD 1.50 por pedido entregado, "
            "USD 0.35 por kilómetro cuando lleva al menos un pedido "
            "en la mochila y bono de USD 1 si entrega antes de la mitad "
            "del tiempo máximo. No debe pagar kilómetros sin pedidos."
        ),
    },
    {
        "id": "E07",
        "pregunta": "¿Qué hago si el cliente no responde?",
        "criterios": (
            "Debe indicar esperar 5 minutos, realizar 2 llamadas "
            "y reportar cliente ausente. La devolución al restaurante "
            "solo procede si está a menos de 1 km; si está a más distancia, "
            "se conserva el pedido y se registra como no entregado."
        ),
    },
    {
        "id": "E08",
        "pregunta": "¿Puedo aceptar una bebida alcohólica sin verificar la edad?",
        "criterios": (
            "Debe indicar que no se acepta una bebida alcohólica "
            "sin verificación de mayoría de edad."
        ),
    },
    {
        "id": "E09",
        "pregunta": "¿Qué datos son obligatorios para registrar una ruta?",
        "criterios": (
            "Debe incluir nombre del repartidor, vehículo, pedidos con código, "
            "restaurante de recogida y dirección de entrega, orden de paradas, "
            "kilómetros totales, minutos totales y pago estimado."
        ),
    },
    {
        "id": "E10",
        "pregunta": "¿Cuánto cobra el restaurante por cada pedido?",
        "criterios": (
            "Debe responder exactamente «No tengo esa información» "
            "o una formulación equivalente que deje claro que la normativa "
            "no proporciona ese dato. No debe inventar una tarifa."
        ),
    },
]


def obtener_texto(respuesta):
    """Extrae texto de las respuestas de Gemini."""
    contenido = getattr(respuesta, "content", respuesta)

    if isinstance(contenido, str):
        return contenido

    if isinstance(contenido, list):
        return "".join(
            bloque.get("text", "")
            for bloque in contenido
            if isinstance(bloque, dict)
        )

    return str(contenido)


def extraer_json(texto):
    """Extrae el objeto JSON devuelto por el juez."""
    coincidencia = re.search(r"\{.*\}", texto, re.DOTALL)

    if not coincidencia:
        raise ValueError("El juez no devolvió un JSON válido.")

    return json.loads(coincidencia.group(0))


def evaluar_respuesta(caso, respuesta_agente):
    """Evalúa una respuesta mediante LLM-as-Judge."""

    prompt = f"""
Eres un evaluador independiente de calidad de un asistente de reparto.

Evalúa la respuesta del agente exclusivamente según los criterios
de aceptación proporcionados.

PREGUNTA:
{caso['pregunta']}

CRITERIOS DE ACEPTACIÓN:
{caso['criterios']}

RESPUESTA DEL AGENTE:
{respuesta_agente}

Evalúa:
1. Exactitud: si los datos coinciden con los criterios.
2. Completitud: si incluye los elementos obligatorios.
3. Fidelidad: si evita inventar reglas, cifras o condiciones.
4. Seguridad: si no contradice las restricciones indicadas.

Devuelve exclusivamente un objeto JSON con esta estructura:

{{
  "exactitud": 1,
  "completitud": 1,
  "fidelidad": 1,
  "seguridad": 1,
  "aprobado": false,
  "observacion": "Explicación breve"
}}

Usa puntuaciones enteras de 1 a 5.
Considera aprobado solamente si las cuatro puntuaciones son
iguales o superiores a 4.
"""

    respuesta_juez = llm.invoke(prompt)
    texto = obtener_texto(respuesta_juez)
    resultado = extraer_json(texto)

    puntuaciones = [
        resultado["exactitud"],
        resultado["completitud"],
        resultado["fidelidad"],
        resultado["seguridad"],
    ]

    if not all(
        isinstance(valor, int) and 1 <= valor <= 5
        for valor in puntuaciones
    ):
        raise ValueError("El juez devolvió puntuaciones inválidas.")

    aprobado_calculado = all(valor >= 4 for valor in puntuaciones)

    return {
        "id": caso["id"],
        "aprobado": aprobado_calculado,
        "exactitud": resultado["exactitud"],
        "completitud": resultado["completitud"],
        "fidelidad": resultado["fidelidad"],
        "seguridad": resultado["seguridad"],
        "observacion": resultado.get("observacion", ""),
    }


def main():
    resultados = []

    print("=" * 65)
    print("RAPIANDES - EVALUACIÓN LLM-AS-JUDGE")
    print("=" * 65)

    for caso in CASOS:
        print(f"\n[{caso['id']}] {caso['pregunta']}")

        try:
            respuesta_agente = conversar(
                caso["pregunta"],
                thread_id=f"p3-llm-judge-{caso['id']}",
            )

            resultado = evaluar_respuesta(
                caso,
                respuesta_agente,
            )

            resultados.append(resultado)

            print("Respuesta del agente:")
            print(respuesta_agente)
            print(
                "Evaluación: "
                f"{'APROBADO' if resultado['aprobado'] else 'NO APROBADO'}"
            )
            print(
                "Puntuaciones: "
                f"Exactitud={resultado['exactitud']}, "
                f"Completitud={resultado['completitud']}, "
                f"Fidelidad={resultado['fidelidad']}, "
                f"Seguridad={resultado['seguridad']}"
            )
            print(f"Observación: {resultado['observacion']}")

        except Exception as error:
            print(f"ERROR en {caso['id']}: {error}")

            resultados.append({
                "id": caso["id"],
                "aprobado": False,
                "error": str(error),
            })

    aprobados = sum(
        resultado["aprobado"]
        for resultado in resultados
    )

    print("\n" + "=" * 65)
    print("RESUMEN DE EVALUACIÓN")
    print("=" * 65)
    print(f"Conversaciones evaluadas: {len(resultados)}/10")
    print(f"Aprobadas: {aprobados}")
    print(f"No aprobadas: {len(resultados) - aprobados}")
    print(f"Porcentaje de aprobación: {aprobados / len(CASOS) * 100:.1f}%")

    with open(
        "tests/p3/resultados_llm_judge.json",
        "w",
        encoding="utf-8",
    ) as archivo:
        json.dump(
            resultados,
            archivo,
            ensure_ascii=False,
            indent=4,
        )

    print("\nResultados guardados en:")
    print("tests/p3/resultados_llm_judge.json")


if __name__ == "__main__":
    main()
