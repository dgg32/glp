// Cost per claim and per 30-day fill by therapeutic class (Connecticut, Medicare Part D 2024).
// Twin of queries/cost-per-claim-by-class.rq. Single-ingredient products only; like the SPARQL triple pattern,
// a prescription without a 30-day fill count is left out.
MATCH (cls:TherapeuticClass)
WHERE cls.id IN ['Biguanide', 'Sulfonylurea', 'Thiazolidinedione', 'DPP4Inhibitor', 'SGLT2Inhibitor',
                 'GLP1ReceptorAgonist', 'LongActingInsulin']
MATCH (rx:Prescription)-[:FOR_PRODUCT]->(:MedicinalProduct {isCombinationProduct: false})
      -[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)-[:BROADER*0..]->(cls)
WHERE rx.total30DayFills IS NOT NULL
RETURN cls.prefLabel AS class, sum(rx.totalClaims) AS claimsTotal, round(sum(rx.totalDrugCost)) AS costTotal,
       round(sum(rx.totalDrugCost) / sum(rx.totalClaims)) AS costPerClaim,
       round(sum(rx.totalDrugCost) / sum(rx.total30DayFills)) AS costPer30DayFill
ORDER BY costPer30DayFill DESC
