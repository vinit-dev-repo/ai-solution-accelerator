# Changelog

## [0.1.0]

- K03-01 pgvector provider (`default`) with K03's own migration, cosine search, dimension and model checks.
- K03-01 in-process exact provider (`memory`) passing the same contract checks.
- K03-04 project filter applied inside the query before ranking; fails closed.
- K03-06 deletion of a document or a version; one live version per document.
