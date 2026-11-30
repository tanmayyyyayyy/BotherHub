import { FormEvent, useState } from 'react';
import {
  Activity,
  ArrowUpRight,
  Briefcase,
  CheckCircle2,
  Cpu,
  DollarSign,
  FileText,
  Flame,
  LoaderCircle,
  Megaphone,
  MessageSquareWarning,
  Radio,
  Search,
  Sparkles,
} from 'lucide-react';

export type ConvergenceReport = {
  entity: string;
  kind: 'company' | 'product';
  country: string;
  country_name: string;
  checked_at: string;
  convergence: {
    entity: string;
    convergence_count: number;
    total_dimensions_checked: number;
    distinct_domains: number;
    bother_score: number;
    priority_tier: string;
    headline: string;
    why_matters: string;
    recommended_action: string;
    dimensions: { name: string; active: boolean; summary: string }[];
  };
  ai_search?: {
    query: string;
    has_ai_overview: boolean;
    has_ai_mode: boolean;
    ai_answer: string;
    traditional_domains: { domain: string; title: string; position?: number; url: string }[];
    ai_cited_domains: { domain: string; title: string; url: string }[];
    serp_only_domains: string[];
    overlap_pct: number;
    insight: string;
  };
  ads?: {
    total_results: number;
    creatives: { advertiser?: string; ad_format?: string; link?: string; snippet?: string }[];
  };
  linkedin?: {
    company_name: string;
    industry?: string;
    followers?: string;
    company_size?: string;
    headquarters?: string;
    last_round_funding?: string;
    company_link?: string;
    total_jobs_observed: number;
    top_locations: { location: string; count: number }[];
    tech_signals: { keyword: string; count: number }[];
    observation: string;
  } | null;
  patents?: { patent_id?: string; title?: string; assignee?: string; link?: string }[];
  finance?: { title?: string; stock?: string; exchange?: string; price?: string; snippet?: string; link?: string } | null;
  customer_pain?: {
    reviews_analyzed: number;
    ai_summarized_review?: string;
    themes: { theme: string; mentions: number; share_pct: number; sentiment: string; sample?: string }[];
    offers_count: number;
    offers: { seller?: string; price?: string; delivery?: string; buybox_winner?: boolean; link?: string }[];
    note: string;
  } | null;
  social?: {
    x_profile?: { title?: string; username?: string; snippet?: string; link?: string } | null;
    creator_mentions_count: number;
    top_mentions: { title?: string; channel?: string; views?: string; link?: string }[];
    play_apps: { title?: string; rating?: string | number; link?: string }[];
  };
  engines: { adapter: string; status_code?: number; result_count: number; freshness: string; error?: string }[];
};

export function ConvergenceLab({
  apiBase,
  profileId,
  country,
}: {
  apiBase: string;
  profileId: string;
  country: string;
}) {
  const [entity, setEntity] = useState('OpenAI');
  const [domain, setDomain] = useState('openai.com');
  const [ticker, setTicker] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [report, setReport] = useState<ConvergenceReport | null>(null);

  const runConvergence = async (
    e?: FormEvent,
    preset?: { entity: string; domain?: string; ticker?: string; kind?: 'auto' | 'company' | 'product' },
  ) => {
    e?.preventDefault();
    const targetEntity = (preset?.entity ?? entity).trim();
    const targetDomain = (preset?.domain ?? domain).trim();
    const targetTicker = (preset?.ticker ?? ticker).trim();
    if (targetEntity.length < 2) return;
    if (preset) {
      setEntity(preset.entity);
      setDomain(preset.domain || '');
      setTicker(preset.ticker || '');
    }
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/intelligence/converge`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          profile_id: profileId,
          entity: targetEntity,
          kind: preset?.kind || 'auto',
          domain: targetDomain || undefined,
          ticker: targetTicker || undefined,
          country,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Could not compute signal convergence.');
      }
      setReport(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Convergence run failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="convergence-shell">
      <div className="convergence-intro-card">
        <span className="dedicated-kicker">
          <Radio size={13} /> MULTI-DIMENSION SIGNAL CONVERGENCE ENGINE
        </span>
        <h2>Correlate AI Search, Ads, LinkedIn, Patents, Finance, Reviews &amp; Social Signals</h2>
        <p>
          Instead of showing isolated API dumps, BotherHub correlates independent public intelligence dimensions on one
          entity to detect change velocity before it becomes obvious.
        </p>

        <form className="convergence-form" onSubmit={(e) => void runConvergence(e)}>
          <input
            type="text"
            value={entity}
            onChange={(e) => setEntity(e.target.value)}
            placeholder="Entity or product (e.g. OpenAI, Tesla, iPhone 17, monday.com)"
            aria-label="Entity name"
          />
          <input
            type="text"
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
            placeholder="Domain for Ads (optional)"
            aria-label="Company domain"
          />
          <input
            type="text"
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            placeholder="Ticker (e.g. TSLA:NASDAQ)"
            aria-label="Stock ticker"
          />
          <button type="submit" className="run-research-btn" disabled={busy || entity.trim().length < 2}>
            {busy ? <LoaderCircle size={15} className="spinning" /> : <Search size={15} />}
            <span>{busy ? 'Correlating signals…' : 'Run 360° Convergence'}</span>
          </button>
        </form>

        <div className="convergence-presets">
          <small>Quick Hackathon Demos:</small>
          <button type="button" onClick={() => void runConvergence(undefined, { entity: 'OpenAI', domain: 'openai.com', kind: 'company' })}>
            OpenAI (AI Search + LinkedIn + Patents + X)
          </button>
          <button type="button" onClick={() => void runConvergence(undefined, { entity: 'Tesla', domain: 'tesla.com', ticker: 'TSLA:NASDAQ', kind: 'company' })}>
            Tesla (Finance + Patents + LinkedIn + Ads)
          </button>
          <button type="button" onClick={() => void runConvergence(undefined, { entity: 'monday.com', domain: 'monday.com', ticker: 'MNDY:NASDAQ', kind: 'company' })}>
            monday.com (40 Google Ads + AI Search + Finance)
          </button>
          <button type="button" onClick={() => void runConvergence(undefined, { entity: 'iPhone 17', kind: 'product' })}>
            iPhone 17 (Amazon Reviews Pain + Multi-Seller Offers + Social)
          </button>
        </div>
      </div>

      {error && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
        </div>
      )}

      {busy && (
        <div className="research-loading-card">
          <LoaderCircle size={20} className="spinning" color="#dc2626" />
          <div>
            <b>Running parallel Scrapingdog intelligence dimensions…</b>
            <small>Querying Search, AI Mode, News, Ads Transparency, LinkedIn, Patents, Finance, Reviews &amp; Social.</small>
          </div>
        </div>
      )}

      {report && !busy && (
        <div className="convergence-report">
          {/* Top Signal Convergence Banner */}
          <div className="convergence-score-card">
            <div className="convergence-score-top">
              <div>
                <span className="conv-badge">
                  <Flame size={13} /> SIGNAL CONVERGENCE · {report.convergence.priority_tier.toUpperCase()} PRIORITY
                </span>
                <h3>{report.convergence.headline}</h3>
              </div>
              <div className="conv-bother-box">
                <small>BOTHER SCORE</small>
                <b>{report.convergence.bother_score}</b>
              </div>
            </div>
            <p>
              <strong>Why should you care?</strong> {report.convergence.why_matters}
            </p>
            <p>
              <strong>Recommended Action:</strong> {report.convergence.recommended_action}
            </p>

            <div className="conv-dim-grid">
              {report.convergence.dimensions.map((d) => (
                <div className={`conv-dim-pill ${d.active ? 'active' : 'inactive'}`} key={d.name}>
                  <CheckCircle2 size={14} />
                  <div>
                    <b>{d.name}</b>
                    <small>{d.summary}</small>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="conv-panels-grid">
            {/* 1. AI Search Intelligence */}
            {report.ai_search && (
              <section className="conv-panel">
                <div className="conv-panel-head">
                  <Sparkles size={15} color="#be123c" />
                  <h4>AI Search Intelligence (Traditional SERP vs Google AI Mode/Overview)</h4>
                </div>
                <p className="conv-insight">{report.ai_search.insight}</p>
                <p className="conv-ai-snippet">{report.ai_search.ai_answer.slice(0, 320)}…</p>
                <div className="conv-two-col">
                  <div>
                    <small>TRADITIONAL GOOGLE SERP</small>
                    <ul>
                      {report.ai_search.traditional_domains.slice(0, 5).map((s) => (
                        <li key={s.url}>
                          #{s.position ?? '-'} <a href={s.url} target="_blank" rel="noreferrer">{s.domain}</a>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <small>GOOGLE AI CITATIONS ({report.ai_search.overlap_pct}% OVERLAP)</small>
                    <ul>
                      {report.ai_search.ai_cited_domains.slice(0, 5).map((c) => (
                        <li key={c.url}>
                          <a href={c.url} target="_blank" rel="noreferrer">{c.domain}</a>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </section>
            )}

            {/* 2. Google Ads Transparency */}
            {report.ads && (
              <section className="conv-panel">
                <div className="conv-panel-head">
                  <Megaphone size={15} color="#be123c" />
                  <h4>Competitor Ad Activity (Google Ads Transparency)</h4>
                </div>
                <p className="conv-metric-big">{report.ads.total_results} ad creatives observed</p>
                <ul>
                  {report.ads.creatives.slice(0, 4).map((c, idx) => (
                    <li key={idx}>
                      <a href={c.link} target="_blank" rel="noreferrer">
                        {c.advertiser || report.entity} · {c.ad_format || 'creative'}
                      </a>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {/* 3. LinkedIn Company & Hiring */}
            {report.linkedin && (
              <section className="conv-panel">
                <div className="conv-panel-head">
                  <Briefcase size={15} color="#be123c" />
                  <h4>LinkedIn Company &amp; Hiring Signals</h4>
                </div>
                <p className="conv-insight">{report.linkedin.observation}</p>
                <div className="conv-kv-row">
                  {report.linkedin.industry && <span><b>Industry:</b> {report.linkedin.industry}</span>}
                  {report.linkedin.followers && <span><b>Followers:</b> {report.linkedin.followers}</span>}
                  {report.linkedin.company_size && <span><b>Size:</b> {report.linkedin.company_size}</span>}
                  {report.linkedin.last_round_funding && <span><b>Funding:</b> {report.linkedin.last_round_funding}</span>}
                </div>
              </section>
            )}

            {/* 4. Customer Pain & Multi-Seller Offers */}
            {report.customer_pain && (
              <section className="conv-panel">
                <div className="conv-panel-head">
                  <MessageSquareWarning size={15} color="#be123c" />
                  <h4>Customer Pain &amp; Amazon Offers Intelligence</h4>
                </div>
                <p className="conv-insight">{report.customer_pain.note}</p>
                {report.customer_pain.themes.length > 0 && (
                  <div className="pain-theme-list">
                    {report.customer_pain.themes.map((t) => (
                      <div className="pain-theme-row" key={t.theme}>
                        <b>{t.theme}</b>
                        <span>{t.share_pct}% ({t.mentions} mentions)</span>
                        <em>{t.sentiment}</em>
                      </div>
                    ))}
                  </div>
                )}
                {report.customer_pain.offers.length > 0 && (
                  <div className="offers-mini-list">
                    <small>AMAZON SELLER OFFERS ({report.customer_pain.offers_count})</small>
                    {report.customer_pain.offers.slice(0, 4).map((o, i) => (
                      <div key={i} className="offer-mini-row">
                        <b>{o.seller}</b> · <span>{o.price}</span> · <small>{o.delivery}</small>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}

            {/* 5. Patents & Finance */}
            {(report.patents?.length || report.finance) && (
              <section className="conv-panel">
                <div className="conv-panel-head">
                  <FileText size={15} color="#be123c" />
                  <h4>Patents R&amp;D &amp; Google Finance</h4>
                </div>
                {report.finance && (
                  <div className="finance-chip-box">
                    <DollarSign size={14} />
                    <b>{report.finance.title}</b> — <span>{report.finance.snippet}</span>
                  </div>
                )}
                {report.patents && report.patents.length > 0 && (
                  <ul>
                    {report.patents.slice(0, 4).map((p, idx) => (
                      <li key={idx}>
                        <a href={p.link} target="_blank" rel="noreferrer">
                          [{p.patent_id}] {p.title}
                        </a>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            )}

            {/* 6. Social Early Warning */}
            {report.social && (
              <section className="conv-panel">
                <div className="conv-panel-head">
                  <Cpu size={15} color="#be123c" />
                  <h4>Social &amp; Creator Early-Warning Signals</h4>
                </div>
                {report.social.x_profile && (
                  <p className="conv-insight">
                    <a href={report.social.x_profile.link} target="_blank" rel="noreferrer">
                      <b>{report.social.x_profile.title}</b>
                    </a>{' '}
                    — {report.social.x_profile.snippet?.slice(0, 140)}
                  </p>
                )}
                <p>
                  <Activity size={13} /> <b>{report.social.creator_mentions_count}</b> recent creator discussions &amp;{' '}
                  <b>{report.social.play_apps.length}</b> Play Store app signals observed.
                </p>
                <ul>
                  {report.social.top_mentions.slice(0, 3).map((m, i) => (
                    <li key={i}>
                      <a href={m.link} target="_blank" rel="noreferrer">
                        {m.title} <ArrowUpRight size={11} />
                      </a>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

