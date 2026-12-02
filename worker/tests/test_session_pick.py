"""tools/batch/mrm.py newest_session: the scripts' session file takes the Merimen tab with the newest login (speed test 2026-12-02)."""
import importlib.util
import os

_P = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "batch", "mrm.py")
_spec = importlib.util.spec_from_file_location("mrm_batch_helpers", _P)
mrm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mrm)


def tab(cfid, lastlogon=None):
    url = f"https://www.merimen.com.my/claims/index.cfm?fuseaction=dsp_home&CFID={cfid}&CFTOKEN=t{cfid}&USID=1&RID=2"
    return {"type": "page", "url": url + (f"&lastlogon={lastlogon}" if lastlogon else "")}


LOGIN_PAGE = {"type": "page", "url": "https://www.merimen.com.my/claims/index.cfm?skip_browsertest=1&"}


def test_the_newest_login_wins_whatever_the_tab_order():
    tabs = [tab("old", "01%2F12%2F2026%2023%3A45"), tab("new", "02%2F12%2F2026%2008%3A26"), LOGIN_PAGE]
    assert mrm.newest_session(tabs)["CFID"] == "new"
    assert mrm.newest_session(tabs[::-1])["CFID"] == "new"


def test_without_lastlogon_the_first_tab_as_before_and_none_without_a_session():
    assert mrm.newest_session([tab("a"), tab("b")])["CFID"] == "a"
    assert mrm.newest_session([tab("a"), tab("b", "02%2F12%2F2026+08%3A26")])["CFID"] == "b"
    assert mrm.newest_session([LOGIN_PAGE]) is None
