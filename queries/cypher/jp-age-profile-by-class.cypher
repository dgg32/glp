// Japan, FY2024: share of each class's value (yen) dispensed to patients aged 75 and over, from the sex-age
// tables, all care settings, products alone or in combination. Masked cells are left out.
// Twin of queries/jp-age-profile-by-class.rq. DISTINCT: a product with two substances of one class counts once.
MATCH (cls:TherapeuticClass)
WHERE cls.id IN ['Insulin', 'Biguanide', 'Sulfonylurea', 'Thiazolidinedione', 'DPP4Inhibitor',
                 'AlphaGlucosidaseInhibitor', 'Glinide', 'Glimin', 'SGLT2Inhibitor', 'GLP1ReceptorAgonist']
MATCH (prod:MedicinalProduct)-[:HAS_ACTIVE_SUBSTANCE]->(:Substance)-[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)
      -[:BROADER*0..]->(cls)
WITH DISTINCT cls, prod
MATCH (prod)<-[:ABOUT_PRODUCT]-(:QuantitySlice {breakdown: 'sex-age'})-[:OBSERVATION]->(o:Observation)
      -[:SEX_AGE_GROUP]->(band:SexAgeGroup)-[:BROADER]->(sex:SexAgeGroup)
WHERE o.quantity IS NOT NULL AND band.minAge IS NOT NULL
WITH cls, o.quantity * prod.nhiPrice AS yen, band.minAge AS age, sex.id AS sex
WITH cls.prefLabel AS class, sum(yen) AS yen,
     sum(CASE WHEN age >= 75 THEN yen ELSE 0 END) AS old, sum(CASE WHEN sex = 'F' THEN yen ELSE 0 END) AS female
RETURN class, round(yen / 1000000) AS yenMillion, round(1000 * old / yen) / 10 AS age75plusPct,
       round(1000 * female / yen) / 10 AS femalePct
ORDER BY age75plusPct DESC
