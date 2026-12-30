#!/usr/bin/env python3
"""将 net/*.list (Surge 规则集) 自动编译为同名的 sing-box (.srs) 与 Clash (.yaml) 规则集。

原有的 .list 文件保持原样不动，继续供 Surge 直接引用。
"""

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

CLASH_TYPES = {
    "DOMAIN",
    "DOMAIN-SUFFIX",
    "DOMAIN-KEYWORD",
    "IP-CIDR",
    "IP-CIDR6",
    "IP-ASN",
}


def parse_surge_list(list_path: pathlib.Path):
    clash_lines = []
    sb_rule = {
        "domain": [],
        "domain_suffix": [],
        "domain_keyword": [],
        "ip_cidr": [],
    }

    for raw in list_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2 or not parts[1]:
            continue
        rtype = parts[0].upper()
        value = parts[1]

        if rtype in CLASH_TYPES:
            entry = f"{rtype},{value}"
            if len(parts) >= 3 and parts[2].lower() == "no-resolve":
                entry += ",no-resolve"
            if entry not in clash_lines:
                clash_lines.append(entry)

        if rtype == "DOMAIN":
            if value not in sb_rule["domain"]:
                sb_rule["domain"].append(value)
        elif rtype == "DOMAIN-SUFFIX":
            if value not in sb_rule["domain_suffix"]:
                sb_rule["domain_suffix"].append(value)
        elif rtype == "DOMAIN-KEYWORD":
            if value not in sb_rule["domain_keyword"]:
                sb_rule["domain_keyword"].append(value)
        elif rtype in ("IP-CIDR", "IP-CIDR6"):
            if value not in sb_rule["ip_cidr"]:
                sb_rule["ip_cidr"].append(value)

    sb_payload = {k: v for k, v in sb_rule.items() if v}
    return clash_lines, sb_payload


def write_clash_yaml(yaml_path: pathlib.Path, clash_lines: list[str]):
    content = "payload:\n" + "".join(f"  - {item}\n" for item in clash_lines)
    yaml_path.write_text(content, encoding="utf-8")


def main():
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    net_dir = repo_root / "net"
    singbox_bin = shutil.which("sing-box")
    json_only = "--json-only" in sys.argv

    if not json_only and not singbox_bin:
        print("未找到 sing-box 可执行文件", file=sys.stderr)
        sys.exit(1)

    list_files = sorted(net_dir.glob("*.list"))
    if not list_files:
        print("未找到任何 net/*.list 文件", file=sys.stderr)
        sys.exit(1)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        for lp in list_files:
            stem = lp.stem
            clash_lines, sb_payload = parse_surge_list(lp)
            if not sb_payload:
                print(f"跳过空规则文件: {lp.name}")
                continue

            # 1. 生成 Clash classical .yaml
            yaml_out = net_dir / f"{stem}.yaml"
            write_clash_yaml(yaml_out, clash_lines)

            # 2. 生成 sing-box source JSON 并编译 .srs
            src_doc = {"version": 2, "rules": [sb_payload]}
            if json_only:
                (net_dir / f".{stem}.srs.json").write_text(
                    json.dumps(src_doc, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
            else:
                src_json = tmp_root / f"{stem}.json"
                src_json.write_text(
                    json.dumps(src_doc, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                srs_out = net_dir / f"{stem}.srs"
                subprocess.run(
                    [singbox_bin, "rule-set", "compile", "--output", str(srs_out), str(src_json)],
                    check=True,
                )
                print(f"已编译: {lp.name} -> {yaml_out.name}, {srs_out.name}")


if __name__ == "__main__":
    main()
