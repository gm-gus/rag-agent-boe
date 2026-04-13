# rag-agent-boe

Agentic RAG sobre el **Boletín Oficial del Estado (BOE)** usando LangGraph, Docling y MongoDB.

## Estructura del proyecto

```
rag-agent-boe/
├── my-agent/
│   ├── ingestion/
│   │   ├── downloader.py   # Descarga PDFs del BOE desde boe.es
│   │   └── parser.py       # Procesamiento con Docling + chunking (WIP)
│   ├── utils/
│   │   ├── state.py        # AgentState del grafo LangGraph
│   │   ├── nodes.py        # Nodos: router, retriever, generator
│   │   └── tools.py        # Herramientas LangChain del agente
│   └── agent.py            # Construcción y export del grafo
├── tests/
│   ├── conftest.py         # Fixtures compartidas (XML sumario BOE sintético)
│   └── ingestion/
│       └── test_downloader.py
├── scripts/
│   └── ingest.py           # Script orquestador descarga → parseo → indexación (WIP)
├── data/pdfs/              # Caché local de PDFs descargados (gitignored)
├── .env                    # Variables de entorno (ver sección Configuración)
├── pyproject.toml
└── langgraph.json
```

## Requisitos

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) como gestor de paquetes
- [Ollama](https://ollama.com/) instalado localmente con los modelos:
  ```bash
  ollama pull nomic-embed-text   # embeddings
  ollama pull qwen2.5:7b         # generación
  ```
- MongoDB (Atlas con Vector Search, o instancia local)

## Configuración

Copia `.env` y ajusta los valores:

```env
# MongoDB
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=boe_rag
MONGODB_COLLECTION=boe_chunks

# Ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_LLM_MODEL=qwen2.5:7b
```

## Instalación

```bash
uv sync
uv sync --dev   # incluye dependencias de test
```

## Pipeline de ingesta

### `my-agent/ingestion/downloader.py`

Descarga PDFs del BOE desde la API pública de `boe.es`.

**Funciones principales:**

| Función | Descripción |
|---------|-------------|
| `download_boe(fecha)` | Descarga todos los PDFs del sumario de un día (`"YYYY-MM-DD"`) en `data/pdfs/<fecha>/`. Usa caché local. |
| `download_boe_range(inicio, fin)` | Itera sobre un rango de fechas llamando a `download_boe` por día. |

**Detalles de implementación:**
- El sumario del día se obtiene del XML de `https://www.boe.es/diario_boe/xml.php?id=BOE-S-YYYYMMDD`
- Cada petición HTTP usa retry con **backoff exponencial** (3 intentos, delays 1s → 2s → 4s)
- Si el PDF ya existe en `data/pdfs/<fecha>/`, se omite la descarga (**caché**)
- Los errores de descarga individuales se registran como warnings sin cancelar el resto

**Ejemplo de uso:**
```python
from ingestion.downloader import download_boe, download_boe_range

# Un día
paths = download_boe("2024-01-15")

# Rango
paths = download_boe_range("2024-01-01", "2024-01-31")
```

## Tests

El proyecto sigue un enfoque **TDD**. Los tests se ejecutan con `pytest` y cubren el módulo de ingesta.

### Ejecutar tests

```bash
# Todos los tests
uv run pytest tests/ -v

# Con cobertura
uv run pytest tests/ --cov=ingestion.downloader --cov-report=term-missing
```

### Estructura de tests

```
tests/
├── conftest.py                      # Fixture sumario_xml_str — XML BOE sintético realista
└── ingestion/
    └── test_downloader.py
        ├── TestFechaToId            # Conversión de fecha ISO a ID BOE
        ├── TestExtractPdfUrls       # Parsing del XML de sumario
        ├── TestGetWithRetry         # Lógica HTTP con reintentos y backoff
        ├── TestDownloadBoe          # Descarga, caché y manejo de errores
        └── TestDownloadBoeRange     # Iteración sobre rangos de fechas
```

**17 tests · 94% cobertura** en `downloader.py`

### Estrategia de mocking

- `requests.get` → mockeado con `unittest.mock.patch` (sin red real)
- `time.sleep` → mockeado para que los tests de retry sean instantáneos
- Filesystem → `tmp_path` de pytest (directorio temporal limpiado automáticamente)
- `DATA_DIR` → parcheado con `patch.object(downloader, "DATA_DIR", tmp_path)`
