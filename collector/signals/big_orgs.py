"""Organizations whose new repositories get stars because of who published them.

The GitHub source leaves them out: a radar for what is rising but not yet known
has nothing to add about a launch by a big company or a major AI lab. Owner
logins, in lower case. SIGNALS_GITHUB_BLOCKED_ORGS adds more (user accounts
work too) and SIGNALS_GITHUB_EXCLUDE_BIG_ORGS=false turns this list off.
"""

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
