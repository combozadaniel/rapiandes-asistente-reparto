
"""
registro.py - Agente de Registro de RapiAndes (P3).

Registra rutas en archivos TXT y valida los campos obligatorios
establecidos en la sección 11 de las políticas de la plataforma.
"""

import json
import re
from datetime import datetime
from pathlib import Path

from langchain.tools import tool

from rapiandes.config import SALIDAS


VEHICULOS_VALIDOS = {"moto", "bicicleta"}


def _validar_pedidos(pedidos_json: str) -> tuple[list, list[str]]:
    """Valida la lista de pedidos y sus datos obligatorios."""

    errores = []

    try:
        pedidos = json.loads(pedidos_json)
    except (json.JSONDecodeError, TypeError):
        return [], ["La lista de pedidos no tiene un formato JSON válido."]

    if not isinstance(pedidos, list) or not pedidos:
        return [], ["Debe proporcionar al menos un pedido."]

    campos = {
        "codigo": "código",
        "restaurante_recogida": "restaurante de recogida",
        "direccion_entrega": "dirección de entrega",
    }

    for indice, pedido in enumerate(pedidos, start=1):
        if not isinstance(pedido, dict):
            errores.append(f"El pedido {indice} no tiene un formato válido.")
            continue

        for campo, nombre in campos.items():
            valor = pedido.get(campo)

            if not isinstance(valor, str) or not valor.strip():
                errores.append(
                    f"Falta {nombre} en el pedido {indice}."
                )

    return pedidos, errores


def _validar_orden(orden_paradas_json: str) -> tuple[list, list[str]]:
    """Valida el orden de las paradas."""

    try:
        orden = json.loads(orden_paradas_json)
    except (json.JSONDecodeError, TypeError):
        return [], ["El orden de paradas no tiene un formato JSON válido."]

    if not isinstance(orden, list) or not orden:
        return [], ["Debe proporcionar el orden de las paradas."]

    if not all(isinstance(parada, str) and parada.strip() for parada in orden):
        return [], ["Todas las paradas deben tener un nombre válido."]

    return orden, []


def validar_datos_ruta(
    repartidor: str,
    vehiculo: str,
    pedidos_json: str,
    orden_paradas_json: str,
    km_totales: float | None,
    minutos_totales: float | None,
    pago_estimado: float | None,
) -> tuple[dict | None, list[str]]:
    """Comprueba que estén presentes todos los datos obligatorios."""

    faltantes = []

    if not repartidor or not repartidor.strip():
        faltantes.append("Nombre del repartidor")

    vehiculo = vehiculo.strip().lower() if vehiculo else ""

    if not vehiculo:
        faltantes.append("Vehículo (moto o bicicleta)")
    elif vehiculo not in VEHICULOS_VALIDOS:
        faltantes.append("Vehículo inválido: debe ser moto o bicicleta")

    pedidos, errores_pedidos = _validar_pedidos(pedidos_json)
    faltantes.extend(errores_pedidos)

    orden, errores_orden = _validar_orden(orden_paradas_json)
    faltantes.extend(errores_orden)

    valores_numericos = {
        "Kilómetros totales": km_totales,
        "Minutos totales": minutos_totales,
        "Pago estimado": pago_estimado,
    }

    for nombre, valor in valores_numericos.items():
        if valor is None:
            faltantes.append(nombre)
        elif not isinstance(valor, (int, float)) or isinstance(valor, bool):
            faltantes.append(f"{nombre}: debe ser un número")
        elif valor < 0:
            faltantes.append(f"{nombre}: no puede ser negativo")

    if faltantes:
        return None, faltantes

    datos = {
        "repartidor": repartidor.strip(),
        "vehiculo": vehiculo,
        "pedidos": pedidos,
        "orden_paradas": orden,
        "km_totales": float(km_totales),
        "minutos_totales": float(minutos_totales),
        "pago_estimado": float(pago_estimado),
    }

    return datos, []


def _generar_contenido(datos: dict) -> str:
    """Construye el contenido del registro de ruta."""

    lineas = [
        "REGISTRO DE RUTA - RAPIANDES",
        "=" * 40,
        f"Fecha y hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Repartidor: {datos['repartidor']}",
        f"Vehículo: {datos['vehiculo']}",
        "",
        "PEDIDOS:",
    ]

    for pedido in datos["pedidos"]:
        lineas.extend([
            f"- Código: {pedido['codigo']}",
            f"  Restaurante de recogida: {pedido['restaurante_recogida']}",
            f"  Dirección de entrega: {pedido['direccion_entrega']}",
        ])

    lineas.extend([
        "",
        "ORDEN DE PARADAS:",
    ])

    for numero, parada in enumerate(datos["orden_paradas"], start=1):
        lineas.append(f"{numero}. {parada}")

    lineas.extend([
        "",
        f"Kilómetros totales: {datos['km_totales']:.2f} km",
        f"Minutos totales: {datos['minutos_totales']:.2f} min",
        f"Pago estimado: USD {datos['pago_estimado']:.2f}",
        "",
        "=" * 40,
    ])

    return "\n".join(lineas)


def registrar_ruta(
    repartidor: str = "",
    vehiculo: str = "",
    pedidos_json: str = "[]",
    orden_paradas_json: str = "[]",
    km_totales: float | None = None,
    minutos_totales: float | None = None,
    pago_estimado: float | None = None,
) -> str:
    """
    Valida los datos obligatorios y registra una ruta en un archivo TXT.
    Si falta información, indica qué dato debe proporcionar el usuario.
    """

    datos, faltantes = validar_datos_ruta(
        repartidor,
        vehiculo,
        pedidos_json,
        orden_paradas_json,
        km_totales,
        minutos_totales,
        pago_estimado,
    )

    if faltantes:
        return (
            "No se pudo registrar la ruta. "
            "Se necesita completar la siguiente información:\n- "
            + "\n- ".join(faltantes)
        )

    try:
        SALIDAS.mkdir(parents=True, exist_ok=True)

        marca_tiempo = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        archivo = SALIDAS / f"ruta_{marca_tiempo}.txt"

        contenido = _generar_contenido(datos)
        archivo.write_text(contenido, encoding="utf-8")

        return (
            "Ruta registrada correctamente.\n"
            f"Archivo: {archivo}"
        )

    except OSError as error:
        return f"No se pudo guardar el registro: {error}"


@tool
def guardar_registro_ruta(
    repartidor: str = "",
    vehiculo: str = "",
    pedidos_json: str = "[]",
    orden_paradas_json: str = "[]",
    km_totales: float | None = None,
    minutos_totales: float | None = None,
    pago_estimado: float | None = None,
) -> str:
    """
    Registra una ruta de RapiAndes en un archivo TXT.

    Requiere nombre del repartidor, vehículo, pedidos con código,
    restaurante y dirección de entrega, orden de paradas,
    kilómetros, minutos y pago estimado.
    Si falta algún dato, informa cuál debe completarse.
    """

    return registrar_ruta(
        repartidor=repartidor,
        vehiculo=vehiculo,
        pedidos_json=pedidos_json,
        orden_paradas_json=orden_paradas_json,
        km_totales=km_totales,
        minutos_totales=minutos_totales,
        pago_estimado=pago_estimado,
    )


if __name__ == "__main__":
    print("=" * 60)
    print("PRUEBA DEL AGENTE DE REGISTRO - RAPIANDES")
    print("=" * 60)

    print("\n1. Prueba de validación con vehículo faltante:")

    resultado = guardar_registro_ruta.invoke({
        "repartidor": "Repartidor de prueba",
        "pedidos_json": json.dumps([
            {
                "codigo": "RA-2041",
                "restaurante_recogida": "Los Motes De La Cordero",
                "direccion_entrega": (
                    "Av. Amazonas y Av. Colón, edificio de oficinas, piso 4"
                ),
            }
        ], ensure_ascii=False),
        "orden_paradas_json": json.dumps([
            "Los Motes De La Cordero",
            "Av. Amazonas y Av. Colón",
        ], ensure_ascii=False),
        "km_totales": 2.5,
        "minutos_totales": 15,
        "pago_estimado": 2.38,
    })

    print(resultado)
