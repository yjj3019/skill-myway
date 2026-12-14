import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/myway/skills/rhel-cve/scripts/epss_kev.py"
SPEC = importlib.util.spec_from_file_location("rhel_epss_kev", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class IdentifierInputs(unittest.TestCase):
    def test_normalizes_case_and_removes_duplicates(self):
        accepted, rejected = MODULE.check_arguments([" cve-2099-00001 ", "CVE-2099-00001", "CVE-2099-00002"])
        self.assertEqual(accepted, [("CVE-2099-00001", "2099"), ("CVE-2099-00002", "2099")])
        self.assertEqual(rejected, [])

    def test_rejects_invalid_values(self):
        accepted, rejected = MODULE.check_arguments(["no-id", "CVE-2099-123"])
        self.assertEqual(accepted, [])
        self.assertEqual(rejected, ["no-id", "CVE-2099-123"])

    def test_invalid_input_stops_before_network(self):
        with mock.patch.object(MODULE, "fetch", side_effect=AssertionError("network called")):
            output, code = MODULE.lookup(["CVE-2099-00001", "bad"])
        self.assertIsNone(output)
        self.assertEqual(code, 2)

    def test_lookup_uses_backup_only_when_first_api_has_no_row(self):
        identifier = "CVE-2099-00001"
        backup = {"source_url": "csv", "epss_percent": 12.5, "percentile_percent": 40.0,
                  "score_date": "2099-08-10", "error": None}
        with mock.patch.dict(MODULE.os.environ, {"MYWAY_EPSS_MIRROR": "1"}), mock.patch.object(MODULE, "query_ep_first", return_value=({}, {identifier: "row_invalid"})) as first, mock.patch.object(MODULE, "query_backup", return_value=backup) as fallback, mock.patch.object(MODULE, "query_kev", return_value=({"released": "2099-08-10", "index": {}}, None)):
            document, code = MODULE.lookup([identifier])
        self.assertEqual(fallback.call_count, 1)
        self.assertEqual(fallback.call_args.args[:2], (identifier, "2099"))
        self.assertIsInstance(fallback.call_args.args[2], float)
        self.assertEqual(code, 0)
        self.assertEqual(document["results"][0]["epss"]["epss_percent"], 12.5)
        self.assertEqual(document["results"][0]["epss"]["api_error"], "row_invalid")


    def test_mirror_is_not_contacted_unless_enabled(self):
        identifier = "CVE-2099-00001"
        environ = {key: value for key, value in MODULE.os.environ.items() if key != "MYWAY_EPSS_MIRROR"}
        with mock.patch.dict(MODULE.os.environ, environ, clear=True), \
             mock.patch.object(MODULE, "query_ep_first", return_value=({}, {identifier: "row_invalid"})), \
             mock.patch.object(MODULE, "query_backup", side_effect=AssertionError("mirror called")), \
             mock.patch.object(MODULE, "query_kev", return_value=({"released": "2099-08-10", "index": {}}, None)):
            document, code = MODULE.lookup([identifier])
        epss = document["results"][0]["epss"]
        self.assertEqual(code, 1)
        self.assertIsNone(epss["epss_percent"])                      # 0점으로 채우지 않는다
        self.assertEqual(epss["error"], "row_invalid")
        self.assertEqual(epss["mirror"], "disabled")
        self.assertEqual(epss["api_error"], "row_invalid")
        self.assertEqual(epss["source_url"], MODULE.EPSS_ENDPOINT)

    def test_mirror_switch_accepts_only_explicit_values(self):
        for value, expected in (("1", True), ("true", True), (" YES ", True), ("0", False), ("", False), ("on", False)):
            self.assertIs(MODULE.mirror_enabled({"MYWAY_EPSS_MIRROR": value}), expected, value)
        self.assertIs(MODULE.mirror_enabled({}), False)


class FirstOrgResponse(unittest.TestCase):
    def test_accepts_exact_id_and_valid_probabilities(self):
        address = MODULE.EPSS_ENDPOINT + "?cve=CVE-2099-00001%2CCVE-2099-00002"
        body = json.dumps({"data": [
            {"cve": "CVE-2099-00001", "epss": "0.25", "percentile": "0.8", "date": "2099-08-10"},
            {"cve": "CVE-2099-00002", "epss": "NaN", "percentile": 0.3, "date": "2099-08-10"},
            {"cve": "CVE-2099-99999", "epss": 0.2, "percentile": 0.2, "date": "2099-08-10"},
        ]})
        with mock.patch.object(MODULE, "fetch", return_value=body):
            rows, failures = MODULE.query_ep_first(["CVE-2099-00001", "CVE-2099-00002"])
        self.assertEqual(rows["CVE-2099-00001"]["source_url"], address)
        self.assertEqual(rows["CVE-2099-00001"]["epss_percent"], 25.0)
        self.assertEqual(failures, {"CVE-2099-00002": "row_invalid"})

    def test_duplicate_rows_are_not_resolved_arbitrarily(self):
        row = {"cve": "CVE-2099-00001", "epss": 0.2, "percentile": 0.3, "date": "2099-08-10"}
        with mock.patch.object(MODULE, "fetch", return_value=json.dumps({"data": [row, row]})):
            found, failures = MODULE.query_ep_first(["CVE-2099-00001"])
        self.assertEqual(found, {})
        self.assertEqual(failures, {"CVE-2099-00001": "row_missing_or_ambiguous"})

    def test_invalid_response_shape_fails_closed(self):
        with mock.patch.object(MODULE, "fetch", return_value="{}"):
            found, failures = MODULE.query_ep_first(["CVE-2099-00001"])
        self.assertEqual(found, {})
        self.assertEqual(failures, {"CVE-2099-00001": "api_unavailable_or_invalid"})

    def test_score_and_report_date_remain_independent(self):
        for value, expected in ((None, None), ("2099-02-30", None), ("2099-03-01", "2099-03-01")):
            with self.subTest(date=value):
                record = {"epss": "0.01", "percentile": "0.2"}
                if value is not None:
                    record["date"] = value
                result = MODULE.to_score(record, "fixture")
                self.assertEqual(result["epss_percent"], 1.0)
                self.assertEqual(result["score_date"], expected)

    def test_missing_date_does_not_invalidate_score(self):
        row = {"cve": "CVE-2099-00001", "epss": 0.2, "percentile": 0.3}
        with mock.patch.object(MODULE, "fetch", return_value=json.dumps({"data": [row]})):
            found, failures = MODULE.query_ep_first(["CVE-2099-00001"])
        self.assertEqual(found["CVE-2099-00001"]["score_date"], None)
        self.assertEqual(failures, {})


class BackupRows(unittest.TestCase):
    def test_one_identifier_csv_row_is_accepted(self):
        text = "\n".join(["#version:v1,score_date:2099-08-10", "cve,epss,percentile", "CVE-2099-00001,0.125,0.75", ""])
        with mock.patch.object(MODULE, "fetch", return_value=text):
            result = MODULE.query_backup("CVE-2099-00001", "2099")
        self.assertEqual(result["epss_percent"], 12.5)
        self.assertEqual(result["percentile_percent"], 75.0)
        self.assertEqual(result["score_date"], "2099-08-10")
        self.assertIsNone(result["error"])

    def test_no_matching_row_is_error_not_zero(self):
        text = "\n".join(["#version:v1,score_date:2099-08-10", "CVE-2099-00002,0.125,0.75", ""])
        with mock.patch.object(MODULE, "fetch", return_value=text):
            result = MODULE.query_backup("CVE-2099-00001", "2099")
        self.assertIsNone(result["epss_percent"])
        self.assertEqual(result["error"], "backup_row_missing_or_ambiguous")


class KevCatalog(unittest.TestCase):
    @staticmethod
    def valid_catalog(entries=None):
        items = entries if entries is not None else []
        return {"dateReleased": "2099-08-10", "count": len(items), "vulnerabilities": items}

    def test_catalog_load_failure_remains_unknown(self):
        with mock.patch.object(MODULE, "fetch", side_effect=OSError("offline")):
            catalog, error = MODULE.query_kev()
        self.assertIsNone(catalog)
        self.assertEqual(error, "catalog_unavailable_or_invalid")

    def test_malformed_catalog_is_not_an_empty_catalog(self):
        with mock.patch.object(MODULE, "fetch", return_value=json.dumps({"vulnerabilities": []})):
            catalog, error = MODULE.query_kev()
        self.assertIsNone(catalog)
        self.assertEqual(error, "catalog_metadata_invalid")

    def test_count_mismatch_fails_closed(self):
        payload = self.valid_catalog()
        payload["count"] = 1
        with mock.patch.object(MODULE, "fetch", return_value=json.dumps(payload)):
            catalog, error = MODULE.query_kev()
        self.assertIsNone(catalog)
        self.assertEqual(error, "catalog_count_mismatch")

    def test_duplicate_ids_fail_closed(self):
        duplicate = {"cveID": "CVE-2099-00001"}
        payload = self.valid_catalog([duplicate, duplicate])
        with mock.patch.object(MODULE, "fetch", return_value=json.dumps(payload)):
            catalog, error = MODULE.query_kev()
        self.assertIsNone(catalog)
        self.assertEqual(error, "catalog_duplicate_id")

    def test_timestamp_release_is_accepted_and_preserved(self):
        payload = self.valid_catalog()
        payload["dateReleased"] = "2099-08-10T20:18:40.5654Z"
        with mock.patch.object(MODULE, "fetch", return_value=json.dumps(payload)):
            catalog, error = MODULE.query_kev()
        self.assertIsNone(error)
        self.assertEqual(catalog["released"], "2099-08-10T20:18:40.5654Z")

    def test_unusable_release_value_fails_closed(self):
        for value in (None, 20990810, "", "not-a-date-value"):
            with self.subTest(value=value):
                payload = self.valid_catalog()
                payload["dateReleased"] = value
                with mock.patch.object(MODULE, "fetch", return_value=json.dumps(payload)):
                    catalog, error = MODULE.query_kev()
                self.assertIsNone(catalog)
                self.assertEqual(error, "catalog_metadata_invalid")

    def test_non_identifier_argument_prints_usage(self):
        stderr = io.StringIO()
        with mock.patch.object(MODULE, "fetch", side_effect=AssertionError("network called")), \
             mock.patch.object(MODULE.sys, "stderr", stderr):
            code = MODULE.main(["--help"])
        self.assertEqual(code, 2)
        self.assertIn("usage:", stderr.getvalue())

    def test_good_empty_catalog_is_valid(self):
        with mock.patch.object(MODULE, "fetch", return_value=json.dumps(self.valid_catalog())):
            catalog, error = MODULE.query_kev()
        self.assertEqual(error, None)
        self.assertEqual(catalog["index"], {})


class CombinedLookup(unittest.TestCase):
    def test_valid_sources_return_success(self):
        identifier = "CVE-2099-00001"
        score = {"source_url": "api", "epss_percent": 20.0, "percentile_percent": 30.0,
                 "score_date": "2099-08-10", "error": None}
        catalog = {"released": "2099-08-10", "index": {identifier: {"dateAdded": "2099-08-01"}}}
        with mock.patch.object(MODULE, "query_ep_first", return_value=({identifier: score}, {})), \
             mock.patch.object(MODULE, "query_kev", return_value=(catalog, None)):
            result, code = MODULE.lookup([identifier])
        self.assertEqual(code, 0)
        self.assertEqual(result["results"][0]["kev"]["listed"], True)
        self.assertEqual(result["results"][0]["kev"]["dateAdded"], "2099-08-01")

    def test_unknown_kev_and_missing_epss_return_partial_status(self):
        with mock.patch.dict(MODULE.os.environ, {"MYWAY_EPSS_MIRROR": "1"}), \
             mock.patch.object(MODULE, "query_ep_first", return_value=({}, {"CVE-2099-00001": "row_invalid"})), \
             mock.patch.object(MODULE, "query_kev", return_value=(None, "catalog_unavailable_or_invalid")), \
             mock.patch.object(MODULE, "fetch", side_effect=MODULE.urllib.error.HTTPError("test", 404, "missing", {}, None)):
            result, code = MODULE.lookup(["CVE-2099-00001"])
        self.assertEqual(code, 1)
        self.assertIsNone(result["results"][0]["kev"]["listed"])
        self.assertEqual(result["results"][0]["epss"]["error"], "backup_http_404")
        self.assertEqual(result["results"][0]["epss"]["api_error"], "row_invalid")

    def test_expired_budget_keeps_partial_data_unknown_and_skips_requests(self):
        identifier = "CVE-2099-00001"
        with mock.patch.object(MODULE.time, "monotonic", side_effect=[0.0, 2.0, 2.0, 2.0]), \
             mock.patch.object(MODULE, "fetch", side_effect=AssertionError("network called")):
            result, code = MODULE.lookup([identifier], max_seconds=1)
        self.assertEqual(code, 1)
        self.assertEqual(result["results"][0]["epss"]["error"], "budget_exhausted")
        self.assertIsNone(result["results"][0]["epss"]["epss_percent"])
        self.assertIsNone(result["results"][0]["kev"]["listed"])
        self.assertEqual(result["kev_error"], "budget_exhausted")

    def test_request_timeout_uses_remaining_budget(self):
        with mock.patch.object(MODULE.time, "monotonic", return_value=9.0):
            self.assertEqual(MODULE.request_timeout(10.0, 20), 1.0)
            with self.assertRaises(TimeoutError):
                MODULE.request_timeout(9.0, 20)

    def test_batch_budget_stops_further_calls_and_preserves_all_rows(self):
        ids = [f"CVE-2099-{number:05d}" for number in range(101)]
        clock = [0.0]
        def slow_fetch(*args, **kwargs):
            clock[0] = 2.0
            return json.dumps({"data": []})
        # 보조 자료를 켠 경로: 예산이 끝난 뒤의 보조 조회도 요청 없이 budget_exhausted로 남는다.
        with mock.patch.dict(MODULE.os.environ, {"MYWAY_EPSS_MIRROR": "1"}), \
             mock.patch.object(MODULE.time, "monotonic", side_effect=lambda: clock[0]), \
             mock.patch.object(MODULE, "fetch", side_effect=slow_fetch) as fetch:
            result, code = MODULE.lookup(ids, max_seconds=1)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(code, 1)
        self.assertEqual(len(result["results"]), 101)
        self.assertTrue(all(row["epss"]["error"] == "budget_exhausted" for row in result["results"]))
        self.assertTrue(all(row["kev"]["listed"] is None for row in result["results"]))
        # 기본(보조 자료 끔): 요청은 여전히 한 번이고, 각 행은 API가 남긴 오류를 그대로 가진다.
        clock[0] = 0.0
        environ = {key: value for key, value in MODULE.os.environ.items() if key != "MYWAY_EPSS_MIRROR"}
        with mock.patch.dict(MODULE.os.environ, environ, clear=True), \
             mock.patch.object(MODULE.time, "monotonic", side_effect=lambda: clock[0]), \
             mock.patch.object(MODULE, "fetch", side_effect=slow_fetch) as fetch:
            result, code = MODULE.lookup(ids, max_seconds=1)
        self.assertEqual((fetch.call_count, code, len(result["results"])), (1, 1, 101))
        errors = [row["epss"]["error"] for row in result["results"]]
        self.assertEqual(errors[:100], ["row_missing_or_ambiguous"] * 100)
        self.assertEqual(errors[100], "budget_exhausted")
        self.assertTrue(all(row["epss"]["epss_percent"] is None for row in result["results"]))


if __name__ == "__main__":
    unittest.main()
