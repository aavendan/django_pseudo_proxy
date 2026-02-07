import asyncio
from typing import Any, Dict, List
from xml.etree import ElementTree as ET

import httpx
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render

BASE_URL = "https://www.eluniverso.com/arc/outboundfeeds/rss-subsection/{section}/?outputType=xml"

SECTIONS = [
    "guayaquil/comunidad",
    "noticias/ecuador",
    "noticias/internacional",
    "noticias/politica",
    "deportes/futbol",
    "noticias/economia",
]

COMMON_HEADERS = {
    # User-Agent “realista”
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/xml,text/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-EC,es;q=0.9,en;q=0.7",
    "Referer": "https://www.eluniverso.com/",
    "Connection": "keep-alive",
}


# Create your views here.

def index(request):
    return HttpResponse("¡Bienvenido a la aplicación Django!")

def _strip_ns(tag: str) -> str:
    """Quita namespace de un tag XML: {ns}tag -> tag"""
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def xml_element_to_dict(elem: ET.Element) -> Any:
    """
    Convierte un XML Element a dict/list/str:
    - Si hay hijos con el mismo tag -> lista
    - Si no hay hijos -> texto (o dict de atributos si aplica)
    - Incluye atributos en "@attrs" cuando existan
    """
    children = list(elem)
    tag = _strip_ns(elem.tag)

    # Sin hijos => valor texto (y/o atributos)
    if not children:
        text = (elem.text or "").strip()
        if elem.attrib:
            out: Dict[str, Any] = {"@attrs": dict(elem.attrib)}
            if text:
                out["#text"] = text
            return {tag: out}
        return {tag: text}

    # Con hijos => agrupar por tag
    grouped: Dict[str, List[Any]] = {}
    for child in children:
        ctag = _strip_ns(child.tag)
        grouped.setdefault(ctag, []).append(xml_element_to_dict(child)[ctag])

    # Simplificar: si solo 1 elemento, no usar lista
    out2: Dict[str, Any] = {}
    for k, v in grouped.items():
        out2[k] = v[0] if len(v) == 1 else v

    # Agregar texto si hay texto “útil”
    text = (elem.text or "").strip()
    if text:
        out2["#text"] = text

    # Agregar atributos si hay
    if elem.attrib:
        out2["@attrs"] = dict(elem.attrib)

    return {tag: out2}


def xml_to_json_dict(xml_text: str) -> Dict[str, Any]:
    """
    Parsea XML (RSS) y lo transforma a dict (JSON-serializable).
    """
    root = ET.fromstring(xml_text)
    return xml_element_to_dict(root)


# async def fetch_one(client: httpx.AsyncClient, section: str) -> Dict[str, Any]:
#     url = BASE_URL.format(section=section)
#     try:
#         r = await client.get(url, timeout=20.0)
#         r.raise_for_status()
#         data = xml_to_json_dict(r.text)
#         return {"section": section, "ok": True, "data": data}
#     except Exception as e:
#         # No revienta todo el batch: devuelve error por sección
#         return {"section": section, "ok": False, "error": str(e)}


# async def eluniverso_rss_batch(request):
#     """
#     GET /rss-batch
#     Respuesta: [ {section, ok, data|error}, ... ]
#     """
#     async with httpx.AsyncClient(
#         headers={
#             "User-Agent": "DjangoRSSFetcher/1.0",
#             "Accept": "application/xml,text/xml,*/*",
#         }
#     ) as client:
#         tasks = [fetch_one(client, section) for section in SECTIONS]
#         results = await asyncio.gather(*tasks)  # paralelo (concurrente)
#     return JsonResponse(results, safe=False)


async def fetch_one(client: httpx.AsyncClient, section: str):
    url = BASE_URL.format(section=section)
    r = await client.get(url, timeout=25.0)
    # si es 403, lanza excepción clara
    r.raise_for_status()
    return {"section": section, "xml": r.text}

async def eluniverso_rss_batch(request):
    async with httpx.AsyncClient(
        headers=COMMON_HEADERS,
        follow_redirects=True,
        http2=True,
    ) as client:
        # (opcional) “warm up” para obtener cookies básicas
        await client.get("https://www.eluniverso.com/", timeout=15.0)

        tasks = [fetch_one(client, s) for s in SECTIONS]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    out = []
    for section, res in zip(SECTIONS, results):
        if isinstance(res, Exception):
            out.append({"section": section, "ok": False, "error": str(res)})
        else:
            out.append({"section": section, "ok": True, "xml": res["xml"]})

    return JsonResponse(out, safe=False)