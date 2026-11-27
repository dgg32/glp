// Products that are GLP-1 receptor agonist products (the OWL defined class dm:GLP1Product), by country and
// Japanese therapeutic category. Twin of queries/jp-glp1-by-japanese-category-reasoning.rq (Stardog, reasoning on).
// The label GLP1Product was set at load time by the Cypher compiled from the owl:equivalentClass restriction.
MATCH (prod:GLP1Product)
OPTIONAL MATCH (prod)-[:IN_JAPANESE_DRUG_CLASS]->(jp:JapaneseDrugClass)
WITH prod, CASE WHEN jp IS NULL THEN 'US (Connecticut)' ELSE 'Japan' END AS country,
     coalesce(jp.prefLabel_ja, '-') AS category
UNWIND [n IN [prod.name, prod.name_ja] WHERE n IS NOT NULL] AS name
RETURN country, category, count(DISTINCT prod) AS products, min(name) AS example
ORDER BY country, category
