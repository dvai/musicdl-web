from types import MethodType
import unittest

from musicdl.modules.sources.base import BaseMusicClient


class FakeResponse:
    status_code = 200

    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self):
        self.headers = {}
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(("get", url, kwargs))
        return FakeResponse()

    def post(self, url, **kwargs):
        self.calls.append(("post", url, kwargs))
        return FakeResponse()


class DownloadSessionIsolationTest(unittest.TestCase):
    def test_request_uses_the_session_returned_by_initsession(self):
        """A concurrent request must not use a session replaced by another thread."""
        for method in ("get", "post"):
            with self.subTest(method=method):
                client = BaseMusicClient.__new__(BaseMusicClient)
                request_session = FakeSession()
                overwritten_session = FakeSession()
                client.session = overwritten_session
                client.maintain_session = False
                client.default_cookies = {}
                client.enable_curl_cffi = False
                client.random_update_ua = False
                client.max_retries = 1
                client.disable_print = True
                client.source = "TestMusicClient"
                client._autosetproxies = MethodType(lambda self: {}, client)

                def init_session(self):
                    # Model another worker replacing the shared attribute immediately after
                    # this request has created its own session.
                    self.session = overwritten_session
                    return request_session

                client._initsession = MethodType(init_session, client)

                response = getattr(client, method)("https://example.test/audio")

                self.assertEqual(response.status_code, 200)
                self.assertEqual([call[0] for call in request_session.calls], [method])
                self.assertEqual(overwritten_session.calls, [])


if __name__ == "__main__":
    unittest.main()
