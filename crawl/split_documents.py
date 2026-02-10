import os
import sys
from rdflib import Graph, Namespace, URIRef, Literal
from rdflib.namespace import RDF, RDFS, XSD, SKOS

from bs4 import BeautifulSoup
import re
import requests
import logging

from crawl.models.graphdb_connection import get_sparql_session

logger = logging.getLogger(__name__)
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

LAW_ONT = Namespace("http://laws.vietnam.gov.vn/ontology#")
LAW_RES = Namespace("http://laws.vietnam.gov.vn/resource/")

# Load environment variables
GRAPHDB_URL = os.getenv("GRAPHDB_URL")
GRAPHDB_REPOSITORY = os.getenv("GRAPHDB_REPOSITORY")

# Construct full endpoint URLs
sparql_endpoint = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPOSITORY}/statements"

def vbqppl_uri(vbqppl_id):
    return URIRef(f"{LAW_RES}vbqppl/{vbqppl_id}")

def chapter_uri(vbqppl_id, chapter_no):
    return URIRef(f"{LAW_RES}vbqppl/{vbqppl_id}/chapter/{chapter_no}")

def article_uri(vbqppl_id, article_no):
    return URIRef(f"{LAW_RES}vbqppl/{vbqppl_id}/article/{article_no}")

def split_vbqppl_to_rdf(vbqppl_id: str, html_content: str) -> Graph:
    g = Graph()

    # Bind namespace
    g.bind("law", LAW_ONT)
    g.bind("res", LAW_RES)
    g.bind("rdfs", RDFS)
    g.bind("skos", SKOS)

    # ===== VBQPPL =====
    vb_uri = vbqppl_uri(vbqppl_id)
    g.add((vb_uri, RDF.type, LAW_ONT.LegalDocument))
    g.add((vb_uri, RDFS.label, Literal(f"Văn bản {vbqppl_id}", lang="vi")))

    soup = BeautifulSoup(html_content, "html.parser").find("div", id="toanvancontent")
    if not soup:
        logger.warning(f"No toanvancontent for {vbqppl_id}")
        return g

    paragraphs = [
        p.get_text().strip()
        for p in soup.find_all("p")
        if p.get_text().strip()
    ]

    current_chapter_uri = None
    chapter_no = 0
    article_no = 0
    buffer = ""

    for para in paragraphs:

        # ===== CHƯƠNG =====
        if para.upper().startswith("CHƯƠNG"):
            if buffer and current_chapter_uri:
                # flush previous article
                art_uri = article_uri(vbqppl_id, article_no)
                g.add((art_uri, LAW_ONT.content, Literal(buffer, lang="vi")))
                buffer = ""

            chapter_no += 1
            article_no = 0

            current_chapter_uri = chapter_uri(vbqppl_id, chapter_no)

            g.add((current_chapter_uri, RDF.type, LAW_ONT.Chapter))
            g.add((current_chapter_uri, RDFS.label, Literal(para, lang="vi")))
            g.add((current_chapter_uri, LAW_ONT.isPartOf, vb_uri))

            g.add((vb_uri, LAW_ONT.hasChapter, current_chapter_uri))
            continue

        # ===== ĐIỀU =====
        if para.startswith("Điều"):
            if buffer:
                art_uri = article_uri(vbqppl_id, article_no)
                g.add((art_uri, LAW_ONT.content, Literal(buffer, lang="vi")))
                buffer = ""

            article_no += 1
            art_uri = article_uri(vbqppl_id, article_no)

            g.add((art_uri, RDF.type, LAW_ONT.Article))
            g.add((art_uri, RDFS.label, Literal(para, lang="vi")))
            g.add((art_uri, LAW_ONT.isPartOf, current_chapter_uri))
            g.add((current_chapter_uri, LAW_ONT.hasArticle, art_uri))
            continue

        # ===== CONTENT =====
        buffer += para + "\n"

    # Flush last article
    if buffer and article_no > 0:
        art_uri = article_uri(vbqppl_id, article_no)
        g.add((art_uri, LAW_ONT.content, Literal(buffer, lang="vi")))

    logger.info(f"✓ Split VBQPPL {vbqppl_id}: {chapter_no} chapters, {article_no} articles")
    return g

def insert_subjects_to_graphdb(rdf_graph: Graph) -> bool:
    if not rdf_graph or len(rdf_graph) == 0:
        logger.warning("Empty graph, skip insert")
        return True

    try:
        data = rdf_graph.serialize(format="turtle")
        headers = {"Content-Type": "application/x-turtle"}

        res = requests.post(
            sparql_endpoint,
            data=data,
            headers=headers
        )

        if res.status_code in (200, 201, 204):
            logger.info(f"✓ Inserted {len(rdf_graph)} triples")
            return True

        logger.error(res.text[:500])
        return False

    except Exception as e:
        logger.error(f"GraphDB insert error: {e}")
        return False

def process_split_documents():
    query = """
    SELECT ?vb ?html WHERE {
        ?vb a onto:LegalDocument ;
            onto:htmlContent ?html .
    }
    """

    with get_sparql_session() as session:
        results = session.execute_query(query)

    for row in results:
        vbqppl_id = row["vb"].split("/")[-1]
        html = row["html"]

        try:
            g = split_vbqppl_to_rdf(vbqppl_id, html)
            insert_subjects_to_graphdb(g)
        except Exception as e:
            logger.error(f"Failed {vbqppl_id}: {e}")
