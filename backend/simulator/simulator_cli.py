"""Drive the virtual readers by hand, so a demo can show exactly one tag moving (or one bad message).

Examples (broker on localhost:1883, i.e. `docker compose up` is running):

    python simulator/simulator_cli.py move TAG-0007 RDR-DISPATCH
    python simulator/simulator_cli.py walk TAG-0007                  # Stores -> Assembly -> Dispatch
    python simulator/simulator_cli.py invalid bad_rssi --tag TAG-0007
    python simulator/simulator_cli.py invalid all
    python simulator/simulator_cli.py burst 200                      # 200 scans over many tags, for load

Each message goes through the real MQTT broker and ingestion pipeline, same as the automatic simulator.
"""

import argparse
import json
import os
import random
import time
from datetime import datetime, timedelta, timezone

import paho.mqtt.publish as publish

ROUTE = ["RDR-STORES", "RDR-ASSEMBLY", "RDR-DISPATCH"]
FAULTS = [
    "bad_rssi",
    "unknown_tag",
    "unknown_reader",
    "topic_mismatch",
    "future_ts",
    "old_ts",
    "no_timezone",
    "malformed_json",
]


def send(args, topic_reader, body=None, raw=None):
    payload = raw if raw is not None else json.dumps(body)
    publish.single(
        f"factory/{topic_reader}/scans",
        payload,
        qos=1,
        hostname=args.host,
        port=args.port,
        client_id="trackpoint-simulator-control",
        auth=(
            {"username": os.environ["MQTT_USERNAME"], "password": os.getenv("MQTT_PASSWORD", "")}
            if os.getenv("MQTT_USERNAME")
            else None
        ),
    )
    return payload


def scan(reader, tag, rssi=-50, ts=None):
    return {
        "reader_id": reader,
        "tag_id": tag,
        "rssi": rssi,
        "ts": (ts or datetime.now(timezone.utc)).isoformat(),
    }


def fault_message(fault, tag, reader):
    now = datetime.now(timezone.utc)
    if fault == "bad_rssi":
        return reader, scan(reader, tag, rssi=999), None
    if fault == "unknown_tag":
        return reader, scan(reader, "TAG-UNKNOWN"), None
    if fault == "unknown_reader":
        return "RDR-GHOST", scan("RDR-GHOST", tag), None
    if fault == "topic_mismatch":
        return reader, scan("RDR-OTHER", tag), None
    if fault == "future_ts":
        return reader, scan(reader, tag, ts=now + timedelta(hours=1)), None
    if fault == "old_ts":
        return reader, scan(reader, tag, ts=now - timedelta(days=2)), None
    if fault == "no_timezone":
        body = scan(reader, tag)
        body["ts"] = now.replace(tzinfo=None).isoformat()
        return reader, body, None
    return reader, None, "{not json"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    sub = parser.add_subparsers(dest="cmd", required=True)
    move = sub.add_parser("move", help="Scan one tag at one reader (moves it there)")
    move.add_argument("tag")
    move.add_argument("reader", choices=ROUTE)
    move.add_argument("--rssi", type=float, default=-50)
    walk = sub.add_parser("walk", help="Walk one tag through Stores, Assembly and Dispatch")
    walk.add_argument("tag")
    walk.add_argument("--pause", type=float, default=4, help="Seconds between steps")
    invalid = sub.add_parser("invalid", help="Send a deliberately broken message")
    invalid.add_argument("fault", choices=FAULTS + ["all"])
    invalid.add_argument("--tag", default="TAG-0001")
    invalid.add_argument("--reader", default="RDR-STORES", choices=ROUTE)
    burst = sub.add_parser("burst", help="Many scans at once to test processing under load")
    burst.add_argument("count", type=int)
    burst.add_argument("--tags", type=int, default=47, help="Spread over TAG-0001..TAG-00NN")
    args = parser.parse_args()

    if args.cmd == "move":
        print("sent", send(args, args.reader, scan(args.reader, args.tag, args.rssi)))
    elif args.cmd == "walk":
        for reader in ROUTE:
            print(f"{args.tag} -> {reader}", flush=True)
            send(args, reader, scan(reader, args.tag))
            if reader != ROUTE[-1]:
                time.sleep(args.pause)
    elif args.cmd == "invalid":
        for fault in FAULTS if args.fault == "all" else [args.fault]:
            topic_reader, body, raw = fault_message(fault, args.tag, args.reader)
            print(f"{fault:15} ->", send(args, topic_reader, body, raw))
    elif args.cmd == "burst":
        rng = random.Random()
        for _ in range(args.count):
            reader = rng.choice(ROUTE)
            send(
                args,
                reader,
                scan(reader, f"TAG-{rng.randint(1, args.tags):04d}", rng.randint(-75, -35)),
            )
        print(f"sent {args.count} scans")


if __name__ == "__main__":
    main()
