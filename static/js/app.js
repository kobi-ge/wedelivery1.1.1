/* ==========================================================================
   WEDELIVERY PLATFORM - FRONTEND APPLICATION JAVASCRIPT (app.js)
   ==========================================================================
   Key Functional Modules:
   1. WeDelivery Branding & Logo Engine.
   2. Step-1 Role Selection Portal & Account Type Verification.
   3. Hierarchical User Account Creation (Owner -> Secretary/Driver/Client; Secretary -> Driver/Client).
   4. Manual Package Creation & Manual Package Editing (PUT /api/packages/{id}).
   5. Authentic Israeli Hebrew Data & Full Hebrew UI Localisation.
   6. Strict Data Isolation (Client, Driver, Secretary, Owner permission scoping).
   7. Barcode & QR Code Thermal Shipping Label Engine.
   8. Interactive Map & Route Optimization Engine (Leaflet.js Nearest-Neighbor TSP).
   9. Live Driver GPS Beacon & Mobile PWA App Download.
   ========================================================================== */

// --------------------------------------------------------------------------
// 1. GLOBAL STATE MANAGEMENT & TRANSLATION DICTIONARY
// --------------------------------------------------------------------------
let state = {
  authToken: localStorage.getItem('auth_token') || null,
  currentUser: JSON.parse(localStorage.getItem('auth_user') || 'null'),
  currentRole: 'client',
  currentUserId: null,
  selectedAccountType: 'owner',
  currentLang: localStorage.getItem('app_lang') || 'he', // Default to Hebrew
  activePreset: 'all',
  packages: [],
  statuses: [],
  drivers: [],
  html5QrcodeScanner: null,
  mapInstance: null,
  routePolyline: null,
  markersGroup: null,
  gpsWatchId: null
};

// Bilingual i18n Translation Dictionary (English & Hebrew)
const translations = {
  en: {
    brandSubtitle: "Deliveries that understand business",
    statTotal: "Total Deliveries",
    statStorage: "In Central Storage",
    statDelivery: "In Delivery Transit",
    statIssues: "Damaged / Issues",
    statDrivers: "Active Drivers",
    searchPlaceholder: "Search by Barcode, UUID, Item Name, Client, Address...",
    allStatuses: "All Statuses (Filter)",
    allDrivers: "All Drivers (Filter)",
    quickPresets: "Quick Preset Queries:",
    presetAll: "All Items",
    presetStorage: "In Storage",
    presetPicked: "Picked Items",
    presetDelivery: "In Delivery",
    presetIssues: "Damaged / Issues",
    presetUnassigned: "Unassigned",
    panelTitle: "Delivery Packages & Items",
    btnRegister: "Add Item Manually",
    btnFluidStatus: "Manage Fluid Statuses",
    btnExportCSV: "Export CSV",
    thBarcode: "Barcode & UUID",
    thItem: "Item Name",
    thSender: "Sender / Store",
    thRecipient: "Recipient & Destination",
    thDriver: "Assigned Driver",
    thStatus: "Current Status",
    thActions: "Actions",
    unassigned: "Unassigned",
    claimPackage: "Claim Delivery",
    viewAudit: "Audit History",
    printLabel: "Print Label",
    editItem: "Edit Item Details",
    noPackages: "No packages found matching search criteria.",
    mapHeader: "Driver Route Optimization & Interactive Map",
    pwaBtn: "📱 Download Driver App",
    navigateGoogle: "Navigate",
    stopCount: "stops",
    loginStep1Title: "Which type of account do you want to access?",
    logoutBtn: "Logout",
    createUserBtn: "Add User Account"
  },
  he: {
    brandSubtitle: "משלוחים שמבינים עסקים",
    statTotal: "סה\"כ משלוחים",
    statStorage: "במחסן מרכזי",
    statDelivery: "בדרך ליעד (במשלוח)",
    statIssues: "תקולים / פגומים",
    statDrivers: "נהגים פעילים",
    searchPlaceholder: "חיפוש לפי ברקוד (כגון DEL-849201948), שם פריט, לקוח, כתובת...",
    allStatuses: "כל הסטטוסים (סינון)",
    allDrivers: "כל הנהגים (סינון)",
    quickPresets: "שאילתות מהירות:",
    presetAll: "כל הפריטים",
    presetStorage: "במחסן",
    presetPicked: "נאסף מהחנות",
    presetDelivery: "במשלוח",
    presetIssues: "תקולים / פגומים",
    presetUnassigned: "ללא נהג",
    panelTitle: "חבילות ומשלוחים בסיסטם",
    btnRegister: "הוספת פריט ידנית",
    btnFluidStatus: "ניהול סטטוסים דינמי",
    btnExportCSV: "ייצוא לאקסל (CSV)",
    thBarcode: "ברקוד ו-UUID",
    thItem: "תיאור הפריט",
    thSender: "חנות / שולח",
    thRecipient: "מקבל וכתובת יעד",
    thDriver: "נהג מוקצה",
    thStatus: "סטטוס נוכחי",
    thActions: "פעולות",
    unassigned: "טרם הוקצה נהג",
    claimPackage: "קח משלוח זה",
    viewAudit: "היסטוריית מעקב",
    printLabel: "הדפס מדבקה",
    editItem: "ערוך פרטי חבילה",
    noPackages: "לא נמצאו חבילות התואמות את החיפוש.",
    mapHeader: "אופטימיזציית מסלול נהג ומפה אינטראקטיבית",
    pwaBtn: "📱 הורדת אפליקציה לנהג",
    navigateGoogle: "ניווט במפה",
    stopCount: "תחנות",
    loginStep1Title: "באיזה סוג חשבון תרצה להשתמש?",
    logoutBtn: "התנתק",
    createUserBtn: "הוסף משתמש חדש"
  }
};

const statusHebrewLabels = {
  "picked_from_store": "נאסף מהחנות",
  "in_storage": "במחסן מרכזי",
  "in_delivery": "במשלוח ליעד",
  "delivered": "נמסר בהצלחה",
  "unknown": "מיקום לא ידוע / חסר",
  "damaged": "פגום / תקול",
  "returned": "הוחזר לחנות"
};

// --------------------------------------------------------------------------
// 2. AUTHENTICATED API FETCH INTERCEPTOR HELPER
// --------------------------------------------------------------------------
async function authFetch(url, options = {}) {
  options.headers = options.headers || {};
  if (state.authToken) {
    options.headers["Authorization"] = `Bearer ${state.authToken}`;
  }

  const response = await fetch(url, options);

  if (response.status === 401) {
    handleLogout();
    throw new Error("Authentication required");
  }

  return response;
}

// --------------------------------------------------------------------------
// 3. INITIALIZATION & MANDATORY AUTHENTICATION CHECK
// --------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", async () => {
  injectLanguageToggle();
  applyLanguage(state.currentLang);
  lucide.createIcons();

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(err => console.log('SW failed:', err));
  }

  // Mandatory Authentication Verification
  if (state.authToken) {
    try {
      const res = await authFetch("/api/me");
      if (res.ok) {
        const user = await res.json();
        state.currentUser = user;
        localStorage.setItem("auth_user", JSON.stringify(user));
        applyAuthenticatedUser(user);
        hideLoginScreen();
        showMainAppContent();
        initializeDashboard();
        return;
      }
    } catch (e) {
      console.warn("Session validation failed:", e);
    }
  }

  // If unauthenticated or token expired
  hideMainAppContent();
  showLoginScreen();
  backToStep1();
});

function initializeDashboard() {
  loadStatuses().then(() => {
    loadDrivers();
    triggerPackageQuery();
    loadAnalytics();
    initLeafletMap();
  });
}

function showMainAppContent() {
  const content = document.getElementById("main-app-content");
  if (content) content.style.display = "block";
}

function hideMainAppContent() {
  const content = document.getElementById("main-app-content");
  if (content) content.style.display = "none";
}

function showLoginScreen() {
  const loginModal = document.getElementById("login-screen");
  if (loginModal) loginModal.classList.add("active");
}

function hideLoginScreen() {
  const loginModal = document.getElementById("login-screen");
  if (loginModal) loginModal.classList.remove("active");
}

function injectLanguageToggle() {
  const container = document.querySelector(".header-container");
  if (!container) return;

  const langBox = document.createElement("div");
  langBox.className = "role-switcher-box";
  langBox.style.background = "rgba(76, 175, 80, 0.15)";
  langBox.style.borderColor = "#4CAF50";
  langBox.innerHTML = `
    <button id="btn-lang-toggle" onclick="toggleLanguage()" style="background:none; border:none; color:#4CAF50; font-weight:700; cursor:pointer; display:flex; align-items:center; gap:6px; font-size:0.85rem;">
      <i data-lucide="globe"></i> <span>${state.currentLang === 'en' ? '🌐 עברית (Hebrew)' : '🌐 English'}</span>
    </button>
  `;
  container.appendChild(langBox);
}

function toggleLanguage() {
  state.currentLang = (state.currentLang === 'en') ? 'he' : 'en';
  localStorage.setItem('app_lang', state.currentLang);
  applyLanguage(state.currentLang);
  
  renderStatusesDropdown();
  renderPackagesTable();
  loadAnalytics();
  loadDriverRouteMap();

  const langBtn = document.getElementById("btn-lang-toggle");
  if (langBtn) {
    langBtn.innerHTML = `<i data-lucide="globe"></i> <span>${state.currentLang === 'en' ? '🌐 עברית (Hebrew)' : '🌐 English'}</span>`;
    lucide.createIcons();
  }
}

function applyLanguage(lang) {
  document.documentElement.dir = (lang === 'he') ? 'rtl' : 'ltr';
  document.documentElement.lang = lang;

  const dict = translations[lang];

  const searchInput = document.getElementById("search-keyword");
  if (searchInput) searchInput.placeholder = dict.searchPlaceholder;

  const mapHeaderSpan = document.getElementById("txt-map-header");
  if (mapHeaderSpan) mapHeaderSpan.innerText = dict.mapHeader;

  const pwaBtnSpan = document.getElementById("txt-pwa-btn");
  if (pwaBtnSpan) pwaBtnSpan.innerText = dict.pwaBtn;

  const createUserSpan = document.getElementById("txt-create-user-btn");
  if (createUserSpan) createUserSpan.innerText = dict.createUserBtn;

  const step1Title = document.getElementById("txt-login-step1-title");
  if (step1Title) step1Title.innerText = dict.loginStep1Title;

  // Stat Card Titles Translation
  const statCardsP = document.querySelectorAll(".stat-card .stat-info p");
  if (statCardsP.length >= 5) {
    statCardsP[0].innerText = dict.statTotal;
    statCardsP[1].innerText = dict.statStorage;
    statCardsP[2].innerText = dict.statDelivery;
    statCardsP[3].innerText = dict.statIssues;
    statCardsP[4].innerText = dict.statDrivers;
  }

  const presetBtns = document.querySelectorAll(".preset-btn");
  if (presetBtns.length >= 6) {
    presetBtns[0].innerHTML = `<i data-lucide="layers"></i> ${dict.presetAll}`;
    presetBtns[1].innerHTML = `<i data-lucide="warehouse"></i> ${dict.presetStorage}`;
    presetBtns[2].innerHTML = `<i data-lucide="shopping-bag"></i> ${dict.presetPicked}`;
    presetBtns[3].innerHTML = `<i data-lucide="truck"></i> ${dict.presetDelivery}`;
    presetBtns[4].innerHTML = `<i data-lucide="alert-octagon"></i> ${dict.presetIssues}`;
    presetBtns[5].innerHTML = `<i data-lucide="user-x"></i> ${dict.presetUnassigned}`;
  }

  const ths = document.querySelectorAll(".data-table th");
  if (ths.length >= 7) {
    ths[0].innerText = dict.thBarcode;
    ths[1].innerText = dict.thItem;
    ths[2].innerText = dict.thSender;
    ths[3].innerText = dict.thRecipient;
    ths[4].innerText = dict.thDriver;
    ths[5].innerText = dict.thStatus;
    ths[6].innerText = dict.thActions;
  }

  const btnReg = document.getElementById("btn-create-pkg");
  if (btnReg) btnReg.innerHTML = `<i data-lucide="plus-circle"></i> ${dict.btnRegister}`;

  const btnFluid = document.getElementById("btn-fluid-status");
  if (btnFluid) btnFluid.innerHTML = `<i data-lucide="settings"></i> ${dict.btnFluidStatus}`;

  lucide.createIcons();
}

// --------------------------------------------------------------------------
// 4. STEP-BY-STEP LOGIN PORTAL HANDLERS
// --------------------------------------------------------------------------
function selectRoleStep1(role) {
  state.selectedAccountType = role;

  const roleMeta = {
    owner: { icon: '👑', name: state.currentLang === 'he' ? 'התחברות מנהל ראשי' : 'Owner / Manager Login' },
    secretary: { icon: '📋', name: state.currentLang === 'he' ? 'התחברות מזכיר / סדרן' : 'Secretary / Dispatcher Login' },
    driver: { icon: '🚚', name: state.currentLang === 'he' ? 'התחברות נהג חלוקה' : 'Delivery Driver Login' },
    client: { icon: '🏪', name: state.currentLang === 'he' ? 'התחברות חנות לקוח' : 'Client Store / Customer Login' }
  };

  const meta = roleMeta[role] || roleMeta['owner'];
  document.getElementById("step2-role-icon").innerText = meta.icon;
  document.getElementById("step2-role-name").innerText = meta.name;

  document.getElementById("login-step-1").style.display = "none";
  document.getElementById("login-step-2").style.display = "block";

  const errAlert = document.getElementById("login-error-alert");
  if (errAlert) errAlert.style.display = "none";
}

function backToStep1() {
  document.getElementById("login-step-2").style.display = "none";
  document.getElementById("login-step-1").style.display = "block";

  const errAlert = document.getElementById("login-error-alert");
  if (errAlert) errAlert.style.display = "none";
}

async function handleLoginSubmit(event) {
  event.preventDefault();
  const username = document.getElementById("login-username").value;
  const password = document.getElementById("login-password").value;

  const errorAlert = document.getElementById("login-error-alert");
  if (errorAlert) errorAlert.style.display = "none";

  try {
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: username,
        password: password,
        account_type: state.selectedAccountType
      })
    });

    if (res.ok) {
      const data = await res.json();
      state.authToken = data.token;
      state.currentUser = data.user;

      localStorage.setItem("auth_token", data.token);
      localStorage.setItem("auth_user", JSON.stringify(data.user));

      applyAuthenticatedUser(data.user);
      hideLoginScreen();
      showMainAppContent();
      initializeDashboard();
    } else {
      const err = await res.json();
      if (errorAlert) {
        errorAlert.innerText = err.detail || (state.currentLang === 'he' ? 'פרטי התחברות שגויים או סוג חשבון אינו תואם.' : "Invalid login credentials for this role type.");
        errorAlert.style.display = "block";
      }
    }
  } catch (err) {
    console.error("Login error:", err);
  }
}

function applyAuthenticatedUser(user) {
  state.currentRole = user.role;
  state.currentUserId = user.id;

  const nameEl = document.getElementById("auth-user-name");
  const roleEl = document.getElementById("auth-user-role");

  const roleHebrew = {
    owner: "מנהל ראשי",
    secretary: "מזכיר",
    driver: "נהג",
    client: "לקוח"
  };

  if (nameEl) nameEl.innerText = user.full_name;
  if (roleEl) roleEl.innerText = (state.currentLang === 'he' && roleHebrew[user.role]) ? roleHebrew[user.role] : user.role.toUpperCase();

  const btnCreate = document.getElementById("btn-create-pkg");
  const btnFluid = document.getElementById("btn-fluid-status");
  const btnCreateUser = document.getElementById("btn-create-user");
  const driverBanner = document.getElementById("driver-scanner-banner");
  const mapSection = document.getElementById("map-section");

  if (user.role === 'owner') {
    if (btnCreate) btnCreate.style.display = "inline-flex";
    if (btnFluid) btnFluid.style.display = "inline-flex";
    if (btnCreateUser) btnCreateUser.style.display = "inline-flex";
    if (driverBanner) driverBanner.style.display = "none";
    if (mapSection) mapSection.style.display = "block";
  } else if (user.role === 'secretary') {
    if (btnCreate) btnCreate.style.display = "inline-flex";
    if (btnFluid) btnFluid.style.display = "none";
    if (btnCreateUser) btnCreateUser.style.display = "inline-flex";
    if (driverBanner) driverBanner.style.display = "none";
    if (mapSection) mapSection.style.display = "block";
  } else if (user.role === 'driver') {
    if (btnCreate) btnCreate.style.display = "none";
    if (btnFluid) btnFluid.style.display = "none";
    if (btnCreateUser) btnCreateUser.style.display = "none";
    if (driverBanner) driverBanner.style.display = "block";
    if (mapSection) mapSection.style.display = "block";
  } else if (user.role === 'client') {
    if (btnCreate) btnCreate.style.display = "none";
    if (btnFluid) btnFluid.style.display = "none";
    if (btnCreateUser) btnCreateUser.style.display = "none";
    if (driverBanner) driverBanner.style.display = "none";
    if (mapSection) mapSection.style.display = "none";
  }
}

async function handleLogout() {
  if (state.authToken) {
    try {
      await fetch("/api/logout", {
        method: "POST",
        headers: { "Authorization": `Bearer ${state.authToken}` }
      });
    } catch (e) {}
  }

  state.authToken = null;
  state.currentUser = null;
  localStorage.removeItem("auth_token");
  localStorage.removeItem("auth_user");

  hideMainAppContent();
  showLoginScreen();
  backToStep1();
}

// --------------------------------------------------------------------------
// 5. HIERARCHICAL ACCOUNT CREATION & MANUAL ITEM EDITING
// --------------------------------------------------------------------------
function openCreateUserModal() {
  const roleSelect = document.getElementById("new-user-role");
  if (!roleSelect) return;

  if (state.currentRole === "owner") {
    roleSelect.innerHTML = state.currentLang === 'he' ? `
      <option value="secretary">📋 מזכיר / סדרן משלוחים</option>
      <option value="driver">🚚 נהג חלוקה</option>
      <option value="client">🏪 חנות לקוח / משתמש פרטי</option>
    ` : `
      <option value="secretary">📋 Secretary / Dispatcher</option>
      <option value="driver">🚚 Delivery Driver</option>
      <option value="client">🏪 Client Store / Customer</option>
    `;
  } else if (state.currentRole === "secretary") {
    roleSelect.innerHTML = state.currentLang === 'he' ? `
      <option value="driver">🚚 נהג חלוקה</option>
      <option value="client">🏪 חנות לקוח / משתמש פרטי</option>
    ` : `
      <option value="driver">🚚 Delivery Driver</option>
      <option value="client">🏪 Client Store / Customer</option>
    `;
  }

  toggleVehicleField(roleSelect.value);
  openModal("modal-create-user");
}

function toggleVehicleField(selectedRole) {
  const group = document.getElementById("vehicle-field-group");
  if (group) {
    group.style.display = (selectedRole === 'driver') ? "block" : "none";
  }
}

async function handleCreateUserSubmit(event) {
  event.preventDefault();

  const payload = {
    role: document.getElementById("new-user-role").value,
    username: document.getElementById("new-user-username").value,
    password: document.getElementById("new-user-password").value,
    full_name: document.getElementById("new-user-fullname").value,
    email: document.getElementById("new-user-email").value || "",
    phone: document.getElementById("new-user-phone").value || "",
    vehicle_type: document.getElementById("new-user-vehicle").value || "רכב מסחרי"
  };

  try {
    const res = await authFetch("/api/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      const data = await res.json();
      const msg = state.currentLang === 'he' 
        ? `[הצלחה] חשבון משתמש '${data.user.username}' נוצר בהצלחה!`
        : `[SUCCESS] User Account '${data.user.username}' created successfully!`;
      alert(msg);
      closeModal("modal-create-user");
      document.getElementById("form-create-user").reset();
      loadDrivers();
    } else {
      const err = await res.json();
      alert(`שגיאה ביצירת משתמש: ${err.detail}`);
    }
  } catch (err) {
    console.error("Error creating user account:", err);
  }
}

// Manual Package Editing Functions
async function openEditPackageModal(packageId) {
  try {
    const res = await authFetch(`/api/packages/${packageId}`);
    const pkg = await res.json();

    document.getElementById("edit-package-id").value = pkg.id;
    document.getElementById("edit-item-name").value = pkg.item_name;
    document.getElementById("edit-sender-name").value = pkg.sender_name;
    document.getElementById("edit-sender-address").value = pkg.sender_address;
    document.getElementById("edit-recipient-name").value = pkg.recipient_name;
    document.getElementById("edit-recipient-address").value = pkg.recipient_address;
    document.getElementById("edit-recipient-phone").value = pkg.recipient_phone;
    document.getElementById("edit-status").value = pkg.current_status;
    document.getElementById("edit-driver-id").value = pkg.driver_id || "";
    document.getElementById("edit-notes").value = pkg.custom_metadata?.notes || "";

    openModal("modal-edit");
  } catch (err) {
    console.error("Error fetching package for editing:", err);
  }
}

async function handleEditPackageSubmit(event) {
  event.preventDefault();
  const pkgId = document.getElementById("edit-package-id").value;

  const payload = {
    item_name: document.getElementById("edit-item-name").value,
    sender_name: document.getElementById("edit-sender-name").value,
    sender_address: document.getElementById("edit-sender-address").value,
    recipient_name: document.getElementById("edit-recipient-name").value,
    recipient_address: document.getElementById("edit-recipient-address").value,
    recipient_phone: document.getElementById("edit-recipient-phone").value,
    current_status: document.getElementById("edit-status").value,
    driver_id: document.getElementById("edit-driver-id").value || null,
    notes: document.getElementById("edit-notes").value || ""
  };

  try {
    const res = await authFetch(`/api/packages/${pkgId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      closeModal("modal-edit");
      triggerPackageQuery();
      loadAnalytics();
      loadDriverRouteMap();
    } else {
      const err = await res.json();
      alert(`שגיאה בעדכון הפריט: ${err.detail}`);
    }
  } catch (err) {
    console.error("Error updating package details:", err);
  }
}

// --------------------------------------------------------------------------
// 6. API FETCHERS (PACKAGES, STATUSES, DRIVERS, ANALYTICS)
// --------------------------------------------------------------------------
async function loadStatuses() {
  try {
    const res = await authFetch("/api/statuses");
    state.statuses = await res.json();
    renderStatusesDropdown();
    renderFluidStatusManagerList();
  } catch (err) {
    console.error("Failed to load statuses:", err);
  }
}

async function loadDrivers() {
  try {
    const res = await authFetch("/api/drivers");
    state.drivers = await res.json();
    renderDriversDropdown();
  } catch (err) {
    console.error("Failed to load drivers:", err);
  }
}

async function loadAnalytics() {
  try {
    const res = await authFetch("/api/analytics");
    const data = await res.json();

    document.getElementById("stat-total").innerText = data.total_packages || 0;
    document.getElementById("stat-drivers").innerText = data.total_drivers || 0;

    let storageCount = 0;
    let deliveryCount = 0;
    let issuesCount = 0;

    (data.status_breakdown || []).forEach(item => {
      if (item.key === 'in_storage') storageCount += item.count;
      if (item.key === 'in_delivery') deliveryCount += item.count;
      if (item.key === 'damaged' || item.key === 'unknown') issuesCount += item.count;
    });

    document.getElementById("stat-storage").innerText = storageCount;
    document.getElementById("stat-delivery").innerText = deliveryCount;
    document.getElementById("stat-issues").innerText = issuesCount;
  } catch (err) {
    console.error("Failed to load analytics:", err);
  }
}

async function triggerPackageQuery() {
  const keyword = document.getElementById("search-keyword")?.value || "";
  const statusFilter = document.getElementById("filter-status")?.value || "";
  const driverFilter = document.getElementById("filter-driver")?.value || "";

  let url = `/api/packages?1=1`;

  if (keyword) url += `&keyword=${encodeURIComponent(keyword)}`;
  
  if (state.activePreset !== 'all' && state.activePreset !== 'unassigned') {
    url += `&status=${state.activePreset}`;
  } else if (statusFilter) {
    url += `&status=${statusFilter}`;
  }

  if (state.activePreset === 'unassigned') {
    url += `&unassigned_only=true`;
  }

  if (driverFilter && state.currentRole in ['owner', 'secretary']) {
    url += `&driver_id=${driverFilter}`;
  }

  try {
    const res = await authFetch(url);
    state.packages = await res.json();
    renderPackagesTable();
  } catch (err) {
    console.error("Error querying packages:", err);
  }
}

// --------------------------------------------------------------------------
// 7. INTERACTIVE MAP & ROUTE OPTIMIZATION ENGINE
// --------------------------------------------------------------------------
function initLeafletMap() {
  const container = document.getElementById("route-map");
  if (!container || state.mapInstance) return;

  state.mapInstance = L.map("route-map").setView([32.0853, 34.7818], 13);

  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors | WeDelivery Platform"
  }).addTo(state.mapInstance);

  state.markersGroup = L.layerGroup().addTo(state.mapInstance);

  loadDriverRouteMap();
}

async function loadDriverRouteMap() {
  if (!state.mapInstance || state.currentRole === 'client') return;

  const targetDriverId = (state.currentRole === 'driver') 
    ? state.currentUserId 
    : (document.getElementById("filter-driver")?.value || "u_driver1");

  try {
    const res = await authFetch(`/api/drivers/${targetDriverId}/route`);
    const routeData = await res.json();

    const dict = translations[state.currentLang];
    document.getElementById("route-dist-text").innerText = `${routeData.total_distance_km} ק"מ`;
    document.getElementById("route-time-text").innerText = `${routeData.estimated_time_mins} דקות`;
    document.getElementById("route-stop-count").innerText = `${routeData.stops.length} ${dict.stopCount}`;

    if (state.markersGroup) state.markersGroup.clearLayers();
    if (state.routePolyline) state.mapInstance.removeLayer(state.routePolyline);

    if (routeData.waypoints && routeData.waypoints.length > 1) {
      state.routePolyline = L.polyline(routeData.waypoints, {
        color: '#4CAF50',
        weight: 5,
        opacity: 0.85,
        dashArray: '8, 8',
        lineCap: 'round'
      }).addTo(state.mapInstance);

      state.mapInstance.fitBounds(state.routePolyline.getBounds(), { padding: [40, 40] });
    }

    if (routeData.start_location) {
      const driverIcon = L.divIcon({
        className: 'custom-driver-marker',
        html: `<div style="background:#4CAF50; color:white; width:34px; height:34px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-weight:800; border:2px solid white; box-shadow:0 0 12px rgba(76,175,80,0.8);">🚚</div>`,
        iconSize: [34, 34],
        iconAnchor: [17, 17]
      });
      L.marker([routeData.start_location.lat, routeData.start_location.lng], { icon: driverIcon })
        .bindPopup("<strong>מיקום נהג בלייב / מרכז יציאה</strong>")
        .addTo(state.markersGroup);
    }

    const stopsListContainer = document.getElementById("route-stops-list");
    let stopsHtml = "";

    if (!routeData.stops || routeData.stops.length === 0) {
      stopsListContainer.innerHTML = `<p style="font-size:0.8rem; color:var(--text-muted); text-align:center;">אין משלוחים פעילים במסלול הנהג.</p>`;
      return;
    }

    routeData.stops.forEach((stop, index) => {
      const stopNumber = index + 1;

      const stopIcon = L.divIcon({
        className: 'custom-stop-marker',
        html: `<div style="background:#4CAF50; color:white; width:28px; height:28px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-weight:800; border:2px solid white; font-size:0.8rem; box-shadow:0 0 10px rgba(76,175,80,0.8);">${stopNumber}</div>`,
        iconSize: [28, 28],
        iconAnchor: [14, 14]
      });

      const navUrl = `https://www.google.com/maps/dir/?api=1&destination=${stop.recipient_lat},${stop.recipient_lng}`;

      L.marker([stop.recipient_lat, stop.recipient_lng], { icon: stopIcon })
        .bindPopup(`
          <div style="font-family:sans-serif; text-align:right;">
            <strong>תחנה #${stopNumber}: ${stop.recipient_name}</strong><br>
            <span>${stop.recipient_address}</span><br>
            <small style="color:#4CAF50; font-family:monospace;">${stop.barcode}</small><br>
            <a href="${navUrl}" target="_blank" style="color:#0284c7; font-weight:bold;">${dict.navigateGoogle} &rarr;</a>
          </div>
        `)
        .addTo(state.markersGroup);

      stopsHtml += `
        <div style="background:rgba(30,41,59,0.7); border:1px solid var(--border-color); border-radius:8px; padding:10px; font-size:0.8rem;">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
            <span style="background:#4CAF50; color:white; font-weight:800; padding:2px 8px; border-radius:12px; font-size:0.75rem;">תחנה #${stopNumber}</span>
            <span style="color:#4CAF50; font-weight:600;">+${stop.dist_from_prev_km} ק"מ</span>
          </div>
          <div style="font-weight:700; color:#ffffff; font-size:0.85rem;">${stop.recipient_name}</div>
          <div style="color:var(--text-muted); font-size:0.75rem;">${stop.recipient_address}</div>
          <div style="font-family:monospace; color:#4CAF50; font-size:0.7rem; margin-top:2px;">${stop.barcode} | ${stop.recipient_phone}</div>
          
          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:8px;">
            <a href="${navUrl}" target="_blank" class="btn-secondary" style="font-size:0.7rem; padding:3px 8px; text-decoration:none;">
              <i data-lucide="navigation" style="width:12px;"></i> ${dict.navigateGoogle}
            </a>
            ${state.currentRole === 'driver' ? `
              <button class="btn-primary" style="font-size:0.7rem; padding:3px 8px; background:#4CAF50;" onclick="handleQuickStatusChange('${stop.id}', 'delivered')">
                &check; סמן כנמסר
              </button>
            ` : ''}
          </div>
        </div>
      `;
    });

    stopsListContainer.innerHTML = stopsHtml;
    lucide.createIcons();

  } catch (err) {
    console.error("Error loading route map:", err);
  }
}

// --------------------------------------------------------------------------
// 8. LIVE GPS GEOLOCATION BEACON & PWA
// --------------------------------------------------------------------------
function toggleGpsTracking() {
  const btn = document.getElementById("btn-gps-toggle");

  if (state.gpsWatchId) {
    navigator.geolocation.clearWatch(state.gpsWatchId);
    state.gpsWatchId = null;
    if (btn) {
      btn.style.color = "var(--accent-emerald)";
      btn.style.borderColor = "var(--accent-emerald)";
      btn.innerHTML = `<i data-lucide="navigation"></i> הפעל GPS בלייב`;
    }
  } else {
    if (!navigator.geolocation) {
      alert("שירותי מיקום אינם נתמכים בדפדפן זה.");
      return;
    }

    state.gpsWatchId = navigator.geolocation.watchPosition(
      (pos) => {
        const lat = pos.coords.latitude;
        const lng = pos.coords.longitude;
        const speed = pos.coords.speed || 0.0;
        const heading = pos.coords.heading || 0.0;

        authFetch(`/api/drivers/${state.currentUserId}/location`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ latitude: lat, longitude: lng, speed: speed, heading: heading })
        });

        loadDriverRouteMap();
      },
      (err) => console.warn("GPS tracking error:", err),
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );

    if (btn) {
      btn.style.color = "var(--accent-rose)";
      btn.style.borderColor = "var(--accent-rose)";
      btn.innerHTML = `<i data-lucide="radio"></i> משדר GPS פעיל (עצור)`;
    }
  }
  lucide.createIcons();
}

async function openPwaModal() {
  const qrBox = document.getElementById("pwa-qrcode-box");
  const urlCode = document.getElementById("pwa-url-code");

  let appUrl = window.location.origin;

  try {
    const res = await fetch("/api/info");
    if (res.ok) {
      const info = await res.json();
      if (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") {
        appUrl = info.local_url;
      }
    }
  } catch (e) {}

  if (urlCode) urlCode.innerText = appUrl;

  if (qrBox) {
    qrBox.innerHTML = "";
    new QRCode(qrBox, {
      text: appUrl,
      width: 160,
      height: 160,
      colorDark: "#ffffff",
      colorLight: "#0f172a"
    });
  }

  openModal("modal-pwa");
}

// --------------------------------------------------------------------------
// 9. RENDER FUNCTIONS
// --------------------------------------------------------------------------
function renderStatusesDropdown() {
  const selectFilter = document.getElementById("filter-status");
  const selectCreate = document.getElementById("create-status");
  const selectEdit = document.getElementById("edit-status");

  const dict = translations[state.currentLang];
  let optionsHtml = `<option value="">${dict.allStatuses}</option>`;
  let createOptionsHtml = "";

  state.statuses.forEach(s => {
    const label = (state.currentLang === 'he' && statusHebrewLabels[s.key]) 
      ? statusHebrewLabels[s.key] 
      : s.label;

    optionsHtml += `<option value="${s.key}">${label}</option>`;
    createOptionsHtml += `<option value="${s.key}">${label}</option>`;
  });

  if (selectFilter) selectFilter.innerHTML = optionsHtml;
  if (selectCreate) selectCreate.innerHTML = createOptionsHtml;
  if (selectEdit) selectEdit.innerHTML = createOptionsHtml;
}

function renderDriversDropdown() {
  const selectFilter = document.getElementById("filter-driver");
  const selectCreate = document.getElementById("create-driver-id");
  const selectEdit = document.getElementById("edit-driver-id");

  const dict = translations[state.currentLang];
  let optionsHtml = `<option value="">${dict.allDrivers}</option>`;
  let createOptionsHtml = `<option value="">${dict.unassigned}</option>`;

  state.drivers.forEach(d => {
    optionsHtml += `<option value="${d.id}">${d.full_name} (${d.vehicle_type || 'נהג'})</option>`;
    createOptionsHtml += `<option value="${d.id}">${d.full_name} (${d.vehicle_type || 'נהג'})</option>`;
  });

  if (selectFilter) selectFilter.innerHTML = optionsHtml;
  if (selectCreate) selectCreate.innerHTML = createOptionsHtml;
  if (selectEdit) selectEdit.innerHTML = createOptionsHtml;
}

function renderPackagesTable() {
  const tbody = document.getElementById("packages-table-body");
  const badge = document.getElementById("package-count-badge");
  const dict = translations[state.currentLang];

  if (badge) badge.innerText = `${state.packages.length} פריטים`;
  if (!tbody) return;

  if (!state.packages || state.packages.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="7" style="text-align: center; padding: 30px; color: var(--text-muted);">
          <i data-lucide="package-search" style="width: 32px; height: 32px; margin-bottom: 8px; color: var(--text-dim);"></i>
          <p>${dict.noPackages}</p>
        </td>
      </tr>
    `;
    lucide.createIcons();
    return;
  }

  let html = "";

  state.packages.forEach(pkg => {
    const statusObj = state.statuses.find(s => s.key === pkg.current_status) || {
      label: pkg.status_label || pkg.current_status,
      color: pkg.status_color || "#6b7280"
    };

    const statusDisplayLabel = (state.currentLang === 'he' && statusHebrewLabels[pkg.current_status])
      ? statusHebrewLabels[pkg.current_status]
      : statusObj.label;

    const driverDisplay = pkg.driver_name 
      ? `<span style="font-weight:600; color:#ffffff;">${pkg.driver_name}</span>`
      : `<span style="color:var(--accent-amber); font-size:0.8rem;">${dict.unassigned}</span>`;

    let actionButtonsHtml = `
      <button class="btn-secondary" title="${dict.printLabel}" onclick="openLabelModal('${pkg.id}')">
        <i data-lucide="printer"></i>
      </button>
      <button class="btn-secondary" title="${dict.viewAudit}" onclick="openAuditModal('${pkg.id}')">
        <i data-lucide="history"></i>
      </button>
    `;

    // Manual Editing Permission for Owner & Secretary
    if (state.currentRole === 'owner' || state.currentRole === 'secretary') {
      actionButtonsHtml += `
        <button class="btn-secondary" title="${dict.editItem}" onclick="openEditPackageModal('${pkg.id}')" style="border-color:#4CAF50; color:#4CAF50;">
          <i data-lucide="edit"></i>
        </button>
      `;
      actionButtonsHtml += renderQuickStatusSelector(pkg);
    } else if (state.currentRole === 'driver') {
      if (!pkg.driver_id) {
        actionButtonsHtml += `
          <button class="btn-primary" style="padding: 4px 10px; font-size: 0.75rem; background:#4CAF50;" onclick="claimPackageForDriver('${pkg.id}')">
            <i data-lucide="user-check"></i> ${dict.claimPackage}
          </button>
        `;
      } else if (pkg.driver_id === state.currentUserId) {
        actionButtonsHtml += renderQuickStatusSelector(pkg);
      }
    }

    html += `
      <tr>
        <td>
          <span class="barcode-text">${pkg.barcode}</span>
          <div style="font-size:0.7rem; color:var(--text-dim); margin-top:2px;">UUID: ${pkg.id.substring(0, 8)}...</div>
        </td>
        <td>
          <strong style="color:#ffffff;">${pkg.item_name}</strong>
          ${pkg.custom_metadata?.notes ? `<div style="font-size:0.75rem; color:var(--text-muted);">${pkg.custom_metadata.notes}</div>` : ''}
        </td>
        <td>
          <div>${pkg.sender_name}</div>
          <div style="font-size:0.75rem; color:var(--text-dim);">${pkg.sender_address}</div>
        </td>
        <td>
          <div style="font-weight:600; color:#ffffff;">${pkg.recipient_name}</div>
          <div style="font-size:0.75rem; color:var(--text-muted);">${pkg.recipient_address}</div>
          <div style="font-size:0.7rem; color:#4CAF50;">${pkg.recipient_phone}</div>
        </td>
        <td>${driverDisplay}</td>
        <td>
          <span class="status-badge" style="background: ${statusObj.color}22; color: ${statusObj.color}; border-color: ${statusObj.color}44;">
            <span class="status-dot"></span> ${statusDisplayLabel}
          </span>
        </td>
        <td style="text-align: right;">
          <div style="display: inline-flex; gap: 4px; justify-content: flex-end;">
            ${actionButtonsHtml}
          </div>
        </td>
      </tr>
    `;
  });

  tbody.innerHTML = html;
  lucide.createIcons();
}

function renderQuickStatusSelector(pkg) {
  let selectHtml = `
    <select onchange="handleQuickStatusChange('${pkg.id}', this.value)" style="background:var(--bg-dark); border:1px solid var(--border-color); color:var(--text-main); font-size:0.75rem; padding:4px 8px; border-radius:6px; cursor:pointer;">
      <option value="" disabled selected>${state.currentLang === 'he' ? 'עדכן סטטוס...' : 'Change Status...'}</option>
  `;

  state.statuses.forEach(s => {
    const label = (state.currentLang === 'he' && statusHebrewLabels[s.key]) ? statusHebrewLabels[s.key] : s.label;
    selectHtml += `<option value="${s.key}" ${s.key === pkg.current_status ? 'disabled' : ''}>${label}</option>`;
  });

  selectHtml += `</select>`;
  return selectHtml;
}

// --------------------------------------------------------------------------
// 10. ACTION HANDLERS
// --------------------------------------------------------------------------
function applyPresetQuery(preset, btn) {
  state.activePreset = preset;
  document.querySelectorAll(".preset-btn").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  triggerPackageQuery();
}

async function handleCreatePackageSubmit(event) {
  event.preventDefault();
  
  const payload = {
    item_name: document.getElementById("create-item-name").value,
    current_status: document.getElementById("create-status").value,
    sender_name: document.getElementById("create-sender-name").value,
    sender_address: document.getElementById("create-sender-address").value,
    recipient_name: document.getElementById("create-recipient-name").value,
    recipient_address: document.getElementById("create-recipient-address").value,
    recipient_phone: document.getElementById("create-recipient-phone").value,
    driver_id: document.getElementById("create-driver-id").value || null,
    custom_metadata: {
      notes: document.getElementById("create-notes").value || ""
    }
  };

  try {
    const res = await authFetch("/api/packages", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      const data = await res.json();
      closeModal("modal-create");
      document.getElementById("form-create-pkg").reset();
      triggerPackageQuery();
      loadAnalytics();
      loadDriverRouteMap();

      if (data.package) {
        openLabelModal(data.package.id);
      }
    } else {
      const err = await res.json();
      alert(`שגיאה ביצירת פריט: ${err.detail}`);
    }
  } catch (err) {
    console.error("Error creating package:", err);
  }
}

async function handleQuickStatusChange(packageId, newStatus) {
  try {
    const res = await authFetch(`/api/packages/${packageId}/status`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        new_status: newStatus,
        notes: `סטטוס עודכן מקונסולת הניהול`,
        location: "מחסן מרכזי / סורק נייד"
      })
    });

    if (res.ok) {
      triggerPackageQuery();
      loadAnalytics();
      loadDriverRouteMap();
    } else {
      const err = await res.json();
      alert(`שגיאה בעדכון סטטוס: ${err.detail}`);
    }
  } catch (err) {
    console.error("Error updating status:", err);
  }
}

async function claimPackageForDriver(packageId) {
  try {
    const res = await authFetch(`/api/packages/${packageId}/assign`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        driver_id: state.currentUserId
      })
    });

    if (res.ok) {
      triggerPackageQuery();
      loadAnalytics();
      loadDriverRouteMap();
    }
  } catch (err) {
    console.error("Error claiming package:", err);
  }
}

// --------------------------------------------------------------------------
// 11. MODALS & EXPORT CSV
// --------------------------------------------------------------------------
async function openLabelModal(packageId) {
  try {
    const res = await authFetch(`/api/packages/${packageId}`);
    const pkg = await res.json();

    document.getElementById("label-sender-name").innerText = pkg.sender_name;
    document.getElementById("label-sender-address").innerText = pkg.sender_address;
    document.getElementById("label-recipient-name").innerText = pkg.recipient_name;
    document.getElementById("label-recipient-address").innerText = pkg.recipient_address;
    document.getElementById("label-recipient-phone").innerText = pkg.recipient_phone;
    document.getElementById("label-item-name").innerText = pkg.item_name;
    document.getElementById("label-uuid").innerText = pkg.id;

    JsBarcode("#label-barcode-svg", pkg.barcode, {
      format: "CODE128",
      lineColor: "#000000",
      width: 2,
      height: 60,
      displayValue: true,
      fontSize: 16
    });

    const qrBox = document.getElementById("label-qrcode-box");
    qrBox.innerHTML = "";
    new QRCode(qrBox, {
      text: pkg.barcode,
      width: 60,
      height: 60
    });

    openModal("modal-label");
  } catch (err) {
    console.error("Error fetching package details for label:", err);
  }
}

async function openAuditModal(packageId) {
  try {
    const [pkgRes, auditRes] = await Promise.all([
      authFetch(`/api/packages/${packageId}`),
      authFetch(`/api/packages/${packageId}/audit`)
    ]);

    const pkg = await pkgRes.json();
    const logs = await auditRes.json();

    document.getElementById("audit-package-info").innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <div>
          <h4 style="margin:0; color:#fff;">${pkg.item_name}</h4>
          <p style="font-size:0.8rem; color:#4CAF50; font-family:monospace; margin:0;">${pkg.barcode}</p>
        </div>
        <span class="status-badge" style="background:${pkg.status_color}22; color:${pkg.status_color}; border-color:${pkg.status_color}44;">
          ${pkg.status_label}
        </span>
      </div>
    `;

    const timelineList = document.getElementById("audit-timeline-list");
    if (logs.length === 0) {
      timelineList.innerHTML = `<li style="color:var(--text-muted);">אין רישומי מעקב זמינים.</li>`;
    } else {
      timelineList.innerHTML = logs.map(log => `
        <li class="timeline-item">
          <div class="timeline-dot" style="background:${log.new_status_color || '#4CAF50'};"></div>
          <div class="timeline-content">
            <div class="timeline-header">
              <span><strong>${log.changed_by_name || 'מערכת'}</strong> (${log.changed_by_role || 'משתמש'})</span>
              <span>${new Date(log.timestamp).toLocaleString('he-IL')}</span>
            </div>
            <p style="font-size:0.85rem; color:#ffffff; margin-top:2px;">
              סטטוס: <strong>${log.new_status_label || log.new_status}</strong>
              ${log.previous_status_label ? `<span style="color:var(--text-muted); font-size:0.75rem;"> (קודם: ${log.previous_status_label})</span>` : ''}
            </p>
            ${log.notes ? `<p style="font-size:0.75rem; color:var(--text-muted); margin-top:4px;">הערה: ${log.notes}</p>` : ''}
          </div>
        </li>
      `).join('');
    }

    openModal("modal-audit");
  } catch (err) {
    console.error("Error opening audit modal:", err);
  }
}

function renderFluidStatusManagerList() {
  const container = document.getElementById("fluid-statuses-list");
  if (!container) return;

  container.innerHTML = state.statuses.map(s => `
    <div style="display:flex; justify-content:space-between; align-items:center; background:rgba(15,23,42,0.6); padding:8px 12px; border-radius:6px; border:1px solid var(--border-color);">
      <div style="display:flex; align-items:center; gap:8px;">
        <span style="width:12px; height:12px; border-radius:50%; background:${s.color};"></span>
        <strong style="font-size:0.85rem;">${s.label}</strong>
        <span style="font-size:0.7rem; color:var(--text-dim);">(${s.key})</span>
      </div>
      <div>
        ${s.is_system ? `<span style="font-size:0.7rem; color:var(--text-muted);">ברירת מחדל של המערכת</span>` : `
          <button style="background:none; border:none; color:var(--accent-rose); cursor:pointer; font-size:0.8rem;" onclick="deleteCustomStatus('${s.key}')">&times; מחק</button>
        `}
      </div>
    </div>
  `).join('');
}

async function handleCreateStatusSubmit(event) {
  event.preventDefault();
  const payload = {
    key: document.getElementById("new-status-key").value,
    label: document.getElementById("new-status-label").value,
    color: document.getElementById("new-status-color").value,
    description: document.getElementById("new-status-desc").value
  };

  try {
    const res = await authFetch("/api/statuses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      document.getElementById("form-add-status").reset();
      await loadStatuses();
      triggerPackageQuery();
    } else {
      const err = await res.json();
      alert(`שגיאה בהוספת סטטוס: ${err.detail}`);
    }
  } catch (err) {
    console.error("Error creating status:", err);
  }
}

async function deleteCustomStatus(key) {
  if (!confirm(`האם אתה בטוח שברצונך למחוק את הסטטוס המותאם '${key}'?`)) return;
  try {
    const res = await authFetch(`/api/statuses/${key}`, {
      method: "DELETE"
    });
    if (res.ok) {
      await loadStatuses();
      triggerPackageQuery();
    }
  } catch (err) {
    console.error("Error deleting status:", err);
  }
}

function openCameraModal() {
  openModal("modal-camera");
  setTimeout(() => {
    if (!state.html5QrcodeScanner) {
      state.html5QrcodeScanner = new Html5QrcodeScanner("camera-reader", { fps: 10, qrbox: 250 });
      state.html5QrcodeScanner.render((decodedText) => {
        handleScannedBarcode(decodedText);
      });
    }
  }, 300);
}

function closeCameraModal() {
  if (state.html5QrcodeScanner) {
    state.html5QrcodeScanner.clear();
    state.html5QrcodeScanner = null;
  }
  closeModal("modal-camera");
}

function handleScannedBarcode(barcode) {
  if (!barcode) return;
  closeCameraModal();
  document.getElementById("search-keyword").value = barcode;
  triggerPackageQuery();
}

function exportPackagesCSV() {
  if (!state.packages || state.packages.length === 0) {
    alert("אין חבילות זמינות לייצוא.");
    return;
  }

  const headers = ["ברקוד", "UUID", "תיאור הפריט", "שולח", "מקבל", "כתובת הנמען", "טלפון", "נהג", "סטטוס"];
  const rows = state.packages.map(p => [
    p.barcode,
    p.id,
    `"${p.item_name}"`,
    `"${p.sender_name}"`,
    `"${p.recipient_name}"`,
    `"${p.recipient_address}"`,
    p.recipient_phone,
    p.driver_name || "לא שויך נהג",
    p.current_status
  ]);

  let csvContent = "data:text/csv;charset=utf-8,\uFEFF" + [headers.join(","), ...rows.map(e => e.join(","))].join("\n");
  const encodedUri = encodeURI(csvContent);
  const link = document.createElement("a");
  link.setAttribute("href", encodedUri);
  link.setAttribute("download", `WeDelivery_Report_${new Date().toISOString().slice(0, 10)}.csv`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

function openModal(id) {
  const modal = document.getElementById(id);
  if (modal) modal.classList.add("active");
}

function closeModal(id) {
  const modal = document.getElementById(id);
  if (modal) modal.classList.remove("active");
}

function openCreatePackageModal() {
  openModal("modal-create");
}

function openFluidStatusModal() {
  renderFluidStatusManagerList();
  openModal("modal-fluid-status");
}
