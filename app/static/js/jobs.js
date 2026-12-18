/**
 * IT Career Lens — Page 4: Job Listing Controller (/jobs)
 *
 * Future Flask / SQLite Integration Points:
 *   - Route: GET /jobs?period=...&source=...&province=...&role=...&skill=...&exp_mode=...&exp_years=...&education=...&salary_band=...&salary_eligible=1&sort=salary_desc&page=1
 *   - Every filter change performs a full GET navigation (window.location.assign)
 *     so the static prototype mirrors Flask SSR reloads and preserves native
 *     browser Back/Forward history.
 *   - Replace Data.getJobsList(state) with Flask server-rendered rows when integrating.
 *   - A direct visit to /jobs applies no date filter by default; if `period` (e.g. 30 or 90)
 *     is carried over from a Home chart link, preserve it until explicitly dismissed or cleared.
 *   - Flask MUST validate numeric experience years in the 0..40 range when exp_mode=years
 *     and exp_years is provided, preserving 0 as a valid value.
 *   - Salary band filtering & salary sorting use the monthly VND midpoint (or exact fixed monthly VND);
 *     postings without comparable numeric monthly VND salary always sort after numeric postings,
 *     with ties broken by newest posted_date then posting ID.
 */
(function (global) {
    "use strict";

    var Data = global.ITCareerLensData;
    var PAGE_SIZE = 15;
    var els = {};
    var isNavigating = false;
    var optionLookups = {
        sources: {},
        provinces: {},
        roles: {},
        skills: {},
        education: {},
        salaryBands: {}
    };

    var state = {
        periodDays: "all", // Preserved when carried over in URL from Home; no date filter on direct /jobs visit
        sourceId: "all",
        provinceId: "all",
        roleCode: "all",
        skillId: "all",
        expMode: "all",
        expYears: null,
        educationCode: "all",
        salaryBand: "all",
        salaryEligibleOnly: false,
        sortBy: "salary_desc",
        page: 1
    };

    function cacheElements() {
        els.dateMeta = document.getElementById("jobs-date-meta");
        els.mobileFilterToggle = document.getElementById("jobs-mobile-filter-toggle");
        els.mobileFilterLabel = document.getElementById("jobs-mobile-filter-label");
        els.sidebarPanel = document.getElementById("jobs-sidebar-panel");

        els.form = document.getElementById("jobs-filter-form");
        els.sourceSelect = document.getElementById("jobs-source");
        els.provinceSelect = document.getElementById("jobs-province");
        els.roleSelect = document.getElementById("jobs-role");
        els.skillSelect = document.getElementById("jobs-skill");
        els.educationSelect = document.getElementById("jobs-education");
        els.expModeSelect = document.getElementById("jobs-exp-mode");
        els.expYearsGroup = document.getElementById("jobs-exp-years-group");
        els.expYearsInput = document.getElementById("jobs-exp-years");
        els.expYearsError = document.getElementById("error-jobs-experience");
        els.salaryBandGroup = document.getElementById("jobs-salary-band-group");
        els.salaryEligibleCheckbox = document.getElementById("jobs-salary-eligible");
        els.clearFiltersBtn = document.getElementById("jobs-clear-filters-btn");
        els.emptyResetBtn = document.getElementById("jobs-empty-reset-btn");

        els.sortSelect = document.getElementById("jobs-sort");
        els.totalCount = document.getElementById("jobs-total-count");
        els.rangeMeta = document.getElementById("jobs-range-meta");
        els.activeFilters = document.getElementById("jobs-active-filters");
        els.emptyState = document.getElementById("jobs-empty-state");
        els.resultsBand = document.getElementById("jobs-results-band");
        els.cardList = document.getElementById("jobs-card-list");
        els.pagination = document.getElementById("jobs-pagination");
    }

    function getSafeExternalUrl(rawUrl) {
        if (!rawUrl) return null;
        try {
            var parsed = new URL(String(rawUrl).trim());
            if (parsed.protocol === "https:" || parsed.protocol === "http:") {
                return parsed.href;
            }
        } catch (_err) {
            return null;
        }
        return null;
    }

    function escapeHtml(text) {
        return String(text)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function formatYearsNumber(years) {
        return Number.isInteger(years) ? String(years) : Data.formatDecimal(years, 1);
    }

    function cloneState(source) {
        return {
            periodDays: source.periodDays,
            sourceId: source.sourceId,
            provinceId: source.provinceId,
            roleCode: source.roleCode,
            skillId: source.skillId,
            expMode: source.expMode,
            expYears: source.expYears,
            educationCode: source.educationCode,
            salaryBand: source.salaryBand,
            salaryEligibleOnly: source.salaryEligibleOnly,
            sortBy: source.sortBy,
            page: source.page
        };
    }

    function populateControls() {
        var options = Data.getFilterOptions();

        options.sources.forEach(function (src) {
            optionLookups.sources[src.id] = src.name;
            var opt = document.createElement("option");
            opt.value = src.id;
            opt.textContent = src.name;
            els.sourceSelect.appendChild(opt);
        });

        options.provinces.forEach(function (prov) {
            optionLookups.provinces[prov.id] = prov.name;
            var opt = document.createElement("option");
            opt.value = prov.id;
            opt.textContent = prov.name;
            els.provinceSelect.appendChild(opt);
        });

        options.jobRoles.forEach(function (role) {
            optionLookups.roles[role.code] = role.name;
            var opt = document.createElement("option");
            opt.value = role.code;
            opt.textContent = role.name;
            els.roleSelect.appendChild(opt);
        });

        options.skills.forEach(function (sk) {
            optionLookups.skills[sk.id] = sk.name;
            var opt = document.createElement("option");
            opt.value = sk.id;
            opt.textContent = sk.name;
            els.skillSelect.appendChild(opt);
        });

        options.educationLevels.forEach(function (edu) {
            optionLookups.education[edu.code] = edu.name;
            var opt = document.createElement("option");
            opt.value = edu.code;
            opt.textContent = edu.name;
            els.educationSelect.appendChild(opt);
        });

        // Populate "Mức lương công bố" radio options in exact required order
        var radiosHtml = "";
        options.salaryBands.forEach(function (band) {
            optionLookups.salaryBands[band.id] = band.label;
            var inputId = "jobs-salary-band-" + band.id;
            radiosHtml +=
                '<label class="radio-option" for="' +
                escapeHtml(inputId) +
                '">' +
                '<input type="radio" id="' +
                escapeHtml(inputId) +
                '" name="salary_band" value="' +
                escapeHtml(band.id) +
                '" class="radio-control"' +
                (band.id === "all" ? " checked" : "") +
                " />" +
                "<span>" +
                escapeHtml(band.label) +
                "</span>" +
                "</label>";
        });
        els.salaryBandGroup.innerHTML = radiosHtml;
    }

    function getSelectedSalaryBandFromDom() {
        var checked = els.salaryBandGroup.querySelector('input[name="salary_band"]:checked');
        return checked ? checked.value : "all";
    }

    function setSelectedSalaryBandInDom(bandId) {
        var target = els.salaryBandGroup.querySelector(
            'input[name="salary_band"][value="' + bandId + '"]'
        );
        if (target) {
            target.checked = true;
        } else {
            var fallback = els.salaryBandGroup.querySelector('input[name="salary_band"][value="all"]');
            if (fallback) fallback.checked = true;
        }
    }

    function setExpYearsError(message) {
        if (message) {
            els.expYearsInput.classList.add("is-invalid");
            els.expYearsInput.setAttribute("aria-invalid", "true");
            els.expYearsError.textContent = message;
            els.expYearsError.classList.remove("hidden");
        } else {
            els.expYearsInput.classList.remove("is-invalid");
            els.expYearsInput.removeAttribute("aria-invalid");
            els.expYearsError.textContent = "";
            els.expYearsError.classList.add("hidden");
        }
    }

    function toggleExpYearsField(mode) {
        var isYearsMode = mode === "years";
        els.expYearsGroup.classList.toggle("hidden", !isYearsMode);
        if (!isYearsMode) {
            setExpYearsError("");
        }
    }

    function setMobileFiltersOpen(isOpen) {
        els.sidebarPanel.classList.toggle("is-open", isOpen);
        els.mobileFilterToggle.setAttribute("aria-expanded", String(isOpen));
    }

    /* --------------------------------------------------------------------------
       URL Query Parameters Parsing, Building & Full-Page GET Navigation
       -------------------------------------------------------------------------- */
    function readStateFromUrl() {
        var params = new URLSearchParams(global.location.search);

        // Date range carried over from Home charts (direct /jobs visit defaults to "all")
        var periodParam = params.get("period");
        state.periodDays = periodParam === "30" ? 30 : periodParam === "90" ? 90 : "all";

        var sourceParam = params.get("source");
        state.sourceId = sourceParam && optionLookups.sources[sourceParam] ? sourceParam : "all";

        var provParam = params.get("province");
        state.provinceId = provParam && optionLookups.provinces[provParam] ? provParam : "all";

        var roleParam = params.get("role");
        state.roleCode = roleParam && optionLookups.roles[roleParam] ? roleParam : "all";

        var skillParam = params.get("skill");
        state.skillId = skillParam && optionLookups.skills[skillParam] ? skillParam : "all";

        var eduParam = params.get("education");
        state.educationCode = eduParam && optionLookups.education[eduParam] ? eduParam : "all";

        var expModeParam = params.get("exp_mode");
        var expYearsParam = params.get("exp_years");
        if (expModeParam === "no_experience") {
            state.expMode = "no_experience";
            state.expYears = null;
        } else if (expModeParam === "years") {
            // Keep exp_mode=years active even when exp_years is blank so the number field is shown & focused
            state.expMode = "years";
            if (expYearsParam !== null && expYearsParam.trim() !== "") {
                var parsed = Number(expYearsParam);
                if (!isNaN(parsed) && isFinite(parsed) && parsed >= 0 && parsed <= 40) {
                    state.expYears = parsed;
                } else {
                    state.expYears = null;
                }
            } else {
                state.expYears = null;
            }
        } else {
            state.expMode = "all";
            state.expYears = null;
        }

        var bandParam = params.get("salary_band");
        state.salaryBand = bandParam && optionLookups.salaryBands[bandParam] ? bandParam : "all";

        var salParam = params.get("salary_eligible");
        state.salaryEligibleOnly = salParam === "1" || salParam === "true";

        // Prevent conflicting initial URL state between "Thỏa thuận" and "Chỉ tin được dùng để tính lương"
        if (state.salaryBand === "negotiable" && state.salaryEligibleOnly) {
            state.salaryEligibleOnly = false;
        }

        var sortParam = params.get("sort");
        state.sortBy = sortParam === "salary_asc" ? "salary_asc" : "salary_desc";

        var pageParam = parseInt(params.get("page") || "1", 10);
        state.page = !isNaN(pageParam) && pageParam >= 1 ? pageParam : 1;
    }

    function syncControlsFromState() {
        els.sourceSelect.value = state.sourceId;
        els.provinceSelect.value = state.provinceId;
        els.roleSelect.value = state.roleCode;
        els.skillSelect.value = state.skillId;
        els.educationSelect.value = state.educationCode;
        els.expModeSelect.value = state.expMode;
        toggleExpYearsField(state.expMode);
        els.expYearsInput.value =
            state.expMode === "years" && state.expYears !== null ? String(state.expYears) : "";
        setSelectedSalaryBandInDom(state.salaryBand);
        els.salaryEligibleCheckbox.checked = state.salaryEligibleOnly;
        els.sortSelect.value = state.sortBy;
        setExpYearsError("");
    }

    function buildSearchStringFromState(targetState) {
        var st = targetState || state;
        var params = new URLSearchParams();

        // Preserve carried-over date range from Home across filter/sort/page changes
        if (st.periodDays === 30 || st.periodDays === 90) {
            params.set("period", String(st.periodDays));
        }
        if (st.sourceId !== "all") params.set("source", st.sourceId);
        if (st.provinceId !== "all") params.set("province", st.provinceId);
        if (st.roleCode !== "all") params.set("role", st.roleCode);
        if (st.skillId !== "all") params.set("skill", st.skillId);

        if (st.expMode === "no_experience") {
            params.set("exp_mode", "no_experience");
        } else if (st.expMode === "years") {
            params.set("exp_mode", "years");
            if (st.expYears !== null && st.expYears !== undefined && !isNaN(st.expYears)) {
                params.set("exp_years", String(st.expYears));
            }
        }

        if (st.educationCode !== "all") params.set("education", st.educationCode);
        if (st.salaryBand !== "all") params.set("salary_band", st.salaryBand);
        if (st.salaryEligibleOnly) params.set("salary_eligible", "1");
        if (st.sortBy !== "salary_desc") params.set("sort", st.sortBy);
        if (st.page > 1) params.set("page", String(st.page));

        var str = params.toString();
        return str ? "?" + str : "";
    }

    function buildTargetUrl(targetState) {
        return global.location.pathname + buildSearchStringFromState(targetState);
    }

    /**
     * Perform genuine browser navigation (full page reload with GET query parameters).
     * Future Flask SSR: hits GET /jobs?<query> directly.
     */
    function navigateToState(nextState, forceReload) {
        if (isNavigating) return;

        var targetUrl = buildTargetUrl(nextState);
        var currentUrl = global.location.pathname + global.location.search;

        if (targetUrl === currentUrl) {
            if (forceReload) {
                isNavigating = true;
                global.location.reload();
            }
            return;
        }

        isNavigating = true;
        global.location.assign(targetUrl);
    }

    /* --------------------------------------------------------------------------
       Active Filters Chips & Reset Controls
       -------------------------------------------------------------------------- */
    function getActiveFilterTags(dateRangeLabel) {
        var tags = [];
        if (state.periodDays === 30 || state.periodDays === 90) {
            tags.push({
                key: "period",
                label:
                    "Khoảng thời gian: " +
                    state.periodDays +
                    " ngày gần nhất" +
                    (dateRangeLabel ? " (" + dateRangeLabel + ")" : "")
            });
        }
        if (state.sourceId !== "all") {
            tags.push({
                key: "source",
                label: "Nguồn: " + (optionLookups.sources[state.sourceId] || state.sourceId)
            });
        }
        if (state.provinceId !== "all") {
            tags.push({
                key: "province",
                label: "Tỉnh/thành: " + (optionLookups.provinces[state.provinceId] || state.provinceId)
            });
        }
        if (state.roleCode !== "all") {
            tags.push({
                key: "role",
                label: "Vị trí: " + (optionLookups.roles[state.roleCode] || state.roleCode)
            });
        }
        if (state.skillId !== "all") {
            tags.push({
                key: "skill",
                label: "Kỹ năng: " + (optionLookups.skills[state.skillId] || state.skillId)
            });
        }
        if (state.expMode === "no_experience") {
            tags.push({
                key: "experience",
                label: "Kinh nghiệm: Không yêu cầu kinh nghiệm"
            });
        } else if (state.expMode === "years" && state.expYears !== null) {
            tags.push({
                key: "experience",
                label: "Kinh nghiệm: Phù hợp với " + formatYearsNumber(state.expYears) + " năm"
            });
        }
        if (state.educationCode !== "all") {
            tags.push({
                key: "education",
                label: "Học vấn: " + (optionLookups.education[state.educationCode] || state.educationCode)
            });
        }
        if (state.salaryBand !== "all") {
            tags.push({
                key: "salary_band",
                label: "Mức lương: " + (optionLookups.salaryBands[state.salaryBand] || state.salaryBand)
            });
        }
        if (state.salaryEligibleOnly) {
            tags.push({
                key: "salary_eligible",
                label: "Chỉ tin được dùng để tính lương"
            });
        }
        return tags;
    }

    function clearSingleFilter(key) {
        var next = cloneState(state);
        if (key === "period") next.periodDays = "all";
        else if (key === "source") next.sourceId = "all";
        else if (key === "province") next.provinceId = "all";
        else if (key === "role") next.roleCode = "all";
        else if (key === "skill") next.skillId = "all";
        else if (key === "experience") {
            next.expMode = "all";
            next.expYears = null;
        } else if (key === "education") next.educationCode = "all";
        else if (key === "salary_band") next.salaryBand = "all";
        else if (key === "salary_eligible") next.salaryEligibleOnly = false;

        next.page = 1;
        navigateToState(next, false);
    }

    /**
     * "Xóa bộ lọc": removes all filter parameters (including any Home date range),
     * resets pagination to page 1, keeps the current sort order, and reloads.
     */
    function resetAllFilters() {
        var cleared = {
            periodDays: "all",
            sourceId: "all",
            provinceId: "all",
            roleCode: "all",
            skillId: "all",
            expMode: "all",
            expYears: null,
            educationCode: "all",
            salaryBand: "all",
            salaryEligibleOnly: false,
            sortBy: state.sortBy,
            page: 1
        };
        navigateToState(cleared, true);
    }

    function renderActiveFilters(dateRangeLabel) {
        var tags = getActiveFilterTags(dateRangeLabel);

        els.mobileFilterLabel.textContent =
            tags.length > 0 ? "Bộ lọc (" + tags.length + ")" : "Bộ lọc";

        if (tags.length === 0) {
            els.activeFilters.innerHTML = "";
            els.activeFilters.classList.add("hidden");
            return;
        }

        var html = '<span class="active-filters-label">Đang lọc:</span>';
        for (var i = 0; i < tags.length; i++) {
            var t = tags[i];
            html +=
                '<span class="filter-tag">' +
                "<span>" +
                escapeHtml(t.label) +
                "</span>" +
                '<button type="button" class="filter-tag-remove" data-remove-filter="' +
                escapeHtml(t.key) +
                '" aria-label="Bỏ bộ lọc ' +
                escapeHtml(t.label) +
                '">&times;</button>' +
                "</span>";
        }
        els.activeFilters.innerHTML = html;
        els.activeFilters.classList.remove("hidden");
    }

    /* --------------------------------------------------------------------------
       Render Results Table & Pagination
       -------------------------------------------------------------------------- */
    function buildPageHref(pageNumber) {
        var next = cloneState(state);
        next.page = pageNumber;
        return buildTargetUrl(next);
    }

    function renderPagination(result) {
        if (result.totalCount === 0 || result.totalPages <= 1) {
            els.pagination.innerHTML = "";
            els.pagination.classList.add("hidden");
            return;
        }

        var cur = result.page;
        var total = result.totalPages;
        var html = '<div class="pagination-info">Trang ' + cur + " / " + total + "</div>";
        html += '<div class="pagination-controls">';

        if (cur <= 1) {
            html += '<span class="page-btn is-disabled" aria-disabled="true">Trước</span>';
        } else {
            html +=
                '<a class="page-btn" href="' +
                escapeHtml(buildPageHref(cur - 1)) +
                '">Trước</a>';
        }

        var pagesToShow = [];
        for (var p = 1; p <= total; p++) {
            if (p === 1 || p === total || (p >= cur - 2 && p <= cur + 2)) {
                pagesToShow.push(p);
            }
        }

        var prevShown = 0;
        for (var i = 0; i < pagesToShow.length; i++) {
            var pg = pagesToShow[i];
            if (prevShown && pg - prevShown > 1) {
                html += '<span class="page-ellipsis" aria-hidden="true">…</span>';
            }
            if (pg === cur) {
                html +=
                    '<span class="page-btn is-active" aria-current="page">' +
                    pg +
                    "</span>";
            } else {
                html +=
                    '<a class="page-btn" href="' +
                    escapeHtml(buildPageHref(pg)) +
                    '">' +
                    pg +
                    "</a>";
            }
            prevShown = pg;
        }

        if (cur >= total) {
            html += '<span class="page-btn is-disabled" aria-disabled="true">Sau</span>';
        } else {
            html +=
                '<a class="page-btn" href="' +
                escapeHtml(buildPageHref(cur + 1)) +
                '">Sau</a>';
        }

        html += "</div>";
        els.pagination.innerHTML = html;
        els.pagination.classList.remove("hidden");
    }

    function getCardExperienceText(job) {
        if (job.no_experience_required === true) {
            return "Không yêu cầu kinh nghiệm";
        }
        if (job.exp_min_years === null && job.exp_max_years === null) {
            return null;
        }
        return job.experience_display || null;
    }

    function getCardSalaryDisplay(job) {
        if (job.salary_status === "missing" || !job.salary_display) {
            return "Chưa công bố";
        }
        return job.salary_display;
    }

    function getOrderedCardSkills(skills, activeSkillId) {
        if (!skills || skills.length === 0) {
            return { visible: [], overflowCount: 0 };
        }
        var ordered = skills.slice();
        if (activeSkillId && activeSkillId !== "all") {
            ordered.sort(function (a, b) {
                var aMatch = a.id === activeSkillId ? 0 : 1;
                var bMatch = b.id === activeSkillId ? 0 : 1;
                return aMatch - bMatch;
            });
        }
        var visible = ordered.slice(0, 3);
        var overflowCount = Math.max(0, ordered.length - visible.length);
        return {
            visible: visible,
            overflowCount: overflowCount
        };
    }

    function buildJobCardElement(job) {
        var listItem = document.createElement("li");
        listItem.className = "job-card-item";

        var card = document.createElement("article");
        card.className = "job-card";

        // Top section: Title, company & compact metadata on left; emphasized salary at upper right on desktop
        var topRow = document.createElement("div");
        topRow.className = "job-card-top";

        var primaryCol = document.createElement("div");
        primaryCol.className = "job-card-primary";

        var titleHeading = document.createElement("h2");
        titleHeading.className = "job-card-title";

        var titleLink = document.createElement("a");
        titleLink.className = "job-card-title-link";
        // Future Flask route: /jobs/<id>
        titleLink.setAttribute("href", "job-detail.html?id=" + encodeURIComponent(job.id));
        titleLink.textContent = job.title;
        titleHeading.appendChild(titleLink);
        primaryCol.appendChild(titleHeading);

        var companyEl = document.createElement("p");
        companyEl.className = "job-card-company";
        companyEl.textContent = job.company;
        primaryCol.appendChild(companyEl);

        var metaRow = document.createElement("div");
        metaRow.className = "job-card-meta";

        if (job.location_text) {
            var locationSpan = document.createElement("span");
            locationSpan.className = "job-card-meta-item";
            locationSpan.textContent = job.location_text;
            metaRow.appendChild(locationSpan);
        }

        var expText = getCardExperienceText(job);
        if (expText) {
            var expSpan = document.createElement("span");
            expSpan.className = "job-card-meta-item";
            expSpan.textContent = expText;
            metaRow.appendChild(expSpan);
        }

        if (metaRow.childNodes.length > 0) {
            primaryCol.appendChild(metaRow);
        }

        var salaryCol = document.createElement("div");
        salaryCol.className = "job-card-salary-col";

        var salaryEl = document.createElement("p");
        salaryEl.className =
            "job-card-salary " +
            (job.salary_eligible ? "job-card-salary--eligible" : "job-card-salary--muted");
        salaryEl.textContent = getCardSalaryDisplay(job);
        salaryCol.appendChild(salaryEl);

        topRow.appendChild(primaryCol);
        topRow.appendChild(salaryCol);
        card.appendChild(topRow);

        // Skills row: up to 3 labels (matching filter skill prioritized) + "+N kỹ năng" if more
        var skillInfo = getOrderedCardSkills(job.skills, state.skillId);
        if (skillInfo.visible.length > 0) {
            var skillsList = document.createElement("ul");
            skillsList.className = "job-card-skills";
            skillsList.setAttribute("aria-label", "Kỹ năng yêu cầu");

            for (var s = 0; s < skillInfo.visible.length; s++) {
                var sk = skillInfo.visible[s];
                var skLi = document.createElement("li");
                var isMatched = state.skillId !== "all" && sk.id === state.skillId;
                skLi.className = "job-card-skill" + (isMatched ? " job-card-skill--matched" : "");
                skLi.textContent = sk.name;
                skillsList.appendChild(skLi);
            }

            if (skillInfo.overflowCount > 0) {
                var moreLi = document.createElement("li");
                moreLi.className = "job-card-skill job-card-skill--more";
                moreLi.textContent = "+" + skillInfo.overflowCount + " kỹ năng";
                skillsList.appendChild(moreLi);
            }

            card.appendChild(skillsList);
        }

        // Footer row: source name + posting date on left; validated external source link on right
        var safeExternalUrl = getSafeExternalUrl(job.url);
        var sourceParts = [];
        if (job.source_name) sourceParts.push(job.source_name);
        if (job.posted_date_vn) sourceParts.push("Đăng ngày " + job.posted_date_vn);

        if (sourceParts.length > 0 || safeExternalUrl) {
            var footer = document.createElement("footer");
            footer.className = "job-card-footer";

            if (sourceParts.length > 0) {
                var sourceMeta = document.createElement("p");
                sourceMeta.className = "job-card-source-meta tabular";
                sourceMeta.textContent = sourceParts.join(" · ");
                footer.appendChild(sourceMeta);
            }

            if (safeExternalUrl) {
                var externalLink = document.createElement("a");
                externalLink.className = "job-card-external-link";
                externalLink.setAttribute("href", safeExternalUrl);
                externalLink.setAttribute("target", "_blank");
                externalLink.setAttribute("rel", "noopener noreferrer");
                externalLink.textContent =
                    job.source_name ? "Xem tin gốc trên " + job.source_name : "Xem tin gốc";
                footer.appendChild(externalLink);
            }

            card.appendChild(footer);
        }

        listItem.appendChild(card);
        return listItem;
    }

    function renderJobs() {
        // Future Flask integration: replace with SSR template cards from GET /jobs
        // Order guaranteed by adapter: filter first -> sort second -> paginate last.
        var result = Data.getJobsList({
            periodDays: state.periodDays,
            sourceId: state.sourceId,
            provinceId: state.provinceId,
            roleCode: state.roleCode,
            skillId: state.skillId,
            expMode: state.expMode,
            expYears: state.expYears,
            educationCode: state.educationCode,
            salaryBand: state.salaryBand,
            salaryEligibleOnly: state.salaryEligibleOnly,
            sortBy: state.sortBy,
            page: state.page,
            pageSize: PAGE_SIZE
        });

        if (state.periodDays === 30 || state.periodDays === 90) {
            els.dateMeta.textContent =
                "Khoảng dữ liệu: " +
                result.dateRange.label +
                " (" +
                state.periodDays +
                " ngày gần nhất từ Tổng quan)";
        } else {
            els.dateMeta.textContent = "Dữ liệu minh họa · Tất cả tin tuyển dụng IT Việt Nam";
        }

        els.totalCount.textContent = Data.formatInt(result.totalCount) + " tin tuyển dụng phù hợp";
        if (result.totalCount > 0) {
            els.rangeMeta.textContent =
                "Hiển thị " +
                Data.formatInt(result.startIndex) +
                "–" +
                Data.formatInt(result.endIndex) +
                " / " +
                Data.formatInt(result.totalCount) +
                " tin";
        } else {
            els.rangeMeta.textContent = "";
        }

        renderActiveFilters(
            state.periodDays === 30 || state.periodDays === 90 ? result.dateRange.label : null
        );

        while (els.cardList.firstChild) {
            els.cardList.removeChild(els.cardList.firstChild);
        }

        if (result.totalCount === 0) {
            els.emptyState.classList.remove("hidden");
            els.resultsBand.classList.add("hidden");
            els.pagination.classList.add("hidden");
            return;
        }

        els.emptyState.classList.add("hidden");
        els.resultsBand.classList.remove("hidden");

        var fragment = document.createDocumentFragment();
        for (var i = 0; i < result.items.length; i++) {
            fragment.appendChild(buildJobCardElement(result.items[i]));
        }

        els.cardList.appendChild(fragment);
        renderPagination(result);
    }

    /* --------------------------------------------------------------------------
       Collect Controls & Trigger Full-Page Reload on Filter / Sort Changes
       -------------------------------------------------------------------------- */
    function parseValidExperienceInput() {
        if (els.expYearsInput.validity && els.expYearsInput.validity.badInput) {
            return { valid: false, value: null };
        }
        var raw = els.expYearsInput.value.trim();
        if (raw === "") {
            return { valid: true, value: null };
        }
        var parsed = Number(raw);
        if (isNaN(parsed) || !isFinite(parsed) || parsed < 0 || parsed > 40) {
            return { valid: false, value: null };
        }
        return { valid: true, value: parsed };
    }

    function buildStateFromControls(triggerSource) {
        var nextSalaryBand = getSelectedSalaryBandFromDom();
        var nextSalaryEligible = els.salaryEligibleCheckbox.checked;

        // Resolve mutual exclusion cleanly between "Thỏa thuận" and "Chỉ tin được dùng để tính lương"
        if (triggerSource === "salary_band" && nextSalaryBand === "negotiable" && nextSalaryEligible) {
            nextSalaryEligible = false;
        } else if (
            triggerSource === "salary_eligible" &&
            nextSalaryEligible &&
            nextSalaryBand === "negotiable"
        ) {
            nextSalaryBand = "all";
        } else if (nextSalaryBand === "negotiable" && nextSalaryEligible) {
            nextSalaryEligible = false;
        }

        var nextExpMode = els.expModeSelect.value;
        var nextExpYears = null;

        if (nextExpMode === "years") {
            if (triggerSource === "exp_mode") {
                // Switching to "Phù hợp với số năm kinh nghiệm" includes exp_mode=years and keeps blank if empty
                var parsedOnMode = parseValidExperienceInput();
                nextExpYears = parsedOnMode.valid ? parsedOnMode.value : null;
            } else {
                var parsedExisting = parseValidExperienceInput();
                nextExpYears = parsedExisting.valid ? parsedExisting.value : state.expYears;
            }
        }

        return {
            periodDays: state.periodDays,
            sourceId: els.sourceSelect.value,
            provinceId: els.provinceSelect.value,
            roleCode: els.roleSelect.value,
            skillId: els.skillSelect.value,
            expMode: nextExpMode,
            expYears: nextExpYears,
            educationCode: els.educationSelect.value,
            salaryBand: nextSalaryBand,
            salaryEligibleOnly: nextSalaryEligible,
            sortBy: els.sortSelect.value === "salary_asc" ? "salary_asc" : "salary_desc",
            page: 1 // Always reset pagination to page 1 when filters or sort change
        };
    }

    function handleImmediateFilterChange(triggerSource) {
        var next = buildStateFromControls(triggerSource);
        navigateToState(next, false);
    }

    /**
     * Commit "Số năm kinh nghiệm" on Enter or blur (never on keystroke).
     * Rejects invalid values inline and preserves 0 as a valid value.
     */
    function commitExperienceYears() {
        if (isNavigating) return;
        if (els.expModeSelect.value !== "years") return;

        var parsedResult = parseValidExperienceInput();
        if (!parsedResult.valid) {
            // Future Flask integration: server must validate the same 0..40 range.
            setExpYearsError("Vui lòng nhập số năm kinh nghiệm từ 0 đến 40");
            return;
        }

        setExpYearsError("");
        var next = buildStateFromControls("exp_years");
        next.expMode = "years";
        next.expYears = parsedResult.value;
        navigateToState(next, false);
    }

    function focusBlankExperienceInputIfNeeded() {
        if (state.expMode === "years" && state.expYears === null) {
            // Ensure sidebar is visible on mobile so the experience input can be seen and focused
            if (global.innerWidth <= 960) {
                setMobileFiltersOpen(true);
            }
            els.expYearsInput.focus();
        }
    }

    function bindEvents() {
        els.mobileFilterToggle.addEventListener("click", function () {
            var currentlyOpen = els.sidebarPanel.classList.contains("is-open");
            setMobileFiltersOpen(!currentlyOpen);
        });

        // Submitting form via Enter inside the experience number field commits and reloads cleanly
        els.form.addEventListener("submit", function (evt) {
            evt.preventDefault();
            commitExperienceYears();
        });

        // Selects navigate immediately on change (full page reload via GET query parameters)
        [
            els.sourceSelect,
            els.provinceSelect,
            els.roleSelect,
            els.skillSelect,
            els.educationSelect
        ].forEach(function (ctrl) {
            ctrl.addEventListener("change", function () {
                handleImmediateFilterChange("select");
            });
        });

        // Experience mode navigates immediately on change (including exp_mode=years)
        els.expModeSelect.addEventListener("change", function () {
            handleImmediateFilterChange("exp_mode");
        });

        // Experience years: do NOT reload on keystroke; commit on Enter or blur
        els.expYearsInput.addEventListener("input", function () {
            setExpYearsError("");
        });

        els.expYearsInput.addEventListener("keydown", function (evt) {
            if (evt.key === "Enter") {
                evt.preventDefault();
                commitExperienceYears();
            }
        });

        els.expYearsInput.addEventListener("blur", function () {
            commitExperienceYears();
        });

        // Salary band radio buttons navigate immediately on change
        els.salaryBandGroup.addEventListener("change", function (evt) {
            if (evt.target && evt.target.name === "salary_band") {
                handleImmediateFilterChange("salary_band");
            }
        });

        // Salary-eligible checkbox navigates immediately on change
        els.salaryEligibleCheckbox.addEventListener("change", function () {
            handleImmediateFilterChange("salary_eligible");
        });

        // Sort control above listing navigates on change while preserving active filters and resetting page to 1
        els.sortSelect.addEventListener("change", function () {
            var next = cloneState(state);
            next.sortBy = els.sortSelect.value === "salary_asc" ? "salary_asc" : "salary_desc";
            next.page = 1;
            navigateToState(next, false);
        });

        // "Xóa bộ lọc" clears all filter params (including Home date range), keeps sort order, resets page to 1, and reloads
        els.clearFiltersBtn.addEventListener("click", resetAllFilters);
        els.emptyResetBtn.addEventListener("click", resetAllFilters);

        // Active filter chip removal navigates to new URL with that filter removed
        els.activeFilters.addEventListener("click", function (evt) {
            var btn = evt.target.closest("[data-remove-filter]");
            if (!btn) return;
            clearSingleFilter(btn.getAttribute("data-remove-filter"));
        });

        // Restore cleanly if browser serves page from bfcache during Back/Forward navigation
        global.addEventListener("pageshow", function (evt) {
            isNavigating = false;
            if (evt.persisted) {
                readStateFromUrl();
                syncControlsFromState();
                renderJobs();
                focusBlankExperienceInputIfNeeded();
            }
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        cacheElements();
        populateControls();
        readStateFromUrl();
        syncControlsFromState();
        bindEvents();
        renderJobs();
        focusBlankExperienceInputIfNeeded();
    });
})(window);
