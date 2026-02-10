import logging
import os
import re
import uuid
from datetime import datetime

from bs4 import BeautifulSoup
from rdflib import Graph
from tenacity import retry, stop_after_attempt, wait_fixed
from crawl.models.graphdb_connection import get_sparql_session
from crawl.utils.extract_dictionary_to_graphdb import create_rdf_topics, insert_subtopics_complete, insert_to_graphdb, insert_topics_to_graphdb, process_file
from utils.dictionary_helper import create_relation_rdf, read_json_file, convert_roman_to_num, extract_input

# Đường dẫn file
TOPIC_FILE = r"./crawl/data/phap-dien/jdChuDe.json"
SUBJECT_FILE = r"./crawl/data/phap-dien/jdDeMuc.json"
TREE_NODE = r"./crawl/data/phap-dien/jdAllTree.json"
SUBJECT_DIRECTORY = r"./crawl/data/phap-dien/demuc"

# Thiết lập logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('process.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

# Thiết lập logger cho lỗi
error_logger = logging.getLogger('error_logger')
error_handler = logging.FileHandler('error_log.txt', encoding='utf-8')
error_handler.setLevel(logging.ERROR)
error_formatter = logging.Formatter('%(asctime)s - %(levelname)s - File: %(filename)s - %(message)s')
error_handler.setFormatter(error_formatter)
error_logger.addHandler(error_handler)

def process_and_insert_topics():
    print("Load Topics From File ...")
    chudes = read_json_file(TOPIC_FILE)
    
    rdf_graph = create_rdf_topics(chudes)
    print(f"Created RDF graph with {len(rdf_graph)} triples")
    
    # Insert to GraphDB
    if not rdf_graph or len(rdf_graph) == 0:
        print("Empty RDF graph, nothing to insert")
        return
    
    success = insert_topics_to_graphdb(rdf_graph)
    
    return success

def process_and_insert_subjects():
    # Logic thêm dữ liệu từ jdDeMuc.json vào bảng Pdsubject
    print("Load Subjects From File ...")
    demucs = read_json_file(SUBJECT_FILE)
    if demucs:
        success = insert_subtopics_complete(demucs, True)
    else:
        success = []
    print("Inserted all subjects!")
    return success

def process_and_insert_tree_nodes_with_subjects():
    json_tree_nodes = read_json_file(TREE_NODE)
    all_relations = []

    for file_name in os.listdir(SUBJECT_DIRECTORY):
        if not file_name.endswith(".html"):
            continue

        try:
            rels = process_file(file_name, json_tree_nodes, SUBJECT_DIRECTORY)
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
    

# def process_one_file(file_name):
#     process_and_insert_topics()
#     process_and_insert_subjects()
#     # Chức năng này sẽ xử lý một file duy nhất
#     json_tree_nodes = read_json_file(TREE_NODE)
#     dieus_lienquan = []
#     process_file(file_name, json_tree_nodes, dieus_lienquan)
#     return dieus_lienquan