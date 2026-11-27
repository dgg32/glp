// Japan, FY2024: generic share of dispensed tablets per month, oral outpatient (community pharmacy) only, by class.
// Twin of queries/jp-generic-share-by-month.rq. Masked month cells are left out.
MATCH (cls:TherapeuticClass)
WHERE cls.id IN ['Biguanide', 'Sulfonylurea', 'Thiazolidinedione', 'DPP4Inhibitor', 'AlphaGlucosidaseInhibitor', 'Glinide']
MATCH (:CareSetting {id: 'outpatient-external'})<-[:CARE_SETTING]-(s:QuantitySlice {breakdown: 'month'})
      -[:ABOUT_PRODUCT]->(prod:MedicinalProduct {isCombinationProduct: false})
      -[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(cls)
MATCH (s)-[:OBSERVATION]->(o:Observation)
WHERE o.quantity IS NOT NULL AND prod.isGeneric IS NOT NULL
WITH cls.prefLabel AS class, substring(toString(o.month), 0, 7) AS month,
     sum(CASE WHEN prod.isGeneric THEN o.quantity ELSE 0 END) AS gen, sum(o.quantity) AS q
RETURN class, month, CASE WHEN q = 0 THEN null ELSE round(1000 * gen / q) / 10 END AS genericPct
ORDER BY class, month
