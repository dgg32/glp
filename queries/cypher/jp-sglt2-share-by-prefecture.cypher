// Japan, FY2024: SGLT2 inhibitors' share of diabetes drug value (yen) by prefecture, all care settings,
// products alone or in combination. Twin of queries/jp-sglt2-share-by-prefecture.rq. Masked cells are left out.
MATCH (pref:Prefecture)<-[:PREFECTURE]-(o:Observation)<-[:OBSERVATION]-(:QuantitySlice {breakdown: 'prefecture'})
      -[:ABOUT_PRODUCT]->(prod:MedicinalProduct)
WHERE o.quantity IS NOT NULL
WITH pref, o.quantity * prod.nhiPrice AS yen,
     EXISTS { (prod)-[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass {id: 'SGLT2Inhibitor'}) } AS isSglt2
WITH pref.prefLabel_ja AS prefecture, pref.prefLabel AS en,
     sum(CASE WHEN isSglt2 THEN yen ELSE 0 END) AS sglt2, sum(yen) AS yen
RETURN prefecture, en, round(sglt2 / 1000000) AS sglt2YenMillion, round(yen / 1000000) AS allYenMillion,
       round(1000 * sglt2 / yen) / 10 AS sglt2SharePct
ORDER BY sglt2SharePct DESC
