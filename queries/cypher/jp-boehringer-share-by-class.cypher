// Japan, FY2024: value share (yen) by corporate group in the SGLT2 and DPP-4 classes, groups above 1 bn yen.
// Twin of queries/jp-boehringer-share-by-class.rq. Nippon Boehringer Ingelheim links to the same GLEIF group as
// the US application holder (PART_OF_CORPORATE_GROUP), so one node finds the company in both countries.
MATCH (cls:TherapeuticClass) WHERE cls.id IN ['SGLT2Inhibitor', 'DPP4Inhibitor']
CALL (cls) {
  MATCH (s0:QuantitySlice {breakdown: 'prefecture'})-[:ABOUT_PRODUCT]->(p:MedicinalProduct)
        -[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(cls)
  WHERE s0.totalQuantity IS NOT NULL
  RETURN sum(s0.totalQuantity * p.nhiPrice) AS classYen
}
MATCH (s:QuantitySlice {breakdown: 'prefecture'})-[:ABOUT_PRODUCT]->(prod:MedicinalProduct)
      -[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(cls)
WHERE s.totalQuantity IS NOT NULL
OPTIONAL MATCH (prod)-[:MANUFACTURED_BY]->(mah:Organization)
OPTIONAL MATCH (mah)-[:PART_OF_CORPORATE_GROUP]->(grp:Organization)
WITH cls, classYen, s.totalQuantity * prod.nhiPrice AS yen, coalesce(grp, mah) AS org
WITH cls.prefLabel AS class, coalesce(org.name, '(no single holder: unified-name generic)') AS company,
     sum(yen) AS yen, classYen
WHERE yen > 1000000000
RETURN class, company, round(yen / 1000000) AS yenMillion, round(1000 * yen / classYen) / 10 AS sharePct
ORDER BY class, yenMillion DESC
