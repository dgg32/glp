// SGLT2 vs GLP-1 claims by prescriber primary specialty (Connecticut, Medicare Part D 2024).
// Twin of queries/sglt2-vs-glp1-by-specialty.rq. The class roll-up dm:inTherapeuticClass/skos:broader*
// becomes -[:IN_THERAPEUTIC_CLASS]->()-[:BROADER*0..]->, so tirzepatide (dual GIP/GLP-1) counts as GLP-1.
MATCH (cls:TherapeuticClass) WHERE cls.id IN ['SGLT2Inhibitor', 'GLP1ReceptorAgonist']
MATCH (sp:Specialty)<-[:HAS_PRIMARY_SPECIALTY]-(doc:HealthcareProfessional)<-[:PRESCRIBED_BY]-(rx:Prescription)
      -[:FOR_PRODUCT]->(:MedicinalProduct)-[:HAS_ACTIVE_SUBSTANCE]->(:Substance)
      -[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)-[:BROADER*0..]->(cls)
WITH sp.prefLabel AS specialty, count(DISTINCT doc) AS prescribers,
     sum(CASE cls.id WHEN 'SGLT2Inhibitor' THEN rx.totalClaims ELSE 0 END) AS sglt2Claims,
     sum(CASE cls.id WHEN 'GLP1ReceptorAgonist' THEN rx.totalClaims ELSE 0 END) AS glp1Claims
RETURN specialty, prescribers, sglt2Claims, glp1Claims,
       round(1000.0 * sglt2Claims / (sglt2Claims + glp1Claims)) / 10 AS sglt2SharePct
ORDER BY sglt2Claims + glp1Claims DESC
