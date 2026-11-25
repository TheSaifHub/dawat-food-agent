"""Run only by test_the_cleanup_fixture_runs_even_when_the_test_really_fails (as a child pytest run): writes the race
row and then fails for real. Skipped in every normal run."""

import os

import pytest

from tests.test_chat_user_cap import pacific_today, race_user  # noqa: F401  (the fixture under test)


@pytest.mark.skipif(os.environ.get("PLANTED_INNER") != "1", reason="only run by the outer test")
def test_inner_crash(db_conn, race_user):
    uid, today = race_user
    db_conn.execute("""insert into public.chat_user_daily_usage (user_id, day, count) values (%s, %s, 9)
                       on conflict (user_id, day) do update set count = 9""", (uid, today))
    raise RuntimeError("planted crash")
