const PEKANBARU = [0.5071, 101.4478];
const ROUTE_COLORS = ["#0e6c4d", "#3a83ef", "#8b5cf6"];

const DEMO_SCENARIOS = [
  {
    label: "Skenario 1: Sudirman → Panam (Cuaca Live)",
    origin: { lat: 0.5071, lng: 101.4478 },
    destination: { lat: 0.4648, lng: 101.3800 },
    weatherMode: "live",
  },
  {
    label: "Skenario 2: Mall SKA → Rumbai (Simulasi Hujan Deras)",
    origin: { lat: 0.4995, lng: 101.4184 },
    destination: { lat: 0.5565, lng: 101.4355 },
    weatherMode: "rain_heavy",
  },
  {
    label: "Skenario 3: Bandara SSK II → Jl. Riau (Simulasi Hujan Ringan)",
    origin: { lat: 0.4609, lng: 101.4446 },
    destination: { lat: 0.5262, lng: 101.4150 },
    weatherMode: "rain_light",
  },
];

const FLOOD_SEVERITY_COLORS = {
  high: "#d93829",
  medium: "#d97706",
  low: "#ca8a04",
};

const TRAFFIC_SEVERITY_COLORS = {
  high: "#7c3aed",
  medium: "#9333ea",
  low: "#a855f7",
};

const SEVERITY_LABELS = {
  high: "Tinggi",
  medium: "Sedang",
  low: "Rendah",
};

const map = L.map("map", { zoomControl: false }).setView(PEKANBARU, 12);
L.control.zoom({ position: "bottomright" }).addTo(map);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; OpenStreetMap contributors",
}).addTo(map);

const floodLayerGroup = L.layerGroup();
const trafficLayerGroup = L.layerGroup().addTo(map);

const state = {
  origin: null,
  destination: null,
  originMarker: null,
  destinationMarker: null,
  routeLayers: [],
  routes: [],
  weather: null,
  selectedRouteIndex: null,
  floodVisible: false,
  trafficVisible: true,
  activeScenarioLabel: null,
};

const originValue = document.querySelector("#origin-value");
const destinationValue = document.querySelector("#destination-value");
const findButton = document.querySelector("#find-routes");
const resetButton = document.querySelector("#reset-map");
const toggleFloodButton = document.querySelector("#toggle-flood");
const toggleTrafficButton = document.querySelector("#toggle-traffic");
const statusMessage = document.querySelector("#status-message");
const routeLoading = document.querySelector("#route-loading");
const routeList = document.querySelector("#route-list");
const routeCount = document.querySelector("#route-count");
const weatherModeSelect = document.querySelector("#weather-mode");
const weatherCondition = document.querySelector("#weather-condition");
const weatherBadge = document.querySelector("#weather-badge");
const weatherTemp = document.querySelector("#weather-temp");
const weatherRain = document.querySelector("#weather-rain");
const weatherWind = document.querySelector("#weather-wind");
const weatherNotice = document.querySelector("#weather-notice");
const weatherBarIcon = document.querySelector("#weather-bar-icon");
const weatherBarSummary = document.querySelector("#weather-bar-summary");
const weatherBarSource = document.querySelector("#weather-bar-source");
const floodChip = document.querySelector("#flood-chip");
const floodNoticeText = document.querySelector("#flood-notice-text");
const aiPanel = document.querySelector("#ai-panel");
const aiLoading = document.querySelector("#ai-loading");
const aiProviderBadge = document.querySelector("#ai-provider-badge");
const aiExplanationText = document.querySelector("#ai-explanation-text");
const aiNotice = document.querySelector("#ai-notice");

function escapeHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatPoint(point) {
  return `${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`;
}

function setStatus(message, variant = "") {
  statusMessage.textContent = message;
  statusMessage.className = `status-message ${variant}`.trim();
}

function createMarker(point, color, label) {
  return L.circleMarker(point, {
    radius: 9,
    color: "#ffffff",
    weight: 3,
    fillColor: color,
    fillOpacity: 1,
  })
    .addTo(map)
    .bindTooltip(label, { direction: "top", offset: [0, -9] });
}

function updateControls(showReadyMessage = true) {
  const ready = Boolean(state.origin && state.destination);
  findButton.disabled = !ready;
  if (ready && showReadyMessage) {
    setStatus("Dua titik siap. Tekan Cari & Analisis Rute.");
  }
}

function clearAiPanel() {
  aiPanel.hidden = true;
  aiLoading.hidden = true;
  aiExplanationText.textContent = "";
  aiNotice.textContent = "";
  aiProviderBadge.textContent = "Menunggu";
  aiProviderBadge.className = "pill-badge neutral";
}

function clearRoutes() {
  state.routeLayers.forEach((layer) => map.removeLayer(layer));
  state.routeLayers = [];
  state.routes = [];
  state.selectedRouteIndex = null;
  routeCount.textContent = "";
  routeList.innerHTML =
    '<div class="empty-state">Rute yang diurutkan dari risiko terendah akan tampil setelah Anda memilih dua titik atau menjalankan skenario demo.</div>';
  clearAiPanel();
}

function setPoint(type, point, suppressClearNotice = false) {
  clearRoutes();
  const isOrigin = type === "origin";
  const markerProperty = isOrigin ? "originMarker" : "destinationMarker";
  const pointProperty = isOrigin ? "origin" : "destination";

  if (state[markerProperty]) map.removeLayer(state[markerProperty]);
  state[pointProperty] = point;
  state[markerProperty] = createMarker(
    point,
    isOrigin ? "#0e6c4d" : "#ed6e3f",
    isOrigin ? "Titik Asal" : "Titik Tujuan"
  );
  (isOrigin ? originValue : destinationValue).textContent = formatPoint(point);

  if (!suppressClearNotice) {
    if (isOrigin) {
      setStatus("Titik asal dipilih. Klik peta lagi untuk menentukan titik tujuan.");
    } else {
      setStatus("Dua titik siap. Tekan Cari & Analisis Rute.");
    }
  }
  updateControls(false);
}

map.on("click", (event) => {
  state.activeScenarioLabel = null;
  if (!state.origin) {
    setPoint("origin", event.latlng);
  } else if (!state.destination) {
    setPoint("destination", event.latlng);
  } else {
    setPoint("origin", event.latlng);
    if (state.destinationMarker) map.removeLayer(state.destinationMarker);
    state.destination = null;
    state.destinationMarker = null;
    destinationValue.textContent = "Belum dipilih";
    findButton.disabled = true;
  }
});

function setFloodVisibility(visible, reasonLabel = null) {
  state.floodVisible = visible;
  if (visible) {
    if (!map.hasLayer(floodLayerGroup)) floodLayerGroup.addTo(map);
    toggleFloodButton.textContent = "Sembunyikan titik banjir";
    toggleFloodButton.setAttribute("aria-pressed", "true");
    floodChip.textContent = reasonLabel || "Titik banjir: Aktif (Historis/Simulasi)";
    floodChip.classList.add("active");
  } else {
    if (map.hasLayer(floodLayerGroup)) map.removeLayer(floodLayerGroup);
    toggleFloodButton.textContent = "Tampilkan titik banjir";
    toggleFloodButton.setAttribute("aria-pressed", "false");
    floodChip.textContent = reasonLabel || "Titik banjir: Nonaktif (Tidak Hujan)";
    floodChip.classList.remove("active");
  }
}

function getWeatherEmoji(weather) {
  if (weather.is_fallback) return "⚠️";
  if (weather.rain_level === "heavy") return "⛈️";
  if (weather.rain_level === "moderate") return "🌧️";
  if (weather.rain_level === "light") return "🌦️";
  if ((weather.condition_label || "").toLowerCase().includes("cerah")) return "☀️";
  return "⛅";
}

function renderWeather(weather) {
  state.weather = weather;
  const conditionText = weather.condition_label || "Tidak diketahui";
  const tempText =
    weather.temperature_c !== null && weather.temperature_c !== undefined
      ? `${weather.temperature_c}°C`
      : "--°C";
  const rainText =
    weather.precipitation_mm !== null && weather.precipitation_mm !== undefined
      ? `${weather.precipitation_mm} mm`
      : "-- mm";
  const windText =
    weather.wind_speed_kmh !== null && weather.wind_speed_kmh !== undefined
      ? `${weather.wind_speed_kmh} km/j`
      : "-- km/j";

  weatherCondition.textContent = conditionText;
  weatherTemp.textContent = `Suhu: ${tempText}`;
  weatherRain.textContent = `Hujan: ${rainText}`;
  weatherWind.textContent = `Angin: ${windText}`;
  weatherNotice.textContent = weather.notice || "";

  let badgeLabel = "Live · Open-Meteo";
  let badgeClass = "pill-badge good";
  if (weather.is_fallback) {
    badgeLabel = "Fallback Aman";
    badgeClass = "pill-badge warn";
  } else if (weather.is_simulated) {
    badgeLabel = "Simulasi Demo";
    badgeClass = "pill-badge medium";
  } else if (weather.rain_level !== "none") {
    badgeLabel = "Live · Hujan";
    badgeClass = "pill-badge medium";
  }

  weatherBadge.textContent = badgeLabel;
  weatherBadge.className = badgeClass;

  // Update bar cuaca sekarang di bagian atas peta.
  weatherBarIcon.textContent = getWeatherEmoji(weather);
  weatherBarSummary.textContent = `${conditionText} · ${tempText} · Curah hujan ${rainText} · Angin ${windText}`;
  weatherBarSource.textContent = badgeLabel;
  weatherBarSource.className = badgeClass;

  // Matikan titik banjir otomatis bila tidak hujan (atau setelah hujan berhenti / tanpa risiko banjir).
  const isRaining = weather.rain_level && weather.rain_level !== "none";
  if (isRaining) {
    setFloodVisibility(true, "Titik banjir: Aktif (Hujan)");
  } else {
    setFloodVisibility(false, "Titik banjir: Nonaktif (Tidak Hujan)");
  }
}

async function loadWeather() {
  const mode = weatherModeSelect.value;
  weatherCondition.textContent = "Memuat cuaca…";
  weatherBarSummary.textContent = "Memuat prakiraan cuaca Pekanbaru…";
  try {
    const response = await fetch(`/api/weather?weather_mode=${encodeURIComponent(mode)}`);
    if (!response.ok) throw new Error("Gagal mengambil data cuaca.");
    const weather = await response.json();
    renderWeather(weather);
  } catch (_error) {
    renderWeather({
      is_fallback: true,
      is_simulated: false,
      condition_label: "Cuaca tidak tersedia (mode aman)",
      rain_level: "none",
      notice: "Koneksi ke layanan cuaca gagal. Analisis rute tetap berjalan dengan kondisi aman dasar.",
    });
  }
}

function drawSpotDataset(layerGroup, dataset, colorMap, badgeText) {
  layerGroup.clearLayers();

  (dataset.spots || []).forEach((spot) => {
    const color = colorMap[spot.severity] || "#d97706";
    const severityLabel = SEVERITY_LABELS[spot.severity] || spot.severity;

    L.circle([spot.lat, spot.lng], {
      radius: spot.radius_meters,
      color,
      weight: 1,
      opacity: 0.5,
      fillColor: color,
      fillOpacity: 0.13,
      interactive: false,
    }).addTo(layerGroup);

    const marker = L.circleMarker([spot.lat, spot.lng], {
      radius: 7,
      color: "#ffffff",
      weight: 2,
      fillColor: color,
      fillOpacity: 0.92,
    }).addTo(layerGroup);

    const popupHtml = `
      <div style="font-family: Inter, sans-serif; max-width: 245px; font-size: 12px; line-height: 1.45;">
        <strong style="display:block; margin-bottom:3px;">${escapeHtml(spot.name)}</strong>
        <span style="display:inline-block; margin-bottom:5px; padding:2px 6px; border-radius:999px; background:#fef3d6; color:#8b5300; font-size:10px; font-weight:700;">
          ${escapeHtml(badgeText)}: ${escapeHtml(severityLabel)} · Simulasi
        </span>
        <div style="color:#475569;">Area: ${escapeHtml(spot.area)} (radius ${escapeHtml(spot.radius_meters)} m)</div>
        <div style="margin-top:4px;">${escapeHtml(spot.historical_notes)}</div>
      </div>
    `;
    marker.bindPopup(popupHtml);
  });
}

async function loadFloodSpots() {
  try {
    const response = await fetch("/api/flood-spots");
    if (!response.ok) throw new Error("Gagal memuat titik rawan banjir.");
    const dataset = await response.json();
    drawSpotDataset(floodLayerGroup, dataset, FLOOD_SEVERITY_COLORS, "Rawan Banjir");
  } catch (_error) {
    floodNoticeText.textContent =
      "Dataset titik rawan banjir tidak berhasil dimuat, namun pencarian rute tetap dapat dicoba.";
  }
}

async function loadTrafficSpots() {
  try {
    const response = await fetch("/api/traffic-spots");
    if (!response.ok) throw new Error("Gagal memuat titik rawan macet.");
    const dataset = await response.json();
    drawSpotDataset(trafficLayerGroup, dataset, TRAFFIC_SEVERITY_COLORS, "Rawan Macet");
  } catch (_error) {
    // Tetap biarkan pencarian rute berjalan meski dataset macet gagal dimuat.
  }
}

function drawRoutes(routes) {
  state.routeLayers = routes.map((route, index) => {
    const latLngs = route.geometry.coordinates.map(([lng, lat]) => [lat, lng]);
    const color = ROUTE_COLORS[index % ROUTE_COLORS.length];
    const layer = L.polyline(latLngs, {
      color,
      weight: index === 0 ? 6 : 4,
      opacity: index === 0 ? 0.95 : 0.65,
    }).addTo(map);
    layer.on("click", () => selectRoute(index));
    return layer;
  });

  if (state.routeLayers.length > 0) {
    const allLines = L.featureGroup(state.routeLayers);
    map.fitBounds(allLines.getBounds(), { padding: [55, 55] });
  }
}

function riskBadgeClass(category) {
  if (category === "Rendah") return "low";
  if (category === "Sedang") return "medium";
  return "high";
}

function renderRouteCards() {
  routeCount.textContent = `${state.routes.length} rute dianalisis`;
  routeList.innerHTML = state.routes
    .map((route, index) => {
      const isSelected = index === state.selectedRouteIndex;
      const badgeClass = riskBadgeClass(route.risk_category);
      const factorsHtml = (route.risk_factors || [])
        .map((factor) => `<li>${escapeHtml(factor)}</li>`)
        .join("");

      return `
        <button class="route-card ${isSelected ? "active" : ""}" type="button" data-route-index="${index}">
          <span class="route-card-top">
            <span class="route-title-group">
              <span class="route-card-name">#${escapeHtml(route.rank)} · ${escapeHtml(route.name)}</span>
              ${route.is_recommended ? '<span class="best-badge">REKOMENDASI TERBAIK</span>' : ""}
            </span>
            <span class="pill-badge ${badgeClass}">${escapeHtml(route.risk_category)}</span>
          </span>
          <span class="route-meta">
            <span>${escapeHtml(route.distance_km)} km · ~${escapeHtml(route.avg_speed_kmh)} km/j</span>
            <strong>~${escapeHtml(route.duration_minutes)} mnt</strong>
          </span>
          <span class="score-grid">
            <span class="score-cell">
              <span>SKOR TOTAL</span>
              <strong>${escapeHtml(route.total_risk_score)}/100</strong>
            </span>
            <span class="score-cell">
              <span>BANJIR</span>
              <strong>${escapeHtml(route.flood_risk_score)}</strong>
            </span>
            <span class="score-cell">
              <span>KEMACETAN</span>
              <strong>${escapeHtml(route.congestion_risk_score)}</strong>
            </span>
          </span>
          ${isSelected && factorsHtml ? `<ul class="factor-list">${factorsHtml}</ul>` : ""}
        </button>
      `;
    })
    .join("");

  routeList.querySelectorAll("[data-route-index]").forEach((button) => {
    button.addEventListener("click", () => selectRoute(Number(button.dataset.routeIndex)));
  });
}

function selectRoute(index) {
  state.selectedRouteIndex = index;
  state.routeLayers.forEach((layer, routeIndex) => {
    const selected = routeIndex === index;
    layer.setStyle({ weight: selected ? 7 : 3.5, opacity: selected ? 1 : 0.35 });
    if (selected) layer.bringToFront();
  });
  renderRouteCards();
}

async function fetchAiExplanation(weather, routes) {
  aiPanel.hidden = false;
  aiLoading.hidden = false;
  aiExplanationText.textContent = "";
  aiNotice.textContent = "";
  aiProviderBadge.textContent = "Memproses";
  aiProviderBadge.className = "pill-badge neutral";

  try {
    const response = await fetch("/api/explain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        weather,
        routes,
        scenario_label: state.activeScenarioLabel,
      }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "Gagal memuat penjelasan AI.");

    aiExplanationText.textContent = payload.explanation;
    aiNotice.textContent = payload.notice || "";
    aiProviderBadge.textContent = payload.provider_label || "Ringkasan";
    aiProviderBadge.className =
      payload.provider === "gemini"
        ? "pill-badge good"
        : payload.provider === "groq"
          ? "pill-badge medium"
          : "pill-badge neutral";
  } catch (error) {
    aiProviderBadge.textContent = "Lokal (Fallback)";
    aiProviderBadge.className = "pill-badge warn";
    const best = routes[0];
    aiExplanationText.textContent = best
      ? `${best.name} menjadi rekomendasi utama karena memiliki skor risiko terendah (${best.total_risk_score}/100, kategori ${best.risk_category}) dengan jarak ${best.distance_km} km dan estimasi ${best.duration_minutes} menit.`
      : "Penjelasan AI gagal dimuat.";
    aiNotice.textContent = error.message;
  } finally {
    aiLoading.hidden = true;
  }
}

async function fetchRoutes() {
  if (!state.origin || !state.destination) return;

  clearRoutes();
  findButton.disabled = true;
  routeLoading.hidden = false;
  setStatus("Mengambil rute OSRM, cuaca, dan menghitung risiko…", "loading");

  const params = new URLSearchParams({
    source_lat: state.origin.lat,
    source_lng: state.origin.lng,
    destination_lat: state.destination.lat,
    destination_lng: state.destination.lng,
    weather_mode: weatherModeSelect.value,
  });

  try {
    const response = await fetch(`/api/routes?${params.toString()}`);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "Gagal mencari rute.");

    if (payload.weather) renderWeather(payload.weather);
    state.routes = payload.routes || [];
    drawRoutes(state.routes);
    selectRoute(0);

    // Jika rute terpilih tidak memiliki risiko banjir sama sekali pada cuaca live, pastikan chip jelas.
    const best = state.routes[0];
    if (payload.weather?.rain_level !== "none" && state.routes.every((r) => r.flood_risk_score === 0)) {
      setFloodVisibility(false, "Titik banjir: Nonaktif (Rute aman)");
    }

    setStatus(
      best
        ? `${state.routes.length} rute dianalisis. Rekomendasi terbaik: ${best.name} (skor ${best.total_risk_score}/100).`
        : "Rute ditemukan."
    );

    routeLoading.hidden = true;
    await fetchAiExplanation(payload.weather, state.routes);
  } catch (error) {
    routeLoading.hidden = true;
    routeList.innerHTML =
      '<div class="empty-state">Rute tidak tersedia. Periksa koneksi internet dan pastikan kedua titik berada di jalan yang dapat dilalui kendaraan.</div>';
    setStatus(error.message, "error");
  } finally {
    updateControls(false);
  }
}

function resetMap() {
  ["originMarker", "destinationMarker"].forEach((property) => {
    if (state[property]) map.removeLayer(state[property]);
  });
  state.origin = null;
  state.destination = null;
  state.originMarker = null;
  state.destinationMarker = null;
  state.activeScenarioLabel = null;
  originValue.textContent = "Belum dipilih";
  destinationValue.textContent = "Belum dipilih";
  clearRoutes();
  findButton.disabled = true;
  map.setView(PEKANBARU, 12);
  if (state.weather) renderWeather(state.weather);
  setStatus("Klik peta untuk menentukan titik asal.");
}

function toggleFloodMarkers() {
  setFloodVisibility(
    !state.floodVisible,
    !state.floodVisible ? "Titik banjir: Ditampilkan manual" : "Titik banjir: Disembunyikan"
  );
}

function toggleTrafficMarkers() {
  state.trafficVisible = !state.trafficVisible;
  if (state.trafficVisible) {
    trafficLayerGroup.addTo(map);
    toggleTrafficButton.textContent = "Sembunyikan titik macet";
    toggleTrafficButton.setAttribute("aria-pressed", "true");
  } else {
    map.removeLayer(trafficLayerGroup);
    toggleTrafficButton.textContent = "Tampilkan titik macet";
    toggleTrafficButton.setAttribute("aria-pressed", "false");
  }
}

async function runDemoScenario(index) {
  const scenario = DEMO_SCENARIOS[index];
  if (!scenario) return;

  state.activeScenarioLabel = scenario.label;
  weatherModeSelect.value = scenario.weatherMode;
  setPoint("origin", scenario.origin, true);
  setPoint("destination", scenario.destination, true);
  await fetchRoutes();
}

findButton.addEventListener("click", () => {
  state.activeScenarioLabel = null;
  fetchRoutes();
});
resetButton.addEventListener("click", resetMap);
toggleFloodButton.addEventListener("click", toggleFloodMarkers);
toggleTrafficButton.addEventListener("click", toggleTrafficMarkers);
weatherModeSelect.addEventListener("change", () => {
  loadWeather();
  if (state.origin && state.destination && state.routes.length > 0) {
    fetchRoutes();
  }
});

document.querySelectorAll("[data-scenario]").forEach((button) => {
  button.addEventListener("click", () => runDemoScenario(Number(button.dataset.scenario)));
});

loadWeather();
loadFloodSpots();
loadTrafficSpots();
