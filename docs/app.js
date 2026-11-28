const WEATHER_ENDPOINT = "https://api.open-meteo.com/v1/forecast";
const AQI_ENDPOINT = "https://air-quality-api.open-meteo.com/v1/air-quality";

const state = {
  zone: "all",
  stations: [],
  selectedCode: null,
  sourceLabel: "Snapshot",
  generatedAt: null,
};

const elGrid = document.getElementById("stationGrid");
const elAlertsPanel = document.getElementById("alertsPanel");
const elAlertsList = document.getElementById("alertsList");
const elAlertCount = document.getElementById("alertCount");
const elDetailPanel = document.getElementById("detailPanel");
const elStatusText = document.getElementById("statusText");
const elSourceBadge = document.getElementById("sourceBadge");
const elRefreshBtn = document.getElementById("refreshBtn");

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function classifyImdRain(mm) {
  if (mm < 2.5) return ["Dry / Trace", "none"];
  if (mm < 15.6) return ["Light Rain", "none"];
  if (mm < 64.5) return ["Moderate Rain", "watch"];
  if (mm < 115.6) return ["Heavy Rain", "yellow"];
  if (mm < 204.5) return ["Very Heavy Rain", "orange"];
  return ["Extremely Heavy Rain", "red"];
}

function classifyAqi(aqi) {
  if (aqi <= 50) return ["Good", "none"];
  if (aqi <= 100) return ["Moderate", "watch"];
  if (aqi <= 150) return ["Sensitive Groups", "yellow"];
  if (aqi <= 200) return ["Unhealthy", "orange"];
  if (aqi <= 300) return ["Very Unhealthy", "red"];
  return ["Hazardous", "red"];
}

function buildAdvisories(item) {
  const alerts = [];
  if (["yellow", "orange", "red"].includes(item.rain_level)) {
    alerts.push({
      category: "rain",
      level: item.rain_level,
      title: `IMD ${item.rain_band}`,
      detail: `${item.rain_24h_mm.toFixed(1)} mm expected over the next 24h.`,
    });
  }
  if (["yellow", "orange", "red"].includes(item.aqi_level)) {
    alerts.push({
      category: "aqi",
      level: item.aqi_level,
      title: `Air Quality: ${item.aqi_band}`,
      detail: `US AQI ${Math.round(item.us_aqi)}; reduce prolonged outdoor exertion.`,
    });
  }
  if (item.apparent_temp_c >= 41) {
    alerts.push({
      category: "heat",
      level: "orange",
      title: "High Heat Stress",
      detail: `Feels like ${item.apparent_temp_c.toFixed(1)} C.`,
    });
  } else if (item.apparent_temp_c >= 37.5) {
    alerts.push({
      category: "heat",
      level: "yellow",
      title: "Warm Heat Advisory",
      detail: `Feels like ${item.apparent_temp_c.toFixed(1)} C.`,
    });
  }
  if (item.uv_index >= 8) {
    alerts.push({
      category: "uv",
      level: "yellow",
      title: "Very High UV",
      detail: `UV index ${item.uv_index.toFixed(1)}; midday shade advised.`,
    });
  }
  return alerts;
}

function renderRainSparkline(hourly) {
  if (!Array.isArray(hourly) || hourly.length === 0) {
    return `<div class="muted">No hourly forecast</div>`;
  }
  const values = hourly.slice(0, 24).map((p) => Number(p.rain_mm || 0));
  const maxVal = Math.max(2.0, ...values);
  const w = 240;
  const h = 36;
  const step = w / values.length;
  const bars = values
    .map((v, i) => {
      const barH = Math.max(2, Math.round((v / maxVal) * (h - 4)));
      const x = (i * step + 1).toFixed(1);
      const y = h - barH;
      const bw = Math.max(2, step - 2).toFixed(1);
      const fill = v >= 5 ? "#0e6b4f" : v > 0.2 ? "#4da084" : "#d5e0da";
      return `<rect x="${x}" y="${y}" width="${bw}" height="${barH}" rx="1.5" fill="${fill}" />`;
    })
    .join("");
  return `<svg class="spark-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">${bars}</svg>`;
}

function renderAlerts() {
  const visible = visibleStations();
  const list = [];
  for (const st of visible) {
    for (const a of st.alerts || []) {
      list.push({ ...a, station_code: st.station_code, station_name: st.station_name });
    }
  }
  if (list.length === 0) {
    elAlertsPanel.classList.add("hidden");
    return;
  }
  elAlertsPanel.classList.remove("hidden");
  elAlertCount.textContent = `${list.length} active`;
  elAlertsList.innerHTML = list
    .map(
      (a) => `
      <div class="alert-card">
        <span class="badge badge-${escapeHtml(a.level)}">${escapeHtml(a.level.toUpperCase())}</span>
        <strong>${escapeHtml(a.station_name)} (${escapeHtml(a.station_code)}) · ${escapeHtml(a.title)}</strong>
        <div class="muted">${escapeHtml(a.detail)}</div>
      </div>`
    )
    .join("");
}

function visibleStations() {
  if (state.zone === "all") return state.stations;
  return state.stations.filter((s) => s.zone === state.zone);
}

function renderDetail(station) {
  if (!station) {
    elDetailPanel.classList.add("hidden");
    return;
  }
  elDetailPanel.classList.remove("hidden");
  elDetailPanel.innerHTML = `
    <div class="panel-head">
      <div>
        <h2>${escapeHtml(station.station_name)} (${escapeHtml(station.station_code)}) — ${escapeHtml(station.state)}</h2>
        <div class="muted">Observed ${escapeHtml(station.observed_at)} · Source: ${escapeHtml(station.source)}</div>
      </div>
      <button id="closeDetail" class="close-btn" type="button">Close</button>
    </div>
    <div class="detail-grid">
      <div class="detail-stat"><span>Temperature</span><strong>${station.temp_c.toFixed(1)} °C (feels ${station.apparent_temp_c.toFixed(1)} °C)</strong></div>
      <div class="detail-stat"><span>Rainfall (Now / 24h)</span><strong>${station.rain_now_mm.toFixed(1)} / ${station.rain_24h_mm.toFixed(1)} mm</strong></div>
      <div class="detail-stat"><span>US AQI / EU AQI</span><strong>${Math.round(station.us_aqi)} / ${Math.round(station.eu_aqi)}</strong></div>
      <div class="detail-stat"><span>PM2.5 / PM10</span><strong>${station.pm2_5.toFixed(1)} / ${station.pm10.toFixed(1)} µg/m³</strong></div>
      <div class="detail-stat"><span>NO₂ / Ozone</span><strong>${station.no2.toFixed(1)} / ${station.ozone.toFixed(1)} µg/m³</strong></div>
      <div class="detail-stat"><span>Wind / Gusts / UV</span><strong>${station.wind_kmh.toFixed(1)} / ${station.wind_gust_kmh.toFixed(1)} km/h · UV ${station.uv_index.toFixed(1)}</strong></div>
    </div>
  `;
  document.getElementById("closeDetail").addEventListener("click", () => {
    state.selectedCode = null;
    renderAll();
  });
}

function renderGrid() {
  const list = visibleStations();
  elGrid.innerHTML = list
    .map((st) => {
      const selected = st.station_code === state.selectedCode ? " selected" : "";
      return `
      <article class="card${selected}" data-code="${escapeHtml(st.station_code)}" tabindex="0">
        <div class="card-head">
          <div>
            <div class="station-name">${escapeHtml(st.station_name)}</div>
            <div class="station-meta">${escapeHtml(st.station_code)} · ${escapeHtml(st.state)} · ${st.humidity_pct}% RH</div>
          </div>
          <div class="temp-readout">${st.temp_c.toFixed(1)}°C</div>
        </div>
        <div class="metrics">
          <div>
            <div class="metric-label">24h Rain</div>
            <div class="metric-value">${st.rain_24h_mm.toFixed(1)} mm</div>
            <span class="badge badge-${escapeHtml(st.rain_level)}">${escapeHtml(st.rain_band)}</span>
          </div>
          <div>
            <div class="metric-label">US AQI · PM2.5</div>
            <div class="metric-value">${Math.round(st.us_aqi)} · ${st.pm2_5.toFixed(1)}</div>
            <span class="badge badge-${escapeHtml(st.aqi_level)}">${escapeHtml(st.aqi_band)}</span>
          </div>
        </div>
        <div class="spark-wrap">
          <div class="spark-label">
            <span>Next 24h precipitation</span>
            <span>Peak UV ${st.uv_index.toFixed(1)}</span>
          </div>
          ${renderRainSparkline(st.hourly_rain)}
        </div>
      </article>`;
    })
    .join("");

  for (const card of elGrid.querySelectorAll(".card")) {
    const pick = () => {
      const code = card.dataset.code;
      state.selectedCode = state.selectedCode === code ? null : code;
      renderAll();
    };
    card.addEventListener("click", pick);
    card.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        pick();
      }
    });
  }
}

function renderAll() {
  const selected = state.stations.find((s) => s.station_code === state.selectedCode) || null;
  renderAlerts();
  renderDetail(selected);
  renderGrid();
  elSourceBadge.textContent = state.sourceLabel;
  elStatusText.textContent = state.generatedAt
    ? `Showing ${visibleStations().length} stations · Updated ${state.generatedAt}`
    : `Showing ${visibleStations().length} stations`;
}

async function refreshFromOpenMeteo() {
  if (state.stations.length === 0) return;
  elRefreshBtn.disabled = true;
  elRefreshBtn.textContent = "Refreshing...";
  try {
    const lats = state.stations.map((s) => s.latitude.toFixed(4)).join(",");
    const lons = state.stations.map((s) => s.longitude.toFixed(4)).join(",");

    const wParams = new URLSearchParams({
      latitude: lats,
      longitude: lons,
      current: "temperature_2m,relative_humidity_2m,apparent_temperature,rain,weather_code,wind_speed_10m,wind_gusts_10m",
      hourly: "precipitation,precipitation_probability,uv_index",
      forecast_days: "2",
      timezone: "Asia/Kolkata",
    });
    const aParams = new URLSearchParams({
      latitude: lats,
      longitude: lons,
      current: "us_aqi,european_aqi,pm10,pm2_5,nitrogen_dioxide,ozone",
      timezone: "Asia/Kolkata",
    });

    const [wResp, aResp] = await Promise.all([
      fetch(`${WEATHER_ENDPOINT}?${wParams}`),
      fetch(`${AQI_ENDPOINT}?${aParams}`),
    ]);
    if (!wResp.ok || !aResp.ok) throw new Error("Open-Meteo request failed");

    const wList = await wResp.json();
    const aList = await aResp.json();

    state.stations = state.stations.map((base, idx) => {
      const w = Array.isArray(wList) ? wList[idx] : wList;
      const a = Array.isArray(aList) ? aList[idx] : aList;
      const wc = w.current || {};
      const ac = a.current || {};
      const curTime = wc.time || base.observed_at;
      const times = (w.hourly && w.hourly.time) || [];
      const precips = (w.hourly && w.hourly.precipitation) || [];
      const probs = (w.hourly && w.hourly.precipitation_probability) || [];
      const uvs = (w.hourly && w.hourly.uv_index) || [];

      const prefix = String(curTime).slice(0, 13);
      let start = times.findIndex((t) => t.startsWith(prefix) || t >= curTime);
      if (start < 0) start = 0;

      const hourly = [];
      let peakUv = 0;
      for (let i = start; i < Math.min(times.length, start + 24); i += 1) {
        const rainMm = Number(precips[i] || 0);
        peakUv = Math.max(peakUv, Number(uvs[i] || 0));
        hourly.push({
          time_iso: times[i],
          rain_mm: Number(rainMm.toFixed(2)),
          precip_prob: Number(probs[i] || 0),
        });
      }

      const rain24h = Number(hourly.reduce((sum, p) => sum + p.rain_mm, 0).toFixed(1));
      const usAqi = Number(ac.us_aqi || 0);
      const [rainBand, rainLevel] = classifyImdRain(rain24h);
      const [aqiBand, aqiLevel] = classifyAqi(usAqi);

      const updated = {
        ...base,
        observed_at: `${curTime}+05:30`,
        source: "open-meteo-live",
        temp_c: Number((wc.temperature_2m || 0).toFixed(1)),
        apparent_temp_c: Number((wc.apparent_temperature || 0).toFixed(1)),
        humidity_pct: Math.round(Number(wc.relative_humidity_2m || 0)),
        wind_kmh: Number((wc.wind_speed_10m || 0).toFixed(1)),
        wind_gust_kmh: Number((wc.wind_gusts_10m || 0).toFixed(1)),
        rain_now_mm: Number((wc.rain || 0).toFixed(1)),
        rain_24h_mm: rain24h,
        uv_index: Number(peakUv.toFixed(1)),
        us_aqi: Number(usAqi.toFixed(1)),
        eu_aqi: Number((ac.european_aqi || 0).toFixed(1)),
        pm2_5: Number((ac.pm2_5 || 0).toFixed(1)),
        pm10: Number((ac.pm10 || 0).toFixed(1)),
        no2: Number((ac.nitrogen_dioxide || 0).toFixed(1)),
        ozone: Number((ac.ozone || 0).toFixed(1)),
        rain_band: rainBand,
        rain_level: rainLevel,
        aqi_band: aqiBand,
        aqi_level: aqiLevel,
        hourly_rain: hourly,
      };
      updated.alerts = buildAdvisories(updated);
      return updated;
    });

    state.sourceLabel = "Live Open-Meteo";
    state.generatedAt = new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) + " IST";
    renderAll();
  } catch (err) {
    elStatusText.textContent = `Live refresh failed (${err.message}); showing cached snapshot.`;
  } finally {
    elRefreshBtn.disabled = false;
    elRefreshBtn.textContent = "Refresh Live";
  }
}

async function init() {
  for (const tab of document.querySelectorAll(".tab")) {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      state.zone = tab.dataset.zone;
      renderAll();
    });
  }
  elRefreshBtn.addEventListener("click", refreshFromOpenMeteo);

  try {
    const resp = await fetch("data/latest.json", { cache: "no-store" });
    const data = await resp.json();
    state.stations = data.stations || [];
    state.generatedAt = data.generated_at || null;
    state.sourceLabel = "Saved Snapshot";
    renderAll();
  } catch (err) {
    elStatusText.textContent = `Could not load snapshot: ${err.message}`;
  }
}

init();
