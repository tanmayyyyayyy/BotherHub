import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Activity, ArrowRight, ArrowUpRight, Bell, Bookmark, Check, ChevronDown, CircleHelp, Clock3, ExternalLink, Globe2, Layers3, Leaf, LoaderCircle, LogOut, Menu, Plus, Search, Settings2, Sparkles, Target, TrendingUp, X, Compass, Newspaper, PackageSearch, Radio, MapPin } from 'lucide-react';
import { BotherHubMark, BeamMascot, type BeamMood } from './Brand';
import BeamAssistant from './BeamAssistant';

type Profile = { id: string; label: string; profile_type: string; objective: string; country: string; language: string; preferences: { interests: string[]; entities: string[] } };
type Watch = { id: string; label: string; objective: string; anchor_type: string; anchor: string; topic?: string; sources: string[]; active: boolean };
type Story = { id: string; title: string; event_kind: string; what_changed: string; why_may_matter: string; counter_evidence: string; tier: string; priority: number; provenance: string; created_at: string; evidence: { url: string; domain: string; published_at?: string; observed_at: string; provenance: string; snippet?: string; price_minor?: number; currency?: string; availability?: string }[]; ranking: { priority?: number; evidence_score?: number; coverage?: number; evidence_label?: string; features?: Record<string, number | null>; weights?: Record<string, number>; context_match?: Record<string, number>; why_ranked?: string[]; missing?: Record<string, string>; version?: string }; ripple?: { id: string; hypothesis: string; mechanism: string; predicted_signal: string; falsifier: string; state: string } | null };
type Scan = { scan_id: string; status: string; error?: string; calls?: { adapter: string; endpoint: string; status_code?: number; result_count: number; credits?: number; credits_source?: string; error?: string }[] };
type LoggedCall = { adapter: string; endpoint: string; status_code?: number; result_count: number; credits?: number; credits_source?: string; error?: string; params_redacted?: Record<string, string> };
type ResearchMode = 'web' | 'trends' | 'products' | 'jobs';
type ResearchSource = { url: string; title: string; snippet: string; domain: string; published_at?: string; observed_at: string; engines: string[]; price?: string | number; availability?: string; seller?: string; rating?: number | string; reviews?: string; company?: string; location?: string; job_extensions?: string[]; trend_series?: { date: string; value: number }[]; metric_value?: number; metric_change?: number; metric_label?: string; relevance: number; ranking_label: string; why_ranked: string[]; provenance: string };
type ResearchEngine = { adapter: string; endpoint: string; params: Record<string, string>; status_code?: number; latency_ms?: number; result_count: number; credits?: number; credits_source?: string; error?: string };
type ResearchData = { query: string; localized_query: string; mode: ResearchMode; searched_at: string; context: { profile_label: string; profile_type: string; objective: string; country: string; language: string; interests: string[] }; engines: ResearchEngine[]; sources: ResearchSource[]; related_watches: { id: string; label: string; topic?: string; anchor: string; shared_terms: string[] }[]; related_signals: { id: string; title: string; what_changed: string; why_may_matter: string; created_at: string; provenance: string; watch_label: string; source_url: string; domain: string; adapter: string; match_terms: string[] }[]; limits: string[] };
const API = '/api/v1';
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } });
  if (!res.ok) { let message = `Request failed (${res.status})`; try { const data = await res.json(); message = data.detail || message; } catch {} throw new Error(message); }
  return res.json();
}
const interestOptions = ['Competitor launches', 'Pricing changes', 'Product updates', 'AI & technology', 'Market news', 'Hiring signals', 'Deals & discounts', 'Reviews'];

export default function App() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [screen, setScreen] = useState<'login' | 'setup' | 'feed'>('login');
  const [email, setEmail] = useState('');
  const [loginError, setLoginError] = useState('');
  const [setupStep, setSetupStep] = useState(1);
  const [kind, setKind] = useState<'business' | 'individual'>('business');
  const [objective, setObjective] = useState('business');
  const [interests, setInterests] = useState<string[]>(['Competitor launches', 'Pricing changes']);
  const [company, setCompany] = useState('');
  const [topic, setTopic] = useState('');
  const [watches, setWatches] = useState<Watch[]>([]);
  const [stories, setStories] = useState<Story[]>([]);
  const [selected, setSelected] = useState<Story | null>(null);
  const [tier, setTier] = useState('all');
  const [search, setSearch] = useState('');
  const [researchMode, setResearchMode] = useState<ResearchMode>('web');
  const [scan, setScan] = useState<Scan | null>(null);
  const [providerReady, setProviderReady] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');
  const [showMobileNav, setShowMobileNav] = useState(false);
  const [addingWatch, setAddingWatch] = useState(false);
  const [callLog, setCallLog] = useState<LoggedCall[] | null>(null);
  const [page, setPage] = useState<'home' | 'research'>('home');
  const [research, setResearch] = useState<ResearchData | null>(null);
  const [researchBusy, setResearchBusy] = useState(false);
  const [researchError, setResearchError] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    request<{ live_scrapingdog_configured: boolean }>('/health').then((status) => setProviderReady(status.live_scrapingdog_configured)).catch(() => setProviderReady(false));
    const saved = localStorage.getItem('botherhub.profile');
    if (!saved) return;
    request<Profile[]>(`/profiles`).then((profiles) => {
      const found = profiles.find((p) => p.id === saved);
      if (found) { setProfile(found); setScreen('feed'); }
      else localStorage.removeItem('botherhub.profile');
    }).catch(() => setError('Could not reach BotherHub API. Start the backend on port 8001.'));
  }, []);

  const loadFeed = useCallback(async (who = profile, selectedTier = tier) => {
    if (!who) return;
    setError('');
    try {
      const [feed, watchList] = await Promise.all([
        request<{ items: Story[] }>(`/feed?profile_id=${encodeURIComponent(who.id)}&limit=60${selectedTier === 'all' ? '' : `&tier=${selectedTier}`}`),
        request<Watch[]>(`/watches?profile_id=${encodeURIComponent(who.id)}`),
      ]);
      setStories(feed.items); setWatches(watchList);
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load your feed.'); }
  }, [profile, tier]);

  useEffect(() => { if (screen === 'feed' && profile) void loadFeed(); }, [screen, profile, loadFeed]);

  useEffect(() => {
    if (!scan || !['running'].includes(scan.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const current = await request<Scan>(`/scans/${scan.scan_id}`); setScan(current);
        if (current.status !== 'running') { window.clearInterval(timer); setBusy(false); void loadFeed(); }
      } catch { window.clearInterval(timer); setBusy(false); }
    }, 1200);
    return () => window.clearInterval(timer);
  }, [scan?.scan_id, scan?.status, loadFeed]);

  const visibleStories = useMemo(() => stories.filter((story) => `${story.title} ${story.what_changed} ${story.why_may_matter}`.toLowerCase().includes(search.toLowerCase())), [stories, search]);
  const beamContext = useMemo(() => {
    if (page === 'research') {
      const result = research?.sources[0];
      const summary = research
        ? `“${research.query}” returned ${research.sources.length} unique source pages across ${research.engines.map((engine) => engine.adapter.replaceAll('_', ' ')).join(' and ')} for ${research.context.country.toUpperCase()}.`
        : researchError || 'Search a topic to gather public web evidence and connect it to your saved context.';
      return {
        summary,
        why: research ? `Results are ranked with a heuristic using query match, saved interests and freshness. ${research.related_watches.length ? `Related saved contexts: ${research.related_watches.map((watch) => watch.label).join(', ')}.` : 'No saved context matched this query yet.'} This is relevance ranking, not confidence.` : summary,
        evidence: research?.sources.slice(0, 3).map((source) => `${source.title} · ${source.domain} · ${source.url}`) || [],
        next: /(?:\/dp\/|\/gp\/product\/)?[A-Z0-9]{10}(?:[/?]|$)/i.test(search) ? 'Create a product watch to track new price and availability observations. Price history will need repeat scans.' : 'Use “Watch this context” to save this region-specific search, then run Scan now whenever you want an update.',
        topResult: result?.title,
      };
    }
    const first = stories[0];
    return {
      summary: first ? `Latest observed change: ${first.title}. ${first.what_changed}` : `No signals are loaded yet. You have ${watches.length} saved context${watches.length === 1 ? '' : 's'}; run Scan now to check their public sources.`,
      why: first?.why_may_matter || 'BotherHub will explain relevance after a scan returns evidence for your saved contexts.',
      evidence: first?.evidence?.slice(0, 3).map((source) => `${source.domain} · ${source.url}`) || [],
      next: 'Run Scan now to check your saved contexts. Scans run on demand in this build.',
    };
  }, [page, research, researchError, search, stories, watches]);
  const beamMood: BeamMood = researchBusy || scan?.status === 'running' ? 'investigating' : researchError || stories[0]?.event_kind === 'condition_triggered' ? 'alert' : stories.length || research?.sources.length ? 'watch' : 'quiet';

  const runResearch = async (event?: FormEvent, requestedQuery?: string, requestedMode?: ResearchMode) => {
    event?.preventDefault();
    const query = (requestedQuery ?? search).trim();
    if (requestedQuery) setSearch(requestedQuery);
    const mode = requestedMode ?? researchMode;
    if (requestedMode) setResearchMode(requestedMode);
    if (query.length < 2 || !profile) return;
    setPage('research'); setResearchBusy(true); setResearchError(''); setResearch(null);
    try {
      setResearch(await request<ResearchData>('/research', { method: 'POST', body: JSON.stringify({ profile_id: profile.id, query, mode }) }));
    } catch (e) { setResearchError(e instanceof Error ? e.message : 'Research could not run.'); setResearch(null); }
    finally { setResearchBusy(false); }
  };

  const createResearchWatch = async () => {
    if (!profile || !research) return;
    const countryNames: Record<string, string> = { in: 'India', us: 'United States', gb: 'United Kingdom' };
    const asin = research.query.match(/(?:\/dp\/|\/gp\/product\/)?([A-Z0-9]{10})(?:[/?]|$)/i)?.[1]?.toUpperCase();
    const productWatch = Boolean(asin);
    const sources = productWatch ? ['amazon_product'] : research.engines.map((engine) => engine.adapter);
    const body = { profile_id: profile.id, label: productWatch ? `Amazon product ${asin}` : research.query.slice(0, 120), objective: productWatch ? 'product' : profile.objective, anchor_type: productWatch ? 'product' : 'geo', anchor: productWatch ? asin : countryNames[profile.country] || profile.country.toUpperCase(), topic: productWatch ? null : research.query.slice(0, 160), country: profile.country, language: profile.language, sources };
    try {
      const created = await request<Watch>('/watches', { method: 'POST', body: JSON.stringify(body) });
      setWatches((current) => [created, ...current]);
      notify(`Now watching ${created.label}. Run Scan now when you want an update.`);
    } catch (e) { setResearchError(e instanceof Error ? e.message : 'Could not create this watch.'); }
  };

  const continueLogin = (event: FormEvent) => {
    event.preventDefault();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) { setLoginError('Enter a valid email to continue.'); return; }
    setLoginError(''); setScreen('setup');
  };

  const finishSetup = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError('');
    try {
      let current = profile;
      if (addingWatch && current) {
        current = await request<Profile>(`/profiles/${current.id}`, { method: 'PATCH', body: JSON.stringify({ interests, objective }) });
      } else {
        current = await request<Profile>('/profiles', { method: 'POST', body: JSON.stringify({ label: email.split('@')[0], profile_type: kind, objective, country: 'in', language: 'en', interests, entities: [] }) });
      }
      const watch = await request<Watch>('/watches', { method: 'POST', body: JSON.stringify({ profile_id: current!.id, label: company.trim(), objective, anchor_type: kind === 'business' ? 'company' : 'geo', anchor: kind === 'business' ? company.trim() : 'India', topic: (kind === 'business' ? topic : `${company} ${topic}`).trim(), country: 'in', language: 'en', sources: ['google_search', 'google_news'] }) });
      setProfile(current); setWatches((existing) => [...existing, watch]); localStorage.setItem('botherhub.profile', current!.id); setAddingWatch(false); setScreen('feed');
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not save your setup.'); }
    finally { setBusy(false); }
  };

  const scanNow = async () => {
    if (!profile || !watches.length) { setError('Add a watch before scanning.'); return; }
    setBusy(true); setError(''); setScan(null);
    try { const created = await request<Scan>('/scans', { method: 'POST', body: JSON.stringify({ profile_id: profile.id, watch_ids: watches.map((w) => w.id), mode: 'live' }) }); setScan(created); }
    catch (e) { setBusy(false); setError(e instanceof Error ? e.message : 'Scan could not start.'); }
  };

  const openCallLog = async () => {
    if (!scan?.scan_id) return;
    try { setCallLog(await request<LoggedCall[]>(`/calls?scan_id=${encodeURIComponent(scan.scan_id)}`)); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load the request log.'); }
  };

  const signOut = () => { localStorage.removeItem('botherhub.profile'); setProfile(null); setScreen('login'); setStories([]); setWatches([]); setScan(null); };
  const notify = (text: string) => { setToast(text); window.setTimeout(() => setToast(''), 2600); };
  const saveStory = async (story: Story) => {
    if (!profile) return;
    try { await request(`/stories/${story.id}/feedback`, { method: 'POST', body: JSON.stringify({ profile_id: profile.id, action: 'save' }) }); notify('Saved to your reading list.'); }
    catch (e) { notify(e instanceof Error ? e.message : 'Could not save this story.'); }
  };

  if (screen === 'login') return <Login email={email} setEmail={setEmail} error={loginError} onContinue={continueLogin} onDemo={() => { setEmail('founder@botherhub.demo'); setScreen('setup'); }} />;
  if (screen === 'setup') return <Setup step={setupStep} setStep={setSetupStep} kind={kind} setKind={setKind} setObjective={setObjective} interests={interests} setInterests={setInterests} company={company} setCompany={setCompany} topic={topic} setTopic={setTopic} busy={busy} error={error} onSubmit={finishSetup} />;

  return <div className="app-shell">
    <aside className={`sidebar${showMobileNav ? ' sidebar-open' : ''}`}>
      <div className="brand"><span className="brand-mark"><BotherHubMark size={38} /></span><span>BotherHub</span></div>
      <div className="workspace-label">YOUR INTELLIGENCE</div>
      <nav className="side-nav" aria-label="Main navigation">
        <button className={`nav-item ${tier === 'all' ? 'is-active' : ''}`} onClick={() => setTier('all')}><Layers3 size={17} /> For you {tier === 'all' && <span className="nav-dot" />}</button>
        <button className={`nav-item ${tier === 'high' ? 'is-active' : ''}`} onClick={() => setTier('high')}><Activity size={17} /> High signal {tier === 'high' && <span className="nav-dot" />}</button>
        <button className={`nav-item ${tier === 'quiet' ? 'is-active' : ''}`} onClick={() => setTier('quiet')}><Bell size={17} /> Quiet {tier === 'quiet' && <span className="nav-dot" />}</button>
      </nav>
      <div className="watch-section-head"><span>MY CONTEXTS</span><button title="Add a context" onClick={() => { setAddingWatch(true); setKind(profile?.profile_type === 'individual' ? 'individual' : 'business'); setObjective(profile?.objective || 'business'); setInterests(profile?.preferences?.interests || []); setSetupStep(2); setCompany(''); setTopic(''); setScreen('setup'); }}><Plus size={16} /></button></div><p className="context-sidebar-note">What you want BotherHub to watch</p>
      <div className="watch-list">{watches.map((watch) => <div className="watch-mini" key={watch.id}><span className="watch-orb"><Target size={14} /></span><span><b>{watch.label}</b><small>{watch.topic || watch.anchor}</small></span></div>)}</div>
      <div className="sidebar-bottom"><div className="profile-chip"><span className="avatar">{profile?.label?.slice(0, 1).toUpperCase() || 'B'}</span><span className="profile-copy"><b>{profile?.label}</b><small>{profile?.profile_type === 'business' ? 'Founder' : 'Personal feed'}</small></span><button aria-label="Sign out" title="End local demo session" onClick={signOut}><LogOut size={16} /></button></div><p className="local-note"><span /> Local demo session · no account auth</p></div>
    </aside>
    {showMobileNav && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setShowMobileNav(false)} />}
    <main className="main-area">
      <header className="topbar"><button className="icon-button mobile-menu" aria-label="Open menu" onClick={() => setShowMobileNav(true)}><Menu size={19} /></button><div className="breadcrumb"><button onClick={() => { setPage('home'); setSearch(''); setSearchOpen(false); }}>Your feed</button><span>/</span><b>{page === 'research' ? 'Research' : tier === 'all' ? 'For you' : tier === 'high' ? 'High signal' : 'Quiet'}</b></div><div className="top-actions"><form className={`searchbox${searchOpen ? ' searchbox-open' : ''}`} onSubmit={(event) => void runResearch(event)}><Search className="search-icon" size={16} /><button className="search-toggle" type="button" aria-label="Open search" onClick={() => { setSearchOpen(true); setPage('research'); }}><Search size={17} /></button><input autoFocus={searchOpen} value={search} onChange={(e) => setSearch(e.target.value)} onFocus={() => setPage('research')} placeholder="Search a topic, company, product or market…" aria-label="Search the public web" /><button className="search-submit" type="submit" aria-label="Search" disabled={researchBusy}><ArrowRight size={15} /></button><kbd>⌘ K</kbd></form><button className="icon-button" title="How BotherHub works" onClick={() => notify('Search combines live Google Search and Google News results, then connects them to your saved interests and prior scans. Relevance is a heuristic.')}><CircleHelp size={18} /></button><button className="avatar top-avatar" title={profile?.label}>{profile?.label?.slice(0, 1).toUpperCase()}</button></div></header>
      {page === 'research' ? <ResearchPage profile={profile!} query={search} mode={researchMode} setMode={setResearchMode} data={research} busy={researchBusy} error={researchError} onSearch={(preset, mode) => void runResearch(undefined, preset, mode)} onWatch={() => void createResearchWatch()} watches={watches} onOpenSignal={(story) => setSelected(story)} /> : <div className="feed-wrap">
        <div className="feed-heading"><div className="feed-heading-copy"><div className="date-line">{todayLabel()}</div><h1>Your signal, <em>in context.</em></h1><p>Changes from across the web, filtered through what matters to you.</p><div className="hero-watchline"><Target size={14} /> Following {watches.length} watch{watches.length === 1 ? '' : 'es'} <span>·</span> {profile?.profile_type === 'business' ? 'Founder lens' : 'Personal lens'}</div></div><div className="feed-hero-art"><SignalArt /></div><button className="scan-button" onClick={() => void scanNow()} disabled={busy}><span className={busy ? 'scan-orbit spinning' : 'scan-orbit'}><Activity size={16} /></span>{busy ? 'Scanning…' : 'Scan now'} <ArrowRight size={15} /></button></div>
        <div className="refresh-line"><Clock3 size={13} /><span>{scan?.status === 'complete' ? 'Just refreshed' : scan?.status === 'partial' ? 'Scan finished with some source errors' : providerReady === false ? 'Scrapingdog key not configured · live scans unavailable' : 'On-demand monitoring'}</span><i />{watches.length} active watch{watches.length === 1 ? '' : 'es'}<button onClick={() => notify('BotherHub scans when you ask. Continuous monitoring is on the roadmap.')}>How scanning works</button></div>
        {error && <div className="error-banner" role="alert"><X size={16} />{error}<button onClick={() => setError('')}>Dismiss</button></div>}
        {scan && scan.status !== 'running' && <div className={`scan-result ${scan.status}`}><span>{scan.status === 'complete' ? 'Scan complete' : scan.status === 'partial' ? 'Scan partially complete' : 'Scan failed'} · {scan.calls?.length || 0} source requests{scan.error ? ` · ${scan.error}` : ''}</span><button onClick={() => void openCallLog()}>View call log</button></div>}
        <section className="feed-content">
          <div className="feed-column">
            <div className="feed-tabs"><button className={tier === 'all' ? 'selected' : ''} onClick={() => setTier('all')}>All signals <span>{stories.length}</span></button><button className={tier === 'high' ? 'selected' : ''} onClick={() => setTier('high')}>High signal</button><button className={tier === 'quiet' ? 'selected' : ''} onClick={() => setTier('quiet')}>Quiet</button><div className="sort-control"><span>Relevant first</span><ChevronDown size={14} /></div></div>
            {visibleStories.length ? <div className="story-list">{visibleStories.map((story, index) => <article key={story.id} className={`story ${index === 0 ? 'story-featured' : ''}`}>
              <div className="story-meta"><span className={`signal-tag ${story.tier}`}>{story.tier === 'high' ? <><span className="pulse" /> High signal</> : story.tier === 'worth_noting' ? 'Worth noting' : story.tier === 'quiet' ? 'Quiet' : 'On radar'}</span><span className="meta-sep">·</span><span>{story.evidence?.[0]?.domain || 'Web source'}</span><span className="meta-sep">·</span><span>{timeAgo(story.created_at)}</span><span className={`source-pill ${story.provenance}`}>{story.provenance === 'seeded' ? 'SAMPLE' : 'LIVE'}</span></div>
              <button className="story-title" onClick={() => setSelected(story)}>{story.title}</button>
              <p className="story-change">{story.what_changed}</p>
              {index === 0 && <p className="story-why">{story.why_may_matter}</p>}
              <div className="story-foot"><button onClick={() => setSelected(story)}><span className="evidence-icon"><ExternalLink size={14} /></span>View evidence</button><span className="confidence"><span className="confidence-mark">{Math.round(story.priority)}</span> Bother Score · heuristic</span><button className="save-story" title="Save story" aria-label="Save story" onClick={() => void saveStory(story)}><Bookmark size={15} /></button></div>
            </article>)}</div> : <div className="empty-feed"><div className="empty-art"><BeamMascot mood="quiet" size={90} /></div><h2>{stories.length ? 'Nothing in this view yet.' : 'Your first scan is one click away.'}</h2><p>{stories.length ? 'Try another signal tab or scan again for updates.' : 'BotherHub will look for public web changes around your watch and bring back the evidence.'}</p><button className="scan-button" onClick={() => void scanNow()} disabled={busy}><Activity size={16} />{busy ? 'Scanning…' : 'Scan now'}</button><span>Live source results only appear after a successful Scrapingdog scan.</span></div>}
          </div>
          <aside className="right-rail"><section className="rail-block"><div className="rail-title"><h2>Your focus</h2><Settings2 size={16} /></div><p className="focus-summary">{profile?.objective === 'business' ? 'Competitor intelligence' : profile?.objective === 'product' ? 'Product & price watch' : 'Personal interests'}</p><div className="interest-list">{profile?.preferences?.interests?.slice(0, 5).map((item) => <span key={item}>{item}</span>)}</div></section><section className="rail-block"><div className="rail-title"><h2>In your orbit</h2><Globe2 size={16} /></div>{watches.map((watch) => <div className="orbit-row" key={watch.id}><span className="orbit-icon"><Target size={15} /></span><span><b>{watch.label}</b><small>{watch.topic || watch.anchor}</small></span><ArrowUpRight size={15} /></div>)}<button className="add-watch" onClick={() => { setAddingWatch(true); setKind(profile?.profile_type === 'individual' ? 'individual' : 'business'); setObjective(profile?.objective || 'business'); setInterests(profile?.preferences?.interests || []); setSetupStep(2); setCompany(''); setTopic(''); setScreen('setup'); }}><Plus size={15} /> Track another</button></section><section className="quiet-note"><div className="quiet-icon"><Leaf size={17} /></div><div><b>Less noise. Better timing.</b><p>We keep observed changes separate from what they might mean. You decide what to do next.</p></div></section></aside>
        </section>
        <footer className="page-footer"><span>BotherHub</span><span>Public web signals · Evidence linked · Confidence is heuristic</span></footer>
      </div>}
    </main>
    {selected && <StoryPanel story={selected} profileId={profile!.id} onClose={() => setSelected(null)} notify={notify} />}
    {callLog && <CallLogPanel calls={callLog} onClose={() => setCallLog(null)} />}
    <BeamAssistant context={beamContext} mood={beamMood} />
    {toast && <div className="toast" role="status">{toast}</div>}
  </div>;
}

function ResearchPage({ profile, query, mode, setMode, data, busy, error, onSearch, onWatch, watches, onOpenSignal }: { profile: Profile; query: string; mode: ResearchMode; setMode: (mode: ResearchMode) => void; data: ResearchData | null; busy: boolean; error: string; onSearch: (preset?: string, mode?: ResearchMode) => void; onWatch: () => void; watches: Watch[]; onOpenSignal: (story: Story) => void }) {
  const [filter, setFilter] = useState('all');
  useEffect(() => setFilter('all'), [data?.searched_at]);
  const sources = data?.sources.filter((source) => filter === 'all' || source.engines.includes(filter)) || [];
  const countryName: Record<string, string> = { in: 'India', us: 'United States', gb: 'United Kingdom' };
  const queryAsin = query.match(/(?:\/dp\/|\/gp\/product\/)?([A-Z0-9]{10})(?:[/?]|$)/i)?.[1]?.toUpperCase();
  const watched = watches.some((watch) => watch.active && (watch.label.toLowerCase() === query.trim().toLowerCase() || Boolean(queryAsin && watch.anchor.toUpperCase() === queryAsin)));
  const adapterName = (value: string) => ({ google_search: 'Google Search', google_news: 'Google News', google_trends: 'Google Trends', google_shopping: 'Google Shopping', google_jobs: 'Google Jobs', amazon_product: 'Amazon Product' }[value] || value.replaceAll('_', ' '));
  const modes: { id: ResearchMode; label: string; icon: typeof Search; detail: string; credits: string }[] = [
    { id: 'web', label: 'Web & News', icon: Globe2, detail: 'Company, market and public web changes', credits: '~10 credits' },
    { id: 'trends', label: 'Trend movement', icon: TrendingUp, detail: 'Google Trends relative interest over time', credits: '~10 credits' },
    { id: 'products', label: 'Product prices', icon: PackageSearch, detail: 'Shopping listings, or exact Amazon ASIN', credits: '5–10 credits' },
    { id: 'jobs', label: 'Hiring signals', icon: Activity, detail: 'Public job listings by company and location', credits: '~5 credits' },
  ];
  const signalStory = (signal: ResearchData['related_signals'][number]): Story => ({
    id: signal.id, title: signal.title, event_kind: 'changed', what_changed: signal.what_changed,
    why_may_matter: signal.why_may_matter, counter_evidence: '', tier: 'worth_noting', priority: 0,
    provenance: signal.provenance, created_at: signal.created_at,
    evidence: [{ url: signal.source_url, domain: signal.domain, observed_at: signal.created_at, provenance: signal.provenance }],
    ranking: { evidence_label: 'heuristic' },
  });

  return <div className="research-wrap">
    <section className="research-heading">
      <div className="research-heading-copy"><div className="research-location"><Compass size={15} /> {countryName[profile.country] || profile.country.toUpperCase()} · {profile.profile_type === 'business' ? 'Business lens' : 'Personal lens'}</div>
        <h1>{data ? <>The web around <em>{data.query}</em></> : <>Explore a topic<br /><em>in context.</em></>}</h1>
        <p>Choose the signal you want to investigate. Results are localized to {countryName[profile.country] || profile.country.toUpperCase()} and ranked against your interests.</p>
      </div>
      <button className="research-run" onClick={() => onSearch(undefined, mode)} disabled={busy || query.trim().length < 2}>{busy ? <><LoaderCircle size={16} className="spinning" /> Searching…</> : <><Search size={16} /> Run research <ArrowRight size={15} /></>}</button>
    </section>
    <section className="research-mode-picker" aria-label="Choose research signal">
      <div className="research-mode-options" role="group" aria-label="Research mode">{modes.map((item) => { const Icon = item.icon; return <button key={item.id} className={mode === item.id ? 'active' : ''} aria-pressed={mode === item.id} onClick={() => setMode(item.id)}><Icon size={15} /><span><b>{item.label}</b><small>{item.detail}</small></span></button>; })}</div>
      <div className="research-mode-budget"><span>ESTIMATED COST</span><b>{mode === 'products' && /(?:\/dp\/|\/gp\/product\/)?[A-Z0-9]{10}(?:[/?]|$)/i.test(query) ? '~1 credit · Amazon Product' : modes.find((item) => item.id === mode)?.credits}</b><small>per request · provider estimate</small></div>
    </section>
    {error && <div className="error-banner" role="alert"><X size={16} />{error}</div>}
    {busy && <div className="research-loading"><span className="scan-orbit spinning"><Activity size={16} /></span><div><b>Gathering context</b><small>Checking web and news sources, then matching your saved context.</small></div></div>}
    {!data && !busy && !error && <div className="research-empty"><div className="empty-art"><Compass size={25} /></div><h2>Search beyond the headline.</h2><p>Try a live query. BotherHub selects a source designed for the signal you chose, then connects results to your saved context.</p><div className="playground-prompts"><button onClick={() => onSearch('AI agent launches', 'web')}>Company / market movement <ArrowRight size={13} /></button><button onClick={() => onSearch('electric vehicle demand', 'trends')}>Emerging topic <ArrowRight size={13} /></button><button onClick={() => onSearch('wireless headphones', 'products')}>Product price comparison <ArrowRight size={13} /></button><button onClick={() => onSearch('AI engineer', 'jobs')}>Hiring activity <ArrowRight size={13} /></button></div></div>}
    {data && <>
      <div className="research-meta"><span><Clock3 size={13} /> Searched {new Date(data.searched_at).toLocaleString()}</span><i />{data.sources.length} unique source{data.sources.length === 1 ? '' : 's'} after URL deduplication <span>{modes.find((item) => item.id === data.mode)?.label || 'Web research'} · {countryName[data.context.country] || data.context.country.toUpperCase()}</span><span className="research-heuristic">Relevance ranking · heuristic</span></div>
      {data.engines.some((engine) => engine.error) && <div className="provider-warning" role="status"><Activity size={15} /><span><b>{data.engines.filter((engine) => engine.error).map((engine) => adapterName(engine.adapter)).join(', ')} could not respond on this request.</b> Available source results are shown below; BotherHub does not fill in missing provider data.</span></div>}
      <div className="research-layout">
        <section className="research-results">
          <div className="research-section-head"><div><h2>Evidence gathered</h2><p>Pages found by the selected live sources</p></div><button className="watch-query" onClick={onWatch} disabled={watched || busy}>{watched ? <><Check size={15} /> Watching</> : <><Plus size={15} /> {/(?:\/dp\/|\/gp\/product\/)?[A-Z0-9]{10}(?:[/?]|$)/i.test(query) ? 'Watch price & stock' : 'Watch this context'}</>}</button></div>
          <div className="engine-strip" aria-label="Search engine results">
            {data.engines.map((engine) => <div className={`engine-state ${engine.error ? 'engine-error' : 'engine-ok'}`} key={engine.adapter}>
              {engine.adapter === 'google_news' ? <Newspaper size={15} /> : engine.adapter === 'amazon_product' ? <PackageSearch size={15} /> : <Globe2 size={15} />}
              <span><b>{adapterName(engine.adapter)}</b><small>{engine.error ? 'Request failed' : `${engine.result_count} results · ${engine.latency_ms ?? '—'} ms · ~${engine.credits ?? '—'} credits est.`}</small></span>
              {engine.error && <span className="engine-help" title={engine.error}><CircleHelp size={14} /></span>}
            </div>)}
          </div>
          <details className="research-trace"><summary>View request trace</summary>{data.engines.map((engine) => <div key={engine.adapter}><b>{adapterName(engine.adapter)}</b><code>{engine.endpoint} · {Object.entries(engine.params).map(([key, value]) => `${key}=${value}`).join(' · ')}</code><span>{engine.status_code ? `HTTP ${engine.status_code}` : 'No HTTP response'} · {engine.credits ?? '—'} documented credits estimate</span>{engine.error && <small>{engine.error}</small>}</div>)}</details>
          <div className="research-filters" aria-label="Filter research sources">
            {[['all', 'All sources'], ['google_search', 'Web'], ['google_news', 'News'], ['google_trends', 'Trends'], ['google_shopping', 'Shopping'], ['google_jobs', 'Jobs'], ['amazon_product', 'Amazon']].filter(([id]) => id === 'all' || data.engines.some((engine) => engine.adapter === id)).map(([id, label]) => <button key={id} className={filter === id ? 'active' : ''} onClick={() => setFilter(id)}>{label}{id === 'all' && <span>{data.sources.length}</span>}</button>)}
          </div>
          {sources.length ? <div className="research-source-list">{sources.map((source) => <article className="research-source" key={source.url}>
            <div className="research-source-top"><span className="source-domain"><Globe2 size={13} />{source.domain}</span><span>{source.published_at ? `Published ${source.published_at}` : `Seen ${timeAgo(source.observed_at)}`}</span><span className="source-engine-tags">{source.engines.map((engine) => <i key={engine}>{adapterName(engine)}</i>)}</span></div>
            <a className="research-source-title" href={source.url} target="_blank" rel="noreferrer">{source.title}<ArrowUpRight size={16} /></a>
            {source.snippet && <p>{source.snippet}</p>}
            {source.trend_series?.length ? <TrendChart source={source} /> : null}
            {(source.price || source.availability || source.seller || source.rating) && <div className="product-observation"><PackageSearch size={14} />Observed listing {source.price != null && <b>{source.price}</b>}{source.availability && source.availability !== 'unknown' && <span>{source.availability}</span>}{source.seller && <span>Seller: {source.seller}</span>}{source.rating != null && <span>Rating {source.rating}{source.reviews ? ` · ${source.reviews} reviews` : ''}</span>}<small>Point-in-time result · repeat scans establish history</small></div>}
            {source.company && <div className="job-observation"><b>{source.company}</b>{source.location && <span>{source.location}</span>}{source.job_extensions?.length ? <small>{source.job_extensions.join(' · ')}</small> : null}</div>}
            <div className="research-source-foot"><span>Relevance: {source.relevance.toFixed(0)} <small>heuristic</small></span><span>{source.why_ranked.join(' · ')}</span><a href={source.url} target="_blank" rel="noreferrer">Open source <ArrowRight size={13} /></a></div>
          </article>)}</div> : <div className="research-no-results"><Search size={20} /><b>{data.engines.every((engine) => engine.error) ? 'Search sources could not be reached.' : filter === 'all' ? 'No source pages were returned.' : `No ${filter === 'google_news' ? 'news' : filter === 'amazon_product' ? 'product' : 'web'} results in this search.`}</b><span>{data.engines.find((engine) => engine.error)?.error || 'Try a more specific query or scan again later.'}</span></div>}
        </section>
        <aside className="research-context">
          <section className="context-block"><div className="context-title"><Layers3 size={16} /><h2>Your lens</h2></div><p>Results are ranked for <b>{data.context.profile_label}</b> using this {profile.profile_type === 'business' ? 'business' : 'personal'} profile.</p><div className="context-chips">{data.context.interests.length ? data.context.interests.map((interest) => <span key={interest}>{interest}</span>) : <span>No interests added yet</span>}</div></section>
          <section className="context-block"><div className="context-title"><Target size={16} /><h2>Connected contexts</h2></div>{data.related_watches.length ? data.related_watches.map((watch) => <div className="context-link" key={watch.id}><span className="context-link-icon"><Radio size={14} /></span><span><b>{watch.label}</b><small>{watch.topic || watch.anchor}</small><i>Shared terms: {watch.shared_terms.join(', ')}</i></span></div>) : <p className="context-muted">No saved watch shares terms with this query yet. You can still follow this topic.</p>}</section>
          <section className="context-block"><div className="context-title"><Activity size={16} /><h2>Previously observed</h2></div>{data.related_signals.length ? data.related_signals.slice(0, 4).map((signal) => <button className="context-signal" key={signal.id} onClick={() => onOpenSignal(signalStory(signal))}><span className="context-signal-top"><MapPin size={12} />{signal.watch_label} · {timeAgo(signal.created_at)}</span><b>{signal.title}</b><small>{signal.match_terms.join(', ')} · {signal.provenance === 'seeded' ? 'Sample record' : 'Past BotherHub scan'}</small></button>) : <p className="context-muted">No matching signals from your earlier BotherHub scans. New search results remain separate from past observations.</p>}</section>
          <p className="research-limit">Live results are evidence from this request. Saved interests shape ranking, not source facts. Trends are a relative 0–100 search-interest index, not query volume. Exact Amazon price and stock checks need an ASIN; history needs repeat scans.</p>
        </aside>
      </div>
    </>}
  </div>;
}

function TrendChart({ source }: { source: ResearchSource }) {
  const series = source.trend_series || [];
  const points = series.map((point, index) => `${36 + (index / Math.max(series.length - 1, 1)) * 520},${132 - Math.max(0, Math.min(100, point.value)) * 1.12}`).join(' ');
  return <div className="trend-observation"><div className="trend-observation-head"><b>{source.metric_label || 'Google Trends relative index (0–100)'}</b><span>{source.metric_value ?? '—'}{source.metric_change != null && <em>{source.metric_change > 0 ? '+' : ''}{source.metric_change} points vs prior interval</em>}</span></div><svg viewBox="0 0 580 156" role="img" aria-label={`Google Trends relative interest over ${series.length} periods, current index ${source.metric_value ?? 'unknown'}`}><line x1="36" y1="20" x2="36" y2="132" /><line x1="36" y1="132" x2="560" y2="132" /><line className="trend-guide" x1="36" y1="76" x2="560" y2="76" /><text x="7" y="24">100</text><text x="15" y="80">50</text><text x="23" y="136">0</text>{series.length > 1 && <polyline points={points} />}{series.length === 1 && <circle cx="36" cy={132 - Math.max(0, Math.min(100, series[0].value)) * 1.12} r="4" />}<text x="36" y="151">{series[0]?.date || 'First interval'}</text><text x="560" y="151" textAnchor="end">{series[series.length - 1]?.date || 'Latest interval'}</text></svg><small>Relative search interest; 100 is the peak within the selected period. This is not absolute search volume.</small></div>;
}

function Login({ email, setEmail, error, onContinue, onDemo }: { email: string; setEmail: (s: string) => void; error: string; onContinue: (e: FormEvent) => void; onDemo: () => void }) {
  return <main className="auth-page"><header className="auth-top"><div className="auth-brand"><span className="brand-mark"><BotherHubMark size={38} /></span>BotherHub</div><span className="auth-top-note">A quieter way to watch the web <span>↗</span></span></header><div className="auth-layout"><section className="auth-copy"><div className="auth-eyebrow"><span /> THE WEB, WITH CONTEXT</div><h1>Notice what<br />changes <em>for you.</em></h1><p>One personal feed for the public signals that shape your next move — from competitor pricing to the interests you follow.</p><div className="auth-proof"><span><Check size={15} /> Sources attached to every signal</span><span><Check size={15} /> Your goals shape what rises</span><span><Check size={15} /> No constant monitoring claims</span></div><div className="login-signal-art"><SignalArt /><div className="signal-caption"><span>ONE WEB</span><i /> <span>YOUR POINT OF VIEW</span></div></div></section><section className="auth-card"><div className="auth-symbol"><BotherHubMark size={49} /></div><span className="auth-card-label">YOUR PERSONAL INTELLIGENCE FEED</span><h2>Welcome to your signal.</h2><p>Start with your email. No password or account is created in this local demo.</p><form onSubmit={onContinue}><label htmlFor="email">Email address</label><input id="email" type="email" autoComplete="email" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} required />{error && <div className="field-error" role="alert">{error}</div>}<button className="primary-action" type="submit">Set up my feed <ArrowRight size={17} /></button></form><div className="auth-divider"><span>OR</span></div><button className="demo-action" onClick={onDemo}>Explore the founder demo <ArrowUpRight size={16} /></button><p className="auth-foot"><span className="local-indicator" /> Local demo session · No account authentication</p></section></div><div className="auth-bottom"><span>Built around what matters to you.</span><span>Public web data · Evidence first</span></div></main>;
}

function Setup({ step, setStep, kind, setKind, setObjective, interests, setInterests, company, setCompany, topic, setTopic, busy, error, onSubmit }: { step: number; setStep: (n: number) => void; kind: 'business' | 'individual'; setKind: (s: 'business' | 'individual') => void; setObjective: (s: string) => void; interests: string[]; setInterests: (s: string[]) => void; company: string; setCompany: (s: string) => void; topic: string; setTopic: (s: string) => void; busy: boolean; error: string; onSubmit: (e: FormEvent) => void }) {
  const toggle = (item: string) => setInterests(interests.includes(item) ? interests.filter((x) => x !== item) : [...interests, item]);
  return <main className="setup-page"><header className="setup-top"><div className="brand"><span className="brand-mark"><BotherHubMark size={38} /></span>BotherHub</div><span>Personalize your feed</span></header><div className="setup-progress"><div className="progress-steps"><span className={step >= 1 ? 'on' : ''}>01 <b>Your lens</b></span><i className={step >= 2 ? 'on' : ''} /><span className={step >= 2 ? 'on' : ''}>02 <b>Your first watch</b></span></div></div><div className="setup-layout"><aside className="setup-story"><div className="setup-story-top"><span>HOW BOTHERHUB WORKS</span><span><Activity size={14} /> YOUR SIGNAL PATH</span></div><h2>{step === 1 ? <>The web is wide.<br /><em>Your lens makes<br />it useful.</em></> : <>Start with one<br /><em>signal worth<br />watching.</em></>}</h2><p>{step === 1 ? 'Choose what you care about. BotherHub uses that context to decide which public changes deserve your attention.' : 'A focused company or topic gives every search a clear anchor. You choose when to run a scan.'}</p><div className="setup-signal-visual"><SignalArt /></div><div className="setup-path"><span className={step === 1 ? 'path-current' : ''}>YOUR LENS</span><i /><span className={step === 2 ? 'path-current' : ''}>A WATCH</span><i /><span>YOUR FEED</span></div><div className="setup-honesty"><span className="honesty-dot" /><span>Observed web facts stay separate from inferred meaning.</span></div></aside><section className="setup-content">
    {step === 1 ? <><div className="setup-overline">A FEED THAT STARTS WITH YOU</div><h1>What do you want<br />to stay <em>ahead of?</em></h1><p className="setup-intro">Choose a lens. You can tune your interests whenever you like.</p><div className="persona-options"><button className={`persona-choice ${kind === 'business' ? 'chosen' : ''}`} onClick={() => { setKind('business'); setObjective('business'); }}><span className="persona-symbol"><TrendingUp size={21} /></span><span><b>My business</b><small>Competitors, launches and market moves</small></span><span className="radio-mark" /></button><button className={`persona-choice ${kind === 'individual' ? 'chosen' : ''}`} onClick={() => { setKind('individual'); setObjective('news'); }}><span className="persona-symbol"><Sparkles size={21} /></span><span><b>My interests</b><small>Topics, opportunities and the wider web</small></span><span className="radio-mark" /></button></div><div className="setup-subhead"><h2>What matters to you?</h2><span>Select a few</span></div><div className="interest-chips">{interestOptions.map((item) => <button key={item} className={interests.includes(item) ? 'chosen' : ''} aria-pressed={interests.includes(item)} onClick={() => toggle(item)}>{interests.includes(item) && <Check size={14} />}{item}</button>)}</div><button className="primary-action setup-next" onClick={() => setStep(2)}>Next: set your first watch <ArrowRight size={17} /></button></> : <><div className="setup-overline">MAKE IT SPECIFIC</div><h1>What should we<br /><em>keep an eye on?</em></h1><p className="setup-intro">An anchored search gives your feed a useful starting point. You can add more later.</p><form onSubmit={onSubmit} className="watch-form"><label htmlFor="watch-anchor">{kind === 'business' ? 'Company or competitor name' : 'Place, topic or entity'}</label><input id="watch-anchor" value={company} onChange={(e) => setCompany(e.target.value)} placeholder={kind === 'business' ? 'e.g. A competitor brand' : 'e.g. Jaipur, electric vehicles'} required minLength={2} /><label htmlFor="watch-topic">{kind === 'business' ? 'What should we look for?' : 'What interests you about it?'}</label><input id="watch-topic" value={topic} onChange={(e) => setTopic(e.target.value)} placeholder={kind === 'business' ? 'e.g. new product launches, pricing' : 'e.g. hiring, policy changes, launches'} required /><div className="source-explainer"><Globe2 size={18} /><span><b>Public web sources</b><small>Google Search + Google News · India · English</small></span><span className="source-check"><Check size={14} /></span></div>{error && <div className="field-error" role="alert">{error}</div>}<div className="setup-actions"><button className="text-action" type="button" onClick={() => setStep(1)}>Back</button><button className="primary-action" type="submit" disabled={busy}>{busy ? <><LoaderCircle className="spinning" size={17} /> Saving…</> : <>Create my feed <ArrowRight size={17} /></>}</button></div><p className="scan-explainer">Creating a watch makes no web requests. You choose when to scan.</p></form></>}
  </section></div><footer className="setup-footer"><span><LockBadge /> Your preferences stay in this local demo database.</span><button type="button" onClick={() => setStep(step === 1 ? 2 : 1)}>{step === 1 ? 'Skip for now' : 'Change interests'}</button></footer></main>;
}

function SignalArt() { return <svg className="signal-svg" viewBox="0 0 560 210" fill="none" aria-hidden="true"><path d="M0 155C72 155 79 71 145 71S222 166 285 166s68-98 136-98 67 52 139 52"/><path d="M0 178c66 0 94-57 147-57s75 61 139 61 82-58 136-58 73 30 138 30"/><path d="M0 132c58 0 92-91 146-91s77 103 139 103 87-82 136-82 81 43 139 43"/><circle cx="145" cy="71" r="6"/><circle cx="285" cy="166" r="7"/><circle cx="421" cy="68" r="6"/><circle cx="145" cy="121" r="3"/><circle cx="421" cy="124" r="3"/><path className="signal-axis" d="M0 198h560"/></svg>; }

function LockBadge() { return <span className="tiny-lock">◈</span>; }
function StoryPanel({ story, profileId, onClose, notify }: { story: Story; profileId: string; onClose: () => void; notify: (s: string) => void }) {
  const [rewind, setRewind] = useState<{ available: boolean; message?: string; snapshots: { title: string; observed_at: string; snippet?: string; price_minor?: number | null; currency?: string | null; availability?: string | null }[] } | null>(null);
  const [loading, setLoading] = useState(false);
  const evidence = story.evidence?.[0];
  const snapshots = rewind?.snapshots || [];
  const previous = snapshots.length > 1 ? snapshots[snapshots.length - 2] : null;
  const current = snapshots[snapshots.length - 1];
  const comparablePrices = previous?.price_minor != null && current?.price_minor != null && previous.currency === current.currency;
  const priceChange = comparablePrices ? current.price_minor! - previous.price_minor! : null;
  const loadRewind = async () => { setLoading(true); try { setRewind(await request(`/stories/${story.id}/rewind`)); } catch (e) { notify(e instanceof Error ? e.message : 'Could not load history.'); } finally { setLoading(false); } };
  const feedback = async (action: string) => { try { await request(`/stories/${story.id}/feedback`, { method: 'POST', body: JSON.stringify({ profile_id: profileId, action }) }); notify('Thanks — your feedback was saved.'); } catch (e) { notify(e instanceof Error ? e.message : 'Feedback could not be saved.'); } };
  return <><button className="drawer-scrim" aria-label="Close story" onClick={onClose} /><aside className="story-drawer" role="dialog" aria-modal="true" aria-labelledby="story-panel-title"><header><span className="drawer-label"><Activity size={15} /> SIGNAL DETAIL</span><button className="icon-button" onClick={onClose} aria-label="Close"><X size={19} /></button></header><div className="drawer-body"><span className={`signal-tag ${story.tier}`}>{story.tier === 'high' ? 'High signal' : story.tier === 'worth_noting' ? 'Worth noting' : story.tier === 'quiet' ? 'Quiet' : 'On radar'}</span><h2 id="story-panel-title">{story.title}</h2><p className="drawer-time">Observed {timeAgo(story.created_at)} · {story.provenance === 'seeded' ? 'Sample data' : 'Live scan'}</p><section className="detail-section"><h3>What changed</h3><p>{story.what_changed}</p><small>Observed fact · {story.provenance}</small></section><section className="detail-section"><h3>Why it may matter</h3><p>{story.why_may_matter}</p><small>Interpretation · heuristic, not a verified outcome</small></section>{story.ranking?.priority !== undefined ? <section className="score-explainer"><div className="score-explainer-head"><span><b>{Math.round(story.ranking?.priority ?? story.priority)}</b><small>Bother Score</small></span><div><strong>Why this ranked</strong><small>Transparent relevance heuristic · {story.ranking?.version || 'version unavailable'}</small></div></div><div className="score-reasons">{(story.ranking?.why_ranked || []).map((reason) => <span key={reason}><Check size={12} />{reason}</span>)}</div><div className="score-breakdown">{Object.entries(story.ranking?.context_match || {}).map(([key, value]) => <div key={key}><span>{key.replaceAll('_', ' ')}</span><b>{Math.round((value || 0) * 100)}%</b></div>)}</div><small className="score-foot">Evidence coverage {Math.round((story.ranking?.coverage || 0) * 100)}% · Evidence support {Math.round(story.ranking?.evidence_score || 0)}/100 heuristic. Neither is a probability of impact.</small></section> : <p className="score-unavailable">Ranking breakdown was not included with this linked historical signal.</p>}{story.ripple && <section className="ripple-card"><div className="ripple-heading"><Sparkles size={16} /> Possible ripple <span>HYPOTHESIS</span></div><div className="ripple-chain"><span><b>Observed event</b><small>{story.title}</small></span><i /><span className="inferred-node"><b>Possible direct effect</b><small>{story.ripple.hypothesis}</small></span><i /><span className="inferred-node"><b>Next signal to check</b><small>{story.ripple.predicted_signal}</small></span></div><dl><dt>Watch for</dt><dd>{story.ripple.predicted_signal}</dd><dt>What would weaken this</dt><dd>{story.ripple.falsifier}</dd></dl></section>}{evidence && <section className="evidence-card"><div className="evidence-top"><span className="evidence-stamp"><ExternalLink size={14} /> SOURCE EVIDENCE</span><span>{evidence.domain}</span></div><p>{evidence.snippet || 'The source was captured in the latest scan.'}</p><a href={evidence.url} target="_blank" rel="noreferrer">Open original source <ArrowRight size={14} /></a><small>Observed {new Date(evidence.observed_at).toLocaleString()} · {evidence.provenance === 'seeded' ? 'Demo dataset' : 'Provider result'}</small><small>Source agreement: one source attached to this event; independent corroboration is not established.</small></section>}<section className="detail-section rewind-section"><div className="rewind-head"><h3><Clock3 size={15} /> Rewind</h3><button onClick={() => void loadRewind()} disabled={loading}>{loading ? 'Loading…' : 'View history'}</button></div>{rewind && <>{comparablePrices && <div className="purchase-reality"><span className="purchase-title">Compare with last observation</span><div><span>Earlier<strong>{money(previous!.price_minor!, previous!.currency!)}</strong></span><ArrowRight size={14}/><span>Now<strong>{money(current!.price_minor!, current!.currency!)}</strong></span></div><p>{priceChange === 0 ? 'Price matches the previous captured observation.' : priceChange! < 0 ? `Observed ${money(Math.abs(priceChange!), current!.currency!)} lower than the previous captured price.` : `Observed ${money(priceChange!, current!.currency!)} higher than the previous captured price.`} Two observations only; this is not an all-time-low or purchase recommendation.</p></div>}{rewind.snapshots.map((s) => <div className="snapshot" key={s.observed_at}><span>{new Date(s.observed_at).toLocaleString()}</span><b>{s.title}</b>{s.price_minor != null && <small>{money(s.price_minor, s.currency || 'INR')} · {s.availability || 'availability unknown'}</small>}</div>)}{!rewind.available && <p className="muted">{rewind.message}</p>}</>}</section><div className="feedback-actions"><span>Was this relevant?</span><button onClick={() => void feedback('relevant')}>Yes</button><button onClick={() => void feedback('irrelevant')}>Not really</button></div></div></aside></>;
}

function CallLogPanel({ calls, onClose }: { calls: LoggedCall[]; onClose: () => void }) {
  return <><button className="drawer-scrim" aria-label="Close request log" onClick={onClose} /><aside className="story-drawer call-drawer" role="dialog" aria-modal="true" aria-labelledby="call-log-title"><header><span className="drawer-label"><Activity size={15} /> LIVE API PROOF</span><button className="icon-button" onClick={onClose} aria-label="Close"><X size={19} /></button></header><div className="drawer-body"><h2 id="call-log-title">Scan request log</h2><p className="drawer-time">Each row is a request made during your last scan. Credit values are estimates from the provider docs, not account-confirmed usage.</p>{calls.length ? calls.map((call, i) => <section className="call-entry" key={`${call.endpoint}-${i}`}><div className="call-entry-top"><span className={call.status_code === 200 ? 'call-status ok' : 'call-status err'}>{call.status_code || 'ERR'}</span><b>{call.adapter.replaceAll('_', ' ')}</b><span>{call.result_count} results</span></div><div className="call-endpoint"><code>{call.endpoint}</code><span>{call.credits ?? '—'} credits · {call.credits_source === 'documented_estimate' ? 'estimate' : 'actual'}</span></div><div className="call-query"><span>REQUEST</span><code>{Object.entries(call.params_redacted || {}).map(([key, value]) => `${key}=${value}`).join(' · ') || 'No parameters recorded'}</code></div>{call.error && <p className="call-error">{call.error}</p>}</section>) : <p className="muted">No source requests were recorded for this scan.</p>}<p className="call-log-foot"><Check size={14} /> Scrapingdog source calls are visible and traceable.</p></div></aside></>;
}

function money(minor: number, currency: string) { return new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: 2 }).format(minor / 100); }
function todayLabel() { return new Date().toLocaleDateString('en-IN', { weekday: 'long', month: 'long', day: 'numeric' }).toUpperCase(); }
function timeAgo(value: string) { const mins = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60000)); if (!Number.isFinite(mins)) return 'recently'; if (mins < 1) return 'just now'; if (mins < 60) return `${mins}m ago`; const hours = Math.floor(mins / 60); if (hours < 24) return `${hours}h ago`; return `${Math.floor(hours / 24)}d ago`; }
