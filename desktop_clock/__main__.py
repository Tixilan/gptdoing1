import argparse

from desktop_clock.app import main, smoke_test


def cli() -> int:
    parser = argparse.ArgumentParser(description="Desktop Clock / 桌面时钟")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="briefly create and verify a real clock window, then exit",
    )
    parser.add_argument('--tray', action='store_true', help='start hidden to the system tray')
    parser.add_argument('--screenshot', metavar='PNG', help='capture a demo window with isolated temporary settings')
    args = parser.parse_args()
    if args.smoke_test:
        smoke_test()
        return 0
    return main(tray=args.tray, screenshot=args.screenshot)


if __name__ == "__main__":
    raise SystemExit(cli())

