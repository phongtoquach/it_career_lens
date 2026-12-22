/**
 * IT Career Lens — Page 1: Market Overview Controller
 * Renders summary metrics, native Canvas weekly trend chart,
 * ranked regional horizontal bar chart, top skills table, and top roles table.
 */
(function (global) {
    "use strict";

    var formatInt = new Intl.NumberFormat("vi-VN").format;
    var formatPercent = new Intl.NumberFormat("vi-VN", {
        style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1
    }).format;
    var panels = {};
    var latestProvinceRanking;

    var state = {
        sourceId: "all",
        provinceId: "all",
        skillRoleCode: "all",
        provinceLimit: 5,
        hoveredWeekIndex: -1
    };

    var latestWeeklyPoints = [];
    var latestCanvasGeometry = [];

    var els = {};

    function cacheElements() {
        els.overview = document.getElementById("home-overview");
        els.jobsUrl = els.overview.dataset.jobsUrl;
        els.sourceSelect = document.getElementById("filter-source");
        els.provinceSelect = document.getElementById("filter-province");
        els.resetBtn = document.getElementById("reset-filters-btn");
        els.emptyResetBtn = document.getElementById("empty-reset-btn");

        els.metricPostings = document.getElementById("metric-postings");
        els.metricPostingsLink = document.getElementById("metric-postings-link");
        els.metricRoles = document.getElementById("metric-roles");
        els.metricSalaryRate = document.getElementById("metric-salary-rate");
        els.metricSalaryRateNote = document.getElementById("metric-salary-rate-note");
        els.metricSalaryLink = document.getElementById("metric-salary-link");

        els.emptyBanner = document.getElementById("dashboard-empty");

        els.trendPanel = document.getElementById("trend-panel");
        els.trendCanvas = document.getElementById("trend-canvas");
        els.trendDetails = els.trendPanel.querySelector("details");
        els.trendReadout = document.getElementById("trend-readout");
        els.trendCaption = document.getElementById("trend-caption");
        els.trendTableBody = document.getElementById("trend-table-body");

        els.provinceLimitBtns = document.querySelectorAll("[data-province-limit]");
        els.provinceContainer = document.getElementById("province-chart-container");

        els.skillsRoleFilter = document.getElementById("skills-role-filter");
        els.skillsScope = document.getElementById("skills-scope");
        els.skillsContainer = document.getElementById("skills-table-container");
        els.rolesContainer = document.getElementById("roles-table-container");
    }

    function escapeHtml(text) {
        return String(text)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function buildJobsUrl(opts) {
        var params = new URLSearchParams();

        var source = opts && opts.hasOwnProperty("sourceId") ? opts.sourceId : state.sourceId;
        if (source && source !== "all") {
            params.set("source", source);
        }

        var province = opts && opts.hasOwnProperty("provinceId") ? opts.provinceId : state.provinceId;
        if (province && province !== "all") {
            params.set("province", province);
        }

        if (opts && opts.roleCode && opts.roleCode !== "all") {
            params.set("role", opts.roleCode);
        }

        if (opts && opts.skillId && opts.skillId !== "all") {
            params.set("skill", opts.skillId);
        }

        if (opts && opts.salaryEligibleOnly) {
            params.set("salary_eligible", "1");
        }

        var qs = params.toString();
        return qs ? els.jobsUrl + "?" + qs : els.jobsUrl;
    }

    function updateResetVisibility() {
        var isModified =
            state.sourceId !== "all" ||
            state.provinceId !== "all" ||
            state.skillRoleCode !== "all";
        els.resetBtn.classList.toggle("hidden", !isModified);
    }

    function resetAllFilters() {
        state.sourceId = "all";
        state.provinceId = "all";
        state.skillRoleCode = "all";
        state.hoveredWeekIndex = -1;

        els.sourceSelect.value = "all";
        els.provinceSelect.value = "all";
        els.skillsRoleFilter.value = "all";
        refreshAll();
    }

    function syncProvinceLimitButtons() {
        els.provinceLimitBtns.forEach(function (btn) {
            var active = Number(btn.getAttribute("data-province-limit")) === state.provinceLimit;
            btn.classList.toggle("is-active", active);
            btn.setAttribute("aria-pressed", String(active));
        });
    }

    /* --------------------------------------------------------------------------
       Render: Native Canvas Weekly Trend Chart
       -------------------------------------------------------------------------- */
    function drawTrendChart(weeklyTrend) {
        latestWeeklyPoints = weeklyTrend;
        var canvas = els.trendCanvas;
        if (!canvas) return;

        var ctx = canvas.getContext("2d");
        var dpr = global.devicePixelRatio || 1;
        var cssWidth = canvas.clientWidth || 640;
        var cssHeight = 290;

        canvas.width = Math.round(cssWidth * dpr);
        canvas.height = Math.round(cssHeight * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

        ctx.clearRect(0, 0, cssWidth, cssHeight);

        var padLeft = 44;
        var padRight = 18;
        var padTop = 20;
        var padBottom = 42;
        var plotW = Math.max(80, cssWidth - padLeft - padRight);
        var plotH = cssHeight - padTop - padBottom;

        var maxVal = 0;
        for (var i = 0; i < weeklyTrend.length; i++) {
            if (weeklyTrend[i].count > maxVal) maxVal = weeklyTrend[i].count;
        }

        var yStep = maxVal <= 5 ? 1 : maxVal <= 20 ? 5 : maxVal <= 50 ? 10 : Math.ceil(maxVal / 4 / 5) * 5;
        var yMax = Math.max(4, Math.ceil((maxVal || 1) / yStep) * yStep);
        var gridLines = Math.round(yMax / yStep);
        if (gridLines > 6) {
            yStep = Math.ceil(yMax / 4);
            yMax = yStep * 4;
            gridLines = 4;
        }

        ctx.font = '12px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
        ctx.textBaseline = "middle";

        // Horizontal grid lines & Y-axis labels
        for (var g = 0; g <= gridLines; g++) {
            var val = g * yStep;
            var y = padTop + plotH - (val / yMax) * plotH;

            ctx.beginPath();
            ctx.strokeStyle = g === 0 ? "#C6BFB1" : "#EAE5DB";
            ctx.lineWidth = 1;
            ctx.moveTo(padLeft, Math.round(y) + 0.5);
            ctx.lineTo(padLeft + plotW, Math.round(y) + 0.5);
            ctx.stroke();

            ctx.fillStyle = "#52616F";
            ctx.textAlign = "right";
            ctx.fillText(formatInt(val), padLeft - 10, y);
        }

        // Compute point coordinates
        var n = weeklyTrend.length;
        latestCanvasGeometry = [];
        for (var idx = 0; idx < n; idx++) {
            var x = n === 1 ? padLeft + plotW / 2 : padLeft + (idx / (n - 1)) * plotW;
            var yPt = padTop + plotH - (weeklyTrend[idx].count / yMax) * plotH;
            latestCanvasGeometry.push({ x: x, y: yPt, data: weeklyTrend[idx] });
        }

        if (n > 0) {
            // Subtle editorial tint area beneath primary line
            ctx.beginPath();
            ctx.moveTo(latestCanvasGeometry[0].x, padTop + plotH);
            for (var a = 0; a < n; a++) {
                ctx.lineTo(latestCanvasGeometry[a].x, latestCanvasGeometry[a].y);
            }
            ctx.lineTo(latestCanvasGeometry[n - 1].x, padTop + plotH);
            ctx.closePath();
            ctx.fillStyle = "rgba(155, 66, 43, 0.08)";
            ctx.fill();

            // Primary editorial line (#9B422B)
            ctx.beginPath();
            for (var l = 0; l < n; l++) {
                if (l === 0) ctx.moveTo(latestCanvasGeometry[l].x, latestCanvasGeometry[l].y);
                else ctx.lineTo(latestCanvasGeometry[l].x, latestCanvasGeometry[l].y);
            }
            ctx.strokeStyle = "#9B422B";
            ctx.lineWidth = 2.25;
            ctx.lineJoin = "round";
            ctx.lineCap = "round";
            ctx.stroke();

            // Active vertical guideline if hovered
            if (state.hoveredWeekIndex >= 0 && state.hoveredWeekIndex < n) {
                var hp = latestCanvasGeometry[state.hoveredWeekIndex];
                ctx.beginPath();
                ctx.setLineDash([3, 3]);
                ctx.strokeStyle = "#B0A798";
                ctx.lineWidth = 1;
                ctx.moveTo(Math.round(hp.x) + 0.5, padTop);
                ctx.lineTo(Math.round(hp.x) + 0.5, padTop + plotH);
                ctx.stroke();
                ctx.setLineDash([]);
            }

            // Data points & readable labels
            var maxLabels = cssWidth < 460 ? 5 : 9;
            var labelStride = Math.max(1, Math.ceil(n / maxLabels));

            for (var p = 0; p < n; p++) {
                var pt = latestCanvasGeometry[p];
                var isHovered = p === state.hoveredWeekIndex;

                if (n <= 24 || isHovered) {
                    ctx.beginPath();
                    ctx.arc(pt.x, pt.y, isHovered ? 5.5 : 3.5, 0, Math.PI * 2);
                    ctx.fillStyle = isHovered ? "#9B422B" : "#FFFEFB";
                    ctx.fill();
                    ctx.lineWidth = 2;
                    ctx.strokeStyle = "#9B422B";
                    ctx.stroke();
                }

                // Value label above point when sparse enough or hovered
                if (n <= 7 || isHovered) {
                    ctx.fillStyle = "#182C42";
                    ctx.font = isHovered
                        ? '600 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif'
                        : '500 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
                    ctx.textAlign = "center";
                    ctx.textBaseline = "bottom";
                    ctx.fillText(formatInt(pt.data.count), pt.x, pt.y - 8);
                }

                // X-axis tick label
                if (p === 0 || p === n - 1 || (p % labelStride === 0 && n - 1 - p >= labelStride / 2)) {
                    ctx.fillStyle = "#52616F";
                    ctx.font = '11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
                    ctx.textAlign = p === 0 ? "left" : p === n - 1 ? "right" : "center";
                    ctx.textBaseline = "top";
                    ctx.fillText(pt.data.label, pt.x, padTop + plotH + 10);
                }
            }
        }

        updateTrendReadout(weeklyTrend);
    }

    function updateTrendReadout(weeklyTrend) {
        if (!weeklyTrend || weeklyTrend.length === 0) {
            els.trendReadout.innerHTML = "<span>Không có dữ liệu tuần để hiển thị.</span>";
            return;
        }

        if (state.hoveredWeekIndex >= 0 && state.hoveredWeekIndex < weeklyTrend.length) {
            var pt = weeklyTrend[state.hoveredWeekIndex];
            els.trendReadout.innerHTML =
                "<span>Tuần <strong>" +
                escapeHtml(pt.rangeLabel) +
                "</strong></span><span>Số tin đăng: <strong>" +
                formatInt(pt.count) +
                " tin</strong></span>";
            return;
        }

        // Default summary: peak week + latest week
        var peak = weeklyTrend[0];
        for (var i = 1; i < weeklyTrend.length; i++) {
            if (weeklyTrend[i].count > peak.count) peak = weeklyTrend[i];
        }
        var latest = weeklyTrend[weeklyTrend.length - 1];
        els.trendReadout.innerHTML =
            "<span>Cao nhất: <strong>" +
            escapeHtml(peak.rangeLabel) +
            "</strong> (" +
            formatInt(peak.count) +
            " tin)</span><span>Tuần gần nhất: <strong>" +
            formatInt(latest.count) +
            " tin</strong></span>";
    }

    function renderTrendTableAndAccessibility(weeklyTrend) {
        var html = "";
        var summaryParts = [];
        for (var i = 0; i < weeklyTrend.length; i++) {
            var w = weeklyTrend[i];
            html +=
                "<tr><td>" +
                escapeHtml(w.rangeLabel) +
                '</td><td class="col-num">' +
                formatInt(w.count) +
                "</td></tr>";
            summaryParts.push("Tuần " + w.rangeLabel + ": " + w.count + " tin");
        }
        els.trendTableBody.innerHTML = html;
        els.trendCaption.textContent =
            "Xu hướng số tin tuyển dụng theo tuần. " + summaryParts.join("; ") + ".";
        els.trendCanvas.setAttribute(
            "aria-label",
            "Biểu đồ đường xu hướng số tin tuyển dụng qua " + weeklyTrend.length + " tuần."
        );
    }

    /* --------------------------------------------------------------------------
       Render: Ranked Regional Horizontal Bar Chart (HTML/CSS)
       Scaled consistently against the largest displayed posting count.
       -------------------------------------------------------------------------- */
    function renderProvinceChart(provinceRanking) {
        latestProvinceRanking = provinceRanking;
        var items = provinceRanking.items;
        if (!items || items.length === 0) {
            els.provinceContainer.innerHTML =
                '<p class="empty-state-text">Không có dữ liệu tỉnh/thành cho nguồn đã chọn.</p>';
            return;
        }

        var maxCount = 0;
        for (var m = 0; m < items.length; m++) {
            if (items[m].count > maxCount) maxCount = items[m].count;
        }

        var html = '<ol class="bar-list" aria-label="Xếp hạng tỉnh/thành theo số tin tuyển dụng">';

        for (var i = 0; i < items.length; i++) {
            var item = items[i];
            var pct = item.count > 0 && maxCount > 0 ? Math.min(100, Math.max(2, (item.count / maxCount) * 100)) : 0;
            var isSelected = state.provinceId !== "all" && state.provinceId === item.id;
            // Link to the province in this ranking row.
            var provinceJobsUrl = buildJobsUrl({
                sourceId: state.sourceId,
                provinceId: item.id
            });

            html +=
                '<li class="bar-row-item' +
                (isSelected ? " is-selected-filter" : "") +
                '">' +
                '<a class="bar-row bar-row-link' +
                (isSelected ? " is-selected-filter" : "") +
                '" href="' +
                escapeHtml(provinceJobsUrl) +
                '" aria-label="Xem ' +
                formatInt(item.count) +
                " tin tuyển dụng tại " +
                escapeHtml(item.name) +
                '">' +
                '<span class="bar-label" title="' +
                escapeHtml(item.name) +
                '">' +
                escapeHtml(item.name) +
                (isSelected ? ' <span class="bar-filter-note">(đang lọc)</span>' : "") +
                "</span>" +
                '<div class="bar-track" aria-hidden="true">' +
                '<div class="bar-fill' +
                (isSelected ? " bar-fill--accent" : "") +
                '" style="width:' +
                pct.toFixed(1) +
                '%"></div>' +
                "</div>" +
                '<span class="bar-value">' +
                formatInt(item.count) +
                "</span>" +
                "</a>" +
                "</li>";
        }

        html += "</ol>";
        els.provinceContainer.innerHTML = html;
    }

    /* --------------------------------------------------------------------------
       Render: Top Skills Table (with local role filter)
       Percentage bar chart scaled consistently on 0-100% of filtered postings.
       -------------------------------------------------------------------------- */
    function renderSkillsTable(skillRanking) {
        els.skillsScope.textContent =
            "Số tin duy nhất nhắc đến kỹ năng (" +
            skillRanking.roleName +
            ": " +
            formatInt(skillRanking.groupTotalPostings) +
            " tin) · Thang thanh ngang: 0–100%";

        if (!skillRanking.items || skillRanking.items.length === 0) {
            els.skillsContainer.innerHTML =
                '<p class="empty-state-text">Không có kỹ năng nào được ghi nhận cho nhóm vị trí và bộ lọc hiện tại.</p>';
            return;
        }

        var rows = "";

        for (var i = 0; i < skillRanking.items.length; i++) {
            var sk = skillRanking.items[i];
            var rawSharePct = sk.share > 0 ? sk.share * 100 : 0;
            var barPct = rawSharePct > 0 ? Math.min(100, Math.max(2, rawSharePct)) : 0;
            var skillJobsUrl = buildJobsUrl({
                sourceId: state.sourceId,
                provinceId: state.provinceId,
                roleCode: state.skillRoleCode,
                skillId: sk.id
            });
            rows +=
                "<tr>" +
                "<td>" +
                '<a class="inline-bar-cell inline-bar-link" href="' +
                escapeHtml(skillJobsUrl) +
                '" aria-label="Xem ' +
                formatInt(sk.count) +
                " tin tuyển dụng có kỹ năng " +
                escapeHtml(sk.name) +
                '">' +
                '<span class="inline-bar-name">' +
                escapeHtml(sk.name) +
                "</span>" +
                '<div class="inline-bar-track" aria-hidden="true">' +
                '<div class="inline-bar-fill" style="width:' +
                barPct.toFixed(1) +
                '%"></div>' +
                "</div>" +
                "</a>" +
                "</td>" +
                '<td class="col-num">' +
                '<a class="table-num-link" href="' +
                escapeHtml(skillJobsUrl) +
                '">' +
                formatInt(sk.count) +
                "</a>" +
                "</td>" +
                '<td class="col-num">' +
                formatPercent(sk.share) +
                "</td>" +
                "</tr>";
        }

        els.skillsContainer.innerHTML =
            '<table class="data-table">' +
            "<thead><tr>" +
            '<th scope="col">Kỹ năng</th>' +
            '<th scope="col" class="col-num">Số tin</th>' +
            '<th scope="col" class="col-num">Tỷ lệ</th>' +
            "</tr></thead>" +
            "<tbody>" +
            rows +
            "</tbody></table>";
    }

    /* --------------------------------------------------------------------------
       Render: Top Roles Table
       Ranked by distinct posting count; scaled against largest displayed count.
       -------------------------------------------------------------------------- */
    function renderRolesTable(roleRanking) {
        if (!roleRanking.items || roleRanking.items.length === 0) {
            els.rolesContainer.innerHTML =
                '<p class="empty-state-text">Không có dữ liệu vị trí cho bộ lọc hiện tại.</p>';
            return;
        }

        var maxCount = 0;
        for (var m = 0; m < roleRanking.items.length; m++) {
            if (roleRanking.items[m].count > maxCount) maxCount = roleRanking.items[m].count;
        }

        var rows = "";

        for (var i = 0; i < roleRanking.items.length; i++) {
            var role = roleRanking.items[i];
            var barPct = role.count > 0 && maxCount > 0 ? Math.min(100, Math.max(2, (role.count / maxCount) * 100)) : 0;
            var roleJobsUrl = buildJobsUrl({
                sourceId: state.sourceId,
                provinceId: state.provinceId,
                roleCode: role.code
            });
            rows +=
                "<tr>" +
                '<td class="col-rank">' +
                (i + 1) +
                "</td>" +
                "<td>" +
                '<a class="inline-bar-cell inline-bar-link" href="' +
                escapeHtml(roleJobsUrl) +
                '" aria-label="Xem ' +
                formatInt(role.count) +
                " tin tuyển dụng vị trí " +
                escapeHtml(role.name) +
                '">' +
                '<span class="inline-bar-name">' +
                escapeHtml(role.name) +
                "</span>" +
                '<div class="inline-bar-track" aria-hidden="true">' +
                '<div class="inline-bar-fill" style="width:' +
                barPct.toFixed(1) +
                '%"></div>' +
                "</div>" +
                "</a>" +
                "</td>" +
                '<td class="col-num">' +
                '<a class="table-num-link" href="' +
                escapeHtml(roleJobsUrl) +
                '">' +
                formatInt(role.count) +
                "</a>" +
                "</td>" +
                '<td class="col-num">' +
                formatPercent(role.share) +
                "</td>" +
                "</tr>";
        }

        els.rolesContainer.innerHTML =
            '<table class="data-table">' +
            "<thead><tr>" +
            '<th scope="col" class="col-rank">#</th>' +
            '<th scope="col">Vị trí IT</th>' +
            '<th scope="col" class="col-num">Số tin</th>' +
            '<th scope="col" class="col-num">Tỷ trọng</th>' +
            "</tr></thead>" +
            "<tbody>" +
            rows +
            "</tbody></table>";
    }

    function renderSummary(summary) {
        els.metricPostings.textContent = formatInt(summary.totalPostings);
        els.metricRoles.textContent = formatInt(summary.distinctRolesCount);
        els.metricSalaryRate.textContent = formatPercent(summary.numericSalaryRate);
        els.metricSalaryRateNote.textContent =
            formatInt(summary.numericSalaryCount) + " / " +
            formatInt(summary.totalPostings) + " tin công bố VND/tháng";

        els.metricPostingsLink.href = buildJobsUrl();
        els.metricPostingsLink.classList.toggle("hidden", summary.totalPostings === 0);
        els.metricSalaryLink.href = buildJobsUrl({ salaryEligibleOnly: true });
        els.metricSalaryLink.classList.toggle("hidden", summary.numericSalaryCount === 0);
        els.emptyBanner.classList.toggle("hidden", summary.totalPostings !== 0);
    }

    function renderWeeklyTrend(data) {
        var isEmpty = data.items.length === 0;
        els.trendCanvas.classList.toggle("hidden", isEmpty);
        els.trendDetails.classList.toggle("hidden", isEmpty);
        renderTrendTableAndAccessibility(data.items);
        if (isEmpty) {
            latestWeeklyPoints = [];
            latestCanvasGeometry = [];
            updateTrendReadout(data.items);
        } else {
            drawTrendChart(data.items);
        }
    }

    function setupPanels() {
        var renderers = {
            summary: renderSummary,
            trend: renderWeeklyTrend,
            provinces: renderProvinceChart,
            skills: renderSkillsTable,
            roles: renderRolesTable
        };

        els.overview.querySelectorAll("[data-home-panel]").forEach(function (section) {
            var name = section.dataset.homePanel;
            var retry = section.querySelector("[data-panel-retry]");
            panels[name] = {
                section: section,
                retry: retry,
                status: section.querySelector("[data-panel-status]"),
                content: section.querySelector("[data-panel-content]"),
                render: renderers[name],
                request: null
            };
            retry.addEventListener("click", function () {
                loadPanel(name);
            });
        });
    }

    async function loadPanel(name) {
        var panel = panels[name];
        if (panel.request) panel.request.abort();
        var controller = new AbortController();
        panel.request = controller;

        var url = new URL(panel.section.dataset.url, global.location.href);
        url.searchParams.set("source", state.sourceId);
        if (name === "provinces") {
            url.searchParams.set("limit", String(state.provinceLimit));
            latestProvinceRanking = null;
        } else {
            url.searchParams.set("province", state.provinceId);
        }
        if (name === "skills") {
            url.searchParams.set("role", state.skillRoleCode);
            els.skillsScope.textContent = "";
        }
        if (name === "summary") els.emptyBanner.classList.add("hidden");
        if (name === "trend") state.hoveredWeekIndex = -1;

        panel.section.setAttribute("aria-busy", "true");
        panel.content.classList.add("hidden");
        panel.retry.classList.add("hidden");
        panel.status.classList.remove("hidden");
        panel.status.textContent = "Đang tải thống kê…";
        try {
            var response = await fetch(url, { signal: controller.signal });
            if (!response.ok) throw new Error("HTTP " + response.status);
            var data = await response.json();
            if (controller.signal.aborted) return;
            panel.content.classList.remove("hidden");
            panel.render(data);
            panel.status.classList.add("hidden");
        } catch (error) {
            if (controller.signal.aborted) return;
            panel.content.classList.add("hidden");
            panel.status.textContent = "Không tải được dữ liệu khu vực này.";
            panel.retry.classList.remove("hidden");
            console.error(error);
        } finally {
            if (panel.request === controller) {
                panel.section.removeAttribute("aria-busy");
                panel.request = null;
            }
        }
    }

    function refreshFilteredPanels() {
        updateResetVisibility();
        ["summary", "trend", "skills", "roles"].forEach(loadPanel);
    }

    function refreshAll() {
        refreshFilteredPanels();
        loadPanel("provinces");
    }

    function bindEvents() {
        els.sourceSelect.addEventListener("change", function () {
            state.sourceId = els.sourceSelect.value;
            refreshAll();
        });

        els.provinceSelect.addEventListener("change", function () {
            state.provinceId = els.provinceSelect.value;
            refreshFilteredPanels();
            if (latestProvinceRanking) renderProvinceChart(latestProvinceRanking);
        });

        els.skillsRoleFilter.addEventListener("change", function () {
            state.skillRoleCode = els.skillsRoleFilter.value;
            updateResetVisibility();
            loadPanel("skills");
        });

        els.provinceLimitBtns.forEach(function (btn) {
            btn.addEventListener("click", function () {
                var nextLimit = Number(btn.getAttribute("data-province-limit"));
                if (nextLimit === state.provinceLimit) return;
                state.provinceLimit = nextLimit;
                syncProvinceLimitButtons();
                loadPanel("provinces");
            });
        });

        els.resetBtn.addEventListener("click", resetAllFilters);
        els.emptyResetBtn.addEventListener("click", resetAllFilters);

        // Interactive pointer hover on trend canvas
        els.trendCanvas.addEventListener("mousemove", function (evt) {
            if (!latestCanvasGeometry.length) return;
            var rect = els.trendCanvas.getBoundingClientRect();
            var x = evt.clientX - rect.left;
            var closestIdx = -1;
            var minDist = Infinity;
            for (var i = 0; i < latestCanvasGeometry.length; i++) {
                var dist = Math.abs(latestCanvasGeometry[i].x - x);
                if (dist < minDist) {
                    minDist = dist;
                    closestIdx = i;
                }
            }
            if (closestIdx !== state.hoveredWeekIndex) {
                state.hoveredWeekIndex = closestIdx;
                drawTrendChart(latestWeeklyPoints);
            }
        });

        els.trendCanvas.addEventListener("mouseleave", function () {
            if (state.hoveredWeekIndex !== -1) {
                state.hoveredWeekIndex = -1;
                drawTrendChart(latestWeeklyPoints);
            }
        });

        // Redraw canvas cleanly on resize
        var resizeTimer = null;
        global.addEventListener("resize", function () {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(function () {
                if (latestWeeklyPoints.length && !panels.trend.content.classList.contains("hidden")) {
                    drawTrendChart(latestWeeklyPoints);
                }
            }, 120);
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        cacheElements();
        setupPanels();
        state.sourceId = els.sourceSelect.value;
        state.provinceId = els.provinceSelect.value;
        state.skillRoleCode = els.skillsRoleFilter.value;
        bindEvents();
        refreshAll();
    });
})(window);
