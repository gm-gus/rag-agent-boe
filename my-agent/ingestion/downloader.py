"""
Descarga PDFs del Boletín Oficial del Estado desde la API de datos abiertos de boe.es.

API oficial (v2024):
  Sumario: GET https://boe.es/datosabiertos/api/boe/sumario/{YYYYMMDD}
           Header: Accept: application/xml
  Docs:    https://www.boe.es/datosabiertos/documentos/APIsumarioBOE.pdf
"""

import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

import requests

BOE_SUMARIO_URL = "https://boe.es/datosabiertos/api/boe/sumario/{fecha}"
DATA_DIR = Path(__file__).parents[2] / "data" / "pdfs"

_HEADERS = {"Accept": "application/xml"}


def _get_with_retry(url: str, max_retries: int = 3, **kwargs) -> requests.Response:
    """GET con backoff exponencial."""
    delay = 1.0
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, timeout=30, **kwargs)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                time.sleep(delay)
                delay *= 2
    raise RuntimeError(f"Error descargando {url} tras {max_retries} intentos: {last_exc}")


def _get_sumario_xml(fecha: str) -> ET.Element:
    """
    Llama a la API del BOE y devuelve el elemento raíz del XML de respuesta.

    Args:
        fecha: Fecha en formato YYYYMMDD.

    Returns:
        Elemento raíz <response> del XML.
    """
    url = BOE_SUMARIO_URL.format(fecha=fecha)
    resp = _get_with_retry(url, headers=_HEADERS)
    return ET.fromstring(resp.content)


def _extract_items(response: ET.Element, fecha: str) -> list[dict]:
    """
    Extrae los documentos del XML de respuesta de la API del BOE.

    Estructura XML esperada:
      <response>
        <status><code>200</code></status>
        <data>
          <sumario>
            <diario numero="130">
              <seccion codigo="1" nombre="I. Disposiciones generales">
                <departamento codigo="9562" nombre="MINISTERIO DE ...">
                  <epigrafe nombre="...">
                    <item>
                      <identificador>BOE-A-2024-10761</identificador>
                      <titulo>...</titulo>
                      <url_pdf ...>https://...</url_pdf>
                      <url_html>https://...</url_html>
                    </item>
                  </epigrafe>
                </departamento>
              </seccion>
            </diario>
          </sumario>
        </data>
      </response>
    """
    # Verificar código de estado de la respuesta
    code_elem = response.find("./status/code")
    if code_elem is not None and code_elem.text != "200":
        text_elem = response.find("./status/text")
        raise RuntimeError(
            f"API BOE devolvió error {code_elem.text}: {text_elem.text if text_elem is not None else ''}"
        )

    documentos = []

    for item in response.iter("item"):
        identificador_elem = item.find("identificador")
        if identificador_elem is None or not identificador_elem.text:
            continue

        num_boe = identificador_elem.text.strip()

        # URL del PDF viene directamente en el XML
        url_pdf_elem = item.find("url_pdf")
        pdf_url = url_pdf_elem.text.strip() if url_pdf_elem is not None and url_pdf_elem.text else ""

        titulo_elem = item.find("titulo")
        titulo = titulo_elem.text.strip() if titulo_elem is not None and titulo_elem.text else ""

        # Subir en el árbol para obtener sección y departamento
        seccion_codigo = ""
        organismo = ""

        # Buscar la <seccion> y <departamento> que contienen este item
        for seccion in response.iter("seccion"):
            if item in list(seccion.iter("item")):
                seccion_codigo = seccion.get("codigo", "")
                for departamento in seccion.iter("departamento"):
                    if item in list(departamento.iter("item")):
                        organismo = departamento.get("nombre", "")
                        break
                break

        documentos.append({
            "num_boe": num_boe,
            "pdf_url": pdf_url,
            "fecha": fecha,
            "seccion": seccion_codigo,
            "organismo": organismo,
            "titulo": titulo,
        })

    return documentos


def download_boe(fecha: str) -> list[Path]:
    """
    Descarga todos los PDFs del BOE para una fecha dada (YYYY-MM-DD).

    Los ficheros se guardan en data/pdfs/<fecha>/<num_boe>.pdf.
    Si el PDF ya existe en caché, se omite la descarga.

    Args:
        fecha: Fecha en formato YYYY-MM-DD.

    Returns:
        Lista de paths a los PDFs (descargados + cacheados).
    """
    fecha_api = fecha.replace("-", "")  # YYYYMMDD para la API
    out_dir = DATA_DIR / fecha
    out_dir.mkdir(parents=True, exist_ok=True)

    response = _get_sumario_xml(fecha_api)
    documentos = _extract_items(response, fecha)

    paths: list[Path] = []
    for doc in documentos:
        dest = out_dir / f"{doc['num_boe']}.pdf"

        # Caché: si ya existe, no volver a descargar
        if dest.exists():
            paths.append(dest)
            continue

        if not doc["pdf_url"]:
            continue

        try:
            resp = _get_with_retry(doc["pdf_url"])
            dest.write_bytes(resp.content)
            paths.append(dest)
        except RuntimeError as exc:
            print(f"[WARN] No se pudo descargar {doc['num_boe']}: {exc}")

    return paths


def download_boe_range(fecha_inicio: str, fecha_fin: str) -> list[Path]:
    """
    Descarga todos los PDFs del BOE entre fecha_inicio y fecha_fin (inclusive).
    Ambas fechas en formato YYYY-MM-DD.
    """
    start = date.fromisoformat(fecha_inicio)
    end = date.fromisoformat(fecha_fin)
    all_paths: list[Path] = []

    current = start
    while current <= end:
        fecha_str = current.isoformat()
        print(f"Descargando BOE del {fecha_str}...")
        try:
            paths = download_boe(fecha_str)
            all_paths.extend(paths)
        except Exception as exc:
            print(f"[WARN] Error en {fecha_str}: {exc}")
        current += timedelta(days=1)

    return all_paths
