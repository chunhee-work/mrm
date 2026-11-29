import threading

from autopilot_worker.keepalive import KeepAlive


def test_clicks_every_port_it_was_given():
    seen = []
    k = KeepAlive(seen.append)
    k.add(9222)
    k.add(9223)
    k.add(9222)
    k.run_once()
    assert seen == [9222, 9223]


def test_one_broken_chrome_never_stops_the_others():
    seen = []

    def keep(port):
        if port == 9222:
            raise RuntimeError("tab did not answer")
        seen.append(port)

    k = KeepAlive(keep)
    k.add(9222)
    k.add(9223)
    k.run_once()
    assert seen == [9223]


def test_the_thread_keeps_clicking_while_the_main_loop_is_busy():
    hits = threading.Event()
    count = []

    def keep(port):
        count.append(port)
        if len(count) >= 3:
            hits.set()

    k = KeepAlive(keep, every=0.01)
    k.add(9222)
    k.start()
    try:
        assert hits.wait(2.0), "the keep-alive thread did not click while nothing else ran"
    finally:
        k.stop()


def test_nothing_is_clicked_before_a_chrome_was_seen_logged_in():
    seen = []
    k = KeepAlive(seen.append)
    k.run_once()
    assert seen == []
