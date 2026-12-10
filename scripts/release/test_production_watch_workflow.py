"""Keep live-main monitoring separate from pull-request contract checks."""
from pathlib import Path
import subprocess
import unittest

import yaml

from production_watch_gate import evaluate_production_watch

WORKFLOW = Path(__file__).resolve().parents[2] / '.github/workflows/production-verification-watch.yml'


class ProductionWatchWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = yaml.load(WORKFLOW.read_text(encoding='utf-8'), Loader=yaml.BaseLoader)
        cls.jobs = cls.workflow['jobs']

    def test_candidate_validation_does_not_require_current_main_to_be_green(self):
        self.assertEqual(self.jobs['verify']['if'], "github.event_name != 'pull_request'")
        candidate = self.jobs['validate-candidate']
        self.assertEqual(candidate['if'], "github.event_name == 'pull_request'")
        self.assertNotIn('GH_TOKEN', candidate.get('env', {}))
        self.assertIn('scripts/release/test_production_watch_workflow.py', candidate['steps'][-1]['run'])

    def test_live_monitor_checks_exact_main_workflows_checks_and_publication(self):
        self.assertEqual(self.workflow['on']['schedule'], [{'cron': '7,27,47 * * * *'}])
        self.assertIn('workflow_dispatch', self.workflow['on'])
        steps = {step.get('name'): step for step in self.jobs['verify']['steps']}
        self.assertIn('Snapshot exact-main CI and open PRs', steps)
        self.assertIn('Independently probe anonymous publication', steps)
        snapshot = steps['Snapshot exact-main CI and open PRs']['run']
        self.assertIn('check_suite_id,run_started_at', snapshot)
        self.assertIn('filter=all', snapshot)
        self.assertIn('check_suite_id:', snapshot)
        self.assertNotIn('run_id:', snapshot)
        final = steps['Surface incomplete exact-main CI or publication evidence']['run']
        for marker in ('production_watch_gate.py', 'main-workflows.json', 'main-checks.json',
                       'publication-proof.json', 'gate-evaluation.json'):
            self.assertIn(marker, final)
        self.assertNotIn('continue-on-error', steps['Surface incomplete exact-main CI or publication evidence'])

    def test_verification_receipt_upload_runs_after_gate_evaluation_even_on_failure(self):
        names = [step.get('name') for step in self.jobs['verify']['steps']]
        self.assertLess(
            names.index('Surface incomplete exact-main CI or publication evidence'),
            names.index('Preserve verification receipt'),
        )
        upload = self.jobs['verify']['steps'][names.index('Preserve verification receipt')]
        self.assertEqual(upload.get('if'), 'always()')

    def test_failed_exact_main_job_logs_are_captured_after_gate_evaluation(self):
        steps = {step.get('name'): step for step in self.jobs['verify']['steps']}
        names = [step.get('name') for step in self.jobs['verify']['steps']]
        capture = steps['Capture failed exact-main job logs']
        self.assertEqual(capture.get('if'), 'always()')
        self.assertLess(names.index('Capture failed exact-main job logs'), names.index('Preserve verification receipt'))
        script = capture['run']
        for marker in ('main-workflows.json', 'main-checks.json', 'gh run view', '--log-failed',
                       'GITHUB_REPOSITORY', '1048576'):
            self.assertIn(marker, script)
        self.assertIn('suite_to_run', script)
        self.assertIn('check_suite_id', script)
        self.assertIn('from_entries', script)
        self.assertNotIn('index($check.run_id)', script)

    def test_pr_checks_are_triggered_by_all_monitor_contract_files(self):
        paths = self.workflow['on']['pull_request']['paths']
        self.assertIn('.github/workflows/production-verification-watch.yml', paths)
        self.assertIn('scripts/release/test_production_watch_workflow.py', paths)
        self.assertIn('scripts/release/production_watch_gate.py', paths)

    def test_all_22_release_and_cec_gates_remain_unverified_until_reviewed(self):
        steps = {step.get('name'): step for step in self.jobs['verify']['steps']}
        gate_step = steps['Record all 22 release and CE-C DoD gates']['run']
        ledger = gate_step.split("<<'EOF'\n", 1)[1].split("\nEOF", 1)[0]
        rows = [line for line in ledger.splitlines() if line.strip()]
        self.assertEqual(len(rows), 22)
        self.assertEqual([line[:2] for line in rows], [f'{index:02d}' for index in range(1, 23)])
        expected = [
            'Authoritative acquisition and checksums',
            'Cross-state CRS and vertical datum',
            'Terrain and bathymetry',
            'Building inventory and geometry',
            'Semantic identities and relationships',
            'Historical and live observations',
            'Non-destructive earthwork',
            'Hydraulic and geotechnical benchmarks',
            'Infrastructure topology and uncertainty',
            '3D Tiles and GLB integrity',
            'Headed cinematic navigation',
            'Anonymous public access',
            'Windows 11 offline Shipping',
            'Independent CI and deployment',
            'Human engineering review and regulatory screening',
            'Geodetic and datum lock',
            '3D photorealism and LoD',
            '4D continuity',
            'Hydraulic and civil accuracy',
            'Cryptographic provenance',
            'Review-ready reporting',
            'Air-gap portability',
        ]
        for gate in expected:
            with self.subTest(gate=gate):
                self.assertTrue(any(gate in row for row in rows))
        self.assertIn('Every row is UNVERIFIED', gate_step)
        self.assertIn('never certifies engineering or regulatory acceptance', gate_step)

    def test_inline_shell_programs_parse(self):
        for name, job in self.jobs.items():
            for step in job['steps']:
                if 'run' in step:
                    with self.subTest(job=name, step=step.get('name')):
                        result = subprocess.run(['bash', '-n'], input=step['run'], text=True, capture_output=True)
                        self.assertEqual(result.returncode, 0, result.stderr)


class ProductionWatchGateTests(unittest.TestCase):
    def setUp(self):
        self.sha = 'a' * 40
        self.snapshot = {'mainSha': self.sha}
        self.workflows = [
            {
                'id': 1,
                'name': 'Tri-State Systems Manager CI Pipeline',
                'head_sha': self.sha,
                'status': 'completed',
                'conclusion': 'success',
                'event': 'push',
                'check_suite_id': 101,
                'run_started_at': '2026-11-28T10:00:00Z',
            },
            {
                'id': 2,
                'name': 'TSM Production Build & Pages Deploy',
                'head_sha': self.sha,
                'status': 'completed',
                'conclusion': 'success',
                'event': 'push',
                'check_suite_id': 102,
                'run_started_at': '2026-11-28T10:00:00Z',
            },
        ]
        self.checks = [
            {
                'name': 'unit-tests',
                'head_sha': self.sha,
                'status': 'completed',
                'conclusion': 'success',
                'check_suite_id': 101,
                'run_id': 1,
                'started_at': '2026-11-28T10:00:01Z',
            },
            {
                'name': 'deploy',
                'head_sha': self.sha,
                'status': 'completed',
                'conclusion': 'success',
                'check_suite_id': 102,
                'run_id': 2,
                'started_at': '2026-11-28T10:00:01Z',
            },
            {
                'name': 'cancelled-pr-run',
                'head_sha': self.sha,
                'status': 'completed',
                'conclusion': 'cancelled',
                'check_suite_id': 999,
                'run_id': 999,
                'started_at': '2026-11-28T10:00:01Z',
            },
        ]
        self.routes = [
            'root HTTP_REACHABLE',
            'atlas HTTP_REACHABLE',
            'cesium HTTP_REACHABLE',
        ]
        self.proof = {
            'gitSha': self.sha,
            'status': 'REMOTE_SAMPLES_MATCH_BUILD',
            'receiptSha256': 'b' * 64,
            'sampledFileCount': 3,
            'manifestedFileCount': 14040,
            'regulatoryAcceptance': False,
            'surveyAccuracyVerified': False,
        }

    def evaluate(self, **overrides):
        values = {
            'snapshot': self.snapshot,
            'workflows': self.workflows,
            'checks': self.checks,
            'public_probe_lines': self.routes,
            'publication_status': 'REMOTE_SAMPLES_MATCH_BUILD',
            'publication_proof': self.proof,
        }
        values.update(overrides)
        return evaluate_production_watch(**values)

    def test_passes_exact_main_and_ignores_cancelled_pr_check_with_same_sha(self):
        result = self.evaluate()
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['exactMainCheckRunCount'], 2)
        self.assertEqual(result['exactMainCheckSuiteCount'], 2)

    def test_correlates_checks_by_exact_suite_when_details_url_has_no_actions_run_id(self):
        checks = [
            dict(item, run_id=None, details_url="https://github.com/ATphobia22/Tri-State-Systems-Manager/runs/123")
            for item in self.checks[:2]
        ]
        result = self.evaluate(checks=checks)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["exactMainCheckRunCount"], 2)

    def test_fails_non_actions_check_failure_in_exact_main_suite(self):
        checks = [dict(item) for item in self.checks]
        checks.append({
            "name": "nonstandard-details-url-failure",
            "head_sha": self.sha,
            "status": "completed",
            "conclusion": "failure",
            "check_suite_id": 101,
            "run_id": None,
            "started_at": "2026-11-28T10:00:02Z",
        })
        result = self.evaluate(checks=checks)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("nonstandard-details-url-failure" in item for item in result["failures"]))

    def test_fails_pending_exact_main_workflow(self):
        workflows = [dict(item) for item in self.workflows]
        workflows[0]['status'] = 'in_progress'
        result = self.evaluate(workflows=workflows)
        self.assertEqual(result['status'], 'FAIL')
        self.assertTrue(any('workflow is not complete' in item for item in result['failures']))

    def test_fails_failed_or_pending_check_in_exact_main_suite(self):
        checks = [dict(item) for item in self.checks]
        checks[0]['conclusion'] = 'failure'
        result = self.evaluate(checks=checks)
        self.assertEqual(result['status'], 'FAIL')
        self.assertTrue(any('check run is not complete and acceptable' in item for item in result['failures']))

    def test_fails_when_exact_main_deployment_is_missing(self):
        workflows = [item for item in self.workflows if item['name'] != 'TSM Production Build & Pages Deploy']
        result = self.evaluate(workflows=workflows)
        self.assertEqual(result['status'], 'FAIL')
        self.assertFalse(result['deploymentVerified'])

    def test_fails_when_publication_receipt_or_exact_main_match_is_missing(self):
        result = self.evaluate(publication_status='BUILD_RECEIPT_UNAVAILABLE')
        self.assertEqual(result['status'], 'FAIL')
        self.assertTrue(any('publication status is not' in item for item in result['failures']))

    def test_fails_when_any_public_route_is_unreachable_or_absent(self):
        result = self.evaluate(public_probe_lines=['root HTTP_REACHABLE', 'atlas HTTP_PROBE_FAILED'])
        self.assertEqual(result['status'], 'FAIL')
        self.assertTrue(any('cesium' in item for item in result['failures']))

    def test_fails_if_publication_proof_promotes_regulatory_acceptance(self):
        proof = dict(self.proof, regulatoryAcceptance=True)
        result = self.evaluate(publication_proof=proof)
        self.assertEqual(result['status'], 'FAIL')
        self.assertTrue(any('regulatoryAcceptance=false' in item for item in result['failures']))

    def test_fails_if_check_suite_has_no_check_run(self):
        checks = [self.checks[0], self.checks[2]]
        result = self.evaluate(checks=checks)
        self.assertEqual(result['status'], 'FAIL')
        self.assertTrue(any('suite 102 has no returned check runs' in item for item in result['failures']))

    def test_allows_a_conditionally_skipped_workflow_without_job_check_runs(self):
        workflows = [dict(item) for item in self.workflows]
        workflows[0]['conclusion'] = 'skipped'
        workflows[0]['check_suite_id'] = 103
        workflows[0]['id'] = 3
        checks = [dict(self.checks[1]), dict(self.checks[2])]
        result = self.evaluate(workflows=workflows, checks=checks)
        self.assertEqual(result['status'], 'PASS')

    def test_ignores_failed_earlier_attempt_of_the_same_workflow_run(self):
        checks = [dict(item) for item in self.checks]
        checks.append({
            'name': 'old-attempt-failed',
            'head_sha': self.sha,
            'status': 'completed',
            'conclusion': 'failure',
            'check_suite_id': 101,
            'run_id': 1,
            'started_at': '2026-11-28T09:59:00Z',
        })
        result = self.evaluate(checks=checks)
        self.assertEqual(result['status'], 'PASS')


if __name__ == '__main__':
    unittest.main()
