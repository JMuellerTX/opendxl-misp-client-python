"""
Unit tests for the MISP DXL client (no broker or dxlmispservice required):
the DXL client is replaced by a fake that records requests and returns canned
responses.
"""

import json
import unittest

from dxlclient.message import ErrorResponse, Request, Response
from dxlmispclient import MispClient


class FakeDxlClient(object):
    """Fake DxlClient answering every request with the configured payload"""

    def __init__(self, response_payload=b'{"result": "ok"}',
                 error_message=None):
        self.response_payload = response_payload
        self.error_message = error_message
        self.requests = []

    def sync_request(self, request, timeout=None): # pylint: disable=unused-argument
        self.requests.append(request)
        if self.error_message is not None:
            return ErrorResponse(request, error_code=1,
                                 error_message=self.error_message)
        response = Response(request)
        response.payload = self.response_payload
        return response

    @property
    def last_request(self):
        return self.requests[-1]

    @property
    def last_payload(self):
        return json.loads(self.last_request.payload.decode("utf-8"))


class MispClientTest(unittest.TestCase):

    def setUp(self):
        self.dxl_client = FakeDxlClient()
        self.client = MispClient(self.dxl_client)

    def test_new_event(self):
        result = self.client.new_event("test event", distribution=3)
        self.assertEqual({"result": "ok"}, result)
        self.assertIsInstance(self.dxl_client.last_request, Request)
        self.assertEqual(
            "/opendxl-misp/service/misp-api/new_event",
            self.dxl_client.last_request.destination_topic)
        self.assertEqual(
            {"info": "test event", "distribution": 3},
            self.dxl_client.last_payload)

    def test_add_named_attribute(self):
        self.client.add_named_attribute("42", "comment", "hello", to_ids=False)
        self.assertEqual(
            "/opendxl-misp/service/misp-api/add_named_attribute",
            self.dxl_client.last_request.destination_topic)
        self.assertEqual(
            {"event": "42", "type_value": "comment", "value": "hello",
             "to_ids": False},
            self.dxl_client.last_payload)

    def test_sighting(self):
        self.client.sighting(uuid="u-1", type="0", source="sensor")
        self.assertEqual(
            "/opendxl-misp/service/misp-api/sighting",
            self.dxl_client.last_request.destination_topic)
        self.assertEqual(
            {"uuid": "u-1", "id": None, "type": "0", "source": "sensor"},
            self.dxl_client.last_payload)

    def test_search_with_unique_id(self):
        client = MispClient(self.dxl_client, misp_service_unique_id="misp1")
        client.search(eventid="123")
        self.assertEqual(
            "/opendxl-misp/service/misp-api/misp1/search",
            self.dxl_client.last_request.destination_topic)
        self.assertEqual({"eventid": "123"}, self.dxl_client.last_payload)

    def test_tag(self):
        self.client.tag("u-1", "tlp:amber")
        self.assertEqual(
            "/opendxl-misp/service/misp-api/tag",
            self.dxl_client.last_request.destination_topic)
        self.assertEqual({"uuid": "u-1", "tag": "tlp:amber"},
                         self.dxl_client.last_payload)

    def test_error_response_raises(self):
        self.dxl_client.error_message = "auth failed"
        with self.assertRaises(Exception) as context:
            self.client.search(eventid="1")
        self.assertIn("auth failed", str(context.exception))

    def test_invalid_json_response_raises_value_error(self):
        for payload in (b"", b"not-json", b"null"):
            self.dxl_client.response_payload = payload
            with self.assertRaises(ValueError):
                self.client.search(eventid="1")
