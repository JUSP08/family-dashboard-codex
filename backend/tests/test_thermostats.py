import unittest
from unittest.mock import patch

from app import create_app
from services import home_assistant_service as ha


class ThermostatTests(unittest.TestCase):
    url = "/api/smart-home/thermostats"

    def setUp(self):
        self.client = create_app().test_client()
        self.rooms = [dict(entity_id=f"climate.room_{i}", state="heat",
                           attributes=dict(friendly_name=f"Room {i}", min_temp=50,
                                           max_temp=90, temperature=63, current_temperature=66,
                                           hvac_action="idle")) for i in range(6)]
        self.data = dict(id="climate.room_0", previous=63, target=64, pin="2468")
        self.posts = []
        self.unit = "°F"

        def request(method, path, payload=None):
            if method == "POST":
                self.posts.append((path, payload))
                return []
            if path == "/api/config":
                return {"unit_system": {"temperature": self.unit}}
            if path == "/api/states":
                return self.rooms + [dict(entity_id="light.desk")]
            self.assertEqual(path, "/api/states/climate.room_0")
            return self.rooms[0]

        self.enterContext(patch.object(ha, "_request", side_effect=request))
        self.enterContext(patch.object(ha, "_allowlist", return_value=set()))

    def test_six_rooms_read_only(self):
        self.rooms[-1]["state"] = "unavailable"
        rooms = self.client.get(self.url).get_json()["rooms"]
        self.assertEqual(len(rooms), 6)
        self.assertEqual((rooms[0]["current"], rooms[0]["target"]), (66, 63))
        self.assertFalse(rooms[-1]["editable"])
        self.assertFalse(self.posts)

    def test_pin_and_room_scope(self):
        for pin in (None, "1111"):
            self.assertEqual(self.client.post(self.url, json=dict(self.data, pin=pin)).status_code, 401)
        self.assertFalse(self.posts)
        self.assertEqual(self.client.post(self.url, json=self.data).status_code, 200)
        self.assertEqual(self.posts, [("/api/services/climate/set_temperature",
                                     {"entity_id": "climate.room_0", "temperature": 64})])
        self.assertFalse(self.client.get("/api/admin/status").get_json()["is_admin"])

    def test_reject_invalid_stale_and_disallowed(self):
        for change in [dict(target=x) for x in (49, 91, True, "65", 65.5)] + [
                dict(previous=62), dict(id="light.desk"), dict(id="climate.room/other")]:
            self.assertEqual(self.client.post(self.url, json={**self.data, **change}).status_code, 400)
        with patch.object(ha, "_allowlist", return_value={"climate.room_1"}):
            self.assertEqual(self.client.post(self.url, json=self.data).status_code, 400)
            self.assertEqual(len(self.client.get(self.url).get_json()["rooms"]), 1)
        self.assertFalse(self.posts)

    def test_refuse_mode_or_unit_changes_and_connection_errors(self):
        for mode in ("off", "unavailable", "cool"):
            self.rooms[0]["state"] = mode
            self.assertEqual(self.client.post(self.url, json=self.data).status_code, 400)
        self.rooms[0]["state"] = "heat"
        self.unit = "°C"
        self.assertEqual(self.client.post(self.url, json=self.data).status_code, 400)
        with patch.object(ha, "_request", side_effect=ha.HomeAssistantError("offline")):
            self.assertEqual(self.client.post(self.url, json=self.data).status_code, 503)
        self.assertFalse(self.posts)
