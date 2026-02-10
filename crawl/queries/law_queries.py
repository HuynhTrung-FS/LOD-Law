"""
Resuable SPARQL queries for Vietnamese Law System
Similar to SQLAlchemy model queries
"""
from models.graphdb_connection import get_sparql_session
from typing import Dict, Any, Optional
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class LawQueries:
    """Query builder for legal documents (similar to ORM queries)"""

    @staticmethod
    def get_all_laws():
        """
            Get all laws (similar to Session.query(Law).all())
        """
        query = f"""
            SELECT ?law ?title ?number ?year ?status
            WHERE {{
                ?law a onto:Law ;
                    onto:title ?title ;
                    onto:documentNumber ?number ;
                    onto:documentYear ?year ;
                    onto:status ?status .

                FILTER(lang(?title) = "vi")
            }}
            ORDER BY DESC(?year)
            LIMIT 100
        """

        with get_sparql_session() as session:
            return session.execute_query(query)
        
    @staticmethod
    def get_document_by_uri(doc_uri: str) -> Optional[Dict[str, Any]]:
        """
        Get document by URI (similar to Session.query(LegalDocument).get(doc_uri))
        
        Args:
            doc_uri: Full document URI
        
        Returns:
            Document dictionary or None if not found
        """
        query = f"""
            SELECT *
            WHERE {{
                BIND(<{doc_uri}> AS ?doc_uri)
                
                ?doc a ?docType .
                
                FILTER(lang(?title) = "vi" || !BOUND(?title))
            }}
            LIMIT 1
        """

        try:
            with get_sparql_session() as session:
                results = session.execute_query(query, add_prefixes=False)
                if results:
                    return results[0] if results else None
                return None
        except Exception as e:
            logger.error(f"Error getting document by URI {doc_uri}: {e}")
            return None