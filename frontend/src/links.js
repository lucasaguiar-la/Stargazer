// The project's public repository.
export const REPO_URL = 'https://github.com/lucasaguiar-la/Stargazer'

// A tab of the Explorar page (ranking, trending or reports), optionally of one language.
export const exploreUrl = (tab, language) =>
  `/explorar?tab=${tab}${language ? `&language=${encodeURIComponent(language)}` : ''}`
