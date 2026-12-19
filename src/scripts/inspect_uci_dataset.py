"""Fetch and summarize the complete UCI dataset without saving a raw copy."""

from __future__ import annotations

from src.ml.data_source import DatasetFetchError, load_uci_training_data


def main() -> int:
    try:
        features, target, metadata = load_uci_training_data()
    except DatasetFetchError as error:
        print(f"Dataset fetch failed: {error}")
        return 1

    print(f"Dataset: {metadata['name']} (UCI ID {metadata['uci_id']})")
    print(f"Records: {len(features)}")
    print(f"Feature columns: {len(features.columns)}")
    print(f"Target: {target.name}")
    print("Target class counts:")
    for outcome, count in target.value_counts().sort_index().items():
        print(f"  {outcome}: {count}")
    print("The fetched data was used in memory; no full dataset file was saved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
