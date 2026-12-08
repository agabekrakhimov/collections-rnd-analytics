"""Execute the SQL library and check it against data/kpis.json."""

import json

import pytest

from run_sql import ROOT, connect, execute_query, load_queries


@pytest.fixture(scope="module")
def kpis():
    return json.loads((ROOT / "data" / "kpis.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def connected():
    queries = load_queries()
    con = connect()
    try:
        yield queries, con
    finally:
        con.close()


@pytest.fixture(scope="module")
def frames(connected):
    queries, con = connected
    return {query["number"]: execute_query(con, query) for query in queries}


def test_every_numbered_query_executes(connected, frames):
    queries, _con = connected
    assert [query["number"] for query in queries] == [1, 2, 3, 4, 5, 6, 7]
    assert set(frames) == {1, 2, 3, 4, 5, 6, 7}
    for number, frame in frames.items():
        assert list(frame.columns)
        assert len(frame) > 0, number


def test_recovery_rate_by_bucket_matches_kpis(frames, kpis):
    snapshot = frames[1].set_index("delinquency_bucket")
    published = kpis["recovery_by_bucket"]
    assert snapshot.index.is_unique
    assert set(snapshot.index) == set(published)
    for bucket, rate in published.items():
        sql_rate = float(snapshot.loc[bucket, "recovery_rate_60d"])
        assert round(sql_rate, 3) == round(float(rate), 3), bucket


def test_channel_engagement_matches_kpis(frames, kpis):
    by_channel = frames[2].set_index("channel")
    published = kpis["channel_engagement"]
    assert by_channel.index.is_unique
    assert set(by_channel.index) == set(published)
    for channel, rate in published.items():
        sql_rate = float(by_channel.loc[channel, "engagement_rate"])
        assert round(sql_rate, 3) == round(float(rate), 3), channel


def test_overall_recovery_rate_matches_kpis(connected, kpis):
    _queries, con = connected
    rate = con.execute("SELECT AVG(recovered_60d) FROM accounts").fetchone()[0]
    assert float(rate) == pytest.approx(kpis["recovery_rate"], abs=1e-9)


def test_row_counts_are_sane(frames):
    assert 1 <= len(frames[1]) <= 5
    assert len(frames[6]) == len(frames[1])
    assert 1 <= len(frames[2]) <= 6
    assert 1 <= len(frames[3]) <= 20
    assert 1 <= len(frames[4]) <= 4
    assert 1 <= len(frames[5]) <= 4
    assert 1 <= len(frames[7]) <= 100
