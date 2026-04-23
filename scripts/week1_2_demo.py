"""
Week 1-2 demo runner:
Knowledge graph setup + cascading failure reasoning.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from knowledge_graph.city_graph import CityKnowledgeGraph


def main():
    parser = argparse.ArgumentParser(
        description="Run Week 1-2 knowledge graph cascade demo."
    )
    parser.add_argument(
        "--fail",
        nargs="+",
        default=["Bridge_B1"],
        help="Asset IDs to fail manually (e.g., Bridge_B1 Substation_1)",
    )
    args = parser.parse_args()

    kg = CityKnowledgeGraph()
    report = kg.inject_failures(args.fail)

    print("\n=== Week 1-2 Knowledge Graph Demo ===")
    print("Graph summary:", kg.summary())
    print("Failed assets:", report["failed_assets"])
    print("Impacted assets:", report["impacted_assets"])
    print("Cascade links:", len(report["cascade_chain"]))

    if report["critical_alerts"]:
        print("\nCritical cascade alerts:")
        for item in report["critical_alerts"]:
            print(
                f"- {item['from']} -> {item['to']} "
                f"({item['relation']}, critical={item['critical']})"
            )
    else:
        print("\nNo critical alerts for this failure set.")

    route = kg.find_safe_route("Zone_E", "Zone_C")
    print("\nExample route Zone_E to Zone_C:", route)


if __name__ == "__main__":
    main()
