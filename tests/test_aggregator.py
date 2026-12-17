from app.interfaces import PlateRead
from app.pipeline import Aggregator, Candidate


def test_emits_candidate_with_best_read():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    reads = [PlateRead("А123ВС77", 0.8), PlateRead("A123BC77", 0.9), PlateRead("а123вс77", 0.7)]
    assert agg.add(reads, now=10.0) == Candidate("A123BC77", "A123BC77", 0.9)


def test_two_reads_not_enough():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    assert agg.add([PlateRead("A123BC77", 0.9)] * 2, now=10.0) is None


def test_reads_outside_window_do_not_combine():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    agg.add([PlateRead("A123BC77", 0.9)] * 2, now=0.0)
    assert agg.add([PlateRead("A123BC77", 0.9)], now=3.0) is None


def test_no_reeemit_within_window():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    assert agg.add([PlateRead("A123BC77", 0.9)] * 3, now=0.0) is not None
    assert agg.add([PlateRead("A123BC77", 0.9)] * 3, now=1.0) is None
    assert agg.add([PlateRead("A123BC77", 0.9)] * 3, now=3.0) is not None


def test_groups_are_emitted_separately():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    reads = [PlateRead("A123BC77", 0.9)] * 3 + [PlateRead("B456DE77", 0.8)] * 3
    first = agg.add(reads, now=10.0)
    second = agg.add([], now=10.0)
    assert first is not None
    assert second is not None
    assert {first.plate_normalized, second.plate_normalized} == {"A123BC77", "B456DE77"}
