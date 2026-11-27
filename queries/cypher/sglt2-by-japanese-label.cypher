// Ask in Japanese: which specialties prescribe SGLT2阻害薬 (SGLT2 inhibitors) most?
// Twin of queries/sglt2-by-japanese-label.rq. One property per language (prefLabel_ja, altLabels_ja) stands in
// for the language-tagged skos:prefLabel|skos:altLabel "SGLT2阻害薬"@ja.
MATCH (cls:Concept) WHERE cls.prefLabel_ja = 'SGLT2阻害薬' OR 'SGLT2阻害薬' IN cls.altLabels_ja
MATCH (sp:Specialty)<-[:HAS_PRIMARY_SPECIALTY]-(doc:HealthcareProfessional)<-[:PRESCRIBED_BY]-(rx:Prescription)
      -[:FOR_PRODUCT]->(:MedicinalProduct)-[:HAS_ACTIVE_SUBSTANCE]->(:Substance)
      -[:IN_THERAPEUTIC_CLASS]->(:TherapeuticClass)-[:BROADER*0..]->(cls)
WITH coalesce(sp.prefLabel_ja, sp.prefLabel) AS `専門分野`, rx, doc
RETURN `専門分野`, sum(rx.totalClaims) AS `処方件数`, count(DISTINCT doc) AS `処方医数`
ORDER BY `処方件数` DESC
LIMIT 10
