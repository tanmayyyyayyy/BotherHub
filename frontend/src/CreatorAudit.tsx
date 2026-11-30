import { FormEvent, useState } from 'react';
import { TruthEngagementPanel } from './TruthEngagementCard';
import {
  ArrowUpRight,
  Award,
  Briefcase,
  CheckCircle2,
  ExternalLink,
  LoaderCircle,
  Sparkles,
  TrendingUp,
  UserCheck,
  Youtube,
} from 'lucide-react';

type SampleVideo = {
  title?: string;
  link?: string;
  views?: string;
  published_date?: string;
};

type PeerRow = {
  handle: string;
  display_name: string;
  platform: string;
  followers: number | null;
  followers_source: string;
  avg_views: number | null;
  views_source: string;
  view_to_follower_ratio: number | null;
};

type SponsorLead = {
  title: string;
  link: string;
  domain: string;
  snippet?: string;
};

type CreatorAuditReport = {
  creator: {
    handle: string;
    display_name: string;
    platform: string;
    followers: number | null;
    followers_source: string;
    avg_views: number | null;
    views_source: string;
    view_to_follower_ratio: number | null;
    health_tier: string;
    health_summary: string;
    sample_videos: SampleVideo[];
    bio_or_description: string;
  };
  rate_card: {
    currency: string;
    niche_category: string;
    cpm_benchmark_range: string;
    multiplier_applied: number;
    pricing_basis: string;
    dedicated_video_low: number;
    dedicated_video_mid: number;
    dedicated_video_high: number;
    integrated_mention_mid: number;
    shorts_or_reel_mid: number;
    bundle_package_mid: number;
  } | null;
  peer_benchmarks: PeerRow[];
  sponsor_leads: SponsorLead[];
  media_kit_checklist: string[];
};

function fmtCompact(num: number | null | undefined): string {
  if (num === null || num === undefined) return 'Missing';
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(2).replace(/\.00$/, '')}M`;
  if (num >= 1_000) return `${(num / 1_000).toFixed(1).replace(/\.0$/, '')}K`;
  return num.toLocaleString('en-IN');
}

function fmtMoney(num: number | null | undefined, cur = '₹'): string {
  if (num === null || num === undefined) return '—';
  return `${cur}${num.toLocaleString('en-IN')}`;
}

function healthClass(tier: string): string {
  if (tier.startsWith('Viral')) return 'is-high-value';
  if (tier.startsWith('Healthy')) return 'is-niche';
  if (tier.startsWith('Reach Fatigue')) return 'is-high-risk';
  return 'is-missing';
}

export function CreatorAudit({
  apiBase,
  profileId,
  onSwitchLens,
}: {
  apiBase: string;
  profileId?: string;
  onSwitchLens?: (nextType: 'business' | 'individual') => void;
}) {
  const [handle, setHandle] = useState('@VenomsTech');
  const [platform, setPlatform] = useState<'youtube' | 'instagram'>('youtube');
  const [niche, setNiche] = useState('Tech & Gaming Hardware');
  const [peersInput, setPeersInput] = useState('@GyanTherapy');
  const [suppliedAvgViews, setSuppliedAvgViews] = useState('');
  const [retentionPct, setRetentionPct] = useState('');
  const [coreAudiencePct, setCoreAudiencePct] = useState('');

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [report, setReport] = useState<CreatorAuditReport | null>(null);

  const runAudit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!profileId) {
      setError('Please complete or select your profile first.');
      return;
    }
    if (!handle.trim()) {
      setError('Enter your YouTube or Instagram handle.');
      return;
    }

    const peerHandles = peersInput
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 3);

    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/creators/audit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          profile_id: profileId,
          handle: handle.trim(),
          platform,
          niche: niche.trim() || 'tech',
          peer_handles: peerHandles,
          supplied_avg_views: suppliedAvgViews.trim() ? Number(suppliedAvgViews) : null,
          retention_pct: retentionPct.trim() ? Number(retentionPct) : null,
          core_audience_pct: coreAudiencePct.trim() ? Number(coreAudiencePct) : null,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Could not audit creator channel.');
      }
      const data: CreatorAuditReport = await res.json();
      setReport(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Creator audit failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="dedicated-page-shell">
      <section className="rank-hero">
        <span className="dedicated-kicker">
          <Award size={13} /> INDIVIDUAL CREATOR & PERSONAL BRAND STUDIO
        </span>
        <h1>Creator Audit & Sponsorship Rate Card</h1>
        <p>
          Audit your own YouTube or Instagram reach, benchmark against peers, calculate fair sponsorship pricing based
          on real median views, and discover active brand sponsors in your niche.
        </p>

        {onSwitchLens && (
          <div className="lens-switch-bar" role="group" aria-label="Mode switcher">
            <button
              type="button"
              className="lens-switch-btn"
              aria-pressed="false"
              onClick={() => onSwitchLens('business')}
            >
              <Briefcase size={14} /> For Businesses: Evaluate Creators
            </button>
            <button type="button" className="lens-switch-btn is-active" aria-pressed="true">
              <UserCheck size={14} /> For Individuals: Audit My Channel & Rates
            </button>
          </div>
        )}

        <div className="influencer-grid-shell">
          <form className="influencer-intake-card" onSubmit={(e) => void runAudit(e)}>
            <div className="inf-section-head">
              <h2>1. Your Creator Profile</h2>
            </div>

            <div className="inf-field">
              <label htmlFor="ca-handle">Your Channel / Profile Handle</label>
              <input
                id="ca-handle"
                type="text"
                value={handle}
                onChange={(e) => setHandle(e.target.value)}
                placeholder="e.g. @VenomsTech"
                required
              />
            </div>

            <div className="inf-field-row">
              <div className="inf-field">
                <label htmlFor="ca-platform">Platform</label>
                <select
                  id="ca-platform"
                  value={platform}
                  onChange={(e) => setPlatform(e.target.value as 'youtube' | 'instagram')}
                >
                  <option value="youtube">YouTube</option>
                  <option value="instagram">Instagram</option>
                </select>
              </div>
              <div className="inf-field">
                <label htmlFor="ca-niche">Content Niche</label>
                <input
                  id="ca-niche"
                  type="text"
                  value={niche}
                  onChange={(e) => setNiche(e.target.value)}
                  placeholder="e.g. Tech, Finance, Fitness"
                  required
                />
              </div>
            </div>

            <div className="inf-field">
              <label htmlFor="ca-peers">Peer Creators to Benchmark (up to 3)</label>
              <input
                id="ca-peers"
                type="text"
                value={peersInput}
                onChange={(e) => setPeersInput(e.target.value)}
                placeholder="e.g. @GyanTherapy, @TechBurner"
              />
            </div>

            <div className="inf-divider" />

            <div className="inf-section-head">
              <h2>2. Studio Proof (Optional Boost)</h2>
            </div>

            <div className="inf-field">
              <label htmlFor="ca-views">Studio Median Views (last 10–15 posts)</label>
              <input
                id="ca-views"
                type="number"
                min={0}
                value={suppliedAvgViews}
                onChange={(e) => setSuppliedAvgViews(e.target.value)}
                placeholder="Auto-fetched live if blank"
              />
            </div>

            <div className="inf-field-row">
              <div className="inf-field">
                <label htmlFor="ca-ret">Avg Retention %</label>
                <input
                  id="ca-ret"
                  type="number"
                  min={0}
                  max={100}
                  value={retentionPct}
                  onChange={(e) => setRetentionPct(e.target.value)}
                  placeholder="e.g. 48"
                />
              </div>
              <div className="inf-field">
                <label htmlFor="ca-geo">Core Country %</label>
                <input
                  id="ca-geo"
                  type="number"
                  min={0}
                  max={100}
                  value={coreAudiencePct}
                  onChange={(e) => setCoreAudiencePct(e.target.value)}
                  placeholder="e.g. 75"
                />
              </div>
            </div>

            <button type="submit" className="rank-submit-btn" disabled={busy}>
              {busy ? <LoaderCircle size={15} className="spinning" /> : <Sparkles size={15} />}
              <span>{busy ? 'Auditing Channel & Pricing…' : 'Audit My Channel & Rate Card'}</span>
            </button>
          </form>

          <div className="influencer-results-pane">
            {error && (
              <div className="error-banner" role="alert" style={{ marginBottom: 14 }}>
                <span>{error}</span>
              </div>
            )}

            {busy ? (
              <div className="inf-empty-preview">
                <LoaderCircle size={30} className="spinning" color="#dc2626" />
                <h3>Auditing Channel & Sponsorship Rates…</h3>
                <p>Fetching live channel metrics, benchmarking peers & discovering active niche brand sponsors.</p>
              </div>
            ) : report ? (
              <div className="inf-report-body">
                {/* CHANNEL HEALTH CARD */}
                <div className="inf-rec-card">
                  <div className="inf-rec-head">
                    <div>
                      <span className="inf-rec-kicker">
                        <TrendingUp size={13} /> CHANNEL PERFORMANCE AUDIT · {report.creator.platform.toUpperCase()}
                      </span>
                      <h3>
                        {report.creator.display_name} ({report.creator.handle})
                      </h3>
                    </div>
                    <span className={`inf-verdict-badge ${healthClass(report.creator.health_tier)}`}>
                      {report.creator.health_tier}
                    </span>
                  </div>

                  <p className="inf-rec-split">{report.creator.health_summary}</p>

                  <div className="ca-metrics-strip">
                    <div className="ca-stat-tile">
                      <small>Followers / Subs</small>
                      <b>{fmtCompact(report.creator.followers)}</b>
                      <span>{report.creator.followers_source.replace(/_/g, ' ')}</span>
                    </div>
                    <div className="ca-stat-tile">
                      <small>Median Views</small>
                      <b>{fmtCompact(report.creator.avg_views)}</b>
                      <span>{report.creator.views_source.replace(/_/g, ' ')}</span>
                    </div>
                    <div className="ca-stat-tile">
                      <small>View / Follower Ratio</small>
                      <b>
                        {report.creator.view_to_follower_ratio !== null
                          ? `${report.creator.view_to_follower_ratio}%`
                          : '—'}
                      </b>
                      <span>Real reach strength</span>
                    </div>
                  </div>

                  {report.creator.platform === 'youtube' && (
                    <TruthEngagementPanel
                      apiBase={apiBase}
                      profileId={profileId}
                      handle={report.creator.handle}
                      videoUrl={report.creator.sample_videos?.[0]?.link}
                      label="Prove Truth Engagement for Sponsors"
                    />
                  )}
                </div>

                {/* RATE CARD */}
                {report.rate_card && (
                  <div className="inf-table-card">
                    <div className="inf-table-head">
                      <h3>Fair Sponsorship Rate Card ({report.rate_card.niche_category.toUpperCase()} niche)</h3>
                      <span>
                        CPM Benchmark: {report.rate_card.cpm_benchmark_range} · Multiplier:{' '}
                        {report.rate_card.multiplier_applied}x{' '}
                        <em className="inf-assumption-tag">market estimate</em>
                      </span>
                    </div>

                    <div className="ca-rate-grid">
                      <div className="ca-rate-card">
                        <small>Dedicated Video (Conservative → High)</small>
                        <b>{fmtMoney(report.rate_card.dedicated_video_mid, report.rate_card.currency)}</b>
                        <span>
                          Range: {fmtMoney(report.rate_card.dedicated_video_low, report.rate_card.currency)} –{' '}
                          {fmtMoney(report.rate_card.dedicated_video_high, report.rate_card.currency)}
                        </span>
                      </div>
                      <div className="ca-rate-card">
                        <small>60s–90s Integrated Mention</small>
                        <b>{fmtMoney(report.rate_card.integrated_mention_mid, report.rate_card.currency)}</b>
                        <span>~55% of dedicated rate</span>
                      </div>
                      <div className="ca-rate-card">
                        <small>YouTube Short / IG Reel</small>
                        <b>{fmtMoney(report.rate_card.shorts_or_reel_mid, report.rate_card.currency)}</b>
                        <span>~40% of dedicated rate</span>
                      </div>
                      <div className="ca-rate-card">
                        <small>Bundle (1 Video + 2 Shorts/Reels)</small>
                        <b>{fmtMoney(report.rate_card.bundle_package_mid, report.rate_card.currency)}</b>
                        <span>Best conversion package</span>
                      </div>
                    </div>
                  </div>
                )}

                {/* PEER BENCHMARKS */}
                {report.peer_benchmarks.length > 0 && (
                  <div className="inf-table-card">
                    <div className="inf-table-head">
                      <h3>Peer Benchmark Comparison</h3>
                      <span>See how your real view-to-follower ratio stacks up</span>
                    </div>
                    <div className="seo-table-wrap">
                      <table className="seo-table inf-table">
                        <thead>
                          <tr>
                            <th>Creator</th>
                            <th>Followers</th>
                            <th>Median Views</th>
                            <th>View / Follower</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr className="rank-target-row">
                            <td>
                              <b>{report.creator.display_name} (You)</b>
                            </td>
                            <td>{fmtCompact(report.creator.followers)}</td>
                            <td>{fmtCompact(report.creator.avg_views)}</td>
                            <td>
                              <b>
                                {report.creator.view_to_follower_ratio !== null
                                  ? `${report.creator.view_to_follower_ratio}%`
                                  : '—'}
                              </b>
                            </td>
                          </tr>
                          {report.peer_benchmarks.map((p) => (
                            <tr key={p.handle}>
                              <td>
                                <b>{p.display_name}</b> <small>({p.handle})</small>
                              </td>
                              <td>{fmtCompact(p.followers)}</td>
                              <td>{fmtCompact(p.avg_views)}</td>
                              <td>
                                <b>{p.view_to_follower_ratio !== null ? `${p.view_to_follower_ratio}%` : '—'}</b>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* MEDIA KIT CHECKLIST + SPONSOR LEADS */}
                <div className="inf-rec-subgrid">
                  <div className="inf-subbox">
                    <b>
                      <CheckCircle2 size={13} /> Media Kit Checklist (Unlock Top Rates)
                    </b>
                    <ul>
                      {report.media_kit_checklist.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                      <li>Offer a 15–20% discount only on 2-video or 3-month bundle retainers, not single deliverables.</li>
                    </ul>
                  </div>

                  <div className="inf-subbox">
                    <b>
                      <ExternalLink size={13} /> Niche Sponsor Leads ({report.sponsor_leads.length})
                    </b>
                    {report.sponsor_leads.length > 0 ? (
                      <div className="inf-samples-list" style={{ marginTop: 6 }}>
                        {report.sponsor_leads.map((s) => (
                          <a
                            key={s.link}
                            href={s.link}
                            target="_blank"
                            rel="noreferrer"
                            className="inf-sample-item"
                          >
                            <span className="inf-sample-title">{s.title}</span>
                            <span className="inf-sample-views">
                              {s.domain} <ArrowUpRight size={11} />
                            </span>
                          </a>
                        ))}
                      </div>
                    ) : (
                      <p>No live sponsor listings found for this query; try a broader niche term.</p>
                    )}
                  </div>
                </div>

                {report.creator.sample_videos.length > 0 && (
                  <div className="inf-detail-card">
                    <div className="inf-samples-box" style={{ marginTop: 0, paddingTop: 0, borderTop: 0 }}>
                      <b>
                        <Youtube size={13} /> Recent Live Videos Sampled ({report.creator.sample_videos.length})
                      </b>
                      <div className="inf-samples-list">
                        {report.creator.sample_videos.map((v, i) => (
                          <a
                            key={`${v.link || i}`}
                            href={v.link || '#'}
                            target="_blank"
                            rel="noreferrer"
                            className="inf-sample-item"
                          >
                            <span className="inf-sample-title">{v.title || v.link}</span>
                            <span className="inf-sample-views">
                              {v.views || 'Views N/A'} <ArrowUpRight size={11} />
                            </span>
                          </a>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="inf-empty-preview">
                <div className="inf-empty-icon">
                  <Award size={24} color="#dc2626" />
                </div>
                <h3>Know Your Worth Before Pitching Brands</h3>
                <p>
                  Built for Individual Creators — enter your YouTube or Instagram handle to audit your real reach,
                  calculate fair sponsorship pricing, and find active brand sponsors.
                </p>

                <div className="inf-guide-grid">
                  <div className="inf-guide-tile">
                    <b>1. Reach Health Audit</b>
                    <small>See if platform algorithms are actively pushing your uploads</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>2. Fair Rate Card (₹/$)</b>
                    <small>Dedicated video, mention, Short/Reel & bundle rate estimates</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>3. Peer Benchmarking</b>
                    <small>Compare your real ratio side-by-side with 1–3 peer creators</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>4. Active Sponsor Leads</b>
                    <small>Discover brands currently sponsoring creators in your niche</small>
                  </div>
                </div>

                <button
                  type="button"
                  className="rank-submit-btn inf-preview-cta"
                  onClick={() => void runAudit()}
                >
                  <Sparkles size={15} /> Run Sample Audit (@VenomsTech)
                </button>
              </div>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}
