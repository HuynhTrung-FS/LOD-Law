import os
from SPARQLWrapper import SPARQLWrapper, JSON, POST, DIGEST
from contextlib import contextmanager
from dotenv import load_dotenv, find_dotenv
from typing import Dict, List, Any, Optional
import logging

# Load environment variables
print("DOTENV PATH:", find_dotenv())
load_dotenv(find_dotenv())

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class GraphDBConfig:
    """Configuration for GraphDB connection"""
    def __init__(self):
        # GraphDB connection settings from environment
        self.GRAPHDB_URL = os.getenv(
            "GRAPHDB_URL"
        )
        self.REPOSITORY_ID = os.getenv(
            "GRAPHDB_REPOSITORY"
        )
        self.USERNAME = os.getenv("GRAPHDB_USERNAME")
        self.PASSWORD = os.getenv("GRAPHDB_PASSWORD")
        
        # Construct full endpoint URLs
        self.QUERY_ENDPOINT = f"{self.GRAPHDB_URL}/repositories/{self.REPOSITORY_ID}"
        self.UPDATE_ENDPOINT = f"{self.GRAPHDB_URL}/repositories/{self.REPOSITORY_ID}/statements"
        
        # Namespaces for Vietnamese Law Ontology
        self.NAMESPACES = {
            'law': 'http://laws.vietnam.gov.vn/resource#',
            'onto': 'http://laws.vietnam.gov.vn/ontology#',
            'rdf': 'http://www.w3.org/1999/02/22-rdf-syntax-ns#',
            'rdfs': 'http://www.w3.org/2000/01/rdf-schema#',
            'owl': 'http://www.w3.org/2002/07/owl#',
            'xsd': 'http://www.w3.org/2001/XMLSchema#',
            'skos': 'http://www.w3.org/2004/02/skos/core#',
            'dct': 'http://purl.org/dc/terms/',
        }
    
    def get_prefix_string(self) -> str:
        """Generate SPARQL PREFIX declarations"""
        return '\n'.join([
            f"PREFIX {prefix}: <{uri}>"
            for prefix, uri in self.NAMESPACES.items()
        ])

class GraphDBConnection:
    """Main connection manager for GraphDB"""
    def __init__(self, config: Optional[GraphDBConfig] = None):
        self.config = config or GraphDBConfig()
        self._sparql_query = None
        self._sparql_update = None
        logger.info(f"Connecting to GraphDB at {self.config.QUERY_ENDPOINT}")

    def _get_query_wrapper(self) -> SPARQLWrapper:
        """Create SPARQL query wrapper (for SELECT/ASK/CONSTRUCT)"""
        if not self._sparql_query:
            self._sparql_query = SPARQLWrapper(self.config.QUERY_ENDPOINT)
            self._sparql_query.setReturnFormat(JSON)

            # Add authentication if provided
            if self.config.USERNAME and self.config.PASSWORD:
                self._sparql_query.setHTTPAuth(DIGEST)
                self._sparql_query.setCredentials(
                    self.config.USERNAME,
                    self.config.PASSWORD
                )
        
        return self._sparql_query
    
    def _get_update_wrapper(self) -> SPARQLWrapper:
        if not self._sparql_update:
            self._sparql_update = SPARQLWrapper(self.config.UPDATE_ENDPOINT)
            self._sparql_update.setMethod(POST)

            # Add authentication if provided
            if self.config.USERNAME and self.config.PASSWORD:
                self._sparql_update.setHTTPAuth(DIGEST)
                self._sparql_update.setCredentials(
                    self.config.USERNAME,
                    self.config.PASSWORD
                )
        
        return self._sparql_update
    
    def execute_query(self, query: str, add_prefixes: bool = True) -> List[Dict[str, Any]]:
        """
        Execute a SPARQL SELECT query
        
        Args:
            query: SPARQL SELECT query
            add_prefixes: Automatically add namespace prefixes
            
        Returns:
            List of result dictionaries
        """
        try:
            # add prefixes if requested
            if add_prefixes and not query.strip().upper().startswith('PREFIX'):
                query = f"{self.config.get_prefix_string()}\n\n{query}"

            sparql = self._get_query_wrapper()
            sparql.setQuery(query)

            logger.debug(f"Executing query:\n {query} ")

            results = sparql.query().convert()
            bindings = results.get("results", {}).get("bindings",[])

            return [
                {
                    key: binding[key].get("value")
                    for key in binding
                }
                for binding in bindings
            ]
        
        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            raise

    def execute_update(self, update_query: str, add_prefixes: bool = True) -> bool:
        """
        Execute a SPARQL UPDATE query (INSERT/DELETE)
        
        Args:
            update_query: SPARQL UPDATE query
            add_prefixes: Automatically add namespace prefixes
            
        Returns:
            True if successful  
        """
        try:
            # Add prefixes if requested
            if add_prefixes and not update_query.strip().upper().startswith('PREFIX'):
                update_query = f"{self.config.get_prefix_string()}\n\n{update_query}"
            
            sparql = self._get_update_wrapper()
            sparql.setQuery(update_query)

            logger.debug(f"Executing update:\n{update_query}")

            sparql.query()
            return True
        
        except Exception as e:
            logger.error(f"Update execution failed: {e}")
            raise
    
    def count_triples(self) -> int:
        """
            Count total triples in repository
        """
        query = "SELECT (COUNT(*) as ?count) WHERE {?s ?p ?o}"
        results = self.execute_query(query, add_prefixes=False)
        return int(results[0]['count']) if results else 0
    
    def check_connection(self) -> bool:
        """
            Test connection to GraphDB
        """
        try:
            count = self.count_triples()
            logger.info(f"Connection successful. Repository contains {count} triples.")
            return True
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            return False

# Global connection instance        
_connection = None

def get_connection() -> GraphDBConnection:
    """
        Get or create global GraphDB connection
    """
    global _connection
    if not _connection:
        _connection = GraphDBConnection()
    return _connection

@contextmanager
def get_sparql_session():
    """
        Context manager for SPARQL operations (similar to get_session for SQLAlchemy)
        
        Usage:
            with get_sparql_session() as session:
                results = session.execute_query("SELECT * WHERE { ?s ?p ?o } LIMIT 10")
    """
    connection = get_connection()
    try:
        yield connection
    
    except Exception as e:
        logger.error(f"SPARQL session failed: {e}")
        raise




# ==========================================
# Helper Functions for Common Operations
# ==========================================

# def init_repository():
#     """Initialize repository by loading ontology"""
#     logger.info("Initializing repository with ontology...")
    
#     # Path to your ontology file
#     ontology_path = os.path.join(
#         os.path.dirname(__file__), 
#         'vietnamese_law_ontology.ttl'
#     )
    
#     if not os.path.exists(ontology_path):
#         logger.warning(f"Ontology file not found at {ontology_path}")
#         return
    
#     with get_sparql_session() as session:
#         # Read ontology file
#         with open(ontology_path, 'r', encoding='utf-8') as f:
#             ontology_content = f.read()
        
#         # Insert ontology into repository
#         insert_query = f"""
#         INSERT DATA {{
#             GRAPH <http://laws.vietnam.gov.vn/ontology> {{
#                 {ontology_content}
#             }}
#         }}
#         """
        
#         session.execute_update(insert_query, add_prefixes=False)
#         logger.info("Ontology loaded successfully")


# def clear_repository():
#     """Clear all data from repository"""
#     logger.warning("Clearing all data from repository...")
    
#     delete_query = "DELETE { ?s ?p ?o } WHERE { ?s ?p ?o }"
    
#     with get_sparql_session() as session:
#         session.execute_update(delete_query, add_prefixes=False)
#         logger.info("Repository cleared")


# def get_all_classes() -> List[Dict[str, str]]:
#     """Get all OWL classes in the ontology"""
#     query = """
#     SELECT ?class ?labelVi ?labelEn
#     WHERE {
#         ?class a owl:Class .
#         OPTIONAL { ?class rdfs:label ?labelVi FILTER(lang(?labelVi) = "vi") }
#         OPTIONAL { ?class rdfs:label ?labelEn FILTER(lang(?labelEn) = "en") }
#     }
#     ORDER BY ?class
#     """
    
#     with get_sparql_session() as session:
#         return session.execute_query(query)


# def get_all_properties() -> List[Dict[str, str]]:
#     """Get all properties in the ontology"""
#     query = """
#     SELECT DISTINCT ?property ?labelVi ?type
#     WHERE {
#         {
#             ?property a owl:ObjectProperty .
#             BIND("ObjectProperty" as ?type)
#         }
#         UNION
#         {
#             ?property a owl:DatatypeProperty .
#             BIND("DatatypeProperty" as ?type)
#         }
#         OPTIONAL { ?property rdfs:label ?labelVi FILTER(lang(?labelVi) = "vi") }
#     }
#     ORDER BY ?property
#     """
    
#     with get_sparql_session() as session:
#         return session.execute_query(query)