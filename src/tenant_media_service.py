"""Tenant hostname provisioning and creator media delivery."""

from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urljoin
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Mapping[str, Any], status: int) -> None:
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class TenantRequest:
    tenant_slug: str
    root_domain: str
    bucket: str


@dataclass(frozen=True)
class CreatorDelivery:
    tenant_hostname: str
    upload_url: str
    object_key: str


@dataclass(frozen=True)
class ProcessingJob:
    job_id: str
    object_key: str
    state: str = "queued"


class InfraiClient:
    """Small, typed boundary for the two capabilities used by this example."""

    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc/v1") -> None:
        if not api_key:
            raise ValueError("INFRAI_API_KEY is required")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/") + "/"

    def _request(
        self,
        method: str,
        path: str,
        body: Mapping[str, Any] | None = None,
        query: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        target = urljoin(self.base_url, path.lstrip("/"))
        if query:
            target += "?" + urlencode(query)
        payload = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        for attempt in range(4):
            request = Request(target, data=payload, headers=headers, method=method)
            try:
                with urlopen(request, timeout=20) as response:
                    status = response.status
                    raw = response.read().decode()
            except HTTPError as error:
                status = error.code
                raw = error.read().decode()
                if status == 429 and attempt < 3:
                    retry_after = error.headers.get("Retry-After")
                    time.sleep(float(retry_after) if retry_after else 2**attempt)
                    continue
                raise InfraiError("HTTP_ERROR", {"message": raw}, status) from error
            except URLError as error:
                raise RuntimeError(f"Infrai transport failed: {error.reason}") from error
            envelope = json.loads(raw)
            if not envelope.get("ok"):
                error = envelope.get("error") or {"message": "request rejected"}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            return envelope
        raise RuntimeError("request retry budget exhausted")

    def add_domain(self, domain: str) -> dict[str, Any]:
        # capability: infrai.dns.domain.add
        return self._request("POST", "/v1/dns/domain/add", {"domain": domain})

    def upsert_record(self, zone_id: str, name: str, content: str) -> dict[str, Any]:
        # capability: infrai.dns.record.upsert
        return self._request(
            "PUT", "/v1/dns/record/upsert", {
                "zone_id": zone_id,
                "record_type": "CNAME",
                "name": name,
                "content": content,
                "ttl": 300,
            },
        )

    def presign_upload(self, bucket: str, key: str, content_type: str) -> dict[str, Any]:
        # capability: infrai.storage.object.presign
        return self._request(
            "POST",
            f"/v1/storage/object/presign/{quote(bucket, safe='')}/{quote(key, safe='')}",
            {"op": "put", "expires_seconds": 900, "content_type": content_type},
        )


def hostname_for(request: TenantRequest) -> str:
    """The creator-facing hostname is deterministic and DNS-safe."""
    slug = request.tenant_slug.strip().lower()
    if not slug or any(char not in "abcdefghijklmnopqrstuvwxyz0123456789-" for char in slug):
        raise ValueError("tenant_slug must contain lowercase letters, digits, or hyphens")
    return f"{slug}.{request.root_domain.strip().lower()}"


def provision_creator_delivery(client: InfraiClient, request: TenantRequest) -> CreatorDelivery:
    hostname = hostname_for(request)
    zone = client.add_domain(hostname)
    zone_id = zone.get("data", {}).get("zone_id")
    if not zone_id:
        raise ValueError("dns.domain.add did not return zone_id")
    client.upsert_record(zone_id, "@", hostname)
    object_key = f"{request.tenant_slug}/uploads/intro.mp4"
    signed = client.presign_upload(request.bucket, object_key, "video/mp4")
    upload_url = signed.get("data", {}).get("url")
    if not upload_url:
        raise ValueError("storage.object.presign did not return url")
    return CreatorDelivery(hostname, upload_url, object_key)


def main() -> None:
    request = TenantRequest(
        tenant_slug=os.environ.get("MEDIA_TENANT", "studio-seven"),
        root_domain=os.environ.get("MEDIA_ROOT_DOMAIN", "media.example.com"),
        bucket=os.environ.get("MEDIA_BUCKET", "creator-media"),
    )
    client = InfraiClient(os.environ["INFRAI_API_KEY"])
    delivery = provision_creator_delivery(client, request)
    print(json.dumps({"tenant_hostname": delivery.tenant_hostname, "object_key": delivery.object_key, "upload_url": delivery.upload_url}))


if __name__ == "__main__":
    main()
