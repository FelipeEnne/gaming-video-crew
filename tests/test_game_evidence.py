import unittest

from scriptwriter.game_evidence import parse_steam_app_details


class SteamEvidenceTests(unittest.TestCase):
    def test_extracts_mewgenics_page_date_status_and_gameplay(self):
        payload = {
            "686060": {
                "success": True,
                "data": {
                    "name": "Mewgenics",
                    "release_date": {"coming_soon": False, "date": "Feb 10, 2026"},
                    "categories": [{"description": "Single-player"}],
                    "short_description": "Build and command a cat army.",
                },
            }
        }
        evidence = parse_steam_app_details(
            payload,
            app_id="686060",
            source_url="https://store.steampowered.com/app/686060/Mewgenics/",
            candidate_name="Mewgenics",
            editorial_source_url="https://example.com/editorial-list",
        )
        self.assertEqual(evidence.release_date, "2026-02-10")
        self.assertEqual(evidence.date_evidence, "Feb 10, 2026")
        self.assertEqual(evidence.release_status, "Full release")
        self.assertEqual(evidence.gameplay_description, "Build and command a cat army.")

    def test_menace_same_day_released_and_early_access_date_is_early_access(self):
        payload = {
            "2432860": {
                "success": True,
                "data": {
                    "name": "MENACE",
                    "release_date": {"coming_soon": False, "date": "Feb 5, 2026"},
                    "categories": [{"description": "Single-player"}],
                    "short_description": "Lead a strike force against an alien threat.",
                },
            }
        }
        evidence = parse_steam_app_details(
            payload,
            app_id="2432860",
            source_url="https://store.steampowered.com/app/2432860/MENACE/",
            candidate_name="MENACE",
            editorial_source_url="https://example.com/editorial-list",
            early_access_date="Feb 5, 2026",
        )
        self.assertEqual(evidence.release_date, "2026-02-05")
        self.assertEqual(evidence.release_status, "Early Access")


if __name__ == "__main__":
    unittest.main()
