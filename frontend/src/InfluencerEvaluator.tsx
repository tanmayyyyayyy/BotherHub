import { FormEvent, useState } from 'react';
import {
  AlertTriangle,
  ArrowUpRight,
  Award,
  BarChart3,
  Briefcase,
  CheckCircle2,
  Compass,
  LoaderCircle,
  Plus,
  Sparkles,
  Trash2,
  TrendingUp,
  Trophy,
  UserCheck,
  Users,
  Youtube,
} from 'lucide-react';
import { TruthEngagementPanel } from './TruthEngagementCard';

type CandidateInput = {
  id: string;
  handle: string;
  platform: 'youtube' | 'instagram';
  fee: string;
  supplied_avg_views: string;
  supplied_audience_match_pct: string;
  display_name?: string;
  tier?: string;
  why_shortlisted?: string;
  profile_url?: string | null;
  selected?: boolean;
};

type DiscoveredCreator = {
  rank_hint: number;
  handle: string;
  display_name: string;
  platform: 'youtube' | 'instagram';
  category: string;
  tier: string;
  estimated_fee: number;
  why_shortlisted: string;
  discovery_source: string;
  profile_url?: string | null;
};

type DiscoverResponse = {
  category_key: string;
  category_label: string;
  platform: 'youtube' | 'instagram';
  default_product: string;
  default_audience: string;
  total_found: number;
  creators: DiscoveredCreator[];
};

type SampleVideo = {
  title?: string;
  link?: string;
  views?: string;
  published_date?: string;
};

type EvaluatedInfluencer = {
  rank: number;
  handle: string;
  display_name: string;
  platform: string;
  profile_url?: string | null;
  followers: number | null;
  followers_source: string;
  avg_views: number | null;
  views_source: string;
  sample_videos: SampleVideo[];
  view_to_follower_ratio: number | null;
  audience_match_pct: number | null;
  audience_match_source: string;
  matched_topics: string[];
  relevant_views: number | null;
  fee: number | null;
  cpm: number | null;
  cost_per_relevant_view: number | null;
  engagement_note: string;
  verdict: string;
  reason: string;
  missing_items: string[];
  evidence_links: string[];
};

type EvaluationReport = {
  business: {
    product: string;
    price?: string | null;
    target_audience: string;
    goal: string;
    budget: number;
    platform: string;
  };
  ranked_influencers: EvaluatedInfluencer[];
  recommendation: {
    top_pick: string | null;
    top_verdict: string | null;
    strategy_headline: string;
    budget_split: string;
    test_campaign: {
      budget_pct: string;
      budget_amount_range: string;
      creators_count: string;
      tracking_setup: string;
    };
    metrics_to_track: string[];
  };
  confidence: string;
};

const CATEGORIES = [
  {
    key: 'tech',
    label: 'Tech & Gaming',
    defaultProduct: 'Gaming Earbuds',
    defaultAudience: '18-30 Indian gamers, tech enthusiasts, PC & smartphone buyers',
  },
  {
    key: 'finance',
    label: 'Finance & Investing',
    defaultProduct: 'Zero-Brokerage Investing App',
    defaultAudience: '22-38 salaried professionals, retail investors, personal finance learners in India',
  },
  {
    key: 'beauty',
    label: 'Beauty & Skincare',
    defaultProduct: 'Vitamin C + Niacinamide Serum',
    defaultAudience: '18-34 Indian women & men interested in skincare routines and clean beauty',
  },
  {
    key: 'fitness',
    label: 'Fitness & Health',
    defaultProduct: 'Whey Protein Isolate',
    defaultAudience: '18-35 gym-goers, runners, and health-conscious Indians looking for clean nutrition',
  },
  {
    key: 'food',
    label: 'Food & Cooking',
    defaultProduct: 'Cold-Pressed Olive Oil & Air Fryer',
    defaultAudience: '22-45 home cooks, foodies, and urban families across India',
  },
  {
    key: 'fashion',
    label: 'Fashion & Lifestyle',
    defaultProduct: 'Everyday Minimalist Sneakers',
    defaultAudience: '18-32 urban Gen-Z and millennial style shoppers in metro India',
  },
  {
    key: 'education',
    label: 'Education & Career',
    defaultProduct: 'AI & Full-Stack Upskilling Cohort',
    defaultAudience: '18-28 college students, freshers, and early-career software & product professionals',
  },
  {
    key: 'business',
    label: 'Business & Startups',
    defaultProduct: 'B2B SaaS CRM & WhatsApp Automation',
    defaultAudience: '24-45 startup founders, D2C operators, agency owners, and SMB decision-makers',
  },
];

function formatCompact(num: number | null | undefined): string {
  if (num === null || num === undefined) return '—';
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(2).replace(/\.00$/, '')}M`;
  if (num >= 1_000) return `${(num / 1_000).toFixed(1).replace(/\.0$/, '')}K`;
  return num.toLocaleString('en-IN');
}

function formatCurrency(num: number | null | undefined): string {
  if (num === null || num === undefined) return '—';
  return `₹${num.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
}

function verdictClass(verdict: string): string {
  if (verdict === 'High Value') return 'is-high-value';
  if (verdict === 'Low Reach, High Risk') return 'is-high-risk';
  if (verdict === 'Awareness Only') return 'is-awareness';
  if (verdict === 'Niche Test Candidate') return 'is-niche';
  return 'is-missing';
}

const makeCandidate = (
  handle = '',
  platform: 'youtube' | 'instagram' = 'youtube',
  fee = '',
  extra?: Partial<CandidateInput>
): CandidateInput => ({
  id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
  handle,
  platform,
  fee,
  supplied_avg_views: '',
  supplied_audience_match_pct: '',
  selected: true,
  ...extra,
});

export function InfluencerEvaluator({
  apiBase,
  profileId,
  onSwitchLens,
}: {
  apiBase: string;
  profileId?: string;
  onSwitchLens?: (nextType: 'business' | 'individual') => void;
}) {
  const [selectedCategory, setSelectedCategory] = useState<string>('tech');
  const [product, setProduct] = useState('Gaming Earbuds');
  const [price] = useState('₹2,999');
  const [targetAudience, setTargetAudience] = useState(
    '18-30 Indian gamers, tech enthusiasts, PC & smartphone buyers'
  );
  const [goal, setGoal] = useState<'sales' | 'leads' | 'awareness' | 'hybrid'>('sales');
  const [platform, setPlatform] = useState<'youtube' | 'instagram'>('youtube');

  const [candidates, setCandidates] = useState<CandidateInput[]>([
    makeCandidate('@VenomsTech', 'youtube', ''),
  ]);
  const [discoveredCategoryLabel, setDiscoveredCategoryLabel] = useState<string>('');
  const [hasDiscoveredTop10, setHasDiscoveredTop10] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const [discoverBusy, setDiscoverBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [report, setReport] = useState<EvaluationReport | null>(null);

  const activeCategoryMeta = CATEGORIES.find((c) => c.key === selectedCategory) ?? CATEGORIES[0];

  const handleCategoryChange = (catKey: string) => {
    setSelectedCategory(catKey);
    const meta = CATEGORIES.find((c) => c.key === catKey);
    if (meta) {
      setProduct(meta.defaultProduct);
      setTargetAudience(meta.defaultAudience);
    }
    setReport(null);
    setHasDiscoveredTop10(false);
  };

  const addCandidateRow = () => {
    if (candidates.length >= 10) return;
    setCandidates((prev) => [...prev, makeCandidate('', platform, '')]);
  };

  const removeCandidateRow = (id: string) => {
    if (candidates.length <= 1) return;
    setCandidates((prev) => prev.filter((c) => c.id !== id));
  };

  const updateCandidate = (id: string, patch: Partial<CandidateInput>) => {
    setCandidates((prev) => prev.map((c) => (c.id === id ? { ...c, ...patch } : c)));
  };

  const discoverTop10 = async (overrideCategory?: string, overridePlatform?: 'youtube' | 'instagram') => {
    if (!profileId) {
      setError('Please complete or select your profile first.');
      return;
    }
    const cat = overrideCategory ?? selectedCategory;
    const plat = overridePlatform ?? platform;
    setDiscoverBusy(true);
    setError('');
    setReport(null);
    try {
      const res = await fetch(`${apiBase}/influencers/discover`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          profile_id: profileId,
          category: cat,
          platform: plat,
          limit: 10,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Could not discover top 10 creators.');
      }
      const data: DiscoverResponse = await res.json();
      const mapped: CandidateInput[] = data.creators.map((c) =>
        makeCandidate(c.handle, c.platform, c.estimated_fee ? String(c.estimated_fee) : '', {
          display_name: c.display_name,
          tier: c.tier,
          why_shortlisted: c.why_shortlisted,
          profile_url: c.profile_url,
          selected: true,
        })
      );
      setCandidates(mapped);
      setDiscoveredCategoryLabel(data.category_label);
      setHasDiscoveredTop10(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Top 10 creator discovery failed.');
    } finally {
      setDiscoverBusy(false);
    }
  };

  const executeEvaluation = async (
    overrideCandidates?: CandidateInput[],
    overrideGoal?: 'sales' | 'leads' | 'awareness' | 'hybrid'
  ) => {
    if (!profileId) {
      setError('Please complete or select your profile first.');
      return;
    }
    const sourceList = (overrideCandidates ?? candidates).filter((c) => c.selected !== false);
    const cleanCandidates = sourceList
      .map((c) => ({
        handle: c.handle.trim(),
        platform: c.platform,
        display_name: c.display_name || undefined,
        profile_url: c.profile_url || undefined,
        fee: c.fee.trim() ? Number(c.fee) : null,
        supplied_avg_views: c.supplied_avg_views.trim() ? Number(c.supplied_avg_views) : null,
        supplied_audience_match_pct: c.supplied_audience_match_pct.trim()
          ? Number(c.supplied_audience_match_pct)
          : null,
      }))
      .filter((c) => c.handle.length > 0)
      .slice(0, 10);

    if (cleanCandidates.length === 0) {
      setError('Select or add at least one influencer handle (e.g. @VenomsTech).');
      return;
    }
    if (product.trim().length < 2 || targetAudience.trim().length < 4) {
      setError('Enter your product/service and target audience details.');
      return;
    }

    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/influencers/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          profile_id: profileId,
          product: product.trim(),
          price: price.trim() || null,
          target_audience: targetAudience.trim(),
          goal: overrideGoal ?? goal,
          budget: 0,
          platform,
          candidates: cleanCandidates,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Could not evaluate influencers.');
      }
      const data: EvaluationReport = await res.json();
      setReport(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Influencer evaluation failed.');
    } finally {
      setBusy(false);
    }
  };

  const runEvaluation = async (e?: FormEvent) => {
    e?.preventDefault();
    await executeEvaluation();
  };

  const selectedCount = candidates.filter((c) => c.selected !== false && c.handle.trim().length > 0).length;
  const currentStep = report ? 3 : hasDiscoveredTop10 ? 2 : 1;
  const bestInfluencer = report?.ranked_influencers?.[0] ?? null;

  return (
    <main className="dedicated-page-shell">
      <section className="rank-hero">
        <span className="dedicated-kicker">
          <Users size={13} /> CATEGORY → TOP 10 DISCOVERY → BEST INFLUENCER PICK
        </span>
        <h1>Influencer Marketing Evaluator</h1>
        <p>
          Pick your category to discover the Top 10 creators, then analyze all 10 on real median views, view-to-follower
          ratio, audience match, and Cost per Relevant View to find your #1 best influencer.
        </p>

        {false && onSwitchLens && (
          <div className="lens-switch-bar" role="group" aria-label="Mode switcher">
            <button type="button" className="lens-switch-btn is-active" aria-pressed="true">
              <Briefcase size={14} /> For Businesses: Find &amp; Evaluate Creators
            </button>
            <button
              type="button"
              className="lens-switch-btn"
              aria-pressed="false"
              onClick={() => onSwitchLens?.('individual')}
            >
              <UserCheck size={14} /> For Individuals: Audit My Channel &amp; Rates
            </button>
          </div>
        )}

        {/* 3-STEP WORKFLOW STEPPER */}
        <div className="inf-stepper" aria-label="Influencer workflow progress">
          <div className={`inf-step-pill ${currentStep === 1 ? 'is-current' : 'is-done'}`}>
            <span>1</span> Select Category &amp; Brief
          </div>
          <div className="inf-step-line" />
          <div className={`inf-step-pill ${currentStep === 2 ? 'is-current' : currentStep > 2 ? 'is-done' : ''}`}>
            <span>2</span> Review Top 10 Creators
          </div>
          <div className="inf-step-line" />
          <div className={`inf-step-pill ${currentStep === 3 ? 'is-current' : ''}`}>
            <span>3</span> Best Influencer Pick
          </div>
        </div>

        <div className="influencer-grid-shell">
          {/* LEFT: CATEGORY + BUSINESS INTAKE */}
          <form className="influencer-intake-card" onSubmit={(e) => void runEvaluation(e)}>
            <div className="inf-section-head">
              <h2>1. Category &amp; Campaign Brief</h2>
            </div>

            <div className="inf-field">
              <label htmlFor="inf-category">Creator Category / Niche</label>
              <select
                id="inf-category"
                value={selectedCategory}
                onChange={(e) => handleCategoryChange(e.target.value)}
              >
                {CATEGORIES.map((c) => (
                  <option key={c.key} value={c.key}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="inf-field-row">
              <div className="inf-field">
                <label htmlFor="inf-platform">Primary Platform</label>
                <select
                  id="inf-platform"
                  value={platform}
                  onChange={(e) => {
                    const nextPlat = e.target.value as 'youtube' | 'instagram';
                    setPlatform(nextPlat);
                    setHasDiscoveredTop10(false);
                    setReport(null);
                  }}
                >
                  <option value="youtube">YouTube</option>
                  <option value="instagram">Instagram</option>
                </select>
              </div>
              <div className="inf-field">
                <label htmlFor="inf-goal">Campaign Goal</label>
                <select
                  id="inf-goal"
                  value={goal}
                  onChange={(e) => setGoal(e.target.value as 'sales' | 'leads' | 'awareness' | 'hybrid')}
                >
                  <option value="sales">Direct Sales</option>
                  <option value="leads">Leads / Signups</option>
                  <option value="awareness">Brand Awareness</option>
                  <option value="hybrid">Hybrid (70% Niche + 30% Macro)</option>
                </select>
              </div>
            </div>

            <div className="inf-field">
              <label htmlFor="inf-product">Product / Service</label>
              <input
                id="inf-product"
                type="text"
                value={product}
                onChange={(e) => setProduct(e.target.value)}
                placeholder="e.g. Gaming Earbuds"
                required
              />
            </div>

            <div className="inf-field">
              <label htmlFor="inf-audience">Target Audience (Age, Location, Interests)</label>
              <textarea
                id="inf-audience"
                rows={2}
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
                placeholder="e.g. 18-30 Indian gamers, tech enthusiasts"
                required
              />
            </div>

            <button
              type="button"
              className="inf-discover-btn"
              disabled={discoverBusy}
              onClick={() => void discoverTop10()}
            >
              {discoverBusy ? <LoaderCircle size={15} className="spinning" /> : <Compass size={15} />}
              <span>
                {discoverBusy ? 'Finding Top 10 Creators…' : `Find Top 10 in ${activeCategoryMeta.label}`}
              </span>
            </button>

            <div className="inf-divider" />

            <div className="inf-section-head">
              <h2>2. Shortlist ({selectedCount}/10)</h2>
              <button
                type="button"
                className="inf-pill-action"
                onClick={() => setShowAdvanced((v) => !v)}
              >
                {showAdvanced ? 'Hide overrides' : '+ Screenshot stats'}
              </button>
            </div>

            <div className="inf-candidates-list">
              {candidates.map((cand, index) => (
                <div
                  key={cand.id}
                  className={`inf-candidate-row ${cand.selected === false ? 'is-deselected' : ''}`}
                >
                  <div className="inf-cand-top">
                    <div className="inf-mini-field">
                      <label htmlFor={`cand-handle-${cand.id}`}>
                        #{index + 1} Handle {cand.tier ? `· ${cand.tier}` : ''}
                      </label>
                      <input
                        id={`cand-handle-${cand.id}`}
                        type="text"
                        value={cand.handle}
                        onChange={(e) => updateCandidate(cand.id, { handle: e.target.value })}
                        placeholder="@VenomsTech"
                        required
                      />
                    </div>
                    {candidates.length > 1 && (
                      <button
                        type="button"
                        className="inf-remove-btn"
                        title="Remove creator"
                        aria-label={`Remove creator ${index + 1}`}
                        onClick={() => removeCandidateRow(cand.id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    )}
                  </div>

                  <div className="inf-cand-bottom">
                    <div className="inf-mini-field">
                      <label htmlFor={`cand-plat-${cand.id}`}>Platform</label>
                      <select
                        id={`cand-plat-${cand.id}`}
                        value={cand.platform}
                        onChange={(e) =>
                          updateCandidate(cand.id, { platform: e.target.value as 'youtube' | 'instagram' })
                        }
                      >
                        <option value="youtube">YouTube</option>
                        <option value="instagram">Instagram</option>
                      </select>
                    </div>
                    <div className="inf-mini-field">
                      <label htmlFor={`cand-fee-${cand.id}`}>Creator Quote (₹, optional)</label>
                      <input
                        id={`cand-fee-${cand.id}`}
                        type="number"
                        min={0}
                        value={cand.fee}
                        onChange={(e) => updateCandidate(cand.id, { fee: e.target.value })}
                        placeholder="Optional quote"
                      />
                    </div>
                  </div>

                  {showAdvanced && (
                    <div className="inf-cand-adv">
                      <div className="inf-mini-field">
                        <label htmlFor={`cand-views-${cand.id}`}>Median Views</label>
                        <input
                          id={`cand-views-${cand.id}`}
                          type="number"
                          min={0}
                          value={cand.supplied_avg_views}
                          onChange={(e) => updateCandidate(cand.id, { supplied_avg_views: e.target.value })}
                          placeholder="From screenshot"
                        />
                      </div>
                      <div className="inf-mini-field">
                        <label htmlFor={`cand-match-${cand.id}`}>Audience Match %</label>
                        <input
                          id={`cand-match-${cand.id}`}
                          type="number"
                          min={0}
                          max={100}
                          value={cand.supplied_audience_match_pct}
                          onChange={(e) =>
                            updateCandidate(cand.id, { supplied_audience_match_pct: e.target.value })
                          }
                          placeholder="From screenshot"
                        />
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>

            <div className="inf-form-actions">
              {candidates.length < 10 && (
                <button type="button" className="inf-add-btn" onClick={addCandidateRow}>
                  <Plus size={14} /> Add Creator
                </button>
              )}
              <button type="submit" className="rank-submit-btn inf-eval-btn" disabled={busy || selectedCount === 0}>
                {busy ? <LoaderCircle size={15} className="spinning" /> : <Sparkles size={15} />}
                <span>
                  {busy
                    ? `Analyzing ${selectedCount} Creators…`
                    : `Analyze ${selectedCount} & Pick Best`}
                </span>
              </button>
            </div>
          </form>

          {/* RIGHT: RESULTS PANE */}
          <div className="influencer-results-pane">
            {error && (
              <div className="error-banner" role="alert" style={{ marginBottom: 14 }}>
                <span>{error}</span>
              </div>
            )}

            {discoverBusy ? (
              <div className="inf-empty-preview">
                <LoaderCircle size={30} className="spinning" color="#dc2626" />
                <h3>Discovering Top 10 Creators in {activeCategoryMeta.label}…</h3>
                <p>Shortlisting the top 10 {platform === 'youtube' ? 'YouTube' : 'Instagram'} creators for your niche.</p>
              </div>
            ) : busy ? (
              <div className="inf-empty-preview">
                <LoaderCircle size={30} className="spinning" color="#dc2626" />
                <h3>Analyzing {selectedCount} Creators &amp; Finding the #1 Best Influencer…</h3>
                <p>Fetching live channel metrics, median video views, view-to-follower ratio, and Cost per Relevant View.</p>
              </div>
            ) : report ? (
              <div className="inf-report-body">
                {/* #1 BEST INFLUENCER HERO WINNER CARD */}
                {bestInfluencer && (
                  <div className="inf-winner-card">
                    <div className="inf-winner-head">
                      <div>
                        <span className="inf-winner-kicker">
                          <Trophy size={14} /> #1 BEST INFLUENCER PICK OUT OF {report.ranked_influencers.length} ANALYZED
                        </span>
                        <h3>
                          {bestInfluencer.display_name} <span>({bestInfluencer.handle})</span>
                        </h3>
                      </div>
                      <span className={`inf-verdict-pill ${verdictClass(bestInfluencer.verdict)}`}>
                        {bestInfluencer.verdict}
                      </span>
                    </div>
                    <p className="inf-winner-reason">{bestInfluencer.reason}</p>
                    <div className="inf-winner-metrics">
                      <div>
                        <small>Median Views</small>
                        <b>{formatCompact(bestInfluencer.avg_views)}</b>
                      </div>
                      <div>
                        <small>View / Follower</small>
                        <b>
                          {bestInfluencer.view_to_follower_ratio !== null
                            ? `${bestInfluencer.view_to_follower_ratio.toFixed(1)}%`
                            : '—'}
                        </b>
                      </div>
                      <div>
                        <small>Audience Match</small>
                        <b>
                          {bestInfluencer.audience_match_pct !== null
                            ? `${bestInfluencer.audience_match_pct}%`
                            : '—'}
                        </b>
                      </div>
                      <div>
                        <small>Cost / Relevant View</small>
                        <b>{formatCurrency(bestInfluencer.cost_per_relevant_view)}</b>
                      </div>
                    </div>
                    {bestInfluencer.platform === 'youtube' && (
                      <TruthEngagementPanel
                        apiBase={apiBase}
                        profileId={profileId}
                        handle={bestInfluencer.handle}
                        videoUrl={bestInfluencer.sample_videos?.[0]?.link}
                        label="Verify Truth Engagement (Live Video & Comments)"
                      />
                    )}
                  </div>
                )}

                {/* TOP RECOMMENDATION STRATEGY CARD */}
                <div className="inf-rec-card">
                  <div className="inf-rec-head">
                    <div>
                      <span className="inf-rec-kicker">
                        <Award size={13} /> Recommended Plan
                      </span>
                      <h3>{report.recommendation.strategy_headline}</h3>
                    </div>
                    {hasDiscoveredTop10 && (
                      <button
                        type="button"
                        className="inf-pill-action"
                        onClick={() => setReport(null)}
                      >
                        ← Back to Top 10 List
                      </button>
                    )}
                  </div>
                  <p className="inf-rec-split">{report.recommendation.budget_split}</p>
                  <div className="inf-test-plan">
                    <div>
                      <small>Suggested Test Split</small>
                      <b>{report.recommendation.test_campaign.budget_pct} of campaign spend</b>
                    </div>
                    <div>
                      <small>Creators to Shortlist</small>
                      <b>{report.recommendation.test_campaign.creators_count}</b>
                    </div>
                    <div>
                      <small>How to Track ROI</small>
                      <b>{report.recommendation.test_campaign.tracking_setup}</b>
                    </div>
                  </div>
                  <div className="inf-metrics-track">
                    <span>Track after launch:</span>
                    {report.recommendation.metrics_to_track.map((m) => (
                      <span key={m} className="inf-metric-chip">
                        {m}
                      </span>
                    ))}
                  </div>
                </div>

                {/* CONSOLIDATED COMPARISON TABLE */}
                {(() => {
                  const showFeeCols = report.ranked_influencers.some((inf) => inf.fee !== null && inf.fee > 0);
                  return (
                    <div className="inf-table-card">
                      <div className="inf-section-head">
                        <h3>
                          <BarChart3 size={16} /> Creator Comparison ({report.ranked_influencers.length})
                        </h3>
                      </div>
                      <div className="inf-table-scroll">
                        <table className="inf-compare-table">
                          <thead>
                            <tr>
                              <th>#</th>
                              <th>Creator</th>
                              <th>Median Views</th>
                              <th>View Ratio</th>
                              <th>Audience Match</th>
                              {showFeeCols && <th>Quote &amp; CPM</th>}
                              {showFeeCols && <th>Cost / Rel. View</th>}
                              <th>Verdict</th>
                            </tr>
                          </thead>
                          <tbody>
                            {report.ranked_influencers.map((inf) => (
                              <tr key={inf.handle} className={inf.rank === 1 ? 'is-top-row' : ''}>
                                <td className="inf-rank-cell">{inf.rank}</td>
                                <td>
                                  <div className="inf-creator-cell">
                                    <b>{inf.display_name}</b>
                                    <small>
                                      {inf.handle}
                                      {inf.followers !== null ? ` · ${formatCompact(inf.followers)} followers` : ''}
                                    </small>
                                  </div>
                                </td>
                                <td>
                                  <div className="inf-metric-cell">
                                    <b>{formatCompact(inf.avg_views)}</b>
                                    <small>
                                      {inf.views_source.startsWith('live_median')
                                        ? 'live median'
                                        : inf.views_source === 'supplied_screenshot'
                                          ? 'from screenshot'
                                          : inf.engagement_note?.startsWith('Avg likes:')
                                            ? inf.engagement_note
                                            : 'needs media kit'}
                                    </small>
                                  </div>
                                </td>
                                <td>
                                  {inf.view_to_follower_ratio !== null
                                    ? `${inf.view_to_follower_ratio.toFixed(1)}%`
                                    : '—'}
                                </td>
                                <td>
                                  <div className="inf-metric-cell">
                                    <b>{inf.audience_match_pct !== null ? `${inf.audience_match_pct}%` : '—'}</b>
                                    {inf.relevant_views !== null && (
                                      <small>{formatCompact(inf.relevant_views)} relevant views</small>
                                    )}
                                  </div>
                                </td>
                                {showFeeCols && (
                                  <td>
                                    <div className="inf-metric-cell">
                                      <b>{formatCurrency(inf.fee)}</b>
                                      {inf.cpm !== null && <small>{formatCurrency(inf.cpm)} CPM</small>}
                                    </div>
                                  </td>
                                )}
                                {showFeeCols && (
                                  <td className="inf-cprv-cell">{formatCurrency(inf.cost_per_relevant_view)}</td>
                                )}
                                <td>
                                  <span className={`inf-verdict-pill ${verdictClass(inf.verdict)}`}>
                                    {inf.verdict}
                                  </span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  );
                })()}

                {/* CREATOR-BY-CREATOR REASONING & EVIDENCE */}
                <div className="inf-breakdown-grid">
                  {report.ranked_influencers.map((inf) => (
                    <article key={inf.handle} className="inf-creator-card">
                      <div className="inf-creator-card-head">
                        <div>
                          <span className="inf-rank-tag">Rank #{inf.rank}</span>
                          <h4>
                            {inf.display_name}{' '}
                            {inf.profile_url && (
                              <a href={inf.profile_url} target="_blank" rel="noreferrer" className="inf-ext-link">
                                {inf.handle} <ArrowUpRight size={12} />
                              </a>
                            )}
                          </h4>
                        </div>
                        <span className={`inf-verdict-pill ${verdictClass(inf.verdict)}`}>{inf.verdict}</span>
                      </div>

                      <p className="inf-reason-text">{inf.reason}</p>

                      {inf.matched_topics.length > 0 && (
                        <div className="inf-topic-row">
                          <CheckCircle2 size={13} />
                          <span>Matched audience signals: {inf.matched_topics.join(', ')}</span>
                        </div>
                      )}

                      {inf.missing_items.length > 0 && (
                        <div className="inf-missing-box">
                          <AlertTriangle size={14} />
                          <div>
                            <b>Data needed from creator:</b> {inf.missing_items.join(' ')}
                          </div>
                        </div>
                      )}

                      {inf.sample_videos.length > 0 && (
                        <div className="inf-sample-videos">
                          <small>
                            <Youtube size={12} /> Recent posts used for median views:
                          </small>
                          <ul>
                            {inf.sample_videos.slice(0, 3).map((vid, idx) => (
                              <li key={`${inf.handle}-v-${idx}`}>
                                <a href={vid.link || '#'} target="_blank" rel="noreferrer">
                                  {vid.title || 'Recent video'}
                                </a>
                                <span>{vid.views || ''}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {inf.platform === 'youtube' && (
                        <TruthEngagementPanel
                          apiBase={apiBase}
                          profileId={profileId}
                          handle={inf.handle}
                          videoUrl={inf.sample_videos?.[0]?.link}
                          label="Check Truth Engagement"
                        />
                      )}
                    </article>
                  ))}
                </div>
              </div>
            ) : hasDiscoveredTop10 ? (
              /* STEP 2: TOP 10 DISCOVERED CREATORS PRE-ANALYSIS BOARD */
              <div className="inf-top10-board">
                <div className="inf-top10-head">
                  <div>
                    <span className="inf-rec-kicker">
                      <Compass size={13} /> STEP 2 · TOP {candidates.length} IN {discoveredCategoryLabel.toUpperCase()} (
                      {platform.toUpperCase()})
                    </span>
                    <h3>Review Shortlisted Creators &amp; Analyze Best Pick</h3>
                    <p>
                      Uncheck anyone you want to skip or adjust their fee quote, then run live performance analysis to
                      find the #1 Best Influencer.
                    </p>
                  </div>
                  <button
                    type="button"
                    className="rank-submit-btn inf-analyze-top10-btn"
                    disabled={busy || selectedCount === 0}
                    onClick={() => void executeEvaluation()}
                  >
                    <Sparkles size={15} />
                    <span>Analyze {selectedCount} &amp; Pick Best Influencer</span>
                  </button>
                </div>

                <div className="inf-top10-grid">
                  {candidates.map((cand, idx) => {
                    const checked = cand.selected !== false;
                    return (
                      <div key={cand.id} className={`inf-top10-card ${checked ? 'is-selected' : 'is-muted'}`}>
                        <div className="inf-top10-card-top">
                          <label className="inf-top10-check">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) => updateCandidate(cand.id, { selected: e.target.checked })}
                            />
                            <span className="inf-rank-tag">#{idx + 1}</span>
                            <b>{cand.display_name || cand.handle}</b>
                          </label>
                          {cand.tier && <span className="inf-tier-badge">{cand.tier}</span>}
                        </div>

                        <div className="inf-top10-handle-row">
                          {cand.profile_url ? (
                            <a href={cand.profile_url} target="_blank" rel="noreferrer" className="inf-ext-link">
                              {cand.handle} <ArrowUpRight size={12} />
                            </a>
                          ) : (
                            <span>{cand.handle}</span>
                          )}
                          <span className="inf-est-fee">{cand.platform === 'instagram' ? 'Instagram' : 'YouTube'}</span>
                        </div>

                        {cand.why_shortlisted && <p className="inf-top10-why">{cand.why_shortlisted}</p>}
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : (
              /* STEP 1: EMPTY STATE GUIDE */
              <div className="inf-empty-preview">
                <TrendingUp size={32} color="#dc2626" />
                <h3>Find the #1 Best Influencer in 3 Steps</h3>
                <p>
                  Select your product category on the left to discover the Top 10 creators, then analyze all 10 on real
                  views, audience match, and Cost per Relevant View.
                </p>

                <div className="inf-guide-grid">
                  <div className="inf-guide-tile">
                    <b>1. Select Category</b>
                    <span>Pick Tech, Finance, Beauty, Fitness, Food, Fashion, Education, or Business.</span>
                  </div>
                  <div className="inf-guide-tile">
                    <b>2. Top 10 Creators</b>
                    <span>BotherHub shortlists the top 10 creators in your niche with estimated fees.</span>
                  </div>
                  <div className="inf-guide-tile">
                    <b>3. Best Influencer Pick</b>
                    <span>Analyzes live median views &amp; ROI to crown the #1 best creator for your budget.</span>
                  </div>
                </div>

                <button
                  type="button"
                  className="inf-preview-cta"
                  onClick={() => void discoverTop10()}
                >
                  <Compass size={15} /> Find Top 10 in {activeCategoryMeta.label} →
                </button>
              </div>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}
