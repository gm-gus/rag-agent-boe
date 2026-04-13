"""
Fixtures compartidas para la suite de tests del proyecto rag-agent-boe.

El fixture `sumario_xml_str` replica la estructura real del XML que devuelve
la API de datos abiertos del BOE:
  GET https://boe.es/datosabiertos/api/boe/sumario/20240115
  Accept: application/xml

Docs: https://www.boe.es/datosabiertos/documentos/APIsumarioBOE.pdf
"""

import pytest


SUMARIO_XML = """\
<?xml version="1.0" encoding="utf-8"?>
<response>
  <status>
    <code>200</code>
    <text>ok</text>
  </status>
  <data>
    <sumario>
      <metadatos>
        <publicacion>BOE</publicacion>
        <fecha>20240115</fecha>
      </metadatos>
      <diario numero="12">
        <sumario_diario>
          <identificador>BOE-S-2024-12</identificador>
          <url_pdf szBytes="440005" szKBytes="430">https://www.boe.es/boe/dias/2024/01/15/pdfs/BOE-S-2024-12.pdf</url_pdf>
        </sumario_diario>
        <seccion codigo="1" nombre="I. Disposiciones generales">
          <departamento codigo="9562" nombre="MINISTERIO DE HACIENDA">
            <epigrafe nombre="Tributos">
              <item>
                <identificador>BOE-A-2024-1234</identificador>
                <control>2024/100</control>
                <titulo>Real Decreto 1/2024, de 15 de enero, por el que se modifica el IRPF.</titulo>
                <url_pdf szBytes="263064" szKBytes="257" pagina_inicial="1" pagina_final="10">https://www.boe.es/boe/dias/2024/01/15/pdfs/BOE-A-2024-1234.pdf</url_pdf>
                <url_html>https://www.boe.es/diario_boe/txt.php?id=BOE-A-2024-1234</url_html>
                <url_xml>https://www.boe.es/diario_boe/xml.php?id=BOE-A-2024-1234</url_xml>
              </item>
            </epigrafe>
          </departamento>
        </seccion>
        <seccion codigo="2A" nombre="II. Autoridades y personal">
          <departamento codigo="1234" nombre="MINISTERIO DE DEFENSA">
            <item>
              <identificador>BOE-A-2024-5678</identificador>
              <titulo>Orden DEF/1/2024, de 14 de enero, por la que se nombra General.</titulo>
              <url_pdf szBytes="50000" szKBytes="49" pagina_inicial="11" pagina_final="12">https://www.boe.es/boe/dias/2024/01/15/pdfs/BOE-A-2024-5678.pdf</url_pdf>
              <url_html>https://www.boe.es/diario_boe/txt.php?id=BOE-A-2024-5678</url_html>
              <url_xml>https://www.boe.es/diario_boe/xml.php?id=BOE-A-2024-5678</url_xml>
            </item>
          </departamento>
        </seccion>
      </diario>
    </sumario>
  </data>
</response>
"""


@pytest.fixture
def sumario_xml_str() -> str:
    """XML de respuesta de la API del BOE sintético, fiel al formato real.

    Contiene 2 items en secciones distintas:
    - BOE-A-2024-1234: Sección 1, Ministerio de Hacienda (dentro de epígrafe)
    - BOE-A-2024-5678: Sección 2A, Ministerio de Defensa (directo en departamento)
    """
    return SUMARIO_XML
