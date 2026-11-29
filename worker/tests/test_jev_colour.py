"""The report's car colour, read by Jev from one overview photo (owner 2026-11-27)."""
import io

from autopilot_worker import jev_colour


def jpg():
    from PIL import Image

    b = io.BytesIO()
    Image.new("RGB", (3000, 2000), (190, 190, 190)).save(b, "JPEG")
    return b.getvalue()


class FakeJev:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def ask(self, state, questions, **kw):
        self.calls.append((state, questions, kw))
        return {"answers": {"colour": self.answer}}


DESK = [{"id": 1, "final_name": "Rear Bumper", "blob_path": "b/1.jpg"}, {"id": 2, "final_name": "Front View", "blob_path": "b/2.jpg"}]


def test_one_overview_photo_is_sent_small_and_a_sure_answer_is_kept():
    jev_colour._cache.clear()
    j, asked = FakeJev({"choice": "Silver", "confidence": 0.93}), []
    out = jev_colour.read(j, {"id": "c1", "desk": DESK}, lambda p: asked.append(p) or jpg())
    assert out == {"colour": "Silver", "colour_conf": 0.93} and asked == ["b/2.jpg"] and len(j.calls) == 1
    from PIL import Image
    import base64
    a = next(iter(j.calls[0][2]["assets"].values()))
    assert max(Image.open(io.BytesIO(base64.b64decode(a["data_base64"]))).size) <= jev_colour.MAX_SIDE
    assert jev_colour.read(j, {"id": "c1", "desk": DESK}, lambda p: jpg())["colour"] == "Silver" and len(j.calls) == 1  # no second paid call


def test_an_unsure_colour_is_used_with_its_confidence_and_a_broken_answer_gives_nothing():
    # plan #178 §3 (owner 2026-11-29): Jev's top answer at any confidence; the report line says how sure Jev was
    jev_colour._cache.clear()
    assert jev_colour.read(FakeJev({"choice": "Silver", "confidence": 0.4}), {"id": "c2", "desk": DESK}, lambda p: jpg()) == {"colour": "Silver", "colour_conf": 0.4}
    jev_colour._cache.clear()
    j = FakeJev({"choice": "Plaid", "confidence": 0.99})
    assert jev_colour.read(j, {"id": "c3", "desk": DESK}, lambda p: jpg()) == {"colour_final": True}  # a real answer, no colour of the list
    jev_colour.read(j, {"id": "c3", "desk": DESK}, lambda p: jpg())
    assert len(j.calls) == 1  # kept: the same photo is not paid for again, and the report does not retry it
    assert jev_colour.read(None, {"id": "c4", "desk": DESK}, lambda p: jpg()) == {}

    class Boom(FakeJev):
        def ask(self, *a, **k):
            raise RuntimeError("down")
    assert jev_colour.read(Boom({}), {"id": "c5", "desk": DESK}, lambda p: jpg()) == {}


def test_overview_falls_back_to_the_first_photo():
    over, dash = jev_colour.pick_photos([{"final_name": "Bonnet", "blob_path": "a"}, {"final_name": "Dashboard", "blob_path": "b"}])
    assert over["blob_path"] == "a" and dash is None  # "Dashboard" is a damaged part, never read as the odometer photo


class OdoJev:
    """Digit answers for 169199 (units first), then the yes/no check."""

    def __init__(self, digits, check=0.95, conf=0.9):
        self.digits, self.check, self.conf, self.calls = digits, check, conf, []

    def ask(self, state, questions, **kw):
        self.calls.append((state, questions, kw))
        if "same" in questions:
            return {"answers": {"same": {"noul": self.check}}}
        ans = {f"d{i}": {"choice": self.digits[i] if i < len(self.digits) else "-", "confidence": self.conf} for i in range(jev_colour.ODO_DIGITS)}
        return {"answers": ans}


ODO_DESK = [{"id": 1, "final_name": "Odometer Reading", "blob_path": "b/odo.jpg"}, {"id": 2, "final_name": "Front View", "blob_path": "b/2.jpg"}]


def test_dcd4004_the_odometer_is_read_from_the_dashboard_photo():
    """Owner 2026-11-29: DCD4004 went in as 0 while the photo read 169,199 km."""
    jev_colour._cache.clear()
    j, asked = OdoJev(list("991961")), []
    out = jev_colour.read(j, {"id": "o1", "desk": ODO_DESK}, lambda p: asked.append(p) or jpg(), want=("odometer",))
    assert out == {"odometer": "169199"} and asked == ["b/odo.jpg"]
    assert j.calls[1][0]["odometer"] == "169199"  # the whole reading is checked once more


def test_an_unsure_or_unconfirmed_odometer_gives_nothing():
    for kw in ({"check": 0.3}, {"conf": 0.4}):
        jev_colour._cache.clear()
        assert jev_colour.read(OdoJev(list("991961"), **kw), {"id": "o2", "desk": ODO_DESK}, lambda p: jpg(), want=("odometer",)) == {}
    assert jev_colour.odo_from({f"d{i}": {"choice": c, "confidence": 0.9} for i, c in enumerate(["1", "-", "2", "-", "-", "-", "-"])}) is None
    assert jev_colour.odo_from({f"d{i}": {"choice": "-" if i else "0", "confidence": 0.9} for i in range(7)}) is None  # 0 is no reading
    jev_colour._cache.clear()
    assert jev_colour.read(OdoJev(list("991961")), {"id": "o3", "desk": DESK}, lambda p: jpg(), want=("odometer",)) == {}  # no dashboard photo


def test_a_failed_odometer_read_is_not_kept():
    jev_colour._cache.clear()

    class Flaky(OdoJev):
        def ask(self, state, questions, **kw):
            if not self.calls:
                self.calls.append(1)
                raise RuntimeError("timeout")
            return super().ask(state, questions, **kw)
    j = Flaky(list("991961"))
    assert jev_colour.read(j, {"id": "o9", "desk": ODO_DESK}, lambda p: jpg(), want=("odometer",)) == {}
    assert jev_colour.read(j, {"id": "o9", "desk": ODO_DESK}, lambda p: jpg(), want=("odometer",)) == {"odometer": "169199"}


def test_the_odometer_photo_wins_over_a_damaged_dashboard():
    _o, dash = jev_colour.pick_photos([{"final_name": "Dashboard", "blob_path": "a"}, {"final_name": "Odometer Reading", "blob_path": "b"}])
    assert dash["blob_path"] == "b"


def test_only_asked_fields_come_back_and_a_failed_fetch_is_asked_again():
    jev_colour._cache.clear()
    j = OdoJev(list("991961"))
    desk = ODO_DESK
    jev_colour._cache["o10"] = {("colour", "b/2.jpg"): "Silver"}
    assert jev_colour.read(j, {"id": "o10", "desk": desk}, lambda p: None, want=("odometer",)) == {}  # empty fetch: not kept
    assert ("odometer", "b/odo.jpg") not in jev_colour._cache["o10"]
    assert jev_colour.read(j, {"id": "o10", "desk": desk}, lambda p: jpg(), want=("odometer",)) == {"odometer": "169199"}  # no colour back


def test_a_dashboard_photo_is_never_asked_and_the_odometer_photo_added_later_is():
    jev_colour._cache.clear()
    j = OdoJev(list("991961"), check=0.1)
    first = [{"id": 1, "final_name": "Dashboard", "blob_path": "b/dash.jpg"}]
    assert jev_colour.read(j, {"id": "o11", "desk": first}, lambda p: jpg(), want=("odometer",)) == {}
    assert j.calls == []  # no Jev question on the broken-dashboard photo
    j.check = 0.95
    later = first + [{"id": 2, "final_name": "Odometer Reading", "blob_path": "b/odo.jpg"}]
    assert jev_colour.read(j, {"id": "o11", "desk": later}, lambda p: jpg(), want=("odometer",)) == {"odometer": "169199"}


def test_a_failed_check_asks_only_the_check_again():
    jev_colour._cache.clear()

    class CheckDown(OdoJev):
        down = True

        def ask(self, state, questions, **kw):
            if "same" in questions and self.down:
                self.down = False
                raise RuntimeError("timeout")
            return super().ask(state, questions, **kw)

    j = CheckDown(list("991961"))
    assert jev_colour.read(j, {"id": "o20", "desk": ODO_DESK}, lambda p: jpg(), want=("odometer",)) == {}
    assert jev_colour.read(j, {"id": "o20", "desk": ODO_DESK}, lambda p: jpg(), want=("odometer",)) == {"odometer": "169199"}
    assert sum(1 for _s, q, _k in j.calls if "d0" in q) == 1  # the 7 digit questions were paid once
