// Japan (NDB FY2024, yen) vs Connecticut (Medicare Part D 2024, gross USD): each class's share of the country's
// diabetes drug value, through the shared class tree. Single-ingredient products only. Shares, not amounts.
// Twin of queries/jp-vs-connecticut-class-mix.rq.
CALL () {
  MATCH (s0:QuantitySlice {breakdown: 'prefecture'})-[:ABOUT_PRODUCT]->(p0:MedicinalProduct {isCombinationProduct: false})
  WHERE s0.totalQuantity IS NOT NULL
  RETURN sum(s0.totalQuantity * p0.nhiPrice) AS jpAll
}
CALL () {
  MATCH (r0:Prescription)-[:FOR_PRODUCT]->(:MedicinalProduct {isCombinationProduct: false})
  RETURN sum(r0.totalDrugCost) AS usAll
}
MATCH (cls:TherapeuticClass)
WHERE cls.id IN ['Insulin', 'Biguanide', 'Sulfonylurea', 'Thiazolidinedione', 'DPP4Inhibitor',
                 'AlphaGlucosidaseInhibitor', 'Glinide', 'Glimin', 'SGLT2Inhibitor', 'GLP1ReceptorAgonist']
CALL (cls) {
  OPTIONAL MATCH (prod:MedicinalProduct {isCombinationProduct: false})-[:HAS_ACTIVE_SUBSTANCE]->(:Substance)
        -[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)-[:BROADER*0..]->(cls)
  CALL (prod) {
    OPTIONAL MATCH (s:QuantitySlice {breakdown: 'prefecture'})-[:ABOUT_PRODUCT]->(prod) WHERE s.totalQuantity IS NOT NULL
    RETURN sum(s.totalQuantity * prod.nhiPrice) AS jp
  }
  CALL (prod) {
    OPTIONAL MATCH (rx:Prescription)-[:FOR_PRODUCT]->(prod)
    RETURN sum(rx.totalDrugCost) AS us
  }
  RETURN sum(jp) AS jp, sum(us) AS us
}
RETURN cls.prefLabel AS class, round(1000 * jp / jpAll) / 10 AS japanPct,
       round(1000 * us / usAll) / 10 AS connecticutPct
ORDER BY japanPct DESC
