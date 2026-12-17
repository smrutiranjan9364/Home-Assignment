"""Three virtual RFID readers. Stop one reader with --disable or --disable-after."""

import argparse
import json
import os
import random
import signal
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

READERS = ["RDR-STORES", "RDR-SHOP", "RDR-DISPATCH"]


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
    locations = {
        f"TAG-{i + 1:04d}": i % 3 for i in range(47)
    }  # Last 3 stay unseen for alert testing.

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
            disabled = (
                args.disable
                if args.disable_after is None or elapsed >= args.disable_after
                else None
            )
            if elapsed - last_heartbeat >= 30:
                for rid in READERS:
                    if rid != disabled:
                        publish(rid, "status", status="online")
                last_heartbeat = elapsed
            for tag in rng.sample(list(locations), 10):
                if rng.random() < 0.18:
                    locations[tag] = rng.randrange(3)
                rid = READERS[locations[tag]]
                if rid == disabled:
                    continue
                publish(rid, "scans", tag_id=tag, rssi=rng.randint(-75, -35))
                if rng.random() < 0.3:
                    publish(rid, "scans", tag_id=tag, rssi=rng.randint(-75, -35))
            print(f"Scans published · disabled={disabled or 'none'}", flush=True)
            end = time.monotonic() + args.interval
            while running and time.monotonic() < end:
                time.sleep(0.1)
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
