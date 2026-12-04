"""Content transformation plugin that modifies request bodies.

This example demonstrates how to transform request content, such as
modifying JSON payloads or adding default fields.
"""

import asyncio
import json
import logging
import sys

from google.protobuf.empty_pb2 import Empty
from grpc.aio import ServicerContext

from mcpd_plugins import BasePlugin, serve
from mcpd_plugins.v1.plugins.plugin_pb2 import (
    FLOW_REQUEST,
    Capabilities,
    HTTPRequest,
    HTTPResponse,
    Metadata,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# The names the host owns, folded so a match ignores case.
FRAMING_HEADERS = frozenset({"content-length", "transfer-encoding"})


def first_header(request: HTTPRequest, name: str) -> str:
    """Return the first value of the named header, or an empty string when it is absent.

    NOTE: A header name is case-insensitive, so this folds case before it compares.
    A name in header_values overrides the same name in headers.
    An entry holding no values means the same as no entry.
    """
    folded = name.lower()
    for key, entry in request.header_values.items():
        if key.lower() == folded and entry.values:
            return entry.values[0]
    for key, value in request.headers.items():
        if key.lower() == folded:
            return value
    return ""


class TransformPlugin(BasePlugin):
    """Plugin that transforms JSON request bodies."""

    async def GetMetadata(self, request: Empty, context: ServicerContext) -> Metadata:
        """Return plugin metadata."""
        return Metadata(
            name="transform-plugin",
            version="1.0.0",
            description="Transforms JSON request bodies by adding metadata fields",
        )

    async def GetCapabilities(self, request: Empty, context: ServicerContext) -> Capabilities:
        """Declare support for request flow."""
        return Capabilities(flows=[FLOW_REQUEST])

    async def HandleRequest(self, request: HTTPRequest, context: ServicerContext) -> HTTPResponse:
        """Transform JSON request bodies by adding metadata."""
        logger.info("Processing request: %s %s", request.method, request.url)

        # Only transform POST/PUT/PATCH requests with JSON content.
        content_type = first_header(request, "Content-Type")
        if request.method not in ("POST", "PUT", "PATCH") or "application/json" not in content_type:
            logger.info("Skipping non-JSON or non-mutating request")
            return HTTPResponse(**{"continue": True})

        # Try to parse and transform the JSON body.
        try:
            if not request.body:
                logger.info("Empty body, skipping transformation")
                return HTTPResponse(**{"continue": True})

            # Extract charset from Content-Type header (default to utf-8).
            charset = "utf-8"
            if "charset=" in content_type:
                charset = content_type.split("charset=")[-1].split(";")[0].strip()

            # Parse JSON.
            data = json.loads(request.body.decode(charset))
            logger.info("Original payload: %s", data)

            # Add metadata fields.
            if isinstance(data, dict):
                data["_metadata"] = {
                    "processed_by": "transform-plugin",
                    "version": "1.0.0",
                    "client_ip": request.remote_addr,
                }
                logger.info("Transformed payload: %s", data)

                response = HTTPResponse(**{"continue": True})
                body = json.dumps(data).encode("utf-8")

                # NOTE: The host sets Content-Length after a body change, so a plugin must not set it.
                response.request_change.body = body

                # NOTE: request_change first appears in proto v0.1.1.
                # Until every targeted host reads it, a plugin should also set the deprecated modified_request.
                response.modified_request.CopyFrom(request)
                response.modified_request.body = body
                # The copy would otherwise carry the inbound framing headers beside a new body.
                # A name in header_values overrides the same name in headers, so both maps lose it.
                for mapping in (response.modified_request.headers, response.modified_request.header_values):
                    for key in [k for k in mapping if k.lower() in FRAMING_HEADERS]:
                        del mapping[key]

                logger.info("Request body transformed successfully")
                return response
            else:
                logger.warning("JSON body is not a dict, skipping transformation")
                return HTTPResponse(**{"continue": True})

        # LookupError covers a charset the header names that Python cannot resolve.
        except (LookupError, UnicodeDecodeError, json.JSONDecodeError):
            logger.exception("Failed to parse request body")
            # Return 400 Bad Request for invalid JSON, an unusable charset or bad encoding.
            return HTTPResponse(
                **{"continue": False},
                status_code=400,
                body=b'{"error": "Invalid JSON or encoding"}',
                headers={"Content-Type": "application/json"},
            )
        except Exception:
            # NOTE: This handler fails open, so a defect in the transform does not break
            # traffic. A plugin that must reject the request on failure should short-circuit
            # with continue false instead.
            logger.exception("Unexpected error during transformation")
            return HTTPResponse(**{"continue": True})


if __name__ == "__main__":
    asyncio.run(serve(TransformPlugin(), sys.argv))
