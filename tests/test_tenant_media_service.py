import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.tenant_media_service import TenantRequest, hostname_for


def test_creator_hostname_uses_the_tenant_slug_and_root_domain():
    request = TenantRequest("Creator-Studio", "Media.Example.com", "creator-media")

    assert hostname_for(request) == "creator-studio.media.example.com"
