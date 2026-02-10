from typing import List, Dict, Any, Optional, Tuple
from bs4 import BeautifulSoup
from dotenv import find_dotenv, load_dotenv
from rdflib import Graph
import sys
import os
import logging
from rdflib import Graph, Literal, Namespace, RDF, RDFS
from rdflib.namespace import XSD, SKOS
import requests
from tenacity import retry, stop_after_attempt, wait_fixed

from crawl.queries.dictionary_queries import DictionaryQueries
from crawl.utils.dictionary_helper import create_article_rdf, create_chapter_rdf, create_legal_field_slug, create_legal_field_uri, create_relation_rdf, create_subject_uri, create_subtopic_uri, extract_input, group_subtopics_by_field, read_json_file

print("DOTENV PATH:", find_dotenv())
load_dotenv(find_dotenv())

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Define namespaces - CHÍNH XÁC như trong ontology
LAW_ONT = Namespace("http://laws.vietnam.gov.vn/ontology#")
LAW_RES = Namespace("http://laws.vietnam.gov.vn/resource#")

# Load environment variables
GRAPHDB_URL = os.getenv("GRAPHDB_URL")
GRAPHDB_REPOSITORY = os.getenv("GRAPHDB_REPOSITORY")

# Construct full endpoint URLs
sparql_endpoint = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPOSITORY}/statements"

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def create_rdf_topics(topics_data: List[Dict[str, Any]]) -> Graph:
    """
    Create RDF graph with legal fields from topics data
    
    Args:
        topics_data: List of topic dictionaries with 'Value', 'Text', 'STT'
    
    Returns:
        RDFLib Graph object
    """
    g = Graph()
    
    # Bind namespaces
    g.bind('law', LAW_ONT)
    g.bind('res', LAW_RES)
    g.bind('rdfs', RDFS)
    g.bind('skos', SKOS)
    g.bind('xsd', XSD)
    
    logger.info(f"Creating RDF graph for {len(topics_data)} legal fields")
    
    for topic in topics_data:
        field_id = topic.get('Value', '')
        field_name = topic.get('Text', '')
        field_order = topic.get('STT', '')
        
        if not field_id or not field_name:
            logger.warning(f"Skipping topic with missing data: {topic}")
            continue

        if DictionaryQueries.check_field_topic_exists(field_id):
            logger.info(f"Field {field_id} already exists, skipping.")
            continue
        
        # Create URI for this legal field
        field_uri = create_legal_field_uri(field_id)
        
        # ===== 1. ADD AS :LegalField INSTANCE =====
        g.add((field_uri, RDF.type, LAW_ONT.LegalField))
        
        # ===== 2. ADD DATATYPE PROPERTIES =====
        
        # :title (for consistency, though ontology might not have it for LegalField)
        # We'll use rdfs:label instead
        g.add((field_uri, RDFS.label, Literal(field_name, lang='vi')))
        
        # Add alternative label for searching
        g.add((field_uri, SKOS.altLabel, Literal(field_name, lang='vi')))
        
        # Add order/sequence number
        if field_order:
            g.add((field_uri, LAW_ONT.partNumber, Literal(int(field_order), datatype=XSD.positiveInteger)))
        
        # ===== 3. ADD ADDITIONAL METADATA =====
        
        # Original ID
        g.add((field_uri, LAW_ONT.documentNumber, Literal(field_id, datatype=XSD.string)))
        
        # Create slug for URL-friendly reference
        field_slug = create_legal_field_slug(field_name)
        g.add((field_uri, SKOS.notation, Literal(field_slug, datatype=XSD.string)))
        
        # Add Vietnamese description
        description = f"Lĩnh vực pháp luật: {field_name}"
        g.add((field_uri, RDFS.comment, Literal(description, lang='vi')))
        
        # ===== 4. ADD HIERARCHICAL RELATIONSHIPS (optional) =====
        if any(keyword in field_name.lower() for keyword in ['hình sự', 'dân sự', 'hành chính']):
            g.add((field_uri, SKOS.broader, LAW_RES.field_procedural_law))
        
        logger.debug(f"Added legal field: {field_name} ({field_id})")
    
    # ===== 5. ADD BROADER CATEGORIES (as skos:ConceptScheme) =====
    
    # Create broader categories for organization
    categories = {
        'field_criminal_law': 'Pháp luật hình sự',
        'field_civil_law': 'Pháp luật dân sự',
        'field_administrative_law': 'Pháp luật hành chính',
        'field_economic_law': 'Pháp luật kinh tế',
        'field_labor_law': 'Pháp luật lao động',
        'field_environmental_law': 'Pháp luật môi trường',
        'field_international_law': 'Pháp luật quốc tế',
    }
    
    for cat_id, cat_name in categories.items():
        cat_uri = LAW_RES[cat_id]
        g.add((cat_uri, RDF.type, SKOS.ConceptScheme))
        g.add((cat_uri, RDFS.label, Literal(cat_name, lang='vi')))
        g.add((cat_uri, SKOS.prefLabel, Literal(cat_name, lang='vi')))
    
    logger.info(f"Created graph with {len(g)} triples")
    return g

def insert_topics_to_graphdb(rdf_graph: Graph) -> bool:
    """
    Insert RDF graph to GraphDB
    
    Args:
        rdf_graph: RDFLib Graph object containing triples
        graph_uri: Optional named graph URI (default: default graph)
    
    Returns:
        True if successful, False otherwise
    """
    if not rdf_graph or len(rdf_graph) == 0:
        logger.warning("Empty RDF graph, nothing to insert")
        return True
    
    try:
        # Serialize RDF to turtle format
        rdf_data = rdf_graph.serialize(format='turtle')
        
        # Prepare headers
        headers = {
            'Content-Type': 'application/x-turtle'
        }
        
        # Send POST request to GraphDB
        response = requests.post(
            sparql_endpoint,
            data=rdf_data,
            headers=headers,
        )
        
        # Check response
        if response.status_code in [200, 204, 201]:
            logger.info(f"✓ Successfully inserted {len(rdf_graph)} triples to GraphDB")
            return True
        else:
            logger.error(f"✗ Failed to insert data: {response.status_code}")
            logger.error(f"Response: {response.text[:500]}")
            return False
            
    except requests.exceptions.ConnectionError:
        logger.error("✗ Cannot connect to GraphDB. Please check if GraphDB is running.")
        return False
    except Exception as e:
        logger.error(f"✗ Error inserting to GraphDB: {e}")
        return False
    
def create_rdf_subtopics(subtopics_data: List[Dict[str, Any]], 
                        check_existence: bool = True) -> Graph:
    """
    Create RDF graph with legal subtopics from DEMUC data
    Similar to create_rdf_topics() but with parent-child relationships
    
    Args:
        subtopics_data: List of subtopic dictionaries with 'Value', 'Text', 'STT', 'ChuDe'
        check_existence: Whether to check if subtopic already exists
    
    Returns:
        RDFLib Graph object
    """
    g = Graph()
    
    # Bind namespaces
    g.bind('law', LAW_ONT)
    g.bind('res', LAW_RES)
    g.bind('rdfs', RDFS)
    g.bind('skos', SKOS)
    g.bind('xsd', XSD)
    
    logger.info(f"Creating RDF graph for {len(subtopics_data)} subtopics")
    
    inserted_count = 0
    skipped_count = 0
    missing_parent_count = 0
    
    # First, group subtopics by parent field
    grouped = group_subtopics_by_field(subtopics_data)
    
    for parent_field_id, subtopics_group in grouped.items():
        # Create parent field URI
        parent_field_uri = create_legal_field_uri(parent_field_id)
        
        # Ensure parent field exists in the graph
        g.add((parent_field_uri, RDF.type, LAW_ONT.LegalField))
        g.add((parent_field_uri, RDFS.label, 
              Literal(f"Chủ đề {parent_field_id}", lang='vi')))
        
        for subtopic in subtopics_group:
            subtopic_id = subtopic.get('Value', '')
            subtopic_text = subtopic.get('Text', '')
            subtopic_order = subtopic.get('STT', '')
            
            if not subtopic_id or not subtopic_text:
                logger.warning(f"Skipping subtopic with missing data: {subtopic}")
                continue
            
            # Check if subtopic already exists
            if check_existence and DictionaryQueries.check_subtopic_exists(subtopic_id):
                logger.debug(f"Subtopic '{subtopic_text}' ({subtopic_id}) already exists, skipping.")
                skipped_count += 1
                continue
            
            # Create URI for this subtopic
            subtopic_uri = create_subtopic_uri(subtopic_id)
            
            # ===== 1. ADD AS :LegalField INSTANCE (same as parent) =====
            g.add((subtopic_uri, RDF.type, LAW_ONT.LegalField))
            
            # ===== 2. ADD DATATYPE PROPERTIES =====
            g.add((subtopic_uri, RDFS.label, Literal(subtopic_text, lang='vi')))
            g.add((subtopic_uri, SKOS.altLabel, Literal(subtopic_text, lang='vi')))
            
            # Add order/sequence number
            if subtopic_order and subtopic_order.isdigit():
                g.add((subtopic_uri, LAW_ONT.partNumber, 
                      Literal(int(subtopic_order), datatype=XSD.positiveInteger)))
            
            # ===== 3. ADD ADDITIONAL METADATA =====
            g.add((subtopic_uri, LAW_ONT.documentNumber, 
                  Literal(subtopic_id, datatype=XSD.string)))
            
            # Create slug for URL-friendly reference
            try:
                field_slug = create_legal_field_slug(subtopic_text)
                g.add((subtopic_uri, SKOS.notation, Literal(field_slug, datatype=XSD.string)))
            except Exception as e:
                logger.warning(f"Could not create slug for {subtopic_text}: {e}")
            
            # Add Vietnamese description
            description = f"Chủ đề pháp luật: {subtopic_text}"
            g.add((subtopic_uri, RDFS.comment, Literal(description, lang='vi')))
            
            # ===== 4. ADD HIERARCHICAL RELATIONSHIP TO PARENT FIELD =====
            # Using SKOS hierarchical properties
            g.add((subtopic_uri, SKOS.broader, parent_field_uri))
            g.add((parent_field_uri, SKOS.narrower, subtopic_uri))
            
            # Also add a custom property for clarity
            g.add((subtopic_uri, LAW_ONT.belongsToField, parent_field_uri))
            
            inserted_count += 1
            logger.debug(f"Added subtopic: {subtopic_text} (parent: {parent_field_id})")
    
    # ===== 5. ADD BROADER CATEGORIES (optional) =====
    # Only add if we have actual subtopics inserted
    if inserted_count > 0:
        categories = {
            'category_legal_subtopics': 'Chủ đề pháp luật con',
            'category_demuc_hierarchy': 'Phân cấp DEMUC',
        }
        
        for cat_id, cat_name in categories.items():
            cat_uri = LAW_RES[cat_id]
            g.add((cat_uri, RDF.type, SKOS.ConceptScheme))
            g.add((cat_uri, RDFS.label, Literal(cat_name, lang='vi')))
            g.add((cat_uri, SKOS.prefLabel, Literal(cat_name, lang='vi')))
    
    logger.info(f"Created graph with {len(g)} triples "
               f"({inserted_count} inserted, {skipped_count} skipped, "
               f"{missing_parent_count} missing parent)")
    
    return g

def insert_subtopics_to_graphdb(rdf_graph: Graph) -> bool:
    """
    Insert subtopics RDF graph to GraphDB
    Same as insert_topics_to_graphdb() function
    
    Args:
        rdf_graph: RDFLib Graph object containing subtopic triples
    
    Returns:
        True if successful, False otherwise
    """
    if not rdf_graph or len(rdf_graph) == 0:
        logger.warning("Empty RDF graph, nothing to insert")
        return True
    
    try:
        # Serialize RDF to turtle format
        rdf_data = rdf_graph.serialize(format='turtle')
        
        # Prepare headers
        headers = {
            'Content-Type': 'application/x-turtle'
        }
        
        # Send POST request to GraphDB
        response = requests.post(
            sparql_endpoint,
            data=rdf_data,
            headers=headers,
        )
        
        # Check response
        if response.status_code in [200, 204, 201]:
            logger.info(f"✓ Successfully inserted {len(rdf_graph)} triples to GraphDB")
            return True
        else:
            logger.error(f"✗ Failed to insert data: {response.status_code}")
            logger.error(f"Response: {response.text[:500]}")
            return False
            
    except requests.exceptions.ConnectionError:
        logger.error("✗ Cannot connect to GraphDB. Please check if GraphDB is running.")
        return False
    except Exception as e:
        logger.error(f"✗ Error inserting to GraphDB: {e}")
        return False
    
def insert_subtopics_complete(subtopics_data: List[Dict[str, Any]], 
                            check_existence: bool = True) -> Dict[str, Any]:
    """
    Complete pipeline: Create RDF graph and insert subtopics to GraphDB
    Similar to what you'd do for topics
    
    Args:
        subtopics_data: List of subtopic dictionaries
        check_existence: Check for duplicates before insert
    
    Returns:
        Dictionary with insertion statistics
    """
    stats = {
        'total_subtopics': len(subtopics_data),
        'inserted': 0,
        'skipped': 0,
        'errors': 0,
        'parent_fields': 0,
        'success': False
    }
    
    logger.info(f"Starting insertion of {stats['total_subtopics']} subtopics")
    
    try:
        # Step 1: Create RDF graph
        rdf_graph = create_rdf_subtopics(subtopics_data, check_existence)
        
        # Step 2: Check if graph has data
        if len(rdf_graph) == 0:
            logger.warning("No new subtopics to insert (all already exist or invalid)")
            stats['success'] = True
            return stats
        
        # Count parent fields from grouped data
        grouped = group_subtopics_by_field(subtopics_data)
        stats['parent_fields'] = len(grouped)
        
        # Step 3: Insert to GraphDB
        logger.info(f"Inserting {len(rdf_graph)} triples to GraphDB...")
        success = insert_subtopics_to_graphdb(rdf_graph)
        
        if success:
            # Estimate inserted subtopics (each has ~7-8 triples)
            # 1. Type triple
            # 2. Label
            # 3. AltLabel
            # 4. documentNumber
            # 5. notation (slug)
            # 6. comment
            # 7. broader relationship
            # 8. belongsToField relationship
            estimated_subtopics = len(rdf_graph) // 8
            stats['inserted'] = estimated_subtopics
            stats['skipped'] = stats['total_subtopics'] - estimated_subtopics
            stats['success'] = True
            logger.info(f"✓ Successfully inserted approximately {estimated_subtopics} subtopics")
        else:
            stats['errors'] = stats['total_subtopics']
            logger.error("✗ Failed to insert subtopics")
    
    except Exception as e:
        logger.error(f"✗ Error in subtopics insertion pipeline: {e}")
        stats['errors'] = stats['total_subtopics']
        stats['success'] = False
    
    return stats

def insert_to_graphdb(rdf_graph: Graph) -> bool:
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


@retry(stop=stop_after_attempt(3), wait=wait_fixed(5))
def process_file(file_name, json_tree_nodes, folder_subjects_path):
    logger.info(f"Processing file {file_name}")

    with open(os.path.join(folder_subjects_path, file_name), encoding="utf-8") as f:
        soup = BeautifulSoup(f.read(), "html.parser")

    subject_id = file_name.split(".")[0]
    subject_uri = create_subject_uri(subject_id)

    g = Graph()
    g.bind("law", LAW_ONT)
    g.bind("res", LAW_RES)
    g.bind("skos", SKOS)

    g.add((subject_uri, RDF.type, LAW_ONT.Subject))
    g.add((subject_uri, RDFS.label, Literal(subject_id, lang="vi")))

    nodes = [n for n in json_tree_nodes if n["DeMucID"] == subject_id]
    chapters = [n for n in nodes if n["TEN"].startswith(("Chương", "Phần"))]

    # Chapters
    for ch in chapters:
        ch["order"] = int(ch["ChiMuc"]) if ch["ChiMuc"].isdigit() else 0
        for t in create_chapter_rdf(ch, subject_uri):
            g.add(t)

    # Articles
    articles = [n for n in nodes if n not in chapters]
    order = 1

    relations = []
    for dieu in articles:
        anchor = soup.select_one(f'a[name="{dieu["MAPC"]}"]')
        if not anchor:
            continue

        content = anchor.parent.find_next("p").text.strip()

        for link in anchor.parent.select("a[onclick]"):
            target_id = extract_input(link["onclick"])
            if target_id:
                relations.append({
                    "idRelation1": dieu["MAPC"],
                    "idRelation2": target_id
                })

        article_data = {
            "id": dieu["MAPC"],
            "name": anchor.next_sibling.strip(),
            "index": dieu["ChiMuc"],
            "order": order,
            "content": content,
            "chapter_id": chapters[0]["MAPC"] if chapters else "",
            "subject_id": subject_id
        }

        for t in create_article_rdf(article_data):
            g.add(t)

        order += 1

    insert_to_graphdb(g)

    return relations

def tree_nodes(tree_nodes, folder_subjects_path, folder_tree_nodes_path):
    json_tree_nodes = read_json_file(folder_tree_nodes_path)
    all_relations = []

    for file_name in os.listdir(folder_subjects_path):
        if not file_name.endswith(".html"):
            continue

        try:
            rels = process_file(file_name, json_tree_nodes, folder_subjects_path)
            all_relations.extend(rels)
        except Exception as e:
            logger.error(f"Failed {file_name}: {e}")

    # Insert relations
    if all_relations:
        g = Graph()
        for r in all_relations:
            for t in create_relation_rdf(r["idRelation1"], r["idRelation2"]):
                g.add(t)
        insert_to_graphdb(g)
