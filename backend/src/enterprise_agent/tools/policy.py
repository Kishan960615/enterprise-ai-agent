from enum import StrEnum

from enterprise_agent.tools.base import Risk, ToolMetadata


class PolicyDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


class ToolPolicy:
    def decide(self, metadata: ToolMetadata, role: str = "member") -> PolicyDecision:
        if metadata.risk == Risk.HIGH:
            return PolicyDecision.REQUIRE_APPROVAL
        return PolicyDecision.ALLOW
