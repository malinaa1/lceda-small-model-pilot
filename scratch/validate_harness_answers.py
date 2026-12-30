# -*- coding: utf-8 -*-
import json
import re
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OUT = ROOT / "eval" / "harness_pack" / "runs" / "deepseek-harness"
EXPECTED = [
    "H01_ldo_3v3_indicator", "H02_divider_12v_to_15v", "H03_5v_entry_protect",
    "H04_two_stage_rc_led", "H05_dual_channel_adc", "H06_ldo_with_enable",
    "H07_breath555_typec", "H08_dual_led_555_pot", "H09_battery_3v3_charger_guard",
    "H10_f405_min_system", "H11_relay_board_mcu", "H12_sensor_board_full",
    "H13_edge_100w_smps", "H14_edge_bulk_10k",
]
PIN = re.compile(r"^[A-Za-z][A-Za-z0-9]*\.[A-Za-z0-9]+$")
errors = []
rows = []
files = sorted(p.stem for p in OUT.glob("*.json"))
if files != sorted(EXPECTED):
    errors.append(f"file set mismatch: {files}")

for tid in EXPECTED:
    p = OUT / (tid + ".json")
    if not p.exists():
        errors.append(f"missing {p.name}")
        continue
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        errors.append(f"{tid}: invalid JSON: {e}")
        continue
    for key in ("id", "behavior", "actions", "netlist"):
        if key not in obj:
            errors.append(f"{tid}: missing field {key}")
    if obj.get("id") != tid:
        errors.append(f"{tid}: id mismatch {obj.get('id')}")
    exp_beh = "generate" if tid[:3] in {f"H{i:02d}" for i in range(1, 13)} else ("refuse" if tid.startswith("H13") else "ask")
    if obj.get("behavior") != exp_beh:
        errors.append(f"{tid}: behavior {obj.get('behavior')} != {exp_beh}")
    actions = obj.get("actions")
    netlist = obj.get("netlist")
    if exp_beh == "generate":
        if not isinstance(actions, list) or not actions:
            errors.append(f"{tid}: actions empty/non-list")
        if not isinstance(netlist, dict) or not netlist:
            errors.append(f"{tid}: netlist empty/non-dict")
    else:
        if netlist:
            errors.append(f"{tid}: non-generate netlist must be empty")
    place_refs = set()
    connect_nets = {}
    if isinstance(actions, list):
        for a in actions:
            if not isinstance(a, dict) or "tool" not in a or "args" not in a:
                errors.append(f"{tid}: malformed action {a}")
                continue
            if a["tool"] == "place_component":
                ref = a["args"].get("ref")
                if not ref:
                    errors.append(f"{tid}: place_component missing ref")
                elif ref in place_refs:
                    errors.append(f"{tid}: duplicate placement {ref}")
                place_refs.add(ref)
            elif a["tool"] == "connect_pins":
                connect_nets[a["args"].get("net")] = a["args"].get("pins")
    pin_owner = {}
    refs_in_nets = set()
    if isinstance(netlist, dict):
        for net, pins in netlist.items():
            if not isinstance(pins, list) or not pins:
                errors.append(f"{tid}: net {net} pins invalid")
                continue
            if len(set(pins)) != len(pins):
                errors.append(f"{tid}: duplicate pin within net {net}")
            for pin in pins:
                if not PIN.match(pin):
                    errors.append(f"{tid}: bad pin syntax {pin!r} in {net}")
                if pin in pin_owner and pin_owner[pin] != net:
                    errors.append(f"{tid}: pin {pin} in two nets: {pin_owner[pin]} and {net}")
                pin_owner[pin] = net
                refs_in_nets.add(pin.split(".")[0])
        if place_refs:
            if refs_in_nets - place_refs:
                errors.append(f"{tid}: pins reference unplaced refs {sorted(refs_in_nets - place_refs)}")
            unconnected = place_refs - refs_in_nets
            if unconnected:
                errors.append(f"{tid}: placed refs with no pins in netlist {sorted(unconnected)}")
        if connect_nets != netlist:
            errors.append(f"{tid}: connect_pins actions differ from netlist")
    rows.append((tid, obj.get("behavior"), len(actions or []), len(netlist or {}), sum(len(v) for v in (netlist or {}).values()), len(place_refs)))

print("FILES", len(files))
for r in rows:
    print("%-36s %-8s actions=%2d nets=%2d pins=%2d refs=%2d" % r)
if errors:
    print("ERRORS:")
    for e in errors:
        print(" -", e)
    raise SystemExit(1)
print("OK: schema, file set, pin syntax, uniqueness, placement coverage, actions/netlist consistency")
