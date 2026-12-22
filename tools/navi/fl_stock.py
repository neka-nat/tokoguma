"""Single-leg stock and bulkhead quantities from the shared public catalog."""

from collections import Counter, defaultdict

from tools.catalog import require


def stock(data, shapes):
    source = {o["id"]: o for o in data["occurrences"] if o.get("leg") == "FL"}
    lines = defaultdict(list)
    needs, frame = Counter(), Counter()
    for shape in shapes:
        placement = source.pop(shape["id"])
        require(placement["scope"] == "FL" and placement["partIds"] == shape["lines"], shape["id"])
        needs.update(placement["quantities"])
        for key in placement["partIds"]:
            lines[key].append(shape["id"])
    for o in source.values():
        require(o["scope"] == "frame", o["id"])
        frame.update(o["quantities"])
    items = []
    for r in data["legStock"]:
        item = r.copy()
        factors = item["source"]
        item["qty"] = item.pop("perLeg")["FL"]
        require(item["qty"] == sum(needs[k] * n for k, n in factors.items()), item["id"])
        item["picks"] = list(dict.fromkeys(o for k in factors for o in lines[k])) or ["J02"]
        items.append(item)
    return items, dict(needs), lines, dict(frame)
