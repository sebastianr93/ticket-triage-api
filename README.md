# ticket-triage-api

API de práctica para clasificar tickets de soporte con Claude. Recibe texto libre, sugiere una respuesta y registra el consumo de cada clasificación en SQLite. La sugerencia queda disponible para revisión humana. La aplicación no envía mensajes al cliente.

## Inicio rápido en Git Bash

Necesitás [uv](https://docs.astral.sh/uv/) y una terminal abierta en la carpeta que contiene `pyproject.toml`. Si ya usabas la fase 3, basta con copiar este README. Conservá tu `usage.sqlite3`.

```bash
uv python install 3.13
uv sync --locked
uv run pytest
uv run ruff check .
uv run --with uvicorn uvicorn app.main:app --reload
```

El último comando deja el servidor en primer plano. `uv` obtiene Uvicorn para esa ejecución sin modificar las dependencias del proyecto. La primera instalación requiere conexión. `app.main:app` identifica el módulo y la instancia de FastAPI. `--reload` reinicia el servidor al editar código.

Abrí [Swagger](http://127.0.0.1:8000/docs) o usá una segunda terminal para ejecutar los ejemplos. En Swagger elegí **Try it out**, **Execute** y leé **Server response → Response body**. La sección **Example Value** muestra datos ilustrativos.

### Probar sin créditos

```bash
curl -i http://127.0.0.1:8000/health
curl -i http://127.0.0.1:8000/usage
curl -i -X POST http://127.0.0.1:8000/tickets/classify \
  -H 'Content-Type: application/json' \
  -d '{"text":"Hola"}'
```

Esperá 200 con `{"status":"ok"}`, 200 con el acumulado y 422 por texto corto. Ninguna de estas solicitudes invoca a Claude. Los tests también funcionan sin credenciales reales.

### Habilitar una clasificación real

En la terminal del servidor, detenelo con Ctrl+C. Obtené una clave en [Claude Console](https://platform.claude.com/keys/api-keys) y verificá que tengas saldo. Ejecutá la primera línea por separado, pegá la clave cuando aparezca el aviso y presioná Enter. Git Bash oculta la entrada.

```bash
read -rsp "Clave de Anthropic: " ANTHROPIC_API_KEY
echo
export ANTHROPIC_API_KEY
uv run --with uvicorn uvicorn app.main:app --reload
```

La variable dura hasta que cierres la sesión de Git Bash o ejecutes `unset ANTHROPIC_API_KEY`. Reiniciá el servidor si cambiás la clave. `.env.example` documenta las variables. La app lee el entorno del proceso y no carga `.env` automáticamente. Mantené la clave fuera del código, las capturas y los comandos de curl. Revocá cualquier clave expuesta.

La siguiente llamada consume créditos. Usá un ticket ficticio.

```bash
curl -i -X POST http://127.0.0.1:8000/tickets/classify \
  -H 'Content-Type: application/json' \
  -d '{"text":"Me cobraron dos veces la cuota de diciembre."}'
```

## Contrato HTTP

| Ruta | Función |
|---|---|
| `GET /health` | Confirma que el proceso responde. No consulta a Claude ni comprueba la conexión actual a SQLite. |
| `POST /tickets/classify` | Recibe un objeto JSON con `text` de 10 a 2000 caracteres inclusive. |
| `GET /usage` | Lee las llamadas acumuladas en la base local, en total y por ruta. |

### Clasificación

Ejemplo ilustrativo de HTTP 200 sin uso de caché. Los tokens y el contenido varían entre llamadas.

```json
{
  "category": "billing",
  "priority": "medium",
  "summary": "El cliente informa un cobro duplicado en diciembre.",
  "suggested_reply": "¿Podrías indicarnos las fechas y los importes de ambos cargos?",
  "usage": {
    "input_tokens": 570,
    "output_tokens": 250,
    "cost_usd": "0.000182"
  }
}
```

Las categorías admitidas son `billing`, `technical`, `account` y `other`. Las prioridades son `low`, `medium`, `high` y `urgent`. Se pide un resumen de una oración. El esquema valida que sea texto, sin contar oraciones.

| HTTP | Qué ocurrió | Qué revisar |
|---|---|---|
| 422 | Falló la validación del cuerpo | Campo `text`, longitud y sintaxis JSON |
| 500 | Falta la clave o el modelo carece de tarifa | Entorno de la terminal y `app/pricing.py` |
| 502 | Salida inválida, interrupción o error general del proveedor | Campo `detail`, motivo de corte, acceso al modelo y saldo |
| 503 | Claude limitó las solicitudes | Respetar `Retry-After` cuando venga en la respuesta |
| 504 | Se agotó el tiempo de espera | Revisar conectividad antes de repetir |

### Consumo y persistencia

Con una base vacía, los contadores arrancan en cero y `by_endpoint` está vacío. Tras el único ejemplo exitoso anterior, el resultado sería el siguiente.

```json
{
  "total": {
    "calls": 1,
    "input_tokens": 570,
    "output_tokens": 250,
    "cost_usd": "0.000182"
  },
  "by_endpoint": {
    "/tickets/classify": {
      "calls": 1,
      "input_tokens": 570,
      "output_tokens": 250,
      "cost_usd": "0.000182"
    }
  }
}
```

Para comprobar persistencia, consultá `/usage`, reiniciá Uvicorn desde la misma carpeta y repetí la consulta. Los valores se conservan. Podés inspeccionar la base desde la raíz del proyecto.

```bash
uv run python -m sqlite3 usage.sqlite3
```

En el prompt `sqlite>` ejecutá cada sentencia y salí con `.quit`.

```sql
SELECT id, created_at, status, latency_ms, cost_usd, stop_reason FROM api_calls ORDER BY id;
SELECT endpoint, COUNT(*), SUM(input_tokens), SUM(output_tokens) FROM api_calls GROUP BY endpoint;
SELECT ROUND(AVG(latency_ms) / 1000.0, 3) FROM api_calls;
```

## Decisiones

1. **Rutas pequeñas y funciones síncronas.** `app/main.py` registra rutas y crea la tabla durante el arranque. El SDK y SQLite se usan en modo síncrono. FastAPI ejecuta estas rutas en un grupo de hilos. Así el ejemplo evita mezclar llamadas bloqueantes con rutas asíncronas.
2. **Configuración diferida.** `app/config.py` usa `BaseSettings` y `SecretStr`. La clave se exige al abrir el cliente después de validar el ticket. Esto permite consultar salud y consumo sin credenciales. `ANTHROPIC_MODEL` usa `claude-haiku-5-5` por defecto. Para cambiarlo, agregá primero las tarifas del nuevo modelo y verificá que admita salida estructurada.
3. **Contratos separados.** `app/schemas.py` usa Pydantic y `Literal` para validar categorías y prioridades. `Classification` describe lo que genera Claude. `TicketResponse` agrega las métricas calculadas por el backend. El modelo no elige el costo.
4. **Un único punto de integración.** `app/llm.py` llama a `client.messages.parse` con `output_format=Classification` y un máximo de 1024 tokens de salida. Solo acepta `end_turn` con salida válida. Un observador de la respuesta HTTP captura el consumo antes de que el SDK intente validar un JSON posiblemente truncado.
5. **Reintentos acotados.** El SDK tiene un timeout de 30 segundos y hasta dos reintentos. El tiempo total puede superar 30 segundos. El SDK gestiona errores transitorios como 429 y 5xx. La latencia registrada abarca el procesamiento de la clasificación y sus reintentos, excluyendo la escritura en SQLite.
6. **Privacidad y revisión.** El sistema trata el texto escapado dentro de `<ticket>` como datos. Estas medidas reducen el riesgo de obedecer instrucciones incrustadas. El ticket se transmite a Anthropic. La tabla y el log de métricas omiten su contenido. Una respuesta con JSON válido todavía puede afirmar que se abrió un caso sin que eso haya ocurrido. Revisá la sugerencia antes de usarla.
7. **Costo exacto según tarifas configuradas.** `app/pricing.py` usa `Decimal`. Para prompts de hasta 100.000 tokens, las tarifas del proyecto en USD por millón son 0,10 de entrada, 0,50 de salida, 0,125 de escritura de caché y 0,01 de lectura. Se multiplica cada contador por su tarifa, se suman los productos y se divide por un millón. En el ejemplo, `(570 × 0,10 + 250 × 0,50) / 1.000.000 = 0,000182`. El cálculo es una estimación local. No hay otra tarifa implementada para prompts mayores.
8. **SQLite y SQL parametrizado.** `app/db.py` abre una conexión por operación y usa parámetros `?` para los valores. La fecha se guarda en UTC. El costo viaja como cadena JSON y se guarda como `TEXT` para conservar precisión. SQL agrupa por endpoint e importe. Python multiplica cada importe por su cantidad y acumula con `Decimal`.
9. **Una fila por clasificación que llega al SDK.** El bloque `finally` registra también los fallos. Los reintentos internos cuentan juntos. Los 422, los errores previos de configuración y las consultas locales quedan fuera. Si falta consumo, se guarda `NULL`. Los totales suman solo lo conocido y pueden diferir de la factura.
10. **Tests aislados.** `tests/conftest.py` asigna un archivo temporal por prueba. `tests/test_classify.py` reemplaza la dependencia mediante `app.dependency_overrides` y usa `httpx2.MockTransport` para ejercitar el SDK sin red. `httpx2` llega como dependencia transitiva del entorno bloqueado. `tests/test_usage.py` comprueba agregaciones y reinicios. `tests/test_health.py` valida la ruta de salud.

## Preguntas de entrevista

**¿Cómo seguirías una solicitud desde el navegador?** Empezaría en `classify_ticket` de `main.py`, seguiría por `classify` y `capture_metrics` en `llm.py`, revisaría `calculate_cost` en `pricing.py` y terminaría en `record_call` de `db.py`. En C# lo compararía con una Minimal API, un cliente HTTP y un comando ADO.NET.

**¿Qué aporta `Depends`?** FastAPI resuelve la dependencia para cada solicitud. En pruebas puedo reemplazarla sin cambiar la ruta. En .NET se parece a cambiar el registro de un servicio en el contenedor de inyección durante una prueba de integración.

**¿Qué diferencia hay entre `with` y `finally`?** `with` delega la apertura y el cierre de un recurso a un gestor de contexto, parecido a `using`. `finally` ejecuta una acción al salir de un bloque incluso ante una excepción. Acá lo usamos para registrar métricas.

**¿Cómo detectarías una respuesta incompleta?** Verificaría el motivo de finalización y la validación del DTO. Un HTTP 200 del proveedor puede contener una generación cortada por `max_tokens`. La API en ese caso devuelve 502.

**¿Qué cambiarías antes de exponerla a terceros?** Esta versión es local y carece de autenticación de usuarios y cuotas. Agregaría control de acceso y límites de gasto, definiría cómo manejar fallas de escritura y evaluaría la concurrencia antes de elegir si mantener SQLite.

## Desarrollo

Consultá la [guía para contribuir](CONTRIBUTING.md) y el [historial de cambios](CHANGELOG.md). El flujo de [integración continua](.github/workflows/ci.yml) ejecuta Ruff y pytest en las propuestas de cambio y al actualizar main. No requiere una clave de Anthropic.
