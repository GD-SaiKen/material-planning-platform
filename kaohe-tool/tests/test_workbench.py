import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import support
from server import api, config


class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cfg = {"outdir": folder.name}
        state = patch.object(config, "STATE_DIR", str(Path(folder.name) / "state"))
        state.start()
        self.addCleanup(state.stop)
        self.board = Path(folder.name) / "kanban" / config.KANBAN_BOARD_NAME
        self.board.parent.mkdir()

    def dispatch(self, method, suffix="", query=None, payload=None):
        response = api.dispatch(self.cfg, method, "/api/workbench" + suffix, query or {},
                                json.dumps(payload).encode())
        return json.loads(response.body)

    def publish(self, orders):
        items = [{"工单号": "W1", "人员": "采购甲", "料号": "A", "欠料数量": 3}]
        self.board.write_text('\n'.join("let %s = %s;" % (k, json.dumps(v)) for k, v in
                              [("D", orders), ("S", items), ("SRC", "RENA.xlsx"),
                               ("DATA_DATE", "2026-12-16")]), encoding="utf-8")
        return self.dispatch("GET")["revision"]

    def payload(self, rev):
        return {"order": "W1", "target": "跟进人 · 采购甲", "author": "甲", "expected": "",
                "note": "供应商确认明日发货", "requestId": "request-123456", "revision": rev}

    def test_empty_install_does_not_read_bundled_sample(self):
        self.assertEqual(self.dispatch("GET")["orders"], [])

    def test_round_trip_retry_and_new_snapshot(self):
        rev = self.publish([{"工单号": "W1", "齐套状态": "异常"}])
        original = self.board.read_bytes()
        payload = self.payload(rev)
        self.dispatch("POST", "/feedback", payload=payload)
        self.dispatch("POST", "/feedback", payload=payload)
        self.assertEqual(self.board.read_bytes(), original)
        rev2 = self.publish([{"工单号": "W1", "齐套状态": "正常"}])
        payload.update(requestId="request-456789", target="车间 · 印刷", note="已报工")
        with self.assertRaises(api.ApiError):
            self.dispatch("POST", "/feedback", payload=payload)
        payload["revision"] = rev2
        self.dispatch("POST", "/feedback", payload=payload)
        notes = self.dispatch("GET", query={"order": "W1"})["history"]
        self.assertEqual([n["note"] for n in notes], ["已报工", "供应商确认明日发货"])

    def test_rejects_unknown_target_and_ambiguous_order(self):
        rev = self.publish([{"工单号": "W1"}])
        with self.assertRaises(api.ApiError):
            self.dispatch("POST", "/feedback", payload=dict(self.payload(rev), target="跟进人 · 其他"))
        rev = self.publish([{"工单号": "W1"}, {"工单号": "W1"}])
        with self.assertRaises(api.ApiError):
            self.dispatch("POST", "/feedback", payload=self.payload(rev))
