# Documents:

- Link: https://graphdb.ontotext.com/documentation/11.2/index.html

# Run dockerfile:

- File: LOD-OWL/docker-compose.yml

```
  docker compose up -d
```

# Run file ontology to setup graphDB folllowed by ontology:

- File: ontology/vietnam_law_ontology.ttl

```
    curl -X POST -H "Content-Type: text/turtle" \
  -T ontology/vietnam_law_ontology.ttl \
  http://localhost:7200/repositories/<name-repo-in-graphDB>/statements
```
