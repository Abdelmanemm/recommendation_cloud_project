import { useState } from 'react'
import { api } from '../api.js'
import { rowsToShow } from '../format.js'
import { useRequest } from '../useRequest.js'
import ItemCard from './ItemCard.jsx'
import { EmptyState, ErrorBox, Loading } from './StatusMessage.jsx'

const ITEMS_PER_ROW = 10
const RATINGS_FOR_TASTE = 5

// The home page rows from GET /recommendations, in the order the API gives,
// each with its label ("Recommended for you", "Popular with people like you", ...)
// and each item's reason.
export default function Recommendations({ userId, ratedCount, refreshKey, onOpen, onSignUp }) {
  const [retry, setRetry] = useState(0)
  const { data, error, loading } = useRequest(
    `${userId ?? 'guest'}:${refreshKey}:${retry}`,
    () => api.recommendations(ITEMS_PER_ROW),
  )
  const rows = rowsToShow(data?.rows)
  const toGo = RATINGS_FOR_TASTE - ratedCount

  return (
    <section className="recommendations-section" id="recommendations">
      <div className="section-heading">
        <div>
          <p className="eyebrow">{userId ? 'PERSONALIZED FOR YOU' : 'POPULAR IN THE STORE'}</p>
          <h2>{userId ? 'Recommended Products' : 'Trending Products'}</h2>
        </div>
        {loading && data && <span>Updating…</span>}
      </div>

      {!userId && (
        <div className="info-banner">
          <span>Sign up and rate a few items to get recommendations picked for your taste.</span>
          <button type="button" className="clear-btn" onClick={onSignUp}>Create account</button>
        </div>
      )}
      {userId && toGo > 0 && (
        <div className="info-banner">
          <span>
            {ratedCount === 0
              ? `Rate ${RATINGS_FOR_TASTE} items you know to get recommendations based on your taste. Until then you see what is popular with people like you.`
              : `You have rated ${ratedCount} item${ratedCount === 1 ? '' : 's'}. Rate ${toGo} more to improve your recommendations.`}
          </span>
        </div>
      )}

      <ErrorBox error={error} onRetry={() => setRetry(retry + 1)} />
      {!data && loading && <Loading text="Loading your recommendations…" />}
      {data && rows.length === 0 && (
        <EmptyState icon="✨" title="No recommendations yet">
          The store has no items to suggest right now. Please check back later.
        </EmptyState>
      )}

      {rows.map(row => (
        <div className="rec-row" key={row.key}>
          <h3 className="rec-row-title">{row.title}</h3>
          <div className="rec-row-items">
            {row.items.map(item => (
              <ItemCard key={item.item_id} item={item} onOpen={onOpen} compact />
            ))}
          </div>
        </div>
      ))}
    </section>
  )
}
