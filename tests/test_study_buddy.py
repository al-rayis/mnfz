"""Unit tests for the Offline-First Socratic Study Buddy harness."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import app as server  # noqa: E402
import study_buddy  # noqa: E402


class StudyBuddyTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)

    def test_status_lists_three_offline_tiers_default_lite(self):
        res = self.client.get("/study-buddy/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["default_tier"], "lite")
        self.assertEqual([t["id"] for t in data["tiers"]], ["lite", "smart", "pro"])
        self.assertLess(data["tiers"][0]["size_gb"], data["tiers"][1]["size_gb"])
        self.assertLess(data["tiers"][1]["size_gb"], data["tiers"][2]["size_gb"])

    def test_parse_buddy_actions_and_strip_think_block(self):
        raw = "<think>internal chain</think>Look at page 4. [[JUMP_PAGE:4]] [[DRAFT_NOTE:urban heat|Tree canopies lower heat]]"
        text, actions = study_buddy.parse_buddy_actions(raw)
        self.assertNotIn("<think>", text)
        self.assertIn("Look at page 4.", text)
        self.assertEqual(actions[0], {"type": "jump_page", "page": 4})
        self.assertEqual(actions[1]["type"], "draft_note")
        self.assertEqual(actions[1]["quote"], "urban heat")

    def test_builtin_socratic_coach_uses_paragraph_and_notes_en_and_ar(self):
        res_en = self.client.post("/study-buddy/chat", json={
            "provider": "builtin_guide",
            "lang": "en",
            "history": [{"role": "user", "content": "Help me understand this paragraph"}],
            "context": {
                "doc_title": "Climate.pdf",
                "page": 1,
                "total_pages": 5,
                "paragraph": "Cities absorb more heat than rural areas because dark asphalt traps solar radiation.",
                "sticky_notes": [{"page": 1, "quote": "dark asphalt", "text": "Key cause of urban heat"}],
                "search_matches": [{"page": 3, "snippet": "Cool roofs reflect sunlight."}],
            },
        })
        self.assertEqual(res_en.status_code, 200)
        body = res_en.json()
        self.assertTrue(body["ok"])
        self.assertIn("Key cause of urban heat", body["reply"])
        self.assertTrue(any(a["type"] == "jump_page" and a["page"] == 3 for a in body["actions"]))

        res_ar = self.client.post("/study-buddy/chat", json={
            "provider": "builtin_guide",
            "lang": "ar",
            "history": [{"role": "user", "content": "اختبر فهمي"}],
            "context": {
                "page": 1,
                "total_pages": 2,
                "paragraph": "تهدف هذه الدراسة إلى تحليل أثر التشجير الحضري في خفض درجات الحرارة.",
            },
        })
        self.assertEqual(res_ar.status_code, 200)
        self.assertIn("؟", res_ar.json()["reply"])

    def test_ollama_rejects_remote_ssrf_url(self):
        res = self.client.post("/study-buddy/chat", json={
            "provider": "ollama",
            "base_url": "https://example.com",
            "history": [{"role": "user", "content": "hi"}],
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("localhost", res.json()["error"].lower())

    def test_cloud_providers_require_api_key(self):
        for prov in ("gemini", "claude", "openai"):
            res = self.client.post("/study-buddy/chat", json={
                "provider": prov,
                "api_key": "",
                "history": [{"role": "user", "content": "hello"}],
            })
            self.assertEqual(res.status_code, 400)

    def test_phd_modes_fallacy_three_pass_and_feynman(self):
        para = "Increased ice cream sales correlate with higher sunburn rates across coastal towns."
        r_fal = self.client.post("/study-buddy/chat", json={
            "provider": "builtin_guide",
            "lang": "en",
            "history": [{"role": "user", "content": "Spot assumptions"}],
            "context": {"mode": "fallacy", "page": 1, "total_pages": 5, "paragraph": para},
        })
        self.assertEqual(r_fal.status_code, 200)
        self.assertIn("assumption", r_fal.json()["reply"].lower())

        r_3p = self.client.post("/study-buddy/chat", json={
            "provider": "builtin_guide",
            "lang": "en",
            "history": [{"role": "user", "content": "Guide me"}],
            "context": {"mode": "three_pass", "page": 1, "total_pages": 8, "paragraph": para},
        })
        self.assertEqual(r_3p.status_code, 200)
        self.assertTrue(any(a["type"] == "jump_page" and a["page"] == 8 for a in r_3p.json()["actions"]))

        r_feyn = self.client.post("/study-buddy/chat", json={
            "provider": "builtin_guide",
            "lang": "en",
            "history": [{"role": "user", "content": "Check my understanding"}],
            "context": {"mode": "feynman", "page": 1, "total_pages": 5, "paragraph": para},
        })
        self.assertEqual(r_feyn.status_code, 200)
        self.assertIn("feynman", r_feyn.json()["reply"].lower())

    def test_create_ai_layer_offline_en_and_ar(self):
        r_en = self.client.post("/study-buddy/create-layer", json={
            "provider": "builtin_guide",
            "lang": "en",
            "prompt": 'Create a teal exam prep layer so I can draw diagrams, highlight citations and percentages, and quiz me on "neural"',
        })
        self.assertEqual(r_en.status_code, 200)
        ly = r_en.json()["layer"]
        self.assertEqual(ly["color"], "#0D9488")
        self.assertIn("ink", ly["tools"])
        self.assertIn("highlight", ly["tools"])
        self.assertIn("citations", ly["auto_patterns"])
        self.assertIn("numbers", ly["auto_patterns"])
        self.assertIn("custom:neural", ly["auto_patterns"])
        self.assertTrue(ly["ai_action"]["label"])
        self.assertEqual(ly["widget"]["type"], "quiz_card")

        r_ar = self.client.post("/study-buddy/create-layer", json={
            "provider": "builtin_guide",
            "lang": "ar",
            "prompt": "أنشئ طبقة بنفسجي للرسم وكشف المغالطات",
        })
        self.assertEqual(r_ar.status_code, 200)
        ly_ar = r_ar.json()["layer"]
        self.assertEqual(ly_ar["color"], "#9333EA")
        self.assertIn("ink", ly_ar["tools"])
        self.assertEqual(ly_ar["widget"]["type"], "checklist")

        r_empty = self.client.post("/study-buddy/create-layer", json={"prompt": "   "})
        self.assertEqual(r_empty.status_code, 400)

    def test_openui_study_widgets_parsing_and_modes(self):
        cleaned, widgets = study_buddy.parse_buddy_widgets(
            "Great thought!\n[[UI:quiz|Quick Check|Why did accuracy drop?|Look at the training split]]\n"
            "[[UI:matrix|Compare|Method;Result|Baseline;72%|Ours;89%]]"
        )
        self.assertEqual(cleaned, "Great thought!")
        self.assertEqual(len(widgets), 2)
        self.assertEqual(widgets[0]["type"], "quiz_card")
        self.assertEqual(widgets[1]["type"], "matrix")
        self.assertEqual(widgets[1]["rows"][1], ["Ours", "89%"])

        r = self.client.post("/study-buddy/chat", json={
            "provider": "builtin_guide",
            "lang": "en",
            "history": [{"role": "user", "content": "Check my understanding"}],
            "context": {"mode": "feynman", "page": 2, "total_pages": 6, "paragraph": "Attention scales quadratically with sequence length."},
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["widgets"][0]["type"], "quiz_card")


if __name__ == "__main__":
    unittest.main()
