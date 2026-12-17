"""Three virtual RFID readers. Stop one reader with --disable or --disable-after."""

import argparse
import json
import os
import random
import signal
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

READERS = ["RDR-STORES", "RDR-ASSEMBLY", "RDR-DISPATCH"]
HEARTBEAT_SECONDS = 30
TAGS = 47  # TAG-0001..TAG-0047; the three after that stay unseen so the alert path can be shown


def initial_locations():
    return {f"TAG-{i + 1:04d}": i % 3 for i in range(TAGS)}


def disabled_reader(disable, disable_after, elapsed):
    """The reader that is currently switched off, or None."""
    if disable and (disable_after is None or elapsed >= disable_after):
        return disable
    return None


def scan_round(rng, locations, disabled, publish):
    """One tick: ten random tags are scanned, some move zone, some are scanned twice (repeats)."""
    for tag in rng.sample(list(locations), 10):
        if rng.random() < 0.18:
            locations[tag] = rng.randrange(3)
        rid = READERS[locations[tag]]
        if rid == disabled:
            continue
        publish(rid, "scans", tag_id=tag, rssi=rng.randint(-75, -35))
        if rng.random() < 0.3:
            publish(rid, "scans", tag_id=tag, rssi=rng.randint(-75, -35))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    parser.add_argument("--interval", type=float, default=3)
    parser.add_argument("--disable", choices=READERS)
    parser.add_argument(
        "--disable-after",
        type=float,
        help="Seconds before disabling --disable; absent means disabled from start",
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be positive")
    rng = random.Random(args.seed)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="trackpoint-simulator")
    if os.getenv("MQTT_USERNAME"):
        client.username_pw_set(os.environ["MQTT_USERNAME"], os.getenv("MQTT_PASSWORD", ""))
    client.reconnect_delay_set(1, 30)
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while running:
        try:
            client.connect(args.host, args.port, 60)
            break
        except OSError:
            print("Waiting for MQTT broker...", flush=True)
            time.sleep(3)
    client.loop_start()
    started = time.monotonic()
    last_heartbeat = -30
    locations = initial_locations()

    def publish(rid, kind, **payload):
        client.publish(
            f"factory/{rid}/{kind}",
            json.dumps(
                {
                    "reader_id": rid,
                    "ts": datetime.now(timezone.utc).isoformat(),
                    **payload,
                }
            ),
            qos=1,
        )

    try:
        while running:
            elapsed = time.monotonic() - started
            disabled = disabled_reader(args.disable, args.disable_after, elapsed)
            if elapsed - last_heartbeat >= HEARTBEAT_SECONDS:
                for rid in READERS:
                    if rid != disabled:
                        publish(rid, "status", status="online")
                last_heartbeat = elapsed
            scan_round(rng, locations, disabled, publish)
            print(f"Scans published · disabled={disabled or 'none'}", flush=True)
            end = time.monotonic() + args.interval
            while running and time.monotonic() < end:
                time.sleep(0.1)
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
