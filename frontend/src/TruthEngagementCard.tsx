import { useState } from 'react';
import { CheckCircle2, LoaderCircle, MessageSquareQuote, ShieldAlert, ShieldCheck } from 'lucide-react';

export type TruthEngagementReport = {
  handle?: string | null;
  video_title?: string | null;
  video_url?: string | null;
  truth_score: number | null;
  verdict: string;
  honesty_note: string;
  metrics: {
    views: number | null;
    likes: number | null;
    comment_count: number | null;
    engagement_rate_pct: number | null;
    like_to_view_pct: number | null;
    comment_to_view_pct: number | null;
  };
  comment_audit: {
    sampled_count: number;
    genuine_discussion_pct: number | null;
    buyer_intent_pct: number | null;
    bot_spam_pct: number | null;
    top_buyer_intent_comments: { author: string; text: string }[];
    flagged_spam_examples: { author: string; text: string }[];
  };
};

function fmtNum(n: number | null | undefined): string {
  if (n === null || n === undefined) return '—';
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2).replace(/\.00$/, '')}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1).replace(/\.0$/, '')}K`;
  return n.toLocaleString('en-IN');
}

export function TruthEngagementPanel({
  apiBase,
  profileId,
  handle,
  videoUrl,
  label = 'Audit Truth Engagement',
}: {
  apiBase: string;
  profileId?: string;
  handle?: string;
  videoUrl?: string;
  label?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [data, setData] = useState<TruthEngagementReport | null>(null);

  const runAudit = async () => {
    if (!profileId) {
      setError('Please select or sign in to a profile first.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/creators/truth-engagement`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          profile_id: profileId,
          handle: handle || null,
          video_url: videoUrl || null,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Truth Engagement audit failed.');
      }
      const payload: TruthEngagementReport = await res.json();
      setData(payload);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Truth Engagement audit failed.');
    } finally {
      setBusy(false);
    }
  };

  const scoreTone =
    data?.truth_score === null || data?.truth_score === undefined
      ? 'is-neutral'
      : data.truth_score >= 75
        ? 'is-verified'
        : data.truth_score >= 55
          ? 'is-healthy'
          : data.truth_score >= 35
            ? 'is-passive'
            : 'is-risk';

  return (
    <div className="truth-eng-wrap">
      {!data && (
        <button
          type="button"
          className="truth-eng-trigger"
          disabled={busy}
          onClick={() => void runAudit()}
        >
          {busy ? <LoaderCircle size={14} className="spinning" /> : <ShieldCheck size={14} />}
          <span>{busy ? 'Auditing Video & Comments…' : label}</span>
        </button>
      )}

      {error && <p className="truth-eng-err">{error}</p>}

      {data && (
        <div className={`truth-eng-card ${scoreTone}`}>
          <div className="truth-eng-head">
            <div>
              <span className="truth-eng-kicker">
                {data.truth_score !== null && data.truth_score < 35 ? (
                  <ShieldAlert size={13} />
                ) : (
                  <ShieldCheck size={13} />
                )}{' '}
                TRUTH ENGAGEMENT AUDIT
              </span>
              <h4>
                {data.verdict}{' '}
                {data.truth_score !== null && <span className="truth-score-pill">{data.truth_score}/100</span>}
              </h4>
            </div>
            <button type="button" className="inf-pill-action" disabled={busy} onClick={() => void runAudit()}>
              {busy ? 'Refreshing…' : 'Re-audit'}
            </button>
          </div>

          <p className="truth-eng-note">{data.honesty_note}</p>

          <div className="truth-eng-grid">
            <div>
              <small>Real Engagement Rate</small>
              <b>
                {data.metrics.engagement_rate_pct !== null ? `${data.metrics.engagement_rate_pct}%` : '—'}
              </b>
              <span>
                {fmtNum(data.metrics.likes)} likes · {fmtNum(data.metrics.comment_count)} comments
              </span>
            </div>
            <div>
              <small>Genuine Discussion</small>
              <b>
                {data.comment_audit.genuine_discussion_pct !== null
                  ? `${data.comment_audit.genuine_discussion_pct}%`
                  : '—'}
              </b>
              <span>Out of {data.comment_audit.sampled_count} sampled comments</span>
            </div>
            <div>
              <small>Buyer-Intent Signals</small>
              <b>
                {data.comment_audit.buyer_intent_pct !== null ? `${data.comment_audit.buyer_intent_pct}%` : '—'}
              </b>
              <span>&ldquo;Price?&rdquo;, &ldquo;Link?&rdquo;, product Qs</span>
            </div>
            <div>
              <small>Bot / Low-Effort Spam</small>
              <b>{data.comment_audit.bot_spam_pct !== null ? `${data.comment_audit.bot_spam_pct}%` : '—'}</b>
              <span>Duplicates, promo &amp; 1-word spam</span>
            </div>
          </div>

          {data.comment_audit.top_buyer_intent_comments.length > 0 && (
            <div className="truth-intent-list">
              <small>
                <MessageSquareQuote size={12} /> Real Buyer-Intent Comments Detected:
              </small>
              <ul>
                {data.comment_audit.top_buyer_intent_comments.map((c, idx) => (
                  <li key={`intent-${idx}`}>
                    <CheckCircle2 size={12} />
                    <span>
                      <b>{c.author}:</b> &ldquo;{c.text}&rdquo;
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

