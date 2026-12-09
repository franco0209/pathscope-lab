# PathScope

Análisis riguroso y reproducible de campañas de medición de pérdida de trayecto (LoRa y otros
enlaces sub-GHz): de los logs crudos a modelos ajustados y validados.

Estado: en desarrollo temprano. El diseño completo está en `../software_proyecto.md`.

## Desarrollo

```bash
uv sync
uv run pytest
uv run ruff check .
uv run mypy
```

## Incluido hoy
- Modelo de espacio libre.
- Ajuste log-distancia por mínimos cuadrados (PL0, n, σ).
- Generador de datos sintéticos con parámetros conocidos, para validar los ajustes.
