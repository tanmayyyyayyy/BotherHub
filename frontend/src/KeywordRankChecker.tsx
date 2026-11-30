import { FormEvent, useState } from 'react';
import { ArrowUpRight, Check, Globe2, LoaderCircle, Search, Target } from 'lucide-react';

type RankEntry = {
  position: number;
  domain: string;
  url: string;
  title: string;
  snippet: string;
  is_target: boolean;
};

type KeywordRankResponse = {
  keyword: string;
  target_domain: string;
  country: string;
  country_name: string;
  checked_at: string;
  total_checked: number;
  found: boolean;
  position: number | null;
  matched_url: string | null;
  matched_title: string | null;
  matched_snippet: string | null;
  calls: { page: number; status_code: number; latency_ms?: number; result_count: number; freshness: string }[];
  top_results: RankEntry[];
};

export function KeywordRankChecker({
  apiBase,
  profileId,
  defaultCountry,
}: {
  apiBase: string;
  profileId?: string;
  defaultCountry: string;
}) {
  const [keyword, setKeyword] = useState('scraping api');
  const [domain, setDomain] = useState('scrapingdog.com');
  const [country, setCountry] = useState(defaultCountry === 'unknown' ? 'us' : defaultCountry || 'us');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<KeywordRankResponse | null>(null);

  const checkRank = async (e?: FormEvent, presetKeyword?: string, presetDomain?: string, presetCountry?: string) => {
    e?.preventDefault();
    const k = (presetKeyword ?? keyword).trim();
    const d = (presetDomain ?? domain).trim();
    const c = presetCountry ?? country;
    if (k.length < 2 || d.length < 3) {
      setError('Enter both a keyword and a valid website domain (e.g. scrapingdog.com).');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/keyword-rank`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile_id: profileId, keyword: k, domain: d, country: c }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Could not check keyword ranking.');
      }
      const payload: KeywordRankResponse = await res.json();
      setResult(payload);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Keyword rank check failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="dedicated-page-shell">
      <section className="rank-hero">
        <span className="dedicated-kicker">
          <Target size={13} /> GOOGLE TOP-20 SERP TRACKER
        </span>
        <h1>Keyword Rank Checker</h1>
        <p>
          Check where your website ranks on Google for a keyword in your target country. Find your exact position and
          matched URL within the top 20 live search results.
        </p>

        <div className="rank-checker-card">
          <form className="rank-form-pane" onSubmit={(e) => void checkRank(e)}>
            <label htmlFor="rank-keyword-input">Keyword</label>
            <input
              id="rank-keyword-input"
              type="text"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              placeholder="e.g. scraping api"
              required
            />

            <label htmlFor="rank-domain-input">Website URL or domain</label>
            <input
              id="rank-domain-input"
              type="text"
              value={domain}
              onChange={(e) => setDomain(e.target.value)}
              placeholder="e.g. scrapingdog.com"
              required
            />

            <label htmlFor="rank-country-select">Country</label>
            <select id="rank-country-select" value={country} onChange={(e) => setCountry(e.target.value)}>
              <option value="us">United States (US)</option>
              <option value="in">India (IN)</option>
              <option value="gb">United Kingdom (GB)</option>
              <option value="ca">Canada (CA)</option>
              <option value="au">Australia (AU)</option>
              <option value="sg">Singapore (SG)</option>
              <option value="ae">United Arab Emirates (AE)</option>
            </select>

            <button type="submit" className="rank-submit-btn" disabled={busy}>
              {busy ? <LoaderCircle size={15} className="spinning" /> : <Search size={15} />}
              <span>{busy ? 'Scanning Google SERP…' : 'Check Ranking'}</span>
            </button>

            <div className="rank-presets">
              <small>Quick examples:</small>
              <button
                type="button"
                onClick={() => {
                  setKeyword('scraping api');
                  setDomain('scrapingdog.com');
                  setCountry('us');
                  void checkRank(undefined, 'scraping api', 'scrapingdog.com', 'us');
                }}
              >
                scraping api · scrapingdog.com
              </button>
              <button
                type="button"
                onClick={() => {
                  setKeyword('AI automation platform');
                  setDomain('zapier.com');
                  setCountry('us');
                  void checkRank(undefined, 'AI automation platform', 'zapier.com', 'us');
                }}
              >
                AI automation · zapier.com
              </button>
            </div>
          </form>

          <div className="rank-result-pane">
            <div className="rank-result-head">
              <b>Ranking result</b>
              {result && (
                <span>
                  <Globe2 size={12} /> {result.country_name} ({result.country}) · Checked {result.total_checked} results
                </span>
              )}
            </div>

            {error && (
              <div className="error-banner" role="alert" style={{ marginTop: 12 }}>
                <span>{error}</span>
              </div>
            )}

            {busy ? (
              <div className="rank-placeholder">
                <LoaderCircle size={22} className="spinning" color="#dc2626" />
                <p>Checking live Google SERP positions 1–20 via Scrapingdog…</p>
              </div>
            ) : result ? (
              <div className="rank-summary-body">
                <div className={`rank-badge-box ${result.found ? 'found' : 'miss'}`}>
                  <div className="rank-position-num">{result.found ? `#${result.position}` : 'Not in Top 20'}</div>
                  <div>
                    <b>
                      {result.found
                        ? `${result.target_domain} ranks #${result.position} for "${result.keyword}"`
                        : `${result.target_domain} was not found in the top ${result.total_checked} results`}
                    </b>
                    <small>
                      {result.found && result.matched_url ? (
                        <a href={result.matched_url} target="_blank" rel="noreferrer">
                          <Check size={12} /> Matched URL: {result.matched_url} <ArrowUpRight size={12} />
                        </a>
                      ) : (
                        `Inspected ${result.total_checked} Google organic positions in ${result.country_name}.`
                      )}
                    </small>
                  </div>
                </div>

                {result.matched_title && (
                  <div className="rank-matched-snippet">
                    <b>{result.matched_title}</b>
                    {result.matched_snippet && <p>{result.matched_snippet}</p>}
                  </div>
                )}

                <div className="seo-table-wrap" style={{ marginTop: 14 }}>
                  <table className="seo-table">
                    <thead>
                      <tr>
                        <th>Pos</th>
                        <th>Domain</th>
                        <th>Page Title & URL</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.top_results.map((row) => (
                        <tr key={`${row.position}-${row.url}`} className={row.is_target ? 'rank-target-row' : ''}>
                          <td>
                            <b>#{row.position}</b>
                          </td>
                          <td>
                            <b>{row.domain}</b>
                            {row.is_target && <span className="rank-match-pill">YOUR DOMAIN</span>}
                          </td>
                          <td>
                            <a href={row.url} target="_blank" rel="noreferrer">
                              {row.title || row.url} <ArrowUpRight size={12} />
                            </a>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <div className="rank-placeholder">
                <p>Enter a keyword, your domain and a country, then press “Check Ranking”.</p>
              </div>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}

