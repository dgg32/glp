// Japan, FY2024: monthly value (yen) of GLP-1 and GIP/GLP-1 receptor agonists by substance, all care settings.
// Twin of queries/jp-glp1-monthly-uptake.rq. Products alone only; masked month cells are left out.
MATCH (sub:Substance)-[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)-[:BROADER*0..]->(:TherapeuticClass {id: 'GLP1ReceptorAgonist'})
MATCH (sub)<-[:HAS_ACTIVE_SUBSTANCE]-(prod:MedicinalProduct {isCombinationProduct: false})
      <-[:ABOUT_PRODUCT]-(:QuantitySlice {breakdown: 'month'})-[:OBSERVATION]->(o:Observation)
WHERE o.quantity IS NOT NULL AND prod.nhiPrice IS NOT NULL
RETURN substring(toString(o.month), 0, 7) AS month, sub.prefLabel AS substance,
       round(sum(o.quantity * prod.nhiPrice) / 1000000) AS yenMillion
ORDER BY month, yenMillion DESC
