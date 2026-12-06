from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
RULE_ID_RE = re.compile(r"ESES-[A-Z]+-\d{3}")
FULL_RULE_ID_RE = re.compile(r"^ESES-[A-Z]+-\d{3}$")
REQUIRED_MARKERS = ("**触发条件：**", "**MUST：**", "**MUST NOT：**", "**验收：**")
FIELD_MARKER_RE = re.compile(r"(?m)^(\*\*(?:触发条件|MUST|MUST NOT|验收)：\*\*)")


def fail(msg):
    raise SystemExit("FAIL: " + msg)


def validate(root=ROOT):
    root = Path(root)
    idx = json.loads((root / "index.json").read_text(encoding="utf-8"))
    version = idx.get("version")
    if not isinstance(version, str) or not version.strip():
        fail("missing version in index.json")

    tiers = idx.get("change_tiers", {})
    if set(tiers.keys()) != {"L1", "L2", "L3"}:
        fail("index.json must define change_tiers L1, L2, L3")

    rules = idx.get("rules", [])
    if not rules:
        fail("index.json rules must not be empty")

    ids = [r["id"] for r in rules]
    if len(ids) != len(set(ids)):
        fail("duplicate rule IDs in index.json")
    for rid in ids:
        if not FULL_RULE_ID_RE.match(rid):
            fail("invalid rule ID format: " + rid)

    index_rules = {}
    core_ids = set()
    module_ids = set()
    for r in rules:
        rid = r["id"]
        scope = r.get("scope")
        rel_path = r.get("path", "")
        target = root / rel_path
        if not target.is_file():
            fail(f"missing rule file for {rid}: {rel_path}")
        if scope == "core":
            if not rel_path.startswith("standards/"):
                fail(f"core rule {rid} must live under standards/")
            core_ids.add(rid)
        elif scope == "module":
            if not rel_path.startswith("modules/"):
                fail(f"module rule {rid} must live under modules/")
            module_ids.add(rid)
        else:
            fail(f"invalid scope for {rid}: {scope}")
        index_rules[rid] = rel_path

    # Bidirectional check: extract every rule heading from standards/ and modules/
    doc_rules = {}
    for folder in ("standards", "modules"):
        files = sorted((root / folder).glob("*.md"))
        if not files:
            fail(f"directory {folder}/ must contain at least one markdown file")
        for p in files:
            rel = p.relative_to(root).as_posix()
            text = p.read_text(encoding="utf-8")
            if "相关的业务行为、组件或风险" in text:
                fail(f"tautological trigger placeholder found in {rel}")
            sections = re.split(r"(?m)^## (ESES-[A-Z]+-\d{3})\b", text)
            if len(sections) < 3:
                fail(f"rule file contains no '## ESES-...' rule headings: {rel}")
            for i in range(1, len(sections), 2):
                sec_id = sections[i]
                raw_body = sections[i + 1]
                sec_body = re.split(r"(?m)^##\s+", raw_body, maxsplit=1)[0]
                if sec_id in doc_rules:
                    fail(
                        f"duplicate rule heading {sec_id} in {rel} "
                        f"(already defined in {doc_rules[sec_id]})"
                    )
                doc_rules[sec_id] = rel

                lines = sec_body.splitlines()
                heading_title = lines[0].strip() if lines else ""
                if not heading_title:
                    fail(f"rule {sec_id} in {rel} is missing a title")
                body_after_title = "\n".join(lines[1:])

                matches = list(FIELD_MARKER_RE.finditer(body_after_title))
                found_markers = [m.group(1) for m in matches]
                for marker in REQUIRED_MARKERS:
                    count = found_markers.count(marker)
                    if count == 0:
                        fail(f"rule {sec_id} in {rel} missing {marker}")
                    if count > 1:
                        fail(f"rule {sec_id} in {rel} has duplicate {marker}")
                for idx_m, m in enumerate(matches):
                    marker = m.group(1)
                    next_start = (
                        matches[idx_m + 1].start()
                        if idx_m + 1 < len(matches)
                        else len(body_after_title)
                    )
                    value = body_after_title[m.end() : next_start].strip()
                    meaningful = re.sub(r"[\s\-—–_.*`]+", "", value)
                    if not meaningful:
                        fail(f"rule {sec_id} in {rel} has empty content for {marker}")

    missing_in_index = sorted(set(doc_rules) - set(index_rules))
    if missing_in_index:
        fail(
            "rules present in docs but missing from index.json: "
            + ", ".join(missing_in_index)
        )
    missing_in_docs = sorted(set(index_rules) - set(doc_rules))
    if missing_in_docs:
        fail(
            "rules present in index.json but missing heading in docs: "
            + ", ".join(missing_in_docs)
        )
    for rid, doc_path in sorted(doc_rules.items()):
        if index_rules[rid] != doc_path:
            fail(
                f"rule {rid} path mismatch: index.json={index_rules[rid]}, doc={doc_path}"
            )

    # Strict check: CONSTITUTION.md must contain exact set of core rule IDs
    constitution = (root / "CONSTITUTION.md").read_text(encoding="utf-8")
    constitution_ids = set(RULE_ID_RE.findall(constitution))
    if constitution_ids != core_ids:
        missing_core = sorted(core_ids - constitution_ids)
        extra_const = sorted(constitution_ids - core_ids)
        fail(
            f"CONSTITUTION.md rule IDs must match core rules exactly "
            f"(missing={missing_core}, extra={extra_const})"
        )

    id_set = set(ids)
    routing = idx.get("routing", [])
    if not routing:
        fail("index.json routing must not be empty")
    for route in routing:
        route_rules = route.get("rules", [])
        if not route_rules or not set(route_rules) <= id_set:
            fail(f"invalid routing entry: {route.get('task')}")
        if "L3" in route.get("task", "") and any(
            r.startswith("ESES-OPT-") for r in route_rules
        ):
            fail("generic L3 routing must not couple with ESES-OPT-* rules")

    for folder in ("standards", "modules", "profiles", "guides", "integration"):
        folder_path = root / folder
        if not folder_path.is_dir():
            fail(f"missing directory: {folder}/")
        for p in folder_path.glob("*.md"):
            text = p.read_text(encoding="utf-8")
            refs = set(RULE_ID_RE.findall(text))
            unknown = refs - id_set
            if unknown:
                fail(
                    f"unknown rule reference {sorted(unknown)} in {p.relative_to(root)}"
                )
            if folder == "guides" and text.startswith("---\n"):
                fail(f"guide must not contain YAML frontmatter: {p.relative_to(root)}")

    agents_snippet = (root / "integration" / "AGENTS.md").read_text(encoding="utf-8")
    if "PASS/FAIL/N/A/UNVERIFIED" not in agents_snippet:
        fail("integration/AGENTS.md must specify PASS/FAIL/N/A/UNVERIFIED")
    if "<!-- ESES:BEGIN -->" in agents_snippet or "<!-- ESES:END -->" in agents_snippet:
        fail("integration/AGENTS.md must not include managed markers")

    for req in ("integration/pr-template.md", "integration/acceptance-template.md"):
        if not (root / req).is_file():
            fail(f"missing required integration file: {req}")

    if (root / "skills").exists():
        fail("legacy skills directory must not be distributed")

    return (
        f"PASS: {len(core_ids)} core + {len(module_ids)} module rules (bidirectional & non-empty fields), "
        f"{len(list((root / 'standards').glob('*.md')))} standards, "
        f"{len(list((root / 'modules').glob('*.md')))} modules, "
        f"{len(list((root / 'profiles').glob('*.md')))} profiles, "
        f"{len(list((root / 'guides').glob('*.md')))} guides; structure & triggers valid."
    )


def main():
    print(validate(ROOT))


if __name__ == "__main__":
    main()
