import json
import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

AWS_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if AWS_SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, AWS_SCRIPTS_DIR)

if "cfnresponse" not in sys.modules:
    cfnresponse_stub = types.ModuleType("cfnresponse")
    cfnresponse_stub.SUCCESS = "SUCCESS"
    cfnresponse_stub.FAILED = "FAILED"
    cfnresponse_stub.send = MagicMock()
    sys.modules["cfnresponse"] = cfnresponse_stub

if "urllib3" not in sys.modules:
    urllib3_stub = types.ModuleType("urllib3")
    urllib3_stub.PoolManager = MagicMock()
    sys.modules["urllib3"] = urllib3_stub

import phonehome  # noqa: E402

SENTINEL = "nuon-shared-tpl-sentinel-install-id"


class TestPhonehome(unittest.TestCase):
    def setUp(self):
        phonehome.cfnresponse.send.reset_mock()
        self.mock_http = MagicMock()
        self.mock_http.request.return_value = types.SimpleNamespace(status=200, data=b"ok")
        phonehome.http = self.mock_http

    def test_resolve_install_keys_replaces_sentinel_in_nested_dict_keys_only(self):
        data = {
            "custom_role_arns": {
                f"{SENTINEL}-admin": f"arn:aws:iam::123:role/{SENTINEL}-admin",
            },
            "break_glass_role_arns": {
                f"bg-{SENTINEL}": f"val-{SENTINEL}",
            },
            "named_policy_arns": {
                SENTINEL: f"arn:aws:iam::123:policy/{SENTINEL}",
            },
            "nested_list": [
                {f"{SENTINEL}-item": f"keep-{SENTINEL}"},
                "plain-string",
            ],
        }

        result = phonehome.resolve_install_keys(data, "inst-123")

        self.assertEqual(
            result,
            {
                "custom_role_arns": {
                    "inst-123-admin": f"arn:aws:iam::123:role/{SENTINEL}-admin",
                },
                "break_glass_role_arns": {
                    "bg-inst-123": f"val-{SENTINEL}",
                },
                "named_policy_arns": {
                    "inst-123": f"arn:aws:iam::123:policy/{SENTINEL}",
                },
                "nested_list": [
                    {"inst-123-item": f"keep-{SENTINEL}"},
                    "plain-string",
                ],
            },
        )

    def test_lambda_handler_replaces_keys_when_nuon_install_id_set(self):
        event = {
            "RequestType": "Create",
            "ResourceProperties": {
                "url": "https://example.com/phonehome",
                "custom_role_arns": {f"{SENTINEL}-role": "arn:role"},
                "break_glass_role_arns": {f"{SENTINEL}-bg": "arn:bg"},
                "named_policy_arns": {f"{SENTINEL}-pol": f"arn:{SENTINEL}"},
            },
        }
        with patch.dict(os.environ, {"NUON_INSTALL_ID": "inst-xyz"}, clear=False):
            os.environ.pop("NUON_PHONE_HOME_SECRET_ARN", None)
            phonehome.lambda_handler(event, None)

        self.mock_http.request.assert_called_once()
        _, kwargs = self.mock_http.request.call_args
        sent = json.loads(kwargs["body"].decode("utf-8"))
        self.assertEqual(sent["custom_role_arns"], {"inst-xyz-role": "arn:role"})
        self.assertEqual(sent["break_glass_role_arns"], {"inst-xyz-bg": "arn:bg"})
        self.assertEqual(sent["named_policy_arns"], {"inst-xyz-pol": f"arn:{SENTINEL}"})

    def test_lambda_handler_leaves_keys_unchanged_when_nuon_install_id_not_set(self):
        event = {
            "RequestType": "Create",
            "ResourceProperties": {
                "url": "https://example.com/phonehome",
                "custom_role_arns": {f"{SENTINEL}-role": "arn:role"},
                "break_glass_role_arns": {f"{SENTINEL}-bg": "arn:bg"},
                "named_policy_arns": {f"{SENTINEL}-pol": "arn:pol"},
            },
        }
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NUON_INSTALL_ID", None)
            os.environ.pop("NUON_PHONE_HOME_SECRET_ARN", None)
            phonehome.lambda_handler(event, None)

        self.mock_http.request.assert_called_once()
        _, kwargs = self.mock_http.request.call_args
        sent = json.loads(kwargs["body"].decode("utf-8"))
        self.assertEqual(sent["custom_role_arns"], {f"{SENTINEL}-role": "arn:role"})
        self.assertEqual(sent["break_glass_role_arns"], {f"{SENTINEL}-bg": "arn:bg"})
        self.assertEqual(sent["named_policy_arns"], {f"{SENTINEL}-pol": "arn:pol"})

    def test_phonehome_size_within_cfn_limit(self):
        phonehome_path = os.path.join(AWS_SCRIPTS_DIR, "phonehome.py")
        with open(phonehome_path, "rb") as f:
            size = len(f.read())
        self.assertLessEqual(size, 4096)


if __name__ == "__main__":
    unittest.main()
