// Japan, FY2024: value share by therapeutic class, all care settings, in yen (quantity x NHI price).
// Twin of queries/jp-class-share-yen.rq. Single-ingredient products by class; combination products as one row.
// National totals come from the prefecture slices; masked totals are left out.
CALL () {
  MATCH (s0:QuantitySlice {breakdown: 'prefecture'})-[:ABOUT_PRODUCT]->(p:MedicinalProduct)
  WHERE s0.totalQuantity IS NOT NULL
  RETURN sum(s0.totalQuantity * p.nhiPrice) AS allYen
}
MATCH (s:QuantitySlice {breakdown: 'prefecture'})-[:ABOUT_PRODUCT]->(prod:MedicinalProduct)
WHERE s.totalQuantity IS NOT NULL
CALL (prod) {
  MATCH (prod)-[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)
        -[:BROADER*0..]->(cls:TherapeuticClass)
  WHERE NOT prod.isCombinationProduct
    AND cls.id IN ['Insulin', 'Biguanide', 'Sulfonylurea', 'Thiazolidinedione', 'DPP4Inhibitor',
                   'AlphaGlucosidaseInhibitor', 'Glinide', 'Glimin', 'SGLT2Inhibitor', 'GLP1ReceptorAgonist']
  RETURN cls.prefLabel AS class
  UNION ALL
  UNWIND CASE WHEN prod.isCombinationProduct THEN ['(combination products)'] ELSE [] END AS class
  RETURN class
}
WITH class, sum(s.totalQuantity * prod.nhiPrice) AS yen, allYen
RETURN class, round(yen / 1000000) AS yenMillion, round(1000 * yen / allYen) / 10 AS sharePct
ORDER BY yenMillion DESC
