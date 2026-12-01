import argparse

from app import create_app
from demo_data import seed_demo_data


def main():
    parser = argparse.ArgumentParser(description="Create or reset the fictional LedgerSnap demo business.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Replace the demo business records with the original sample dataset.",
    )
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        result = seed_demo_data(reset=args.reset)
        print(
            "Demo data {} for {} ({} transactions, revenue ${:.2f}, expenses ${:.2f}, "
            "profit ${:.2f}, remaining budget ${:.2f}).".format(
                "reset" if args.reset else "seeded",
                "Green Leaf Beauty Studio",
                result["transaction_count"],
                result["revenue"],
                result["expenses"],
                result["profit"],
                result["remaining_budget"],
            )
        )


if __name__ == "__main__":
    main()
