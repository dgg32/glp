"""The English message of a SHACL shape or result. Since shapes 0.5.0 every rule has its message in English and
Japanese, so a result carries two sh:resultMessage values and rdflib's Graph.value() would pick one at random.
Scripts that count or group results by message use this instead.

pyshacl drops the language tags of the messages of SPARQL-based constraints (0.40.1), so without an @en value the
message without Japanese characters is taken. Stardog (12.1) puts only one of the messages into a result, for some
rules the Japanese one: then the English message with the same rule id (the text before the colon) is looked up in
the shapes file."""
import re
from functools import lru_cache
from pathlib import Path

from rdflib import Graph
from rdflib.namespace import SH

SHAPES = Path(__file__).resolve().parent.parent / "shapes" / "diabetes-market-shapes.ttl"
RULE_ID = re.compile(r"^\s*([A-Za-z]{1,6}-?\d+[a-z]?)\s*[:：]")


def _japanese(text):
    return any("　" <= ch <= "鿿" or "＀" <= ch <= "￯" for ch in str(text))


@lru_cache(maxsize=1)
def _english_by_rule():
    g = Graph().parse(SHAPES)
    out = {}
    for m in g.objects(None, SH.message):
        rule = RULE_ID.match(str(m))
        if rule and not _japanese(m):
            out[rule.group(1)] = m
    return out


def english(g, node, pred=SH.resultMessage):
    values = list(g.objects(node, pred))
    found = next((v for v in values if getattr(v, "language", None) == "en"),
                 next((v for v in values if not _japanese(v)), values[0] if values else None))
    if found is not None and _japanese(found):
        rule = RULE_ID.match(str(found))
        return _english_by_rule().get(rule.group(1), found) if rule else found
    return found
