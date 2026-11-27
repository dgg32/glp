// How many prescribers use SGLT2 inhibitors, GLP-1 receptor agonists, or both?
// Twin of queries/prescriber-overlap-reasoning.rq (Stardog, reasoning on). Here the OWL defined classes are
// labels that scripts/load_neo4j.py set once, with the Cypher that build_ogs.py compiled from owl:equivalentClass.
MATCH (d:HealthcareProfessional) RETURN '1 all prescribers' AS `group`, count(d) AS prescribers
UNION ALL
MATCH (d:SGLT2Prescriber) RETURN '2 SGLT2 prescribers' AS `group`, count(d) AS prescribers
UNION ALL
MATCH (d:GLP1Prescriber) RETURN '3 GLP-1 prescribers' AS `group`, count(d) AS prescribers
UNION ALL
MATCH (d:SGLT2Prescriber:GLP1Prescriber) RETURN '4 both' AS `group`, count(d) AS prescribers
