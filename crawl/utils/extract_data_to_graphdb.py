import os
from dotenv import find_dotenv, load_dotenv
import requests
from bs4 import BeautifulSoup
from rdflib import Graph, Namespace, Literal
from rdflib.namespace import RDF, RDFS, XSD
import re

print("DOTENV PATH:", find_dotenv())
load_dotenv(find_dotenv())

# Define namespaces
LAW_ONT = Namespace("http://laws.vietnam.gov.vn/ontology#")
LAW_RES = Namespace("http://laws.vietnam.gov.vn/resource#")
DCT = Namespace("http://purl.org/dc/terms/")

# Load environment variables
GRAPHDB_URL = os.getenv("GRAPHDB_URL")
GRAPHDB_REPOSITORY = os.getenv("GRAPHDB_REPOSITORY")

# Construct full endpoint URLs
sparql_endpoint = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPOSITORY}/statements"

def extract_date(text):
    """Extract date from Vietnamese text format"""
    # Pattern: ngày DD tháng MM năm YYYY
    pattern = r'ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})'
    match = re.search(pattern, text)
    if match:
        day, month, year = match.groups()
        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
    return None

def extract_document_metadata(html_content):
        """Extract metadata from HTML content"""
        soup = BeautifulSoup(html_content, 'html.parser')
        metadata = {}
        
        # Extract status and effective date
        vb_info = soup.find('div', class_='vbInfo')
        if vb_info:
            items = vb_info.find_all('li')
            for item in items:
                text = item.get_text()
                if 'Hiệu lực:' in text:
                    metadata['status'] = text.split('Hiệu lực:')[1].strip()
                elif 'Ngày có hiệu lực:' in text:
                    metadata['effective_date'] = text.split('Ngày có hiệu lực:')[1].strip()
        
        # Extract issuing date
        date_div = soup.find('div', string=re.compile(r'Hà Nội.*ngày.*tháng.*năm'))
        if date_div:
            date_str = date_div.get_text()
            metadata['issuing_date'] = extract_date(date_str)
        
        # Extract title
        title_elem = soup.find('b', string=re.compile(r'NGHỊ ĐỊNH'))
        if title_elem:
            # Get next sibling for subtitle
            next_elem = title_elem.find_next('b')
            if next_elem:
                metadata['title'] = next_elem.get_text().strip()
        
        return metadata

def extract_articles(html_content):
        """Extract articles from document content"""
        soup = BeautifulSoup(html_content, 'html.parser')
        articles = []
        
        # Find all paragraphs with article markers
        article_pattern = re.compile(r'Điều\s+(\d+)')
        
        for p in soup.find_all('p'):
            text = p.get_text()
            match = article_pattern.search(text)
            if match:
                article_num = int(match.group(1))
                # Get content after "Điều X."
                content = re.sub(r'^.*?Điều\s+\d+\.\s*-?\s*', '', text, flags=re.DOTALL)
                articles.append({
                    'number': article_num,
                    'content': content.strip()
                })
        
        return articles

def determine_document_type(type_text):
    """Determine document type from text"""
    type_text_lower = type_text.lower()
    
    if 'nghị định' in type_text_lower:
        return 'Decree'
    elif 'luật' in type_text_lower:
        return 'Law'
    elif 'thông tư' in type_text_lower:
        return 'Circular'
    elif 'quyết định' in type_text_lower:
        return 'Decision'
    elif 'nghị quyết' in type_text_lower:
        return 'Resolution'
    else:
        return 'LegalDocument'

def create_rdf_graph(vbqppl_data):
        """Create RDF graph from Vietnamese law data"""
        g = Graph()
        g.bind('law', LAW_ONT)
        g.bind('res', LAW_RES)
        g.bind('dct', DCT)
        print(vbqppl_data)
        
        for doc_data in vbqppl_data:
            doc_id = doc_data['vbqppl_id']
            
            # Create document URI
            doc_uri = LAW_RES[f"doc_{doc_id}"]
            
            # Extract metadata
            metadata = extract_document_metadata(doc_data['html'])
            
            # Determine document type
            print('Type (bug): ', doc_data['type'])
            doc_type = determine_document_type(doc_data['type'])
            
            # Add document type
            if doc_type == 'Decree':
                g.add((doc_uri, RDF.type, LAW_ONT.Decree))
            elif doc_type == 'Law':
                g.add((doc_uri, RDF.type, LAW_ONT.Law))
            elif doc_type == 'Circular':
                g.add((doc_uri, RDF.type, LAW_ONT.Circular))
            elif doc_type == 'Decision':
                g.add((doc_uri, RDF.type, LAW_ONT.Decision))
            elif doc_type == 'Resolution':
                g.add((doc_uri, RDF.type, LAW_ONT.Resolution))
            else:
                g.add((doc_uri, RDF.type, LAW_ONT.LegalDocument))
            
            # Add document number
            if doc_data['number']:
                g.add((doc_uri, LAW_ONT.documentNumber, 
                       Literal(re.sub(r'\s+', '', doc_data['number']), datatype=XSD.string)))
            
            # Add title
            if metadata.get('title'):
                g.add((doc_uri, LAW_ONT.title, 
                       Literal(metadata['title'], lang='vi')))
            
            # Add status
            if metadata.get('status'):
                g.add((doc_uri, LAW_ONT.status, 
                       Literal(metadata['status'], datatype=XSD.string)))
            
            # Add dates
            if metadata.get('effective_date'):
                date_str = extract_date(metadata['effective_date'])
                if date_str:
                    g.add((doc_uri, LAW_ONT.effectiveDate, 
                           Literal(date_str, datatype=XSD.date)))
            
            if metadata.get('issuing_date'):
                g.add((doc_uri, LAW_ONT.issuingDate, 
                       Literal(metadata['issuing_date'], datatype=XSD.date)))
            
            # Add issuing body
            issuing_body_uri = LAW_RES.Ministry  # Default
            if 'BỘ LAO ĐỘNG' in doc_data['content']:
                issuing_body_uri =LAW_RES.MinistryOfLabor
                g.add((issuing_body_uri, RDF.type, LAW_ONT.IssuingBody))
                g.add((issuing_body_uri, RDFS.label, Literal("Bộ Lao động", lang='vi')))
            
            g.add((doc_uri, LAW_ONT.hasIssuingBody, issuing_body_uri))
            
            # Extract and add articles
            articles = extract_articles(doc_data['html'])
            for article_data in articles:
                article_uri = LAW_RES[f"doc_{doc_id}_article_{article_data['number']}"]
                
                g.add((article_uri, RDF.type, LAW_ONT.Article))
                g.add((article_uri, LAW_ONT.articleNumber, 
                       Literal(article_data['number'], datatype=XSD.positiveInteger)))
                g.add((article_uri, LAW_ONT.content, 
                       Literal(article_data['content'], lang='vi')))
                
                # Link article to document
                g.add((doc_uri, LAW_ONT.hasArticle, article_uri))
                g.add((article_uri, LAW_ONT.partOf, doc_uri))
        
        return g

def insert_to_graphdb(rdf_graph):
    """Insert RDF graph to GraphDB"""
    # Serialize graph to Turtle format
    rdf_data = rdf_graph.serialize(format='turtle')
    print(rdf_data)
    
    # Send POST request to GraphDB
    headers = {
        'Content-Type': 'application/x-turtle'
    }
    
    response = requests.post(
        sparql_endpoint,
        data=rdf_data,
        headers=headers
    )
    
    if response.status_code in [200, 204]:
        print(f"Successfully inserted data to GraphDB")
        return True
    else:
        print(f"Failed to insert data: {response.status_code}")
        print(f"Response: {response.text}")
        return False