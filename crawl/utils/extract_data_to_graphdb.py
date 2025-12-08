import os
from dotenv import find_dotenv, load_dotenv
import requests
from bs4 import BeautifulSoup
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, RDFS, XSD, OWL
import re

print("DOTENV PATH:", find_dotenv())
load_dotenv(find_dotenv())

# Define namespaces - EXACT match với ontology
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
    pattern = r'ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})'
    match = re.search(pattern, text)
    if match:
        day, month, year = match.groups()
        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
    return None

def extract_document_number_details(doc_number):
    """Extract year and hierarchy level from document number"""
    if not doc_number:
        return None, None
    
    # Extract year
    year_match = re.search(r'/(\d{4})/', doc_number)
    year = year_match.group(1) if year_match else None
    
    # Determine hierarchy level based on document type
    hierarchy_level = None
    if 'QH' in doc_number:  # Quốc hội - Level 2
        hierarchy_level = 2
    elif 'NĐ-CP' in doc_number:  # Nghị định - Level 5
        hierarchy_level = 5
    elif 'QĐ-TTg' in doc_number or 'QĐ-TTG' in doc_number:  # Quyết định TTg - Level 5
        hierarchy_level = 5
    elif 'TT-' in doc_number or 'TT/' in doc_number:  # Thông tư - Level 5
        hierarchy_level = 5
    elif 'QĐ-CTN' in doc_number:  # Quyết định Chủ tịch nước - Level 4
        hierarchy_level = 4
    
    return year, hierarchy_level

def determine_document_type_and_issuer(type_text, doc_number):
    """
    Determine document type class and issuing body
    Returns: (doc_type_class_name, issuing_body_uri)
    """
    type_text_lower = type_text.lower() if type_text else ""
    doc_number_upper = doc_number.upper() if doc_number else ""
    
    # CẤP II: VĂNGƯỜI BẢN QUỐC HỘI (hierarchyLevel = 2)
    if 'bộ luật' in type_text_lower:
        return 'Code', LAW_RES.NationalAssembly
    
    elif ('luật' in type_text_lower and 'QH' in doc_number_upper) or \
         ('LUẬT' in type_text.upper() and doc_number_upper.endswith(tuple(['QH' + str(i) for i in range(10, 20)]))):
        return 'Law', LAW_RES.NationalAssembly
    
    elif 'nghị quyết' in type_text_lower and 'quốc hội' in type_text_lower:
        return 'NationalAssemblyResolution', LAW_RES.NationalAssembly
    
    # CẤP III: VĂN BẢN UBTVQH (hierarchyLevel = 3)
    elif 'pháp lệnh' in type_text_lower:
        return 'Ordinance', LAW_RES.StandingCommittee
    
    elif 'nghị quyết' in type_text_lower and 'ubtvqh' in type_text_lower:
        return 'StandingCommitteeResolution', LAW_RES.StandingCommittee
    
    # CẤP IV: VĂN BẢN CHỦ TỊCH NƯỚC (hierarchyLevel = 4)
    elif 'lệnh' in type_text_lower and 'chủ tịch nước' in type_text_lower:
        return 'Order', LAW_RES.President
    
    elif ('quyết định' in type_text_lower and 'chủ tịch nước' in type_text_lower) or \
         'QĐ-CTN' in doc_number_upper:
        return 'PresidentialDecision', LAW_RES.President
    
    # CẤP V: VĂN BẢN HƯỚNG DẪN (hierarchyLevel = 5)
    elif 'nghị định' in type_text_lower or 'NĐ-CP' in doc_number_upper:
        return 'Decree', LAW_RES.Government
    
    elif 'nghị quyết' in type_text_lower and 'chính phủ' in type_text_lower:
        return 'GovernmentResolution', LAW_RES.Government
    
    elif ('quyết định' in type_text_lower and 'thủ tướng' in type_text_lower) or \
         'QĐ-TTG' in doc_number_upper or 'QĐ-TTg' in doc_number:
        return 'PrimeMinisterDecision', LAW_RES.PrimeMinister
    
    elif 'thông tư liên tịch' in type_text_lower:
        return 'JointCircular', LAW_RES.Ministry
    
    elif 'thông tư' in type_text_lower:
        return 'Circular', LAW_RES.Ministry
    
    elif 'nghị quyết' in type_text_lower and 'hội đồng thẩm phán' in type_text_lower:
        return 'SupremeCourtResolution', LAW_RES.SupremeCourt
    
    # CẤP VI: VĂN BẢN ĐỊA PHƯƠNG (hierarchyLevel = 6)
    elif 'nghị quyết' in type_text_lower and 'hđnd' in type_text_lower:
        return 'LocalCouncilResolution', LAW_RES.ProvincialCouncil
    
    elif 'quyết định' in type_text_lower and 'ubnd' in type_text_lower:
        return 'LocalGovernmentDecision', LAW_RES.ProvincialGovernment
    
    # DEFAULT
    else:
        return 'LegalDocument', LAW_RES.Ministry

def extract_specific_ministry(content):
    """Extract specific ministry from content"""
    content_upper = content.upper() if content else ""
    
    ministries = {
        'BỘ LAO ĐỘNG': (LAW_RES.MinistryOfLabor, "Bộ Lao động - Thương binh và Xã hội"),
        'BỘ TÀI CHÍNH': (LAW_RES.MinistryOfFinance, "Bộ Tài chính"),
        'BỘ XÂY DỰNG': (LAW_RES.MinistryOfConstruction, "Bộ Xây dựng"),
        'BỘ CÔNG AN': (LAW_RES.MinistryOfPublicSecurity, "Bộ Công an"),
        'BỘ TƯ PHÁP': (LAW_RES.MinistryOfJustice, "Bộ Tư pháp"),
        'BỘ GIÁO DỤC': (LAW_RES.MinistryOfEducation, "Bộ Giáo dục và Đào tạo"),
        'BỘ Y TẾ': (LAW_RES.MinistryOfHealth, "Bộ Y tế"),
        'BỘ NÔNG NGHIỆP': (LAW_RES.MinistryOfAgriculture, "Bộ Nông nghiệp và Phát triển nông thôn"),
        'BỘ GIAO THÔNG': (LAW_RES.MinistryOfTransport, "Bộ Giao thông Vận tải"),
    }
    
    for keyword, (uri, label) in ministries.items():
        if keyword in content_upper:
            return uri, label
    
    return None, None

def extract_articles_with_structure(html_content):
    """
    Extract articles with full structure: Clause → Point → Subpoint
    Tuân thủ CHÍNH XÁC cấu trúc trong ontology
    """
    soup = BeautifulSoup(html_content, 'html.parser')
    articles = []
    
    # Patterns theo ontology
    article_pattern = re.compile(r'^\s*Điều\s+(\d+)', re.IGNORECASE)
    clause_pattern = re.compile(r'^\s*(\d+)\.\s+')  # Khoản: "1. "
    point_pattern = re.compile(r'^\s*([a-z])\)\s+')  # Điểm: "a) "
    subpoint_pattern = re.compile(r'^\s*([-+*])\s+')  # Tiểu điểm: "- "
    
    paragraphs = soup.find_all('p')
    current_article = None
    current_clause = None
    current_point = None
    
    for p in paragraphs:
        text = p.get_text().strip()
        if not text:
            continue
        
        # Check for Article (Điều)
        article_match = article_pattern.match(text)
        if article_match:
            # Save previous article
            if current_article:
                articles.append(current_article)
            
            article_num = int(article_match.group(1))
            # Extract title (after "Điều X." or "Điều X:")
            title_match = re.search(r'Điều\s+\d+[\.:]?\s*(.+?)(?:\n|$)', text, re.IGNORECASE)
            title = title_match.group(1).strip() if title_match else ""
            
            current_article = {
                'number': article_num,
                'title': title,
                'content': text,
                'clauses': []
            }
            current_clause = None
            current_point = None
            continue
        
        # Check for Clause (Khoản) - only if inside an article
        if current_article:
            clause_match = clause_pattern.match(text)
            if clause_match:
                clause_num = int(clause_match.group(1))
                # Extract content after number
                content = re.sub(r'^\s*\d+\.\s*', '', text).strip()
                
                current_clause = {
                    'number': clause_num,
                    'content': content,
                    'points': []
                }
                current_article['clauses'].append(current_clause)
                current_point = None
                continue
        
        # Check for Point (Điểm) - only if inside a clause
        if current_clause:
            point_match = point_pattern.match(text)
            if point_match:
                point_letter = point_match.group(1)
                content = re.sub(r'^\s*[a-z]\)\s*', '', text).strip()
                
                current_point = {
                    'letter': point_letter,
                    'content': content,
                    'subpoints': []
                }
                current_clause['points'].append(current_point)
                continue
        
        # Check for Subpoint (Tiểu điểm) - only if inside a point
        if current_point:
            subpoint_match = subpoint_pattern.match(text)
            if subpoint_match:
                symbol = subpoint_match.group(1)
                content = re.sub(r'^\s*[-+*]\s*', '', text).strip()
                
                current_point['subpoints'].append({
                    'symbol': symbol,
                    'content': content
                })
    
    # Add last article
    if current_article:
        articles.append(current_article)
    
    return articles

def extract_document_metadata(html_content):
    """Extract metadata from HTML content"""
    soup = BeautifulSoup(html_content, 'html.parser')
    metadata = {}
    
    # Extract status and dates from vbInfo
    vb_info = soup.find('div', class_='vbInfo')
    if vb_info:
        items = vb_info.find_all('li')
        for item in items:
            text = item.get_text()
            if 'Hiệu lực:' in text:
                metadata['status'] = text.split('Hiệu lực:')[1].strip()
            elif 'Ngày có hiệu lực:' in text:
                metadata['effective_date'] = text.split('Ngày có hiệu lực:')[1].strip()
            elif 'Ngày hết hiệu lực:' in text:
                metadata['expiry_date'] = text.split('Ngày hết hiệu lực:')[1].strip()
    
    # Extract issuing date
    date_div = soup.find(string=re.compile(r'ngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4}'))
    if date_div:
        date_str = date_div if isinstance(date_div, str) else date_div.get_text()
        metadata['issuing_date'] = extract_date(date_str)
    
    # Extract title
    title_elem = soup.find(['b', 'strong'], string=re.compile(r'NGHỊ ĐỊNH|LUẬT|THÔNG TƯ|QUYẾT ĐỊNH|NGHỊ QUYẾT', re.IGNORECASE))
    if title_elem:
        next_elem = title_elem.find_next(['b', 'strong'])
        if next_elem:
            metadata['title'] = next_elem.get_text().strip()
    
    return metadata

def create_rdf_graph(vbqppl_data):
    """
    Create RDF graph HOÀN TOÀN tuân thủ ontology structure
    Sử dụng CHÍNH XÁC các classes và properties trong TTL file
    """
    g = Graph()
    g.bind('law', LAW_ONT)
    g.bind('res', LAW_RES)
    g.bind('dct', DCT)
    g.bind('owl', OWL)
    
    for doc_data in vbqppl_data:
        doc_id = doc_data['vbqppl_id']
        doc_number = doc_data.get('number', '')
        
        # Create clean URI
        clean_number = re.sub(r'[/\s]', '-', doc_number) if doc_number else str(doc_id)
        doc_uri = LAW_RES[f"doc_{clean_number}"]
        
        # Extract metadata
        metadata = extract_document_metadata(doc_data['html'])
        
        # Determine document type and issuing body
        doc_type_class, default_issuing_body = determine_document_type_and_issuer(
            doc_data.get('type', ''),
            doc_number
        )
        
        # Extract year and hierarchy level
        year, hierarchy_level = extract_document_number_details(doc_number)
        
        # === ADD DOCUMENT TYPE (exact class from ontology) ===
        type_class = LAW_ONT[doc_type_class]
        g.add((doc_uri, RDF.type, type_class))
        
        # === DATATYPE PROPERTIES (exact from ontology) ===
        
        # :documentNumber (xsd:string)
        if doc_number:
            g.add((doc_uri, LAW_ONT.documentNumber, 
                   Literal(doc_number, datatype=XSD.string)))
        
        # :documentYear (xsd:gYear)
        if year:
            g.add((doc_uri, LAW_ONT.documentYear, 
                   Literal(year, datatype=XSD.gYear)))
        
        # :title (xsd:string with lang tag)
        if metadata.get('title'):
            g.add((doc_uri, LAW_ONT.title, 
                   Literal(metadata['title'], lang='vi')))
        
        # :issuingDate (xsd:date)
        if metadata.get('issuing_date'):
            g.add((doc_uri, LAW_ONT.issuingDate, 
                   Literal(metadata['issuing_date'], datatype=XSD.date)))
        
        # :effectiveDate (xsd:date)
        if metadata.get('effective_date'):
            date_str = extract_date(metadata['effective_date'])
            if date_str:
                g.add((doc_uri, LAW_ONT.effectiveDate, 
                       Literal(date_str, datatype=XSD.date)))
        
        # :expiryDate (xsd:date)
        if metadata.get('expiry_date'):
            date_str = extract_date(metadata['expiry_date'])
            if date_str:
                g.add((doc_uri, LAW_ONT.expiryDate, 
                       Literal(date_str, datatype=XSD.date)))
        
        # :status (xsd:string)
        if metadata.get('status'):
            g.add((doc_uri, LAW_ONT.status, 
                   Literal(metadata['status'], datatype=XSD.string)))
        
        # :hierarchyLevel (xsd:positiveInteger)
        if hierarchy_level:
            g.add((doc_uri, LAW_ONT.hierarchyLevel, 
                   Literal(hierarchy_level, datatype=XSD.positiveInteger)))
        
        # === ISSUING BODY ===
        
        # Check for specific ministry
        specific_ministry_uri, specific_ministry_label = extract_specific_ministry(
            doc_data.get('content', '')
        )
        
        issuing_body_uri = specific_ministry_uri or default_issuing_body
        
        # Create issuing body instance if specific
        if specific_ministry_uri:
            g.add((issuing_body_uri, RDF.type, LAW_ONT.IssuingBody))
            g.add((issuing_body_uri, RDFS.label, Literal(specific_ministry_label, lang='vi')))
        
        # :hasIssuingBody (FunctionalProperty)
        g.add((doc_uri, LAW_ONT.hasIssuingBody, issuing_body_uri))
        
        # === EXTRACT ARTICLES WITH FULL STRUCTURE ===
        articles = extract_articles_with_structure(doc_data['html'])
        
        for article_data in articles:
            article_num = article_data['number']
            article_uri = LAW_RES[f"doc_{clean_number}_article_{article_num}"]
            
            # Add Article
            g.add((article_uri, RDF.type, LAW_ONT.Article))
            g.add((article_uri, LAW_ONT.articleNumber, 
                   Literal(article_num, datatype=XSD.positiveInteger)))
            
            if article_data.get('title'):
                g.add((article_uri, LAW_ONT.title, 
                       Literal(article_data['title'], lang='vi')))
            
            g.add((article_uri, LAW_ONT.content, 
                   Literal(article_data['content'], lang='vi')))
            
            # Link: Document ←→ Article
            g.add((doc_uri, LAW_ONT.hasArticle, article_uri))
            g.add((article_uri, LAW_ONT.partOf, doc_uri))
            
            # === ADD CLAUSES ===
            for clause_data in article_data.get('clauses', []):
                clause_num = clause_data['number']
                clause_uri = LAW_RES[f"doc_{clean_number}_article_{article_num}_clause_{clause_num}"]
                
                g.add((clause_uri, RDF.type, LAW_ONT.Clause))
                g.add((clause_uri, LAW_ONT.clauseNumber, 
                       Literal(clause_num, datatype=XSD.positiveInteger)))
                g.add((clause_uri, LAW_ONT.content, 
                       Literal(clause_data['content'], lang='vi')))
                
                # Link: Article ←→ Clause
                g.add((article_uri, LAW_ONT.hasClause, clause_uri))
                g.add((clause_uri, LAW_ONT.partOf, article_uri))
                
                # === ADD POINTS ===
                for point_data in clause_data.get('points', []):
                    point_letter = point_data['letter']
                    point_uri = LAW_RES[f"doc_{clean_number}_article_{article_num}_clause_{clause_num}_point_{point_letter}"]
                    
                    g.add((point_uri, RDF.type, LAW_ONT.Point))
                    g.add((point_uri, LAW_ONT.pointLetter, 
                           Literal(point_letter, datatype=XSD.string)))
                    g.add((point_uri, LAW_ONT.content, 
                           Literal(point_data['content'], lang='vi')))
                    
                    # Link: Clause ←→ Point
                    g.add((clause_uri, LAW_ONT.hasPoint, point_uri))
                    g.add((point_uri, LAW_ONT.partOf, clause_uri))
                    
                    # === ADD SUBPOINTS ===
                    subpoint_count = 0
                    for subpoint_data in point_data.get('subpoints', []):
                        subpoint_count += 1
                        subpoint_uri = LAW_RES[f"doc_{clean_number}_article_{article_num}_clause_{clause_num}_point_{point_letter}_subpoint_{subpoint_count}"]
                        
                        g.add((subpoint_uri, RDF.type, LAW_ONT.Subpoint))
                        g.add((subpoint_uri, LAW_ONT.subpointSymbol, 
                               Literal(subpoint_data['symbol'], datatype=XSD.string)))
                        g.add((subpoint_uri, LAW_ONT.content, 
                               Literal(subpoint_data['content'], lang='vi')))
                        
                        # Link: Point ←→ Subpoint
                        g.add((point_uri, LAW_ONT.hasSubpoint, subpoint_uri))
                        g.add((subpoint_uri, LAW_ONT.partOf, point_uri))
    
    return g

def insert_to_graphdb(rdf_graph):
    """Insert RDF graph to GraphDB"""
    rdf_data = rdf_graph.serialize(format='turtle')
    
    headers = {
        'Content-Type': 'application/x-turtle'
    }
    
    response = requests.post(
        sparql_endpoint,
        data=rdf_data,
        headers=headers
    )
    
    if response.status_code in [200, 204]:
        print(f"✓ Successfully inserted {len(rdf_graph)} triples to GraphDB")
        return True
    else:
        print(f"✗ Failed to insert data: {response.status_code}")
        print(f"Response: {response.text}")
        return False