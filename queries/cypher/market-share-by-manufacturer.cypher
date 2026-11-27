// Market share by manufacturer within SGLT2 inhibitors and GLP-1 receptor agonists (claims and cost).
// Twin of queries/market-share-by-manufacturer.rq. Byetta has two application holders and appears under both;
// the class total counts every claim once.
MATCH (cls:TherapeuticClass) WHERE cls.id IN ['SGLT2Inhibitor', 'GLP1ReceptorAgonist']
CALL (cls) {
  MATCH (rx:Prescription)-[:FOR_PRODUCT]->(:MedicinalProduct)-[:HAS_ACTIVE_SUBSTANCE]->(:Substance)
        -[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)-[:BROADER*0..]->(cls)
  RETURN sum(rx.totalClaims) AS classClaims
}
MATCH (rx:Prescription)-[:FOR_PRODUCT]->(prod:MedicinalProduct)-[:HAS_ACTIVE_SUBSTANCE]->(:Substance)
      -[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)-[:BROADER*0..]->(cls)
OPTIONAL MATCH (prod)-[:MANUFACTURED_BY]->(org:Organization)
WITH cls.prefLabel AS class, coalesce(org.name, 'generic (no single manufacturer)') AS company,
     sum(rx.totalClaims) AS claimsTotal, round(sum(rx.totalDrugCost)) AS costTotal, classClaims
RETURN class, company, claimsTotal, costTotal, round(1000.0 * claimsTotal / classClaims) / 10 AS claimSharePct
ORDER BY class, claimsTotal DESC
