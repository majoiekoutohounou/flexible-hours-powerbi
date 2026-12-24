"""Small helpers that write a Power BI project (PBIP) as text files."""
import json
import uuid

S = "https://developer.microsoft.com/json-schemas/fabric/"
NAMESPACE = ""


def guid(text):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, NAMESPACE + "/" + text))


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content, indent=2, ensure_ascii=False)
    path.write_text(text.rstrip("\n") + "\n", encoding="utf-8")


def indent(text, tabs):
    return "\n".join("\t" * tabs + line if line.strip() else "" for line in text.strip("\n").splitlines())


TYPES = {"text": "string", "date": "dateTime", "int": "int64", "num": "double"}


def column(name, kind, hidden=False, extra=()):
    q = f"'{name}'" if " " in name else name
    out = [f"\tcolumn {q}", f"\t\tdataType: {TYPES[kind]}"]
    if hidden:
        out.append("\t\tisHidden")
    if kind != "text":
        out.append("\t\tformatString: " + ("dd/mm/yyyy" if kind == "date" else "#,0"))
    out += [f"\t\tlineageTag: {guid(name + kind)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {name}"]
    out += ["\t\t" + e for e in extra]
    return "\n".join(out) + "\n"


def measure(name, dax, fmt, note):
    out = [f"\t/// {note}"] if note else []
    if "\n" in dax:
        out += [f"\tmeasure '{name}' =", indent(dax, 3)]
    else:
        out.append(f"\tmeasure '{name}' = {dax}")
    if fmt:
        out.append(f"\t\tformatString: {fmt}")
    out.append(f"\t\tlineageTag: {guid('m' + name)}")
    return "\n".join(out) + "\n"


def table(name, m, columns, measures="", extra=""):
    q = f"'{name}'" if " " in name else name
    return (f"table {q}\n\tlineageTag: {guid('t' + name)}\n{extra}\n{measures}" + "\n".join(columns)
            + f"\n\tpartition {q} = m\n\t\tmode: import\n\t\tsource =\n{indent(m, 4)}\n")


def field(entity, prop, is_measure):
    kind = "Measure" if is_measure else "Column"
    return {"field": {kind: {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
            "queryRef": f"{entity}.{prop}", "nativeQueryRef": prop}


C = lambda t, n: field(t, n, False)
lit = lambda v: {"expr": {"Literal": {"Value": v}}}


def visual(name, kind, box, roles=None, title=None, text=None, order=0, size="14pt", card=26, sort=None):
    x, y, w, h = box
    v = {"visualType": kind}
    if roles:
        v["query"] = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
    if text:
        v["objects"] = {"general": [{"properties": {"paragraphs": [{"textRuns": [{"value": text, "textStyle": {"fontSize": size}}]}]}}]}
    if kind == "card":
        v["objects"] = {"labels": [{"properties": {"fontSize": lit(f"{card}D"), "labelDisplayUnits": lit("1D")}}], "categoryLabels": [{"properties": {"show": lit("false")}}]}
    if kind == "slicer":
        v["objects"] = {"data": [{"properties": {"mode": lit("'Dropdown'")}}], "header": [{"properties": {"show": lit("false")}}]}
    if kind == "clusteredColumnChart":
        v["objects"] = {"labels": [{"properties": {"show": lit("true")}}], "valueAxis": [{"properties": {"show": lit("false")}}]}
    if sort:
        v["query"]["sortDefinition"] = {"sort": [{"field": sort["field"], "direction": "Descending"}], "isDefaultSort": False}
    if title:
        v["visualContainerObjects"] = {"title": [{"properties": {"show": lit("true"), "text": lit("'" + title.replace("'", "''") + "'"),
                                                           "fontColor": {"solid": {"color": lit("'#333333'")}}, "fontSize": lit("11D")}}]}
    v["drillFilterOtherVisuals"] = True
    return name, {"$schema": S + "item/report/definition/visualContainer/2.0.0/schema.json", "name": name,
                  "position": {"x": x, "y": y, "z": order, "width": w, "height": h, "tabOrder": order}, "visual": v}
