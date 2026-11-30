import { Activity, Bell, Check, EyeOff, LoaderCircle, Plus, ShieldAlert, TrendingUp, Zap } from 'lucide-react';

type AlertStory = {
  id: string;
  title: string;
  event_kind: string;
  what_changed: string;
  why_may_matter: string;
  tier: string;
  priority: number;
  provenance: string;
  created_at: string;
  evidence: { url: string; domain: string; observed_at: string; provenance: string }[];
  ranking: {
    evidence_label?: string;
    total?: number;
  };
  ripple?: {
    id: string;
    hypothesis: string;
    state: string;
  } | null;
};

type AlertWatch = {
  id: string;
  label: string;
  anchor_type: string;
  anchor: string;
  topic?: string;
  country?: string;
  sources: string[];
  active: boolean;
  condition?: {
    type?: string;
    threshold_minor?: number;
    currency?: string;
  } | null;
};

export function AlertsPage({
  stories,
  watches,
  busy,
  onScanNow,
  onInspectStory,
  onAction,
  onAddWatch,
  onOpenNewsRipples,
}: {
  stories: AlertStory[];
  watches: AlertWatch[];
  busy: boolean;
  onScanNow: () => void;
  onInspectStory: (story: AlertStory) => void;
  onAction: (id: string, action: 'done' | 'snooze') => void;
  onAddWatch: () => void;
  onOpenNewsRipples: () => void;
}) {
  const alertStories = stories.filter(
    (s) => s.tier === 'high' || s.event_kind === 'condition_triggered' || s.event_kind === 'changed',
  );
  const thresholdRules = watches.filter((w) => w.condition && w.condition.type);
  const conditionHits = alertStories.filter((s) => s.event_kind === 'condition_triggered').length;

  const formatCondition = (watch: AlertWatch) => {
    if (!watch.condition?.type) return 'Alert on meaningful change';
    if (watch.condition.type === 'price_lte' && watch.condition.threshold_minor) {
      const amount = new Intl.NumberFormat('en-IN', {
        style: 'currency',
        currency: watch.condition.currency || 'INR',
        maximumFractionDigits: 2,
      }).format(watch.condition.threshold_minor / 100);
      return `Price <= ${amount}`;
    }
    if (watch.condition.type === 'restocked') return 'Alert when restocked';
    return watch.condition.type;
  };

  return (
    <main className="dedicated-page-shell">
      <section className="dedicated-hero alerts-hero">
        <div className="alerts-hero-top">
          <div>
            <span className="dedicated-kicker alerts-kicker">
              <Bell size={13} /> ALERTS & THRESHOLD TRIGGERS
            </span>
            <h1>Signal Alerts & Price / Stock Rules</h1>
            <p>
              Focused alert queue for high-priority changes, threshold triggers, and monitored watch rules — separate from
              your general Home discovery feed.
            </p>
          </div>
          <div className="alerts-hero-actions">
            <button type="button" className="watch-query" onClick={onAddWatch}>
              <Plus size={15} /> Create alert watch
            </button>
            <button type="button" className="scan-cta-btn" onClick={onScanNow} disabled={busy}>
              {busy ? <LoaderCircle size={15} className="spinning" /> : <Activity size={15} />}
              <span>{busy ? 'Checking rules…' : 'Check alerts now'}</span>
            </button>
          </div>
        </div>

        <div className="alerts-stat-row">
          <div className="alert-stat-card">
            <span>TRIGGERED / HIGH SIGNAL</span>
            <b>{alertStories.length}</b>
            <small>{conditionHits} exact threshold hits</small>
          </div>
          <div className="alert-stat-card">
            <span>ACTIVE WATCH RULES</span>
            <b>{watches.filter((w) => w.active).length}</b>
            <small>{thresholdRules.length} price/restock thresholds</small>
          </div>
          <div className="alert-stat-card">
            <span>RIPPLE-LINKED ALERTS</span>
            <b>{alertStories.filter((s) => Boolean(s.ripple)).length}</b>
            <small>
              <button type="button" className="dash-link-btn" onClick={onOpenNewsRipples}>
                Inspect in News & Ripple Engine →
              </button>
            </small>
          </div>
        </div>
      </section>

      <div className="news-desk-grid">
        <section className="news-stories-col">
          <div className="dedicated-section-bar">
            <div>
              <h2>Priority Alert Queue</h2>
              <small>Only triggered thresholds, high-signal alerts, and verified web changes appear here.</small>
            </div>
          </div>

          {alertStories.length > 0 ? (
            <div className="news-card-stack">
              {alertStories.map((story) => (
                <article className="alert-queue-card" key={story.id}>
                  <div className="alert-queue-top">
                    <span className={`alert-kind-badge ${story.event_kind}`}>
                      <ShieldAlert size={13} />
                      {story.event_kind === 'condition_triggered'
                        ? 'THRESHOLD HIT'
                        : story.tier === 'high'
                          ? 'HIGH SIGNAL'
                          : 'CHANGED'}
                    </span>
                    <span className="bother-badge">Bother Score: {Math.round(story.priority)}</span>
                    <span className="alert-time">{new Date(story.created_at).toLocaleString()}</span>
                  </div>

                  <h3>{story.title}</h3>
                  <p className="alert-what">{story.what_changed}</p>
                  <p className="alert-why">{story.why_may_matter}</p>

                  {story.ripple && (
                    <div className="alert-ripple-strip">
                      <Zap size={13} />
                      <span>
                        <b>Ripple:</b> {story.ripple.hypothesis}
                      </span>
                    </div>
                  )}

                  <div className="alert-queue-foot">
                    {story.evidence[0]?.url && (
                      <a href={story.evidence[0].url} target="_blank" rel="noreferrer">
                        Source: {story.evidence[0].domain}
                      </a>
                    )}
                    <div className="alert-queue-btns">
                      <button type="button" className="trace-btn" onClick={() => onInspectStory(story)}>
                        Inspect evidence
                      </button>
                      <button type="button" className="trace-btn" onClick={() => onAction(story.id, 'done')}>
                        <Check size={13} /> Resolve
                      </button>
                      <button type="button" className="trace-btn" onClick={() => onAction(story.id, 'snooze')}>
                        <EyeOff size={13} /> Snooze
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="alerts-empty-box">
              <TrendingUp size={24} color="#dc2626" />
              <h3>No active alerts triggered yet</h3>
              <p>
                BotherHub only raises alerts from real scan observations — price drops, restocks, or high-relevance
                news changes. Run a watch check or create a new alert rule.
              </p>
              <button type="button" className="run-research-btn" onClick={onScanNow} disabled={busy}>
                <span>{busy ? 'Scanning watches…' : 'Run alert scan now'}</span>
              </button>
            </div>
          )}
        </section>

        <aside className="news-ripple-sidebar">
          <section className="dash-card">
            <div className="dash-card-head">
              <div className="dash-card-title">
                <span className="dash-card-icon rose">
                  <Bell size={15} />
                </span>
                <h2>Configured Alert Rules</h2>
              </div>
              <button type="button" className="dash-link-btn" onClick={onAddWatch}>
                + Add
              </button>
            </div>

            <div className="alert-rules-list">
              {watches.length ? (
                watches.map((w) => (
                  <div className="alert-rule-row" key={w.id}>
                    <div>
                      <b>{w.label}</b>
                      <small>
                        {formatCondition(w)} · {(w.country || 'in').toUpperCase()}
                      </small>
                    </div>
                    <span className={`status-pill ${w.active ? 'live' : 'off'}`}>{w.active ? 'ACTIVE' : 'PAUSED'}</span>
                  </div>
                ))
              ) : (
                <p className="right-empty-note">Create a watch rule to monitor prices, stock, or news changes.</p>
              )}
            </div>
          </section>
        </aside>
      </div>
    </main>
  );
}
