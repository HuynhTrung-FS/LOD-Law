"""
Resuable SPARQL queries for Vietnamese Law System
Similar to SQLAlchemy model queries
"""
from crawl.utils.dictionary_helper import create_legal_field_uri, create_subtopic_uri
from models.graphdb_connection import get_sparql_session
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DictionaryQueries:
    """Query builder for legal documents (similar to ORM queries)"""
    def check_field_topic_exists(field_id: str) -> bool:
        """
        Check if a legal field already exists in GraphDB
        
        Args:
            field_id: UUID of the field
            graphdb_connection: Connection to GraphDB
        
        Returns:
            True if exists, False otherwise
        """
        # Create the same URI we would use
        field_uri = create_legal_field_uri(field_id)
        
        # SPARQL query to check existence
        query = f"""
        ASK {{
            <{field_uri}> a onto:LegalField .
        }}
        """
        
        try:
            # Execute query through your GraphDB connection
            with get_sparql_session() as session:
                # Assuming session has execute_query method
                result = session.execute_query(query, add_prefixes=True)
                # ASK query returns boolean
                return result.get('boolean', False) if isinstance(result, dict) else False
        except Exception as e:
            logger.error(f"Error checking field existence {field_id}: {e}")
            return False
        
    def check_subtopic_exists(subtopic_id: str) -> bool:
        """
        Check if a subtopic already exists in GraphDB
        
        Args:
            subtopic_id: UUID of the subtopic
        
        Returns:
            True if exists, False otherwise
        """
        
        # Create the same URI we would use
        subtopic_uri = create_subtopic_uri(subtopic_id)
        
        # SPARQL query to check existence
        query = f"""
        PREFIX onto: <http://laws.vietnam.gov.vn/ontology#>
        
        ASK {{
            <{subtopic_uri}> a onto:LegalField .
        }}
        """

        try:
            # Execute query through your GraphDB connection
            with get_sparql_session() as session:
                # Assuming session has execute_query method
                result = session.execute_query(query, add_prefixes=True)
                # ASK query returns boolean
                return result.get('boolean', False) if isinstance(result, dict) else False
        except Exception as e:
            logger.error(f"Error checking field existence {subtopic_id}: {e}")
            return False
        