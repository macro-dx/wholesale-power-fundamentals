(function () {
  "use strict";

  const NOTES = {
    scope:
      "Constructs 24-hour seasonal pricing shapes and 12-month forward curves across 6 US ISO hubs. Computes implied market heat rates, CCGT and peaker spark spreads, 4-hour battery storage (TB4) arbitrage, and zonal transmission basis.",
    desk:
      "Built for power trading, commercial structuring, project economics, and wholesale credit desks pricing PPA shapes, evaluating battery storage economics, and monitoring congestion basis between renewable zones and load centers.",
    limits:
      "Hourly shapes represent seasonal expected profiles rather than real-time scarcity spikes (such as ORDC adders or winter freeze events). Curves are calibrated to public fuel and ISO benchmarks rather than proprietary broker marks.",
  };

  let universe = null;
  let activeHubId = "ERCOT_HOU";
  let activeSeason = "summer";

  const overrides = {
    gasShock: 0.0,
    loadShock: 0.0,
    ccgtHr: 7.0,
    bessRte: 0.85,
  };

  const CCGT_VOM = 3.0;
  const PEAKER_HR = 10.0;
  const PEAKER_VOM = 4.5;

  function normCdf(x) {
    const t = 1 / (1 + 0.2316419 * Math.abs(x));
    const d = 0.3989423 * Math.exp((-x * x) / 2);
    const p =
      d *
      t *
      (0.3193815 +
        t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return x > 0 ? 1 - p : p;
  }

  function kirkSpreadOption(fPower, fGas, hr, vomAndCarbon, volP, volG, corr, tenor, rf) {
    const strikeFuel = Math.max(0.01, hr * Math.max(fGas, 0.05));
    const kTotal = strikeFuel + Math.max(0, vomAndCarbon);
    const intrinsic = Math.max(0, fPower - kTotal);
    if (fPower <= 0.05 || tenor <= 1e-6) return intrinsic;
    const fEff = fPower / kTotal;
    const w = strikeFuel / kTotal;
    const varEff = volP * volP + (w * volG) * (w * volG) - 2 * corr * volP * (w * volG);
    const sig = Math.sqrt(Math.max(varEff, 1e-6));
    const rt = Math.sqrt(tenor);
    const d1 = (Math.log(Math.max(fEff, 1e-6)) + 0.5 * sig * sig * tenor) / (sig * rt);
    const d2 = d1 - sig * rt;
    const df = Math.exp(-rf * tenor);
    const val = df * (fPower * normCdf(d1) - kTotal * normCdf(d2));
    return Math.max(intrinsic, val);
  }

  function computeAdjustedSeason(hub, seasonKey) {
    const base = hub.seasons[seasonKey];
    const gasShock = overrides.gasShock;
    const loadShock = overrides.loadShock;
    const ccgtHr = overrides.ccgtHr;
    const rte = overrides.bessRte;

    const deliveredGas = Math.max(0.25, base.delivered_gas_usd + gasShock);
    const loadMult = 1 + (loadShock / 100) * 1.45;
    const hrs = base.hourly_lmp.map((p0, idx) => {
      const isPeak = idx >= 6 && idx <= 21;
      const peakConv = 1 + (isPeak ? 0.28 * (loadShock / 100) : 0);
      return Number(((p0 + gasShock * 7.6) * loadMult * peakConv).toFixed(2));
    });

    const onPeak = hrs.slice(6, 22).reduce((a, b) => a + b, 0) / 16;
    const offPeak = [...hrs.slice(0, 6), ...hrs.slice(22)].reduce((a, b) => a + b, 0) / 8;
    const carbon = hub.carbon_adder_mwh || 0;
    const ccgtMc = deliveredGas * ccgtHr + CCGT_VOM + carbon;
    const peakerMc = deliveredGas * PEAKER_HR + PEAKER_VOM + carbon;
    const ccgtSpark = onPeak - ccgtMc;
    const peakerSpark = Math.max(0, onPeak - peakerMc);

    const kirkOpt = kirkSpreadOption(
      onPeak,
      deliveredGas,
      ccgtHr,
      CCGT_VOM + carbon,
      0.66,
      0.48,
      0.62,
      0.25,
      universe.rf_rate || 0.043
    );

    const sorted = [...hrs].sort((a, b) => a - b);
    const bot4 = sorted.slice(0, 4).reduce((a, b) => a + b, 0) / 4;
    const top4 = sorted.slice(-4).reduce((a, b) => a + b, 0) / 4;
    const tb4 = Math.max(0, top4 - bot4 / Math.max(rte, 0.5));
    const bessKwMo = (tb4 * 4 * 25) / 1000;
    const ihr = onPeak / deliveredGas;

    const crrMult = Math.max(0.5, 1 + (loadShock / 100) * 1.2);
    const crrBasis = base.crr_basis * crrMult;
    const crrP95 = base.crr_p95 * crrMult;
    const crrAnnual = crrBasis * 8760;

    return {
      hrs,
      deliveredGas,
      onPeak,
      offPeak,
      ccgtMc,
      peakerMc,
      ccgtSpark,
      peakerSpark,
      kirkOpt,
      tb4,
      bessKwMo,
      ihr,
      crrBasis,
      crrP95,
      crrAnnual,
    };
  }

  function computeAdjustedForward(hub) {
    const gasShock = overrides.gasShock;
    const loadMult = 1 + (overrides.loadShock / 100) * 1.35;
    const carbon = hub.carbon_adder_mwh || 0;
    return hub.forward_curve.map((pt) => {
      const gas = Math.max(0.25, pt.delivered_gas + gasShock);
      const lmp = Math.max(5, (pt.on_peak_lmp + gasShock * 7.4) * loadMult);
      const ccgtMc = gas * overrides.ccgtHr + CCGT_VOM + carbon;
      return {
        month: pt.month,
        lmp,
        gas,
        spark: lmp - ccgtMc,
        ihr: lmp / gas,
      };
    });
  }

  function renderHubStrip() {
    const strip = document.getElementById("hub-strip");
    strip.innerHTML = "";
    universe.hubs.forEach((h) => {
      const m = computeAdjustedSeason(h, activeSeason);
      const isActive = h.id === activeHubId;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "hub-tile" + (isActive ? " active" : "");
      btn.setAttribute("role", "option");
      btn.setAttribute("aria-selected", String(isActive));
      btn.innerHTML = `
        <div class="hub-tile-top mono">
          <span>${h.iso}</span>
          <span>$${m.onPeak.toFixed(0)}</span>
        </div>
        <div class="hub-tile-name">${h.short}</div>
      `;
      btn.addEventListener("click", () => {
        activeHubId = h.id;
        renderAll();
      });
      strip.appendChild(btn);
    });
  }

  function renderShapeChart(m) {
    const W = 680;
    const H = 285;
    const pad = { top: 20, right: 18, bottom: 30, left: 48 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const minV = Math.min(0, ...m.hrs) - 6;
    const maxV = Math.max(...m.hrs, m.peakerMc) * 1.08;
    const xS = (i) => pad.left + (i / 23) * plotW;
    const yS = (v) => pad.top + plotH - ((v - minV) / Math.max(maxV - minV, 1)) * plotH;

    const path = m.hrs
      .map((v, i) => `${i === 0 ? "M" : "L"}${xS(i).toFixed(1)},${yS(v).toFixed(1)}`)
      .join(" ");
    const zeroY = yS(Math.max(0, minV)).toFixed(1);
    const area = `${path} L${xS(23).toFixed(1)},${zeroY} L${xS(0).toFixed(1)},${zeroY} Z`;
    const yCcgt = yS(m.ccgtMc).toFixed(1);
    const yCt = yS(m.peakerMc).toFixed(1);

    document.getElementById("shape-chart").innerHTML = `
      <svg id="shape-svg" viewBox="0 0 ${W} ${H}">
        <defs>
          <linearGradient id="forestArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#142921" stop-opacity="0.16" />
            <stop offset="100%" stop-color="#142921" stop-opacity="0.01" />
          </linearGradient>
        </defs>
        <line x1="${pad.left}" y1="${pad.top}" x2="${W - pad.right}" y2="${pad.top}" stroke="#E3DFDA" />
        <line x1="${pad.left}" y1="${pad.top + plotH / 2}" x2="${W - pad.right}" y2="${pad.top + plotH / 2}" stroke="#E3DFDA" />
        <line x1="${pad.left}" y1="${pad.top + plotH}" x2="${W - pad.right}" y2="${pad.top + plotH}" stroke="#D4CFC9" />
        <path d="${area}" fill="url(#forestArea)" />
        <line x1="${pad.left}" y1="${yCcgt}" x2="${W - pad.right}" y2="${yCcgt}" stroke="#15803D" stroke-width="1.4" stroke-dasharray="5 4" />
        <line x1="${pad.left}" y1="${yCt}" x2="${W - pad.right}" y2="${yCt}" stroke="#B45309" stroke-width="1.4" stroke-dasharray="2 3" />
        <path d="${path}" fill="none" stroke="#142921" stroke-width="2.4" />
        <line id="sh-line" x1="${xS(15).toFixed(1)}" y1="${pad.top}" x2="${xS(15).toFixed(1)}" y2="${pad.top + plotH}" stroke="#142921" stroke-opacity="0.3" />
        <circle id="sh-dot" cx="${xS(15).toFixed(1)}" cy="${yS(m.hrs[15]).toFixed(1)}" r="5" fill="#142921" stroke="#FAF9F6" stroke-width="2" />
        <text x="${pad.left - 8}" y="${pad.top + 4}" text-anchor="end" font-size="11" fill="#52605A">$${maxV.toFixed(0)}</text>
        <text x="${pad.left - 8}" y="${pad.top + plotH}" text-anchor="end" font-size="11" fill="#52605A">$${minV.toFixed(0)}</text>
        <text x="${xS(0)}" y="${H - 6}" text-anchor="start" font-size="11" fill="#52605A">HE1</text>
        <text x="${xS(7)}" y="${H - 6}" text-anchor="middle" font-size="11" fill="#52605A">HE8</text>
        <text x="${xS(15)}" y="${H - 6}" text-anchor="middle" font-size="11" fill="#52605A">HE16</text>
        <text x="${xS(23)}" y="${H - 6}" text-anchor="end" font-size="11" fill="#52605A">HE24</text>
      </svg>
    `;

    const svg = document.getElementById("shape-svg");
    const setHr = (idx) => {
      const lmp = m.hrs[idx];
      const x = xS(idx).toFixed(1);
      document.getElementById("sh-line").setAttribute("x1", x);
      document.getElementById("sh-line").setAttribute("x2", x);
      document.getElementById("sh-dot").setAttribute("cx", x);
      document.getElementById("sh-dot").setAttribute("cy", yS(lmp).toFixed(1));
      const sp = lmp - m.ccgtMc;
      const status =
        lmp > m.peakerMc
          ? "Peaker & CCGT In-the-Money"
          : lmp > m.ccgtMc
          ? "CCGT In-the-Money"
          : "BESS Charge Window";
      document.getElementById("shape-readout").textContent =
        `HE${idx + 1} | LMP $${lmp.toFixed(1)}/MWh | CCGT Spark ${sp >= 0 ? "+" : ""}$${sp.toFixed(1)} | ${status}`;
    };
    setHr(15);
    svg.addEventListener("pointermove", (e) => {
      const r = svg.getBoundingClientRect();
      const rel = ((e.clientX - r.left) / r.width) * W;
      const idx = Math.max(0, Math.min(23, Math.round(((rel - pad.left) / plotW) * 23)));
      setHr(idx);
    });
  }

  function renderFwdChart(fwd) {
    const W = 580;
    const H = 220;
    const pad = { top: 18, right: 16, bottom: 28, left: 46 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const maxV = Math.max(...fwd.map((x) => x.lmp)) * 1.12;
    const xS = (i) => pad.left + (i / 11) * plotW;
    const yS = (v) => pad.top + plotH - (Math.max(0, v) / maxV) * plotH;

    const bars = fwd
      .map((pt, i) => {
        const sp = Math.max(0, pt.spark);
        const bw = 22;
        const x = xS(i) - bw / 2;
        const y = yS(sp);
        const h = pad.top + plotH - y;
        return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw}" height="${h.toFixed(1)}" fill="#D9D4CD" />`;
      })
      .join("");

    const path = fwd
      .map((pt, i) => `${i === 0 ? "M" : "L"}${xS(i).toFixed(1)},${yS(pt.lmp).toFixed(1)}`)
      .join(" ");
    const labels = fwd
      .map(
        (pt, i) =>
          `<text x="${xS(i).toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="10.5" fill="#52605A">${pt.month}</text>`
      )
      .join("");

    document.getElementById("fwd-chart").innerHTML = `
      <svg id="fwd-svg" viewBox="0 0 ${W} ${H}">
        <line x1="${pad.left}" y1="${pad.top}" x2="${W - pad.right}" y2="${pad.top}" stroke="#E3DFDA" />
        <line x1="${pad.left}" y1="${pad.top + plotH / 2}" x2="${W - pad.right}" y2="${pad.top + plotH / 2}" stroke="#E3DFDA" />
        <line x1="${pad.left}" y1="${pad.top + plotH}" x2="${W - pad.right}" y2="${pad.top + plotH}" stroke="#D4CFC9" />
        ${bars}
        <path d="${path}" fill="none" stroke="#142921" stroke-width="2.2" />
        <circle id="fw-dot" cx="${xS(7).toFixed(1)}" cy="${yS(fwd[7].lmp).toFixed(1)}" r="4.5" fill="#B45309" stroke="#FFFFFF" stroke-width="2" />
        <text x="${pad.left - 6}" y="${pad.top + 4}" text-anchor="end" font-size="11" fill="#52605A">$${maxV.toFixed(0)}</text>
        <text x="${pad.left - 6}" y="${pad.top + plotH}" text-anchor="end" font-size="11" fill="#52605A">$0</text>
        ${labels}
      </svg>
    `;

    const svg = document.getElementById("fwd-svg");
    const setMo = (idx) => {
      const pt = fwd[idx];
      document.getElementById("fw-dot").setAttribute("cx", xS(idx).toFixed(1));
      document.getElementById("fw-dot").setAttribute("cy", yS(pt.lmp).toFixed(1));
      document.getElementById("fwd-readout").textContent =
        `${pt.month} Forward | On-Peak $${pt.lmp.toFixed(1)}/MWh | CCGT Spark $${pt.spark.toFixed(1)}/MWh | IHR ${pt.ihr.toFixed(1)}x`;
    };
    setMo(7);
    svg.addEventListener("pointermove", (e) => {
      const r = svg.getBoundingClientRect();
      const rel = ((e.clientX - r.left) / r.width) * W;
      const idx = Math.max(0, Math.min(11, Math.round(((rel - pad.left) / plotW) * 11)));
      setMo(idx);
    });
  }

  function renderMarginBars(hub, m) {
    const items = [
      { label: "4-Hr BESS TB4 Arbitrage", val: m.tb4, color: "#B45309" },
      { label: `CCGT Clean Spark (${overrides.ccgtHr.toFixed(1)} HR)`, val: Math.max(0, m.ccgtSpark), color: "#142921" },
      { label: "Peaker Clean Spark (10.0 HR)", val: m.peakerSpark, color: "#52605A" },
      { label: `CRR Basis (${hub.corridor.replace("->", "\u2192")})`, val: Math.abs(m.crrBasis), color: "#78716C" },
    ];
    const maxVal = Math.max(...items.map((x) => x.val), 10);
    document.getElementById("margin-bars").innerHTML = items
      .map(
        (it) => `
        <div>
          <div class="bar-row-top">
            <span class="strong">${it.label}</span>
            <span class="mono strong">$${it.val.toFixed(2)}/MWh</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill" style="width:${Math.max(4, (it.val / maxVal) * 100).toFixed(1)}%;background:${it.color};"></div>
          </div>
        </div>
      `
      )
      .join("");
  }

  function renderTables() {
    const compBody = document.getElementById("compare-tbody");
    compBody.innerHTML = "";
    universe.hubs.forEach((h) => {
      const m = computeAdjustedSeason(h, activeSeason);
      const tr = document.createElement("tr");
      tr.className = "clickable" + (h.id === activeHubId ? " active-row" : "");
      tr.innerHTML = `
        <td>${h.name}</td>
        <td class="mono">${h.iso}</td>
        <td class="num mono">$${m.deliveredGas.toFixed(2)}</td>
        <td class="num mono">$${m.onPeak.toFixed(2)}</td>
        <td class="num mono">$${m.offPeak.toFixed(2)}</td>
        <td class="num mono">${m.ihr.toFixed(1)}x</td>
        <td class="num mono ${m.ccgtSpark >= 0 ? "green" : "red"}">$${m.ccgtSpark.toFixed(2)}</td>
        <td class="num mono copper">$${m.tb4.toFixed(2)}</td>
        <td class="num mono">$${m.bessKwMo.toFixed(1)}</td>
        <td class="num mono">${m.crrBasis >= 0 ? "+" : "-"}$${Math.abs(m.crrBasis).toFixed(2)}</td>
      `;
      tr.addEventListener("click", () => {
        activeHubId = h.id;
        renderAll();
      });
      compBody.appendChild(tr);
    });

    const crrBody = document.getElementById("crr-tbody");
    crrBody.innerHTML = "";
    universe.hubs.forEach((h) => {
      const mAct = computeAdjustedSeason(h, activeSeason);
      const tr = document.createElement("tr");
      tr.className = h.id === activeHubId ? "active-row" : "";
      const fmtSigned = (v) => `${v >= 0 ? "+" : "-"}$${Math.abs(v).toFixed(2)}`;
      tr.innerHTML = `
        <td>${h.corridor.replace("->", "&rarr;")}</td>
        <td class="mono">${h.iso}</td>
        <td class="mono">${h.source_node} &rarr; ${h.sink_node}</td>
        <td class="num mono">${fmtSigned(h.seasons.summer.crr_basis)}</td>
        <td class="num mono">${fmtSigned(h.seasons.winter.crr_basis)}</td>
        <td class="num mono">${fmtSigned(h.seasons.shoulder.crr_basis)}</td>
        <td class="num mono red">${fmtSigned(mAct.crrP95)}</td>
        <td class="num mono">${mAct.crrAnnual >= 0 ? "+" : "-"}$${Math.abs(mAct.crrAnnual).toLocaleString("en-US", { maximumFractionDigits: 0 })}</td>
      `;
      crrBody.appendChild(tr);
    });
  }

  function renderAll() {
    if (!universe) return;
    const hub = universe.hubs.find((h) => h.id === activeHubId) || universe.hubs[0];
    const m = computeAdjustedSeason(hub, activeSeason);
    const fwd = computeAdjustedForward(hub);

    const allOnPeak = universe.hubs
      .map((h) => computeAdjustedSeason(h, activeSeason).onPeak)
      .sort((a, b) => a - b);
    const med = allOnPeak[Math.floor(allOnPeak.length / 2)];
    const diff = m.onPeak - med;
    const seasonLabel = activeSeason.charAt(0).toUpperCase() + activeSeason.slice(1) + " Shape";
    const corridorPretty = hub.corridor.replace("->", "&rarr;");

    document.getElementById("spec-fuel").textContent =
      `Henry Hub $${Number(universe.henry_hub_usd).toFixed(2)} (${universe.henry_hub_date})`;
    document.getElementById("footer-source").textContent =
      `Source: ${universe.data_source} | Anchor Date: ${universe.henry_hub_date}`;

    document.getElementById("hub-title").innerHTML =
      `${hub.name} <span class="mono copper hub-code">${hub.code}</span>`;
    document.getElementById("hub-sub").innerHTML =
      `${hub.iso} &nbsp;&middot;&nbsp; ${hub.gas_hub} <span class="mono strong">$${m.deliveredGas.toFixed(2)}/MMBtu</span> &nbsp;&middot;&nbsp; Corridor: ${corridorPretty} &nbsp;&middot;&nbsp; ${seasonLabel}`;

    document.getElementById("d-lmp").textContent = `$${m.onPeak.toFixed(2)}`;
    document.getElementById("d-off").textContent = `Off $${m.offPeak.toFixed(1)}/MWh`;
    document.getElementById("d-rel").textContent =
      `vs. 6-hub median $${med.toFixed(1)} (${diff >= 0 ? "+" : "-"}$${Math.abs(diff).toFixed(1)})`;

    document.getElementById("d-ihr").textContent = `${m.ihr.toFixed(1)}x`;
    document.getElementById("d-gas").textContent = `${hub.gas_hub} ($${m.deliveredGas.toFixed(2)})`;
    document.getElementById("d-mc").textContent = `CCGT $${m.ccgtMc.toFixed(1)}/MWh`;

    const sparkEl = document.getElementById("d-spark");
    sparkEl.textContent = `${m.ccgtSpark >= 0 ? "" : "-"}$${Math.abs(m.ccgtSpark).toFixed(2)}`;
    sparkEl.className = `mono ledger-val ${m.ccgtSpark >= 0 ? "green" : "red"}`;
    document.getElementById("d-ct").textContent = `Peaker 10 HR: $${m.peakerSpark.toFixed(1)}/MWh`;
    document.getElementById("d-kirk").textContent = `Kirk opt $${m.kirkOpt.toFixed(1)}/MWh`;

    document.getElementById("d-tb4").textContent = `$${m.tb4.toFixed(2)}`;
    document.getElementById("d-bess-kw").textContent =
      `${Math.round(overrides.bessRte * 100)}% RTE \u00B7 ~$${m.bessKwMo.toFixed(1)}/kW-mo`;

    document.getElementById("d-basis").textContent =
      `${m.crrBasis >= 0 ? "+" : "-"}$${Math.abs(m.crrBasis).toFixed(2)}`;
    document.getElementById("d-b95").textContent =
      `P95 ${m.crrP95 >= 0 ? "+" : "-"}$${Math.abs(m.crrP95).toFixed(0)}/MWh`;
    document.getElementById("d-corr").textContent = `${hub.corridor.replace("->", "\u2192")} CRR fair value`;

    document.getElementById("desk-thesis").innerHTML =
      `<strong class="strong">Desk thesis:</strong> ${hub.desk_thesis}`;

    renderHubStrip();
    renderShapeChart(m);
    renderFwdChart(fwd);
    renderMarginBars(hub, m);
    renderTables();
  }

  function wireControls() {
    document.querySelectorAll(".note-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".note-tab").forEach((t) => {
          t.classList.remove("active");
          t.setAttribute("aria-selected", "false");
        });
        tab.classList.add("active");
        tab.setAttribute("aria-selected", "true");
        document.getElementById("note-body").textContent = NOTES[tab.dataset.note];
      });
    });

    document.querySelectorAll(".season-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeSeason = btn.dataset.season;
        document.querySelectorAll(".season-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        renderAll();
      });
    });

    document.querySelectorAll(".wb-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".wb-tab").forEach((t) => {
          t.classList.remove("active");
          t.setAttribute("aria-selected", "false");
        });
        document.querySelectorAll(".wb-panel").forEach((p) => p.classList.remove("active"));
        tab.classList.add("active");
        tab.setAttribute("aria-selected", "true");
        document.getElementById(`wb-${tab.dataset.wb}`).classList.add("active");
      });
    });

    const slGas = document.getElementById("sl-gas");
    const slLoad = document.getElementById("sl-load");
    const slHr = document.getElementById("sl-hr");
    const slRte = document.getElementById("sl-rte");

    const syncSliders = () => {
      overrides.gasShock = parseFloat(slGas.value);
      overrides.loadShock = parseFloat(slLoad.value);
      overrides.ccgtHr = parseFloat(slHr.value);
      overrides.bessRte = parseFloat(slRte.value) / 100;

      document.getElementById("val-gas").textContent =
        `${overrides.gasShock >= 0 ? "+" : "-"}$${Math.abs(overrides.gasShock).toFixed(2)}/MMBtu`;
      document.getElementById("val-load").textContent =
        `${overrides.loadShock >= 0 ? "+" : ""}${overrides.loadShock}%`;
      document.getElementById("val-hr").textContent = `${overrides.ccgtHr.toFixed(1)} MMBtu/MWh`;
      document.getElementById("val-rte").textContent = `${Math.round(overrides.bessRte * 100)}%`;
      renderAll();
    };

    [slGas, slLoad, slHr, slRte].forEach((el) => el.addEventListener("input", syncSliders));

    document.getElementById("reset-stress").addEventListener("click", () => {
      slGas.value = "0";
      slLoad.value = "0";
      slHr.value = "7.0";
      slRte.value = "85";
      syncSliders();
    });

    document.getElementById("brief-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const code = document.getElementById("brief-code").value.trim();
      const msg = document.getElementById("brief-status-msg");
      const out = document.getElementById("brief-output");
      if (!code) return;

      msg.textContent = "Generating market brief...";
      out.classList.add("hidden");
      try {
        const res = await fetch("/api/brief", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            hub_id: activeHubId,
            season: activeSeason,
            access_code: code,
            gas_shock_usd: overrides.gasShock,
            load_shock_pct: overrides.loadShock,
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          msg.textContent = data.detail || "Unable to generate brief.";
          return;
        }
        out.textContent = data.brief;
        out.classList.remove("hidden");
        const rem = data.quota ? data.quota.user_remaining : 0;
        msg.textContent = `Brief generated (${rem} remaining for this visitor).`;
      } catch (_err) {
        msg.textContent =
          "Live brief generation requires the local API service. Static snapshot mode displays all quantitative curves and tables.";
      }
    });
  }

  async function init() {
    wireControls();
    try {
      const resp = await fetch("data/universe.json");
      if (!resp.ok) throw new Error("Static snapshot missing");
      universe = await resp.json();
    } catch (_e) {
      const resp = await fetch("/api/universe");
      universe = await resp.json();
    }
    renderAll();
  }

  init();
})();
