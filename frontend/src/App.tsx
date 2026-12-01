import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  Activity, ArrowRight, ArrowUpRight, Award, Bell, Bookmark, Briefcase, Check, ChevronDown,
  ChevronRight, CircleHelp, Clock3, Cpu, ExternalLink, Globe2, GraduationCap,
  Home, Layers3, Link2, LoaderCircle, Lock, LogOut, Mail, Megaphone, Newspaper, Package, PackageSearch,
  Plus, Radio, Rocket, Search, ShoppingBag, Slash, Sparkles, Tag, Target,
  TrendingUp, Users, X, Zap, MapPin
} from 'lucide-react';
import { BotherHubMark } from './Brand';
import beamMascot from './assets/beam-mascot.webp';
import { AlertsPage } from './AlertsPage';
import { ConvergenceLab } from './ConvergenceLab';
import { CreatorAudit } from './CreatorAudit';
import { InfluencerEvaluator } from './InfluencerEvaluator';
import { KeywordRankChecker } from './KeywordRankChecker';
import { NewsRipplePage } from './NewsRipplePage';
import { ShaderBackground } from './ShaderBackground';
import { StockRestockPanel } from './StockRestockPanel';
import './auth.css';

type Profile = {
  id: string;
  label: string;
  profile_type: string;
  objective: string;
  country: string;
  language: string;
  preferences: { interests: string[]; entities: string[] };
};
type Watch = {
  id: string;
  label: string;
  objective: string;
  anchor_type: string;
  anchor: string;
  topic?: string;
  sources: string[];
  active: boolean;
};
type Story = {
  id: string;
  title: string;
  event_kind: string;
  what_changed: string;
  why_may_matter: string;
  counter_evidence: string;
  tier: string;
  priority: number;
  provenance: string;
  created_at: string;
  evidence: {
    url: string;
    domain: string;
    published_at?: string;
    observed_at: string;
    provenance: string;
    snippet?: string;
    price_minor?: number;
    currency?: string;
    availability?: string;
  }[];
  ranking: {
    priority?: number;
    evidence_score?: number;
    coverage?: number;
    evidence_label?: string;
    corroboration?: string;
    features?: Record<string, number | null>;
    weights?: Record<string, number>;
    context_match?: Record<string, number>;
    why_ranked?: string[];
    missing?: Record<string, string>;
    version?: string;
  };
  freshness?: string;
  ripple?: {
    id: string;
    hypothesis: string;
    mechanism: string;
    predicted_signal: string;
    falsifier: string;
    state: string;
  } | null;
};
type Scan = {
  id?: string;
  scan_id?: string;
  status: string;
  error?: string;
  calls?: {
    adapter: string;
    endpoint: string;
    status_code?: number;
    result_count: number;
    credits?: number;
    credits_source?: string;
    error?: string;
  }[];
};
type LoggedCall = {
  adapter: string;
  endpoint: string;
  status_code?: number;
  result_count: number;
  credits?: number;
  credits_source?: string;
  error?: string;
  params_redacted?: Record<string, string>;
};
type ResearchMode =
  | 'web'
  | 'news'
  | 'ai_search'
  | 'convergence'
  | 'company_intel'
  | 'patents'
  | 'finance'
  | 'trends'
  | 'products'
  | 'jobs'
  | 'keywords'
  | 'seo'
  | 'local'
  | 'business';
type RegionInfo = {
  country: string;
  country_code: string;
  country_name: string;
  region: string;
  language?: string;
  source: string;
  detected_at: string;
  ip_stored: boolean;
};
type ResearchSource = {
  url: string;
  title: string;
  snippet: string;
  domain: string;
  published_at?: string;
  observed_at: string;
  engines: string[];
  asin?: string;
  provider_label?: string;
  price?: string | number;
  availability?: string;
  stock_state?: string;
  availability_text?: string;
  seller?: string;
  rating?: number | string;
  reviews?: string | number;
  address?: string;
  phone?: string;
  open_state?: string;
  place_type?: string;
  position?: number;
  company?: string;
  location?: string;
  job_extensions?: string[];
  trend_series?: { date: string; value: number }[];
  metric_value?: number;
  metric_change?: number;
  metric_label?: string;
  relevance: number;
  ranking_label: string;
  why_ranked: string[];
  freshness?: string;
  provenance: string;
};
type ResearchEngine = {
  adapter: string;
  endpoint: string;
  params: Record<string, string>;
  status_code?: number;
  latency_ms?: number;
  result_count: number;
  credits?: number;
  credits_source?: string;
  freshness?: string;
  error?: string;
};
type SeoCompetitor = {
  keyword?: string;
  country?: string;
  best_position?: number;
  domain: string;
  competitor: string;
  appearances: number;
  avg_position: number;
  keyword_overlap: number;
  serp_presence: string;
  competitor_score: number;
  strength: string;
  result_type: string;
  sample_url: string;
  sample_title: string;
  observed_at?: string;
  score_label?: string;
};
type ResearchSynthesis = {
  intent: string;
  direct_answer: string;
  corroboration: string;
  distinct_domains: number;
  freshness: string;
  regional_context: string;
  key_findings: {
    claim: string;
    evidence?: string;
    detail: string;
    source: string;
    source_url: string;
    timestamp: string;
    freshness: string;
  }[];
  seo?: {
    keyword: string;
    target_country: string;
    language: string;
    total_domains: number;
    score_label?: string;
    competitors: SeoCompetitor[];
  };
  trend_summary?: {
    trend_score: number;
    confidence: string;
    observed_trend: string;
    interpretation: string;
    has_timeseries: boolean;
    distinct_sources: number;
    topic_suggestions?: { title: string; type: string; mid: string; url: string }[];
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
  customer_pain?: {
    reviews_analyzed: number;
    ai_summarized_review?: string;
    themes: { theme: string; mentions: number; share_pct: number; sentiment: string; sample?: string }[];
    note: string;
  };
  linkedin?: {
    company_name: string;
    industry?: string;
    followers?: string;
    company_size?: string;
    headquarters?: string;
    total_jobs_observed: number;
    observation: string;
  };
  convergence?: {
    entity: string;
    convergence_count: number;
    total_dimensions_checked: number;
    bother_score: number;
    priority_tier: string;
    headline: string;
    why_matters: string;
    recommended_action: string;
    dimensions: { name: string; active: boolean; summary: string }[];
  };
};
type ResearchData = {
  query: string;
  localized_query: string;
  mode: ResearchMode;
  intent?: string;
  searched_at: string;
  personalization_context?: {
    authenticated: boolean;
    country: string;
    country_name: string;
    language: string;
    interests: string[];
    entities: string[];
    intent: string;
  };
  context: {
    profile_label: string;
    profile_type: string;
    objective: string;
    country: string;
    language: string;
    interests: string[];
  };
  engines: ResearchEngine[];
  synthesis?: ResearchSynthesis;
  sources: ResearchSource[];
  related_watches: { id: string; label: string; topic?: string; anchor: string; shared_terms: string[] }[];
  related_signals: {
    id: string;
    title: string;
    what_changed: string;
    why_may_matter: string;
    created_at: string;
    provenance: string;
    watch_label: string;
    source_url: string;
    domain: string;
    adapter: string;
    match_terms: string[];
  }[];
  limits: string[];
};
type QueryHistoryItem = {
  query: string;
  mode: ResearchMode;
  timestamp: string;
};
type BeamMessage = {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  sources?: { title: string; url: string; domain: string }[];
};

const API = '/api/v1';

function extractAsin(value: string): string | null {
  const query = value.trim();
  if (/^B[A-Z0-9]{9}$/i.test(query) && /\d/.test(query)) return query.toUpperCase();
  if (/^\d{9}[\dX]$/i.test(query)) {
    const digits = [...query.slice(0, 9)].map(Number);
    const check = digits.reduce((sum, digit, index) => sum + (10 - index) * digit, 0) + (query[9].toUpperCase() === 'X' ? 10 : Number(query[9]));
    if (check % 11 === 0) return query.toUpperCase();
  }
  try {
    const url = new URL(query);
    if (!/(?:^|\.)amazon\./i.test(url.hostname)) return null;
    return url.pathname.match(/\/(?:dp|gp\/product)\/([A-Z0-9]{10})(?:\/|$)/i)?.[1]?.toUpperCase() ?? null;
  } catch {
    return null;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      message = data.detail || message;
    } catch { }
    throw new Error(message);
  }
  return res.json();
}

async function requestResearch(profileId: string, query: string, mode: ResearchMode, targetCountry?: string) {
  const payload = (requestMode: ResearchMode, engines?: string[]) => ({
    method: 'POST',
    body: JSON.stringify({
      profile_id: profileId,
      query,
      mode: requestMode,
      ...(engines ? { engines } : {}),
      ...(targetCountry ? { target_country: targetCountry } : {}),
    }),
  });
  try {
    return await request<ResearchData>('/research', payload(mode));
  } catch (error) {
    // Older local API processes don't accept News mode; route the request to its supported Google News engine.
    if (mode === 'news' && error instanceof Error && /body\.mode.*(?:pattern|match)/i.test(error.message)) {
      return { ...(await request<ResearchData>('/research', payload('web', ['google_news']))), mode: 'news' as ResearchMode };
    }
    throw error;
  }
}

const interestCatalog = [
  { id: 'Competitor launches', sub: 'Launches, roadmaps & releases', icon: Rocket, tag: 'CORE' },
  { id: 'Pricing changes', sub: 'Tiers, discounts & market shifts', icon: Tag, tag: 'ACTIVE' },
  { id: 'Product updates', sub: 'Changelogs, UX & feature drops', icon: Package, tag: '' },
  { id: 'AI & technology', sub: 'LLMs, agents, cloud & infra', icon: Cpu, tag: 'CORE' },
  { id: 'Market news', sub: 'Industry moves & funding rounds', icon: Newspaper, tag: '' },
  { id: 'Hiring signals', sub: 'Team expansion & key roles', icon: Briefcase, tag: '' },
  { id: 'Deals & discounts', sub: 'Consumer releases & price drops', icon: ShoppingBag, tag: '' },
  { id: 'Reviews', sub: 'Sentiment, comparisons & ratings', icon: Megaphone, tag: '' },
  { id: 'Education & careers', sub: 'Research, skills & policy shifts', icon: GraduationCap, tag: '' },
];

const interestOptions = interestCatalog.map((item) => item.id);

export default function App() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [screen, setScreen] = useState<'login' | 'setup' | 'feed'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [signingUp, setSigningUp] = useState(false);
  const [regionCountry, setRegionCountry] = useState('in');
  const [detectedRegion, setDetectedRegion] = useState<RegionInfo | null>(null);
  const [loginError, setLoginError] = useState('');
  const [setupStep, setSetupStep] = useState(1);
  const [kind, setKind] = useState<'business' | 'individual'>('business');
  const [objective, setObjective] = useState('business');
  const [interests, setInterests] = useState<string[]>(['Competitor launches', 'Pricing changes']);
  const [company, setCompany] = useState('');
  const [topic, setTopic] = useState('');
  const [editingInterestsOnly, setEditingInterestsOnly] = useState(false);

  const [watches, setWatches] = useState<Watch[]>([]);
  const [pausedWatches, setPausedWatches] = useState<Record<string, boolean>>({});
  const [stories, setStories] = useState<Story[]>([]);
  const [dismissedIds, setDismissedIds] = useState<Record<string, boolean>>({});
  const [savedIds, setSavedIds] = useState<Record<string, boolean>>({});
  const [selected, setSelected] = useState<Story | null>(null);
  const [tier, setTier] = useState('all');
  const [search, setSearch] = useState('');
  const [researchMode, setResearchMode] = useState<ResearchMode>('web');
  const [scan, setScan] = useState<Scan | null>(null);
  const [providerReady, setProviderReady] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');
  const [, setAddingWatch] = useState(false);
  const [callLog, setCallLog] = useState<LoggedCall[] | null>(null);
  const [page, setPage] = useState<'home' | 'news' | 'research' | 'rank' | 'influencer' | 'creator' | 'alerts'>('home');
  const [postAuthPage, setPostAuthPage] = useState<'home' | 'creator'>('home');
  const [research, setResearch] = useState<ResearchData | null>(null);
  const [researchBusy, setResearchBusy] = useState(false);
  const [researchError, setResearchError] = useState('');
  const researchRequestId = useRef(0);
  const [restoring, setRestoring] = useState(() => Boolean(localStorage.getItem('botherhub.profile')));
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [diagnosticsOpen, setDiagnosticsOpen] = useState(false);
  const [regionRefreshing, setRegionRefreshing] = useState(false);
  const [queryHistory, setQueryHistory] = useState<QueryHistoryItem[]>(() => {
    try {
      const raw = localStorage.getItem('botherhub.history');
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  });

  const [beamOpen, setBeamOpen] = useState(false);
  const [beamInput, setBeamInput] = useState('');
  const [beamBusy, setBeamBusy] = useState(false);
  const [beamMessages, setBeamMessages] = useState<BeamMessage[]>([]);
  const beamEndRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (beamOpen) beamEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [beamMessages, beamBusy, beamOpen]);

  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const profileMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!profileMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (profileMenuRef.current && !profileMenuRef.current.contains(e.target as Node)) {
        setProfileMenuOpen(false);
      }
    };
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setProfileMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onEsc);

  return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onEsc);
    };
  }, [profileMenuOpen]);

  const recordHistory = useCallback((q: string, mode: ResearchMode) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setQueryHistory((prev) => {
      const next = [
        { query: trimmed, mode, timestamp: new Date().toISOString() },
        ...prev.filter((item) => item.query.toLowerCase() !== trimmed.toLowerCase()),
      ].slice(0, 12);
      try {
        localStorage.setItem('botherhub.history', JSON.stringify(next));
      } catch { }
      return next;
    });
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        if (screen === 'feed') {
          if (page === 'research') {
            const area = document.getElementById('research-query-input') as HTMLTextAreaElement | null;
            if (area) {
              area.focus();
              return;
            }
          }
          searchInputRef.current?.focus();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);

  return () => window.removeEventListener('keydown', onKeyDown);
  }, [screen, page]);

  useEffect(() => {
    let active = true;
    const syncVpnCountry = async (region: RegionInfo, targetProfile: Profile | null) => {
      if (
        !region.country ||
        region.country === 'unknown' ||
        region.source === 'manual_override' ||
        !targetProfile ||
        targetProfile.country === region.country
      ) {
        return;
      }
      try {
        const updated = await request<Profile>(`/profiles/${targetProfile.id}`, {
          method: 'PATCH',
          body: JSON.stringify({ country: region.country }),
        });
        if (!active) return;
        setProfile(updated);
        setRegionCountry(updated.country);
        notify(`Switched context to ${region.country_name || region.country.toUpperCase()} (network/VPN region).`);
      } catch { }
    };

    const detectRegion = (force = false, targetProfile: Profile | null = null) =>
      request<RegionInfo>(`/region${force ? '?refresh=true' : ''}`)
        .then((region) => {
          if (!active) return;
          setDetectedRegion(region);
          if (region.country && region.country !== 'unknown' && !localStorage.getItem('botherhub.profile')) {
            setRegionCountry(region.country);
          }
          if (targetProfile) {
            void syncVpnCountry(region, targetProfile);
          }
        })
        .catch(() => { });
    request<{ live_scrapingdog_configured: boolean }>('/health')
      .then((status) => setProviderReady(status.live_scrapingdog_configured))
      .catch(() => setProviderReady(false));
    void detectRegion(true, null);
    const saved = localStorage.getItem('botherhub.profile');
    if (saved) {
      fetch(`${API}/profiles/${encodeURIComponent(saved)}/resume`, { method: 'POST' })
        .then(async (response) => {
          if (!active || localStorage.getItem('botherhub.profile') !== saved) return;
          if (response.status === 404) {
            localStorage.removeItem('botherhub.profile');
            void detectRegion(true, null);
            return;
          }
          if (!response.ok) throw new Error('Could not restore your BotherHub feed.');
          const { profile: restored, research: savedResearch }: { profile: Profile; research: ResearchData | null } = await response.json();
          if (!active || localStorage.getItem('botherhub.profile') !== saved) return;
          setProfile(restored);
          setRegionCountry(restored.country);
          void detectRegion(true, restored);
          if (savedResearch) {
            setResearch(savedResearch);
            setSearch(savedResearch.query);
            setResearchMode(savedResearch.mode);
            setPage('research');
          }
          setScreen('feed');
        })
        .catch(() => {
          if (active) setError('Could not restore your BotherHub feed. Reload to try again.');
        })
        .finally(() => {
          if (active) setRestoring(false);
        });
    }

  return () => { active = false; };
  }, []);

  const loadFeed = useCallback(async (who = profile, selectedTier = tier) => {
    if (!who) return;
    setError('');
    try {
      const [feed, watchList] = await Promise.all([
        request<{ items: Story[] }>(`/feed?profile_id=${encodeURIComponent(who.id)}&limit=60${selectedTier === 'all' ? '' : `&tier=${selectedTier}`}`),
        request<Watch[]>(`/watches?profile_id=${encodeURIComponent(who.id)}`),
      ]);
      setStories(feed.items);
      setWatches(watchList);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load your feed.');
    }
  }, [profile, tier]);

  useEffect(() => {
    if (screen === 'feed' && profile) void loadFeed();
  }, [screen, profile, loadFeed]);

  useEffect(() => {
    const scanId = scan?.scan_id || scan?.id;
    if (!scan || !['running'].includes(scan.status) || !scanId) return;
    const timer = window.setInterval(async () => {
      try {
        const current = await request<Scan>(`/scans/${scanId}`);
        setScan({ ...current, scan_id: current.scan_id || current.id || scanId });
        if (current.status !== 'running') {
          window.clearInterval(timer);
          setBusy(false);
          void loadFeed();
        }
      } catch {
        window.clearInterval(timer);
        setBusy(false);
      }
    }, 1200);

  return () => window.clearInterval(timer);
  }, [scan?.scan_id, scan?.id, scan?.status, loadFeed]);

  const visibleStories = useMemo(
    () =>
      stories.filter(
        (story) =>
          !dismissedIds[story.id] &&
          `${story.title} ${story.what_changed} ${story.why_may_matter}`.toLowerCase().includes(search.toLowerCase()),
      ),
    [stories, dismissedIds, search],
  );

  const highSignalCount = useMemo(
    () => stories.filter((s) => s.tier === 'high' && !dismissedIds[s.id]).length,
    [stories, dismissedIds],
  );

  const notify = (text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(''), 2600);
  };

  const refreshRegion = useCallback(async () => {
    setRegionRefreshing(true);
    try {
      const region = await request<RegionInfo>('/region?refresh=true');
      setDetectedRegion(region);
      if (region.country && region.country !== 'unknown' && region.source !== 'manual_override') {
        setRegionCountry(region.country);
        if (profile && profile.country !== region.country) {
          const updated = await request<Profile>(`/profiles/${profile.id}`, {
            method: 'PATCH',
            body: JSON.stringify({ country: region.country }),
          });
          setProfile(updated);
          notify(`Switched context to ${region.country_name || region.country.toUpperCase()} (network/VPN region).`);
        }
      }
      return region;
    } catch {
      notify('Could not refresh network region.');
      return null;
    } finally {
      setRegionRefreshing(false);
    }
  }, [profile]);

  useEffect(() => {
    const onFocus = () => {
      void refreshRegion();
    };
    window.addEventListener('focus', onFocus);
    return () => window.removeEventListener('focus', onFocus);
  }, [refreshRegion]);

  const runResearch = async (
    event?: FormEvent,
    requestedQuery?: string,
    requestedMode?: ResearchMode,
    targetCountry?: string,
  ) => {
    event?.preventDefault();
    const requestId = ++researchRequestId.current;
    const query = (requestedQuery ?? search).trim();
    if (requestedQuery !== undefined) setSearch(requestedQuery);
    const mode = requestedMode ?? researchMode;
    if (requestedMode) setResearchMode(requestedMode);
    setResearch(null);
    setResearchError('');
    setResearch(null);
    setResearchError('');
    setPage('research');
    if (query.length < 2 || !profile) {
      setResearchBusy(false);
      return;
    }
    recordHistory(query, mode);
    setResearchBusy(true);
    setResearchError('');
    try {
      const result = await requestResearch(profile.id, query, mode, targetCountry);
      if (requestId === researchRequestId.current) setResearch(result);
    } catch (e) {
      if (requestId === researchRequestId.current) {
        setResearchError(e instanceof Error ? e.message : 'Research could not run.');
        setResearch(null);
      }
    } finally {
      if (requestId === researchRequestId.current) setResearchBusy(false);
    }
  };

  const sendBeamMessage = async (event?: FormEvent) => {
    event?.preventDefault();
    const prompt = beamInput.trim();
    if (!prompt || beamBusy || !profile) return;
    const messageId = () => `beam-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    setBeamMessages((current) => [...current, { id: messageId(), role: 'user', text: prompt }]);
    setBeamInput('');

    if (/^(hi|hello|hey|hiya|good morning|good afternoon|good evening)[.!?, ]*$/i.test(prompt)) {
      setBeamMessages((current) => [...current, {
        id: messageId(),
        role: 'assistant',
        text: 'Hey! I’m Beam. Ask me about recent news, a company, a product price, or a market trend. I’ll search live public sources and show you the evidence.',
      }]);
      return;
    }

    const mode: ResearchMode = /\b(news|latest|today|recent|breaking|headlines)\b/i.test(prompt)
      ? 'news'
      : /\b(price|cost|discount|deal|cheap|offers?)\b/i.test(prompt)
        ? 'products'
        : /\b(trend|trending|popular|momentum)\b/i.test(prompt)
          ? 'trends'
          : 'web';
    setBeamBusy(true);
    try {
      const result = await requestResearch(profile.id, prompt, mode);
      setBeamMessages((current) => [...current, {
        id: messageId(),
        role: 'assistant',
        text: result.synthesis?.direct_answer || `I found ${result.sources.length} sources for “${prompt}”.`,
        sources: result.sources.slice(0, 3).map((source) => ({
          title: source.title,
          url: source.url,
          domain: source.domain,
        })),
      }]);
    } catch (error) {
      setBeamMessages((current) => [...current, {
        id: messageId(),
        role: 'assistant',
        text: error instanceof Error ? error.message : 'I couldn’t complete that search. Please try again.',
      }]);
    } finally {
      setBeamBusy(false);
    }
  };

  const createResearchWatch = async () => {
    if (!profile || !research) return;
    const countryNames: Record<string, string> = { in: 'India', us: 'United States', gb: 'United Kingdom' };
    const asin = research.mode === 'keywords' ? null : extractAsin(research.query);
    const productWatch = Boolean(asin);
    const sources = productWatch ? ['amazon_product'] : research.mode === 'keywords' ? ['google_search', 'bing_search', 'yahoo_search'] : research.engines.map((engine) => engine.adapter);
    const body = {
      profile_id: profile.id,
      label: productWatch ? `Amazon product ${asin}` : research.query.slice(0, 120),
      objective: productWatch ? 'product' : profile.objective,
      anchor_type: productWatch ? 'product' : 'geo',
      anchor: productWatch ? asin : countryNames[profile.country] || profile.country.toUpperCase(),
      topic: productWatch ? null : research.query.slice(0, 160),
      country: profile.country,
      language: profile.language,
      sources,
    };
    try {
      const created = await request<Watch>('/watches', { method: 'POST', body: JSON.stringify(body) });
      setWatches((current) => [created, ...current]);
      notify(`Now watching ${created.label}. Run Scan now when you want an update.`);
    } catch (e) {
      setResearchError(e instanceof Error ? e.message : 'Could not create this watch.');
    }
  };

  const continueLogin = async (event: FormEvent) => {
    event.preventDefault();
    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail.includes('@') || !cleanEmail.includes('.')) {
      setLoginError('Enter a valid email address.');
      return;
    }
    if (signingUp && password.length < 6) {
      setLoginError('Password must be at least 6 characters.');
      return;
    }
    if (!signingUp && password.length < 1) {
      setLoginError('Enter your password.');
      return;
    }
    setBusy(true);
    setLoginError('');
    setError('');
    try {
      if (signingUp) {
        const res = await request<{ user: { id: string; email: string }; profile: Profile; token: string }>('/auth/signup', {
          method: 'POST',
          body: JSON.stringify({
            email: cleanEmail,
            password,
            country: regionCountry || 'in',
            language: 'en',
          }),
        });
        localStorage.setItem('botherhub.authToken', res.token);
        localStorage.setItem('botherhub.profileId', res.profile.id);
        localStorage.setItem('botherhub.authenticatedProfileId', res.profile.id);
        setProfile(res.profile);
        setAddingWatch(true);
        setEditingInterestsOnly(false);
        setSetupStep(1);
        setScreen('setup');
      } else {
        const res = await request<{ user: { id: string; email: string }; profile: Profile; token: string }>('/auth/login', {
          method: 'POST',
          body: JSON.stringify({
            email: cleanEmail,
            password,
          }),
        });
        localStorage.setItem('botherhub.authToken', res.token);
        localStorage.setItem('botherhub.profileId', res.profile.id);
        localStorage.setItem('botherhub.authenticatedProfileId', res.profile.id);
        setProfile(res.profile);
        setKind(res.profile.profile_type === 'individual' ? 'individual' : 'business');
        setRegionCountry(res.profile.country);
        setScreen('feed');
        setPage(postAuthPage);
        setPostAuthPage('home');
      }
    } catch (e) {
      setLoginError(e instanceof Error ? e.message : 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  const exploreAsGuest = async () => {
    setBusy(true);
    setError('');
    localStorage.removeItem('botherhub.authenticatedProfileId');
    localStorage.removeItem('botherhub.authToken');
    try {
      const region = await request<{ country: string }>(`/region?country=${encodeURIComponent(regionCountry)}`);
      const labels: Record<string, string> = { in: 'India', us: 'United States', gb: 'United Kingdom', ca: 'Canada', au: 'Australia', sg: 'Singapore', ae: 'UAE' };
      const countryName = labels[region.country] || region.country.toUpperCase();
      const guest = await request<Profile>('/profiles', {
        method: 'POST',
        body: JSON.stringify({
          guest: true,
          label: 'Guest',
          profile_type: kind,
          objective: 'news',
          country: region.country,
          language: 'en',
          interests: interests.length ? interests : ['Technology', 'Market news', 'AI & technology'],
          entities: [],
        }),
      });
      await request<Watch>('/watches', {
        method: 'POST',
        body: JSON.stringify({
          profile_id: guest.id,
          label: `${countryName} technology & market`,
          objective: 'news',
          anchor_type: 'geo',
          anchor: countryName,
          topic: 'technology market trends',
          country: region.country,
          language: 'en',
          sources: ['google_search', 'google_news'],
        }),
      });
      localStorage.setItem('botherhub.profile', guest.id);
      setProfile(guest);
      setWatches([]);
      setScreen('feed');
      setPage('home');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load the regional guest feed.');
    } finally {
      setBusy(false);
    }
  };

  const saveInterestsOnly = async () => {
    if (!profile) return;
    setBusy(true);
    setError('');
    try {
      const updated = await request<Profile>(`/profiles/${profile.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ interests, objective }),
      });
      setProfile(updated);
      setEditingInterestsOnly(false);
      setAddingWatch(false);
      setScreen('feed');
      notify('Followed topics updated.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not update your topics.');
    } finally {
      setBusy(false);
    }
  };

  const finishSetup = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      let current = profile;
      if (current) {
        current = await request<Profile>(`/profiles/${current.id}`, {
          method: 'PATCH',
          body: JSON.stringify({ profile_type: kind, interests, objective }),
        });
      } else {
        current = await request<Profile>('/profiles', {
          method: 'POST',
          body: JSON.stringify({
            label: email.split('@')[0],
            profile_type: kind,
            objective,
            country: regionCountry || 'in',
            language: 'en',
            interests,
            entities: [],
          }),
        });
      }
      const watch = await request<Watch>('/watches', {
        method: 'POST',
        body: JSON.stringify({
          profile_id: current!.id,
          label: company.trim(),
          objective,
          anchor_type: kind === 'business' ? 'company' : 'geo',
          anchor: kind === 'business' ? company.trim() : 'India',
          topic: (kind === 'business' ? topic : `${company} ${topic}`).trim(),
          country: regionCountry || 'in',
          language: 'en',
          sources: ['google_search', 'google_news'],
        }),
      });
      setProfile(current);
      setWatches((existing) => [...existing, watch]);
      localStorage.setItem('botherhub.profile', current!.id);
      setAddingWatch(false);
      setEditingInterestsOnly(false);
      setScreen('feed');
      setPage(postAuthPage);
      setPostAuthPage('home');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save your setup.');
    } finally {
      setBusy(false);
    }
  };

  const scanNow = async () => {
    const activeWatches = watches.filter((w) => !pausedWatches[w.id]);
    if (!profile || !activeWatches.length) {
      setError('Enable or add at least one watch before scanning.');
      return;
    }
    setBusy(true);
    setError('');
    setScan(null);
    try {
      const created = await request<Scan>('/scans', {
        method: 'POST',
        body: JSON.stringify({ profile_id: profile.id, watch_ids: activeWatches.map((w) => w.id), mode: 'live' }),
      });
      setScan(created);
    } catch (e) {
      setBusy(false);
      setError(e instanceof Error ? e.message : 'Scan could not start.');
    }
  };

  const openCallLog = async () => {
    const scanId = scan?.scan_id || scan?.id;
    if (!scanId) return;
    try {
      setCallLog(await request<LoggedCall[]>(`/calls?scan_id=${encodeURIComponent(scanId)}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load the request log.');
    }
  };

  const signOut = () => {
    const authToken = localStorage.getItem('botherhub.authToken');
    if (authToken) {
      void request('/auth/logout', {
        method: 'POST',
        headers: { Authorization: `Bearer ${authToken}` },
      }).catch(() => {});
    }
    localStorage.removeItem('botherhub.profile');
    localStorage.removeItem('botherhub.profileId');
    localStorage.removeItem('botherhub.authenticatedProfileId');
    localStorage.removeItem('botherhub.authToken');
    setProfile(null);
    setScreen('login');
    setStories([]);
    setWatches([]);
    setScan(null);
    setResearch(null);
    setResearchError('');
    setSearch('');
    setResearchMode('web');
    setPage('home');
    setProfileMenuOpen(false);
  };

  const saveStory = async (story: Story) => {
    if (!profile) return;
    try {
      await request(`/stories/${story.id}/feedback`, {
        method: 'POST',
        body: JSON.stringify({ profile_id: profile.id, action: 'save' }),
      });
      setSavedIds((prev) => ({ ...prev, [story.id]: true }));
      notify('Saved to your reading list.');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not save this story.');
    }
  };

  const dismissStory = async (story: Story) => {
    if (!profile) return;
    setDismissedIds((prev) => ({ ...prev, [story.id]: true }));
    try {
      await request(`/stories/${story.id}/feedback`, {
        method: 'POST',
        body: JSON.stringify({ profile_id: profile.id, action: 'irrelevant' }),
      });
      notify('Marked as not interested.');
    } catch { }
  };

  const openSetupForWatch = () => {
    setAddingWatch(true);
    setEditingInterestsOnly(false);
    setKind(profile?.profile_type === 'individual' ? 'individual' : 'business');
    setObjective(profile?.objective || 'business');
    setInterests(profile?.preferences?.interests || []);
    setSetupStep(2);
    setCompany('');
    setTopic('');
    setScreen('setup');
  };

  const openSetupForInterests = () => {
    setAddingWatch(true);
    setEditingInterestsOnly(true);
    setKind(profile?.profile_type === 'individual' ? 'individual' : 'business');
    setObjective(profile?.objective || 'business');
    setInterests(profile?.preferences?.interests || interestOptions.slice(0, 2));
    setSetupStep(1);
    setScreen('setup');
  };

  if (screen === 'login') {

  return (
      <>
        <Login
          email={email}
          setEmail={(value) => {
            setEmail(value);
            setLoginError('');
          }}
          password={password}
          setPassword={(value) => {
            setPassword(value);
            setLoginError('');
          }}
          signingUp={signingUp}
          setSigningUp={(next) => {
            setSigningUp(next);
            setLoginError('');
          }}
          country={regionCountry}
          setCountry={setRegionCountry}
          kind={kind}
          setKind={setKind}
          interests={interests}
          setInterests={setInterests}
          detectedRegion={detectedRegion}
          busy={busy || restoring}
          error={loginError || error}
          onContinue={(e) => void continueLogin(e)}
          onGuest={() => void exploreAsGuest()}
          onOpenDiagnostics={() => {
            void refreshRegion();
            setDiagnosticsOpen(true);
          }}
        />
        {diagnosticsOpen && (
          <RegionDiagnosticsDrawer
            region={detectedRegion}
            profile={null}
            refreshing={regionRefreshing}
            onRefresh={() => void refreshRegion()}
            onClose={() => setDiagnosticsOpen(false)}
          />
        )}
      </>
    );
  }

  if (screen === 'setup') {

  return (
      <Setup
        step={setupStep}
        setStep={setSetupStep}
        kind={kind}
        setKind={setKind}
        setObjective={setObjective}
        interests={interests}
        setInterests={setInterests}
        company={company}
        setCompany={setCompany}
        topic={topic}
        setTopic={setTopic}
        busy={busy}
        error={error}
        editingInterestsOnly={editingInterestsOnly}
        hasProfile={Boolean(profile)}
        onCancelEdit={() => {
          setAddingWatch(false);
          setEditingInterestsOnly(false);
          setScreen('feed');
        }}
        onSaveInterestsOnly={() => void saveInterestsOnly()}
        onSubmit={finishSetup}
      />
    );
  }

  // Merge recent searches with watch topics for Query History card
  const dashboardHistory = queryHistory.length
    ? queryHistory.slice(0, 4)
    : watches.slice(0, 3).map((w) => ({
      query: w.topic || w.label,
      mode: 'web' as ResearchMode,
      timestamp: new Date().toISOString(),
    }));

  const heroStory = visibleStories[0];
  const feedStories = visibleStories.slice(1);
  const activeNavTab =
    page === 'news'
      ? 'news'
      : page === 'rank'
        ? 'rank'
        : page === 'influencer'
          ? 'influencer'
          : page === 'creator'
            ? 'creator'
            : page === 'alerts'
              ? 'alerts'
              : page === 'research'
                ? researchMode === 'products'
                  ? 'price'
                  : researchMode === 'trends'
                    ? 'trends'
                    : 'research'
                : 'home';

  const latestCallsByAdapter = new Map((scan?.calls || []).map((c) => [c.adapter, c]));
  const adapterStatus = (adapter: string) => {
    const call = latestCallsByAdapter.get(adapter);
    if (call) return call.status_code === 200 ? { label: 'LIVE', cls: 'live' } : { label: 'ERROR', cls: 'fixture' };
    if (providerReady === true) return { label: 'READY', cls: 'ready' };
    if (providerReady === false) return { label: 'OFFLINE', cls: 'off' };
    return { label: 'CHECKING', cls: 'ready' };
  };

  return (
    <div className="app-shell">
      {/* Shared Top Sticky Navigation Bar (Image 2 & Image 3 Consistent) */}
      <header className="top-navbar">
        <div className="top-navbar-inner">
          <div className="top-nav-left">
            <button
              type="button"
              className="brand-lockup"
              aria-label="BotherHub Home"
              onClick={() => {
                setPage('home');
                setTier('all');
                setSearch('');
              }}
            >
              <BotherHubMark size={36} />
              <span className="brand-name">BotherHub</span>
            </button>

            {page === 'home' && (
              <form className="global-search" onSubmit={(e) => void runResearch(e)}>
                <Search size={15} className="global-search-icon" />
                <input
                  ref={searchInputRef}
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search news, products, topics..."
                  aria-label="Search the public web"
                />
                <kbd>⌘K</kbd>
              </form>
            )}
          </div>

          <nav
            className="top-nav-links"
            aria-label="Primary navigation"
          >
            <button
              type="button"
              className={`top-nav-btn ${activeNavTab === 'home' ? 'is-active' : ''}`}
              onClick={() => {
                setPage('home');
                setTier('all');
              }}
            >
              <Home size={15} />
              <span className="nav-label">Home</span>
            </button>

            <button
              type="button"
              className={`top-nav-btn ${activeNavTab === 'research' ? 'is-active' : ''}`}
              onClick={() => {
                const defaultQuery = search.trim() || watches[0]?.topic || watches[0]?.label || '';
                void runResearch(undefined, defaultQuery, 'web');
              }}
            >
              <Search size={15} />
              <span className="nav-label">Research</span>
            </button>

            <button
              type="button"
              className={`top-nav-btn ${activeNavTab === 'price' ? 'is-active' : ''}`}
              onClick={() => {
                const defaultQuery = search.trim() || watches[0]?.label || '';
                if (defaultQuery.length >= 2 && (research?.mode !== 'products' || research.query !== defaultQuery)) {
                  void runResearch(undefined, defaultQuery, 'products');
                } else {
                  setResearchMode('products');
                  setPage('research');
                }
              }}
            >
              <Tag size={15} />
              <span className="nav-label">Price</span>
            </button>

            <button
              type="button"
              className={`top-nav-btn ${activeNavTab === 'trends' ? 'is-active' : ''}`}
              onClick={() => {
                const defaultQuery = search.trim() || watches[0]?.topic || profile?.preferences?.interests?.[0] || '';
                if (defaultQuery.length >= 2 && (research?.mode !== 'trends' || research.query !== defaultQuery)) {
                  void runResearch(undefined, defaultQuery, 'trends');
                } else {
                  setResearchMode('trends');
                  setPage('research');
                }
              }}
            >
              <TrendingUp size={15} />
              <span className="nav-label">Trends</span>
            </button>

            <button
              type="button"
              className={`top-nav-btn ${activeNavTab === 'rank' ? 'is-active' : ''}`}
              onClick={() => setPage('rank')}
            >
              <Target size={15} />
              <span className="nav-label">Rank</span>
            </button>

            {profile?.profile_type === 'individual' ? (
              <button
                type="button"
                className={`top-nav-btn ${activeNavTab === 'creator' ? 'is-active' : ''}`}
                onClick={() => setPage('creator')}
              >
                <Award size={15} />
                <span className="nav-label">Creator</span>
              </button>
            ) : (
              <button
                type="button"
                className={`top-nav-btn ${activeNavTab === 'influencer' ? 'is-active' : ''}`}
                onClick={() => setPage('influencer')}
              >
                <Users size={15} />
                <span className="nav-label">Influencer</span>
              </button>
            )}

            <button
              type="button"
              className={`top-nav-btn ${activeNavTab === 'alerts' ? 'is-active' : ''}`}
              onClick={() => setPage('alerts')}
            >
              <Bell size={15} />
              <span className="nav-label">Alerts</span>
              {highSignalCount > 0 && <span className="nav-alert-badge">{highSignalCount}</span>}
            </button>
          </nav>

          <div className="top-nav-right">
            <div className="nav-divider" />

            <div className="profile-menu-wrap" ref={profileMenuRef}>
              <button
                type="button"
                className="profile-pill-btn"
                onClick={() => setProfileMenuOpen((v) => !v)}
                aria-expanded={profileMenuOpen}
              >
                <span className="profile-avatar">
                  {profile?.label?.slice(0, 2).toUpperCase() || 'BH'}
                </span>
                <span className="profile-meta">
                  <span>{profile?.label || 'Profile'}</span>
                </span>
                <ChevronDown size={13} />
              </button>

              {profileMenuOpen && (
                <div className="profile-dropdown" role="menu">
                  <div className="profile-dropdown-head">
                    <b>{profile?.label || 'Member'}</b>
                    <small>
                      {profile?.profile_type === 'business' ? 'Business Account' : 'Individual Account'} ·{' '}
                      {profile?.country?.toUpperCase()}
                    </small>
                    <label
                      htmlFor="profile-country-switch"
                      style={{ display: 'block', marginTop: 8, fontSize: 10, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}
                    >
                      Active region
                    </label>
                    <select
                      id="profile-country-switch"
                      value={profile?.country || 'in'}
                      onChange={async (e) => {
                        const nextCountry = e.target.value;
                        if (!profile) return;
                        try {
                          const updated = await request<Profile>(`/profiles/${profile.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ country: nextCountry }),
                          });
                          setProfile(updated);
                          setRegionCountry(updated.country);
                          notify(`Region updated to ${updated.country.toUpperCase()}.`);
                          if (page === 'research' && research?.query) {
                            void runResearch(undefined, research.query, research.mode);
                          }
                        } catch { }
                      }}
                      style={{
                        width: '100%',
                        marginTop: 4,
                        padding: '5px 8px',
                        borderRadius: 8,
                        border: '1px solid #e2e8f0',
                        fontSize: 12,
                        fontWeight: 600,
                        background: '#f8fafc',
                      }}
                    >
                      <option value="in">India (IN)</option>
                      <option value="us">United States (US)</option>
                      <option value="gb">United Kingdom (GB)</option>
                      <option value="ca">Canada (CA)</option>
                      <option value="au">Australia (AU)</option>
                      <option value="sg">Singapore (SG)</option>
                      <option value="ae">UAE (AE)</option>
                    </select>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      openSetupForWatch();
                    }}
                  >
                    <Plus size={14} /> Add new watch
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      openSetupForInterests();
                    }}
                  >
                    <Sparkles size={14} /> Edit followed topics
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      void refreshRegion();
                      setDiagnosticsOpen(true);
                    }}
                  >
                    <Globe2 size={14} /> Region & diagnostics
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      notify(
                        'Search combines live Google Search and Google News results, then connects them to your saved interests and prior scans.',
                      );
                    }}
                  >
                    <CircleHelp size={14} /> How BotherHub works
                  </button>
                  <button type="button" className="danger" onClick={signOut}>
                    <LogOut size={14} /> Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* MAIN VIEWPORT: Dedicated News+Ripple, Alerts, Keyword Rank Checker, Research, OR Home */}
      {page === 'news' ? (
        <NewsRipplePage
          apiBase={API}
          profileId={profile!.id}
          country={profile!.country}
          interests={profile?.preferences?.interests || []}
          watchTopic={watches[0]?.topic || watches[0]?.label}
          onCreateWatch={(prefill) => {
            openSetupForWatch();
            setTopic(prefill);
          }}
        />
      ) : page === 'alerts' ? (
        <AlertsPage
          stories={stories.filter((s) => !dismissedIds[s.id])}
          watches={watches}
          busy={busy}
          onScanNow={() => void scanNow()}
          onInspectStory={(story) => {
            const full = stories.find((s) => s.id === story.id);
            if (full) setSelected(full);
          }}
          onAction={async (storyId, action) => {
            if (!profile) return;
            setDismissedIds((prev) => ({ ...prev, [storyId]: true }));
            try {
              await request(`/stories/${storyId}/feedback`, {
                method: 'POST',
                body: JSON.stringify({ profile_id: profile.id, action }),
              });
              notify(action === 'done' ? 'Alert resolved.' : 'Alert snoozed.');
            } catch {}
          }}
          onAddWatch={openSetupForWatch}
          onOpenNewsRipples={() => setPage('home')}
        />
      ) : page === 'rank' ? (
        <KeywordRankChecker
          apiBase={API}
          profileId={profile?.id}
          defaultCountry={profile?.country || 'us'}
        />
      ) : page === 'influencer' && profile?.profile_type !== 'individual' ? (
        <InfluencerEvaluator
          apiBase={API}
          profileId={profile?.id}
        />
      ) : page === 'creator' || (page === 'influencer' && profile?.profile_type === 'individual') ? (
        <CreatorAudit
          apiBase={API}
          profileId={profile?.id}
          isAuthenticated={Boolean(
            profile &&
              localStorage.getItem('botherhub.authenticatedProfileId') === profile.id &&
              localStorage.getItem('botherhub.authToken')
          )}
          onRequireLogin={(createAccount) => {
            setPostAuthPage('creator');
            setSigningUp(createAccount);
            setLoginError('');
            setScreen('login');
          }}
        />
      ) : page === 'research' ? (
        <ResearchPage
          profile={profile!}
          query={search}
          setQuery={setSearch}
          mode={researchMode}
          setMode={setResearchMode}
          data={research?.mode === researchMode && research.query === search.trim() ? research : null}
          setData={setResearch}
          busy={researchBusy}
          error={researchError}
          onSearch={(preset, mode, targetCountry) => void runResearch(undefined, preset, mode, targetCountry)}
          onWatch={() => void createResearchWatch()}
          watches={watches}
          history={queryHistory}
          onOpenSignal={(story) => setSelected(story)}
          onOpenRankChecker={() => setPage('rank')}
        />
      ) : (
        <>
          <main className="dashboard-main">
            <div className="dashboard-grid">
              {/* LEFT COLUMN: Query History, Active Watches, Followed Topics */}
              <aside className="dash-col dash-col-left">
                <section className="dash-card">
                  <div className="dash-card-head">
                    <div className="dash-card-title">
                      <span className="dash-card-icon slate">
                        <Clock3 size={15} />
                      </span>
                      <h2>Query History</h2>
                    </div>
                    <button
                      type="button"
                      className="dash-link-btn"
                      onClick={() => {
                        setPage('research');
                        setResearch(null);
                      }}
                    >
                      View all
                    </button>
                  </div>
                  <div className="history-list">
                    {dashboardHistory.length ? (
                      dashboardHistory.map((item, idx) => (
                        <button
                          key={`${item.query}-${idx}`}
                          type="button"
                          className="history-row"
                          onClick={() => void runResearch(undefined, item.query, item.mode)}
                        >
                          <span className="history-row-left">
                            <Search size={14} />
                            <span>
                              <b>{item.query}</b>
                              <small>{timeAgo(item.timestamp)}</small>
                            </span>
                          </span>
                          <ChevronRight size={15} className="history-chevron" />
                        </button>
                      ))
                    ) : (
                      <p className="right-empty-note">Run a search or add a watch to build your query history.</p>
                    )}
                  </div>
                </section>

                <section className="dash-card">
                  <div className="dash-card-head">
                    <div className="dash-card-title">
                      <span className="dash-card-icon amber">
                        <Zap size={15} />
                      </span>
                      <h2>Active Watches</h2>
                    </div>
                    <button type="button" className="dash-link-btn" onClick={openSetupForWatch}>
                      + New
                    </button>
                  </div>
                  <p className="dash-card-sub">Watches run on demand and use provider credits when you scan.</p>
                  <div className="automation-list">
                    {watches.length ? (
                      watches.map((watch) => {
                        const isEnabled = !pausedWatches[watch.id];
                    
  return (
                          <div className="automation-row" key={watch.id}>
                            <div className="automation-info">
                              <span className="automation-icon">
                                <Target size={15} />
                              </span>
                              <div style={{ minWidth: 0 }}>
                                <b>{watch.label}</b>
                                <small>{watch.topic || watch.anchor}</small>
                              </div>
                            </div>
                            <button
                              type="button"
                              role="switch"
                              aria-checked={isEnabled}
                              aria-label={`Toggle ${watch.label}`}
                              className={`toggle-switch ${isEnabled ? 'on' : ''}`}
                              onClick={() =>
                                setPausedWatches((prev) => ({ ...prev, [watch.id]: !prev[watch.id] }))
                              }
                            >
                              <span className="toggle-knob" />
                            </button>
                          </div>
                        );
                      })
                    ) : (
                      <p className="right-empty-note">No watches created yet.</p>
                    )}
                  </div>
                  <button type="button" className="create-watch-btn" onClick={openSetupForWatch}>
                    <Plus size={14} /> Create Watch
                  </button>
                </section>

                <section className="dash-card">
                  <div className="dash-card-head">
                    <div className="dash-card-title">
                      <span className="dash-card-icon indigo">
                        <Sparkles size={15} />
                      </span>
                      <h2>Followed Topics</h2>
                    </div>
                    <button type="button" className="dash-link-btn muted" onClick={openSetupForInterests}>
                      Edit
                    </button>
                  </div>
                  <div className="followed-topics-wrap">
                    {(profile?.preferences?.interests || []).length ? (
                      profile!.preferences.interests.map((interest) => (
                        <button
                          key={interest}
                          type="button"
                          className="topic-hashtag"
                          onClick={() => void runResearch(undefined, interest, 'web')}
                        >
                          #{interest.replaceAll(' ', '')}
                        </button>
                      ))
                    ) : (
                      <p className="right-empty-note">No topics selected yet.</p>
                    )}
                  </div>
                </section>
              </aside>

              {/* CENTER COLUMN: Filter Bar, Hero Highlight Card, Feed Cards */}
              <section className="dash-col dash-col-center">
                <div className="center-toolbar">
                  <div className="home-feed-title">
                    <Newspaper size={16} color="#dc2626" />
                    <span>Live News &amp; Watch Feed</span>
                  </div>

                  <button
                    type="button"
                    className="scan-cta-btn"
                    onClick={() => void scanNow()}
                    disabled={busy}
                  >
                    {busy ? <LoaderCircle size={15} className="spinning" /> : <Activity size={15} />}
                    <span>{busy ? 'Scanning…' : 'Scan now'}</span>
                    <ArrowRight size={14} />
                  </button>
                </div>

                <div className="feed-notice-row">
                  <Clock3 size={13} />
                  <span>
                    Good {new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 18 ? 'afternoon' : 'evening'},{' '}
                    <b>{profile?.label || 'there'}</b> ·{' '}
                    {scan?.status === 'complete'
                      ? 'Just refreshed'
                      : providerReady === false
                        ? 'Scrapingdog key not configured · live scans unavailable'
                        : 'On-demand monitoring'}{' '}
                    · {watches.length} active watch{watches.length === 1 ? '' : 'es'}
                  </span>
                  <button
                    type="button"
                    onClick={() => notify('BotherHub scans public web sources on demand when you click Scan now.')}
                  >
                    How scanning works
                  </button>
                </div>

                {error && (
                  <div className="error-banner" role="alert">
                    <X size={16} />
                    <span>{error}</span>
                    <button type="button" onClick={() => setError('')}>
                      Dismiss
                    </button>
                  </div>
                )}

                {scan && scan.status !== 'running' && (
                  <div className={`scan-status-banner ${scan.status}`}>
                    <span>
                      {scan.status === 'complete'
                        ? 'Scan complete'
                        : scan.status === 'partial'
                          ? 'Scan partially complete'
                          : 'Scan failed'}{' '}
                      · {scan.calls?.length || 0} source requests
                      {scan.error ? ` · ${scan.error}` : ''}
                    </span>
                    <button type="button" onClick={() => void openCallLog()}>
                      View call log
                    </button>
                  </div>
                )}

                {/* HERO HIGHLIGHT CARD */}
                {heroStory ? (
                  <article
                    className="hero-highlight-card"
                    onClick={() => setSelected(heroStory)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelected(heroStory);
                      }
                    }}
                  >
                    <div className="hero-glow-orb" />
                    <svg className="hero-network-svg" fill="none" viewBox="0 0 200 200" aria-hidden="true">
                      <line stroke="rgba(255,255,255,0.4)" strokeWidth="2" x1="140" x2="190" y1="40" y2="45" />
                      <line stroke="rgba(255,255,255,0.4)" strokeWidth="2" x1="140" x2="120" y1="40" y2="105" />
                      <line stroke="rgba(255,255,255,0.4)" strokeWidth="2" x1="120" x2="160" y1="105" y2="130" />
                      <line stroke="rgba(255,255,255,0.4)" strokeWidth="2" x1="120" x2="80" y1="105" y2="160" />
                      <line stroke="rgba(255,255,255,0.4)" strokeWidth="2" x1="160" x2="80" y1="130" y2="160" />
                      <line stroke="rgba(255,255,255,0.35)" strokeDasharray="3 3" strokeWidth="2" x1="140" x2="160" y1="40" y2="130" />
                      <circle fill="#ffffff" cx="140" cy="40" r="5" />
                      <circle fill="#ffffff" cx="190" cy="45" r="4" />
                      <circle fill="#ffffff" cx="120" cy="105" r="7" />
                      <circle fill="#ffffff" cx="160" cy="130" r="5" />
                      <circle fill="#ffffff" cx="80" cy="160" r="4" />
                    </svg>
                    <div className="hero-highlight-content">
                      <span className="hero-top-badge">
                        {heroStory.tier === 'high' ? 'Top pick for you' : 'Latest signal'}
                      </span>
                      <h1>{heroStory.title}</h1>
                      <div className="hero-meta-line">
                        <strong>{heroStory.evidence?.[0]?.domain || 'Web source'}</strong> · {timeAgo(heroStory.created_at)} ·{' '}
                        {heroStory.why_may_matter || heroStory.what_changed}
                      </div>
                    </div>
                  </article>
                ) : null}

                {/* CATEGORIZED LIVE NEWS WITH IMAGES & RIPPLE ENGINE (ON HOME) */}
                {profile && (
                  <NewsRipplePage
                    embedded
                    apiBase={API}
                    profileId={profile.id}
                    country={profile.country}
                    interests={profile.preferences?.interests || []}
                    watchTopic={watches[0]?.topic || watches[0]?.label}
                    onCreateWatch={(prefill) => {
                      openSetupForWatch();
                      setTopic(prefill);
                    }}
                  />
                )}

                {/* WATCH SCAN ARTICLE CARDS */}
                <div className="feed-card-list">
                  {feedStories.map((story) => (
                    <article className="feed-article-card" key={story.id}>
                      <div className="article-subhead">
                        <span className="article-source-time">
                          {story.evidence?.[0]?.domain || 'WEB SOURCE'} · {timeAgo(story.created_at).toUpperCase()}
                        </span>
                        <span className={`article-badge ${story.provenance === 'seeded' ? 'seeded' : 'live'}`}>
                          {story.provenance === 'seeded' ? 'SAMPLE' : 'LIVE'}
                        </span>
                        {story.tier === 'high' && <span className="article-badge tier-high">High Signal</span>}
                      </div>

                      <button type="button" className="article-title-btn" onClick={() => setSelected(story)}>
                        {story.title}
                      </button>

                      <p className="article-excerpt">{story.what_changed}</p>

                      <div className="article-tags">
                        {profile?.preferences?.interests?.[0] && (
                          <span className="article-tag-sky">{profile.preferences.interests[0]}</span>
                        )}
                        <span className="article-tag-slate">Score {Math.round(story.priority)} · heuristic</span>
                        {story.ranking?.corroboration && (
                          <span className="article-tag-slate">{story.ranking.corroboration}</span>
                        )}
                      </div>

                      {story.ranking?.why_ranked?.length ? (
                        <details className="why-score-details">
                          <summary>Why this score?</summary>
                          <div className="why-score-body">
                            {story.ranking.why_ranked.map((r) => (
                              <span key={r}>• {r}</span>
                            ))}
                          </div>
                        </details>
                      ) : null}

                      {story.why_may_matter && (
                        <div className="article-context-banner">
                          <Zap size={15} />
                          <span>{story.why_may_matter}</span>
                        </div>
                      )}

                      <div className="article-actions">
                        <div className="article-action-group">
                          <button type="button" className="article-ghost-btn" onClick={() => void saveStory(story)}>
                            <Bookmark size={14} />
                            <span>{savedIds[story.id] ? 'Saved' : 'Save'}</span>
                          </button>
                          <button type="button" className="article-ghost-btn" onClick={() => void dismissStory(story)}>
                            <Slash size={14} />
                            <span>Not interested</span>
                          </button>
                          <span className="article-following-pill">
                            <Check size={13} />
                            <span>Following</span>
                          </span>
                        </div>

                        <button type="button" className="article-evidence-cta" onClick={() => setSelected(story)}>
                          <ExternalLink size={13} />
                          <span>View evidence</span>
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              </section>

              {/* RIGHT COLUMN: Highlights, Monitoring Status, Relevant Alerts */}
              <aside className="dash-col dash-col-right">
                <section className="dash-card">
                  <div className="dash-card-head">
                    <span className="highlights-overline">
                      {(profile?.preferences?.interests || ['Live Signals']).slice(0, 2).join(', ')}
                    </span>
                    <span className="live-ping-dot" aria-hidden="true">
                      <span />
                      <span />
                    </span>
                  </div>
                  <div className="snippet-list">
                    {visibleStories.length ? (
                      visibleStories.slice(0, 3).map((story) => (
                        <button
                          type="button"
                          className="snippet-item"
                          key={story.id}
                          onClick={() => setSelected(story)}
                        >
                          <div className="snippet-top">
                            <b>{story.title}</b>
                            <span className={`snippet-tier-badge ${story.tier}`}>
                              {story.tier === 'high' ? 'HIGH' : story.tier === 'worth_noting' ? 'MEDIUM' : 'LOW'}
                            </span>
                          </div>
                          <p className="snippet-sub">{story.why_may_matter || story.what_changed}</p>
                        </button>
                      ))
                    ) : (
                      <p className="right-empty-note">Run a scan to see key changes across your watched contexts.</p>
                    )}
                  </div>
                </section>

                <section className="dash-card">
                  <div className="dash-card-head">
                    <div className="dash-card-title">
                      <span className="dash-card-icon teal">
                        <Zap size={15} />
                      </span>
                      <h2>Monitoring Status</h2>
                    </div>
                    {scan?.calls?.length ? (
                      <button type="button" className="dash-link-btn" onClick={() => void openCallLog()}>
                        Call log
                      </button>
                    ) : null}
                  </div>
                  <div className="monitoring-rows">
                    {[
                      { name: 'Google News v2 · Scrapingdog', id: 'google_news' },
                      { name: 'Search + AI Overview · Scrapingdog', id: 'google_search' },
                      { name: 'Google AI Mode · Scrapingdog', id: 'google_ai_mode' },
                      { name: 'Shopping & Amazon · Scrapingdog', id: 'google_shopping' },
                    ].map((engine) => {
                      const status = adapterStatus(engine.id);
                  
  return (
                        <div className={`monitoring-row ${status.cls === 'off' ? 'muted' : ''}`} key={engine.id}>
                          <span>{engine.name}</span>
                          <span className={`status-pill ${status.cls}`}>{status.label}</span>
                        </div>
                      );
                    })}
                  </div>
                </section>

                <section className="dash-card">
                  <div className="dash-card-head">
                    <div className="dash-card-title">
                      <span className="dash-card-icon rose">
                        <Bell size={15} />
                      </span>
                      <h2>Relevant alerts</h2>
                    </div>
                    <button type="button" className="dash-link-btn" onClick={() => setPage('alerts')}>
                      Open Alerts
                    </button>
                  </div>
                  <div className="alert-rows">
                    {visibleStories.length ? (
                      visibleStories.slice(0, 3).map((story, idx) => (
                        <button
                          type="button"
                          className="alert-row"
                          key={story.id}
                          onClick={() => setSelected(story)}
                        >
                          <span className={`alert-row-icon ${idx > 0 ? 'neutral' : ''}`}>
                            {idx === 0 ? <Bell size={15} /> : <TrendingUp size={15} />}
                          </span>
                          <span>
                            <b>{story.title}</b>
                            <small>{timeAgo(story.created_at)}</small>
                          </span>
                        </button>
                      ))
                    ) : (
                      <p className="right-empty-note">Alerts from high-signal changes will appear here after scanning.</p>
                    )}
                  </div>
                </section>
              </aside>
            </div>
          </main>

          <footer className="app-footer">
            <div className="app-footer-inner">
              <div className="footer-status">
                <span className="footer-dot" />
                <span>Systems operational</span>
              </div>
              <span>BotherHub Intelligence Platform © 2026 · Public web signals · Evidence linked</span>
            </div>
          </footer>
        </>
      )}

      {selected && (
        <StoryPanel
          story={selected}
          profileId={profile!.id}
          onClose={() => setSelected(null)}
          notify={notify}
        />
      )}
      {callLog && <CallLogPanel calls={callLog} onClose={() => setCallLog(null)} />}
      {diagnosticsOpen && (
        <RegionDiagnosticsDrawer
          region={detectedRegion}
          profile={profile}
          refreshing={regionRefreshing}
          onRefresh={() => void refreshRegion()}
          onClose={() => setDiagnosticsOpen(false)}
        />
      )}
      {beamOpen && (
        <aside className="beam-chat-panel" role="dialog" aria-modal="false" aria-labelledby="beam-chat-title">
          <header className="beam-chat-head">
            <img src={beamMascot} alt="" />
            <span><b id="beam-chat-title">Ask Beam</b><small>Live web intelligence assistant</small></span>
            <button type="button" aria-label="Close Beam chat" onClick={() => setBeamOpen(false)}><X size={18} /></button>
          </header>
          <div className="beam-chat-messages" aria-live="polite">
            {beamMessages.map((message) => (
              <div className={`beam-chat-message ${message.role}`} key={message.id}>
                <p>{message.text}</p>
                {message.sources?.length ? (
                  <div className="beam-chat-sources">
                    {message.sources.map((source) => (
                      <a key={source.url} href={source.url} target="_blank" rel="noreferrer">
                        <ExternalLink size={12} /><span>{source.title || source.domain}</span>
                      </a>
                    ))}
                  </div>
                ) : null}
              </div>
            ))}
            {beamBusy && <div className="beam-chat-message assistant"><p>Checking live sources…</p></div>}
            <div ref={beamEndRef} />
          </div>
          <form className="beam-chat-form" onSubmit={(event) => void sendBeamMessage(event)}>
            <input
              value={beamInput}
              onChange={(event) => setBeamInput(event.target.value)}
              placeholder="Ask about news, a company or a product…"
              aria-label="Message Beam"
            />
            <button type="submit" aria-label="Send message" disabled={beamBusy || !beamInput.trim()}>
              {beamBusy ? <LoaderCircle size={16} className="spinning" /> : <ArrowRight size={17} />}
            </button>
          </form>
          <p className="beam-chat-note">Live public sources · Evidence linked · Scores are heuristic</p>
        </aside>
      )}
      <button
        className="beam-mascot"
        type="button"
        aria-label={beamOpen ? 'Close Beam chat' : 'Open Beam chat'}
        aria-expanded={beamOpen}
        onClick={(event) => {
          const opening = !beamOpen;
          if (opening && beamMessages.length === 0) {
            setBeamMessages([{
              id: 'beam-welcome',
              role: 'assistant',
              text: 'Hey! I’m Beam. Ask me about recent news, a company, a product price, or a market trend. I’ll search live public sources and show you the evidence.',
            }]);
          }
          setBeamOpen(opening);

          const character = event.currentTarget.firstElementChild!;
          character.getAnimations().find((animation) => animation.id === 'beam-hello')?.cancel();
          const glow = 'drop-shadow(0 0 8px #7cb7f5)';
          const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
          character.animate(
            reducedMotion
              ? [{ filter: 'none' }, { filter: glow }, { filter: 'none' }]
              : [
                { translate: '0 0', filter: 'none' },
                { translate: '0 -10px', filter: glow },
                { translate: '0 0', filter: 'none' },
              ],
            { id: 'beam-hello', duration: 500, easing: 'ease-in-out' },
          );
        }}
      >
        <span className="beam-character">
          <img src={beamMascot} width={200} height={300} alt="" />
        </span>
        <span className="beam-greeting" role="status">{beamOpen ? 'Close chat' : 'Ask Beam'}</span>
      </button>
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
}

/* ==========================================================================
   RESEARCH PAGE — ChatGPT-style 2-Column Workspace (Image 3)
   ========================================================================== */
function ResearchPage({
  profile,
  query,
  setQuery,
  mode,
  setMode,
  data,
  setData,
  busy,
  error,
  onSearch,
  onWatch,
  watches,
  history,
  onOpenSignal,
  onOpenRankChecker,
}: {
  profile: Profile;
  query: string;
  setQuery: (q: string) => void;
  mode: ResearchMode;
  setMode: (mode: ResearchMode) => void;
  data: ResearchData | null;
  setData: (d: ResearchData | null) => void;
  busy: boolean;
  error: string;
  onSearch: (preset?: string, mode?: ResearchMode, targetCountry?: string) => void;
  onWatch: () => void;
  watches: Watch[];
  history: QueryHistoryItem[];
  onOpenSignal: (story: Story) => void;
  onOpenRankChecker: () => void;
}) {
  const [filter, setFilter] = useState('all');
  const [sidebarFilter, setSidebarFilter] = useState('');
  const [modeMenuOpen, setModeMenuOpen] = useState(false);
  const modeMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => setFilter('all'), [data?.searched_at]);

  useEffect(() => {
    if (!modeMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (modeMenuRef.current && !modeMenuRef.current.contains(e.target as Node)) {
        setModeMenuOpen(false);
      }
    };
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setModeMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onEsc);

  return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onEsc);
    };
  }, [modeMenuOpen]);

  const sources = data?.sources.filter((source) => filter === 'all' || source.engines.includes(filter)) || [];
  const countryName: Record<string, string> = { in: 'India', us: 'United States', gb: 'United Kingdom' };
  const queryAsin = extractAsin(query);
  const watched = watches.some(
    (watch) =>
      watch.active &&
      (watch.label.toLowerCase() === query.trim().toLowerCase() ||
        Boolean(queryAsin && watch.anchor.toUpperCase() === queryAsin)),
  );
  const adapterName = (value: string) =>
    ({
      google_search: 'Google Search',
      google_ai_mode: 'Google AI Mode',
      yahoo_search: 'Yahoo Search · Scrapingdog',
      bing_search: 'Bing Search',
      duckduckgo_search: 'DuckDuckGo Search',
      google_news: 'Google News',
      google_trends: 'Google Trends',
      google_trends_autocomplete: 'Google Trends Topics',
      google_shopping: 'Google Shopping',
      google_jobs: 'Google Jobs',
      google_ads_transparency: 'Google Ads Transparency',
      google_finance: 'Google Finance',
      google_patents: 'Google Patents',
      google_play: 'Google Play Store',
      google_maps: 'Google Maps',
      amazon_search: 'Amazon Search',
      amazon_product: 'Amazon Product',
      amazon_offers: 'Amazon Offers',
      linkedin_company: 'LinkedIn Company',
      linkedin_jobs: 'LinkedIn Jobs',
      x_profile: 'X Profile',
      youtube_search: 'Creator Social Signals',
    }[value] || value.replaceAll('_', ' '));

  const modes: { id: ResearchMode; label: string; detail: string; credits: string }[] = [
    { id: 'web', label: 'Deep research · Web & News', detail: 'Exhaustive analysis, live web & news crawling', credits: '~10 credits' },
    { id: 'ai_search', label: 'AI Search Intel (SERP vs AI Mode)', detail: 'Compare traditional Google SERP vs Google AI Overview & AI Mode', credits: '~15 credits' },
    { id: 'convergence', label: '360° Signal Convergence', detail: 'Correlate Search, AI, News, Ads, LinkedIn, Patents, Reviews & Social', credits: '~35 credits' },
    { id: 'company_intel', label: 'Company 360 (LinkedIn + Ads + Patents)', detail: 'LinkedIn company & hiring, Ads Transparency & Patent R&D', credits: '~20 credits' },
    { id: 'seo', label: 'SEO Competitors & SERP', detail: 'Regional SERP overlap, ranking domains & competitor strength', credits: '~5 credits' },
    { id: 'business', label: 'Business & Hiring', detail: 'Company web, Google News & Google Jobs signals', credits: '~15 credits' },
    { id: 'patents', label: 'Google Patents R&D', detail: 'Patent filings, assignees, inventors & CPC codes', credits: '~10 credits' },
    { id: 'finance', label: 'Google Finance', detail: 'Stock quotes, price movements & key financial metrics', credits: '~10 credits' },
    { id: 'trends', label: 'Trend movement', detail: 'Google Trends topics & search/news momentum heuristic', credits: '~10 credits' },
    { id: 'products', label: 'Product prices & reviews', detail: 'Amazon discovery, reviews pain themes + Google Shopping', credits: '2–12 credits' },
    { id: 'local', label: 'Local & Maps', detail: 'Places, ratings, reviews & addresses via Google Maps', credits: '~5 credits' },
    { id: 'keywords', label: 'Multi-Engine Keyword Match', detail: 'Exact phrases across Google, Bing & Yahoo', credits: '~15 credits' },
    { id: 'jobs', label: 'Hiring signals', detail: 'Public job listings by company and location', credits: '~5 credits' },
  ];

  const activeModeObj = modes.find((m) => m.id === mode) || modes[0];

  const categoryPrompts = [
    { label: '360° Signal Convergence', icon: Radio, prompt: 'OpenAI', mode: 'convergence' as ResearchMode },
    { label: 'AI Search vs SERP', icon: Sparkles, prompt: 'Best AI automation platforms', mode: 'ai_search' as ResearchMode },
    { label: 'SEO competitors', icon: Globe2, prompt: 'best AI automation platform', mode: 'seo' as ResearchMode },
    { label: 'Company 360 (LinkedIn+Ads)', icon: Briefcase, prompt: 'monday.com', mode: 'company_intel' as ResearchMode },
    { label: 'Patents R&D', icon: Cpu, prompt: 'Tesla', mode: 'patents' as ResearchMode },
    { label: 'Product & Pain Intel', icon: Package, prompt: 'iPhone 17', mode: 'products' as ResearchMode },
    { label: 'Local places', icon: MapPin, prompt: 'cafes in Jaipur', mode: 'local' as ResearchMode },
    { label: 'Hiring signals', icon: Search, prompt: 'Best AI companies hiring', mode: 'jobs' as ResearchMode },
  ];

  const filteredHistory = history.filter((item) =>
    item.query.toLowerCase().includes(sidebarFilter.toLowerCase()),
  );

  const signalStory = (signal: ResearchData['related_signals'][number]): Story => ({
    id: signal.id,
    title: signal.title,
    event_kind: 'changed',
    what_changed: signal.what_changed,
    why_may_matter: signal.why_may_matter,
    counter_evidence: '',
    tier: 'worth_noting',
    priority: 0,
    provenance: signal.provenance,
    created_at: signal.created_at,
    evidence: [{ url: signal.source_url, domain: signal.domain, observed_at: signal.created_at, provenance: signal.provenance }],
    ranking: { evidence_label: 'heuristic' },
  });

  const handleNewResearch = () => {
    setData(null);
    setQuery('');
    const el = document.getElementById('research-query-input') as HTMLTextAreaElement | null;
    window.setTimeout(() => el?.focus(), 40);
  };
  return (
    <div className="research-shell">
      {/* Left Sidebar: Past Research & Saved Contexts */}
      <aside className="research-sidebar" aria-label="Research thread history">
        <div className="research-sidebar-top">
          <button type="button" className="new-research-btn" onClick={handleNewResearch}>
            <span className="new-research-btn-left">
              <Plus size={16} />
              <span>New research</span>
            </span>
            <kbd>⌘K</kbd>
          </button>

          <div className="sidebar-filter-wrap">
            <Search size={14} />
            <input
              type="text"
              value={sidebarFilter}
              onChange={(e) => setSidebarFilter(e.target.value)}
              placeholder="Search past research..."
            />
          </div>
        </div>

        <div className="research-history-scroll">
          <div>
            <span className="history-group-label">Recent Searches</span>
            <div className="history-thread-list">
              {filteredHistory.length ? (
                filteredHistory.map((item, idx) => {
                  const isActive = data?.query.toLowerCase() === item.query.toLowerCase();
              
  return (
                    <button
                      key={`${item.query}-${idx}`}
                      type="button"
                      className={`history-thread-item ${isActive ? 'active' : ''}`}
                      onClick={() => onSearch(item.query, item.mode)}
                    >
                      <span className="truncate">{item.query}</span>
                      {isActive && <span className="history-active-dot" />}
                    </button>
                  );
                })
              ) : (
                <p style={{ padding: '4px 10px', margin: 0, fontSize: 12, color: '#94a3b8' }}>
                  No recent queries yet.
                </p>
              )}
            </div>
          </div>

          {watches.length > 0 && (
            <div>
              <span className="history-group-label">Saved Contexts</span>
              <div className="history-thread-list">
                {watches
                  .filter((w) => w.label.toLowerCase().includes(sidebarFilter.toLowerCase()))
                  .map((watch) => (
                    <button
                      key={watch.id}
                      type="button"
                      className="history-thread-item"
                      onClick={() => onSearch(watch.topic || watch.label, 'web')}
                    >
                      <span className="truncate">{watch.label}</span>
                    </button>
                  ))}
              </div>
            </div>
          )}
        </div>

        <div className="research-sidebar-foot">
          <span className="engine-version">
            <span className="dot" />
            Crawler Engine v2.4
          </span>
          <span className="engine-synced">Synced</span>
        </div>
      </aside>

      {/* Main Content Canvas */}
      <main className="research-canvas">
        <div className="research-top-pill-row">
          <span className="research-agent-pill">
            <Zap size={13} />
            <span>
              AI Deep Research Agent • {countryName[profile.country] || profile.country.toUpperCase()} ·{' '}
              {profile.profile_type === 'business' ? 'Business lens' : 'Personal lens'}
            </span>
          </span>
        </div>

        {/* Empty / Prompt Hero State OR 360 Signal Convergence Lab */}
        {mode === 'convergence' ? (
          <div className="research-results-shell">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <button type="button" className="explore-chip-btn" onClick={() => setMode('web')}>
                ← Back to Standard Research
              </button>
            </div>
            <ConvergenceLab apiBase={API} profileId={profile.id} country={profile.country} />
          </div>
        ) : !data && !busy && !error ? (
          <div className="research-hero-box">
            <div className="research-hero-head">
              <h1>What do you want to research?</h1>
              <p>Search the web or extract intelligence directly from live public sources.</p>
            </div>

            <form
              className="research-prompt-card"
              onSubmit={(e) => {
                e.preventDefault();
                onSearch(undefined, mode);
              }}
            >
              <label className="sr-only" htmlFor="research-query-input">
                Research query
              </label>
              <textarea
                id="research-query-input"
                className="research-textarea"
                rows={4}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    if (query.trim().length >= 2) onSearch(undefined, mode);
                  }
                }}
                placeholder="Analyse my competitors, compare products, explore a market or extract information from a website..."
              />

              <div className="research-selectors">
                <div className="research-selector-wrap" ref={modeMenuRef}>
                  <button
                    type="button"
                    className="research-selector-btn"
                    onClick={() => setModeMenuOpen((v) => !v)}
                    aria-expanded={modeMenuOpen}
                  >
                    <span className="research-selector-left">
                      <span className="research-selector-dot" />
                      <span>{activeModeObj.label}</span>
                      <span className="research-selector-hint">({activeModeObj.detail})</span>
                    </span>
                    <ChevronDown size={16} />
                  </button>

                  {modeMenuOpen && (
                    <div className="research-dropdown-menu" role="listbox">
                      {modes.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          className={`research-dropdown-item ${mode === item.id ? 'active' : ''}`}
                          onClick={() => {
                            setMode(item.id);
                            setModeMenuOpen(false);
                          }}
                        >
                          <span>
                            <b>{item.label}</b>
                            <small>{item.detail}</small>
                          </span>
                          <small>{item.credits}</small>
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div className="research-selector-btn" style={{ cursor: 'default' }}>
                  <span className="research-selector-left">
                    <Globe2 size={16} />
                    <span>All sources</span>
                    <span className="research-selector-hint">
                      (Live Web, Industry News, Trends, Shopping · {countryName[profile.country] || profile.country.toUpperCase()})
                    </span>
                  </span>
                </div>
              </div>

              <div className="research-prompt-toolbar">
                <div className="research-toolbar-left">
                  {watches[0] && (
                    <button
                      type="button"
                      className="research-dashed-btn"
                      onClick={() => setQuery(watches[0].topic || watches[0].label)}
                    >
                      <Link2 size={13} />
                      <span>Use watch: {watches[0].label}</span>
                    </button>
                  )}
                  <span className="research-credits-note">
                    Est. {mode === 'products' && queryAsin ? '~1 credit · Amazon Product' : activeModeObj.credits}
                  </span>
                </div>

                <button
                  type="submit"
                  className="run-research-btn"
                  disabled={busy || query.trim().length < 2}
                >
                  <span>Run research</span>
                  <ArrowRight size={15} />
                </button>
              </div>
            </form>

            <div className="explore-categories">
              <p className="explore-categories-title">Explore research categories</p>
              <div className="explore-chips-row">
                {categoryPrompts.map((chip) => {
                  const Icon = chip.icon;
              
  return (
                    <button
                      key={chip.label}
                      type="button"
                      className="explore-chip-btn"
                      onClick={() => {
                        setQuery(chip.prompt);
                        setMode(chip.mode);
                        document.getElementById('research-query-input')?.focus();
                      }}
                    >
                      <Icon size={15} />
                      <span>{chip.label}</span>
                    </button>
                  );
                })}
                <button type="button" className="explore-chip-btn" onClick={onOpenRankChecker}>
                  <Target size={15} />
                  <span>Keyword Rank Checker</span>
                </button>
              </div>
            </div>
          </div>
        ) : (
          /* Live Evidence Results View */
          <div className="research-results-shell">
            <form
              className="research-compact-bar"
              onSubmit={(e) => {
                e.preventDefault();
                onSearch(undefined, mode);
              }}
            >
              <Search size={16} color="#94a3b8" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ask another research question..."
              />
              <select value={mode} onChange={(e) => setMode(e.target.value as ResearchMode)}>
                <option value="web">Web & News</option>
                <option value="ai_search">AI Search vs SERP</option>
                <option value="convergence">360° Signal Convergence</option>
                <option value="company_intel">Company 360 (LinkedIn+Ads)</option>
                <option value="seo">SEO Competitors</option>
                <option value="business">Business</option>
                <option value="patents">Patents R&amp;D</option>
                <option value="finance">Finance</option>
                <option value="trends">Trends</option>
                <option value="products">Products &amp; Reviews</option>
                <option value="local">Local &amp; Maps</option>
                <option value="jobs">Hiring</option>
                <option value="keywords">Keyword Match</option>
              </select>
              <button
                type="submit"
                className="run-research-btn"
                style={{ padding: '8px 16px', marginLeft: 0 }}
                disabled={busy || query.trim().length < 2}
              >
                {busy ? <LoaderCircle size={15} className="spinning" /> : <ArrowRight size={15} />}
                <span>{busy ? 'Running…' : 'Run'}</span>
              </button>
            </form>

            {error && (
              <div className="error-banner" role="alert">
                <X size={16} />
                <span>{error}</span>
              </div>
            )}

            {busy && (
              <div className="research-loading-card">
                <LoaderCircle size={20} className="spinning" color="#dc2626" />
                <div>
                  <b>Gathering live context</b>
                  <small>Querying Scrapingdog sources and ranking results against your interests.</small>
                </div>
              </div>
            )}

            {data && (
              <>
                <div className="research-meta">
                  <span>
                    <Clock3 size={13} /> Searched {new Date(data.searched_at).toLocaleString()}
                  </span>
                  <i />
                  <span>
                    {data.sources.length} unique source{data.sources.length === 1 ? '' : 's'} after URL deduplication
                  </span>
                  <span>
                    {activeModeObj.label} · {countryName[data.context.country] || data.context.country.toUpperCase()}
                  </span>
                  <span className="research-heuristic">Relevance ranking · heuristic</span>
                </div>

                {data.engines.some((engine) => engine.error) && (
                  <div
                    className={data.mode === 'trends' && data.sources.length > 0 ? 'provider-fallback-info' : 'provider-warning'}
                    role="status"
                  >
                    <Activity size={16} />
                    <span>
                      {data.mode === 'trends' && data.sources.length > 0 ? (
                        <>
                          <b>Google Trends time-series API unavailable upstream — </b>
                          showing live Google Trends topic suggestions + Search &amp; News momentum signals below.
                        </>
                      ) : (
                        <>
                          <b>
                            {data.engines
                              .filter((engine) => engine.error)
                              .map((engine) => adapterName(engine.adapter))
                              .join(', ')}{' '}
                            could not respond on this request.
                          </b>{' '}
                          Available source results are shown below.
                        </>
                      )}
                    </span>
                  </div>
                )}

                {data.synthesis && (
                  <section className="synthesis-card" aria-label="Research synthesis">
                    <div className="synthesis-head">
                      <span className="synthesis-badge">Direct Answer</span>
                      <span className={`synthesis-pill ${data.synthesis.distinct_domains >= 2 ? 'multi' : 'single'}`}>
                        {data.synthesis.corroboration} ({data.synthesis.distinct_domains} domains)
                      </span>
                      <span className={`synthesis-pill ${data.synthesis.freshness === 'CACHED' ? 'cached' : 'live'}`}>
                        {data.synthesis.freshness}
                      </span>
                    </div>
                    <p className="synthesis-answer">{data.synthesis.direct_answer}</p>
                    <p className="synthesis-region">{data.synthesis.regional_context}</p>

                    {data.synthesis.trend_summary && (
                      <div className="trend-score-box">
                        <div className="trend-score-top">
                          <b>Trend Score: {data.synthesis.trend_summary.trend_score}/100</b>
                          <span>Heuristic · {data.synthesis.trend_summary.distinct_sources} distinct sources</span>
                        </div>
                        <p><strong>Observed Trend:</strong> {data.synthesis.trend_summary.observed_trend}</p>
                        <p><strong>Interpretation:</strong> {data.synthesis.trend_summary.interpretation}</p>
                        {data.synthesis.trend_summary.topic_suggestions &&
                          data.synthesis.trend_summary.topic_suggestions.length > 0 && (
                            <div className="trend-topics-row">
                              <small>Google Trends Topics:</small>
                              {data.synthesis.trend_summary.topic_suggestions.map((topic) => (
                                <a
                                  key={`${topic.title}-${topic.mid}`}
                                  href={topic.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="trend-topic-chip"
                                >
                                  {topic.title} ({topic.type}) <ArrowUpRight size={11} />
                                </a>
                              ))}
                            </div>
                          )}
                      </div>
                    )}

                    {data.synthesis.ai_search && (
                      <div className="conv-panel" style={{ marginTop: 12 }}>
                        <div className="conv-panel-head">
                          <Sparkles size={15} color="#be123c" />
                          <h4>AI Search Intelligence (Traditional SERP vs Google AI Mode / Overview)</h4>
                        </div>
                        <p className="conv-insight">{data.synthesis.ai_search.insight}</p>
                        {data.synthesis.ai_search.ai_answer && (
                          <p className="conv-ai-snippet">{data.synthesis.ai_search.ai_answer.slice(0, 380)}</p>
                        )}
                        <div className="conv-two-col">
                          <div>
                            <small>TRADITIONAL GOOGLE SERP</small>
                            <ul>
                              {data.synthesis.ai_search.traditional_domains.slice(0, 5).map((s) => (
                                <li key={s.url}>
                                  #{s.position ?? '-'} <a href={s.url} target="_blank" rel="noreferrer">{s.domain}</a>
                                </li>
                              ))}
                            </ul>
                          </div>
                          <div>
                            <small>GOOGLE AI CITATIONS ({data.synthesis.ai_search.overlap_pct}% OVERLAP)</small>
                            <ul>
                              {data.synthesis.ai_search.ai_cited_domains.slice(0, 5).map((c) => (
                                <li key={c.url}>
                                  <a href={c.url} target="_blank" rel="noreferrer">{c.domain}</a>
                                </li>
                              ))}
                            </ul>
                          </div>
                        </div>
                      </div>
                    )}

                    {data.synthesis.customer_pain && (
                      <div className="conv-panel" style={{ marginTop: 12 }}>
                        <div className="conv-panel-head">
                          <PackageSearch size={15} color="#be123c" />
                          <h4>Customer Pain &amp; Review Intelligence ({data.synthesis.customer_pain.reviews_analyzed} verified reviews)</h4>
                        </div>
                        <p className="conv-insight">{data.synthesis.customer_pain.note}</p>
                        {data.synthesis.customer_pain.themes.length > 0 && (
                          <div className="pain-theme-list">
                            {data.synthesis.customer_pain.themes.map((t) => (
                              <div className="pain-theme-row" key={t.theme}>
                                <b>{t.theme}</b>
                                <span>{t.share_pct}% ({t.mentions} mentions)</span>
                                <em>{t.sentiment}</em>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    {mode === 'products' && (
                      <StockRestockPanel
                        apiBase={API}
                        profileId={profile.id}
                        sources={data.sources}
                      />
                    )}

                    {data.synthesis.linkedin && (
                      <div className="conv-panel" style={{ marginTop: 12 }}>
                        <div className="conv-panel-head">
                          <Briefcase size={15} color="#be123c" />
                          <h4>LinkedIn Company &amp; Hiring Intelligence</h4>
                        </div>
                        <p className="conv-insight">{data.synthesis.linkedin.observation}</p>
                      </div>
                    )}

                    {data.synthesis.seo && data.synthesis.seo.competitors.length > 0 && (
                      <div className="seo-table-wrap">
                        <div className="seo-table-head">
                          <div>
                            <b>
                              SERP Competitors · {data.synthesis.seo.keyword} ({data.synthesis.seo.target_country} · {data.synthesis.seo.language})
                            </b>
                            <span style={{ display: 'block', marginTop: 2 }}>
                              {data.synthesis.seo.score_label || 'Heuristic SEO competitor score'} from SERP overlap, presence & position
                            </span>
                          </div>
                          <div className="seo-market-switch" role="group" aria-label="Compare SERP by country">
                            {[
                              { code: 'us', label: 'US SERP' },
                              { code: 'in', label: 'India SERP' },
                              { code: 'gb', label: 'UK SERP' },
                            ].map((mkt) => {
                              const activeMkt = data.synthesis?.seo?.target_country.toLowerCase() === mkt.code;
                          
  return (
                                <button
                                  key={mkt.code}
                                  type="button"
                                  className={`seo-mkt-btn ${activeMkt ? 'active' : ''}`}
                                  onClick={() => onSearch(data.query, 'seo', mkt.code)}
                                  disabled={busy}
                                >
                                  {mkt.label}
                                </button>
                              );
                            })}
                            <button type="button" className="seo-mkt-btn" onClick={onOpenRankChecker}>
                              Rank Checker →
                            </button>
                          </div>
                        </div>
                        <table className="seo-table">
                          <thead>
                            <tr>
                              <th>Keyword</th>
                              <th>Country</th>
                              <th>SERP Pos</th>
                              <th>Domain</th>
                              <th>Avg Pos</th>
                              <th>Overlap</th>
                              <th>Competitor Score</th>
                              <th>Strength</th>
                              <th>Source URL</th>
                              <th>Observed</th>
                            </tr>
                          </thead>
                          <tbody>
                            {data.synthesis.seo.competitors.slice(0, 8).map((c) => (
                              <tr key={c.domain}>
                                <td>{c.keyword || data.synthesis?.seo?.keyword}</td>
                                <td>{c.country || data.synthesis?.seo?.target_country}</td>
                                <td>#{c.best_position ?? Math.round(c.avg_position)}</td>
                                <td>
                                  <b>{c.domain}</b>
                                </td>
                                <td>#{c.avg_position}</td>
                                <td>{c.keyword_overlap}%</td>
                                <td>{c.competitor_score}</td>
                                <td>
                                  <span className={`seo-strength ${c.strength.toLowerCase()}`}>{c.strength}</span>
                                </td>
                                <td>
                                  <a href={c.sample_url} target="_blank" rel="noreferrer">
                                    Open URL <ArrowUpRight size={12} />
                                  </a>
                                </td>
                                <td>{c.observed_at ? timeAgo(c.observed_at) : timeAgo(data.searched_at)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {data.synthesis.key_findings.length > 0 && (
                      <div className="synthesis-findings">
                        <b>Key Findings & References</b>
                        <ul>
                          {data.synthesis.key_findings.map((f, idx) => (
                            <li key={`${f.source_url}-${idx}`}>
                              <a href={f.source_url} target="_blank" rel="noreferrer">{f.claim}</a>
                              <span>
                                {' '}— Evidence: {f.evidence || f.detail} · Source: <em>{f.source}</em> · {f.timestamp ? timeAgo(f.timestamp) : 'Recent'} ·{' '}
                                <b>{f.freshness || 'LIVE'}</b>
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </section>
                )}

                <div className="research-layout">
                  <section className="research-results">
                    <div className="research-section-head">
                      <div>
                        <h2>Evidence gathered</h2>
                        <p>Pages found for “{data.query}”</p>
                      </div>
                      <button
                        type="button"
                        className="watch-query"
                        onClick={onWatch}
                        disabled={watched || busy}
                      >
                        {watched ? (
                          <>
                            <Check size={15} /> Watching
                          </>
                        ) : (
                          <>
                            <Plus size={15} /> {queryAsin ? 'Watch price & stock' : 'Watch this context'}
                          </>
                        )}
                      </button>
                    </div>

                    <div className="engine-strip" aria-label="Search engine results">
                      {data.engines.map((engine) => (
                        <div
                          className={`engine-state ${engine.error ? 'engine-error' : 'engine-ok'}`}
                          key={engine.adapter}
                        >
                          {engine.adapter === 'google_news' ? (
                            <Newspaper size={15} />
                          ) : engine.adapter === 'amazon_product' ? (
                            <PackageSearch size={15} />
                          ) : (
                            <Globe2 size={15} />
                          )}
                          <span>
                            <b>{adapterName(engine.adapter)}</b>
                            <small>
                              {engine.error
                                ? 'Request failed'
                                : `${engine.result_count} results · ${engine.latency_ms ?? '—'} ms${engine.credits != null ? ` · ~${engine.credits} credits est.` : ''}`}
                            </small>
                          </span>
                        </div>
                      ))}
                    </div>

                    <details className="research-trace">
                      <summary>View request trace</summary>
                      {data.engines.map((engine) => (
                        <div key={engine.adapter}>
                          <b>{adapterName(engine.adapter)}</b>
                          <code>
                            {engine.endpoint} ·{' '}
                            {Object.entries(engine.params)
                              .map(([key, value]) => `${key}=${value}`)
                              .join(' · ')}
                          </code>
                          <span>
                            {engine.status_code ? `HTTP ${engine.status_code}` : 'No HTTP response'}
                            {engine.credits != null && ` · ${engine.credits} estimated credits`}
                          </span>
                          {engine.error && <small>{engine.error}</small>}
                        </div>
                      ))}
                    </details>

                    <div className="research-filters" aria-label="Filter research sources">
                      {[
                        ['all', 'All sources'],
                        ['google_search', 'Google Web'],
                        ['google_ai_mode', 'AI Mode'],
                        ['bing_search', 'Bing'],
                        ['duckduckgo_search', 'DuckDuckGo'],
                        ['yahoo_search', 'Yahoo'],
                        ['google_news', 'News'],
                        ['google_trends', 'Trends'],
                        ['google_shopping', 'Shopping'],
                        ['google_jobs', 'Jobs'],
                        ['amazon_product', 'Amazon'],
                      ]
                        .filter(([id]) => id === 'all' || data.engines.some((engine) => engine.adapter === id))
                        .map(([id, label]) => (
                          <button
                            key={id}
                            type="button"
                            className={filter === id ? 'active' : ''}
                            onClick={() => setFilter(id)}
                          >
                            {label}
                            {id === 'all' && <span>{data.sources.length}</span>}
                          </button>
                        ))}
                    </div>

                    {sources.length ? (
                      <div className="research-source-list">
                        {sources.map((source) => (
                          <article className="research-source" key={source.url}>
                            <div className="research-source-top">
                              <span className="source-domain">
                                <Globe2 size={13} />
                                {source.domain}
                              </span>
                              {source.seller && !source.engines.some((e) => e === 'google_shopping' || e === 'amazon_product' || e === 'amazon_search') && (
                                <span>{source.seller}</span>
                              )}
                              <span>
                                {source.published_at ? `Published ${source.published_at}` : `Seen ${timeAgo(source.observed_at)}`}
                              </span>
                              <span className="source-engine-tags">
                                {source.engines.map((engine) => (
                                  <i key={engine}>{adapterName(engine)}</i>
                                ))}
                              </span>
                            </div>
                            <a className="research-source-title" href={source.url} target="_blank" rel="noreferrer">
                              {source.title}
                              <ArrowUpRight size={16} />
                            </a>
                            {source.snippet && <p>{source.snippet}</p>}
                            {source.trend_series?.length ? <TrendChart source={source} /> : null}
                            {source.address && (
                              <div className="local-observation">
                                <MapPin size={14} />
                                <span>{source.address}</span>
                                {source.rating != null && <b>Rating {source.rating}</b>}
                                {source.reviews != null && <span>({source.reviews} reviews)</span>}
                                {source.open_state && <small>{source.open_state}</small>}
                              </div>
                            )}
                            {(source.engines.some((e) => e === 'google_shopping' || e === 'amazon_product' || e === 'amazon_search') ||
                              source.price != null ||
                              source.availability != null ||
                              (source.rating != null && !source.address)) && (
                              <div className="product-observation">
                                <PackageSearch size={14} />
                                <b>
                                  {source.provider_label ||
                                    (source.engines.some((e) => e === 'amazon_product' || e === 'amazon_search')
                                      ? 'Amazon observation'
                                      : 'Google Shopping observation')}
                                </b>
                                {source.price != null && <b>{source.price}</b>}
                                {source.availability && source.availability !== 'unknown' && <span>{source.availability}</span>}
                                {source.seller && <span>Seller: {source.seller}</span>}
                                {source.rating != null && (
                                  <span>
                                    Rating {source.rating}
                                    {source.reviews ? ` · ${source.reviews} reviews` : ''}
                                  </span>
                                )}
                                <small>No verified historical price available.</small>
                              </div>
                            )}
                            {source.company && (
                              <div className="job-observation">
                                <b>{source.company}</b>
                                {source.location && <span>{source.location}</span>}
                                {source.job_extensions?.length ? <small>{source.job_extensions.join(' · ')}</small> : null}
                              </div>
                            )}
                            <div className="research-source-foot">
                              <span>
                                {data.mode === 'keywords' ? 'Match' : 'Relevance'}: {source.relevance.toFixed(0)} <small>heuristic</small>
                              </span>
                              <span>{source.why_ranked.join(' · ')}</span>
                              <a href={source.url} target="_blank" rel="noreferrer">
                                Open source <ArrowRight size={13} />
                              </a>
                            </div>
                          </article>
                        ))}
                      </div>
                    ) : (
                      <div className="research-no-results">
                        <Search size={20} />
                        <b>
                          {data.engines.every((engine) => engine.error)
                            ? 'Search sources could not be reached.'
                            : data.mode === 'keywords' ? 'No pages matched your keywords.' : 'No source pages were returned.'}
                        </b>
                        <span>{data.engines.find((engine) => engine.error)?.error || 'Try a more specific query.'}</span>
                      </div>
                    )}
                  </section>

                  <aside className="research-context">
                    <section className="context-block">
                      <div className="context-title">
                        <Layers3 size={16} />
                        <h2>Your lens</h2>
                      </div>
                      <p>
                        Results are ranked for <b>{data.context.profile_label}</b> using this{' '}
                        {profile.profile_type === 'business' ? 'business' : 'personal'} profile.
                      </p>
                      <div className="context-chips">
                        {data.context.interests.length ? (
                          data.context.interests.map((interest) => <span key={interest}>{interest}</span>)
                        ) : (
                          <span>No interests added yet</span>
                        )}
                      </div>
                    </section>

                    <section className="context-block">
                      <div className="context-title">
                        <Target size={16} />
                        <h2>Connected contexts</h2>
                      </div>
                      {data.related_watches.length ? (
                        data.related_watches.map((watch) => (
                          <div className="context-link" key={watch.id}>
                            <Radio size={14} style={{ marginTop: 2, color: '#dc2626', flexShrink: 0 }} />
                            <span>
                              <b>{watch.label}</b>
                              <small>{watch.topic || watch.anchor}</small>
                              <i>Shared terms: {watch.shared_terms.join(', ')}</i>
                            </span>
                          </div>
                        ))
                      ) : (
                        <p>No saved watch shares terms with this query yet.</p>
                      )}
                    </section>

                    <section className="context-block">
                      <div className="context-title">
                        <Activity size={16} />
                        <h2>Previously observed</h2>
                      </div>
                      {data.related_signals.length ? (
                        data.related_signals.slice(0, 4).map((signal) => (
                          <button
                            type="button"
                            className="context-signal"
                            key={signal.id}
                            onClick={() => onOpenSignal(signalStory(signal))}
                          >
                            <span className="context-signal-top">
                              <MapPin size={12} />
                              {signal.watch_label} · {timeAgo(signal.created_at)}
                            </span>
                            <b>{signal.title}</b>
                            <small>
                              {signal.match_terms.join(', ')} ·{' '}
                              {signal.provenance === 'seeded' ? 'Sample record' : 'Past BotherHub scan'}
                            </small>
                          </button>
                        ))
                      ) : (
                        <p>No matching signals from earlier scans.</p>
                      )}
                    </section>

                    <p className="research-limit">
                      Live results are evidence from this request. Saved interests shape ranking, not source facts.
                    </p>
                  </aside>
                </div>
              </>
            )}
          </div>
        )}

        <footer className="research-canvas-foot">
          BotherHub Deep Research synthesizes live public web data and structured sources. Verify critical metrics and filings.
        </footer>
      </main>
    </div>
  );
}

function TrendChart({ source }: { source: ResearchSource }) {
  const series = source.trend_series || [];
  const points = series
    .map(
      (point, index) =>
        `${36 + (index / Math.max(series.length - 1, 1)) * 520},${132 - Math.max(0, Math.min(100, point.value)) * 1.12}`,
    )
    .join(' ');
  return (
    <div className="trend-observation">
      <div className="trend-observation-head">
        <b>{source.metric_label || 'Google Trends relative index (0–100)'}</b>
        <span>
          {source.metric_value ?? '—'}
          {source.metric_change != null && (
            <em>
              {' '}
              ({source.metric_change > 0 ? '+' : ''}
              {source.metric_change} vs prior)
            </em>
          )}
        </span>
      </div>
      <svg
        viewBox="0 0 580 156"
        role="img"
        aria-label={`Google Trends relative interest over ${series.length} periods, current index ${source.metric_value ?? 'unknown'}`}
      >
        <line x1="36" y1="20" x2="36" y2="132" />
        <line x1="36" y1="132" x2="560" y2="132" />
        <line x1="36" y1="76" x2="560" y2="76" strokeDasharray="3 3" />
        <text x="7" y="24">100</text>
        <text x="15" y="80">50</text>
        <text x="23" y="136">0</text>
        {series.length > 1 && <polyline points={points} />}
        {series.length === 1 && (
          <circle cx="36" cy={132 - Math.max(0, Math.min(100, series[0].value)) * 1.12} r="4" fill="#dc2626" />
        )}
        <text x="36" y="151">{series[0]?.date || 'First interval'}</text>
        <text x="560" y="151" textAnchor="end">{series[series.length - 1]?.date || 'Latest interval'}</text>
      </svg>
    </div>
  );
}

/* ==========================================================================
   LOGIN SCREEN — Autonomous Ripple Motion + Glass Card (Zip)
   ========================================================================== */
function Login({
  email,
  setEmail,
  password,
  setPassword,
  signingUp,
  setSigningUp,
  country,
  setCountry,
  kind,
  setKind,
  interests,
  setInterests,
  detectedRegion,
  busy,
  error,
  onContinue,
  onGuest,
  onOpenDiagnostics,
}: {
  email: string;
  setEmail: (s: string) => void;
  password: string;
  setPassword: (s: string) => void;
  signingUp: boolean;
  setSigningUp: (b: boolean) => void;
  country: string;
  setCountry: (s: string) => void;
  kind: 'business' | 'individual';
  setKind: (k: 'business' | 'individual') => void;
  interests: string[];
  setInterests: (items: string[]) => void;
  detectedRegion: RegionInfo | null;
  busy: boolean;
  error: string;
  onContinue: (e: FormEvent) => void;
  onGuest: () => void;
  onOpenDiagnostics: () => void;
}) {
  return (
    <div className="auth-page">
      <ShaderBackground />
      <header className="auth-header">
        <div className="auth-wordmark">
          <BotherHubMark size={42} />
          <span>
            Bother<b>Hub</b>
          </span>
        </div>
      </header>

      <main className="auth-main">
        <section className="auth-panel" aria-labelledby="auth-title">
          <div className="auth-badge-wrap">
            <BotherHubMark size={48} className="auth-lighthouse" />
          </div>
          <h1 id="auth-title">{signingUp ? 'Create your account' : 'Welcome back'}</h1>
          <p className="auth-intro">
            {signingUp
              ? 'Sign up with your email and password to save your feeds, watches, and creator reports.'
              : 'Sign in with your email and password to pick up your feed, watches, and alerts.'}
          </p>

          <form onSubmit={onContinue}>
            <label htmlFor="auth-email">Email address</label>
            <div className="auth-input" style={{ marginBottom: 12 }}>
              <Mail size={17} aria-hidden="true" />
              <input
                id="auth-email"
                name="email"
                type="email"
                autoComplete="email"
                placeholder="you@company.com"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                aria-invalid={error ? true : undefined}
                aria-describedby={error ? 'auth-error' : undefined}
                required
              />
            </div>

            <label htmlFor="auth-password">Password</label>
            <div className="auth-input">
              <Lock size={17} aria-hidden="true" />
              <input
                id="auth-password"
                name="password"
                type="password"
                autoComplete={signingUp ? 'new-password' : 'current-password'}
                placeholder={signingUp ? 'Minimum 6 characters' : 'Enter your password'}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                aria-invalid={error ? true : undefined}
                aria-describedby={error ? 'auth-error' : undefined}
                required
              />
            </div>

            {error && (
              <p className="field-error" id="auth-error" role="alert">
                {error}
              </p>
            )}
            <button className="auth-submit" type="submit" disabled={busy}>
              <span>{busy ? 'Please wait…' : signingUp ? 'Sign up with email' : 'Sign in with email'}</span>
              <ArrowRight size={16} aria-hidden="true" />
            </button>
          </form>

          <div className="auth-separator">
            <span>or explore instantly</span>
          </div>

          <div style={{ marginBottom: 12 }}>
            <label className="region-picker-label" style={{ display: 'block', marginBottom: 6 }}>
              Account type (personalized workspace)
            </label>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              <button
                type="button"
                onClick={() => setKind('business')}
                style={{
                  padding: '8px 10px',
                  borderRadius: 10,
                  border: kind === 'business' ? '1.5px solid #dc2626' : '1px solid rgba(15,23,42,0.14)',
                  background: kind === 'business' ? 'rgba(220,38,38,0.08)' : '#fff',
                  color: kind === 'business' ? '#991b1b' : '#334155',
                  fontWeight: 600,
                  fontSize: 13,
                  cursor: 'pointer',
                }}
              >
                🏢 Business
              </button>
              <button
                type="button"
                onClick={() => setKind('individual')}
                style={{
                  padding: '8px 10px',
                  borderRadius: 10,
                  border: kind === 'individual' ? '1.5px solid #dc2626' : '1px solid rgba(15,23,42,0.14)',
                  background: kind === 'individual' ? 'rgba(220,38,38,0.08)' : '#fff',
                  color: kind === 'individual' ? '#991b1b' : '#334155',
                  fontWeight: 600,
                  fontSize: 13,
                  cursor: 'pointer',
                }}
              >
                👤 Individual
              </button>
            </div>
          </div>

          <div style={{ marginBottom: 12 }}>
            <label className="region-picker-label" style={{ display: 'block', marginBottom: 6 }}>
              Personalize your feed
            </label>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {['AI & Tech', 'Competitor launches', 'Pricing changes', 'Creator economy', 'Finance & Markets', 'E-commerce & Stock'].map((topic) => {
                const active = interests.includes(topic);
                return (
                  <button
                    key={topic}
                    type="button"
                    onClick={() =>
                      setInterests(
                        active ? interests.filter((t) => t !== topic) : [...interests, topic]
                      )
                    }
                    style={{
                      padding: '4px 10px',
                      borderRadius: 999,
                      border: active ? '1px solid #dc2626' : '1px solid rgba(15,23,42,0.14)',
                      background: active ? '#dc2626' : '#f8fafc',
                      color: active ? '#fff' : '#475569',
                      fontSize: 12,
                      fontWeight: 500,
                      cursor: 'pointer',
                    }}
                  >
                    {topic}
                  </button>
                );
              })}
            </div>
          </div>

          <label className="region-picker-label" htmlFor="guest-region">
            Guest region
          </label>
          <select
            id="guest-region"
            className="guest-region"
            value={country}
            onChange={(event) => setCountry(event.target.value)}
          >
            <option value="in">India</option>
            <option value="us">United States</option>
            <option value="gb">United Kingdom</option>
            <option value="ca">Canada</option>
            <option value="au">Australia</option>
            <option value="sg">Singapore</option>
            <option value="ae">United Arab Emirates</option>
            <option value="unknown">Auto / Global (Unknown)</option>
          </select>

          <button className="auth-demo" type="button" onClick={onGuest} disabled={busy}>
            <span>{busy ? 'Loading regional feed…' : 'Explore without login'}</span>
            <ArrowUpRight size={16} aria-hidden="true" />
          </button>

          {detectedRegion && (
            <p className="region-diagnostic" aria-label="Network region diagnostic">
              Region: <b>{detectedRegion.country_name || detectedRegion.country_code}</b> · Source:{' '}
              {detectedRegion.source === 'ip_geolocation' ? 'IP geolocation' : detectedRegion.source} · Mode: Anonymous{' '}
              <button type="button" className="diag-inline-btn" onClick={onOpenDiagnostics}>
                Diagnostics
              </button>
            </p>
          )}

          <p className="auth-demo-note">
            Regional guest feeds persist for 14 days in this browser. Email accounts are saved locally.
          </p>

          <p className="auth-switch" aria-live="polite">
            {signingUp ? 'Already exploring BotherHub?' : 'New to BotherHub?'}{' '}
            <button type="button" onClick={() => setSigningUp(!signingUp)}>
              {signingUp ? 'Sign in' : 'Create an account'}
            </button>
          </p>
        </section>
      </main>

      <footer className="auth-footer">
        <span>Public Web Intelligence</span>
        <span>•</span>
        <span>Evidence Linked</span>
        <span>•</span>
        <span>Systems Operational</span>
      </footer>
    </div>
  );
}

/* ==========================================================================
   ONBOARDING — Serene Crimson Topics & Watch Setup (Zip)
   ========================================================================== */
function Setup({
  step,
  setStep,
  kind,
  setKind,
  setObjective,
  interests,
  setInterests,
  company,
  setCompany,
  topic,
  setTopic,
  busy,
  error,
  editingInterestsOnly,
  hasProfile,
  onCancelEdit,
  onSaveInterestsOnly,
  onSubmit,
}: {
  step: number;
  setStep: (n: number) => void;
  kind: 'business' | 'individual';
  setKind: (s: 'business' | 'individual') => void;
  setObjective: (s: string) => void;
  interests: string[];
  setInterests: (s: string[]) => void;
  company: string;
  setCompany: (s: string) => void;
  topic: string;
  setTopic: (s: string) => void;
  busy: boolean;
  error: string;
  editingInterestsOnly: boolean;
  hasProfile: boolean;
  onCancelEdit: () => void;
  onSaveInterestsOnly: () => void;
  onSubmit: (e: FormEvent) => void;
}) {
  const [topicFilter, setTopicFilter] = useState('');
  const toggle = (item: string) =>
    setInterests(interests.includes(item) ? interests.filter((x) => x !== item) : [...interests, item]);

  const filteredCatalog = interestCatalog.filter((item) =>
    `${item.id} ${item.sub}`.toLowerCase().includes(topicFilter.toLowerCase()),
  );

  const selectedSummary =
    interests.length === 0
      ? 'Pick at least one topic to proceed'
      : interests.length === 1
        ? `${interests[0]} active`
        : `${interests.slice(0, 2).join(' & ')}${interests.length > 2 ? ` +${interests.length - 2} more` : ''}`;
  return (
    <div className="setup-page">
      <div className="setup-glow" />

      <header className="setup-header">
        <div className="setup-header-inner">
          <div className="setup-brand">
            <BotherHubMark size={38} />
            <span>BotherHub</span>
          </div>

          <nav className="setup-steps-nav" aria-label="Setup steps">
            <button type="button" className={step === 1 ? 'on' : ''} onClick={() => setStep(1)}>
              <span className="step-dot" />
              1. Interests
            </button>
            <span className="step-sep">/</span>
            <button
              type="button"
              className={step === 2 ? 'on' : ''}
              onClick={() => !editingInterestsOnly && setStep(2)}
            >
              <span className="step-dot" />
              2. First watch
            </button>
          </nav>

          {hasProfile ? (
            <button type="button" className="setup-reset-btn" onClick={onCancelEdit}>
              Back to dashboard
            </button>
          ) : (
            <button
              type="button"
              className="setup-reset-btn"
              onClick={() => {
                setStep(1);
                setInterests(['Competitor launches', 'Pricing changes']);
              }}
            >
              Reset
            </button>
          )}
        </div>
      </header>

      <main className="setup-container">
        <div className="setup-hero">
          <div className="phase-badge">
            <span className="phase-pulse" />
            <span>{step === 1 ? 'Phase 01 / Alignment' : 'Phase 02 / Anchor Watch'}</span>
          </div>
          <h1>
            {step === 1 ? (
              <>
                What matters <em>to you?</em>
              </>
            ) : (
              <>
                What should we <em>keep an eye on?</em>
              </>
            )}
          </h1>
          <p>
            {step === 1
              ? 'Choose your intelligence lens and topics so BotherHub surfaces relevant web changes into your workspace.'
              : 'Add a focused company, product or market topic to anchor your live monitoring.'}
          </p>
        </div>

        <div className="setup-surface-card">
          {step === 1 ? (
            <>
              <div className="setup-card-head">
                <div>
                  <span className="setup-card-overline">Curated Discovery Feed</span>
                  <h2>Explore Core Intelligence Spheres</h2>
                </div>
                <div className="topic-filter-wrap">
                  <Search size={16} />
                  <input
                    type="text"
                    value={topicFilter}
                    onChange={(e) => setTopicFilter(e.target.value)}
                    placeholder="Filter domains..."
                  />
                </div>
              </div>

              <div className="setup-card-body">
                <div className="lens-grid">
                  <button
                    type="button"
                    className={`lens-card ${kind === 'business' ? 'chosen' : ''}`}
                    onClick={() => {
                      setKind('business');
                      setObjective('business');
                    }}
                  >
                    <span className="lens-icon">
                      <TrendingUp size={20} />
                    </span>
                    <div>
                      <b>My business</b>
                      <small>Competitors, launches & market moves</small>
                    </div>
                    <span className="lens-check">{kind === 'business' ? <Check size={13} /> : null}</span>
                  </button>

                  <button
                    type="button"
                    className={`lens-card ${kind === 'individual' ? 'chosen' : ''}`}
                    onClick={() => {
                      setKind('individual');
                      setObjective('news');
                    }}
                  >
                    <span className="lens-icon">
                      <Sparkles size={20} />
                    </span>
                    <div>
                      <b>My interests</b>
                      <small>Topics, prices & the wider web</small>
                    </div>
                    <span className="lens-check">{kind === 'individual' ? <Check size={13} /> : null}</span>
                  </button>
                </div>

                <div className="topics-grid">
                  {filteredCatalog.map((item) => {
                    const Icon = item.icon;
                    const isSelected = interests.includes(item.id);
                
  return (
                      <button
                        key={item.id}
                        type="button"
                        className={`topic-chip-card ${isSelected ? 'selected' : ''}`}
                        aria-pressed={isSelected}
                        onClick={() => toggle(item.id)}
                      >
                        <div className="topic-chip-left">
                          <span className="topic-chip-icon">
                            <Icon size={18} />
                          </span>
                          <div style={{ minWidth: 0 }}>
                            <div className="topic-chip-title-row">
                              <b>{item.id}</b>
                              {isSelected && item.tag && <span className="topic-active-tag">{item.tag}</span>}
                            </div>
                            <p className="topic-chip-sub">{item.sub}</p>
                          </div>
                        </div>
                        <span className="topic-status-pill">
                          {isSelected ? <Check size={14} /> : <Plus size={14} />}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="setup-card-foot">
                <div className="synthesis-note">
                  <span className="synthesis-orb">
                    <Radio size={20} />
                  </span>
                  <div>
                    <span>Dynamic Feed Synthesis</span>
                    <p>Selecting 2 or more spheres tunes your Bother Score ranking across live web scans.</p>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <form id="watch-setup-form" onSubmit={onSubmit}>
              <div className="setup-card-head">
                <div>
                  <span className="setup-card-overline">Anchor Configuration</span>
                  <h2>{kind === 'business' ? 'Track a company or competitor' : 'Track a topic or product'}</h2>
                </div>
              </div>

              <div className="setup-card-body">
                <div className="watch-form-grid">
                  <div className="watch-field">
                    <label htmlFor="watch-anchor">
                      {kind === 'business' ? 'Company or competitor name' : 'Place, topic or entity'}
                    </label>
                    <input
                      id="watch-anchor"
                      value={company}
                      onChange={(e) => setCompany(e.target.value)}
                      placeholder={kind === 'business' ? 'e.g. Apple iPhone 17, OpenAI, Stripe' : 'e.g. Jaipur, electric vehicles'}
                      required
                      minLength={2}
                    />
                  </div>

                  <div className="watch-field">
                    <label htmlFor="watch-topic">
                      {kind === 'business' ? 'What should we look for?' : 'What interests you about it?'}
                    </label>
                    <input
                      id="watch-topic"
                      value={topic}
                      onChange={(e) => setTopic(e.target.value)}
                      placeholder={kind === 'business' ? 'e.g. new product launches, pricing' : 'e.g. hiring, policy changes, launches'}
                      required
                    />
                  </div>

                  <div className="source-explainer-pill">
                    <Globe2 size={18} />
                    <div>
                      <b>Public web sources</b>
                      <small>Google Search + Google News · Localized · On-demand scan</small>
                    </div>
                    <span className="check-badge">
                      <Check size={13} />
                    </span>
                  </div>

                  {error && (
                    <div className="field-error" role="alert">
                      {error}
                    </div>
                  )}
                </div>
              </div>
            </form>
          )}
        </div>

        <p className="setup-quote">“Information becomes signal only when filtered by intent.”</p>
      </main>

      {/* Persistent Floating Dock Bar */}
      <aside className="setup-dock-wrap">
        <div className="setup-dock">
          <div className="dock-status">
            <span className="dock-count-badge">{step === 1 ? interests.length : '2'}</span>
            <div className="dock-summary">
              <b>{step === 1 ? `${interests.length} selected` : 'Step 2 of 2'}</b>
              <span>{step === 1 ? selectedSummary : company.trim() || 'Enter an anchor name to create your watch'}</span>
            </div>
          </div>

          <div className="dock-actions">
            {step === 1 ? (
              <>
                <button
                  type="button"
                  className="dock-ghost-btn"
                  onClick={() => setInterests([])}
                  disabled={interests.length === 0}
                >
                  Clear all
                </button>
                {editingInterestsOnly ? (
                  <button
                    key="dock-save-topics"
                    type="button"
                    className="dock-primary-btn"
                    disabled={busy || interests.length === 0}
                    onClick={onSaveInterestsOnly}
                  >
                    <span>{busy ? 'Saving…' : 'Save topics'}</span>
                    <ArrowRight size={16} />
                  </button>
                ) : (
                  <button
                    key="dock-continue-watch"
                    type="button"
                    className="dock-primary-btn"
                    disabled={interests.length === 0}
                    onClick={() => setStep(2)}
                  >
                    <span>Continue to Watch</span>
                    <ArrowRight size={16} />
                  </button>
                )}
              </>
            ) : (
              <>
                <button key="dock-back" type="button" className="dock-ghost-btn" onClick={() => setStep(1)}>
                  Back
                </button>
                <button
                  key="dock-submit-watch"
                  type="submit"
                  form="watch-setup-form"
                  className="dock-primary-btn"
                  disabled={busy}
                >
                  {busy ? <LoaderCircle size={15} className="spinning" /> : null}
                  <span>{busy ? 'Saving…' : 'Create my feed'}</span>
                  <ArrowRight size={16} />
                </button>
              </>
            )}
          </div>
        </div>
      </aside>
    </div>
  );
}

/* ==========================================================================
   STORY DETAIL & CALL LOG DRAWERS
   ========================================================================== */
function StoryPanel({
  story,
  profileId,
  onClose,
  notify,
}: {
  story: Story;
  profileId: string;
  onClose: () => void;
  notify: (s: string) => void;
}) {
  const [rewind, setRewind] = useState<{
    available: boolean;
    message?: string;
    snapshots: { title: string; observed_at: string; snippet?: string; price_minor?: number | null; currency?: string | null; availability?: string | null }[];
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const evidence = story.evidence?.[0];
  const snapshots = rewind?.snapshots || [];
  const previous = snapshots.length > 1 ? snapshots[snapshots.length - 2] : null;
  const current = snapshots[snapshots.length - 1];
  const comparablePrices = previous?.price_minor != null && current?.price_minor != null && previous.currency === current.currency;
  const priceChange = comparablePrices ? current.price_minor! - previous.price_minor! : null;

  const loadRewind = async () => {
    setLoading(true);
    try {
      setRewind(await request(`/stories/${story.id}/rewind`));
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load history.');
    } finally {
      setLoading(false);
    }
  };

  const feedback = async (action: string) => {
    try {
      await request(`/stories/${story.id}/feedback`, {
        method: 'POST',
        body: JSON.stringify({ profile_id: profileId, action }),
      });
      notify('Thanks — your feedback was saved.');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Feedback could not be saved.');
    }
  };
  return (
    <>
      <button className="drawer-scrim" aria-label="Close story" onClick={onClose} />
      <aside className="story-drawer" role="dialog" aria-modal="true" aria-labelledby="story-panel-title">
        <header>
          <span className="drawer-label">
            <Activity size={15} /> SIGNAL DETAIL
          </span>
          <button className="icon-button" onClick={onClose} aria-label="Close">
            <X size={19} />
          </button>
        </header>

        <div className="drawer-body">
          <span className={`signal-tag ${story.tier}`}>
            {story.tier === 'high' ? 'High signal' : story.tier === 'worth_noting' ? 'Worth noting' : story.tier === 'quiet' ? 'Quiet' : 'On radar'}
          </span>
          <h2 id="story-panel-title">{story.title}</h2>
          <p className="drawer-time">
            Observed {timeAgo(story.created_at)} · {story.provenance === 'seeded' ? 'Sample data' : 'Live scan'}
          </p>

          <section className="detail-section">
            <h3>What changed</h3>
            <p>{story.what_changed}</p>
            <small>Observed fact · {story.provenance}</small>
          </section>

          <section className="detail-section">
            <h3>Why it may matter</h3>
            <p>{story.why_may_matter}</p>
            <small>Interpretation · heuristic, not a verified outcome</small>
          </section>

          {story.ranking?.priority !== undefined ? (
            <section className="score-explainer">
              <div className="score-explainer-head">
                <span>
                  <b>{Math.round(story.ranking?.priority ?? story.priority)}</b>
                  <small>Bother Score</small>
                </span>
                <div>
                  <strong>Why this ranked</strong>
                  <small>Transparent relevance heuristic · {story.ranking?.version || 'version unavailable'}</small>
                </div>
              </div>
              <div className="score-reasons">
                {(story.ranking?.why_ranked || []).map((reason) => (
                  <span key={reason}>
                    <Check size={12} />
                    {reason}
                  </span>
                ))}
              </div>
              <div className="score-breakdown">
                {Object.entries(story.ranking?.context_match || {}).map(([key, value]) => (
                  <div key={key}>
                    <span>{key.replaceAll('_', ' ')}</span>
                    <b>{Math.round((value || 0) * 100)}%</b>
                  </div>
                ))}
              </div>
              <small className="score-foot">
                Evidence coverage {Math.round((story.ranking?.coverage || 0) * 100)}% · Evidence support{' '}
                {Math.round(story.ranking?.evidence_score || 0)}/100 heuristic.
              </small>
            </section>
          ) : (
            <p className="score-unavailable">Ranking breakdown was not included with this linked historical signal.</p>
          )}

          {story.ripple && (
            <section className="ripple-card">
              <div className="ripple-heading">
                <Sparkles size={16} /> Possible ripple <span>HYPOTHESIS</span>
              </div>
              <div className="ripple-chain">
                <span>
                  <b>Observed event</b>
                  <small>{story.title}</small>
                </span>
                <span>
                  <b>Possible direct effect</b>
                  <small>{story.ripple.hypothesis}</small>
                </span>
                <span>
                  <b>Next signal to check</b>
                  <small>{story.ripple.predicted_signal}</small>
                </span>
              </div>
              <dl>
                <dt>Watch for</dt>
                <dd>{story.ripple.predicted_signal}</dd>
                <dt>What would weaken this</dt>
                <dd>{story.ripple.falsifier}</dd>
              </dl>
            </section>
          )}

          {evidence && (
            <section className="evidence-card">
              <div className="evidence-top">
                <span className="evidence-stamp">
                  <ExternalLink size={14} /> SOURCE EVIDENCE
                </span>
                <span>{evidence.domain}</span>
              </div>
              <p>{evidence.snippet || 'The source was captured in the latest scan.'}</p>
              <a href={evidence.url} target="_blank" rel="noreferrer">
                Open original source <ArrowRight size={14} />
              </a>
              <small>
                Observed {new Date(evidence.observed_at).toLocaleString()} ·{' '}
                {evidence.provenance === 'seeded' ? 'Demo dataset' : 'Provider result'}
              </small>
            </section>
          )}

          <section className="detail-section rewind-section">
            <div className="rewind-head">
              <h3>
                <Clock3 size={15} /> Rewind
              </h3>
              <button onClick={() => void loadRewind()} disabled={loading}>
                {loading ? 'Loading…' : 'View history'}
              </button>
            </div>
            {rewind && (
              <>
                {comparablePrices && (
                  <div className="purchase-reality">
                    <span className="purchase-title">Compare with last observation</span>
                    <div>
                      <span>
                        Earlier<strong>{money(previous!.price_minor!, previous!.currency!)}</strong>
                      </span>
                      <ArrowRight size={14} />
                      <span>
                        Now<strong>{money(current!.price_minor!, current!.currency!)}</strong>
                      </span>
                    </div>
                    <p style={{ margin: '8px 0 0', fontSize: 11.5, color: '#475569' }}>
                      {priceChange === 0
                        ? 'Price matches the previous captured observation.'
                        : priceChange! < 0
                          ? `Observed ${money(Math.abs(priceChange!), current!.currency!)} lower than the previous captured price.`
                          : `Observed ${money(priceChange!, current!.currency!)} higher than the previous captured price.`}{' '}
                      Two observations only.
                    </p>
                  </div>
                )}
                {rewind.snapshots.map((s) => (
                  <div className="snapshot" key={s.observed_at}>
                    <span>{new Date(s.observed_at).toLocaleString()}</span>
                    <b>{s.title}</b>
                    {s.price_minor != null && (
                      <small>
                        {money(s.price_minor, s.currency || 'INR')} · {s.availability || 'availability unknown'}
                      </small>
                    )}
                  </div>
                ))}
                {!rewind.available && <p className="muted">{rewind.message}</p>}
              </>
            )}
          </section>

          <div className="feedback-actions">
            <span>Was this relevant?</span>
            <button onClick={() => void feedback('relevant')}>Yes</button>
            <button onClick={() => void feedback('irrelevant')}>Not really</button>
          </div>
        </div>
      </aside>
    </>
  );
}

function CallLogPanel({ calls, onClose }: { calls: LoggedCall[]; onClose: () => void }) {
  return (
    <>
      <button className="drawer-scrim" aria-label="Close request log" onClick={onClose} />
      <aside className="story-drawer call-drawer" role="dialog" aria-modal="true" aria-labelledby="call-log-title">
        <header>
          <span className="drawer-label">
            <Activity size={15} /> LIVE API PROOF
          </span>
          <button className="icon-button" onClick={onClose} aria-label="Close">
            <X size={19} />
          </button>
        </header>
        <div className="drawer-body">
          <h2 id="call-log-title">Scan request log</h2>
          <p className="drawer-time">
            Each row is a request made during your last scan. Credit values are estimates from provider docs.
          </p>
          {calls.length ? (
            calls.map((call, i) => (
              <section className="call-entry" key={`${call.endpoint}-${i}`}>
                <div className="call-entry-top">
                  <span className={call.status_code === 200 ? 'call-status ok' : 'call-status err'}>
                    {call.status_code || 'ERR'}
                  </span>
                  <b>{call.adapter.replaceAll('_', ' ')}</b>
                  <span>{call.result_count} results</span>
                </div>
                <div className="call-endpoint">
                  <code>{call.endpoint}</code>
                  <span>
                    {call.credits ?? '—'} credits · {call.credits_source === 'documented_estimate' ? 'estimate' : 'actual'}
                  </span>
                </div>
                <div className="call-query">
                  <span>REQUEST</span>
                  <code>
                    {Object.entries(call.params_redacted || {})
                      .map(([key, value]) => `${key}=${value}`)
                      .join(' · ') || 'No parameters recorded'}
                  </code>
                </div>
                {call.error && <p className="call-error">{call.error}</p>}
              </section>
            ))
          ) : (
            <p className="muted">No source requests were recorded for this scan.</p>
          )}
          <p className="call-log-foot">
            <Check size={14} /> Scrapingdog source calls are visible and traceable.
          </p>
        </div>
      </aside>
    </>
  );
}

function RegionDiagnosticsDrawer({
  region,
  profile,
  refreshing,
  onRefresh,
  onClose,
}: {
  region: RegionInfo | null;
  profile: Profile | null;
  refreshing: boolean;
  onRefresh: () => void;
  onClose: () => void;
}) {
  const isGuest = !profile || profile.id.startsWith('guest_');
  const sourceLabel =
    region?.source === 'ip_geolocation'
      ? 'IP geolocation'
      : region?.source === 'edge_header'
        ? 'Edge header'
        : region?.source || 'Unavailable';
  return (
    <>
      <button className="drawer-scrim" aria-label="Close region diagnostics" onClick={onClose} />
      <aside className="story-drawer call-drawer" role="dialog" aria-modal="true" aria-labelledby="region-diag-title">
        <header>
          <span className="drawer-label">
            <Globe2 size={15} /> REGION DIAGNOSTICS
          </span>
          <button className="icon-button" onClick={onClose} aria-label="Close">
            <X size={19} />
          </button>
        </header>
        <div className="drawer-body">
          <h2 id="region-diag-title">Network & personalization context</h2>
          <p className="drawer-time">
            Server-side network detection without storing or exposing IP addresses. Change VPN exit to observe live updates.
          </p>
          <section className="call-entry">
            <div className="diag-grid">
              <div className="diag-row">
                <span>Detected Country</span>
                <b>{region ? `${region.country_name} (${region.country_code})` : 'Detecting…'}</b>
              </div>
              <div className="diag-row">
                <span>Detected Region</span>
                <b>{region?.region || 'Country-level only'}</b>
              </div>
              <div className="diag-row">
                <span>Language</span>
                <b>{region?.language || profile?.language || 'en'}</b>
              </div>
              <div className="diag-row">
                <span>Authentication</span>
                <b>{isGuest ? 'Anonymous / Guest' : 'Authenticated (local session)'}</b>
              </div>
              <div className="diag-row">
                <span>Location Source</span>
                <b>{sourceLabel}</b>
              </div>
              {region?.detected_at && (
                <div className="diag-row">
                  <span>Last Checked</span>
                  <b>{new Date(region.detected_at).toLocaleTimeString()}</b>
                </div>
              )}
            </div>
          </section>
          <div style={{ marginTop: 14, display: 'flex', gap: 10, alignItems: 'center' }}>
            <button type="button" className="run-research-btn" onClick={onRefresh} disabled={refreshing}>
              <LoaderCircle size={14} className={refreshing ? 'spinning' : ''} />
              <span>{refreshing ? 'Checking network…' : 'Re-check network region'}</span>
            </button>
          </div>
          <p className="call-log-foot" style={{ marginTop: 16 }}>
            <Check size={14} /> Raw network IP addresses are never stored or exposed to the browser.
          </p>
        </div>
      </aside>
    </>
  );
}

function money(minor: number, currency: string) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: 2 }).format(minor / 100);
}

function timeAgo(value: string) {
  const mins = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60000));
  if (!Number.isFinite(mins)) return 'recently';
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}
