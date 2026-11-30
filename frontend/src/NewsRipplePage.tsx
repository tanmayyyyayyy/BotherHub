import { FormEvent, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Clock3,
  Globe2,
  LoaderCircle,
  Newspaper,
  Search,
  Sparkles,
  Zap,
} from 'lucide-react';

type RippleBrief = {
  trigger: string;
  source_domain: string;
  first_order: string;
  second_order: string;
  predicted_signal: string;
  falsifier: string;
  impact_areas: string[];
  followup_query: string;
  confidence: string;
  label: string;
};

type NewsStory = {
  id: string;
  title: string;
  snippet: string;
  url: string;
  domain: string;
  source: string;
  thumbnail?: string | null;
  category?: string;
  published_at?: string;
  observed_at: string;
  freshness: string;
  relevance: number;
  ripple: RippleBrief;
};

type SavedRipple = {
  id: string;
  story_id: string;
  story_title: string;
  hypothesis: string;
  mechanism: string;
  predicted_signal: string;
  falsifier: string;
  followup_query: string;
  state: string;
  created_at: string;
  expires_at: string;
};

type TraceResult = {
  query: string;
  freshness: string;
  status_code: number;
  latency_ms?: number;
  note: string;
  results: { title: string; url: string; domain: string; snippet: string }[];
};

type NewsDeskResponse = {
  query: string;
  localized_query: string;
  searched_at: string;
  country: string;
  country_name: string;
  language: string;
  distinct_domains: number;
  freshness: string;
  category_counts?: Record<string, number>;
  engine: { adapter: string; endpoint: string; status_code: number; latency_ms?: number; result_count: number };
  stories: NewsStory[];
  saved_ripples: SavedRipple[];
};

const CATEGORIES = ['All', 'AI & Tech', 'Business & Markets', 'Policy & Global', 'Products & Consumer'] as const;

export function NewsRipplePage({
  apiBase,
  profileId,
  country,
  interests,
  watchTopic,
  onCreateWatch,
  embedded = false,
}: {
  apiBase: string;
  profileId: string;
  country: string;
  interests: string[];
  watchTopic?: string;
  onCreateWatch: (topic: string) => void;
  embedded?: boolean;
}) {
  const defaultTopic = watchTopic || interests[0] || 'AI technology';
  const [query, setQuery] = useState(defaultTopic);
  const [activeCategory, setActiveCategory] = useState<string>('All');
  const [data, setData] = useState<NewsDeskResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [expandedRippleId, setExpandedRippleId] = useState<string | null>(null);
  const [traces, setTraces] = useState<Record<string, TraceResult>>({});
  const [tracingId, setTracingId] = useState<string | null>(null);
  const [savedInvestigating, setSavedInvestigating] = useState<string | null>(null);
  const [savedTraceResults, setSavedTraceResults] = useState<Record<string, { title: string; url: string; snippet: string }[]>>({});
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});

  const fetchNews = async (topicOverride?: string) => {
    const q = (topicOverride ?? query).trim();
    if (q.length < 2) return;
    if (topicOverride !== undefined) setQuery(q);
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/news`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile_id: profileId, query: q, country }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Could not load live news feed.');
      }
      const payload: NewsDeskResponse = await res.json();
      setData(payload);
      setActiveCategory('All');
      if (payload.stories.length > 0) {
        setExpandedRippleId(payload.stories[0].id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'News request failed.');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void fetchNews(defaultTopic);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profileId, country]);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void fetchNews();
  };

  const traceRipple = async (story: NewsStory) => {
    setTracingId(story.id);
    try {
      const res = await fetch(`${apiBase}/news/ripple/trace`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          profile_id: profileId,
          followup_query: story.ripple.followup_query,
          country,
        }),
      });
      if (!res.ok) throw new Error('Ripple follow-up trace failed.');
      const payload: TraceResult = await res.json();
      setTraces((prev) => ({ ...prev, [story.id]: payload }));
      setExpandedRippleId(story.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not trace ripple.');
    } finally {
      setTracingId(null);
    }
  };

  const investigateSavedRipple = async (rip: SavedRipple) => {
    setSavedInvestigating(rip.id);
    try {
      const res = await fetch(`${apiBase}/ripples/${encodeURIComponent(rip.id)}/investigate`, { method: 'POST' });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Could not investigate saved ripple.');
      }
      const payload = await res.json();
      setSavedTraceResults((prev) => ({ ...prev, [rip.id]: payload.results || [] }));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ripple investigation failed.');
    } finally {
      setSavedInvestigating(null);
    }
  };

  const filteredStories = useMemo(() => {
    if (!data?.stories) return [];
    if (activeCategory === 'All') return data.stories;
    return data.stories.filter((s) => (s.category || 'AI & Tech') === activeCategory);
  }, [data?.stories, activeCategory]);

  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = { All: data?.stories?.length || 0 };
    for (const s of data?.stories || []) {
      const cat = s.category || 'AI & Tech';
      counts[cat] = (counts[cat] || 0) + 1;
    }
    return counts;
  }, [data?.stories]);

  const content = (
    <div className={embedded ? 'home-news-embedded' : 'dedicated-page-shell'}>
      <section className={embedded ? 'home-news-header-card' : 'dedicated-hero news-hero'}>
        <div className="home-news-top-row">
          <div>
            <span className="dedicated-kicker">
              <Newspaper size={13} /> LIVE NEWS &amp; RIPPLE ENGINE
            </span>
            <h2>{embedded ? 'Categorized News & Ripple Signals' : 'Real-time news with 2nd-order Ripple Intelligence'}</h2>
          </div>
          {data && (
            <button type="button" className="watch-query" onClick={() => onCreateWatch(data.query)}>
              Watch topic
            </button>
          )}
        </div>

        <form className="dedicated-search-form" onSubmit={onSubmit}>
          <Search size={16} color="#94a3b8" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter news by company, product, or sector (e.g. OpenAI, iPhone 17, AI regulation)..."
            aria-label="News topic query"
          />
          <button type="submit" className="run-research-btn" disabled={busy || query.trim().length < 2}>
            {busy ? <LoaderCircle size={15} className="spinning" /> : <ArrowRight size={15} />}
            <span>{busy ? 'Loading…' : 'Update News'}</span>
          </button>
        </form>

        <div className="news-category-tabs" role="tablist" aria-label="News categories">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              type="button"
              role="tab"
              aria-selected={activeCategory === cat}
              className={`news-cat-btn ${activeCategory === cat ? 'active' : ''}`}
              onClick={() => setActiveCategory(cat)}
            >
              <span>{cat}</span>
              <small>{categoryCounts[cat] || 0}</small>
            </button>
          ))}
        </div>
      </section>

      {error && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
        </div>
      )}

      {busy && !data ? (
        <div className="research-loading-card">
          <LoaderCircle size={20} className="spinning" color="#dc2626" />
          <div>
            <b>Fetching live Google News &amp; Ripple Intelligence</b>
            <small>Pulling regional stories, thumbnails, and multi-order impact hypotheses.</small>
          </div>
        </div>
      ) : data ? (
        <div className={embedded ? '' : 'news-desk-grid'}>
          <section className="news-stories-col">
            <div className="news-card-stack">
              {filteredStories.slice(0, embedded ? 12 : 25).map((story) => {
                const isOpen = expandedRippleId === story.id;
                const trace = traces[story.id];
                const showImg = Boolean(story.thumbnail) && !brokenImages[story.id];
                return (
                  <article className="news-ripple-card" key={story.id}>
                    <div className="news-card-with-thumb">
                      {showImg && (
                        <a href={story.url} target="_blank" rel="noreferrer" className="news-thumb-link">
                          <img
                            src={story.thumbnail!}
                            alt=""
                            loading="lazy"
                            onError={() => setBrokenImages((prev) => ({ ...prev, [story.id]: true }))}
                          />
                        </a>
                      )}
                      <div className="news-card-main">
                        <div className="news-card-meta">
                          <span className="news-category-badge">{story.category || 'AI & Tech'}</span>
                          <span className="source-domain">
                            <Globe2 size={12} />
                            {story.source || story.domain}
                          </span>
                          <span>
                            <Clock3 size={12} /> {story.published_at || 'Recent'}
                          </span>
                          <span className={`synthesis-pill ${story.freshness === 'CACHED' ? 'cached' : 'live'}`}>
                            {story.freshness}
                          </span>
                        </div>

                        <a className="news-card-title" href={story.url} target="_blank" rel="noreferrer">
                          {story.title}
                          <ArrowUpRight size={15} />
                        </a>
                        {story.snippet && <p className="news-card-snippet">{story.snippet}</p>}

                        <div className="news-card-actions">
                          <button
                            type="button"
                            className={`ripple-toggle-btn ${isOpen ? 'active' : ''}`}
                            onClick={() => setExpandedRippleId(isOpen ? null : story.id)}
                          >
                            <Zap size={14} />
                            <span>{isOpen ? 'Hide Ripple Engine' : 'Ripple Engine'}</span>
                          </button>
                          <button
                            type="button"
                            className="trace-btn"
                            onClick={() => void traceRipple(story)}
                            disabled={tracingId === story.id}
                          >
                            {tracingId === story.id ? <LoaderCircle size={13} className="spinning" /> : <Activity size={13} />}
                            <span>{tracingId === story.id ? 'Tracing web…' : 'Trace ripple on web'}</span>
                          </button>
                        </div>
                      </div>
                    </div>

                    {isOpen && (
                      <div className="ripple-engine-panel">
                        <div className="ripple-engine-head">
                          <b>
                            <Sparkles size={13} /> {story.ripple.label}
                          </b>
                          <div className="ripple-tags">
                            {story.ripple.impact_areas.map((area) => (
                              <span key={area}>{area}</span>
                            ))}
                          </div>
                        </div>
                        <div className="ripple-steps">
                          <div>
                            <small>1ST-ORDER HYPOTHESIS</small>
                            <p>{story.ripple.first_order}</p>
                          </div>
                          <div>
                            <small>2ND-ORDER RIPPLE</small>
                            <p>{story.ripple.second_order}</p>
                          </div>
                          <div>
                            <small>SIGNAL TO WATCH</small>
                            <p>{story.ripple.predicted_signal}</p>
                          </div>
                          <div>
                            <small>WHAT DISPROVES IT</small>
                            <p>{story.ripple.falsifier}</p>
                          </div>
                        </div>

                        {trace && (
                          <div className="ripple-trace-box">
                            <div className="ripple-trace-head">
                              <b>Live Web Trace ({trace.results.length} sources · {trace.freshness})</b>
                              <span>{trace.note}</span>
                            </div>
                            <ul>
                              {trace.results.map((r) => (
                                <li key={r.url}>
                                  <a href={r.url} target="_blank" rel="noreferrer">
                                    {r.title} ({r.domain})
                                  </a>
                                  {r.snippet && <small>{r.snippet}</small>}
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}

              {filteredStories.length === 0 && (
                <div className="alerts-empty-box">
                  <p>No stories matched the “{activeCategory}” category for “{data.query}”. Switch to All or try another query.</p>
                </div>
              )}
            </div>
          </section>

          {!embedded && (
            <aside className="news-ripple-sidebar">
              <section className="dash-card">
                <div className="dash-card-head">
                  <div className="dash-card-title">
                    <span className="dash-card-icon rose">
                      <Zap size={15} />
                    </span>
                    <h2>Saved Watch Ripples</h2>
                  </div>
                </div>
                {data.saved_ripples.length ? (
                  <div className="saved-ripple-list">
                    {data.saved_ripples.map((rip) => (
                      <div className="saved-ripple-item" key={rip.id}>
                        <span className="saved-ripple-state">{rip.state}</span>
                        <b>{rip.story_title}</b>
                        <p>{rip.hypothesis}</p>
                        <button
                          type="button"
                          className="trace-btn"
                          disabled={savedInvestigating === rip.id}
                          onClick={() => void investigateSavedRipple(rip)}
                        >
                          {savedInvestigating === rip.id ? 'Checking web…' : 'Check follow-up signals'}
                        </button>
                        {savedTraceResults[rip.id]?.length ? (
                          <ul className="saved-ripple-links">
                            {savedTraceResults[rip.id].slice(0, 3).map((res) => (
                              <li key={res.url}>
                                <a href={res.url} target="_blank" rel="noreferrer">
                                  {res.title}
                                </a>
                              </li>
                            ))}
                          </ul>
                        ) : null}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="right-empty-note">Run a watch scan to persist 24-hour Ripple hypotheses here.</p>
                )}
              </section>
            </aside>
          )}
        </div>
      ) : null}
    </div>
  );

  return embedded ? content : <main>{content}</main>;
}
