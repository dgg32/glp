"""The English message of a SHACL shape or result. Since shapes 0.5.0 every rule has its message in English and
Japanese, so a result carries two sh:resultMessage values and rdflib's Graph.value() would pick one at random.
Scripts that count or group results by message use this instead.

pyshacl drops the language tags of the messages of SPARQL-based constraints (0.40.1), so without an @en value the
message without Japanese characters is taken."""
from rdflib.namespace import SH


def _japanese(text):
    return any("\u3000" <= ch <= "\u9fff" or "\uff00" <= ch <= "\uffef" for ch in str(text))


def english(g, node, pred=SH.resultMessage):
    values = list(g.objects(node, pred))
    return next((v for v in values if getattr(v, "language", None) == "en"),
                next((v for v in values if not _japanese(v)), values[0] if values else None))
