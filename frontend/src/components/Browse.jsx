import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { useRequest } from '../useRequest.js'
import ItemCard from './ItemCard.jsx'
import { EmptyState, ErrorBox, Loading } from './StatusMessage.jsx'

const PAGE_SIZE = 12
const NO_FILTERS = { q: '', category: '', brand: '', min_price: '', max_price: '', sort: 'popular', offset: 0 }

const SORTS = [
  ['popular', 'Most rated'],
  ['rating', 'Best rated'],
  ['price_asc', 'Price: low to high'],
  ['price_desc', 'Price: high to low'],
  ['title', 'Name'],
  ['newest', 'Newest'],
]

// Browse and search the catalogue: GET /items with the menus from GET /filters.
export default function Browse({ filterOptions, onOpen }) {
  const [filters, setFilters] = useState(NO_FILTERS)
  const [searchText, setSearchText] = useState('')
  const [retry, setRetry] = useState(0)

  // Search after the user stops typing for a moment, not on every key.
  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters(current => (current.q === searchText ? current : { ...current, q: searchText, offset: 0 }))
    }, 350)
    return () => clearTimeout(timer)
  }, [searchText])

  const priceProblem =
    filters.min_price !== '' && filters.max_price !== '' && Number(filters.min_price) > Number(filters.max_price)

  const { data, error, loading } = useRequest(
    priceProblem ? null : JSON.stringify({ ...filters, retry }),
    () => api.items({ ...filters, q: filters.q.trim(), limit: PAGE_SIZE }),
  )

  function change(field, value) {
    setFilters(current => ({ ...current, [field]: value, offset: 0 }))
  }

  function clearAll() {
    setSearchText('')
    setFilters(NO_FILTERS)
  }

  const total = data?.total ?? 0
  const first = total === 0 ? 0 : filters.offset + 1
  const last = Math.min(filters.offset + PAGE_SIZE, total)
  const priceRange = filterOptions?.price

  return (
    <section className="products" id="products">
      <div className="section-heading">
        <div>
          <p className="eyebrow">EXPLORE OUR STORE</p>
          <h2>Find Your Products</h2>
        </div>
        {data && <span>{loading ? 'Searching…' : `${total.toLocaleString()} products found`}</span>}
      </div>

      <div className="filters-panel">
        <input
          type="search"
          aria-label="Search"
          placeholder="Search products or brands..."
          value={searchText}
          onChange={event => setSearchText(event.target.value)}
        />

        <select aria-label="Category" value={filters.category} onChange={event => change('category', event.target.value)}>
          <option value="">All categories</option>
          {(filterOptions?.categories || []).map(category => (
            <option key={category.name} value={category.name}>{category.name}</option>
          ))}
        </select>

        <select aria-label="Brand" value={filters.brand} onChange={event => change('brand', event.target.value)}>
          <option value="">All brands</option>
          {(filterOptions?.brands || []).map(brand => (
            <option key={brand.name} value={brand.name}>{brand.name}</option>
          ))}
        </select>

        <input
          type="number"
          min="0"
          step="any"
          aria-label="Minimum price"
          placeholder={priceRange ? `Min $${Math.floor(priceRange.min)}` : 'Min price'}
          value={filters.min_price}
          onChange={event => change('min_price', event.target.value)}
        />

        <input
          type="number"
          min="0"
          step="any"
          aria-label="Maximum price"
          placeholder={priceRange ? `Max $${Math.ceil(priceRange.max)}` : 'Max price'}
          value={filters.max_price}
          onChange={event => change('max_price', event.target.value)}
        />

        <select aria-label="Sort by" value={filters.sort} onChange={event => change('sort', event.target.value)}>
          {SORTS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>

        <button type="button" className="clear-btn" onClick={clearAll}>Clear Filters</button>
      </div>

      {priceProblem && <ErrorBox error={{ message: 'The minimum price must not be more than the maximum price.' }} />}
      <ErrorBox error={error} onRetry={() => setRetry(retry + 1)} />
      {!data && loading && <Loading text="Loading products…" />}

      {data && data.items.length > 0 && (
        <>
          <div className={loading ? 'product-grid is-loading' : 'product-grid'}>
            {data.items.map(item => <ItemCard key={item.item_id} item={item} onOpen={onOpen} />)}
          </div>
          <div className="pager">
            <button
              type="button"
              className="clear-btn"
              disabled={filters.offset === 0 || loading}
              onClick={() => setFilters(current => ({ ...current, offset: Math.max(0, current.offset - PAGE_SIZE) }))}
            >
              ← Previous
            </button>
            <span>Showing {first.toLocaleString()}–{last.toLocaleString()} of {total.toLocaleString()}</span>
            <button
              type="button"
              className="clear-btn"
              disabled={last >= total || loading}
              onClick={() => setFilters(current => ({ ...current, offset: current.offset + PAGE_SIZE }))}
            >
              Next →
            </button>
          </div>
        </>
      )}

      {data && data.items.length === 0 && !error && (
        <EmptyState title="No products found">Try other words, or clear some filters.</EmptyState>
      )}
    </section>
  )
}
