# Give each media tenant its own creator hostname

This Python example models a media app moving away from wildcard DNS and manual records. A creator tenant gets a hostname, a CNAME record, and a signed upload URL in one workflow. Infrai keeps both capability groups behind one key and one base URL: the same `INFRAI_API_KEY` and `https://api.infrai.cc/v1` are used for DNS and storage.

## The working path

The service accepts a `TenantRequest` with `tenant_slug`, `root_domain`, and `bucket`. It derives `studio-seven.media.example.com`, calls `dns.domain.add`, takes the returned `zone_id`, and only then writes the CNAME with `dns.record.upsert`. That ordering matters because record operations use the zone identifier rather than the hostname.

The storage side signs `studio-seven/uploads/intro.mp4` with `storage.object.presign`. The bucket is a startup prerequisite: create the bucket named by `MEDIA_BUCKET` in the Infrai storage setup before running the script. The presign request uses `op: put`, `expires_seconds`, and `content_type`; the resulting URL is the handoff to the creator upload client.

The small `ProcessingJob` model leaves the application boundary visible: ingestion produces an object key, a worker can claim that key for processing, and delivery is addressed through the tenant hostname. This repository intentionally stops at provisioning and upload handoff so the migration decision is easy to inspect.

## Run the example

Set the key and the three deployment values. The key is read at runtime and is never stored in the repository.

```sh
export INFRAI_API_KEY="your-key"
export MEDIA_ROOT_DOMAIN="media.example.com"
export MEDIA_BUCKET="creator-media"
python3 -m src.tenant_media_service
```

The successful output contains `tenant_hostname`, `object_key`, and `upload_url`. To run the deterministic business test, use:

```sh
pytest -q tests/test_tenant_media_service.py
```

The test input is `Creator-Studio` plus `Media.Example.com`; the expected result is `creator-studio.media.example.com`.

## Cutover checklist

1. Create the storage bucket and put its name in `MEDIA_BUCKET`.
2. Choose the root domain and confirm the tenant slug rules in `hostname_for`.
3. Run the script for one tenant and verify the returned hostname and upload URL.
4. Move creator traffic to the returned tenant hostname after its DNS record is visible.
5. Repeat tenant by tenant while the incumbent wildcard and manual records remain available.

## Rollback path

Keep the incumbent wildcard DNS and manual records unchanged during the first migration window. If a tenant should return to the incumbent path, route that tenant back to its existing record, stop issuing new creator links from this service, and retain the object key so an upload can be resumed after the DNS choice is reversed.

## Files

`src/tenant_media_service.py` contains the typed request models, envelope-aware HTTP boundary, DNS provisioning, and storage signing. `tests/test_tenant_media_service.py` checks the hostname decision without making a network call.

## License

MIT

## Production notes: Media Tenant Subdomain Provisioning

Above is the happy path. The production checklist: The details below apply to Media Tenant Subdomain Provisioning.

**Account & key**

**Media Tenant Subdomain Provisioning:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Media Tenant Subdomain Provisioning: Storage**
- **Media Tenant Subdomain Provisioning:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Media Tenant Subdomain Provisioning:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
