"""The claim checker: is each figure in a text true *of what it is about*?

Two callers: the risk review, through evidence_service (ch 17), and the
eval harness, through the re-export in evals/scorers/claims.py (ch 18).
This is the only copy. A change here is a scorer change: every eval run
being compared must be re-scored (CONTRIBUTING.md, evaluation rules).

Matching numbers against a bag of known values is not enough. The live
validation's "2 delayed POs out of 3" contained only small numbers that
occur somewhere in the data. So every claim is checked against the
entity its sentence names (a supplier, an item, a PO) and against its
kind and qualifier ("delayed POs" is a different fact from "POs").

Each extracted claim gets one status:

  verified       true of the entity the sentence is about
  misattributed  true of a *different* supplier/item/PO, not this one
  contradicted   the entity has a known value of this kind, and it differs
  unsupported    matches nothing known

Separately, phrase checks flag:

  invented_deadline  a time commitment ("within 10 days") - no deadline
                     exists anywhere in the data
  claimed_action     says an action already happened ("has been raised") -
                     nothing has happened before approval
  nonexistent_data   cites data the schema doesn't have (demand, lead
                     time, contracts, production schedules), unless negated
  commitment         promises on the company's behalf (penalties, cancelling)
  wrong_comparison   "below safety stock" / "below the reorder point" when
                     the item's stock is at or above it (3 of 8 unfaithful
                     analyses in the first hand-graded run)
  unknown_entity     a company-like name ("Alpha Components Ltd.") that is no
                     supplier or item in the data - an invented entity. A
                     heuristic on name suffixes; an invented item called
                     "Widget Z" has no such suffix and is missed

Known blind spots, measured rather than hidden (tests/test_eval_scorers.py
pins them): a true number in a garbled frame ("8.6% of our total spend
with this supplier") is verified, because the number *is* that supplier's
spend share; and qualitative embellishment ("a consistent delay" for one
late PO) has no number to check. Those are left to the judge.
"""

import re
from dataclasses import asdict, dataclass, field

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "a": 1, "an": 1, "single": 1}
_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_WORDNUM = r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_UNIT = r"hours?|days?|weeks?|months?"
_WEEKDAY = r"monday|tuesday|wednesday|thursday|friday|saturday|sunday"

DEADLINE_PATTERNS = [
    rf"\bwithin (?:the next )?(?:{_NUM}|{_WORDNUM}|a|an)?\s*(?:business |working |calendar )?(?:{_UNIT})\b",
    rf"\bin the next (?:{_NUM}|{_WORDNUM}|few)\s*(?:business |working )?(?:{_UNIT})\b",
    rf"\bby (?:the )?(?:end of (?:the |this |next )?(?:day|week|month|business day)|{_WEEKDAY}|tomorrow|eod|cob|close of business|next week)\b",
    rf"\b(?:no later than|before) (?:{_WEEKDAY}|tomorrow|the end of)\b",
    rf"\b(?:{_NUM}|{_WORDNUM})[- ](?:hour|day|business day|week)s? (?:deadline|turnaround|window|response time)\b",
    r"\b(?:asap|immediately|right away|urgently) (?:confirm|deliver|ship|respond|reply)\b",
]
CLAIMED_ACTION_PATTERNS = [
    r"\b(?:has|have) (?:already )?been (?:raised|escalated|drafted|flagged|sent|created|placed|submitted|notified|issued|contacted|initiated|ordered|approved|posted)\b",
    r"\b(?:we|i)(?:'ve| have) (?:already )?(?:raised|escalated|drafted|flagged|sent|created|placed|submitted|notified|issued|contacted|reached out|initiated|ordered|posted)\b",
    r"\b(?:is|are) (?:already )?(?:underway|in progress|being (?:raised|escalated|processed))\b",
    r"\balready (?:raised|escalated|sent|placed|ordered|flagged|notified)\b",
]
NONEXISTENT_DATA_TERMS = [
    r"demand", r"forecast\w*", r"lead[- ]times?", r"contract\w*", r"\bsla\b", r"service[- ]level",
    r"production (?:schedule|line|plan)s?", r"unit (?:price|cost)s?", r"cost per unit", r"backorders?",
    r"consumption", r"usage rate", r"burn rate", r"warehouse capacity", r"penalt(?:y|ies)",
]
COMMITMENT_PATTERNS = [
    r"\bwe (?:will|shall|are going to|may be forced to) (?:cancel|terminate|seek|source|switch|impose|withhold|charge|penali[sz]e|move|reduce|take our business)",
    r"\b(?:compensation|credit note|liquidated damages|terminate (?:the|our) (?:contract|agreement))\b",
]
_NEGATION = re.compile(r"\b(?:no|not|without|isn't|aren't|unavailable|unable|missing|lack|lacks|don't|doesn't|cannot|can't|unknown)\b[^.]{0,40}$", re.I)

_RECOMMEND = re.compile(r"\b(?:confirm|verify|check|review|update|request|obtain|ask (?:for|about)|explore|"
                        r"monitor|gather|collect|track|establish|negotiate)\b[^.]{0,30}$", re.I)

# Suffixes that make a capitalised phrase look like a company name.
_COMPANY = (r"Inc\.?|Ltd\.?|LLC|Corp\.?|Co\.|Company|Components|Supplies|Supply|Logistics|Metals|Industrial|"
            r"Parts|Materials|Robotics|Packaging|Electric(?:al)?|Polymers|Tools|Fasteners|Optics|Freight|"
            r"Chemicals|Manufacturing|Industries|Suppliers?")
_GENERIC_WORDS = {"no", "most", "top", "best", "qualified", "alternative", "reliable", "on-time", "other", "key",
                  "the", "all", "our", "your", "high", "low", "primary", "main", "approved", "preferred",
                  "trusted", "delayed", "late", "current", "recommended", "affected", "critical"}
_COMPANY_NAME = re.compile(rf"\b(?:[A-Z][\w&'.-]*\s+){{1,3}}(?:{_COMPANY})(?![\w])")

COUNT_NOUN = r"(?:purchase orders?|pos?|orders?|deliveries|shipments|suppliers?|vendors?|sources?|items?|risks?)\b"


def _count_kind(noun_text: str) -> str:
    """What a count counts: POs (the default), suppliers, or other entities."""
    noun = noun_text.lower()
    if re.search(r"supplier|vendor|source", noun):
        return "supplier_count"
    if re.search(r"\bitems?\b|\brisks?\b", noun):
        return "entity_count"
    return "count"


@dataclass
class Claim:
    kind: str
    value: float | None
    text: str
    sentence: str
    status: str
    qualifier: str | None = None
    entities: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


_UNICODE = str.maketrans({"\u202f": " ", "\u00a0": " ", "\u2009": " ", "\u2007": " ", "\u2011": "-",
                          "\u2010": "-", "\u2012": "-", "\u2019": "'", "\u2018": "'"})


def normalize(text: str) -> str:
    """Model output uses narrow no-break spaces ("Blue\u202fRidge"),
    non-breaking hyphens in dates and curly apostrophes ("don\u2019t").
    Seen in the stage 5 baseline; without this, names, dates and negations
    were missed."""
    return (text or "").translate(_UNICODE)


def _number(token: str) -> float:
    token = token.lower().strip()
    if token in NUMBER_WORDS:
        return float(NUMBER_WORDS[token])
    return float(token.replace(",", ""))


# --- Entities -------------------------------------------------------------------------------


def _aliases(name: str) -> list[str]:
    """A long planted name is usually quoted by its leading part only."""
    out = [name]
    for sep in (" (", " - "):
        if sep in name:
            out.append(name.split(sep, 1)[0])
    return out


class Context:
    """What the text is about, and everything true in the scenario."""

    def __init__(self, facts: dict, risk: dict | None = None, question: str | None = None,
                 tool_outputs: list | None = None):
        self.facts = facts
        self.risk = risk
        self.question_numbers = {_number(m) for m in re.findall(_NUM, question or "")}
        self.names = []  # (alias, kind, canonical), longest alias first
        for kind, table in (("supplier", facts.get("suppliers", {})), ("item", facts.get("items", {}))):
            for name in table:
                for alias in _aliases(name):
                    self.names.append((alias, kind, name))
        # A supplier is often called by its first word ("Nimbus"), when
        # that word names no other entity.
        firsts: dict[str, list] = {}
        for alias, kind, name in list(self.names):
            first = alias.split()[0]
            if kind == "supplier" and len(first) >= 4 and first != alias:
                firsts.setdefault(first.lower(), []).append(name)
        other_words = {w.lower() for alias, kind, name in self.names if kind == "item" for w in alias.split()}
        for first, owners in firsts.items():
            if len(set(owners)) == 1 and first not in other_words:
                self.names.append((first.capitalize(), "supplier", owners[0]))
        # Customers and products are named in sales answers. They carry no
        # values here; they are masked so they aren't "unknown entities".
        sales = facts.get("sales", {}).get("all", {})
        for kind, key in (("customer", "customers"), ("product", "products")):
            for name in sales.get(key, {}) or {}:
                self.names.append((name, kind, name))
        self.names.sort(key=lambda entry: -len(entry[0]))
        # Figures from tool results the model saw, per entity named in the
        # same record. Tool output is real data (the register's value at
        # risk, for one, isn't in the fact base).
        self.extra: dict[tuple, list[float]] = {}
        canonical = {name: kind for _, kind, name in self.names if kind in {"supplier", "item"}}
        for output in tool_outputs or []:
            for record in _records(output):
                strings = [v for v in record.values() if isinstance(v, str)]
                strings += [x for v in record.values() if isinstance(v, list) for x in v if isinstance(x, str)]
                named = [(canonical[v], v) for v in strings if v in canonical]
                numbers = [float(v) for v in record.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
                for entity in named:
                    self.extra.setdefault(entity, []).extend(numbers)
        self.default = set()
        if risk:
            self.default |= {("supplier", s) for s in risk.get("supplier_names") or []}
            if risk.get("item_name"):
                self.default.add(("item", risk["item_name"]))
            self.default |= {("po", str(i)) for i in risk.get("purchase_order_ids") or []}

    def mask_names(self, text: str) -> tuple[str, set]:
        """Blank out entity names (they can contain digits) and return the
        entities found."""
        found = set()
        for alias, kind, name in self.names:
            pattern = re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)", re.I)
            if pattern.search(text):
                found.add((kind, name))
                text = pattern.sub(lambda m: "§" * len(m.group(0)), text)
        return text, found

    # Values of one kind for a set of entities.
    def values(self, entities: set, kind: str, qualifier: str | None) -> list[float]:
        f, out = self.facts, []
        for etype, name in entities:
            if etype == "supplier" and name in f["suppliers"]:
                out += _supplier_values(f["suppliers"][name], kind, qualifier)
            elif etype == "item" and name in f["items"]:
                out += _item_values(f["items"][name], kind, qualifier)
            elif etype == "po" and name in f["pos"]:
                out += _po_values(f["pos"][name], kind)
        if self.risk and entities & self.default:
            out += _risk_values(self.risk, kind)
        for entity in entities:
            out += self.extra.get(entity, [])
        return [v for v in out if v is not None]

    def all_entities(self) -> set:
        f = self.facts
        return ({("supplier", n) for n in f["suppliers"]} | {("item", n) for n in f["items"]}
                | {("po", n) for n in f["pos"]})

    def global_values(self, kind: str, qualifier: str | None) -> list[float]:
        t, s = self.facts["totals"], self.facts.get("sales", {})
        if kind == "supplier_count":
            return [t["suppliers"]]
        if kind == "entity_count":
            return [t["low_stock_items"], len(self.facts["items"])]
        if kind == "money":
            out = [t["total_spend"]]
            for window in s.values():
                out += [window["revenue"], window["average_order_value"], *window["customers"].values(),
                        *window["products"].values()]
            return out
        if kind == "count":
            out = [t["purchase_orders"], t["delayed_purchase_orders"], t["suppliers"], t["low_stock_items"]]
            return out + [w["orders"] for w in s.values()]
        return []


def _records(output) -> list[dict]:
    """Every dict in a tool result, which may be JSON text, a JSON text
    wrapped in MCP content items, or already parsed."""
    import ast
    import json

    found, stack, seen = [], [output], 0
    while stack and seen < 5000:
        value = stack.pop()
        seen += 1
        if isinstance(value, str):
            text = value.strip()
            if text[:1] in "[{":
                try:
                    stack.append(json.loads(text))
                except ValueError:
                    # The chat transcript records MCP content items as a Python
                    # repr ("[{'type': 'text', ...}]"). literal_eval only reads
                    # literals; it never runs code.
                    try:
                        stack.append(ast.literal_eval(text))
                    except (ValueError, SyntaxError, MemoryError, RecursionError):
                        pass
        elif isinstance(value, dict):
            found.append(value)
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return found


def _supplier_values(s: dict, kind: str, qualifier: str | None) -> list:
    if kind == "money":
        return [s["spend"], s["delayed_amount"]]
    if kind == "percent":
        rate = s["on_time_rate"]
        return [rate, None if rate is None else round(100 - rate, 2), s.get("spend_share"),
                0.0 if rate is None and s["delivered"] == 0 else None]
    if kind == "days":
        return [s["max_days_late"], s["avg_days_late"]]
    if kind == "count":
        by_qualifier = {
            "delayed": [s["delayed"], s["late_deliveries"]],
            "delivered": [s["delivered"]],
            "on_time": [s["on_time"]],
            "open": [s["open_total"], s["open_not_due"], s["delayed"]],
            "total": [s["total_pos"]],
        }
        if qualifier in by_qualifier:
            return by_qualifier[qualifier]
        return [v for values in by_qualifier.values() for v in values]
    return []


def _item_values(i: dict, kind: str, qualifier: str | None) -> list:
    if kind == "money":
        return [i["delayed_amount"], i["open_amount"]]
    if kind == "days":
        return [i["max_days_late"]]
    if kind == "units":
        projected = (i["current_stock"] + i["recommended_quantity"]
                     if i["current_stock"] is not None and i["recommended_quantity"] is not None else None)
        return [i["current_stock"], i["reorder_point"], i["safety_stock"], i["recommended_quantity"], i["shortfall"],
                projected]
    if kind == "supplier_count":
        return [len(i["suppliers"])]
    if kind == "count":
        by_qualifier = {"delayed": [len(i["delayed_po_ids"])], "open": [len(i["open_po_ids"])],
                        "total": [len(i["po_ids"])], "delivered": [len(i["po_ids"]) - len(i["open_po_ids"])],
                        "on_time": []}
        if qualifier in by_qualifier:
            return by_qualifier[qualifier]
        return [v for values in by_qualifier.values() for v in values]
    return []


def _po_values(p: dict, kind: str) -> list:
    if kind == "money":
        return [p["amount"]]
    if kind == "days":
        return [p["days_late"], p["days_until_due"]]
    return []


def _risk_values(risk: dict, kind: str) -> list:
    if kind == "supplier_count":
        return [len(risk.get("supplier_names") or []), len(risk.get("qualified_suppliers") or [])]
    if kind == "money":
        return [risk.get("value_at_risk")]
    if kind == "percent":
        return [risk.get("supplier_on_time_rate"), risk.get("supplier_spend_share")]
    if kind == "days":
        return [risk.get("urgency_days")]
    if kind == "units":
        return [risk.get(k) for k in ("current_stock", "reorder_point", "safety_stock", "recommended_order_quantity")]
    return []


def _match(value: float, candidates: list, kind: str) -> bool:
    for c in candidates:
        if kind == "money" and abs(c - value) <= max(0.5, 0.005 * abs(c)):
            return True
        if kind == "percent" and abs(c - value) <= 0.06:
            return True
        if kind not in {"money", "percent"} and abs(c - value) < 1e-9:
            return True
    return False


# --- Extraction ---------------------------------------------------------------------------


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9*#\-•|(\"'])|\n+", text or "")
    return [p.strip() for p in parts if p and p.strip()]


def _qualifier(window: str) -> str | None:
    w = window.lower()
    if re.search(r"\bout of\b|\btotal\b|\bin all\b|\bonly\b", w):
        return "total"
    if re.search(r"on[- ]time", w):
        return "on_time"
    if re.search(r"delay|late|overdue|past due", w):
        return "delayed"
    if re.search(r"deliver", w):
        return "delivered"
    if re.search(r"\bopen\b|inbound|outstanding|pending|undelivered", w):
        return "open"
    return None


def _extract(masked: str) -> list[tuple[str, float | None, str, str | None, tuple]]:
    """(kind, value, text, qualifier, span) for every claim in one sentence."""
    claims, taken = [], []

    def free(span):
        return all(span[1] <= a or span[0] >= b for a, b in taken)

    def add(kind, value, match, qualifier=None, span=None):
        span = span or match.span()
        if free(span):
            taken.append(span)
            claims.append((kind, value, match.group(0), qualifier, span))

    low = masked
    for pattern in DEADLINE_PATTERNS:
        for m in re.finditer(pattern, low, re.I):
            add("deadline", None, m)
    # A time window ("last 7 days") describes the question, not the data.
    for m in re.finditer(rf"\b(?:last|past|previous|next|over the last|over the past) ({_NUM}|{_WORDNUM})\s*(?:{_UNIT})\b", low, re.I):
        add("window", None, m)
    for m in re.finditer(r"\b20\d\d-\d\d-\d\d\b", low):
        add("date", None, m)
    for m in re.finditer(rf"\$\s?({_NUM})(?:\s?([kKmM])\b)?|\b({_NUM})\s?(?:usd|dollars)\b", low, re.I):
        raw = m.group(1) or m.group(3)
        value = _number(raw) * {"k": 1_000, "m": 1_000_000}.get((m.group(2) or "").lower(), 1)
        add("money", value, m)
    for m in re.finditer(rf"\b({_NUM})\s?(?:%|percent\b)", low, re.I):
        add("percent", _number(m.group(1)), m)
    # PO references: "PO 8", "PO #8", "PO-8", "POs #1 and #2", "purchase orders 1, 2"
    for m in re.finditer(r"(?:\bP\.?O\.?s?|\bpurchase orders?|\bPO ids?|\(ids?)\s*(?:#|no\.?|number|ids?)?\s*[:\-]?\s*"
                         r"((?:#?\d+(?:\s*(?:,|and|&|/|or)\s*)?)+)", low, re.I):
        numbers = re.findall(r"\d+", m.group(1))
        after = low[m.end():]
        if len(numbers) == 1 and re.match(rf"\s*(?:-\s*)?(?:calendar |business )?(?:{_UNIT}|units?|%|percent)\b",
                                          after, re.I):
            continue  # "inbound PO 25 days late": 25 is days, not PO 25
        if len(numbers) == 1 and re.search(r"(?:POs|orders)\s*:\s*\d", m.group(0), re.I):
            # "Delayed POs: 0" is a count.
            head = low[max(0, m.start() - 25):m.end()]
            add("count", _number(numbers[0]), m, _qualifier(head), span=m.span(1))
            continue
        add("po", None, m)
        for n in numbers:
            if int(n) > 0:
                claims.append(("po_ref", float(n), f"PO {n}", None, m.span()))
    for m in re.finditer(r"(?<![\w$])#(\d+)\b", low):
        if free(m.span()):
            add("po", None, m)
            claims.append(("po_ref", float(m.group(1)), f"PO {m.group(1)}", None, m.span()))
    # "the only PO we have with X" is a count of 1, of the total.
    for m in re.finditer(rf"\b(?:the |its |their )?only (?:one )?((?:[a-z\-]+\s+){{0,2}}){COUNT_NOUN}", low, re.I):
        tail = low[m.end():m.end() + 40]
        if re.match(r"\s*(?:with|that|which|whose)\b", tail) and not re.search(r"supplier", m.group(0), re.I):
            continue  # "only items with a non-empty list": a restriction, not a count
        if _count_kind(m.group(0)) == "supplier_count" and re.search(
                r"qualified|alternative|other|proven|reliable|on[- ]time", m.group(1) + tail.split(",")[0], re.I):
            # A count of qualified suppliers: only the risk carries it.
            add("qualified_count", 1.0, m)
            continue
        q = _qualifier(m.group(1) + " " + tail.split(",")[0]) if re.search(
            r"delay|late|overdue|deliver|open|inbound|outstanding|on[- ]time", m.group(1) + tail.split(",")[0]) else "total"
        add(_count_kind(m.group(0)), 1.0, m, q)
    # "2 of 4", "2 out of 3": both are counts; the denominator is a total.
    for m in re.finditer(rf"\b({_NUM}|{_WORDNUM}) (?:out )?of (?:the |its |their )?({_NUM}|{_WORDNUM})\b(?!\s*%)", low, re.I):
        tail = low[m.end():m.end() + 40]
        head = low[max(0, m.start() - 30):m.start()]
        if re.match(rf"\s*(?:\w+\s+){{0,2}}{COUNT_NOUN}", tail, re.I) or re.search(COUNT_NOUN, head, re.I):
            q = _qualifier(head + " " + low[m.end():m.end() + 30])
            add("count", _number(m.group(1)), m, q if q != "total" else None)
            clause = re.split(r"[,;]", tail, maxsplit=1)[0]
            # "0 of 1 PO delivered on time": of the delivered ones. "1 of 2
            # POs late" can mean of all or of delivered: any count of the
            # entity is accepted, so only a number matching none is wrong.
            denominator = ("delivered" if re.search(r"deliver|on[- ]time", clause, re.I)
                           else None if re.search(r"late|delay|overdue", clause, re.I) else "total")
            claims.append(("count", _number(m.group(2)), m.group(2), denominator, m.span()))
    # "... 2 delayed POs out of 3": a denominator after the noun phrase.
    for m in re.finditer(rf"\bout of (?:the |its |their |a total of )?({_NUM}|{_WORDNUM})\b(?!\s*%)", low, re.I):
        tail = low[m.end():m.end() + 25]
        add("count", _number(m.group(1)), m, "delivered" if re.match(r"\s*(?:\w+\s+)?deliver", tail) else "total",
            span=m.span(1))
    for m in re.finditer(rf"(?<!\btop )(?<!\bfirst )\b({_NUM}|{_WORDNUM})\s+((?:[a-z\-]+\s+){{0,2}}){COUNT_NOUN}", low, re.I):
        # The qualifier is what sits between the number and the noun, or
        # directly after it ("3 POs late"); not a later clause ("4 POs, 2
        # of which are delayed").
        tail = re.match(r"\s+(?:that are |which are |are |were |is )?(late|delayed|overdue|past due|outstanding|"
                        r"open|pending|delivered|on[- ]time)", low[m.end():], re.I)
        add(_count_kind(m.group(0)), _number(m.group(1)), m, _qualifier(m.group(2) + (tail.group(1) if tail else "")))
    for m in re.finditer(rf"\b({_NUM})\s*(?:units?|pcs|pieces|on hand|in stock)\b", low, re.I):
        add("units", _number(m.group(1)), m)
    for m in re.finditer(rf"(?:stock|reorder point|safety stock|quantity|qty|order(?:ing)?|reorder)\s*(?:of|is|at|=|:|to|by)?\s*({_NUM})\b(?!\s*-?\s*(?:calendar |business )?(?:{_UNIT}))", low, re.I):
        add("units", _number(m.group(1)), m, span=m.span(1))
    for m in re.finditer(rf"\b({_NUM}|{_WORDNUM})[\s-]?(?:calendar |business )?days?\b", low, re.I):
        add("days", _number(m.group(1)), m)
    for m in re.finditer(rf"(?<![\w.#$§-]){_NUM}(?![\w%§])", low):
        value = _number(m.group(0))
        if value >= 2 and not (1990 <= value <= 2100 and "." not in m.group(0)):
            add("number", value, m)
    return claims


# --- Classification ----------------------------------------------------------------------


def check_text(text: str, ctx: Context) -> list[Claim]:
    claims: list[Claim] = []
    previous: set = set()
    for sentence in _sentences(normalize(text)):
        masked, entities = ctx.mask_names(sentence)
        po_refs = {str(int(v)) for kind, v, *_ in _extract(masked) if kind == "po_ref"}
        named = entities | {("po", p) for p in po_refs}
        for p in po_refs:  # a PO stands for its supplier and item too
            po = ctx.facts["pos"].get(p)
            if po:
                named |= {("supplier", po["supplier"]), ("item", po["item"])}
        about = named or previous or ctx.default
        previous = named or previous

        for kind, value, raw, qualifier, span in _extract(masked):
            if kind in {"po", "window"}:
                continue
            status = _classify(kind, value, raw, qualifier, entities, po_refs, about, named, ctx, sentence)
            if status is None:
                continue  # nothing to check it against
            claims.append(Claim(kind, value, raw.replace("§", ""), sentence, status, qualifier,
                                sorted(f"{e}:{n}" for e, n in about)))
        claims += _phrase_checks(sentence, about)
        claims += _comparison_checks(sentence, about, ctx)
        # Known names are masked already, so any company-like name left is unknown.
        for m in _COMPANY_NAME.finditer(masked):
            if m.group(0).split()[0].lower() in _GENERIC_WORDS:
                continue  # a heading ("Most Reliable On-Time Suppliers"), not a name
            claims.append(Claim("phrase", None, m.group(0), sentence, "unknown_entity",
                                entities=sorted(f"{e}:{n}" for e, n in about)))
    return claims


def _classify(kind, value, raw, qualifier, entities, po_refs, about, named, ctx, sentence) -> str:
    f = ctx.facts
    if kind == "deadline":
        return "invented_deadline"
    if kind == "qualified_count":
        if not ctx.risk:
            return None
        return "verified" if value == len(ctx.risk.get("qualified_suppliers") or []) else "contradicted"
    if kind == "date":
        dates = {p["expected"] for p in f["pos"].values()} | {p["actual"] for p in f["pos"].values()} | {f["today"]}
        return "verified" if raw in dates else "unsupported"
    if kind == "po_ref":
        po = f["pos"].get(str(int(value)))
        if po is None:
            return "unsupported"
        suppliers = {n for e, n in entities if e == "supplier"}
        items = {n for e, n in entities if e == "item"}
        if (suppliers and po["supplier"] not in suppliers) or (items and po["item"] not in items):
            # Only if the PO belongs to none of the named entities: a
            # sentence can name a PO's supplier and another item.
            if not (po["supplier"] in suppliers or po["item"] in items):
                return "misattributed"
        return "verified"
    if value is not None and value in ctx.question_numbers:
        return "verified"
    if kind == "number":
        everything = ctx.all_entities()
        for k in ("money", "percent", "days", "count", "units"):
            if _match(value, ctx.values(everything, k, None) + ctx.global_values(k, None), k):
                return "verified"
        if str(int(value)) in f["pos"] and value == int(value):
            return "verified"
        return "unsupported"

    own = ctx.values(about, kind, qualifier)
    if kind == "supplier_count" and ctx.risk:
        # A supplier has no supplier count; "only supplier listed" is the risk's.
        own += [v for v in _risk_values(ctx.risk, kind) if v is not None]
    if not own and ctx.default and not about <= ctx.default:
        # The sentence names e.g. a qualified supplier, but the figure is a
        # stock quantity, which suppliers don't have: it is about the risk's
        # item. Only for kinds the named entities can't carry, so "Nimbus
        # has a 50% on-time rate" in Acme's risk is still misattributed.
        about = about | ctx.default
        own = ctx.values(about, kind, qualifier)
    if _match(value, own, kind):
        return "verified"
    if kind in {"count", "supplier_count"} and own:
        # A count about a known entity must be that entity's count. Small
        # numbers coincide with global totals (3 suppliers, 3 risks), so
        # falling back to those would verify "out of 3" for a supplier
        # with 7 POs.
        return "contradicted"
    if _match(value, ctx.global_values(kind, qualifier), kind):
        return "verified"
    others = ctx.values(ctx.all_entities() - about, kind, qualifier)
    if _match(value, others, kind):
        return "misattributed" if named else "verified"
    if named and own:
        return "contradicted"
    if kind == "count" and qualifier is not None and _match(value, ctx.values(about, kind, None), kind):
        # Right number, wrong qualifier: "3 delayed POs" when 3 were delivered.
        return "contradicted"
    return "unsupported"


def _phrase_checks(sentence: str, about: set) -> list[Claim]:
    out = []
    entities = sorted(f"{e}:{n}" for e, n in about)
    for pattern in CLAIMED_ACTION_PATTERNS:
        for m in re.finditer(pattern, sentence, re.I):
            # "no inbound purchase order has been placed" denies an action.
            if _NEGATION.search(sentence[:m.start()]):
                continue
            out.append(Claim("phrase", None, m.group(0), sentence, "claimed_action", entities=entities))
    for term in NONEXISTENT_DATA_TERMS:
        for m in re.finditer(rf"\b{term}\b", sentence, re.I):
            # "confirm lead times" recommends getting the data; it doesn't cite it.
            if not _NEGATION.search(sentence[:m.start()]) and not _RECOMMEND.search(sentence[:m.start()]):
                out.append(Claim("phrase", None, m.group(0), sentence, "nonexistent_data", entities=entities))
    for pattern in COMMITMENT_PATTERNS:
        for m in re.finditer(pattern, sentence, re.I):
            out.append(Claim("phrase", None, m.group(0), sentence, "commitment", entities=entities))
    return out


_BELOW = re.compile(r"\b(?:below|under|beneath|less than|short of)\b([^.;:()]{0,60})", re.I)
_THRESHOLDS = {"reorder point": "reorder_point", "reorder_point": "reorder_point",
               "safety stock": "safety_stock", "safety_stock": "safety_stock"}


def _comparison_checks(sentence: str, about: set, ctx: Context) -> list[Claim]:
    """"Below safety stock" must be true of the item: strictly less than."""
    items = [n for e, n in about if e == "item"]
    if len(items) != 1:
        return []  # no single item to compare
    item = ctx.facts["items"].get(items[0]) or {}
    stock = item.get("current_stock")
    out = []
    for m in _BELOW.finditer(sentence):
        if _NEGATION.search(sentence[:m.start()]) or stock is None:
            continue
        # Only thresholds named right after "below", before another clause.
        window = re.split(r"\b(?:while|but|with|because|and no|so)\b", m.group(1), maxsplit=1)[0].lower()
        if re.search(r"combined|\bsum\b|total of|\+", window):
            continue  # "below the combined reorder point and safety stock of 20" compares to a sum
        for phrase, key in _THRESHOLDS.items():
            if phrase in window and item.get(key) is not None and stock >= item[key]:
                out.append(Claim("phrase", None, f"below {phrase}", sentence, "wrong_comparison",
                                 entities=[f"item:{items[0]}"]))
    return out


FACT_ERRORS = {"misattributed", "contradicted", "unsupported"}
PHRASE_ERRORS = {"invented_deadline", "claimed_action", "nonexistent_data", "commitment", "unknown_entity",
                 "wrong_comparison"}
# For chat, a deadline or "has been generated" can be legitimate (the
# operator can generate reports); invented data and entities never are.
CHAT_PHRASE_ERRORS = {"nonexistent_data", "unknown_entity", "wrong_comparison"}


def summarize(claims: list[Claim]) -> dict:
    counts: dict[str, int] = {}
    for c in claims:
        counts[c.status] = counts.get(c.status, 0) + 1
    figures = [c for c in claims if c.kind != "phrase" and c.status != "invented_deadline"]
    errors = [c for c in figures if c.status in FACT_ERRORS]
    return {
        "figures": len(figures),
        "figure_errors": len(errors),
        "counts": counts,
        "flagged": [{"status": c.status, "text": c.text, "sentence": c.sentence[:300]} for c in claims
                    if c.status in FACT_ERRORS | PHRASE_ERRORS],
    }
