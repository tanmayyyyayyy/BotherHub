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

function healthLabel(tier: string): string {
  if (tier.startsWith('Viral')) return 'High views for channel size';
  if (tier.startsWith('Healthy')) return 'Steady reach';
  if (tier.startsWith('Reach Fatigue')) return 'Reach may need attention';
  return 'More channel data needed';
}

function reachSummary(tier: string, ratio: number | null): string {
  if (ratio === null) return 'There is not enough public view or follower data to compare your reach yet.';
  const comparison = `${ratio}% views compared with followers`;
  if (tier.startsWith('Viral')) return `${comparison}. This is a simple channel-size comparison, not a measure of unique viewers.`;
  if (tier.startsWith('Healthy')) return `${comparison}. Your recent views are in a steady range compared with your follower count.`;
  return `${comparison}. Your recent views are lower compared with your follower count; check your latest analytics for more context.`;
}

function metricSourceLabel(source: string): string {
  if (source === 'user_supplied') return 'Based on the figure you entered';
  if (source.startsWith('live_median_')) {
    const count = source.match(/live_median_(\d+)_videos/)?.[1];
    return count ? `Median from ${count} recent videos` : 'From recent public videos';
  }
  if (source === 'live_profile_media') return 'From public profile data';
  if (source === 'missing_needs_screenshot' || source === 'missing') return 'Not available publicly';
  return 'From public channel data';
}

export function CreatorAudit({
  apiBase,
  profileId,
  isAuthenticated,
  onRequireLogin,
  onSwitchLens,
}: {
  apiBase: string;
  profileId?: string;
  isAuthenticated: boolean;
  onRequireLogin: (createAccount: boolean) => void;
  onSwitchLens?: (nextType: 'business' | 'individual') => void;
}) {
  const [handle, setHandle] = useState('');
  const [platform, setPlatform] = useState<'youtube' | 'instagram'>('youtube');
  const [niche, setNiche] = useState('Tech & Gaming Hardware');
  const [peersInput, setPeersInput] = useState('');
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
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${localStorage.getItem('botherhub.authToken') || ''}`,
        },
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
        <h1>Check your channel’s reach and sponsorship rates</h1>
        <p>
          See how your recent views compare with your followers, compare your channel with similar creators, and get an
          estimated sponsorship rate range before you pitch a brand. Estimates are not guaranteed offers.
        </p>

        {false && onSwitchLens && (
          <div className="lens-switch-bar" role="group" aria-label="Mode switcher">
            <button
              type="button"
              className="lens-switch-btn"
              aria-pressed="false"
              onClick={() => onSwitchLens?.('business')}
            >
              <Briefcase size={14} /> For Businesses: Evaluate Creators
            </button>
            <button type="button" className="lens-switch-btn is-active" aria-pressed="true">
              <UserCheck size={14} /> For Individuals: Audit My Channel & Rates
            </button>
          </div>
        )}

        {!isAuthenticated ? (
          <div className="influencer-grid-shell creator-login-gate">
            <section className="influencer-intake-card" aria-labelledby="creator-login-title">
              <h2 id="creator-login-title">Sign in to run your channel audit</h2>
              <p>
                Sign in or create a free account to run your personal audit. Your account connects it to your saved
                BotherHub profile.
              </p>
              <div className="creator-login-actions">
                <button type="button" className="rank-submit-btn" onClick={() => onRequireLogin(false)}>
                  Sign in
                </button>
                <button type="button" className="creator-create-account" onClick={() => onRequireLogin(true)}>
                  Create a free account
                </button>
              </div>
            </section>

            <section className="influencer-results-pane" aria-labelledby="creator-guide-title">
              <div className="inf-empty-preview creator-guide-preview">
                <div className="inf-empty-icon">
                  <Award size={24} color="#dc2626" />
                </div>
                <h3 id="creator-guide-title">Why use this as a creator?</h3>
                <p>
                  Follower count alone does not show how many people watch your content. This page helps you understand
                  your reach, prepare a rate card, and go into brand discussions with useful benchmarks.
                </p>
                <p>
                  How rates are estimated: recent views are combined with typical rates for your content topic. Optional
                  watch-retention and audience-country figures can adjust the estimate.
                </p>
                <div className="inf-guide-grid">
                  <div className="inf-guide-tile">
                    <b>Check your reach</b>
                    <small>Compare typical views with your follower or subscriber count.</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>Estimate sponsorship rates</b>
                    <small>See suggested ranges for videos, mentions, Reels or Shorts, and bundles.</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>Compare similar creators</b>
                    <small>Add up to three channels to compare their public views and reach.</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>Find possible sponsors</b>
                    <small>See public web results for brands connected to your topic.</small>
                  </div>
                </div>
              </div>
            </section>
          </div>
        ) : (
        <div className="influencer-grid-shell">
          <form className="influencer-intake-card" onSubmit={(e) => void runAudit(e)}>
            <div className="inf-section-head">
              <h2>Your channel details</h2>
            </div>

            <div className="inf-field">
              <label htmlFor="ca-handle">YouTube or Instagram handle</label>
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
                <label htmlFor="ca-niche">What do you post about?</label>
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
              <label htmlFor="ca-peers">Similar creators to compare (optional, up to 3)</label>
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
              <h2>Extra details (optional)</h2>
              <p className="creator-helper-text">Add figures from YouTube Studio or Instagram Insights to improve the estimate.</p>
            </div>

            <div className="inf-field">
              <label htmlFor="ca-views">Typical views on your last 10–15 posts</label>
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
                <label htmlFor="ca-ret">Average watch retention (%)</label>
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
                <label htmlFor="ca-geo">Viewers in your main country (%)</label>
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
              <span>{busy ? 'Checking your channel…' : 'Check my channel and rates'}</span>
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
                <h3>Checking your channel and rates…</h3>
                <p>Looking up public channel details, comparing any creators you added, and finding related brand results.</p>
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
                      {healthLabel(report.creator.health_tier)}
                    </span>
                  </div>

                  <p className="inf-rec-split">{reachSummary(report.creator.health_tier, report.creator.view_to_follower_ratio)}</p>

                  <div className="ca-metrics-strip">
                    <div className="ca-stat-tile">
                        <small>Followers or subscribers</small>
                      <b>{fmtCompact(report.creator.followers)}</b>
                      <span>{metricSourceLabel(report.creator.followers_source)}</span>
                    </div>
                    <div className="ca-stat-tile">
                        <small>Typical views per post</small>
                      <b>{fmtCompact(report.creator.avg_views)}</b>
                      <span>{metricSourceLabel(report.creator.views_source)}</span>
                    </div>
                    <div className="ca-stat-tile">
                        <small>Views compared with followers</small>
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
                      <h3>Suggested sponsorship rates ({report.rate_card.niche_category})</h3>
                      <span>
                        Based on a typical cost-per-1,000-views range of {report.rate_card.cpm_benchmark_range}. These are estimates.
                      </span>
                    </div>

                    <div className="ca-rate-grid">
                      <div className="ca-rate-card">
                        <small>Dedicated video</small>
                        <b>{fmtMoney(report.rate_card.dedicated_video_mid, report.rate_card.currency)}</b>
                        <span>
                          Range: {fmtMoney(report.rate_card.dedicated_video_low, report.rate_card.currency)} –{' '}
                          {fmtMoney(report.rate_card.dedicated_video_high, report.rate_card.currency)}
                        </span>
                      </div>
                      <div className="ca-rate-card">
                        <small>60s–90s Integrated Mention</small>
                        <b>{fmtMoney(report.rate_card.integrated_mention_mid, report.rate_card.currency)}</b>
                        <span>One short brand mention inside a video</span>
                      </div>
                      <div className="ca-rate-card">
                        <small>YouTube Short / IG Reel</small>
                        <b>{fmtMoney(report.rate_card.shorts_or_reel_mid, report.rate_card.currency)}</b>
                        <span>One YouTube Short or Instagram Reel</span>
                      </div>
                      <div className="ca-rate-card">
                        <small>Bundle (1 Video + 2 Shorts/Reels)</small>
                        <b>{fmtMoney(report.rate_card.bundle_package_mid, report.rate_card.currency)}</b>
                        <span>One video plus two Shorts or Reels</span>
                      </div>
                    </div>
                  </div>
                )}

                {/* PEER BENCHMARKS */}
                {report.peer_benchmarks.length > 0 && (
                  <div className="inf-table-card">
                    <div className="inf-table-head">
                    <h3>Compare your channel with others</h3>
                    <span>Compare public follower counts and typical views</span>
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
                      <ExternalLink size={13} /> Possible sponsors ({report.sponsor_leads.length})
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
                <h3>What you’ll get from your audit</h3>
                <p>
                  This tool is for individual creators who want to understand their reach and prepare for sponsorship
                  conversations. It uses public channel information and any optional figures you provide.
                </p>

                <div className="inf-guide-grid">
                  <div className="inf-guide-tile">
                    <b>Check your reach</b>
                    <small>Compare typical views with your follower or subscriber count.</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>Estimate sponsorship rates</b>
                    <small>See suggested ranges for videos, mentions, Shorts or Reels, and bundles.</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>Compare similar creators</b>
                    <small>Compare your public numbers with up to three channels you choose.</small>
                  </div>
                  <div className="inf-guide-tile">
                    <b>Find possible sponsors</b>
                    <small>See public web results for brands connected to your topic.</small>
                  </div>
                </div>

                <p className="creator-next-step">Enter your channel handle in the form to get started.</p>
              </div>
            )}
          </div>
        </div>
        )}
      </section>
    </main>
  );
}
