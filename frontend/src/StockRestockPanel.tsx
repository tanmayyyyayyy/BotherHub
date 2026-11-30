import { FormEvent, useState } from 'react';
import { Bell, CheckCircle2, LoaderCircle, Package, Search } from 'lucide-react';

type StockItem = {
  asin?: string | null;
  title: string;
  url?: string | null;
  price?: string | number | null;
  availability: string;
  availability_text?: string | null;
  seller?: string | null;
};

function stockBadgeMeta(availability: string): { label: string; cls: string } {
  if (availability === 'in_stock') return { label: 'In Stock', cls: 'is-in-stock' };
  if (availability === 'low_stock') return { label: 'Low Stock', cls: 'is-low-stock' };
  if (availability === 'out_of_stock') return { label: 'Not Available', cls: 'is-out-of-stock' };
  return { label: 'Check Stock', cls: 'is-unknown' };
}

export function StockRestockPanel({
  apiBase,
  profileId,
  sources,
  onNotify,
}: {
  apiBase: string;
  profileId?: string;
  sources: {
    url: string;
    title: string;
    asin?: string;
    price?: string | number;
    availability?: string;
    stock_state?: string;
    availability_text?: string;
    seller?: string;
  }[];
  onNotify?: (msg: string) => void;
}) {
  const [queryInput, setQueryInput] = useState('');
  const [checking, setChecking] = useState(false);
  const [checkedItem, setCheckedItem] = useState<StockItem | null>(null);
  const [armingAsin, setArmingAsin] = useState<string | null>(null);
  const [armedAsins, setArmedAsins] = useState<Record<string, boolean>>({});
  const [error, setError] = useState('');

  // Collect products from the current search that have an ASIN or observed availability
  const observedItems: StockItem[] = [];
  const seenAsin = new Set<string>();
  for (const s of sources) {
    const av = s.stock_state || s.availability || 'unknown';
    if (!s.asin && av === 'unknown') continue;
    const key = s.asin || s.url;
    if (seenAsin.has(key)) continue;
    seenAsin.add(key);
    observedItems.push({
      asin: s.asin || null,
      title: s.title,
      url: s.url,
      price: s.price,
      availability: av,
      availability_text: s.availability_text || null,
      seller: s.seller || null,
    });
  }

  const displayItems: StockItem[] = checkedItem
    ? [checkedItem, ...observedItems.filter((i) => !checkedItem.asin || i.asin !== checkedItem.asin)].slice(0, 5)
    : observedItems.slice(0, 5);

  const runStockCheck = async (e: FormEvent) => {
    e.preventDefault();
    if (!profileId || queryInput.trim().length < 2) return;
    setChecking(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/products/stock-check`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile_id: profileId, query_or_url: queryInput.trim() }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b.detail || 'Could not check product stock.');
      }
      const item: StockItem = await res.json();
      setCheckedItem(item);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Stock check failed.');
    } finally {
      setChecking(false);
    }
  };

  const armRestockAlert = async (item: StockItem) => {
    if (!profileId || !item.asin) return;
    setArmingAsin(item.asin);
    setError('');
    try {
      const res = await fetch(`${apiBase}/watches`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          profile_id: profileId,
          label: item.title.slice(0, 80),
          objective: 'business',
          anchor_type: 'product',
          anchor: item.asin,
          topic: item.title.slice(0, 80),
          sources: ['amazon_product'],
          condition: { type: 'restocked' },
        }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b.detail || 'Could not create restock alert.');
      }
      setArmedAsins((prev) => ({ ...prev, [item.asin!]: true }));
      onNotify?.(`Restock alert armed for ${item.asin}. Check Alerts tab after scans.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not arm restock alert.');
    } finally {
      setArmingAsin(null);
    }
  };

  return (
    <div className="conv-panel stock-restock-panel" style={{ marginTop: 12 }}>
      <div className="conv-panel-head">
        <Package size={15} color="#0f172a" />
        <h4>Stock &amp; Restock Monitor</h4>
      </div>
      <p className="conv-insight">
        Check whether a product is in stock, running on low stock, or unavailable — and arm a restock alert to get
        notified when it becomes available again.
      </p>

      <form className="stock-check-form" onSubmit={(e) => void runStockCheck(e)}>
        <div className="stock-check-input-wrap">
          <Search size={14} />
          <input
            type="text"
            value={queryInput}
            onChange={(e) => setQueryInput(e.target.value)}
            placeholder="Paste Amazon URL, ASIN (e.g. B0D1XD1ZV3), or product name..."
            aria-label="Check product stock by Amazon URL, ASIN, or name"
          />
        </div>
        <button type="submit" className="stock-check-btn" disabled={checking || queryInput.trim().length < 2}>
          {checking ? <LoaderCircle size={14} className="spinning" /> : 'Check Stock'}
        </button>
      </form>

      {error && <p className="truth-eng-err">{error}</p>}

      {displayItems.length > 0 && (
        <div className="stock-items-list">
          {displayItems.map((item, idx) => {
            const badge = stockBadgeMeta(item.availability);
            const isArmed = Boolean(item.asin && armedAsins[item.asin]);
            return (
              <div className="stock-item-row" key={item.asin || `${item.title}-${idx}`}>
                <div className="stock-item-main">
                  <div className="stock-item-title-row">
                    <b>{item.title}</b>
                    <span className={`stock-pill ${badge.cls}`}>{badge.label}</span>
                  </div>
                  <small>
                    {item.asin ? `ASIN: ${item.asin}` : 'Amazon listing'}
                    {item.price != null && item.price !== '' ? ` · ${item.price}` : ''}
                    {item.availability_text ? ` · ${item.availability_text}` : ''}
                  </small>
                </div>

                {item.asin && (
                  <button
                    type="button"
                    className={`stock-alert-btn ${isArmed ? 'is-armed' : ''}`}
                    disabled={isArmed || armingAsin === item.asin}
                    onClick={() => void armRestockAlert(item)}
                  >
                    {isArmed ? (
                      <>
                        <CheckCircle2 size={13} /> Restock Alert Armed
                      </>
                    ) : armingAsin === item.asin ? (
                      <>
                        <LoaderCircle size={13} className="spinning" /> Arming…
                      </>
                    ) : (
                      <>
                        <Bell size={13} /> Alert When Available
                      </>
                    )}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
