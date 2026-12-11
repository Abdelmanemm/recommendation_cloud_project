
import { useState } from 'react'
import './App.css'

const initialProducts = [
  {
    id: 1,
    name: 'Premium Coffee Maker',
    category: 'Kitchen',
    brand: 'BrewMaster',
    price: 49.99,
    image: '☕',
    description: 'A premium coffee maker designed for your daily coffee experience.',
    reason: 'Picked for you based on your taste',
    rating: 0
  },
  {
    id: 2,
    name: 'Organic Honey',
    category: 'Grocery',
    brand: 'NatureFresh',
    price: 12.50,
    image: '🍯',
    description: 'Natural organic honey with a rich and delicious taste.',
    reason: 'Popular with people like you',
    rating: 0
  },
  {
    id: 3,
    name: 'Green Tea Collection',
    category: 'Beverages',
    brand: 'TeaHouse',
    price: 18.00,
    image: '🍵',
    description: 'A refreshing collection of premium green tea.',
    reason: 'Trending right now',
    rating: 0
  },
  {
    id: 4,
    name: 'Wireless Headphones',
    category: 'Electronics',
    brand: 'SoundPro',
    price: 59.99,
    image: '🎧',
    description: 'Comfortable wireless headphones with clear sound.',
    reason: 'Similar to products you may like',
    rating: 0
  },
  {
    id: 5,
    name: 'Healthy Snack Box',
    category: 'Grocery',
    brand: 'NatureFresh',
    price: 15.00,
    image: '🥜',
    description: 'A selection of delicious snacks for everyday use.',
    reason: 'Popular with people like you',
    rating: 0
  },
  {
    id: 6,
    name: 'Smart Water Bottle',
    category: 'Accessories',
    brand: 'LifeStyle',
    price: 25.00,
    image: '🥤',
    description: 'A reusable bottle for your daily hydration.',
    reason: 'Picked for you based on your taste',
    rating: 0
  }
]

function App() {
  const [products, setProducts] = useState(initialProducts)

  const [showLogin, setShowLogin] = useState(false)
  const [showSignup, setShowSignup] = useState(false)
  const [showHelp, setShowHelp] = useState(false)
  const [showAdmin, setShowAdmin] = useState(false)

  const [selectedProduct, setSelectedProduct] = useState(null)
  const [search, setSearch] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('All')
  const [brandFilter, setBrandFilter] = useState('All')
  const [minPrice, setMinPrice] = useState('')
  const [maxPrice, setMaxPrice] = useState('')
  const [helpCategory, setHelpCategory] = useState('All')
  const [helpBrand, setHelpBrand] = useState('All')
  const [helpBudget, setHelpBudget] = useState('100')
  const [helpResults, setHelpResults] = useState([])
  const [notice, setNotice] = useState('')

  const categories = ['All', ...new Set(products.map(product => product.category))]
  const brands = ['All', ...new Set(products.map(product => product.brand))]

  const filteredProducts = products.filter(product => {
    const matchesSearch =
      product.name.toLowerCase().includes(search.toLowerCase()) ||
      product.brand.toLowerCase().includes(search.toLowerCase())

    const matchesCategory =
      categoryFilter === 'All' || product.category === categoryFilter

    const matchesBrand =
      brandFilter === 'All' || product.brand === brandFilter

    const matchesMin =
      minPrice === '' || product.price >= Number(minPrice)

    const matchesMax =
      maxPrice === '' || product.price <= Number(maxPrice)

    return matchesSearch && matchesCategory && matchesBrand && matchesMin && matchesMax
  })

  function openProduct(product) {
    setSelectedProduct(product)
    setNotice('')
  }

  function updateRating(rating) {
    const updatedProducts = products.map(product =>
      product.id === selectedProduct.id
        ? { ...product, rating }
        : product
    )

    setProducts(updatedProducts)
    setSelectedProduct({
      ...selectedProduct,
      rating
    })
  }

  function findProducts(event) {
  event.preventDefault()

  const results = products.filter(product => {
    const matchesCategory =
      helpCategory === 'All' || product.category === helpCategory

    const matchesBrand =
      helpBrand === 'All' || product.brand === helpBrand

    return matchesCategory && matchesBrand && product.price <= Number(helpBudget)
  })

  setHelpResults(results)
  setNotice(results.length === 0 ? 'no-help-results' : '')
}
  function addProduct(event) {
    event.preventDefault()

    const form = event.currentTarget
    const formData = new FormData(form)

    const newProduct = {
      id: Date.now(),
      name: formData.get('name').trim(),
      category: formData.get('category'),
      brand: formData.get('brand').trim(),
      price: Number(formData.get('price')),
      image: formData.get('image') || '🛍️',
      description: formData.get('description').trim(),
      reason: 'New product added to RecoMart',
      rating: 0
    }

    if (!newProduct.name || !newProduct.brand || !newProduct.description || newProduct.price <= 0) {
      setNotice('Please enter valid product information.')
      return
    }

    setProducts([...products, newProduct])
    setNotice('Product added successfully!')

    form.reset()
  }

  function closeAllModals() {
    setShowLogin(false)
    setShowSignup(false)
    setShowHelp(false)
    setShowAdmin(false)
    setSelectedProduct(null)
    setNotice('')
  }

  return (
    <>
      {selectedProduct && (
        <div className="modal-overlay" onClick={closeAllModals}>
          <div className="login-modal details-modal" onClick={event => event.stopPropagation()}>
            <button className="close-btn" onClick={() => setSelectedProduct(null)}>×</button>

            <div className="details-image">{selectedProduct.image}</div>
            <p className="eyebrow">PRODUCT DETAILS</p>
            <h2>{selectedProduct.name}</h2>
            <p className="category">{selectedProduct.category} · {selectedProduct.brand}</p>
            <h3 className="details-price">${selectedProduct.price.toFixed(2)}</h3>
            <p className="details-description">{selectedProduct.description}</p>

            <div className="rating-section">
              <h3>Rate this product</h3>
              <div className="rating-stars">
                {[1, 2, 3, 4, 5].map(star => (
                  <button
                    key={star}
                    onClick={() => updateRating(star)}
                    style={{
                      color: star <= selectedProduct.rating ? '#f1c40f' : '#ccc'
                    }}
                  >
                    ★
                  </button>
                ))}
              </div>
              <p>
                {selectedProduct.rating
                  ? `Your rating: ${selectedProduct.rating} / 5`
                  : 'Select your rating'}
              </p>
            </div>

            <button className="submit-btn" onClick={() => setSelectedProduct(null)}>
              Back to Products
            </button>
          </div>
        </div>
      )}

      {showSignup && (
        <div className="modal-overlay" onClick={closeAllModals}>
          <div className="login-modal" onClick={event => event.stopPropagation()}>
            <button className="close-btn" onClick={() => setShowSignup(false)}>×</button>

            <h2>Create Account</h2>
            <p>Join RecoMart and discover products you'll love.</p>

            <form onSubmit={event => {
              event.preventDefault()
              const password = event.currentTarget.password.value
              const confirmPassword = event.currentTarget.confirmPassword.value

              if (password !== confirmPassword) {
                setNotice('Passwords do not match.')
                return
              }

              setNotice('Account created successfully! This is a demo.')
            }}>
              <label>Full Name</label>
              <input name="fullName" type="text" placeholder="Enter your name" required />

              <label>Email Address</label>
              <input name="email" type="email" placeholder="Enter your email" required />

              <label>Password</label>
              <input name="password" type="password" placeholder="Create a password" required />

              <label>Confirm Password</label>
              <input name="confirmPassword" type="password" placeholder="Confirm your password" required />

              <button type="submit" className="submit-btn">Create Account</button>
            </form>

            {notice && <p className="notice">{notice}</p>}

            <p className="signup-text">
              Already have an account?{' '}
              <button className="signup-link" onClick={() => {
                setShowSignup(false)
                setShowLogin(true)
                setNotice('')
              }}>
                Sign In
              </button>
            </p>
          </div>
        </div>
      )}

      {showLogin && (
        <div className="modal-overlay" onClick={closeAllModals}>
          <div className="login-modal" onClick={event => event.stopPropagation()}>
            <button className="close-btn" onClick={() => setShowLogin(false)}>×</button>

            <h2>Welcome Back!</h2>
            <p>Sign in to discover products picked for you.</p>

            <form onSubmit={event => {
              event.preventDefault()
              setNotice('Login successful! This is a demo.')
            }}>
              <label>Email Address</label>
              <input type="email" placeholder="Enter your email" required />

              <label>Password</label>
              <input type="password" placeholder="Enter your password" required />

              <button type="submit" className="submit-btn">Sign In</button>
            </form>

            {notice && <p className="notice">{notice}</p>}

            <p className="signup-text">
              Don't have an account?{' '}
              <button className="signup-link" onClick={() => {
                setShowLogin(false)
                setShowSignup(true)
                setNotice('')
              }}>
                Sign Up
              </button>
            </p>
          </div>
        </div>
      )}

      {showHelp && (
        <div className="modal-overlay" onClick={closeAllModals}>
          <div className="login-modal help-modal" onClick={event => event.stopPropagation()}>
            <button className="close-btn" onClick={() => setShowHelp(false)}>×</button>

            <p className="eyebrow">PERSONAL SHOPPING ASSISTANT</p>
            <h2>Help Me Choose</h2>
            <p>Tell us what you are looking for and we will find matching products.</p>

            <form onSubmit={findProducts}>
              <label>Category</label>
              <select value={helpCategory} onChange={event => setHelpCategory(event.target.value)}>
                {categories.map(category => <option key={category}>{category}</option>)}
              </select>

              <label>Brand</label>
              <select value={helpBrand} onChange={event => setHelpBrand(event.target.value)}>
                {brands.map(brand => <option key={brand}>{brand}</option>)}
              </select>

              <label>Maximum Budget ($)</label>
              <input
                type="number"
                min="1"
                value={helpBudget}
                onChange={event => setHelpBudget(event.target.value)}
                required
              />

              <button className="submit-btn" type="submit">Find Products</button>
            </form>

            {helpResults.length > 0 && (
              <div className="help-results">
                <h3>Recommended for you</h3>
                {helpResults.map(product => (
                  <button className="help-result-item" key={product.id} onClick={() => {
                    setShowHelp(false)
                    openProduct(product)
                  }}>
                    <span>{product.image}</span>
                    <span>{product.name}</span>
                    <strong>${product.price.toFixed(2)}</strong>
                  </button>
                ))}
              </div>
            )}

            {helpResults.length === 0 && notice === 'no-help-results' && (
              <p className="notice">No matching products found. Try changing your filters.</p>
            )}
          </div>
        </div>
      )}

      {showAdmin && (
        <div className="modal-overlay" onClick={closeAllModals}>
          <div className="login-modal admin-modal" onClick={event => event.stopPropagation()}>
            <button className="close-btn" onClick={() => {
              setShowAdmin(false)
              setNotice('')
            }}>×</button>

            <p className="eyebrow">ADMIN PANEL</p>
            <h2>Add New Product</h2>
            <p>Enter product information to add it to the store.</p>

            <form onSubmit={addProduct}>
              <label>Product Name</label>
              <input name="name" type="text" placeholder="Product name" required />

              <label>Category</label>
              <select name="category" required>
                <option value="Kitchen">Kitchen</option>
                <option value="Grocery">Grocery</option>
                <option value="Beverages">Beverages</option>
                <option value="Electronics">Electronics</option>
                <option value="Accessories">Accessories</option>
              </select>

              <label>Brand</label>
              <input name="brand" type="text" placeholder="Brand name" required />

              <label>Price ($)</label>
              <input name="price" type="number" min="0.01" step="0.01" placeholder="Product price" required />

              <label>Product Emoji</label>
              <input name="image" type="text" placeholder="Example: 🎁" />

              <label>Description</label>
              <textarea name="description" placeholder="Product description" required />

              <button type="submit" className="submit-btn">Add Product</button>
            </form>

            {notice && <p className="notice">{notice}</p>}
          </div>
        </div>
      )}

      <div className="app">
        <nav className="navbar">
          <a className="brand-logo" href="#home">Reco<span>Mart</span></a>

          <div className="nav-links">
            <a href="#home">Home</a>
            <a href="#products">Products</a>
            <a href="#recommendations">For You</a>
            <button className="nav-action" onClick={() => {
              setShowHelp(true)
              setHelpResults([])
              setNotice('')
            }}>
              Help Me Choose
            </button>
            <button className="nav-action" onClick={() => {
              setShowAdmin(true)
              setNotice('')
            }}>
              Admin
            </button>
          </div>

          <button className="login-btn" onClick={() => {
            setShowLogin(true)
            setNotice('')
          }}>
            Sign In
          </button>
        </nav>

        <main>
          <section className="hero" id="home">
            <div>
              <p className="eyebrow">SMART SHOPPING EXPERIENCE</p>
              <h1>Discover products<br />you'll love.</h1>
              <p className="hero-text">
                Personalized recommendations based on your interests and taste.
              </p>
              <a href="#products" className="shop-btn">Explore Products</a>
            </div>

            <div className="hero-card">
              <span>✨</span>
              <h3>Your next favorite<br />product is waiting.</h3>
              <p>Discover something new today.</p>
            </div>
          </section>

          <section className="products" id="products">
            <div className="section-heading">
              <div>
                <p className="eyebrow">EXPLORE OUR STORE</p>
                <h2>Find Your Products</h2>
              </div>
              <span>{filteredProducts.length} products found</span>
            </div>

            <div className="filters-panel">
              <input
                type="search"
                placeholder="Search products or brands..."
                value={search}
                onChange={event => setSearch(event.target.value)}
              />

              <select value={categoryFilter} onChange={event => setCategoryFilter(event.target.value)}>
                {categories.map(category => <option key={category}>{category}</option>)}
              </select>

              <select value={brandFilter} onChange={event => setBrandFilter(event.target.value)}>
                {brands.map(brand => <option key={brand}>{brand}</option>)}
              </select>

              <input
                type="number"
                min="0"
                placeholder="Min price"
                value={minPrice}
                onChange={event => setMinPrice(event.target.value)}
              />

              <input
                type="number"
                min="0"
                placeholder="Max price"
                value={maxPrice}
                onChange={event => setMaxPrice(event.target.value)}
              />

              <button className="clear-btn" onClick={() => {
                setSearch('')
                setCategoryFilter('All')
                setBrandFilter('All')
                setMinPrice('')
                setMaxPrice('')
              }}>
                Clear Filters
              </button>
            </div>

            {filteredProducts.length > 0 ? (
              <div className="product-grid">
                {filteredProducts.map(product => (
                  <div className="product-card" key={product.id}>
                    <div className="product-image">{product.image}</div>
                    <p className="category">{product.category} · {product.brand}</p>
                    <h3>{product.name}</h3>
                    <p className="reason">{product.reason}</p>
                    {product.rating > 0 && (
                      <p className="product-rating">★ {product.rating} / 5</p>
                    )}
                    <div className="product-bottom">
                      <strong>${product.price.toFixed(2)}</strong>
                      <button onClick={() => openProduct(product)}>View Item</button>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state">
                <span>🔎</span>
                <h3>No products found</h3>
                <p>Try changing your search or filters.</p>
              </div>
            )}
          </section>

          <section className="recommendations-section" id="recommendations">
            <div className="section-heading">
              <div>
                <p className="eyebrow">PERSONALIZED FOR YOU</p>
                <h2>Recommended Products</h2>
              </div>
              <span>Picked based on your taste</span>
            </div>

            <div className="recommendation-grid">
              {products.slice(0, 3).map(product => (
                <div className="recommendation-card" key={product.id}>
                  <div className="recommendation-icon">{product.image}</div>
                  <div>
                    <p className="category">{product.category}</p>
                    <h3>{product.name}</h3>
                    <p className="reason">{product.reason}</p>
                    <strong>${product.price.toFixed(2)}</strong>
                    <button onClick={() => openProduct(product)}>View Recommendation</button>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="help-banner">
            <div>
              <p className="eyebrow">NEED A LITTLE HELP?</p>
              <h2>Not sure what to buy?</h2>
              <p>Tell us your budget and preferences. We will help you find a match.</p>
            </div>
            <button className="shop-btn" onClick={() => {
              setShowHelp(true)
              setHelpResults([])
              setNotice('')
            }}>
              Help Me Choose
            </button>
          </section>

          <footer className="footer">
            <h2>Reco<span>Mart</span></h2>
            <p>Your smart shopping experience.</p>
            <p>Recommendation & Cloud Project · Demo with Fake Data</p>
          </footer>
        </main>
      </div>
    </>
  )
}

export default App
