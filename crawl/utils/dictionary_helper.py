import json
import logging
import re
from typing import Any, Dict, List, Tuple

from rdflib import RDF, RDFS, XSD, Literal, Namespace, URIRef

LAW_RES = Namespace("http://laws.vietnam.gov.vn/resource#")
LAW_ONT = Namespace("http://laws.vietnam.gov.vn/ontology#")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

"""
    Helper functions for dictionary in content of file
"""
def convert_roman_to_num(roman_num):
    roman_num = roman_num.upper()
    num_convert_roman = {'I': 10, 'V': 50, 'X': 100, 'L': 500, 'C': 1000, 'D': 5000, 'M': 10000}
    letter = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I']
    num = 0
    for i, roman_char in enumerate(roman_num):
        if roman_char not in num_convert_roman:
            num += letter.index(roman_char) + 1
            continue
        if i > 0 and num_convert_roman[roman_char] > num_convert_roman[roman_num[i - 1]]:
            num += num_convert_roman[roman_char] - 2 * num_convert_roman[roman_num[i - 1]]
        else:
            num += num_convert_roman[roman_char]
    return num

def extract_input(input_str):
    pattern = r"\((.*?)\)"
    match = re.search(pattern, input_str)
    return match.group(1) if match else None

def read_json_file(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def write_json_file(json_obj, file_path):
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(json_obj, f, ensure_ascii=False)


"""
    Helper functions for RDF graph - topics
"""

def create_legal_field_uri(field_id: str) -> URIRef:
    """
    Create URI for legal field from UUID
    Example: "c3b69131-2931-4f67-926e-b244e18e8081" 
           → law:field_c3b6913129314f67926eb244e18e8081
    """
    # Clean ID: remove hyphens or keep as is
    clean_id = field_id.replace('-', '')
    return LAW_RES[f"field_{clean_id}"]

def create_legal_field_slug(text: str) -> str:
    """
    Create URL-friendly slug from Vietnamese text
    Example: "An ninh quốc gia" → "an-ninh-quoc-gia"
    """
    import unicodedata
    import re
    
    # Convert to lowercase and normalize
    text = unicodedata.normalize('NFKD', text)
    text = text.lower()
    
    # Replace Vietnamese characters
    replacements = {
        'đ': 'd',
        'ă': 'a',
        'â': 'a',
        'ê': 'e',
        'ô': 'o',
        'ơ': 'o',
        'ư': 'u',
        ' ': '-',
        '_': '-'
    }
    
    for old, new in replacements.items():
        text = text.replace(old, new)
    
    # Remove special characters
    text = re.sub(r'[^a-z0-9-]', '', text)
    
    # Remove multiple hyphens
    text = re.sub(r'-+', '-', text)
    
    return text.strip('-')

"""
    Helper functions for RDF graph - subtopics
"""

def create_subtopic_uri(subtopic_id: str) -> URIRef:
    """
    Create URI for subtopic from UUID
    Example: "049522e0-fec2-4d52-916d-dd103ba69627"
           → law:subtopic_049522e0fec24d52916ddd103ba69627
    """
    clean_id = subtopic_id.replace('-', '')
    return LAW_RES[f"subtopic_{clean_id}"]

def analyze_subtopics_structure(subtopics_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Analyze the structure of subtopics data
    
    Args:
        subtopics_data: List of subtopic dictionaries
    
    Returns:
        Analysis results
    """
    analysis = {
        'total_subtopics': len(subtopics_data),
        'unique_parent_fields': set(),
        'subtopics_per_field': {},
        'stt_per_field': {},
        'missing_parents': []
    }
    
    for subtopic in subtopics_data:
        parent_field_id = subtopic.get('ChuDe')
        subtopic_id = subtopic.get('Value')
        subtopic_text = subtopic.get('Text')
        stt = subtopic.get('STT', '0')
        
        if not parent_field_id:
            analysis['missing_parents'].append({
                'subtopic_id': subtopic_id,
                'subtopic_text': subtopic_text
            })
            continue
        
        analysis['unique_parent_fields'].add(parent_field_id)
        
        # Count subtopics per field
        if parent_field_id not in analysis['subtopics_per_field']:
            analysis['subtopics_per_field'][parent_field_id] = 0
        analysis['subtopics_per_field'][parent_field_id] += 1
        
        # Track STT values
        if parent_field_id not in analysis['stt_per_field']:
            analysis['stt_per_field'][parent_field_id] = set()
        analysis['stt_per_field'][parent_field_id].add(stt)
    
    # Convert sets to lists for JSON serialization
    analysis['unique_parent_fields'] = list(analysis['unique_parent_fields'])
    for field_id in analysis['stt_per_field']:
        analysis['stt_per_field'][field_id] = list(analysis['stt_per_field'][field_id])
    
    logger.info(f"Analysis: {analysis['total_subtopics']} subtopics under {len(analysis['unique_parent_fields'])} parent fields")
    
    return analysis

def group_subtopics_by_field(subtopics_data: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Group subtopics by their parent field (ChuDe)
    
    Args:
        subtopics_data: List of subtopic dictionaries
    
    Returns:
        Dictionary mapping parent_field_id -> list of subtopics
    """
    grouped = {}
    
    for subtopic in subtopics_data:
        parent_field_id = subtopic.get('ChuDe')
        
        if not parent_field_id:
            logger.warning(f"Subtopic without parent field: {subtopic.get('Value')}")
            continue
        
        if parent_field_id not in grouped:
            grouped[parent_field_id] = []
        
        grouped[parent_field_id].append(subtopic)
    
    # Sort subtopics by STT within each field
    for field_id in grouped:
        grouped[field_id] = sorted(
            grouped[field_id],
            key=lambda x: int(x.get('STT', 0))
        )
    
    logger.info(f"Grouped subtopics into {len(grouped)} parent fields")
    
    return grouped

"""
    Helper functions for RDF graph - subjects
"""

def create_subject_uri(subject_id: str) -> URIRef:
    return LAW_RES[f"subject/{subject_id}"]


def create_chapter_uri(chapter_id: str) -> URIRef:
    return LAW_RES[f"chapter/{chapter_id}"]


def create_article_uri(article_id: str) -> URIRef:
    return LAW_RES[f"article/{article_id}"]

def create_chapter_rdf(chapter: Dict[str, Any], subject_uri: URIRef) -> List[Tuple]:
    triples = []

    chapter_uri = create_chapter_uri(chapter["MAPC"])

    triples.extend([
        (chapter_uri, RDF.type, LAW_ONT.Chapter),
        (chapter_uri, RDFS.label, Literal(chapter["TEN"], lang="vi")),
        (chapter_uri, LAW_ONT.index, Literal(chapter["ChiMuc"])),
        (chapter_uri, LAW_ONT.order, Literal(chapter["order"], datatype=XSD.integer)),
        (chapter_uri, LAW_ONT.belongsToSubject, subject_uri),
        (subject_uri, LAW_ONT.hasChapter, chapter_uri),
    ])

    return triples

def create_article_rdf(article: Dict[str, Any]) -> List[Tuple]:
    triples = []

    article_uri = create_article_uri(article["id"])
    chapter_uri = create_chapter_uri(article["chapter_id"])
    subject_uri = create_subject_uri(article["subject_id"])

    triples.extend([
        (article_uri, RDF.type, LAW_ONT.Article),
        (article_uri, RDFS.label, Literal(article["name"], lang="vi")),
        (article_uri, LAW_ONT.index, Literal(article["index"])),
        (article_uri, LAW_ONT.order, Literal(article["order"], datatype=XSD.integer)),
        (article_uri, LAW_ONT.content, Literal(article["content"], lang="vi")),
        (article_uri, LAW_ONT.belongsToChapter, chapter_uri),
        (article_uri, LAW_ONT.belongsToSubject, subject_uri),
        (chapter_uri, LAW_ONT.hasArticle, article_uri),
    ])

    if article.get("effective_date"):
        triples.append((
            article_uri,
            LAW_ONT.effectiveDate,
            Literal(article["effective_date"], datatype=XSD.date)
        ))

    return triples

def create_relation_rdf(id1: str, id2: str) -> List[Tuple]:
    return [
        (
            create_article_uri(id1),
            LAW_ONT.relatedArticle,
            create_article_uri(id2)
        )
    ]