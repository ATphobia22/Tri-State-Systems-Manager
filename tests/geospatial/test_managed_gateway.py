import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[2] / 'integrations/managed_gateway.py'
TEST_FOLDER_ID = 'tsmTestFolder_123456789'


class GatewayTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('managed_gateway', PATH)
        self.gateway = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.gateway)

    def test_missing_credentials_or_folder_id_blocks_network(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(self.gateway, 'read_json') as read:
            with self.assertRaises(self.gateway.GatewayError):
                self.gateway.snapshot()
            read.assert_not_called()

    def test_snapshot_checks_provider_identity_without_returning_private_id(self):
        environment = {
            'TSM_GITHUB_TOKEN': 'github-test',
            'TSM_DRIVE_TOKEN': 'drive-test',
            'TSM_DRIVE_FOLDER_ID': TEST_FOLDER_ID,
        }
        with patch.dict(os.environ, environment, clear=True):
            with patch.object(self.gateway, 'read_json', side_effect=[
                {'sha': 'a' * 40, 'secret': 'never'},
                {'id': TEST_FOLDER_ID, 'mimeType': 'application/vnd.google-apps.folder', 'name': 'private'},
            ]) as read:
                result = self.gateway.snapshot()
                self.assertEqual(result['main_sha'], 'a' * 40)
                self.assertIs(result['folder_verified'], True)
                self.assertNotIn(TEST_FOLDER_ID, json.dumps(result))
                self.assertNotIn('never', json.dumps(result))
                self.assertNotIn('private', json.dumps(result))
                self.assertEqual(read.call_count, 2)
            with patch.object(self.gateway, 'read_json', side_effect=[
                {'sha': 'a' * 40},
                {'id': 'wrong', 'mimeType': 'application/vnd.google-apps.folder'},
            ]):
                with self.assertRaises(self.gateway.GatewayError):
                    self.gateway.snapshot()

    def test_invalid_folder_id_blocks_network(self):
        environment = {
            'TSM_GITHUB_TOKEN': 'github-test',
            'TSM_DRIVE_TOKEN': 'drive-test',
            'TSM_DRIVE_FOLDER_ID': '../external/path',
        }
        with patch.dict(os.environ, environment, clear=True), patch.object(self.gateway, 'read_json') as read:
            with self.assertRaises(self.gateway.GatewayError):
                self.gateway.snapshot()
            read.assert_not_called()

    def test_provider_redirect_is_rejected(self):
        with self.assertRaises(self.gateway.GatewayError):
            self.gateway.NoRedirect().redirect_request(None, None, 302, 'redirect', {}, 'https://example.com')

    def test_provider_endpoint_is_allowlisted(self):
        with self.assertRaises(self.gateway.GatewayError):
            self.gateway.read_json('https://example.com/collect', 'token')

    def test_no_token_is_returned_in_errors(self):
        with patch.object(self.gateway, 'build_opener', side_effect=OSError('secret-token')):
            with self.assertRaises(self.gateway.GatewayError) as error:
                self.gateway.read_json(self.gateway.GITHUB_URL, 'secret-token')
            self.assertNotIn('secret-token', str(error.exception))


if __name__ == '__main__':
    unittest.main()
