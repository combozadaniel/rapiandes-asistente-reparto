
"""
registro.py - Agente de Registro de RapiAndes (P3).

Registra rutas en archivos TXT y valida los campos obligatorios
establecidos en la sección 11 de las políticas de la plataforma.

Interfaz compatible con el orquestador P4:
- registrar_ruta
- repartidor
- vehiculo
- pedidos
- orden_paradas
- km
- minutos
- pago_usd
"""

import math
import re
from datetime import datetime

from langchain.tools import tool

from rapiandes.config import SALIDAS


VEHICULOS_VALIDOS = {"moto", "bicicleta"}


# ---------------------------------------------------------
# 1. Validación de listas
# ---------------------------------------------------------

def _validar_lista_texto(
    valores: list[str] | None,
    nombre: str,
) -> tuple[list[str], list[str]]:
    """Valida que una lista contenga al menos un texto válido."""

    if not isinstance(valores, list) or not valores:
        return [], [f"Debe proporcionar al menos un elemento en {nombre}."]

    errores = []

    for indice, valor in enumerate(valores, start=1):
        if not isinstance(valor, str) or not valor.strip():
            errores.append(
                f"El elemento {indice} de {nombre} no contiene texto válido."
            )

    if errores:
        return [], errores

    return [valor.strip() for valor in valores], []


# ---------------------------------------------------------
# 2. Validación específica de pedidos
# ---------------------------------------------------------

def _validar_pedidos(
    pedidos: list[str] | None,
) -> tuple[list[str], list[str]]:
    """
    Comprueba que cada pedido incluya código, restaurante y dirección.

    Formato esperado:
    Código: RA-2041 | Restaurante: Nombre | Dirección: Dirección
    """

    pedidos_validados, errores = _validar_lista_texto(
        pedidos,
        "pedidos",
    )

    if errores:
        return [], errores

    campos_obligatorios = {
        "código": r"c[oó]digo\s*:\s*([^|]+)",
        "restaurante": r"restaurante\s*:\s*([^|]+)",
        "dirección": r"direcci[oó]n\s*:\s*(.+)",
    }

    for indice, pedido in enumerate(pedidos_validados, start=1):
        for nombre, patron in campos_obligatorios.items():
            coincidencia = re.search(
                patron,
                pedido,
                flags=re.IGNORECASE,
            )

            if not coincidencia or not coincidencia.group(1).strip():
                errores.append(
                    f"El pedido {indice} no contiene un "
                    f"{nombre} válido."
                )

    if errores:
        return [], errores

    return pedidos_validados, []


# ---------------------------------------------------------
# 3. Validación de datos de ruta
# ---------------------------------------------------------

def validar_datos_ruta(
    repartidor: str,
    vehiculo: str,
    pedidos: list[str] | None,
    orden_paradas: list[str] | None,
    km: float,
    minutos: float,
    pago_usd: float,
) -> tuple[dict | None, list[str]]:
    """Comprueba que estén presentes todos los datos obligatorios."""

    faltantes = []

    if not isinstance(repartidor, str) or not repartidor.strip():
        faltantes.append("Nombre del repartidor")

    vehiculo = (
        vehiculo.strip().lower()
        if isinstance(vehiculo, str)
        else ""
    )

    if not vehiculo:
        faltantes.append("Vehículo (moto o bicicleta)")
    elif vehiculo not in VEHICULOS_VALIDOS:
        faltantes.append(
            "Vehículo inválido: debe ser moto o bicicleta"
        )

    pedidos_validados, errores_pedidos = _validar_pedidos(pedidos)
    faltantes.extend(errores_pedidos)

    orden_validado, errores_orden = _validar_lista_texto(
        orden_paradas,
        "orden de paradas",
    )
    faltantes.extend(errores_orden)

    valores_numericos = {
        "Kilómetros totales": km,
        "Minutos totales": minutos,
        "Pago estimado": pago_usd,
    }

    for nombre, valor in valores_numericos.items():
        if not isinstance(valor, (int, float)) or isinstance(valor, bool):
            faltantes.append(f"{nombre}: debe ser un número")
        elif not math.isfinite(valor):
            faltantes.append(f"{nombre}: debe ser un número finito")
        elif valor <= 0:
            faltantes.append(f"{nombre}: debe ser mayor que cero")

    if faltantes:
        return None, faltantes

    datos = {
        "repartidor": repartidor.strip(),
        "vehiculo": vehiculo,
        "pedidos": pedidos_validados,
        "orden_paradas": orden_validado,
        "km": float(km),
        "minutos": float(minutos),
        "pago_usd": float(pago_usd),
    }

    return datos, []


# ---------------------------------------------------------
# 4. Generación del contenido del registro
# ---------------------------------------------------------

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

    for numero, pedido in enumerate(datos["pedidos"], start=1):
        lineas.append(f"{numero}. {pedido}")

    lineas.extend([
        "",
        "ORDEN DE PARADAS:",
    ])

    for numero, parada in enumerate(datos["orden_paradas"], start=1):
        lineas.append(f"{numero}. {parada}")

    lineas.extend([
        "",
        f"Kilómetros totales: {datos['km']:.2f} km",
        f"Minutos totales: {datos['minutos']:.2f} min",
        f"Pago estimado: USD {datos['pago_usd']:.2f}",
        "",
        "=" * 40,
    ])

    return "\n".join(lineas)


# ---------------------------------------------------------
# 5. Herramienta de registro compatible con P4
# ---------------------------------------------------------

@tool
def registrar_ruta(
    repartidor: str = "",
    vehiculo: str = "",
    pedidos: list[str] | None = None,
    orden_paradas: list[str] | None = None,
    km: float = 0.0,
    minutos: float = 0.0,
    pago_usd: float = 0.0,
) -> str:
    """
    Registra una ruta de RapiAndes en un archivo TXT.

    Requiere:
    - Nombre del repartidor.
    - Vehículo (moto o bicicleta).
    - Lista de pedidos. Cada elemento debe contener:
      Código: <código> | Restaurante: <nombre> | Dirección: <dirección>
    - Orden de paradas.
    - Kilómetros totales.
    - Minutos totales.
    - Pago estimado.

    Si falta algún dato, informa cuál debe completarse.
    No registra rutas incompletas.
    """

    datos, faltantes = validar_datos_ruta(
        repartidor=repartidor,
        vehiculo=vehiculo,
        pedidos=pedidos,
        orden_paradas=orden_paradas,
        km=km,
        minutos=minutos,
        pago_usd=pago_usd,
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


# ---------------------------------------------------------
# 6. Pruebas independientes del módulo
# ---------------------------------------------------------

if __name__ == "__main__":

    print("=" * 60)
    print("PRUEBA DEL AGENTE DE REGISTRO - RAPIANDES")
    print("=" * 60)

    print("\n1. Prueba de validación con vehículo faltante:")

    resultado = registrar_ruta.invoke({
        "repartidor": "Repartidor de prueba",
        "pedidos": [
            "Código: RA-2041 | Restaurante: Los Motes De La Cordero | "
            "Dirección: Av. Amazonas y Av. Colón, edificio de oficinas, piso 4"
        ],
        "orden_paradas": [
            "Los Motes De La Cordero",
            "Av. Amazonas y Av. Colón",
        ],
        "km": 2.5,
        "minutos": 15,
        "pago_usd": 2.38,
    })

    print(resultado)
