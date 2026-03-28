(function () {
  "use strict";

  // ── Default Data ──
  const DEFAULT_STORES = [
    "Ballincollig",
    "Ballyvolane",
    "Bandon Road",
    "Bishopstown",
    "Blackpool",
    "Carrigaline",
    "Douglas",
    "Merchant's Quay",
    "Patrick Street",
  ];

  const DEFAULT_PRODUCTS = ["Mix", "Peppery", "Mild", "Vitality"];

  // ── Storage helpers ──
  function load(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function save(key, data) {
    localStorage.setItem(key, JSON.stringify(data));
  }

  // ── State ──
  let stores = load("crf_stores", DEFAULT_STORES);
  let products = load("crf_products", DEFAULT_PRODUCTS);
  let deliveries = load("crf_deliveries", []);

  // ── DOM refs ──
  const navBtns = document.querySelectorAll(".nav-btn");
  const views = document.querySelectorAll(".view");

  const deliveryDate = document.getElementById("delivery-date");
  const deliveryStore = document.getElementById("delivery-store");
  const gridContainer = document.getElementById("delivery-grid-container");
  const gridBody = document.getElementById("delivery-grid-body");
  const saveBtn = document.getElementById("save-delivery");

  const historyDateFrom = document.getElementById("history-date-from");
  const historyDateTo = document.getElementById("history-date-to");
  const historyStore = document.getElementById("history-store");
  const filterBtn = document.getElementById("filter-history");
  const historyResults = document.getElementById("history-results");

  const storeList = document.getElementById("store-list");
  const newStoreName = document.getElementById("new-store-name");
  const addStoreBtn = document.getElementById("add-store");

  const productList = document.getElementById("product-list");
  const newProductName = document.getElementById("new-product-name");
  const addProductBtn = document.getElementById("add-product");

  // ── Navigation ──
  navBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      navBtns.forEach((b) => b.classList.remove("active"));
      views.forEach((v) => v.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("view-" + btn.dataset.view).classList.add("active");
    });
  });

  // ── Populate store dropdowns ──
  function populateStoreDropdowns() {
    // Delivery dropdown
    const currentVal = deliveryStore.value;
    deliveryStore.innerHTML = '<option value="">-- Select Store --</option>';
    stores.forEach((s) => {
      const opt = document.createElement("option");
      opt.value = s;
      opt.textContent = s;
      deliveryStore.appendChild(opt);
    });
    if (stores.includes(currentVal)) deliveryStore.value = currentVal;

    // History dropdown
    const histVal = historyStore.value;
    historyStore.innerHTML = '<option value="">All Stores</option>';
    stores.forEach((s) => {
      const opt = document.createElement("option");
      opt.value = s;
      opt.textContent = s;
      historyStore.appendChild(opt);
    });
    if (stores.includes(histVal)) historyStore.value = histVal;
  }

  // ── Delivery grid ──
  function buildDeliveryGrid() {
    if (!deliveryStore.value) {
      gridContainer.classList.add("hidden");
      return;
    }
    gridContainer.classList.remove("hidden");
    gridBody.innerHTML = "";

    // Check if there's an existing saved delivery for this store/date to pre-fill
    const existing = deliveries.find(
      (d) => d.date === deliveryDate.value && d.store === deliveryStore.value
    );

    products.forEach((product) => {
      const row = document.createElement("tr");

      const saved = existing
        ? existing.items.find((i) => i.product === product)
        : null;

      row.innerHTML =
        "<td>" + escapeHtml(product) + "</td>" +
        '<td><input type="number" min="0" data-product="' + escapeAttr(product) + '" data-field="expected" value="' + (saved ? saved.expected : 0) + '"></td>' +
        '<td><input type="number" min="0" data-product="' + escapeAttr(product) + '" data-field="inStock" value="' + (saved ? saved.inStock : 0) + '"></td>' +
        '<td><input type="number" min="0" data-product="' + escapeAttr(product) + '" data-field="returns" value="' + (saved ? saved.returns : 0) + '"></td>' +
        '<td><input type="number" min="0" data-product="' + escapeAttr(product) + '" data-field="delivered" value="' + (saved ? saved.delivered : 0) + '"></td>';

      gridBody.appendChild(row);
    });
  }

  deliveryStore.addEventListener("change", buildDeliveryGrid);
  deliveryDate.addEventListener("change", buildDeliveryGrid);

  // ── Save delivery ──
  saveBtn.addEventListener("click", () => {
    if (!deliveryDate.value || !deliveryStore.value) {
      showToast("Please select date and store");
      return;
    }

    const inputs = gridBody.querySelectorAll("input[type='number']");
    const items = [];
    const productSet = new Set();

    inputs.forEach((input) => {
      const product = input.dataset.product;
      const field = input.dataset.field;
      const val = parseInt(input.value, 10) || 0;

      if (!productSet.has(product)) {
        productSet.add(product);
        items.push({ product, expected: 0, inStock: 0, returns: 0, delivered: 0 });
      }
      const item = items.find((i) => i.product === product);
      item[field] = val;
    });

    const record = {
      id: Date.now().toString(),
      date: deliveryDate.value,
      store: deliveryStore.value,
      items,
      savedAt: new Date().toISOString(),
    };

    // Replace if same date+store exists, otherwise add
    const idx = deliveries.findIndex(
      (d) => d.date === record.date && d.store === record.store
    );
    if (idx >= 0) {
      deliveries[idx] = record;
    } else {
      deliveries.push(record);
    }

    save("crf_deliveries", deliveries);
    showToast("Delivery saved for " + record.store);
  });

  // ── History ──
  filterBtn.addEventListener("click", renderHistory);

  function renderHistory() {
    const from = historyDateFrom.value;
    const to = historyDateTo.value;
    const store = historyStore.value;

    let filtered = deliveries.slice();

    if (from) filtered = filtered.filter((d) => d.date >= from);
    if (to) filtered = filtered.filter((d) => d.date <= to);
    if (store) filtered = filtered.filter((d) => d.store === store);

    filtered.sort((a, b) => (b.date + b.store).localeCompare(a.date + a.store));

    if (filtered.length === 0) {
      historyResults.innerHTML = '<p class="no-results">No deliveries found</p>';
      return;
    }

    historyResults.innerHTML = filtered
      .map((d) => {
        const rows = d.items
          .map(
            (i) =>
              "<tr><td>" + escapeHtml(i.product) + "</td>" +
              "<td>" + i.expected + "</td>" +
              "<td>" + i.inStock + "</td>" +
              "<td>" + i.returns + "</td>" +
              "<td>" + i.delivered + "</td></tr>"
          )
          .join("");

        return (
          '<div class="history-card">' +
          "<h3>" + escapeHtml(d.store) + "</h3>" +
          '<p class="history-date">' + formatDate(d.date) + "</p>" +
          "<table><thead><tr>" +
          "<th>Product</th><th>Expected</th><th>In Stock</th><th>Returns</th><th>Delivered</th>" +
          "</tr></thead><tbody>" +
          rows +
          "</tbody></table></div>"
        );
      })
      .join("");
  }

  // ── Manage stores ──
  function renderStoreList() {
    storeList.innerHTML = "";
    stores.forEach((s) => {
      const li = document.createElement("li");
      li.innerHTML =
        "<span>" + escapeHtml(s) + "</span>" +
        '<button class="btn-danger" data-store="' + escapeAttr(s) + '">Remove</button>';
      li.querySelector("button").addEventListener("click", () => {
        if (confirm("Remove " + s + "?")) {
          stores = stores.filter((x) => x !== s);
          save("crf_stores", stores);
          renderStoreList();
          populateStoreDropdowns();
        }
      });
      storeList.appendChild(li);
    });
  }

  addStoreBtn.addEventListener("click", () => {
    const name = newStoreName.value.trim();
    if (!name) return;
    if (stores.includes(name)) {
      showToast("Store already exists");
      return;
    }
    stores.push(name);
    stores.sort();
    save("crf_stores", stores);
    newStoreName.value = "";
    renderStoreList();
    populateStoreDropdowns();
    showToast(name + " added");
  });

  // ── Manage products ──
  function renderProductList() {
    productList.innerHTML = "";
    products.forEach((p) => {
      const li = document.createElement("li");
      li.innerHTML =
        "<span>" + escapeHtml(p) + "</span>" +
        '<button class="btn-danger" data-product="' + escapeAttr(p) + '">Remove</button>';
      li.querySelector("button").addEventListener("click", () => {
        if (confirm("Remove " + p + "?")) {
          products = products.filter((x) => x !== p);
          save("crf_products", products);
          renderProductList();
          buildDeliveryGrid();
        }
      });
      productList.appendChild(li);
    });
  }

  addProductBtn.addEventListener("click", () => {
    const name = newProductName.value.trim();
    if (!name) return;
    if (products.includes(name)) {
      showToast("Product already exists");
      return;
    }
    products.push(name);
    save("crf_products", products);
    newProductName.value = "";
    renderProductList();
    buildDeliveryGrid();
    showToast(name + " added");
  });

  // ── Utility ──
  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function escapeAttr(str) {
    return str.replace(/&/g, "&amp;").replace(/"/g, "&quot;");
  }

  function formatDate(dateStr) {
    const parts = dateStr.split("-");
    return parts[2] + "/" + parts[1] + "/" + parts[0];
  }

  let toastTimer;
  function showToast(msg) {
    let toast = document.querySelector(".toast");
    if (!toast) {
      toast = document.createElement("div");
      toast.className = "toast";
      document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 2000);
  }

  // ── Init ──
  deliveryDate.value = new Date().toISOString().slice(0, 10);
  const today = new Date();
  const weekAgo = new Date(today);
  weekAgo.setDate(weekAgo.getDate() - 7);
  historyDateFrom.value = weekAgo.toISOString().slice(0, 10);
  historyDateTo.value = today.toISOString().slice(0, 10);

  populateStoreDropdowns();
  renderStoreList();
  renderProductList();
})();
