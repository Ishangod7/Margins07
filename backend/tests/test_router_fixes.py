import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from app.auth import CurrentUser, get_current_user  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import doubts, subjects, deadlines  # noqa: E402
from app.utils import is_valid_uuid, make_initials  # noqa: E402


class _QueryMock:
    def __init__(self, handler, table_name):
        self.handler = handler
        self.table_name = table_name
        self.cols = None
        self.filters = []
        self.maybe = False

    def select(self, cols):
        self.cols = cols
        return self

    def eq(self, col, val):
        self.filters.append(("eq", col, val))
        return self

    def in_(self, col, vals):
        self.filters.append(("in", col, list(vals)))
        return self

    def or_(self, expr):
        return self

    def order(self, *args, **kwargs):
        return self

    def limit(self, n):
        return self

    def maybe_single(self):
        self.maybe = True
        return self

    def insert(self, row):
        return self

    def update(self, row):
        return self

    def delete(self):
        return self

    def execute(self):
        return self.handler(self.table_name, self.cols, self.filters, self.maybe)


class RouterFixesTests(unittest.TestCase):
    def setUp(self):
        doubts._MEMBERSHIP_CACHE.clear()
        doubts._SUBJECTS_MAP_CACHE.clear()
        doubts._SUBJECTS_BY_CODE_CACHE.clear()
        doubts._PROFILES_NAME_CACHE.clear()
        doubts._DOUBTS_CACHE.clear()
        doubts._SEED_DOUBT_FOLLOWS.clear()
        subjects._SUBJ_MEMBERSHIP_CACHE.clear()
        deadlines._MEMBERSHIP_CACHE.clear()

        self.user_id = "242d772e-d609-498b-b526-4da3ce7bb8b9"
        self.class_id = "c400e9a7-eeda-4414-826f-bd3b9e5bc2c9"
        self.maths_id = "a7c43b2d-1679-449e-84be-ae31e8fab97f"
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            user_id=self.user_id, email="zoro29541@gmail.com"
        )
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_utils_uuid_and_initials(self):
        self.assertTrue(is_valid_uuid(self.user_id))
        self.assertFalse(is_valid_uuid("seed-doubt-maths1-1"))
        self.assertFalse(is_valid_uuid("MATHS-I"))
        self.assertEqual(make_initials("Ishan (Dev)"), "ID")
        self.assertEqual(make_initials("Flame 7"), "F7")
        self.assertEqual(make_initials(""), "?")

    def test_doubts_seed_listing_detail_and_follow_never_query_uuid_with_seed_ids(self):
        def handler(tbl, cols, filters, maybe):
            if tbl == "class_memberships":
                return types.SimpleNamespace(data={"class_id": self.class_id})
            if tbl == "subjects":
                return types.SimpleNamespace(
                    data=[{"id": self.maths_id, "name": "Applied Mathematics-I", "code": "MATHS-I"}]
                )
            if tbl == "doubts":
                return types.SimpleNamespace(data=[])
            if tbl == "doubt_follows":
                for _, col, val in filters:
                    if col == "doubt_id":
                        vals = val if isinstance(val, list) else [val]
                        for v in vals:
                            self.assertTrue(is_valid_uuid(v), f"Non-UUID passed to doubt_follows: {v}")
                return types.SimpleNamespace(data=[])
            if tbl == "profiles":
                return types.SimpleNamespace(data=[])
            return types.SimpleNamespace(data=[])

        mock_admin = MagicMock()
        mock_admin.table.side_effect = lambda name: _QueryMock(handler, name)

        with patch("app.routers.doubts.supabase_admin", mock_admin):
            res = self.client.get("/doubts")
            self.assertEqual(res.status_code, 200, res.text)
            items = res.json()
            self.assertGreaterEqual(len(items), 3)
            maths_seed = next(d for d in items if d["id"] == "seed-doubt-maths1-1")
            self.assertEqual(maths_seed["subject_id"], self.maths_id)
            self.assertEqual(maths_seed["subject"]["code"], "MATHS-I")

            # Follow seed doubt without hitting Postgres doubt_follows
            f_res = self.client.post("/doubts/seed-doubt-maths1-1/follow")
            self.assertEqual(f_res.status_code, 200, f_res.text)
            self.assertTrue(f_res.json()["followed"])

            # Seed doubt detail returns 200 and updated follow state
            det = self.client.get("/doubts/seed-doubt-maths1-1")
            self.assertEqual(det.status_code, 200, det.text)
            self.assertTrue(det.json()["is_followed"])
            self.assertEqual(det.json()["subject"]["id"], self.maths_id)

            # Invalid non-seed doubt ID returns 404 cleanly
            bad = self.client.get("/doubts/not-a-uuid")
            self.assertEqual(bad.status_code, 404)

    def test_subject_hub_queries_created_by_without_profiles_embed(self):
        def handler(tbl, cols, filters, maybe):
            if tbl == "class_memberships":
                return types.SimpleNamespace(data={"class_id": self.class_id} if maybe else [{"user_id": self.user_id}])
            if tbl == "subjects":
                return types.SimpleNamespace(
                    data={"id": self.maths_id, "class_id": self.class_id, "name": "Applied Mathematics-I", "code": "MATHS-I", "semester": "Semester - I"}
                )
            if tbl == "resources":
                self.assertNotIn("uploader_id", cols)
                self.assertNotIn("profiles(", cols)
                return types.SimpleNamespace(
                    data=[
                        {
                            "id": "11111111-1111-1111-1111-111111111111",
                            "title": "Unit 1 Notes",
                            "description": "Calc",
                            "kind": "notes",
                            "unit": "Unit 1",
                            "tags": [],
                            "file_name": "calc.pdf",
                            "file_size": 1024,
                            "mime_type": "application/pdf",
                            "external_url": None,
                            "save_count": 2,
                            "created_at": "2026-11-28T00:00:00Z",
                            "created_by": self.user_id,
                        }
                    ]
                )
            if tbl == "resource_saves":
                return types.SimpleNamespace(data=[])
            if tbl == "doubts":
                self.assertNotIn("author_id", cols)
                self.assertNotIn("profiles(", cols)
                return types.SimpleNamespace(
                    data=[
                        {
                            "id": "22222222-2222-2222-2222-222222222222",
                            "title": "Matrices question",
                            "body": "Help",
                            "status": "open",
                            "answer_count": 0,
                            "created_at": "2026-11-28T00:00:00Z",
                            "created_by": self.user_id,
                        }
                    ]
                )
            if tbl == "profiles":
                return types.SimpleNamespace(data=[{"id": self.user_id, "display_name": "Ishan (Dev)"}])
            return types.SimpleNamespace(data=[])

        mock_admin = MagicMock()
        mock_admin.table.side_effect = lambda name: _QueryMock(handler, name)

        with patch("app.routers.subjects.supabase_admin", mock_admin):
            res = self.client.get(f"/subjects/{self.maths_id}")
            self.assertEqual(res.status_code, 200, res.text)
            payload = res.json()
            self.assertEqual(payload["resources"][0]["uploader_name"], "Ishan (Dev)")
            self.assertEqual(payload["resources"][0]["uploader_id"], self.user_id)
            self.assertTrue(payload["resources"][0]["is_mine"])
            self.assertEqual(payload["doubts"][0]["author_name"], "Ishan (Dev)")
            self.assertEqual(payload["doubts"][0]["author_id"], self.user_id)
            self.assertTrue(payload["doubts"][0]["is_mine"])

            bad = self.client.get("/subjects/MATHS-I")
            self.assertEqual(bad.status_code, 404)

    def test_me_export_uses_dpdp_handler_and_deadlines_notices_no_profiles_embed(self):
        def handler(tbl, cols, filters, maybe):
            if tbl == "class_memberships":
                if maybe:
                    return types.SimpleNamespace(data={"class_id": self.class_id})
                return types.SimpleNamespace(data=[{"id": "m1", "class_id": self.class_id}])
            if tbl == "profiles":
                return types.SimpleNamespace(data={"id": self.user_id, "display_name": "Ishan (Dev)"} if maybe else [{"id": self.user_id, "display_name": "Ishan (Dev)"}])
            if tbl == "notices":
                self.assertNotIn("profiles(", cols)
                return types.SimpleNamespace(
                    data=[
                        {
                            "id": "33333333-3333-3333-3333-333333333333",
                            "title": "MATHS-I Submission",
                            "content": "Room 503",
                            "category": "Deadline",
                            "published_at": "2026-11-28T10:00:00Z",
                            "created_at": "2026-11-28T10:00:00Z",
                            "created_by": self.user_id,
                        }
                    ]
                )
            return types.SimpleNamespace(data=[])

        mock_admin = MagicMock()
        mock_admin.table.side_effect = lambda name: _QueryMock(handler, name)

        with patch("app.routers.me.supabase_admin", mock_admin), patch(
            "app.routers.deadlines.supabase_admin", mock_admin
        ):
            exp = self.client.get("/me/export")
            self.assertEqual(exp.status_code, 200, exp.text)
            self.assertIn("margins_data_export", exp.json())

            dl = self.client.get("/deadlines")
            self.assertEqual(dl.status_code, 200, dl.text)
            notice_dl = next(
                (d for d in dl.json()["deadlines"] if d["id"].startswith("notice-")), None
            )
            self.assertIsNotNone(notice_dl)
            self.assertEqual(notice_dl["created_by_name"], "Ishan (Dev)")


if __name__ == "__main__":
    unittest.main()
