"""
observabilidad.py - Trazas con Phoenix (P4)
IMPORTANTE: este modulo se importa ANTES que LangChain.
"""
try:
    import phoenix as px
    from phoenix.otel import register

    sesion = px.launch_app()
    tracer_provider = register(project_name="rapiandes", auto_instrument=True)
    print(f"Phoenix activo en: {sesion.url}")
except Exception as e:
    print(f"Phoenix no se pudo iniciar ({e}). El sistema sigue sin trazas.")