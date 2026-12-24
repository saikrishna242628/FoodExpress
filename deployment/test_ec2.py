"""Offline smoke tests against the ZIP, never an installed site or live AWS."""

from pathlib import Path
from unittest.mock import MagicMock, patch
import json
import os
import sys
import tempfile
import unittest
import zipfile

from boto3.dynamodb.types import TypeDeserializer

PROJECT = Path(__file__).resolve().parents[1]


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        with zipfile.ZipFile(PROJECT / "FoodExpress-EC2.zip") as z:
            names = z.namelist()
            if z.testzip() or any(
                ".." in n.split("/") or "\\" in n or n.startswith("/") for n in names
            ):
                raise ValueError("Invalid archive")
            cls.names = names
            z.extractall(cls.root)
        cls.folder = cls.root / "deployment/ec2"
        sys.path[:0] = [str(cls.folder), str(cls.root / "backend")]
        cls.env = cls.enterClassContext(patch.dict(os.environ, clear=True))
        cls.socket = cls.enterClassContext(
            patch(
                "socket.socket.connect", side_effect=AssertionError("Network blocked")
            )
        )
        cls.http = cls.enterClassContext(
            patch(
                "botocore.httpsession.URLLib3Session.send",
                side_effect=AssertionError("AWS blocked"),
            )
        )
        cls.addClassCleanup(cls.socket.assert_not_called)
        cls.addClassCleanup(cls.http.assert_not_called)
        import release

        cls.r = release
        for name, path in dict(
            CONFIG=cls.root / "etc",
            ENV=cls.root / "etc/env",
            UNIT=cls.root / "systemd",
            SITE=cls.root / "site",
            HTTP=cls.root / "http",
            LIVE=cls.root / "live",
        ).items():
            cls.enterClassContext(patch.object(release, name, path))
        release.CONFIG.mkdir()
        for cert in ("localhost.key", "localhost.crt"):
            (release.CONFIG / cert).touch()
        cls.enterClassContext(patch("os.fchmod", create=True))
        release.initialize()
        for line in release.ENV.read_text().splitlines():
            if line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ[k] = v
        cls.origin = os.environ["FOODEXPRESS_ORIGIN"]
        os.environ["FOODEXPRESS_PUBLIC_IP"] = "16.113.193.181"
        # Even an accidentally present dotenv file must not select laptop credentials.
        accidental = cls.root / "backend/.env"
        accidental.write_text("AWS_PROFILE=untrusted\n")
        try:
            with patch(
                "dotenv.load_dotenv", side_effect=AssertionError("production dotenv")
            ):
                import verify
        finally:
            accidental.unlink()
        cls.v = verify
        cls.app = verify.app

    def setUp(self):
        self.aws = self.enterContext(patch("boto3.Session"))
        self.session = self.aws.return_value
        self.session.get_credentials.return_value.method = "iam-role"
        self.identity = self.session.client.return_value.get_caller_identity
        self.identity.return_value = {
            "Account": self.v.ACCOUNT,
            "Arn": f"arn:aws:sts::{self.v.ACCOUNT}:assumed-role/{self.v.ROLE}/test",
        }
        self.client = self.app.test_client()

    def test_manifest_scope(self):
        self.assertEqual(
            {n.split("/")[0] for n in self.names}, {"backend", "frontend", "deployment"}
        )
        self.assertFalse(
            any(
                part in n.lower()
                for n in self.names
                for part in (
                    "/.env",
                    ".pem",
                    ".sqlite",
                    ".db",
                    "__pycache__",
                    "/tests/",
                    "node_modules",
                    ".venv",
                    "preview",
                    "seed_food",
                    "manage_sms",
                    "run_cloud",
                    ".log",
                )
            )
        )
        self.r.bundle.checked(self.root)
        for n in self.names:
            if n.endswith(".sh"):
                self.assertNotIn(b"\r", (self.root / n).read_bytes())

    def test_cookies_csrf_and_origin(self):
        origin = self.origin
        client = self.client
        self.assertEqual(
            client.get("/api/health", base_url="https://other.example").status_code, 400
        )
        self.assertEqual(
            client.get("/api/health", base_url="http://localhost:8443").status_code, 400
        )
        self.assertEqual(
            client.get(
                "/api/health",
                headers={"Host": "localhost:8443", "X-Forwarded-Proto": "https"},
            ).status_code,
            200,
        )
        response = client.get("/api/auth/csrf", base_url=origin)
        token = response.json["data"]["csrf_token"]
        cookie = response.headers["Set-Cookie"]
        for flag in (
            "Secure",
            "__Host-foodexpress",
            "HttpOnly",
            "SameSite=Lax",
            "Path=/",
        ):
            self.assertIn(flag, cookie)
        self.assertNotIn("Domain=", cookie)
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)
        for headers, code in [
            ({}, 403),
            ({"Origin": "https://other.example", "X-CSRF-Token": token}, 403),
            (
                {
                    "Origin": origin,
                    "X-CSRF-Token": token,
                    "Sec-Fetch-Site": "cross-site",
                },
                403,
            ),
            ({"Origin": origin, "X-CSRF-Token": token}, 401),
        ]:
            self.assertEqual(
                client.post(
                    "/api/orders", base_url=origin, headers=headers, json={}
                ).status_code,
                code,
            )
        self.aws.assert_not_called()

    def test_ip_tunnel_isolation(self):
        public = "https://16.113.193.181"
        for base, other in ((public, self.origin), (self.origin, public)):
            response = self.client.get("/api/auth/csrf", base_url=base)
            self.assertEqual(response.status_code, 200)
            cookie = response.headers["Set-Cookie"]
            for flag in ("Secure", "HttpOnly", "SameSite=Lax", "__Host-foodexpress="):
                self.assertIn(flag, cookie)
            self.assertNotIn("Domain=", cookie)
            token = response.json["data"]["csrf_token"]
            for origin, expected in ((other, 403), (base, 401)):
                result = self.client.post(
                    "/api/orders",
                    base_url=base,
                    headers={"Origin": origin, "X-CSRF-Token": token},
                    json={},
                )
                self.assertEqual(result.status_code, expected)
        for wrong in (
            "http://16.113.193.181",
            "https://16.113.193.182",
            public + ":8443",
        ):
            self.assertEqual(
                self.client.get("/api/health", base_url=wrong).status_code, 400
            )
        self.aws.assert_not_called()

    def test_ip_disabled_without_opt_in(self):
        import runpy

        with patch.dict(os.environ, FOODEXPRESS_PUBLIC_IP=""):
            config = runpy.run_path(str(self.root / "backend/config.py"))["Config"]
            self.assertEqual(config.TRUSTED_HOSTS, ["localhost"])
            self.assertIsNone(config.PUBLIC_IP_ORIGIN)

    def test_exact_public_https_host(self):
        with patch.dict(
            self.app.config,
            FOODEXPRESS_ORIGIN="https://food.example.org",
            TRUSTED_HOSTS=["food.example.org"],
        ):
            for origin, status in [
                ("https://food.example.org", 200),
                ("https://food.example.org:8443", 400),
                ("https://localhost:8443", 400),
            ]:
                with self.client.get("/", base_url=origin) as response:
                    self.assertEqual(response.status_code, status)

    def test_serving_assets_and_menu(self):
        for n in self.names:
            if n.startswith("frontend/"):
                res = self.client.get("/static/" + n[9:], base_url=self.origin)
                try:
                    self.assertEqual(res.status_code, 200, n)
                    self.assertEqual(res.data, (self.root / n).read_bytes())
                finally:
                    res.close()
        photos = json.loads((self.root / "backend/photos.json").read_bytes())
        self.assertEqual(len(photos), 60)
        for photo in photos.values():
            self.assertIn("frontend/assets/images/" + photo, self.names)

    def test_role_and_dynamodb_and_index(self):
        resource = self.session.resource.return_value
        client = resource.meta.client
        client.meta.endpoint_url = "https://dynamodb.ap-south-2.amazonaws.com"

        def describe(TableName):
            key = self.v.TABLE_KEYS[TableName]
            info = dict(
                TableStatus="ACTIVE",
                KeySchema=[dict(AttributeName=key, KeyType="HASH")],
                AttributeDefinitions=[dict(AttributeName=key, AttributeType="S")],
            )
            if TableName == "Orders":
                info["AttributeDefinitions"] += [
                    dict(AttributeName=n, AttributeType="S")
                    for n in ("user_id", "created_at")
                ]
                info["GlobalSecondaryIndexes"] = [
                    dict(
                        IndexName="UserOrdersIndex",
                        IndexStatus="ACTIVE",
                        Projection=dict(ProjectionType="ALL"),
                        KeySchema=[
                            dict(AttributeName="user_id", KeyType="HASH"),
                            dict(AttributeName="created_at", KeyType="RANGE"),
                        ],
                    )
                ]
            return {"Table": info}

        client.describe_table.side_effect = describe
        data = json.loads((PROJECT / "deployment/data/food_items.json").read_bytes())
        decode = TypeDeserializer().deserialize
        resource.Table.return_value.scan.return_value = {
            "Items": [{k: decode(v) for k, v in dish.items()} for dish in data]
        }
        self.v.validate()
        self.assertEqual(client.describe_table.call_count, 3)
        self.assertEqual(
            resource.Table.return_value.query.call_args.kwargs["IndexName"],
            "UserOrdersIndex",
        )
        self.session.client.return_value.publish.assert_not_called()
        self.assertTrue(all(call.kwargs == {} for call in self.aws.call_args_list))
        with self.assertRaises(RuntimeError):
            self.v.guard(MagicMock(**{"name": "TransactWriteItems"}))

    def test_untrusted_aws_identity(self):
        self.identity.return_value["Arn"] = (
            "arn:aws:sts::000000000000:assumed-role/other/test"
        )
        with self.assertRaisesRegex(RuntimeError, "FoodExpress-EC2-Role"):
            self.v.role()
        self.session.get_credentials.return_value.method = "shared-credentials-file"
        with self.assertRaisesRegex(RuntimeError, "instance-role"):
            self.v.role()

    def test_environment_preservation_and_rejection(self):
        env = self.r.ENV.read_bytes()
        template = (self.folder / "production.env.example").read_bytes()
        self.r.initialize()
        self.assertEqual(env, self.r.ENV.read_bytes())
        self.assertNotEqual(env, template)
        for bad in (
            template,
            env.replace(b"SMS_ENABLED=false", b"SMS_ENABLED=true"),
            env.replace(b"USE_LOCAL_DYNAMODB=false", b"USE_LOCAL_DYNAMODB=true"),
            env + b"AWS_PROFILE=laptop\n",
            env.replace(b"FLASK_DEBUG=false", b"FLASK_DEBUG=true"),
        ):
            with self.assertRaises(ValueError):
                self.r.settings(bad, template)

    def test_activate_https_rollback_and_failed_health(self):
        r = self.r
        original = r.ENV.read_bytes()
        host = "shop.example.org"
        folder = r.LIVE / host
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("fullchain.pem", "privkey.pem"):
            (folder / name).touch()
        with patch.object(r, "link") as swap, patch.object(r, "run"), patch.object(
            r, "wait_for_app"
        ) as healthy:
            r.activate(self.root, self.root)
            self.assertIn("listen 127.0.0.1:8443 ssl", r.SITE.read_text())
            self.assertFalse(r.HTTP.exists())
            r.activate(self.root, self.root, acme=host)
            self.assertIn("return 404", r.HTTP.read_text())
            r.activate(self.root, self.root, https=host)
            self.assertIn("listen 443 ssl", r.SITE.read_text())
            self.assertIn("return 301 https://shop.example.org", r.HTTP.read_text())
            expected = original.replace(
                self.origin.encode(), b"https://shop.example.org"
            )
            self.assertEqual(r.ENV.read_bytes(), expected)
            healthy.side_effect = RuntimeError("Failed probe")
            prev = self.root / "prior"
            with self.assertRaisesRegex(RuntimeError, "Failed probe"):
                r.activate(self.root, prev)
            swap.assert_called_with(r.CURRENT, prev)
            self.assertEqual(r.ENV.read_bytes(), expected)
        r.ENV.write_bytes(original)
        for invalid in ("a/b", "bad.example;", "localhost", "shop.example:443"):
            with self.assertRaises(ValueError):
                r.domain(invalid)


if __name__ == "__main__":
    unittest.main()
