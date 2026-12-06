from .base import ClientArtifact, Context, Protocol
from .ikev2 import IKEv2
from .wireguard import WireGuard

# 새 프로토콜은 여기에 등록
REGISTRY: dict[str, type[Protocol]] = {
    WireGuard.name: WireGuard,
    IKEv2.name: IKEv2,
}


def enabled_protocols(ctx: Context) -> list[Protocol]:
    return [cls(ctx) for name, cls in REGISTRY.items()
            if ctx.config["protocols"].get(name, {}).get("enabled")]


__all__ = ["REGISTRY", "enabled_protocols", "Context", "Protocol", "ClientArtifact"]
