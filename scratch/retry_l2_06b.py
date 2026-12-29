"""U1.1 接地的四种接法受控对比：找出在这个位置上真正能通的一种。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"


def pin_state(tag):
    nets = executor._pin_nets(SID)
    print(f"{tag}  U1.1={nets.get('U1.1')!r}  U1.2={nets.get('U1.2')!r}  U1.3={nets.get('U1.3')!r}")


def attempt(tag, name, args):
    r = executor.execute_action(name, args, SID)
    ok = r.get("ok")
    print(f"{tag:36s} ok={ok} {'' if ok else json.dumps(r.get('error') or '', ensure_ascii=False)[:110]}")
    if ok:
        pin_state("   ->")
    return ok


def main() -> int:
    pin_state("起始")
    attempt("A label lead100 off0  (260,470)", "label_pin",
            {"designator": "U1", "pin": "1", "net_name": "GND", "lead": 100, "offset": 0})
    pin_state("A 之后")
    attempt("B attach_port off40  (320,510)", "attach_port",
            {"designator": "U1", "pin": "1", "net_name": "GND", "style": "gnd"})
    pin_state("B 之后")
    attempt("C label lead60 off60  (300,520)", "label_pin",
            {"designator": "U1", "pin": "1", "net_name": "GND", "lead": 60, "offset": 60})
    pin_state("C 之后")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
