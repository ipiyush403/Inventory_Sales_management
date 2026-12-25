/* GreenLeaf Grocers — Interactive Billing POS */
(function () {
  const products = window.POS_PRODUCTS || [];
  const currency = window.POS_CURRENCY || "₹";
  const byId = new Map(products.map((p) => [p.product_id, p]));
  const cart = new Map(); // product_id -> { product, qty }

  const searchInput = document.getElementById("pos-search");
  const categorySelect = document.getElementById("pos-category");
  const barcodeInput = document.getElementById("barcode-input");
  const barcodeMsg = document.getElementById("barcode-msg");
  const catalogTiles = document.querySelectorAll(".product-tile");
  const cartBody = document.getElementById("cart-body");
  const subtotalEl = document.getElementById("cart-subtotal");
  const discountInput = document.getElementById("discount-input");
  const discountAmtEl = document.getElementById("cart-discount-amt");
  const totalEl = document.getElementById("cart-total");
  const itemsCountEl = document.getElementById("cart-items-count");
  const cartJsonInput = document.getElementById("cart-json");
  const checkoutBtn = document.getElementById("checkout-btn");
  const clearBtn = document.getElementById("clear-cart-btn");
  const errorBox = document.getElementById("pos-error");

  function money(val) {
    return `${currency}${Number(val || 0).toLocaleString("en-IN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  }

  function showError(msg) {
    if (!errorBox) return;
    if (!msg) {
      errorBox.style.display = "none";
      errorBox.textContent = "";
      return;
    }
    errorBox.style.display = "block";
    errorBox.textContent = msg;
  }

  function setBarcodeStatus(msg, isError) {
    if (!barcodeMsg) return;
    barcodeMsg.textContent = msg || "";
    barcodeMsg.style.color = isError ? "#b91c1c" : "#15803d";
  }

  function filterCatalog() {
    const q = (searchInput?.value || "").trim().toLowerCase();
    const cat = (categorySelect?.value || "").trim();
    catalogTiles.forEach((tile) => {
      const name = (tile.dataset.name || "").toLowerCase();
      const sku = (tile.dataset.sku || "").toLowerCase();
      const tCat = tile.dataset.category || "";
      const matchQ = !q || name.includes(q) || sku.includes(q) || tCat.toLowerCase().includes(q);
      const matchCat = !cat || tCat === cat;
      tile.style.display = matchQ && matchCat ? "flex" : "none";
    });
  }

  function addToCart(productId, qtyToAdd = 1) {
    showError("");
    const product = byId.get(productId);
    if (!product) return;
    if (product.stock_qty <= 0) {
      showError(`'${product.name}' is currently out of stock.`);
      return;
    }
    const existing = cart.get(productId);
    const nextQty = (existing ? existing.qty : 0) + qtyToAdd;
    if (nextQty > product.stock_qty) {
      showError(
        `Only ${product.stock_qty} ${product.unit} of '${product.name}' available in stock.`
      );
      return;
    }
    cart.set(productId, { product, qty: nextQty });
    renderCart();
  }

  function updateQty(productId, rawVal) {
    showError("");
    const entry = cart.get(productId);
    if (!entry) return;
    const qty = parseInt(rawVal, 10);
    if (isNaN(qty) || qty <= 0) {
      cart.delete(productId);
      renderCart();
      return;
    }
    if (qty > entry.product.stock_qty) {
      showError(
        `Cannot exceed available stock (${entry.product.stock_qty}) for '${entry.product.name}'.`
      );
      entry.qty = entry.product.stock_qty;
    } else {
      entry.qty = qty;
    }
    renderCart();
  }

  function renderCart() {
    if (!cartBody) return;
    cartBody.innerHTML = "";
    let subtotal = 0;
    let totalUnits = 0;

    if (cart.size === 0) {
      cartBody.innerHTML =
        '<tr><td colspan="4" class="empty-state text-sm">No items yet. Click a product or scan a barcode/SKU.</td></tr>';
    } else {
      cart.forEach(({ product, qty }, pid) => {
        const lineTotal = product.unit_price * qty;
        subtotal += lineTotal;
        totalUnits += qty;
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td>
            <div style="font-weight:600;">${escapeHtml(product.name)}</div>
            <div class="text-soft text-sm">${money(product.unit_price)} · stock ${product.stock_qty}</div>
          </td>
          <td style="white-space:nowrap;">
            <input type="number" min="1" max="${product.stock_qty}" value="${qty}"
              class="cart-qty-input" data-pid="${pid}" aria-label="Quantity for ${escapeHtml(product.name)}" />
          </td>
          <td class="num" style="font-weight:600;">${money(lineTotal)}</td>
          <td class="num">
            <button type="button" class="btn btn-danger btn-sm remove-btn" data-pid="${pid}" title="Remove">×</button>
          </td>
        `;
        cartBody.appendChild(tr);
      });
    }

    let discountPct = parseFloat(discountInput?.value || "0");
    if (isNaN(discountPct) || discountPct < 0) discountPct = 0;
    if (discountPct > 100) {
      discountPct = 100;
      if (discountInput) discountInput.value = "100";
    }
    const discountAmt = Math.round(subtotal * (discountPct / 100) * 100) / 100;
    const grandTotal = Math.max(subtotal - discountAmt, 0);

    if (subtotalEl) subtotalEl.textContent = money(subtotal);
    if (discountAmtEl) discountAmtEl.textContent = `-${money(discountAmt)}`;
    if (totalEl) totalEl.textContent = money(grandTotal);
    if (itemsCountEl) itemsCountEl.textContent = String(totalUnits);

    const serialized = [];
    cart.forEach(({ product, qty }) => {
      serialized.push({ product_id: product.product_id, quantity: qty });
    });
    if (cartJsonInput) cartJsonInput.value = JSON.stringify(serialized);
    if (checkoutBtn) checkoutBtn.disabled = serialized.length === 0;

    cartBody.querySelectorAll(".cart-qty-input").forEach((inp) => {
      inp.addEventListener("change", (e) => {
        updateQty(parseInt(e.target.dataset.pid, 10), e.target.value);
      });
    });
    cartBody.querySelectorAll(".remove-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        cart.delete(parseInt(e.currentTarget.dataset.pid, 10));
        renderCart();
      });
    });
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  async function lookupBarcode(code) {
    const trimmed = (code || "").trim();
    if (!trimmed) return;
    const localMatch = products.find(
      (p) => (p.sku || "").toLowerCase() === trimmed.toLowerCase()
    );
    if (localMatch) {
      addToCart(localMatch.product_id, 1);
      setBarcodeStatus(`Added: ${localMatch.name}`, false);
      if (barcodeInput) barcodeInput.value = "";
      return;
    }
    try {
      const resp = await fetch(`/billing/api/barcode/${encodeURIComponent(trimmed)}`);
      if (!resp.ok) {
        setBarcodeStatus(`No product found for '${trimmed}'.`, true);
        return;
      }
      const data = await resp.json();
      if (data.found && data.product) {
        byId.set(data.product.product_id, data.product);
        addToCart(data.product.product_id, 1);
        setBarcodeStatus(`Added: ${data.product.name}`, false);
        if (barcodeInput) barcodeInput.value = "";
      }
    } catch (_err) {
      setBarcodeStatus("Barcode lookup failed. Try selecting manually.", true);
    }
  }

  catalogTiles.forEach((tile) => {
    tile.addEventListener("click", () => {
      const pid = parseInt(tile.dataset.id, 10);
      addToCart(pid, 1);
    });
  });

  searchInput?.addEventListener("input", filterCatalog);
  categorySelect?.addEventListener("change", filterCatalog);
  discountInput?.addEventListener("input", renderCart);

  barcodeInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      lookupBarcode(barcodeInput.value);
    }
  });
  document.getElementById("barcode-add-btn")?.addEventListener("click", () => {
    if (barcodeInput) lookupBarcode(barcodeInput.value);
  });

  clearBtn?.addEventListener("click", () => {
    cart.clear();
    showError("");
    if (discountInput) discountInput.value = "0";
    renderCart();
  });

  document.getElementById("pos-form")?.addEventListener("submit", (e) => {
    if (cart.size === 0) {
      e.preventDefault();
      showError("Add at least one item before generating a bill.");
    }
  });

  renderCart();
})();
