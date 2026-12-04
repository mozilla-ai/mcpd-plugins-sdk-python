"""Integration tests for example plugins."""

import json
import logging
import sys
from pathlib import Path

import pytest
from google.protobuf.empty_pb2 import Empty

from mcpd_plugins import ConfigurationError
from mcpd_plugins.v1.plugins.plugin_pb2 import FLOW_REQUEST, FLOW_RESPONSE, HTTPRequest

# Add examples to path.
examples_dir = Path(__file__).parent.parent.parent / "examples"
sys.path.insert(0, str(examples_dir))


class TestSimplePlugin:
    """Integration tests for simple_plugin example."""

    @pytest.mark.asyncio
    async def test_simple_plugin_metadata(self, mock_context):
        """Simple plugin should return correct metadata."""
        from simple_plugin.main import SimplePlugin

        plugin = SimplePlugin()
        metadata = await plugin.GetMetadata(Empty(), mock_context)

        assert metadata.name == "simple-plugin"
        assert metadata.version == "1.0.0"
        assert "custom header" in metadata.description.lower()

    @pytest.mark.asyncio
    async def test_simple_plugin_capabilities(self, mock_context):
        """Simple plugin should declare REQUEST flow."""
        from simple_plugin.main import SimplePlugin

        plugin = SimplePlugin()
        capabilities = await plugin.GetCapabilities(Empty(), mock_context)

        assert len(capabilities.flows) == 1
        assert capabilities.flows[0] == FLOW_REQUEST

    @pytest.mark.asyncio
    async def test_simple_plugin_adds_header(self, mock_context):
        """Simple plugin should add X-Simple-Plugin header."""
        from simple_plugin.main import SimplePlugin

        plugin = SimplePlugin()
        request = HTTPRequest(
            method="GET",
            url="https://example.com/test",
            path="/test",
        )
        request.headers["User-Agent"] = "test"

        response = await plugin.HandleRequest(request, mock_context)

        assert getattr(response, "continue") is True
        assert response.request_change.set_headers["X-Simple-Plugin"].values == ["processed"]
        # A change carries only what it changes, so an untouched header is absent from it.
        assert "User-Agent" not in response.request_change.set_headers
        assert not response.request_change.remove_headers
        assert not response.request_change.HasField("body")
        # A host that predates proto v0.1.1 reads the header from modified_request.
        assert response.modified_request.headers["X-Simple-Plugin"] == "processed"
        # That field carries the whole request, so the original headers come with it.
        assert response.modified_request.headers["User-Agent"] == "test"


class TestAuthPlugin:
    """Integration tests for auth_plugin example."""

    @pytest.mark.asyncio
    async def test_auth_plugin_rejects_missing_token(self, mock_context):
        """Auth plugin should reject requests without Authorization header."""
        from auth_plugin.main import AuthPlugin

        plugin = AuthPlugin()
        request = HTTPRequest(
            method="GET",
            url="https://example.com/test",
            path="/test",
        )

        response = await plugin.HandleRequest(request, mock_context)

        assert getattr(response, "continue") is False
        assert response.status_code == 401
        assert response.headers.get("Content-Type") == "application/json"
        assert "WWW-Authenticate" in response.headers
        assert response.headers["WWW-Authenticate"].startswith("Bearer")
        assert b"error" in response.body

    @pytest.mark.asyncio
    async def test_auth_plugin_rejects_invalid_token(self, mock_context):
        """Auth plugin should reject requests with invalid token."""
        from auth_plugin.main import AuthPlugin

        plugin = AuthPlugin()
        request = HTTPRequest(
            method="GET",
            url="https://example.com/test",
            path="/test",
        )
        request.headers["Authorization"] = "Bearer wrong-token"

        response = await plugin.HandleRequest(request, mock_context)

        assert getattr(response, "continue") is False
        assert response.status_code == 401
        assert response.headers.get("Content-Type") == "application/json"
        assert "WWW-Authenticate" in response.headers
        assert response.headers["WWW-Authenticate"].startswith("Bearer")
        assert b"error" in response.body

    @pytest.mark.asyncio
    async def test_auth_plugin_accepts_valid_token(self, mock_context):
        """Auth plugin should accept requests with valid token."""
        from auth_plugin.main import AuthPlugin

        plugin = AuthPlugin()
        request = HTTPRequest(
            method="GET",
            url="https://example.com/test",
            path="/test",
        )
        request.headers["Authorization"] = "Bearer secret-token-123"

        response = await plugin.HandleRequest(request, mock_context)

        assert getattr(response, "continue") is True


class TestLoggingPlugin:
    """Integration tests for logging_plugin example."""

    @pytest.mark.asyncio
    async def test_logging_plugin_supports_both_flows(self, mock_context):
        """Logging plugin should support both REQUEST and RESPONSE flows."""
        from logging_plugin.main import LoggingPlugin

        plugin = LoggingPlugin()
        capabilities = await plugin.GetCapabilities(Empty(), mock_context)

        assert len(capabilities.flows) == 2
        assert FLOW_REQUEST in capabilities.flows
        assert FLOW_RESPONSE in capabilities.flows

    @pytest.mark.asyncio
    async def test_logging_plugin_logs_request(self, mock_context, caplog):
        """Logging plugin should log request details."""
        caplog.set_level(logging.INFO)
        from logging_plugin.main import LoggingPlugin

        plugin = LoggingPlugin()
        request = HTTPRequest(
            method="GET",
            url="https://example.com/test",
            path="/test",
        )

        response = await plugin.HandleRequest(request, mock_context)

        assert getattr(response, "continue") is True
        # Check that logging occurred (test output capture).
        assert "INCOMING REQUEST" in caplog.text


class TestRateLimitPlugin:
    """Integration tests for rate_limit_plugin example."""

    @pytest.mark.asyncio
    async def test_rate_limit_plugin_allows_request_without_modifying_it(self, mock_context):
        """An allowed request should pass through carrying no modification."""
        from rate_limit_plugin.main import RateLimitPlugin

        plugin = RateLimitPlugin(requests_per_minute=60)
        request = HTTPRequest(
            method="GET",
            url="https://example.com/test",
            path="/test",
            remote_addr="10.0.0.1",
        )

        response = await plugin.HandleRequest(request, mock_context)

        assert getattr(response, "continue") is True
        # The host ignores the response fields when continue is true, so setting them achieves
        # nothing. This plugin declares the request flow only, so it cannot change a response.
        assert not response.headers
        assert not response.HasField("request_change")
        assert not response.HasField("response_change")

    @pytest.mark.parametrize("rpm", [0, -5])
    def test_rate_limit_plugin_refuses_a_non_positive_limit(self, rpm):
        """A limit below one leaves every client blocked with no way out, so it must be refused."""
        from rate_limit_plugin.main import RateLimitPlugin

        with pytest.raises(ConfigurationError):
            RateLimitPlugin(requests_per_minute=rpm)

    @pytest.mark.asyncio
    async def test_rate_limit_plugin_allows_a_new_client_despite_a_future_timestamp(self, mock_context):
        """A refill interval must never be negative, so a full bucket stays full."""
        from rate_limit_plugin.main import RateLimitPlugin

        plugin = RateLimitPlugin(requests_per_minute=1)
        request = HTTPRequest(
            method="GET",
            url="https://example.com/test",
            path="/test",
            remote_addr="10.0.0.9",
        )
        # One request, so the plugin records a timestamp in whichever clock it reads.
        await plugin.HandleRequest(request, mock_context)
        plugin.buckets["10.0.0.9"] = 1.0
        plugin.last_update["10.0.0.9"] += 5.0

        response = await plugin.HandleRequest(request, mock_context)

        assert getattr(response, "continue") is True

    @pytest.mark.asyncio
    async def test_rate_limit_plugin_blocks_a_client_over_its_limit(self, mock_context):
        """A client with an empty bucket should be short-circuited with 429."""
        from rate_limit_plugin.main import RateLimitPlugin

        plugin = RateLimitPlugin(requests_per_minute=1)
        request = HTTPRequest(
            method="GET",
            url="https://example.com/test",
            path="/test",
            remote_addr="10.0.0.2",
        )

        allowed = await plugin.HandleRequest(request, mock_context)
        assert getattr(allowed, "continue") is True

        blocked = await plugin.HandleRequest(request, mock_context)

        assert getattr(blocked, "continue") is False
        assert blocked.status_code == 429
        assert blocked.headers["X-RateLimit-Remaining"] == "0"
        assert int(blocked.headers["Retry-After"]) >= 1
        assert b"error" in blocked.body


class TestTransformPlugin:
    """Integration tests for transform_plugin example."""

    @staticmethod
    def _json_request(body: bytes, content_type: str = "application/json") -> HTTPRequest:
        """Build a POST request carrying a JSON body."""
        request = HTTPRequest(
            method="POST",
            url="https://example.com/api",
            path="/api",
            body=body,
            remote_addr="10.0.0.3",
        )
        # A conformant sender sets both header fields for every name, so the fixture does too.
        for name, value in (("Content-Type", content_type), ("Content-Length", str(len(body)))):
            request.headers[name] = value
            request.header_values[name].values.append(value)
        return request

    @pytest.mark.asyncio
    async def test_transform_plugin_adds_metadata_to_the_body(self, mock_context):
        """A JSON body should come back with a metadata field added."""
        from transform_plugin.main import TransformPlugin

        plugin = TransformPlugin()
        inbound = b'{"a": 1}'

        response = await plugin.HandleRequest(self._json_request(inbound), mock_context)

        assert getattr(response, "continue") is True
        assert response.request_change.HasField("body")
        assert json.loads(response.request_change.body)["_metadata"]["processed_by"] == "transform-plugin"
        # The host sets Content-Length itself, so the change must not carry it.
        assert "Content-Length" not in response.request_change.set_headers
        # A host that predates proto v0.1.1 reads the body from modified_request.
        assert response.modified_request.body == response.request_change.body
        # The copy drops the inbound framing headers, so no stale length travels with the new body.
        assert "Content-Length" not in response.modified_request.headers
        # A name in header_values overrides the same name in headers, so it must be gone from there too.
        assert "Content-Length" not in response.modified_request.header_values
        # Every other inbound header survives the copy, in both fields.
        assert response.modified_request.headers["Content-Type"] == "application/json"
        assert response.modified_request.header_values["Content-Type"].values == ["application/json"]

    @pytest.mark.asyncio
    async def test_transform_plugin_folds_header_case(self, mock_context):
        """A header name is case-insensitive, so a lowercase spelling must behave the same."""
        from transform_plugin.main import TransformPlugin

        inbound = b'{"a": 1}'
        request = HTTPRequest(
            method="POST",
            url="https://example.com/api",
            path="/api",
            body=inbound,
            remote_addr="10.0.0.4",
        )
        for name, value in (("content-type", "application/json"), ("content-length", str(len(inbound)))):
            request.headers[name] = value
            request.header_values[name].values.append(value)

        response = await TransformPlugin().HandleRequest(request, mock_context)

        # The transform still runs, so the body comes back carrying the metadata field.
        assert response.request_change.HasField("body")
        assert json.loads(response.request_change.body)["_metadata"]["processed_by"] == "transform-plugin"
        # The framing header is gone from both maps under its lowercase spelling too.
        assert "content-length" not in response.modified_request.headers
        assert "content-length" not in response.modified_request.header_values

    @pytest.mark.asyncio
    async def test_transform_plugin_prefers_header_values_over_headers(self, mock_context):
        """A name in header_values overrides the same name in headers, so it decides the type."""
        from transform_plugin.main import TransformPlugin

        request = HTTPRequest(method="POST", url="https://example.com/api", path="/api", body=b'{"a": 1}')
        request.headers["Content-Type"] = "application/json"
        request.header_values["Content-Type"].values.append("text/plain")

        response = await TransformPlugin().HandleRequest(request, mock_context)

        # The overriding value is not JSON, so the request passes through untouched.
        assert getattr(response, "continue") is True
        assert not response.HasField("request_change")
        assert not response.HasField("modified_request")

    @pytest.mark.asyncio
    async def test_transform_plugin_ignores_an_empty_header_values_entry(self, mock_context):
        """An entry holding no values means the same as no entry, so headers still decides."""
        from transform_plugin.main import TransformPlugin

        request = HTTPRequest(method="POST", url="https://example.com/api", path="/api", body=b'{"a": 1}')
        request.headers["Content-Type"] = "application/json"
        # Touching the key creates a present entry that holds no values.
        assert not request.header_values["Content-Type"].values

        response = await TransformPlugin().HandleRequest(request, mock_context)

        assert response.request_change.HasField("body")

    @pytest.mark.asyncio
    async def test_transform_plugin_rejects_an_unparseable_body(self, mock_context):
        """A malformed JSON body should be short-circuited with 400."""
        from transform_plugin.main import TransformPlugin

        plugin = TransformPlugin()

        response = await plugin.HandleRequest(self._json_request(b"{not json"), mock_context)

        assert getattr(response, "continue") is False
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_transform_plugin_rejects_an_unknown_charset(self, mock_context):
        """A charset Python cannot resolve should take the same 400 path as bad encoding."""
        from transform_plugin.main import TransformPlugin

        plugin = TransformPlugin()
        request = self._json_request(b'{"a": 1}', "application/json; charset=bogus-codec")

        response = await plugin.HandleRequest(request, mock_context)

        assert getattr(response, "continue") is False
        assert response.status_code == 400
