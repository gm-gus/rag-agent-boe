"""
Tests unitarios para my-agent/ingestion/downloader.py

Estrategia:
- Mocks de red con unittest.mock.patch (sin requests-mock, para mayor control)
- Filesystem real usando tmp_path de pytest
- downloader.DATA_DIR parcheado en tests que escriben ficheros
"""

import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

import ingestion.downloader as downloader
from ingestion.downloader import (
    _extract_items,
    _get_with_retry,
    download_boe,
    download_boe_range,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_response(status_code: int = 200, content: bytes = b"%PDF-fake") -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.content = content
    resp.raise_for_status = MagicMock()
    return resp


# ---------------------------------------------------------------------------
# TestExtractItems
# ---------------------------------------------------------------------------

class TestExtractItems:
    @pytest.fixture
    def response(self, sumario_xml_str):
        return ET.fromstring(sumario_xml_str)

    def test_extrae_documentos_del_fixture(self, response):
        docs = _extract_items(response, "2024-01-15")

        assert len(docs) == 2
        required_keys = {"num_boe", "pdf_url", "fecha", "seccion", "organismo", "titulo"}
        for doc in docs:
            assert required_keys.issubset(doc.keys()), f"Faltan claves en {doc}"

    def test_identificador_extraido_correctamente(self, response):
        docs = _extract_items(response, "2024-01-15")
        ids = [d["num_boe"] for d in docs]
        assert "BOE-A-2024-1234" in ids
        assert "BOE-A-2024-5678" in ids

    def test_url_pdf_viene_del_xml(self, response):
        docs = _extract_items(response, "2024-01-15")
        doc = next(d for d in docs if d["num_boe"] == "BOE-A-2024-1234")
        assert doc["pdf_url"] == (
            "https://www.boe.es/boe/dias/2024/01/15/pdfs/BOE-A-2024-1234.pdf"
        )

    def test_seccion_extraida_del_atributo_codigo(self, response):
        docs = _extract_items(response, "2024-01-15")
        doc = next(d for d in docs if d["num_boe"] == "BOE-A-2024-1234")
        assert doc["seccion"] == "1"

    def test_organismo_extraido_del_atributo_nombre(self, response):
        docs = _extract_items(response, "2024-01-15")
        doc = next(d for d in docs if d["num_boe"] == "BOE-A-2024-1234")
        assert doc["organismo"] == "MINISTERIO DE HACIENDA"

    def test_item_sin_identificador_ignorado(self):
        xml_str = """\
        <response>
          <status><code>200</code><text>ok</text></status>
          <data><sumario><diario numero="1">
            <seccion codigo="1" nombre="I">
              <departamento codigo="1" nombre="TEST">
                <item>
                  <titulo>Sin identificador</titulo>
                  <url_pdf>https://example.com/sin-id.pdf</url_pdf>
                </item>
                <item>
                  <identificador>BOE-A-2024-9999</identificador>
                  <titulo>Con identificador</titulo>
                  <url_pdf>https://example.com/BOE-A-2024-9999.pdf</url_pdf>
                </item>
              </departamento>
            </seccion>
          </diario></sumario></data>
        </response>"""
        root = ET.fromstring(xml_str)
        docs = _extract_items(root, "2024-01-15")
        ids = [d["num_boe"] for d in docs]
        assert "BOE-A-2024-9999" in ids
        assert len(docs) == 1

    def test_organismo_vacio_cuando_item_fuera_de_departamento(self):
        xml_str = """\
        <response>
          <status><code>200</code><text>ok</text></status>
          <data><sumario><diario numero="1">
            <seccion codigo="1" nombre="I">
              <item>
                <identificador>BOE-A-2024-0001</identificador>
                <titulo>Sin departamento</titulo>
                <url_pdf>https://example.com/BOE-A-2024-0001.pdf</url_pdf>
              </item>
            </seccion>
          </diario></sumario></data>
        </response>"""
        root = ET.fromstring(xml_str)
        docs = _extract_items(root, "2024-01-15")
        assert docs[0]["organismo"] == ""

    def test_error_api_lanza_runtime_error(self):
        xml_str = """\
        <response>
          <status><code>404</code><text>La información solicitada no existe</text></status>
          <data/>
        </response>"""
        root = ET.fromstring(xml_str)
        with pytest.raises(RuntimeError, match="404"):
            _extract_items(root, "2024-01-15")


# ---------------------------------------------------------------------------
# TestGetWithRetry
# ---------------------------------------------------------------------------

class TestGetWithRetry:
    def test_exito_en_primer_intento(self):
        resp = _make_response()
        with patch("ingestion.downloader.requests.get", return_value=resp) as mock_get:
            result = _get_with_retry("https://example.com")

        assert result is resp
        mock_get.assert_called_once_with("https://example.com", timeout=30)

    def test_fallo_y_reintento_exitoso(self):
        resp_ok = _make_response()
        with patch("ingestion.downloader.requests.get") as mock_get, \
             patch("ingestion.downloader.time.sleep"):
            mock_get.side_effect = [
                requests.RequestException("timeout"),
                resp_ok,
            ]
            result = _get_with_retry("https://example.com", max_retries=3)

        assert result is resp_ok
        assert mock_get.call_count == 2

    def test_todos_los_intentos_fallan_lanza_runtime_error(self):
        with patch("ingestion.downloader.requests.get") as mock_get, \
             patch("ingestion.downloader.time.sleep"):
            mock_get.side_effect = requests.RequestException("error")

            with pytest.raises(RuntimeError, match="Error descargando"):
                _get_with_retry("https://example.com", max_retries=3)

        assert mock_get.call_count == 3

    def test_backoff_exponencial(self):
        with patch("ingestion.downloader.requests.get") as mock_get, \
             patch("ingestion.downloader.time.sleep") as mock_sleep:
            mock_get.side_effect = requests.RequestException("error")

            with pytest.raises(RuntimeError):
                _get_with_retry("https://example.com", max_retries=3)

        sleep_calls = [c.args[0] for c in mock_sleep.call_args_list]
        assert sleep_calls == [1.0, 2.0]


# ---------------------------------------------------------------------------
# TestDownloadBoe
# ---------------------------------------------------------------------------

class TestDownloadBoe:
    @pytest.fixture
    def patch_data_dir(self, tmp_path):
        with patch.object(downloader, "DATA_DIR", tmp_path):
            yield tmp_path

    @pytest.fixture
    def patch_sumario(self, sumario_xml_str):
        root = ET.fromstring(sumario_xml_str)
        with patch("ingestion.downloader._get_sumario_xml", return_value=root):
            yield root

    def test_descarga_exitosa_multiples_pdfs(self, patch_data_dir, patch_sumario):
        pdf_content = b"%PDF-fake-content"
        resp = _make_response(content=pdf_content)

        with patch("ingestion.downloader._get_with_retry", return_value=resp):
            paths = download_boe("2024-01-15")

        assert len(paths) == 2
        for p in paths:
            assert p.exists()
            assert p.read_bytes() == pdf_content

    def test_cache_hit_no_vuelve_a_descargar(self, patch_data_dir, patch_sumario):
        fecha = "2024-01-15"
        out_dir = patch_data_dir / fecha
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "BOE-A-2024-1234.pdf").write_bytes(b"%PDF-cached")

        resp = _make_response()
        with patch("ingestion.downloader._get_with_retry", return_value=resp) as mock_retry:
            paths = download_boe(fecha)

        assert mock_retry.call_count == 1
        assert len(paths) == 2

    def test_fallo_descarga_un_pdf_continua_con_resto(self, patch_data_dir, patch_sumario):
        resp_ok = _make_response()

        with patch("ingestion.downloader._get_with_retry") as mock_retry:
            mock_retry.side_effect = [RuntimeError("fallo red"), resp_ok]
            paths = download_boe("2024-01-15")

        assert len(paths) == 1

    def test_crea_directorio_de_salida(self, patch_data_dir, patch_sumario):
        fecha = "2024-01-15"
        expected_dir = patch_data_dir / fecha
        assert not expected_dir.exists()

        resp = _make_response()
        with patch("ingestion.downloader._get_with_retry", return_value=resp):
            download_boe(fecha)

        assert expected_dir.is_dir()


# ---------------------------------------------------------------------------
# TestDownloadBoeRange
# ---------------------------------------------------------------------------

class TestDownloadBoeRange:
    def test_rango_un_solo_dia(self):
        with patch("ingestion.downloader.download_boe", return_value=[]) as mock_dl:
            download_boe_range("2024-01-15", "2024-01-15")
        mock_dl.assert_called_once_with("2024-01-15")

    def test_rango_tres_dias(self):
        with patch("ingestion.downloader.download_boe", return_value=[]) as mock_dl:
            download_boe_range("2024-01-15", "2024-01-17")
        assert mock_dl.call_count == 3
        calls = [c.args[0] for c in mock_dl.call_args_list]
        assert calls == ["2024-01-15", "2024-01-16", "2024-01-17"]

    def test_error_en_un_dia_no_cancela_resto(self):
        path_ok = Path("/fake/BOE-A-2024-1234.pdf")
        with patch("ingestion.downloader.download_boe") as mock_dl:
            mock_dl.side_effect = [Exception("fallo día 1"), [path_ok], [path_ok]]
            paths = download_boe_range("2024-01-15", "2024-01-17")
        assert mock_dl.call_count == 3
        assert paths == [path_ok, path_ok]
