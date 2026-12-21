"""Organizations whose new repositories get stars because of who published them.

The GitHub source leaves them out: a radar for what is rising but not yet known
has nothing to add about a launch by a big company or a major AI lab. The GitHub
issues source leaves them out too: their feature requests collect reactions
from a huge user base, not from an unmet need. Owner logins, in lower case.
SIGNALS_GITHUB_BLOCKED_ORGS adds more (user accounts work too) and
SIGNALS_GITHUB_EXCLUDE_BIG_ORGS=false turns this list off.
"""
from typing import Sequence

from collector.github_client import parse_repo_topics

BIG_ORGS = frozenset(
    {
        # Microsoft and GitHub
        "microsoft", "azure", "azure-samples", "dotnet", "github", "githubnext",
        # Google
        "google", "googleapis", "googlecloudplatform", "google-research", "google-deepmind",
        "google-gemini", "golang", "android",
        # Amazon
        "aws", "awslabs", "aws-samples", "amazon-science",
        # Meta
        "facebook", "facebookresearch", "meta-llama", "meta-pytorch",
        # Apple
        "apple", "swiftlang", "ml-explore",
        # AI labs
        "openai", "anthropics", "deepseek-ai", "qwenlm", "xai-org", "mistralai", "moonshotai",
        "zai-org", "minimax-ai", "perplexityai", "huggingface",
        # Chips and enterprise
        "nvidia", "nvidia-nemo", "nvlabs", "intel", "ibm", "oracle", "salesforce", "adobe",
        "jetbrains",
        # Big tech in China
        "alibaba", "tencent", "tencent-hunyuan", "bytedance", "bytedance-seed", "baidu",
        # Platforms and consumer companies
        "cloudflare", "vercel", "vercel-labs", "netflix", "uber", "shopify", "stripe",
    }
)


def blocked_owners(
    exclude_big_orgs: bool, extra: "str | Sequence[str] | None" = None
) -> frozenset:
    """Owner logins a source leaves out: the built-in list (when on) plus `extra`."""
    return frozenset(parse_repo_topics(extra)) | (BIG_ORGS if exclude_big_orgs else frozenset())
