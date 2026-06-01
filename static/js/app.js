document.addEventListener("DOMContentLoaded", () => {
    const els = {
        searchForm: document.getElementById("searchForm"),
        clearAllBtn: document.getElementById("clearAllBtn"),
        capabilityPanel: document.getElementById("capabilityPanel"),
        capabilityGrid: document.getElementById("capabilityGrid"),
        capabilityCount: document.getElementById("capabilityCount"),
        productModeBtn: document.getElementById("productModeBtn"),
        osintModeBtn: document.getElementById("osintModeBtn"),
        productQuerySection: document.getElementById("productQuerySection"),
        searchInput: document.getElementById("searchInput"),
        regionSelect: document.getElementById("regionSelect"),
        customCountryInput: document.getElementById("customCountryInput"),
        currencyInput: document.getElementById("currencyInput"),
        confidenceSelect: document.getElementById("confidenceSelect"),
        runtimeModeSelect: document.getElementById("runtimeModeSelect"),
        maxResultsSelect: document.getElementById("maxResultsSelect"),
        searchBtn: document.getElementById("searchBtn"),
        searchStatus: document.getElementById("searchStatus"),
        resultsSection: document.getElementById("resultsSection"),
        resultsList: document.getElementById("resultsList"),
        selectAllBtn: document.getElementById("selectAllBtn"),
        scrapeBtn: document.getElementById("scrapeBtn"),
        progressSection: document.getElementById("progressSection"),
        progressBar: document.getElementById("progressBar"),
        progressText: document.getElementById("progressText"),
        progressLog: document.getElementById("progressLog"),
        productsSection: document.getElementById("productsSection"),
        statsRow: document.getElementById("statsRow"),
        insightsGrid: document.getElementById("insightsGrid"),
        qualityGrid: document.getElementById("qualityGrid"),
        marketIntelSection: document.getElementById("marketIntelSection"),
        marketIntelBody: document.getElementById("marketIntelBody"),
        riskIntelSection: document.getElementById("riskIntelSection"),
        riskIntelBody: document.getElementById("riskIntelBody"),
        manualReviewSection: document.getElementById("manualReviewSection"),
        manualReviewList: document.getElementById("manualReviewList"),
        manualReviewCount: document.getElementById("manualReviewCount"),
        productsGrid: document.getElementById("productsGrid"),
        dataTableBody: document.getElementById("dataTableBody"),
        sourceHealthSection: document.getElementById("sourceHealthSection"),
        sourceHealthList: document.getElementById("sourceHealthList"),
        reviewsSection: document.getElementById("reviewsSection"),
        reviewsList: document.getElementById("reviewsList"),
        specsSection: document.getElementById("specsSection"),
        specsList: document.getElementById("specsList"),
        filterInput: document.getElementById("filterInput"),
        sortSelect: document.getElementById("sortSelect"),
        lensSelect: document.getElementById("lensSelect"),
        metricSources: document.getElementById("metricSources"),
        metricProducts: document.getElementById("metricProducts"),
        metricTrust: document.getElementById("metricTrust"),
        metricSourcesLabel: document.getElementById("metricSourcesLabel"),
        metricProductsLabel: document.getElementById("metricProductsLabel"),
        metricTrustLabel: document.getElementById("metricTrustLabel"),
        runState: document.getElementById("runState"),
        toast: document.getElementById("toast"),
        detailOverlay: document.getElementById("detailOverlay"),
        detailContent: document.getElementById("detailContent"),
        closeDetailBtn: document.getElementById("closeDetailBtn"),
        osintSection: document.getElementById("osintSection"),
        osintForm: document.getElementById("osintForm"),
        osintUsernames: document.getElementById("osintUsernames"),
        osintProfile: document.getElementById("osintProfile"),
        osintEngineMaigret: document.getElementById("osintEngineMaigret"),
        osintEngineSherlock: document.getElementById("osintEngineSherlock"),
        osintTags: document.getElementById("osintTags"),
        osintNoExtracting: document.getElementById("osintNoExtracting"),
        osintAuthorized: document.getElementById("osintAuthorized"),
        osintStartBtn: document.getElementById("osintStartBtn"),
        osintStatus: document.getElementById("osintStatus"),
        osintRunState: document.getElementById("osintRunState"),
        osintProgressSection: document.getElementById("osintProgressSection"),
        osintProgressBar: document.getElementById("osintProgressBar"),
        osintLog: document.getElementById("osintLog"),
        osintSummary: document.getElementById("osintSummary"),
        osintResultsSection: document.getElementById("osintResultsSection"),
        osintStatsRow: document.getElementById("osintStatsRow"),
        osintGraph: document.getElementById("osintGraph"),
        osintReports: document.getElementById("osintReports"),
        osintFindings: document.getElementById("osintFindings"),
        osintCandidates: document.getElementById("osintCandidates"),
        toggleCandidatesBtn: document.getElementById("toggleCandidatesBtn"),
    };

    const state = {
        mode: "product",
        sources: [],
        products: [],
        summary: {},
        marketIntel: {},
        riskIntel: {},
        manualReviewQueue: [],
        runtimeMode: "public",
        currentJobId: null,
        allSelected: true,
        region: null,
        queryVariants: [],
        osintJobId: null,
        osintResults: null,
        productEventSource: null,
        osintEventSource: null,
        capabilities: [],
        showCandidates: false,
    };

    els.productModeBtn.addEventListener("click", () => switchMode("product"));
    els.osintModeBtn.addEventListener("click", () => switchMode("osint"));
    els.searchForm.addEventListener("submit", handleSearch);
    els.selectAllBtn.addEventListener("click", toggleAllSources);
    els.scrapeBtn.addEventListener("click", handleScrape);
    els.filterInput.addEventListener("input", renderProducts);
    els.sortSelect.addEventListener("change", renderProducts);
    els.lensSelect.addEventListener("change", renderProducts);
    els.regionSelect.addEventListener("change", updateRegionInputs);
    els.clearAllBtn.addEventListener("click", clearAll);
    els.productsGrid.addEventListener("click", handleProductGridClick);
    els.dataTableBody.addEventListener("click", handleTableClick);
    els.closeDetailBtn.addEventListener("click", closeDetails);
    els.osintForm.addEventListener("submit", handleOsintStart);
    els.toggleCandidatesBtn.addEventListener("click", toggleOsintCandidates);
    els.detailOverlay.addEventListener("click", (event) => {
        if (event.target === els.detailOverlay) closeDetails();
    });

    document.querySelectorAll(".btn-export").forEach((btn) => {
        btn.addEventListener("click", () => exportResults(btn.dataset.format));
    });
    refreshIcons();
    loadCapabilities();
    updateRegionInputs();
    switchMode("product");

    function switchMode(mode) {
        state.mode = mode;
        document.body.dataset.mode = mode;
        els.productModeBtn.classList.toggle("active", mode === "product");
        els.osintModeBtn.classList.toggle("active", mode === "osint");

        if (mode === "osint") {
            document.querySelectorAll(".product-flow").forEach((section) => {
                section.style.display = "none";
            });
            els.osintSection.style.display = "block";
            els.osintSection.scrollIntoView({ behavior: "smooth", block: "start" });
        } else {
            els.osintSection.style.display = "none";
            els.productQuerySection.style.display = "block";
            els.resultsSection.style.display = state.sources.length ? "block" : "none";
            els.progressSection.style.display = state.currentJobId ? "block" : "none";
            els.productsSection.style.display = state.products.length ? "block" : "none";
        }
        updateTopMetrics();
        refreshIcons();
    }

    async function loadCapabilities() {
        try {
            const res = await fetch("/api/capabilities");
            const data = await res.json();
            if (!res.ok || data.error) throw new Error(data.error || "Capability load failed");
            state.capabilities = data.capabilities || [];
            els.capabilityCount.textContent = `${data.count || state.capabilities.length} modules`;
            renderCapabilities();
        } catch {
            els.capabilityCount.textContent = "Offline";
            els.capabilityGrid.innerHTML = "";
        }
    }

    function renderCapabilities() {
        const items = state.capabilities;
        els.capabilityGrid.innerHTML = items.map((item, index) => `
            <div class="capability-chip" style="--chip-index:${index}">
                <span>${escapeHtml(item.group || "Module")}</span>
                <strong>${escapeHtml(item.name || "Active module")}</strong>
            </div>
        `).join("");
        refreshIcons();
    }

    async function handleSearch(event) {
        event.preventDefault();
        const query = els.searchInput.value.trim();
        if (!query) {
            showStatus("Enter a product name or model first.", "error");
            return;
        }

        resetRun();
        setRunState("Searching", true);
        showStatus("Searching sources...", "info");
        setBtnLoading(els.searchBtn, true);

        try {
            const res = await fetch("/api/search", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    product_name: query,
                    max_results: Number(els.maxResultsSelect.value || 15),
                    region: els.regionSelect.value,
                    custom_country: els.customCountryInput.value.trim(),
                    custom_currency: els.currencyInput.value.trim(),
                }),
            });
            const data = await res.json();

            if (!res.ok || data.error) {
                throw new Error(data.error || "Search failed");
            }

            state.sources = data.results || [];
            state.region = data.region || null;
            state.queryVariants = data.query_variants || [];
            updateTopMetrics();

            if (!state.sources.length) {
                showStatus("No sources found for this query.", "error");
                setRunState("Idle", false);
                return;
            }

            state.allSelected = true;
            const regionLabel = state.region && state.region.label ? state.region.label : "Worldwide";
            showStatus(`Found ${state.sources.length} candidate sources for ${regionLabel}.`, "success");
            renderSources();
            if (state.mode === "product") {
                els.resultsSection.style.display = "block";
                els.resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
            }
            setRunState("Ready", false);
        } catch (err) {
            showStatus(err.message, "error");
            setRunState("Idle", false);
        } finally {
            setBtnLoading(els.searchBtn, false);
        }
    }

    function resetRun() {
        state.sources = [];
        state.products = [];
        state.summary = {};
        state.marketIntel = {};
        state.riskIntel = {};
        state.manualReviewQueue = [];
        state.runtimeMode = "public";
        state.currentJobId = null;
        state.region = null;
        state.queryVariants = [];
        els.searchStatus.style.display = "none";
        els.resultsSection.style.display = "none";
        els.progressSection.style.display = "none";
        els.productsSection.style.display = "none";
        els.resultsList.innerHTML = "";
        els.productsGrid.innerHTML = "";
        els.dataTableBody.innerHTML = "";
        els.insightsGrid.innerHTML = "";
        els.qualityGrid.innerHTML = "";
        els.marketIntelBody.innerHTML = "";
        els.riskIntelBody.innerHTML = "";
        els.manualReviewList.innerHTML = "";
        els.manualReviewCount.textContent = "0";
        els.marketIntelSection.style.display = "none";
        els.riskIntelSection.style.display = "none";
        els.manualReviewSection.style.display = "none";
        els.sourceHealthList.innerHTML = "";
        els.sourceHealthSection.style.display = "none";
        els.reviewsSection.style.display = "none";
        els.specsSection.style.display = "none";
        els.progressLog.innerHTML = "";
        els.progressBar.style.width = "0%";
        els.progressText.textContent = "Initializing";
        setRunState("Idle", false);
        setBtnLoading(els.searchBtn, false);
        setBtnLoading(els.scrapeBtn, false);
        updateTopMetrics();
    }

    function renderSources() {
        els.resultsList.innerHTML = state.sources.map((item, idx) => {
            const title = item.title || item.url || "Untitled source";
            const domain = item.domain || domainFromUrl(item.url);
            const source = item.source || "Search";
            const relevance = Math.round((Number(item.relevance_score) || 0) * 100);
            const scrapeReady = item.scrape_ready !== false;
            const regionLabel = regionBadgeLabel(item);
            const categories = Array.isArray(item.categories) ? item.categories.slice(0, 2) : [];
            const countryLabel = item.country || (Array.isArray(item.countries) ? item.countries[0] : "");
            const snippet = item.snippet ? `<span>${escapeHtml(item.snippet)}</span>` : "";
            return `
                <div class="result-item ${scrapeReady ? "" : "result-discovery-only"}">
                    <input type="checkbox" class="result-checkbox" data-idx="${idx}" ${scrapeReady ? "checked" : ""} aria-label="Select source ${idx + 1}">
                    <div class="result-info">
                        <div class="result-title" title="${escapeAttr(title)}">${escapeHtml(title)}</div>
                        <div class="result-meta">
                            <span class="badge source">${escapeHtml(source)}</span>
                            ${item.source_type === "marketplace_search" ? '<span class="badge ecom"><i data-lucide="crosshair"></i> Targeted</span>' : ""}
                            ${!scrapeReady ? '<span class="badge warn"><i data-lucide="compass"></i> Discovery only</span>' : ""}
                            <span class="badge region-badge">${escapeHtml(regionLabel)}</span>
                            <span class="badge">${escapeHtml(domain)}</span>
                            ${countryLabel ? `<span class="badge">${escapeHtml(countryLabel)}</span>` : ""}
                            ${item.currency_hint ? `<span class="badge">${escapeHtml(item.currency_hint)}</span>` : ""}
                            ${categories.map((category) => `<span class="badge">${escapeHtml(category)}</span>`).join("")}
                            <span class="badge">${escapeHtml(item.source_tier || "web")}</span>
                            <span class="badge">${relevance}% relevance</span>
                            ${item.is_ecommerce ? '<span class="badge ecom">Commerce</span>' : ""}
                            ${item.target_reason ? `<span>${escapeHtml(item.target_reason)}</span>` : ""}
                            ${snippet}
                        </div>
                    </div>
                    <a class="source-link" href="${escapeAttr(safeUrl(item.url))}" target="_blank" rel="noreferrer"><i data-lucide="external-link"></i> Open</a>
                </div>
            `;
        }).join("");

        document.querySelectorAll(".result-checkbox").forEach((checkbox) => {
            checkbox.addEventListener("change", updateScrapeButtonState);
        });
        updateScrapeButtonState();
        refreshIcons();
    }

    function toggleAllSources() {
        state.allSelected = !state.allSelected;
        document.querySelectorAll(".result-checkbox").forEach((checkbox) => {
            const source = state.sources[Number(checkbox.dataset.idx)];
            checkbox.checked = state.allSelected && source && source.scrape_ready !== false;
        });
        els.selectAllBtn.textContent = state.allSelected ? "Deselect All" : "Select All";
        updateScrapeButtonState();
    }

    function updateScrapeButtonState() {
        const selectedCount = document.querySelectorAll(".result-checkbox:checked").length;
        els.scrapeBtn.disabled = selectedCount === 0;
        const label = els.scrapeBtn.querySelector(".btn-text");
        if (label) label.textContent = `Scrape Selected (${selectedCount})`;
    }

    async function handleScrape() {
        const selected = Array.from(document.querySelectorAll(".result-checkbox:checked")).map((checkbox) => {
            const idx = Number(checkbox.dataset.idx);
            return state.sources[idx];
        });
        if (!selected.length) return;

        setRunState("Scraping", true);
        setBtnLoading(els.scrapeBtn, true);
        if (state.mode === "product") {
            els.progressSection.style.display = "block";
        }
        els.productsSection.style.display = "none";
        els.progressLog.innerHTML = "";
        els.progressBar.style.width = "0%";
        els.progressText.textContent = `0 of ${selected.length}`;
        appendLog(`Queued ${selected.length} sources`, "info");
        if (state.mode === "product") {
            els.progressSection.scrollIntoView({ behavior: "smooth", block: "start" });
        }

        try {
            const res = await fetch("/api/scrape", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    urls: selected,
                    product_name: els.searchInput.value.trim(),
                    region: els.regionSelect.value,
                    custom_country: els.customCountryInput.value.trim(),
                    custom_currency: els.currencyInput.value.trim(),
                    verification_mode: els.confidenceSelect.value,
                    runtime_mode: els.runtimeModeSelect.value,
                }),
            });
            const data = await res.json();
            if (!res.ok || data.error) {
                throw new Error(data.error || "Scrape failed");
            }

            state.currentJobId = data.job_id;
            connectProgressStream(data.job_id);
        } catch (err) {
            appendLog(err.message, "error");
            setBtnLoading(els.scrapeBtn, false);
            setRunState("Ready", false);
        }
    }

    function connectProgressStream(jobId) {
        if (state.productEventSource) {
            state.productEventSource.close();
        }
        const eventSource = new EventSource(`/api/progress/${jobId}`);
        state.productEventSource = eventSource;

        eventSource.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (data.type === "heartbeat") return;

            if (data.type === "start") {
                appendLog(`Started run for ${data.total} sources with ${data.workers || 1} worker(s) | ${data.verification_mode || "balanced"} | ${data.runtime_mode || "public"} runtime`, "info");
                return;
            }

            if (data.type === "progress") {
                const pct = data.total ? Math.round((data.current / data.total) * 100) : 0;
                els.progressBar.style.width = `${pct}%`;
                els.progressText.textContent = `${data.current} of ${data.total}`;
                logProgress(data);
                return;
            }

            if (data.type === "product_found") {
                const p = data.product || {};
                appendLog(`Found ${p.name || "product"} | trust ${p.trust || 0}% | match ${p.match || 0}%`, "success");
                return;
            }

            if (data.type === "complete") {
                els.progressBar.style.width = "100%";
                els.progressText.textContent = "Complete";
                appendLog(`Complete. ${data.total_found} products extracted.`, "success");
                eventSource.close();
                state.productEventSource = null;
                setBtnLoading(els.scrapeBtn, false);
                setRunState("Complete", false);
                fetchResults(jobId);
                return;
            }

            if (data.type === "error") {
                appendLog(data.message || "Fatal scrape error", "error");
                eventSource.close();
                state.productEventSource = null;
                setBtnLoading(els.scrapeBtn, false);
                setRunState("Ready", false);
            }
        };

        eventSource.onerror = () => {
            appendLog("Progress stream closed unexpectedly.", "warn");
            eventSource.close();
            state.productEventSource = null;
            setBtnLoading(els.scrapeBtn, false);
            setRunState("Ready", false);
        };
    }

    function logProgress(data) {
        const domain = data.domain ? ` [${data.domain}]` : "";
        if (data.status === "fetching") appendLog(`Fetching${domain}: ${data.url}`, "info");
        if (data.status === "extracting") appendLog(`Extracting: ${data.url}`, "info");
        if (data.status === "failed") appendLog(`Fetch failed: ${data.url}`, "error");
        if (data.status === "manual_review") appendLog(`Manual review queued: ${data.domain || domainFromUrl(data.url)}${data.error ? ` | ${data.error}` : ""}`, "warn");
        if (data.status === "no_product") appendLog(`Rejected/no verified product: ${data.url}${data.error ? ` | ${data.error}` : ""}`, "warn");
        if (data.status === "error") appendLog(data.error || `Error: ${data.url}`, "error");
        if (data.status === "finished") appendLog(`Finished ${data.domain || domainFromUrl(data.url)} in ${data.duration || "?"}s`, "success");
    }

    async function fetchResults(jobId) {
        try {
            const res = await fetch(`/api/results/${jobId}`);
            const data = await res.json();
            if (!res.ok || data.error) throw new Error(data.error || "Failed to load results");

            state.products = (data.products || []).map((product, index) => ({ ...product, _ui_id: index }));
            state.summary = data.market_summary || {};
            state.marketIntel = data.market_intel || {};
            state.riskIntel = data.risk_intel || {};
            state.manualReviewQueue = data.manual_review_queue || [];
            state.runtimeMode = data.runtime_mode || state.summary.runtime_mode || "public";
            renderDashboard();
        } catch (err) {
            appendLog(err.message, "error");
        }
    }

    function renderDashboard() {
        els.productsSection.style.display = state.mode === "product" ? "block" : "none";
        renderStats();
        renderInsights();
        renderQualityGrid();
        renderIntelPanels();
        renderSourceHealth();
        renderProducts();
        renderReviews();
        renderSpecs();
        updateTopMetrics();
        if (state.mode === "product") {
            els.productsSection.scrollIntoView({ behavior: "smooth", block: "start" });
        }
    }

    function renderStats() {
        const products = state.products;
        const summary = state.summary;
        const pricedCount = products.filter((p) => Number(p.price_value) > 0).length;
        els.statsRow.innerHTML = [
            statCard(products.length, "Products extracted"),
            statCard(summary.raw_product_count || products.length, "Raw signals"),
            statCard(formatPercent(summary.avg_trust || average(products.map(trustScore))), "Average trust"),
            statCard(formatPriceRange(summary.price_min, summary.price_max, products), `Price range (${pricedCount})`),
            statCard(summary.strong_results || 0, "Strong results"),
            statCard(summary.price_outliers || 0, "Price outliers"),
            statCard(summary.collapsed_duplicates || 0, "Duplicates collapsed"),
            statCard(summary.worker_count || 1, "Parallel workers"),
            statCard(summary.failure_count || 0, "Failed sources"),
            statCard(summary.manual_review_count || state.manualReviewQueue.length || 0, "Manual review"),
            statCard(summary.warning_count || countWarnings(products), "Accuracy warnings"),
            statCard(summary.verification_label || "Balanced", "Confidence mode"),
            statCard((summary.runtime_mode || state.runtimeMode || "public").replace("_", " "), "Runtime"),
        ].join("");
    }

    function renderInsights() {
        const summary = state.summary || {};
        const best = summary.best_product;
        const cheapest = summary.cheapest_trusted;
        const duplicateCount = (summary.duplicate_groups || []).reduce((sum, group) => sum + group.count, 0);
        const bestDeal = state.marketIntel.best_deal;
        const riskSummary = state.riskIntel.summary || {};

        els.insightsGrid.innerHTML = [
            insightCard("Best Match", best ? productRefText(best) : "No confident winner yet", best ? best.domain : "Run more sources"),
            insightCard("Best Deal", bestDeal ? productRefText(bestDeal) : cheapest ? productRefText(cheapest) : "No trusted price yet", bestDeal ? bestDeal.domain : cheapest ? cheapest.domain : "Trust threshold not met"),
            insightCard("Duplicate Signals", duplicateCount ? `${duplicateCount} products in duplicate groups` : "No duplicates detected", `${(summary.duplicate_groups || []).length} groups`),
            insightCard("Price Consensus", priceConsensusText(summary.price_consensus), `${(summary.price_consensus || {}).sample_size || 0} priced samples`),
            insightCard("Source Health", `${(summary.source_health || []).length} domains analyzed`, `${summary.failure_count || 0} failed`),
            insightCard("Evidence", `${summary.evidence_total || 0} evidence signals`, `${formatPercent(summary.avg_field_coverage || 0)} field coverage`),
            insightCard("Manual Review", `${state.manualReviewQueue.length || 0} queued`, "Blocked, JS-only, or unverified"),
            insightCard("Risk Review", `${riskSummary.high_risk_count || 0} high risk`, `${riskSummary.review_count || 0} needs review`),
        ].join("");
    }

    function renderQualityGrid() {
        const summary = state.summary || {};
        const grades = summary.grade_counts || {};
        const currencies = summary.currency_counts || {};
        const brands = summary.brand_counts || {};
        const availability = summary.availability_counts || {};
        const rejectionReasons = summary.rejection_reasons || {};
        const fieldConfidence = summary.field_confidence || {};
        const riskLevels = (state.riskIntel.summary || {}).risk_levels || {};
        els.qualityGrid.innerHTML = [
            qualityBlock("Data Grades", compactCounts(grades, "No grades")),
            qualityBlock("Currencies", compactCounts(currencies, "No currency")),
            qualityBlock("Brands", compactCounts(brands, "No brand")),
            qualityBlock("Availability", compactCounts(availability, "No availability")),
            qualityBlock("Rejected Noise", compactCounts(rejectionReasons, "No rejected noise")),
            qualityBlock("Field Confidence", compactCounts(fieldConfidence, "No fields")),
            qualityBlock("Risk Levels", compactCounts(riskLevels, "No risk")),
            qualityBlock("Mode", summary.verification_label || "Balanced"),
            qualityBlock("Accuracy Layers", `${(summary.accuracy_layers || []).length || 0} active`),
            qualityBlock("Media", `${summary.image_count || 0} image-backed results`),
        ].join("");
    }

    function renderIntelPanels() {
        renderMarketIntel();
        renderRiskIntel();
        renderManualReviewQueue();
    }

    function renderMarketIntel() {
        const intel = state.marketIntel || {};
        const summary = intel.summary || {};
        const hasIntel = Object.keys(summary).length || intel.best_deal || (intel.source_comparison || []).length;
        if (!hasIntel) {
            els.marketIntelSection.style.display = "none";
            return;
        }

        const bestDeal = intel.best_deal;
        const strongest = intel.strongest_evidence;
        els.marketIntelSection.style.display = "block";
        els.marketIntelBody.innerHTML = `
            <div class="intel-snapshot">
                ${intelMetric("Median", summary.median_price ? formatNumber(summary.median_price) : "N/A")}
                ${intelMetric("Priced", summary.priced_products || 0)}
                ${intelMetric("Sources", summary.source_count || 0)}
                ${intelMetric("Sellers", summary.seller_count || 0)}
            </div>
            <div class="intel-split">
                ${intelFocus("Best Deal", bestDeal ? productRefText(bestDeal) : "No priced deal yet", bestDeal ? bestDeal.domain : "")}
                ${intelFocus("Strongest Evidence", strongest ? `${formatPercent(strongest.trust_score || 0)} trust` : "No strong source yet", strongest ? strongest.domain : "")}
            </div>
            ${priceBandChart(intel.price_bands)}
            ${comparisonList("Source Bench", intel.source_comparison || [], (row) => `${row.domain || "unknown"} | ${row.products || 0} products | ${formatPercent(row.avg_trust || 0)} trust`)}
            ${recommendationList("Market Notes", intel.recommendations || [])}
        `;
    }

    function renderRiskIntel() {
        const intel = state.riskIntel || {};
        const summary = intel.summary || {};
        const hasIntel = Object.keys(summary).length || (intel.highest_risk || []).length;
        if (!hasIntel) {
            els.riskIntelSection.style.display = "none";
            return;
        }

        els.riskIntelSection.style.display = "block";
        els.riskIntelBody.innerHTML = `
            <div class="intel-snapshot">
                ${intelMetric("High Risk", summary.high_risk_count || 0)}
                ${intelMetric("Review", summary.review_count || 0)}
                ${intelMetric("Levels", Object.keys(summary.risk_levels || {}).length)}
            </div>
            <div class="chip-cloud">${countChips(summary.risk_levels || {}, "No risk levels")}</div>
            ${comparisonList("Highest Risk", intel.highest_risk || [], (row) => `${row.risk_level || "unknown"} | ${formatPercent(row.risk_score || 0)} | ${row.domain || "unknown"}`)}
            ${recommendationList("Risk Notes", intel.recommendations || [])}
        `;
    }

    function renderManualReviewQueue() {
        const queue = state.manualReviewQueue || [];
        els.manualReviewCount.textContent = String(queue.length);
        if (!queue.length) {
            els.manualReviewSection.style.display = "none";
            return;
        }

        els.manualReviewSection.style.display = "block";
        els.manualReviewList.innerHTML = queue.slice(0, 16).map((item) => `
            <article class="manual-row">
                <div class="manual-priority">P${escapeHtml(item.priority || 0)}</div>
                <div>
                    <strong>${escapeHtml(item.domain || domainFromUrl(item.url) || "unknown")}</strong>
                    <p>${escapeHtml(item.reason || "Manual review required")}</p>
                    <div class="signal-row">
                        ${item.protection ? `<span class="badge warn">${escapeHtml(item.protection)}</span>` : '<span class="badge">manual</span>'}
                        ${item.status_code ? `<span class="badge">HTTP ${escapeHtml(item.status_code)}</span>` : ""}
                        ${item.retry_result ? `<span class="badge">${escapeHtml(item.retry_result)}</span>` : ""}
                    </div>
                    <small>${escapeHtml(item.recommended_action || "Open manually and verify evidence.")}</small>
                </div>
                ${item.url ? `<a class="btn btn-secondary btn-compact" href="${escapeAttr(safeUrl(item.url))}" target="_blank" rel="noreferrer"><i data-lucide="external-link"></i> Open</a>` : ""}
            </article>
        `).join("");
        refreshIcons();
    }

    function renderProducts() {
        const products = filteredProducts();
        els.productsGrid.innerHTML = products.length
            ? products.map(productCard).join("")
            : `<div class="status-bar info">No products match the current filter.</div>`;
        renderTable(products);
        refreshIcons();
    }

    function renderSourceHealth() {
        const rows = state.summary.source_health || [];
        if (!rows.length) {
            els.sourceHealthSection.style.display = "none";
            return;
        }

        els.sourceHealthSection.style.display = "block";
        els.sourceHealthList.innerHTML = rows.map((row) => `
            <div class="source-health-row">
                <div>
                    <strong>${escapeHtml(row.domain || "unknown")}</strong>
                    <span>${row.products || 0} product(s), ${row.warnings || 0} warning(s)</span>
                </div>
                <div class="health-meters">
                    ${miniMeter("Trust", row.avg_trust || 0)}
                    ${miniMeter("Match", row.avg_match || 0)}
                    ${miniMeter("Quality", row.avg_quality || 0)}
                </div>
            </div>
        `).join("");
    }

    function filteredProducts() {
        const term = (els.filterInput.value || "").trim().toLowerCase();
        const lens = els.lensSelect.value;
        const sorted = [...state.products].sort(sortProducts).filter((p) => {
            const verdict = (p.custom_fields || {}).correctness_verdict;
            const grade = (p.custom_fields || {}).data_grade;
            if (lens === "trusted" && trustScore(p) < 0.7) return false;
            if (lens === "verified" && !(verdict === "verified" || grade === "A")) return false;
            if (lens === "review" && !(verdict === "review" || (p.custom_fields || {}).needs_review)) return false;
            if (lens === "weak" && !(verdict === "weak" || grade === "D")) return false;
            if (lens === "warnings" && !(p.accuracy_warnings || []).length) return false;
            if (lens === "outliers" && !(p.custom_fields || {}).price_outlier) return false;
            if (lens === "duplicates" && !((p.custom_fields || {}).duplicate_group || (p.custom_fields || {}).display_collapsed_duplicates)) return false;
            if (lens === "highrisk" && !["critical", "high"].includes((p.custom_fields || {}).risk_level)) return false;
            if (lens === "deals" && !((p.custom_fields || {}).deal_score >= 0.65)) return false;
            return true;
        });

        if (!term) return sorted;
        return sorted.filter((p) => [
            p.name,
            p.brand,
            p.source_domain,
            p.category,
            p.sku,
            p.availability,
            ...(p.accuracy_warnings || []),
        ].some((value) => String(value || "").toLowerCase().includes(term)));
    }

    function sortProducts(a, b) {
        const mode = els.sortSelect.value;
        if (mode === "priceLow") return numericPrice(a) - numericPrice(b);
        if (mode === "priceHigh") return numericPrice(b, -1) - numericPrice(a, -1);
        if (mode === "match") return (b.match_score || 0) - (a.match_score || 0);
        if (mode === "quality") return (b.quality_score || b.extraction_confidence || 0) - (a.quality_score || a.extraction_confidence || 0);
        if (mode === "risk") return ((b.custom_fields || {}).risk_score || 0) - ((a.custom_fields || {}).risk_score || 0);
        if (mode === "deal") return ((b.custom_fields || {}).deal_score || 0) - ((a.custom_fields || {}).deal_score || 0);
        return trustScore(b) - trustScore(a);
    }

    function productCard(p) {
        const image = safeImageUrl(p.thumbnail || (Array.isArray(p.images) ? p.images[0] : ""));
        const warnings = Array.isArray(p.accuracy_warnings) ? p.accuracy_warnings : [];
        const warnClass = warnings.length > 2 ? "bad" : "warn";
        const custom = p.custom_fields || {};
        const reasons = custom.confidence_reasons || [];
        const riskLevel = custom.risk_level || "";
        const riskClass = riskLevel === "critical" || riskLevel === "high" ? "bad" : riskLevel === "medium" ? "warn" : "ecom";
        return `
            <article class="product-card" data-product-id="${p._ui_id}">
                <div class="product-media">
                    ${image ? `<img src="${escapeAttr(image)}" alt="${escapeAttr(p.name || "Product image")}" loading="lazy" onerror="this.remove()">` : '<div class="image-fallback">IMG</div>'}
                </div>
                <div class="product-body">
                    <div class="product-domain">${escapeHtml(p.source_domain || domainFromUrl(p.url))}</div>
                    <div class="product-name" title="${escapeAttr(p.name)}">${escapeHtml(p.name || "Unnamed product")}</div>
                    <div class="product-price-row">
                        <div class="product-price">${escapeHtml(formatProductPrice(p))}</div>
                        <div class="product-brand" title="${escapeAttr(p.brand)}">${escapeHtml(p.brand || "No brand")}</div>
                    </div>
                    <div class="signal-row">
                        ${custom.trust_rank ? `<span class="badge ecom">Rank ${custom.trust_rank}</span>` : ""}
                        ${custom.data_grade ? `<span class="badge source">Grade ${escapeHtml(custom.data_grade)}</span>` : ""}
                        ${custom.verification_status ? `<span class="badge ${["raw_lead", "review"].includes(custom.verification_status) ? "warn" : "ecom"}">${escapeHtml(custom.verification_status)}</span>` : ""}
                        ${custom.evidence_count ? `<span class="badge">${custom.evidence_count} evidence</span>` : ""}
                        ${custom.correctness_verdict ? `<span class="badge ${custom.correctness_verdict === "verified" ? "ecom" : custom.correctness_verdict === "weak" ? "bad" : "warn"}">${escapeHtml(custom.correctness_verdict)}</span>` : ""}
                        ${custom.duplicate_count ? `<span class="badge source">${custom.duplicate_count} duplicates</span>` : ""}
                        ${custom.display_collapsed_duplicates ? `<span class="badge source">${custom.display_collapsed_duplicates} collapsed</span>` : ""}
                        ${custom.price_outlier ? '<span class="badge bad">Outlier</span>' : ""}
                        ${riskLevel ? `<span class="badge ${riskClass}">Risk ${escapeHtml(riskLevel)}</span>` : ""}
                        ${custom.deal_score ? `<span class="badge ecom">Deal ${formatPercent(custom.deal_score)}</span>` : ""}
                        ${custom.price_position ? `<span class="badge">${escapeHtml(custom.price_position.replace("_", " "))}</span>` : ""}
                    </div>
                    <div class="score-row">
                        ${scoreLine("Trust", trustScore(p), "trust")}
                        ${scoreLine("Match", p.match_score || 0, "match")}
                        ${scoreLine("Quality", p.quality_score || p.extraction_confidence || 0, "quality")}
                        ${scoreLine("Risk", custom.risk_score || 0, "risk")}
                    </div>
                    <div class="warning-list">
                        ${warnings.length ? warnings.slice(0, 2).map((w) => `<span class="badge ${warnClass}">${escapeHtml(w)}</span>`).join("") : reasons.slice(0, 2).map((r) => `<span class="badge ecom">${escapeHtml(r)}</span>`).join("") || '<span class="badge ecom">No warnings</span>'}
                    </div>
                    <div class="product-actions">
                        <button class="btn btn-secondary btn-compact" data-action="details" data-product-id="${p._ui_id}" type="button"><i data-lucide="microscope"></i> Inspect</button>
                        ${p.url ? `<a class="btn btn-secondary btn-compact" href="${escapeAttr(safeUrl(p.url))}" target="_blank" rel="noreferrer"><i data-lucide="external-link"></i> Source</a>` : ""}
                    </div>
                </div>
            </article>
        `;
    }

    function scoreLine(label, value, cls) {
        const pct = clamp(Math.round((Number(value) || 0) * 100), 0, 100);
        return `
            <div class="score-line">
                <span>${label}</span>
                <div class="meter ${cls}"><span style="width:${pct}%"></span></div>
                <span>${pct}%</span>
            </div>
        `;
    }

    function renderTable(products) {
        els.dataTableBody.innerHTML = products.map((p) => {
            const warnings = Array.isArray(p.accuracy_warnings) ? p.accuracy_warnings : [];
            const custom = p.custom_fields || {};
            return `
                <tr data-product-id="${p._ui_id}">
                    <td>${escapeHtml(p.source_domain || domainFromUrl(p.url))}</td>
                    <td class="table-product" title="${escapeAttr(p.name)}">${escapeHtml(p.name || "Unnamed product")}</td>
                    <td>${escapeHtml(p.brand || "N/A")}</td>
                    <td>${escapeHtml(formatProductPrice(p))}</td>
                    <td>${escapeHtml(p.availability || "N/A")}</td>
                    <td>${formatPercent(p.match_score || 0)}</td>
                    <td>${formatPercent(p.quality_score || p.extraction_confidence || 0)}</td>
                    <td>${escapeHtml(custom.risk_level || "low")} ${formatPercent(custom.risk_score || 0)}</td>
                    <td>${custom.deal_score ? formatPercent(custom.deal_score) : "N/A"}</td>
                    <td>${escapeHtml(custom.data_grade || "D")}</td>
                    <td>${warnings.length ? escapeHtml(String(warnings.length)) : "0"}${custom.price_outlier ? " + outlier" : ""}</td>
                </tr>
            `;
        }).join("");
    }

    function renderReviews() {
        const reviews = [];
        state.products.forEach((p) => {
            (p.reviews || []).forEach((r) => reviews.push({ ...r, source: p.source_domain }));
        });

        if (!reviews.length) {
            els.reviewsSection.style.display = "none";
            return;
        }

        els.reviewsSection.style.display = "block";
        els.reviewsList.innerHTML = reviews.slice(0, 24).map((r) => `
            <article class="review-card">
                <div class="review-header">
                    <span>${escapeHtml(r.author || "Anonymous")}</span>
                    <span>${escapeHtml(r.source || "")}</span>
                </div>
                ${r.title ? `<div class="review-title">${escapeHtml(r.title)}</div>` : ""}
                <div class="review-body">${escapeHtml(r.body || "")}</div>
                <div class="warning-list">
                    <span class="badge">${escapeHtml(r.sentiment || "Neutral")}</span>
                    <span class="badge">${Number(r.rating || 0).toFixed(1)} rating</span>
                </div>
            </article>
        `).join("");
    }

    function renderSpecs() {
        const specs = {};
        state.products.forEach((p) => {
            Object.entries(p.specifications || {}).forEach(([key, value]) => {
                if (!specs[key]) specs[key] = value;
            });
        });
        const entries = Object.entries(specs).slice(0, 80);

        if (!entries.length) {
            els.specsSection.style.display = "none";
            return;
        }

        els.specsSection.style.display = "block";
        els.specsList.innerHTML = `
            <table class="data-table">
                <thead><tr><th>Parameter</th><th>Value</th></tr></thead>
                <tbody>
                    ${entries.map(([key, value]) => `<tr><td>${escapeHtml(key)}</td><td>${escapeHtml(value)}</td></tr>`).join("")}
                </tbody>
            </table>
        `;
    }

    function handleProductGridClick(event) {
        const detailsButton = event.target.closest('[data-action="details"]');
        if (!detailsButton) return;
        openDetails(Number(detailsButton.dataset.productId));
    }

    function handleTableClick(event) {
        const row = event.target.closest("tr[data-product-id]");
        if (!row) return;
        openDetails(Number(row.dataset.productId));
    }

    function openDetails(productId) {
        const product = state.products.find((item) => item._ui_id === productId);
        if (!product) return;

        const warnings = product.accuracy_warnings || [];
        const custom = product.custom_fields || {};
        const specs = Object.entries(product.specifications || {}).slice(0, 18);
        const images = Array.isArray(product.images) ? product.images.slice(0, 6) : [];
        const fieldConfidence = custom.field_confidence || {};
        const evidenceTrail = custom.evidence_trail || [];
        const riskReasons = custom.risk_reasons || [];

        els.detailContent.innerHTML = `
            <div class="drawer-header">
                <p class="eyebrow">Product Intelligence</p>
                <h2 id="detailTitle">${escapeHtml(product.name || "Unnamed product")}</h2>
                <p>${escapeHtml(product.source_domain || domainFromUrl(product.url))}</p>
            </div>
            <div class="drawer-score-grid">
                ${statCard(formatPercent(trustScore(product)), "Trust")}
                ${statCard(formatPercent(product.match_score || 0), "Match")}
                ${statCard(formatPercent(product.quality_score || product.extraction_confidence || 0), "Quality")}
                ${statCard(formatPercent(custom.risk_score || 0), "Risk")}
                ${statCard(custom.deal_score ? formatPercent(custom.deal_score) : "N/A", "Deal")}
                ${statCard(custom.price_position ? custom.price_position.replace("_", " ") : "N/A", "Price Position")}
            </div>
            <div class="drawer-facts">
                ${factRow("Price", formatProductPrice(product))}
                ${factRow("Brand", product.brand || "N/A")}
                ${factRow("SKU", product.sku || "N/A")}
                ${factRow("Availability", product.availability || "N/A")}
                ${factRow("Method", product.extraction_method || "heuristic")}
                ${factRow("Fetch", custom.fetch_seconds ? `${custom.fetch_seconds}s, HTTP ${custom.http_status || "?"}` : "N/A")}
                ${factRow("Correctness", custom.correctness_verdict || "N/A")}
                ${factRow("Data Grade", custom.data_grade || "N/A")}
                ${factRow("Risk Level", custom.risk_level || "N/A")}
                ${factRow("Deal Score", custom.deal_score ? formatPercent(custom.deal_score) : "N/A")}
                ${factRow("Evidence", custom.evidence_count ? `${custom.evidence_count} signal(s)` : "N/A")}
                ${factRow("Duplicate Group", custom.duplicate_group ? `${custom.duplicate_group} (${custom.duplicate_count || 1})` : "N/A")}
                ${factRow("Collapsed Sources", custom.display_collapsed_duplicates || "N/A")}
            </div>
            <div class="drawer-section">
                <h3>Confidence Reasons</h3>
                <div class="warning-list">
                    ${(custom.confidence_reasons || []).length ? custom.confidence_reasons.map((w) => `<span class="badge ecom">${escapeHtml(w)}</span>`).join("") : '<span class="badge">No reasons recorded</span>'}
                </div>
            </div>
            <div class="drawer-section">
                <h3>Field Confidence</h3>
                <div class="field-confidence-list">
                    ${Object.entries(fieldConfidence).length ? Object.entries(fieldConfidence).map(([key, value]) => miniMeter(key, value)).join("") : '<span class="badge">No field confidence recorded</span>'}
                </div>
            </div>
            <div class="drawer-section">
                <h3>Risk Reasons</h3>
                <div class="warning-list">
                    ${riskReasons.length ? riskReasons.map((w) => `<span class="badge ${custom.risk_score >= 0.55 ? "bad" : "warn"}">${escapeHtml(w)}</span>`).join("") : '<span class="badge ecom">No major risk flags</span>'}
                </div>
            </div>
            <div class="drawer-section">
                <h3>Evidence Trail</h3>
                <div class="evidence-list">
                    ${evidenceTrail.length ? evidenceTrail.map((item) => `
                        <div class="evidence-row">
                            <strong>${escapeHtml(item.type || "signal")}</strong>
                            <span>${escapeHtml(item.label || "")}</span>
                            <small>${formatPercent(item.confidence || 0)}</small>
                        </div>
                    `).join("") : '<span class="badge">No evidence trail recorded</span>'}
                </div>
            </div>
            <div class="drawer-section">
                <h3>Warnings</h3>
                <div class="warning-list">
                    ${warnings.length ? warnings.map((w) => `<span class="badge warn">${escapeHtml(w)}</span>`).join("") : '<span class="badge ecom">No warnings</span>'}
                </div>
            </div>
            ${images.length ? `
                <div class="drawer-section">
                    <h3>Images</h3>
                    <div class="image-strip">
                        ${images.map((url) => `<img src="${escapeAttr(safeImageUrl(url))}" alt="">`).join("")}
                    </div>
                </div>
            ` : ""}
            ${specs.length ? `
                <div class="drawer-section">
                    <h3>Specifications</h3>
                    <div class="drawer-facts">
                        ${specs.map(([key, value]) => factRow(key, value)).join("")}
                    </div>
                </div>
            ` : ""}
            <div class="drawer-section">
                <h3>Raw Signals</h3>
                <pre class="raw-json">${escapeHtml(JSON.stringify({
                    trust_score: custom.trust_score,
                    match_score: product.match_score,
                    quality_score: product.quality_score,
                    price_outlier: custom.price_outlier,
                    price_position: custom.price_position,
                    deal_score: custom.deal_score,
                    risk_score: custom.risk_score,
                    risk_level: custom.risk_level,
                    risk_reasons: custom.risk_reasons,
                    data_grade: custom.data_grade,
                    field_confidence: custom.field_confidence,
                    evidence_trail: custom.evidence_trail,
                    confidence_reasons: custom.confidence_reasons,
                    duplicate_sources: custom.duplicate_sources,
                    signature: custom.signature,
                    field_sources: product.field_sources || {},
                }, null, 2))}</pre>
            </div>
        `;
        els.detailOverlay.hidden = false;
        document.body.style.overflow = "hidden";
        refreshIcons();
    }

    function closeDetails() {
        els.detailOverlay.hidden = true;
        document.body.style.overflow = "";
    }

    async function exportResults(format) {
        if (!state.currentJobId) {
            showToast("No completed job to export.");
            return;
        }

        if (format === "report") {
            window.open(`/api/report/product/${encodeURIComponent(state.currentJobId)}`, "_blank", "noopener,noreferrer");
            showToast("HTML report generated.");
            return;
        }

        try {
            const res = await fetch(`/api/export/${state.currentJobId}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ format }),
            });
            const data = await res.json();
            if (!res.ok || data.error) throw new Error(data.error || "Export failed");
            showToast(`Exported ${format.toUpperCase()} to ${data.file}`);
        } catch (err) {
            showToast(err.message);
        }
    }

    async function handleOsintStart(event) {
        event.preventDefault();
        const usernames = els.osintUsernames.value.trim();
        if (!usernames) {
            showOsintStatus("Enter one to three public usernames or handles.", "error");
            return;
        }
        if (!els.osintAuthorized.checked) {
            showOsintStatus("Confirm authorized public OSINT before starting.", "error");
            return;
        }
        const engines = selectedOsintEngines();
        if (!engines.length) {
            showOsintStatus("Select at least one OSINT engine.", "error");
            return;
        }

        state.osintResults = null;
        state.osintJobId = null;
        setOsintRunState("Launching", true);
        setBtnLoading(els.osintStartBtn, true);
        showOsintStatus("Preparing Maigret public username investigation...", "info");
        els.osintProgressSection.style.display = "grid";
        els.osintResultsSection.style.display = "none";
        els.osintProgressBar.style.width = "8%";
        els.osintLog.innerHTML = "";
        renderOsintMission({
            summary: {},
            profile: els.osintProfile.value,
            runner: "pending",
            policy: "Public username OSINT only. Authorized research required.",
        });
        appendOsintLog(`Queued handles: ${usernames}`, "info");
        appendOsintLog(`Fusion engines: ${engines.join(" + ")}`, "info");

        try {
            const res = await fetch("/api/osint/start", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    usernames,
                    profile: els.osintProfile.value,
                    engines,
                    tags: els.osintTags.value.trim(),
                    no_extracting: els.osintNoExtracting.checked,
                    authorized: els.osintAuthorized.checked,
                }),
            });
            const data = await res.json();
            if (!res.ok || data.error) throw new Error(data.error || "OSINT launch failed");

            state.osintJobId = data.job_id;
            appendOsintLog(`Runners: ${Object.entries(data.runners || {}).map(([name, kind]) => `${name}:${kind}`).join(" | ")}`, "success");
            setOsintRunState("Scanning", true);
            connectOsintStream(data.job_id);
        } catch (err) {
            showOsintStatus(err.message, "error");
            appendOsintLog(err.message, "error");
            setBtnLoading(els.osintStartBtn, false);
            setOsintRunState("Idle", false);
            els.osintProgressBar.style.width = "0%";
        }
    }

    async function clearAll() {
        const productJobId = state.currentJobId;
        const osintJobId = state.osintJobId;

        if (state.productEventSource) {
            state.productEventSource.close();
            state.productEventSource = null;
        }
        if (state.osintEventSource) {
            state.osintEventSource.close();
            state.osintEventSource = null;
        }

        resetRun();
        resetOsintRun();
        resetFormFields();
        closeDetails();
        switchMode("product");
        showToast("Workspace cleared. Ready for a new run.");

        try {
            await fetch("/api/clear", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    job_ids: productJobId ? [productJobId] : [],
                    osint_job_ids: osintJobId ? [osintJobId] : [],
                }),
            });
        } catch {
            // UI state is already cleared; backend cleanup is best-effort.
        }
    }

    function resetOsintRun() {
        state.osintJobId = null;
        state.osintResults = null;
        els.osintStatus.style.display = "none";
        els.osintProgressSection.style.display = "none";
        els.osintResultsSection.style.display = "none";
        els.osintProgressBar.style.width = "0%";
        els.osintLog.innerHTML = "";
        els.osintStatsRow.innerHTML = "";
        els.osintGraph.innerHTML = "";
        els.osintReports.innerHTML = "";
        els.osintFindings.innerHTML = "";
        els.osintCandidates.innerHTML = "";
        state.showCandidates = false;
        updateCandidateVisibility();
        els.osintSummary.innerHTML = `
            <div class="subhead">Mission Signals</div>
            <div class="mission-placeholder">Awaiting run.</div>
        `;
        setBtnLoading(els.osintStartBtn, false);
        setOsintRunState("Idle", false);
    }

    function resetFormFields() {
        els.searchInput.value = "";
        els.regionSelect.value = "GLOBAL";
        els.customCountryInput.value = "";
        els.currencyInput.value = "";
        els.maxResultsSelect.value = "15";
        els.confidenceSelect.value = "balanced";
        els.runtimeModeSelect.value = "public";
        els.filterInput.value = "";
        els.sortSelect.value = "trust";
        els.lensSelect.value = "all";
        els.osintUsernames.value = "";
        els.osintProfile.value = "balanced";
        els.osintTags.value = "";
        els.osintNoExtracting.checked = false;
        els.osintAuthorized.checked = false;
        els.osintEngineMaigret.checked = true;
        els.osintEngineSherlock.checked = true;
        updateRegionInputs();
    }

    function connectOsintStream(jobId) {
        if (state.osintEventSource) {
            state.osintEventSource.close();
        }
        const eventSource = new EventSource(`/api/osint/progress/${jobId}`);
        state.osintEventSource = eventSource;
        let logCount = 0;

        eventSource.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (data.type === "heartbeat") return;

            if (data.type === "start") {
                els.osintProgressBar.style.width = "16%";
                appendOsintLog(`${data.message || "Started"} | profile ${data.profile || "balanced"}`, "info");
                renderOsintMission({
                    summary: {},
                    profile: data.profile,
                    runner: Object.entries(data.runners || {}).map(([name, kind]) => `${name}:${kind}`).join(" | "),
                    engines: data.engines || [],
                    policy: "Public username OSINT only. Authorized research required.",
                });
                return;
            }

            if (data.type === "engine_start") {
                appendOsintLog(`${data.engine}: started`, "info");
                return;
            }

            if (data.type === "log") {
                logCount += 1;
                els.osintProgressBar.style.width = `${Math.min(88, 16 + logCount * 2)}%`;
                appendOsintLog(`${data.engine ? `${data.engine}: ` : ""}${data.message || "OSINT signal"}`, "info");
                return;
            }

            if (data.type === "engine_complete") {
                appendOsintLog(`${data.engine}: finished (${data.return_code})`, "success");
                return;
            }

            if (data.type === "engine_error") {
                appendOsintLog(`${data.engine}: ${data.message || "engine error"}`, "error");
                return;
            }

            if (data.type === "complete") {
                els.osintProgressBar.style.width = "100%";
                appendOsintLog(`Complete. ${data.claimed || 0} claimed profiles.`, "success");
                showOsintStatus(`OSINT complete in ${formatDuration(data.duration_seconds)}.`, "success");
                eventSource.close();
                state.osintEventSource = null;
                setBtnLoading(els.osintStartBtn, false);
                setOsintRunState("Complete", false);
                fetchOsintResults(jobId);
                return;
            }

            if (data.type === "error") {
                appendOsintLog(data.message || "OSINT job failed.", "error");
                showOsintStatus(data.message || "OSINT job failed.", "error");
                eventSource.close();
                state.osintEventSource = null;
                setBtnLoading(els.osintStartBtn, false);
                setOsintRunState("Idle", false);
            }
        };

        eventSource.onerror = () => {
            appendOsintLog("OSINT progress stream closed.", "warn");
            eventSource.close();
            state.osintEventSource = null;
            setBtnLoading(els.osintStartBtn, false);
            if (!state.osintResults) setOsintRunState("Review", false);
        };
    }

    async function fetchOsintResults(jobId) {
        try {
            const res = await fetch(`/api/osint/results/${jobId}`);
            const data = await res.json();
            if (!res.ok || data.error) throw new Error(data.error || "Failed to load OSINT results");

            state.osintResults = data;
            renderOsintResults(data);
        } catch (err) {
            appendOsintLog(err.message, "error");
            showOsintStatus(err.message, "error");
        }
    }

    function renderOsintResults(data) {
        const summary = data.summary || {};
        const identities = data.identities || [];
        els.osintResultsSection.style.display = "block";
        els.osintStatsRow.innerHTML = [
            statCard(identities.length, "Identity targets"),
            statCard(summary.claimed || 0, "Confirmed profiles"),
            statCard(summary.candidate_count || 0, "Passive candidates"),
            statCard(summary.data_points || 0, "Extracted data points"),
            statCard(summary.sites_scanned || 0, "Sites confirmed"),
            statCard(summary.source_map_size || 0, "Mapped platforms"),
            statCard(formatDuration(data.duration_seconds), "Runtime"),
            statCard((data.reports || []).length, "Generated reports"),
            statCard(data.profile || "balanced", "Scan profile"),
            statCard((data.engines || []).join(" + ") || "fusion", "Engines"),
        ].join("");
        renderOsintMission(data);
        renderOsintGraph(data);
        renderOsintFindings(data);
        renderOsintCandidates(data);
        updateCandidateVisibility();
        renderOsintReports(data);
        updateTopMetrics();
        refreshIcons();
        if (state.mode === "osint") {
            els.osintResultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
        }
    }

    function renderOsintMission(data) {
        const summary = data.summary || {};
        els.osintSummary.innerHTML = `
            <div class="subhead">Mission Signals</div>
            <div class="mission-grid">
                ${factRow("Profile", data.profile || "balanced")}
                ${factRow("Engines", (data.engines || []).join(" + ") || data.runner || "fusion")}
                ${factRow("Runners", Object.entries(data.runners || {}).map(([name, kind]) => `${name}:${kind}`).join(" | ") || data.runner || "pending")}
                ${factRow("Claimed", summary.claimed || 0)}
                ${factRow("Passive Candidates", summary.candidate_count || 0)}
                ${factRow("Mapped Platforms", summary.source_map_size || 0)}
                ${factRow("Data Points", summary.data_points || 0)}
            </div>
            <div class="mission-block">
                <strong>Engine Signals</strong>
                <div class="chip-cloud">${countChips(summary.engine_counts, "No engine signals yet")}</div>
            </div>
            <div class="mission-block">
                <strong>Countries</strong>
                <div class="chip-cloud">${countChips(summary.country_counts, "No country tags yet")}</div>
            </div>
            <div class="mission-block">
                <strong>Categories</strong>
                <div class="chip-cloud">${countChips(summary.tag_counts, "No category tags yet")}</div>
            </div>
            <p class="policy-note">${escapeHtml(data.policy || "Public username OSINT only.")}</p>
        `;
    }

    function renderOsintGraph(data) {
        const identities = data.identities || [];
        const findings = identities.flatMap((identity) => (identity.findings || []).map((finding) => ({
            ...finding,
            username: identity.username,
        }))).sort((a, b) => (b.confidence || 0) - (a.confidence || 0)).slice(0, 24);

        if (!identities.length && !findings.length) {
            els.osintGraph.innerHTML = `<div class="mission-placeholder">No graph data yet.</div>`;
            return;
        }

        els.osintGraph.innerHTML = `
            <div class="graph-core">
                ${identities.map((identity) => `
                    <div class="graph-node identity-node">
                        <i data-lucide="user-round-search"></i>
                        <strong>@${escapeHtml(identity.username)}</strong>
                        <span>${identity.claimed_count || 0} confirmed | ${identity.candidate_count || 0} candidates</span>
                    </div>
                `).join("")}
            </div>
            <div class="graph-sites">
                ${findings.map((finding) => `
                    <a class="graph-node site-node" href="${escapeAttr(safeUrl(finding.url))}" target="_blank" rel="noreferrer">
                        <i data-lucide="network"></i>
                        <strong>${escapeHtml(finding.site || "Unknown site")}</strong>
                        <span>@${escapeHtml(finding.username)} | ${formatPercent(finding.confidence || 0)} | ${escapeHtml((finding.engines || [finding.engine || "osint"]).join("+"))}</span>
                    </a>
                `).join("")}
            </div>
        `;
    }

    function renderOsintFindings(data) {
        const identities = data.identities || [];
        if (!identities.length) {
            els.osintFindings.innerHTML = `<div class="mission-placeholder">No findings parsed from Maigret reports yet.</div>`;
            return;
        }

        els.osintFindings.innerHTML = identities.map((identity) => {
            const findings = (identity.findings || []).slice(0, 16);
            return `
                <article class="osint-card">
                    <div class="osint-card-head">
                        <div>
                            <p class="eyebrow">Target</p>
                            <h3>@${escapeHtml(identity.username)}</h3>
                        </div>
                        <span class="badge ecom">${identity.claimed_count || 0} claimed</span>
                    </div>
                    <div class="signal-row">
                        <span class="badge source">${identity.data_point_count || 0} data points</span>
                        <span class="badge">${identity.candidate_count || 0} candidates</span>
                        <span class="badge">${identity.site_count || 0} scanned sites</span>
                        ${countChips(identity.engine_counts, "")}
                        ${countChips(identity.country_counts, "")}
                    </div>
                    <div class="finding-list">
                        ${findings.length ? findings.map(osintFindingRow).join("") : '<div class="mission-placeholder">No claimed profiles found.</div>'}
                    </div>
                </article>
            `;
        }).join("");
    }

    function renderOsintCandidates(data) {
        const identities = data.identities || [];
        const cards = identities.map((identity) => {
            const grouped = {};
            (identity.candidate_profiles || []).forEach((candidate) => {
                const key = candidate.category || "candidate";
                if (!grouped[key]) grouped[key] = [];
                grouped[key].push(candidate);
            });
            const groups = Object.entries(grouped).slice(0, 12);
            return `
                <article class="osint-card">
                    <div class="osint-card-head">
                        <div>
                            <p class="eyebrow">Passive Map</p>
                            <h3>@${escapeHtml(identity.username)}</h3>
                        </div>
                        <span class="badge warn">${identity.candidate_count || 0} unconfirmed</span>
                    </div>
                    <p class="candidate-note">Generated public profile leads. These are not confirmed accounts until an engine or human review verifies them.</p>
                    <div class="candidate-groups">
                        ${groups.map(([category, items]) => `
                            <div class="candidate-group">
                                <strong>${escapeHtml(category)} (${items.length})</strong>
                                <div class="candidate-links">
                                    ${items.slice(0, 10).map((item) => `
                                        <a href="${escapeAttr(safeUrl(item.url))}" target="_blank" rel="noreferrer">
                                            <span>${escapeHtml(item.site)}</span>
                                            <small>${formatPercent(item.confidence || 0)}</small>
                                        </a>
                                    `).join("")}
                                </div>
                            </div>
                        `).join("") || '<div class="mission-placeholder">No passive candidates generated.</div>'}
                    </div>
                </article>
            `;
        });
        els.osintCandidates.innerHTML = cards.join("");
        updateCandidateVisibility();
    }

    function toggleOsintCandidates() {
        state.showCandidates = !state.showCandidates;
        updateCandidateVisibility();
    }

    function updateCandidateVisibility() {
        if (!els.osintCandidates || !els.toggleCandidatesBtn) return;
        els.osintCandidates.hidden = !state.showCandidates;
        const label = els.toggleCandidatesBtn.querySelector("span");
        const icon = els.toggleCandidatesBtn.querySelector("i");
        if (label) label.textContent = state.showCandidates ? "Hide Leads" : "Show Leads";
        if (icon) icon.setAttribute("data-lucide", state.showCandidates ? "eye-off" : "eye");
        refreshIcons();
    }

    function osintFindingRow(finding) {
        const dataPoints = (finding.data_points || []).slice(0, 4);
        const engines = finding.engines || [finding.engine || "osint"];
        const engineSet = new Set(engines.map((engine) => String(engine).toLowerCase()));
        const tags = (finding.tags || []).filter((tag) => !engineSet.has(String(tag).toLowerCase())).slice(0, 4);
        return `
            <div class="finding-row">
                <div>
                    <a href="${escapeAttr(safeUrl(finding.url))}" target="_blank" rel="noreferrer">${escapeHtml(finding.site || "Unknown site")}</a>
                    <div class="finding-meta">
                        <span>${formatPercent(finding.confidence || 0)} confidence</span>
                        <span>${escapeHtml(engines.join("+"))}</span>
                        ${tags.map((tag) => `<span>${escapeHtml(tag)}</span>`).join("")}
                    </div>
                </div>
                <div class="finding-points">
                    ${dataPoints.length ? dataPoints.map((point) => `<span title="${escapeAttr(point.value)}">${escapeHtml(point.label)}: ${escapeHtml(point.value)}</span>`).join("") : '<span>No extracted fields</span>'}
                </div>
            </div>
        `;
    }

    function renderOsintReports(data) {
        const reports = data.reports || [];
        if (!reports.length) {
            els.osintReports.innerHTML = `<div class="mission-placeholder">No downloadable reports generated.</div>`;
            return;
        }
        els.osintReports.innerHTML = reports.map((name) => {
            const icon = name.endsWith(".json") ? "braces" : name.endsWith(".html") ? "panel-top-open" : "file-text";
            return `
                <a class="report-link" href="/api/osint/report/${encodeURIComponent(data.job_id)}/${encodeURIComponent(name)}">
                    <i data-lucide="${icon}"></i>
                    <span>${escapeHtml(name)}</span>
                </a>
            `;
        }).join("");
    }

    function showOsintStatus(message, type = "info") {
        els.osintStatus.className = `status-bar ${type}`;
        els.osintStatus.textContent = message;
        els.osintStatus.style.display = "block";
    }

    function appendOsintLog(message, type = "info") {
        const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
        els.osintLog.insertAdjacentHTML("beforeend", `
            <div class="log-entry ${type}">
                <time>${escapeHtml(time)}</time>
                <span>${escapeHtml(message)}</span>
            </div>
        `);
        els.osintLog.scrollTop = els.osintLog.scrollHeight;
    }

    function setOsintRunState(label, active) {
        els.osintRunState.textContent = label;
        els.osintRunState.classList.toggle("active", Boolean(active));
    }

    function countChips(counts, emptyLabel) {
        const entries = Object.entries(counts || {}).slice(0, 8);
        if (!entries.length) return emptyLabel ? `<span class="badge">${escapeHtml(emptyLabel)}</span>` : "";
        return entries.map(([key, value]) => `<span class="badge">${escapeHtml(key)} ${escapeHtml(value)}</span>`).join("");
    }

    function formatDuration(seconds) {
        const value = Number(seconds);
        if (!Number.isFinite(value) || value <= 0) return "N/A";
        if (value < 60) return `${value.toFixed(value < 10 ? 1 : 0)}s`;
        const mins = Math.floor(value / 60);
        const secs = Math.round(value % 60);
        return `${mins}m ${secs}s`;
    }

    function statCard(value, label) {
        return `
            <div class="stat-card">
                <div class="stat-val">${escapeHtml(String(value))}</div>
                <div class="stat-label">${escapeHtml(label)}</div>
            </div>
        `;
    }

    function insightCard(title, value, meta) {
        return `
            <div class="insight-card">
                <div class="insight-title">${escapeHtml(title)}</div>
                <div class="insight-value">${escapeHtml(value)}</div>
                <div class="insight-meta">${escapeHtml(meta || "")}</div>
            </div>
        `;
    }

    function intelMetric(label, value) {
        return `
            <div class="intel-metric">
                <strong>${escapeHtml(String(value))}</strong>
                <span>${escapeHtml(label)}</span>
            </div>
        `;
    }

    function intelFocus(title, value, meta) {
        return `
            <div class="intel-focus">
                <span>${escapeHtml(title)}</span>
                <strong>${escapeHtml(value || "N/A")}</strong>
                <small>${escapeHtml(meta || "")}</small>
            </div>
        `;
    }

    function priceBandChart(bands) {
        const entries = ["low", "mid", "high"].map((name) => {
            const band = (bands || {})[name] || {};
            return `
                <div class="band-segment ${name}">
                    <strong>${escapeHtml(name.toUpperCase())}</strong>
                    <span>${escapeHtml(band.min ?? "N/A")} - ${escapeHtml(band.max ?? "N/A")}</span>
                    <small>${escapeHtml(band.count || 0)} item(s)</small>
                </div>
            `;
        }).join("");
        return `<div class="price-band-chart">${entries}</div>`;
    }

    function comparisonList(title, rows, formatter) {
        const items = (rows || []).slice(0, 6);
        return `
            <div class="intel-list">
                <strong>${escapeHtml(title)}</strong>
                ${items.length ? items.map((row) => `<span>${escapeHtml(formatter(row))}</span>`).join("") : '<span>No data yet</span>'}
            </div>
        `;
    }

    function recommendationList(title, notes) {
        const items = (notes || []).slice(0, 5);
        return `
            <div class="intel-list">
                <strong>${escapeHtml(title)}</strong>
                ${items.length ? items.map((note) => `<span>${escapeHtml(note)}</span>`).join("") : '<span>No recommendation generated.</span>'}
            </div>
        `;
    }

    function qualityBlock(title, value) {
        return `
            <div class="quality-block">
                <span>${escapeHtml(title)}</span>
                <strong>${escapeHtml(value)}</strong>
            </div>
        `;
    }

    function compactCounts(counts, emptyLabel) {
        const entries = Object.entries(counts || {}).filter(([, value]) => Number(value) > 0).slice(0, 3);
        if (!entries.length) return emptyLabel;
        return entries.map(([key, value]) => `${key}:${Number(value) > 0 && Number(value) <= 1 ? formatPercent(value) : value}`).join(" | ");
    }

    function priceConsensusText(consensus) {
        if (!consensus || consensus.status === "no_price") return "No price consensus";
        const median = Number(consensus.median);
        const medianText = Number.isFinite(median) ? formatNumber(median) : "N/A";
        return `${String(consensus.status || "mixed").toUpperCase()} around ${medianText}`;
    }

    function productRefText(product) {
        const price = product.price_value ? `${formatNumber(product.price_value)} ${product.currency || ""}`.trim() : product.price || "N/A";
        return `${price} | ${formatPercent(product.trust_score || 0)} trust`;
    }

    function miniMeter(label, value) {
        const pct = clamp(Math.round((Number(value) || 0) * 100), 0, 100);
        return `
            <div class="mini-meter">
                <span>${escapeHtml(label)}</span>
                <div class="meter"><span style="width:${pct}%"></span></div>
                <strong>${pct}%</strong>
            </div>
        `;
    }

    function factRow(label, value) {
        const display = value === undefined || value === null || value === "" ? "N/A" : value;
        return `
            <div class="fact-row">
                <span>${escapeHtml(label)}</span>
                <strong>${escapeHtml(display)}</strong>
            </div>
        `;
    }

    function showStatus(message, type = "info") {
        els.searchStatus.className = `status-bar ${type}`;
        els.searchStatus.textContent = message;
        els.searchStatus.style.display = "block";
    }

    function appendLog(message, type = "info") {
        const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
        els.progressLog.insertAdjacentHTML("beforeend", `
            <div class="log-entry ${type}">
                <time>${escapeHtml(time)}</time>
                <span>${escapeHtml(message)}</span>
            </div>
        `);
        els.progressLog.scrollTop = els.progressLog.scrollHeight;
    }

    function setBtnLoading(btn, isLoading) {
        const loader = btn.querySelector(".btn-loader");
        const text = btn.querySelector(".btn-text");
        if (loader) loader.style.display = isLoading ? "inline-block" : "none";
        if (text) text.style.display = isLoading ? "none" : "inline-block";
        btn.disabled = isLoading;
    }

    function setRunState(label, active) {
        els.runState.textContent = label;
        els.runState.classList.toggle("active", Boolean(active));
    }

    function updateRegionInputs() {
        const custom = els.regionSelect.value === "CUSTOM";
        els.customCountryInput.disabled = !custom;
        els.customCountryInput.placeholder = custom ? "Any country" : "Preset controlled";
        els.currencyInput.placeholder = custom ? "ISO code" : "Currency";
        if (!custom) {
            els.customCountryInput.value = "";
        }
    }

    function regionBadgeLabel(item) {
        const match = (item.region_match || "").toLowerCase();
        if (match === "local") return "Local";
        if (match === "regional") return "Regional";
        if (match === "global") return "Global";
        if ((item.discovery_mode || "").includes("discovery")) return "Discovery";
        return "Source";
    }

    function updateTopMetrics() {
        if (state.mode === "osint") {
            const summary = (state.osintResults || {}).summary || {};
            els.metricSourcesLabel.textContent = "Sites";
            els.metricProductsLabel.textContent = "Profiles";
            els.metricTrustLabel.textContent = "Signals";
            els.metricSources.textContent = String(summary.sites_scanned || 0);
            els.metricProducts.textContent = String(summary.claimed || 0);
            els.metricTrust.textContent = String(summary.data_points || 0);
            return;
        }

        els.metricSourcesLabel.textContent = "Sources";
        els.metricProductsLabel.textContent = "Products";
        els.metricTrustLabel.textContent = "Trust";
        els.metricSources.textContent = String(state.sources.length);
        els.metricProducts.textContent = String(state.products.length);
        const trust = state.summary.avg_trust || average(state.products.map(trustScore));
        els.metricTrust.textContent = formatPercent(trust);
    }

    function selectedOsintEngines() {
        const engines = [];
        if (els.osintEngineMaigret.checked) engines.push("maigret");
        if (els.osintEngineSherlock.checked) engines.push("sherlock");
        return engines;
    }

    function showToast(message) {
        els.toast.textContent = message;
        els.toast.hidden = false;
        window.clearTimeout(showToast.timer);
        showToast.timer = window.setTimeout(() => {
            els.toast.hidden = true;
        }, 4600);
    }

    function formatProductPrice(p) {
        const value = Number(p.price_value);
        const currency = p.currency || "";
        if (Number.isFinite(value) && value > 0) {
            return `${formatNumber(value)} ${currency}`.trim();
        }
        return p.price ? `${p.price} ${currency}`.trim() : "N/A";
    }

    function formatPriceRange(min, max, products) {
        const currency = (products.find((p) => p.currency) || {}).currency || "";
        if (!Number.isFinite(Number(min)) || !Number.isFinite(Number(max))) return "N/A";
        if (Number(min) === Number(max)) return `${formatNumber(min)} ${currency}`.trim();
        return `${formatNumber(min)} - ${formatNumber(max)} ${currency}`.trim();
    }

    function formatNumber(value) {
        return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(Number(value));
    }

    function formatPercent(value) {
        return `${clamp(Math.round((Number(value) || 0) * 100), 0, 100)}%`;
    }

    function numericPrice(p, fallback = Number.POSITIVE_INFINITY) {
        const value = Number(p.price_value);
        return Number.isFinite(value) && value > 0 ? value : fallback;
    }

    function trustScore(p) {
        return Number((p.custom_fields || {}).trust_score || p.quality_score || p.extraction_confidence || 0);
    }

    function average(values) {
        const nums = values.map(Number).filter((v) => Number.isFinite(v));
        return nums.length ? nums.reduce((sum, value) => sum + value, 0) / nums.length : 0;
    }

    function countWarnings(products) {
        return products.reduce((sum, p) => sum + ((p.accuracy_warnings || []).length), 0);
    }

    function clamp(value, min, max) {
        return Math.min(max, Math.max(min, value));
    }

    function domainFromUrl(url) {
        try {
            return new URL(url).hostname.replace(/^www\./, "");
        } catch {
            return "";
        }
    }

    function safeUrl(url) {
        if (!url) return "#";
        try {
            const parsed = new URL(url, window.location.origin);
            return ["http:", "https:"].includes(parsed.protocol) ? parsed.href : "#";
        } catch {
            return "#";
        }
    }

    function safeImageUrl(url) {
        const safe = safeUrl(url);
        return safe === "#" ? "" : safe;
    }

    function escapeHtml(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    function escapeAttr(value) {
        return escapeHtml(value);
    }

    function refreshIcons() {
        if (window.lucide && typeof window.lucide.createIcons === "function") {
            window.lucide.createIcons();
        }
    }
});
