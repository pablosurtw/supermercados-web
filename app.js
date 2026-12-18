// CONFIGURACIÓN
const supermarkets = [
    { id: 'aura', name: 'LA ANONIMA', logo: 'logos/La Anonima.svg', theme: 'aura', color: '#10b981' },
    { id: 'zenith', name: 'CARREFOUR', logo: 'logos/carre.png', theme: 'zenith', color: '#0ea5e9' },
    { id: 'terra', name: 'CHANGO MAS', logo: 'logos/changomas-2011-seeklogo.png', theme: 'terra', color: '#f59e0b' },
    { id: 'lumina', name: 'VEA', logo: 'logos/super-vea-seeklogo.png', theme: 'lumina', color: '#d946ef' },
    { id: 'maxiconsumo', name: 'MAXICONSUMO', logo: 'logos/maxiconsumo.png', theme: 'maxiconsumo', color: '#ed1c24' }
];

const FALLBACK_IMAGE = 'https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=400&q=80';
const PAGE_SIZE = 24;
const CART_STORAGE_KEY = 'superprecios_lista_v1';

let products = [];
let productsById = new Map();
let categoryCache = new Map();
let fullCatalogLoaded = false;
let fullCatalogPromise = null;
let latestScrapingDate = '';
let currentCategory = 'all';
let currentMarket = 'all';
let searchQuery = '';
let sortType = 'none';
let visibleLimit = PAGE_SIZE;
let priceChart = null;
let cartIds = loadCartFromStorage();

// HELPERS
function escapeHtml(str) {
    return String(str ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function formatPrice(value) {
    const num = Number(value) || 0;
    return '$' + num.toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatDateAR(isoDate) {
    if (!isoDate) return '';
    const parts = isoDate.split('-');
    return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : isoDate;
}

function isSinTaccProduct(p) {
    if (Array.isArray(p.tags) && p.tags.includes('sintacc')) return true;
    const nl = (p.name || '').toLowerCase();
    return nl.includes('sin tacc') || nl.includes('s/tacc') || nl.includes('s. tacc') || nl.includes('s tacc');
}

function getFallbackImgAttr(p) {
    const remote = p.image_url ? escapeHtml(p.image_url) : '';
    if (remote && remote !== p.image) {
        return `onerror="this.onerror=function(){this.src='${FALLBACK_IMAGE}'};this.src='${remote}'"`;
    }
    return `onerror="this.onerror=null;this.src='${FALLBACK_IMAGE}'"`;
}

function indexProducts(list) {
    list.forEach(p => {
        if (p && p.id != null) productsById.set(p.id, p);
    });
}

function loadCartFromStorage() {
    try {
        const raw = localStorage.getItem(CART_STORAGE_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed : [];
    } catch {
        return [];
    }
}

function saveCartToStorage() {
    try {
        localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(cartIds));
    } catch {
        // Ignore storage quota errors
    }
}

// CALCULAR LA FECHA MÁS RECIENTE
function calculateLatestScrapingDate(list) {
    let maxDate = latestScrapingDate || '';
    list.forEach(p => {
        if (p.history) {
            p.history.forEach(h => {
                if (h.date > maxDate) maxDate = h.date;
            });
        }
    });
    latestScrapingDate = maxDate;
}

function updateLastUpdateBadge(dateStr) {
    if (!dateStr) return;
    const formattedDate = formatDateAR(dateStr);
    const badge = document.getElementById('last-update-badge');
    if (badge) {
        badge.innerHTML = `
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#10b981" stroke-width="2.5" style="margin-right: 0.25rem;">
                <circle cx="12" cy="12" r="10"></circle>
                <polyline points="12 6 12 12 16 14"></polyline>
            </svg>
            Precios Actualizados: ${escapeHtml(formattedDate)}
        `;
    }
}

// OBTENER HISTORIAL REAL
function getPriceHistory(productId) {
    const product = productsById.get(productId);
    if (!product) return [];

    if (product.history && product.history.length > 0) {
        const mapped = product.history.map(item => ({
            date: formatDateAR(item.date),
            price: parseFloat(item.price)
        }));

        const lastEntry = product.history[product.history.length - 1];
        if (latestScrapingDate && lastEntry.date < latestScrapingDate) {
            mapped.push({
                date: formatDateAR(latestScrapingDate),
                price: parseFloat(product.price)
            });
        }
        return mapped;
    }

    const today = new Date();
    return [{
        date: `${today.getDate()}/${today.getMonth() + 1}/${today.getFullYear()}`,
        price: product.price
    }];
}

// CARGA RÁPIDA EN 2 ETAPAS (meta.json instantáneo + products.json en segundo plano)
async function ensureFullCatalog() {
    if (fullCatalogLoaded) return products;
    if (fullCatalogPromise) return fullCatalogPromise;

    fullCatalogPromise = fetch('products.json')
        .then(res => {
            if (!res.ok) throw new Error('No se pudo cargar products.json');
            return res.json();
        })
        .then(data => {
            products = data;
            fullCatalogLoaded = true;
            indexProducts(products);
            calculateLatestScrapingDate(products);
            updateLastUpdateBadge(latestScrapingDate);
            renderCart();
            return products;
        });

    return fullCatalogPromise;
}

async function fetchCategoryChunk(cat) {
    if (fullCatalogLoaded) return products;
    const safeCat = cat === 'pañales' ? 'panales' : cat;
    if (categoryCache.has(safeCat)) return categoryCache.get(safeCat);

    const res = await fetch(`data/categories/${encodeURIComponent(safeCat)}.json`);
    if (!res.ok) return ensureFullCatalog();
    const items = await res.json();
    categoryCache.set(safeCat, items);
    indexProducts(items);
    return items;
}

async function loadInitialData() {
    const loader = document.getElementById('loader');
    const productList = document.getElementById('product-list');

    try {
        // 1. Carga inmediata de metadatos y ofertas (~2 KB)
        const metaRes = await fetch('data/meta.json');
        if (metaRes.ok) {
            const meta = await metaRes.json();
            latestScrapingDate = meta.lastUpdate || '';
            updateLastUpdateBadge(latestScrapingDate);
            if (Array.isArray(meta.offers) && meta.offers.length > 0) {
                indexProducts(meta.offers);
                renderOffers(meta.offers);
            }
        }

        // 2. Carga del catálogo completo en segundo plano
        await ensureFullCatalog();
        if (!document.getElementById('offer-list')?.children.length) {
            updateDynamicOffers();
        }
        renderProducts();
    } catch (error) {
        console.error('Error cargando datos:', error);
        const isFileProtocol = window.location.protocol === 'file:';
        const hint = isFileProtocol
            ? `<div style="grid-column:1/-1;text-align:center;padding:3rem;" class="glass">
                <h3 style="margin-bottom:0.75rem;">Abrí la web usando el servidor local</h3>
                <p style="color:var(--text-muted);">Hacé doble clic en <code>iniciar_web.bat</code> para ver la página localmente sin bloqueos del navegador.</p>
               </div>`
            : `<p class="error">Error al cargar productos. Por favor, reintenta.</p>`;
        if (productList) productList.innerHTML = hint;
        const offerList = document.getElementById('offer-list');
        if (offerList && isFileProtocol) offerList.innerHTML = hint;
    } finally {
        if (loader) loader.style.display = 'none';
    }
}

// OFERTAS DINÁMICAS
function renderOffers(offers) {
    const offerList = document.getElementById('offer-list');
    if (!offerList || !offers.length) return;

    offerList.innerHTML = offers.slice(0, 4).map((prod, idx) => {
        const market = supermarkets.find(m => m.id === prod.market);
        const badgeLabel = idx < 3 ? '¡MEJOR PRECIO!' : 'OFERTA DESTACADA';
        return `
        <div class="offer-card" onclick="openProductDetail(${prod.id})">
            <div class="offer-badge">${badgeLabel}</div>
            <div class="offer-img-wrapper">
                <img src="${escapeHtml(prod.image)}" alt="${escapeHtml(prod.name)}" ${getFallbackImgAttr(prod)}>
            </div>
            <div class="offer-overlay">
                <div style="display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.5rem;">
                    <img src="${escapeHtml(market?.logo || 'logos/carre.png')}" style="height: 15px; filter: brightness(0) invert(1);">
                    <span style="color: var(--primary); font-weight: bold; font-size: 0.7rem; text-transform: uppercase;">${escapeHtml(market?.name || prod.market)}</span>
                </div>
                <h3>${escapeHtml(prod.name)}</h3>
                <p class="product-price" style="color: white; font-size: 1.8rem;">${formatPrice(prod.price)}</p>
            </div>
        </div>
    `;
    }).join('');
}

function updateDynamicOffers() {
    if (products.length === 0) return;
    const validProducts = products.filter(p => p.price > 0 && p.image && !p.image.includes('via.placeholder'));
    const sourcePool = validProducts.length >= 4 ? validProducts : products;

    const dynamicOffers = [];
    const usedIds = new Set();
    const categoriesToHighlight = ['aceite', 'leches', 'carnes', 'arroz', 'harinas', 'aguas', 'gaseosas', 'limpieza', 'snacks', 'cervezas', 'cereales', 'cafes']
        .sort(() => 0.5 - Math.random());

    for (const cat of categoriesToHighlight) {
        if (dynamicOffers.length >= 4) break;
        const catProds = sourcePool.filter(p => p.category === cat).sort((a, b) => a.price - b.price);
        if (catProds.length > 0) {
            const topDeals = catProds.slice(0, 3);
            const randomDeal = topDeals[Math.floor(Math.random() * topDeals.length)];
            if (!usedIds.has(randomDeal.id)) {
                dynamicOffers.push(randomDeal);
                usedIds.add(randomDeal.id);
            }
        }
    }
    renderOffers(dynamicOffers);
}

// FILTRADO Y RENDERIZADO CON PAGINACIÓN
function getFilteredProducts(sourceList) {
    const queryLower = searchQuery.trim().toLowerCase();
    const filtered = sourceList.filter(p => {
        const matchCat = currentCategory === 'all' || p.category === currentCategory;
        let matchMarket = currentMarket === 'all' || p.market === currentMarket;
        if (currentMarket === 'sintacc') {
            matchMarket = isSinTaccProduct(p);
        }
        const matchSearch = !queryLower || (p.name || '').toLowerCase().includes(queryLower);
        return matchCat && matchMarket && matchSearch;
    });

    if (sortType === 'low') filtered.sort((a, b) => a.price - b.price);
    else if (sortType === 'high') filtered.sort((a, b) => b.price - a.price);
    else if (sortType === 'name') filtered.sort((a, b) => a.name.localeCompare(b.name));

    return filtered;
}

async function renderProducts() {
    const productList = document.getElementById('product-list');
    const metaBox = document.getElementById('results-meta');
    const loadMoreBox = document.getElementById('load-more-container');
    if (!productList) return;

    let sourceList = products;
    if (!fullCatalogLoaded) {
        if (currentCategory !== 'all') {
            sourceList = await fetchCategoryChunk(currentCategory);
        } else if (currentMarket === 'sintacc') {
            sourceList = await fetchCategoryChunk('sintacc');
        } else {
            await ensureFullCatalog();
            sourceList = products;
        }
    }

    const filtered = getFilteredProducts(sourceList);

    if (filtered.length === 0) {
        if (metaBox) metaBox.textContent = '';
        if (loadMoreBox) loadMoreBox.innerHTML = '';
        productList.innerHTML = `<div style="grid-column: 1/-1; text-align: center; padding: 4rem;">
            <p style="color: var(--text-muted); font-size: 1.2rem;">No encontramos lo que buscas con esos filtros.</p>
        </div>`;
        return;
    }

    const slice = filtered.slice(0, visibleLimit);
    if (metaBox) {
        metaBox.textContent = `Mostrando ${slice.length} de ${filtered.length} productos`;
    }

    productList.innerHTML = slice.map((p, index) => {
        const market = supermarkets.find(m => m.id === p.market);
        const sinTaccBadge = isSinTaccProduct(p) ? '<div class="sintacc-badge">SIN TACC</div>' : '';
        const inCart = cartIds.includes(p.id);

        return `
        <div class="product-card animate-up" style="animation-delay: ${Math.min((index % PAGE_SIZE) * 0.03, 0.5)}s">
            <div class="product-img-container" onclick="openProductDetail(${p.id})">
                ${sinTaccBadge}
                <img src="${escapeHtml(p.image)}" alt="${escapeHtml(p.name)}" class="product-image" loading="lazy" ${getFallbackImgAttr(p)}>
            </div>
            <div class="product-info">
                <div class="market-badge-container">
                    <img src="${escapeHtml(market?.logo || '')}" alt="${escapeHtml(market?.name || p.market)}" class="market-mini-logo">
                </div>
                <h3 class="product-name">${escapeHtml(p.name)}</h3>
                <p class="product-price">${formatPrice(p.price)}</p>
                <div class="product-actions">
                    <button class="btn-icon" onclick="openProductDetail(${p.id})" title="Comparar precios" style="flex: 1;">
                        <svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"></path></svg>
                        <span>Comparar</span>
                    </button>
                    <button class="btn-add-cart ${inCart ? 'in-cart' : ''}" onclick="toggleCartItem(${p.id})" title="${inCart ? 'Quitar de mi lista' : 'Agregar a mi lista'}">
                        ${inCart ? '✓' : '+'}
                    </button>
                </div>
            </div>
        </div>
    `;
    }).join('');

    if (loadMoreBox) {
        const remaining = filtered.length - slice.length;
        if (remaining > 0) {
            loadMoreBox.innerHTML = `<button class="load-more-btn glass" id="btn-load-more">Mostrar más (${remaining} restantes)</button>`;
            document.getElementById('btn-load-more')?.addEventListener('click', () => {
                visibleLimit += PAGE_SIZE;
                renderProducts();
            });
        } else {
            loadMoreBox.innerHTML = '';
        }
    }
}

// ALGORITMO DE COINCIDENCIA ENTRE SUPERMERCADOS (reutilizado en Modal y Changuito)
function findComparisons(product) {
    const words = (product.name || '')
        .toLowerCase()
        .replace(/[.,/#!$%^&*;:{}=\-_`~()]/g, '')
        .split(' ')
        .filter(w => w.length > 2);

    const tail1 = (product.name || '').slice(-5).toLowerCase();

    return supermarkets.map(m => {
        if (m.id === product.market) {
            return { supermarket: m, product, isOriginal: true };
        }
        const candidates = products.filter(p => p.market === m.id && p.category === product.category);
        let bestMatch = null;
        let highestScore = 0;

        candidates.forEach(cand => {
            const candName = (cand.name || '').toLowerCase();
            let score = 0;
            words.forEach(word => {
                if (candName.includes(word)) score++;
            });
            if (tail1 && candName.slice(-5) === tail1) score += 2;
            if (score > highestScore) {
                highestScore = score;
                bestMatch = cand;
            }
        });

        return { supermarket: m, product: highestScore >= 1 ? bestMatch : null, isOriginal: false };
    });
}

// MODAL DE DETALLE Y COMPARACIÓN
async function openProductDetail(productId) {
    let product = productsById.get(productId);
    if (!fullCatalogLoaded) {
        await ensureFullCatalog();
        product = productsById.get(productId) || product;
    }
    if (!product) return;

    const modal = document.getElementById('product-modal');
    const modalBody = document.getElementById('modal-body');

    const comparisons = findComparisons(product);
    const validComparisons = comparisons.filter(c => c.product);
    const cheapestPrice = validComparisons.length > 0
        ? Math.min(...validComparisons.map(c => c.product.price))
        : 0;

    const sinTaccBadge = isSinTaccProduct(product)
        ? '<div class="sintacc-badge" style="top: 20px; right: 20px; font-size: 0.9rem; padding: 0.5rem 1rem;">✨ SIN TACC</div>'
        : '';
    const marketObj = supermarkets.find(m => m.id === product.market);
    const inCart = cartIds.includes(product.id);

    modalBody.innerHTML = `
        <div class="product-detail-hero">
            <div class="modal-product-img-container">
                ${sinTaccBadge}
                <img src="${escapeHtml(product.image)}" alt="${escapeHtml(product.name)}" class="modal-product-img" ${getFallbackImgAttr(product)}>
            </div>
            <div>
                <div class="market-badge-container">
                    <img src="${escapeHtml(marketObj?.logo || '')}" class="market-mini-logo" style="height: 30px;">
                </div>
                <h2 style="font-size: 2.2rem; margin: 1rem 0; line-height: 1.2;">${escapeHtml(product.name)}</h2>
                <div style="margin-bottom: 1.5rem;">
                    <span style="font-size: 3rem; font-weight: 800; color: var(--primary);">${formatPrice(product.price)}</span>
                </div>
                <p style="color: var(--text-muted); margin-bottom: 1.5rem; font-size: 1.05rem;">Comparamos automáticamente este producto con opciones similares en otros supermercados para garantizarte el mejor ahorro.</p>
                <button class="btn-icon ${inCart ? 'in-cart' : ''}" onclick="toggleCartItem(${product.id}); openProductDetail(${product.id});">
                    <span>${inCart ? '✓ En Mi Lista (Quitar)' : '+ Agregar a Mi Lista'}</span>
                </button>
            </div>
        </div>
        
        <div class="price-history-section">
            <h3 style="font-size: 1.3rem; margin-bottom: 0.5rem; display: flex; align-items: center; gap: 0.5rem;">
                <svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"></path></svg>
                Historial de Precios
            </h3>
            <p style="color: var(--text-muted); font-size: 0.85rem;">Evolución del precio real del producto.</p>
            <div class="chart-container">
                <canvas id="priceHistoryChart"></canvas>
            </div>
        </div>
        
        <div class="comparison-section">
            <h3 class="section-title" style="font-size: 1.5rem; text-align: left; margin: 2rem 0 1rem;">Comparativa de Precios</h3>
            <div class="comparison-grid">
                ${comparisons.map(c => `
                    <div class="compare-card glass ${c.product ? 'available' : ''} ${c.product && !c.isOriginal ? 'clickable' : ''} ${c.product && c.product.price === cheapestPrice ? 'cheapest' : ''} ${c.isOriginal ? 'original-source' : ''}" 
                         ${c.product && !c.isOriginal ? `onclick="openProductDetail(${c.product.id})"` : ''}>
                        <div class="compare-header">
                            <img src="${escapeHtml(c.supermarket.logo)}" class="compare-market-logo" style="height: 30px; object-fit: contain; margin-bottom: 1rem;">
                        </div>
                        ${c.product ? `
                            <div class="compare-info">
                                <p style="font-size: 0.85rem; color: var(--text-muted); height: 3.6rem; line-height: 1.4; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; margin-bottom: 0.5rem;" title="${escapeHtml(c.product.name)}">${escapeHtml(c.product.name)}</p>
                                <p style="font-size: 1.3rem; font-weight: 700; margin: 0.5rem 0;">${formatPrice(c.product.price)}</p>
                                ${c.product.price === cheapestPrice && !c.isOriginal ? '<span class="saving-badge">¡MÁS BARATO!</span>' : ''}
                                ${c.isOriginal ? '<span style="font-size: 0.7rem; color: var(--primary); font-weight: 800; display: block; margin-top: 1rem;">TU PRODUCTO</span>' : ''}
                                ${c.product && !c.isOriginal ? '<p style="font-size: 0.65rem; color: var(--primary); margin-top: 0.5rem; font-weight: 600;">Click para ver detalle</p>' : ''}
                            </div>
                        ` : `
                            <p style="color: var(--text-muted); font-size: 0.9rem; font-style: italic;">No disponible</p>
                        `}
                    </div>
                `).join('')}
            </div>
        </div>
    `;

    modal.style.display = 'flex';
    setTimeout(() => renderPriceHistoryChart(productId), 100);
}

function renderPriceHistoryChart(productId) {
    const ctx = document.getElementById('priceHistoryChart');
    if (!ctx) return;

    const history = getPriceHistory(productId);
    if (priceChart) priceChart.destroy();

    priceChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: history.map(h => h.date),
            datasets: [{
                label: 'Precio ($)',
                data: history.map(h => h.price),
                borderColor: '#6366f1',
                backgroundColor: 'rgba(99, 102, 241, 0.1)',
                borderWidth: 3,
                fill: true,
                tension: 0.4,
                pointRadius: 4,
                pointBackgroundColor: '#6366f1'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    mode: 'index',
                    intersect: false,
                    backgroundColor: 'rgba(30, 41, 59, 0.9)',
                    titleColor: '#fff',
                    bodyColor: '#fff',
                    borderColor: 'rgba(255, 255, 255, 0.1)',
                    borderWidth: 1,
                    displayColors: false,
                    callbacks: {
                        label: context => 'Precio: ' + formatPrice(context.parsed.y)
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: false,
                    grid: { color: 'rgba(255, 255, 255, 0.05)' },
                    ticks: { color: '#94a3b8' }
                },
                x: {
                    grid: { display: false },
                    ticks: { color: '#94a3b8' }
                }
            }
        }
    });
}

// MI LISTA DE COMPRAS (CHANGUITO)
function toggleCartItem(productId) {
    const idx = cartIds.indexOf(productId);
    if (idx === -1) cartIds.push(productId);
    else cartIds.splice(idx, 1);

    saveCartToStorage();
    renderCart();
    renderProducts();
}

function clearCart() {
    cartIds = [];
    saveCartToStorage();
    renderCart();
    renderProducts();
}

function renderCart() {
    const countEl = document.getElementById('cart-count');
    const itemsBox = document.getElementById('cart-items');
    const footerBox = document.getElementById('cart-footer');

    const validItems = cartIds.map(id => productsById.get(id)).filter(Boolean);
    if (countEl) countEl.textContent = String(validItems.length);
    if (!itemsBox || !footerBox) return;

    if (validItems.length === 0) {
        itemsBox.innerHTML = `<p style="color: var(--text-muted); text-align: center; padding: 3rem 1rem;">Tu lista está vacía. Tocá <strong>+</strong> en cualquier producto para armar tu compra y comparar totales.</p>`;
        footerBox.innerHTML = '';
        return;
    }

    itemsBox.innerHTML = validItems.map(p => {
        const market = supermarkets.find(m => m.id === p.market);
        return `
        <div class="cart-item">
            <img src="${escapeHtml(p.image)}" alt="${escapeHtml(p.name)}" ${getFallbackImgAttr(p)}>
            <div class="cart-item-info">
                <h4>${escapeHtml(p.name)}</h4>
                <small style="color:var(--text-muted);">${escapeHtml(market?.name || p.market)}</small>
                <p>${formatPrice(p.price)}</p>
            </div>
            <button class="remove-item" onclick="toggleCartItem(${p.id})" title="Quitar">&times;</button>
        </div>
    `;
    }).join('');

    const total = validItems.reduce((sum, p) => sum + Number(p.price || 0), 0);

    // Estimación comparativa por supermercado usando findComparisons
    let marketTotalsHtml = '';
    if (fullCatalogLoaded) {
        const marketTotals = supermarkets.map(m => {
            let sum = 0;
            let matched = 0;
            validItems.forEach(item => {
                const comps = findComparisons(item);
                const found = comps.find(c => c.supermarket.id === m.id && c.product);
                if (found) {
                    sum += Number(found.product.price || 0);
                    matched++;
                }
            });
            return { market: m, sum, matched };
        }).filter(x => x.matched === validItems.length).sort((a, b) => a.sum - b.sum);

        if (marketTotals.length > 0) {
            marketTotalsHtml = `
                <div class="cart-compare-box">
                    <p style="font-size:0.78rem; color:var(--text-muted); margin-bottom:0.4rem;">Total estimado en cada súper (productos equivalentes):</p>
                    ${marketTotals.map((mt, i) => `
                        <div class="cart-compare-row ${i === 0 ? 'best' : ''}">
                            <span>${escapeHtml(mt.market.name)}</span>
                            <strong>${formatPrice(mt.sum)}</strong>
                        </div>
                    `).join('')}
                </div>
            `;
        }
    }

    footerBox.innerHTML = `
        <div class="cart-summary">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.75rem;">
                <span style="color:var(--text-muted);">Total seleccionado (${validItems.length}):</span>
                <strong style="font-size:1.35rem; color:var(--primary);">${formatPrice(total)}</strong>
            </div>
            ${marketTotalsHtml}
            <button class="clear-cart-btn" onclick="clearCart()">Vaciar lista</button>
        </div>
    `;
}

// NAVEGACIÓN Y EVENTOS
function showHome() {
    currentCategory = 'all';
    currentMarket = 'all';
    visibleLimit = PAGE_SIZE;
    document.getElementById('hero').style.display = 'block';
    document.getElementById('offers-wrapper').style.display = 'block';
    document.getElementById('products').style.display = 'none';
    document.getElementById('nav-home').classList.add('active');
    document.getElementById('nav-supermarkets').classList.remove('active');
    document.body.classList.remove('searching');
    document.querySelectorAll('.cat-btn').forEach(b => b.classList.remove('active'));
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

function showSupermarkets() {
    document.getElementById('hero').style.display = 'none';
    document.getElementById('offers-wrapper').style.display = 'none';
    document.getElementById('products').style.display = 'block';
    document.getElementById('nav-home').classList.remove('active');
    document.getElementById('nav-supermarkets').classList.add('active');
    document.body.classList.add('searching');
    renderProducts();
}

document.addEventListener('DOMContentLoaded', () => {
    renderCart();

    document.getElementById('product-search')?.addEventListener('input', (e) => {
        searchQuery = e.target.value;
        visibleLimit = PAGE_SIZE;
        const productsTitle = document.getElementById('products-title');

        if (searchQuery.length > 0) {
            document.body.classList.add('searching');
            if (document.getElementById('nav-home').classList.contains('active')) {
                showSupermarkets();
            }
            if (productsTitle) productsTitle.innerText = `Resultados para "${searchQuery}"`;
        } else {
            document.body.classList.remove('searching');
            if (productsTitle) productsTitle.innerText = 'Nuestros Productos';
        }
        renderProducts();
    });

    document.getElementById('price-sort')?.addEventListener('change', (e) => {
        sortType = e.target.value;
        visibleLimit = PAGE_SIZE;
        renderProducts();
    });

    document.querySelectorAll('.cat-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            currentCategory = btn.dataset.cat;
            visibleLimit = PAGE_SIZE;
            document.querySelectorAll('.cat-btn').forEach(b => b.classList.toggle('active', b === btn));
            showSupermarkets();
        });
    });

    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            currentMarket = btn.dataset.filter;
            visibleLimit = PAGE_SIZE;
            document.querySelectorAll('.filter-btn').forEach(b => b.classList.toggle('active', b === btn));
            renderProducts();
        });
    });

    // Modal producto
    document.querySelector('#product-modal .close-modal')?.addEventListener('click', () => {
        document.getElementById('product-modal').style.display = 'none';
    });

    window.onclick = (event) => {
        const modal = document.getElementById('product-modal');
        if (event.target === modal) modal.style.display = 'none';
    };

    // Sidebar Changuito
    const cartSidebar = document.getElementById('cart-sidebar');
    document.getElementById('open-cart-btn')?.addEventListener('click', () => {
        cartSidebar?.classList.add('open');
        cartSidebar?.setAttribute('aria-hidden', 'false');
    });
    document.getElementById('close-cart-btn')?.addEventListener('click', () => {
        cartSidebar?.classList.remove('open');
        cartSidebar?.setAttribute('aria-hidden', 'true');
    });

    // Nav
    document.getElementById('nav-home')?.addEventListener('click', showHome);
    document.getElementById('nav-logo-home')?.addEventListener('click', showHome);
    document.getElementById('nav-supermarkets')?.addEventListener('click', showSupermarkets);
    document.getElementById('nav-contact')?.addEventListener('click', () => {
        document.querySelectorAll('.nav-links a').forEach(a => a.classList.remove('active'));
        document.getElementById('nav-contact').classList.add('active');
    });

    // Desplazamiento de categorías
    const categoryContainer = document.querySelector('.categories-container');
    document.getElementById('scroll-left')?.addEventListener('click', () => categoryContainer?.scrollBy({ left: -300, behavior: 'smooth' }));
    document.getElementById('scroll-right')?.addEventListener('click', () => categoryContainer?.scrollBy({ left: 300, behavior: 'smooth' }));

    loadInitialData().then(() => {
        const urlParams = new URLSearchParams(window.location.search);
        const query = urlParams.get('q');
        if (query) {
            const searchInput = document.getElementById('product-search');
            if (searchInput) {
                searchInput.value = query;
                searchQuery = query;
                showSupermarkets();
                const productsTitle = document.getElementById('products-title');
                if (productsTitle) productsTitle.innerText = `Resultados para "${query}"`;
                renderProducts();
            }
        }
    });
});
