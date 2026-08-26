import argparse
import logging

from buza.broker.kis import KisClient
from buza.config import load_settings
from buza.pipeline import run_daily
from buza.store import Store


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="buza")
    sub = parser.add_subparsers(dest="cmd", required=True)
    daily = sub.add_parser("run-daily")
    daily.add_argument("--dry-run", action="store_true",
                       help="KIS 없이 내장 시뮬레이션으로 실행 (주문은 mode='dry'로 기록)")
    sub.add_parser("dashboard")
    kill = sub.add_parser("kill")
    kill.add_argument("state", choices=["on", "off"])
    args = parser.parse_args()

    settings = load_settings()
    store = Store(settings.db_path)
    store.init_db()

    if args.cmd == "run-daily":
        if args.dry_run:
            import dataclasses

            from buza.broker.sim import SimBroker
            from buza.quotes import last_price
            settings = dataclasses.replace(settings, mode="dry")
            broker = SimBroker(store, last_price)
        else:
            broker = KisClient(settings)
        results = run_daily(settings, store, broker)
        for r in results:
            print(f"{r['ticker']}: {r['action']} → {r['order_status']}")
    elif args.cmd == "kill":
        store.set_kill_switch(args.state == "on")
        print(f"kill switch {args.state}")
    elif args.cmd == "dashboard":
        import uvicorn
        from buza.dashboard.app import create_app
        uvicorn.run(create_app(settings, store), host=settings.dashboard_host, port=settings.dashboard_port)
