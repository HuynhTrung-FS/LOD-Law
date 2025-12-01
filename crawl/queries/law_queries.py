"""
Resuable SPARQL queries for Vietnamese Law System
Similar to SQLAlchemy model queries
"""
from models.graphdb_connection import get_sparql_session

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