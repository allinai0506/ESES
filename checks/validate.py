from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
RULE_ID_RE = re.compile(r"ESES-[A-Z]+-\d{3}")
FULL_RULE_ID_RE = re.compile(r"^ESES-[A-Z]+-\d{3}$")


def fail(msg):
    raise SystemExit("FAIL: " + msg)


def main():
    idx = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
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

    constitution = (ROOT / "CONSTITUTION.md").read_text(encoding="utf-8")
    id_set = set(ids)
    registered_paths = set()
    core_count = 0
    module_count = 0

    for r in rules:
        rid = r["id"]
        scope = r.get("scope")
        rel_path = r.get("path", "")
        target = ROOT / rel_path
        if not target.is_file():
            fail(f"missing rule file for {rid}: {rel_path}")
        registered_paths.add(rel_path)

        text = target.read_text(encoding="utf-8")
        if f"## {rid} " not in text:
            fail(f"rule heading '## {rid} ' missing in {rel_path}")

        if scope == "core":
            core_count += 1
            if not rel_path.startswith("standards/"):
                fail(f"core rule {rid} must live under standards/")
            if rid not in constitution:
                fail(f"core rule {rid} missing from CONSTITUTION.md")
        elif scope == "module":
            module_count += 1
            if not rel_path.startswith("modules/"):
                fail(f"module rule {rid} must live under modules/")
            if rid in constitution:
                fail(f"module rule {rid} should not be duplicated in CONSTITUTION.md")
        else:
            fail(f"invalid scope for {rid}: {scope}")

    for folder in ("standards", "modules"):
        files = sorted((ROOT / folder).glob("*.md"))
        if not files:
            fail(f"directory {folder}/ must contain at least one markdown file")
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            if rel not in registered_paths:
                fail(f"unregistered rule file: {rel}")
            text = p.read_text(encoding="utf-8")
            if "相关的业务行为、组件或风险" in text:
                fail(f"tautological trigger placeholder found in {rel}")
            sections = re.split(r"(?m)^## (ESES-[A-Z]+-\d{3})\b", text)
            for i in range(1, len(sections), 2):
                sec_id = sections[i]
                sec_body = sections[i + 1]
                for marker in ("**触发条件：**", "**MUST：**", "**MUST NOT：**", "**验收：**"):
                    if marker not in sec_body:
                        fail(f"rule {sec_id} in {rel} missing {marker}")

    routing = idx.get("routing", [])
    if not routing:
        fail("index.json routing must not be empty")
    for route in routing:
        route_rules = route.get("rules", [])
        if not route_rules or not set(route_rules) <= id_set:
            fail(f"invalid routing entry: {route.get('task')}")

    for folder in ("standards", "modules", "profiles", "guides", "integration"):
        folder_path = ROOT / folder
        if not folder_path.is_dir():
            fail(f"missing directory: {folder}/")
        for p in folder_path.glob("*.md"):
            text = p.read_text(encoding="utf-8")
            refs = set(RULE_ID_RE.findall(text))
            unknown = refs - id_set
            if unknown:
                fail(f"unknown rule reference {sorted(unknown)} in {p.relative_to(ROOT)}")
            if folder == "guides" and text.startswith("---\n"):
                fail(f"guide must not contain YAML frontmatter: {p.relative_to(ROOT)}")

    agents_snippet = (ROOT / "integration" / "AGENTS.md").read_text(encoding="utf-8")
    if "PASS/FAIL/N/A/UNVERIFIED" not in agents_snippet:
        fail("integration/AGENTS.md must specify PASS/FAIL/N/A/UNVERIFIED")
    if "<!-- ESES:BEGIN -->" in agents_snippet or "<!-- ESES:END -->" in agents_snippet:
        fail("integration/AGENTS.md must not include managed markers")

    for req in ("integration/pr-template.md", "integration/acceptance-template.md"):
        if not (ROOT / req).is_file():
            fail(f"missing required integration file: {req}")

    if (ROOT / "skills").exists():
        fail("legacy skills directory must not be distributed")

    print(
        f"PASS: {core_count} core + {module_count} module rules, "
        f"{len(list((ROOT / 'standards').glob('*.md')))} standards, "
        f"{len(list((ROOT / 'modules').glob('*.md')))} modules, "
        f"{len(list((ROOT / 'profiles').glob('*.md')))} profiles, "
        f"{len(list((ROOT / 'guides').glob('*.md')))} guides; structure & triggers valid."
    )


if __name__ == "__main__":
    main()
