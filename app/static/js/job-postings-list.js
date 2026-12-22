(() => {
    const form = document.getElementById("jobs-filter-form");
    const mode = document.getElementById("jobs-exp-mode");
    const years = document.getElementById("jobs-exp-years");
    const yearsGroup = document.getElementById("jobs-exp-years-group");
    const eligible = document.getElementById("jobs-salary-eligible");
    const filterToggle = document.getElementById("jobs-mobile-filter-toggle");
    const sidebar = document.getElementById("jobs-sidebar-panel");
    const role = document.getElementById("jobs-role");
    const apply = form.querySelector('button[type="submit"]');
    const retrySkills = document.getElementById("jobs-skill-retry");
    const skillValues = document.getElementById("jobs-skill-values");
    const picker = document.getElementById("jobs-skill-picker");
    const search = document.getElementById("jobs-skill-search");
    const suggestions = document.getElementById("jobs-skill-options");
    const chips = document.getElementById("jobs-skill-chips");
    const skillStatus = document.getElementById("jobs-skill-status");

    function syncExperience() {
        const useYears = mode.value === "years";
        yearsGroup.classList.toggle("hidden", !useYears);
        years.disabled = !useYears;
        years.required = useYears;
    }

    function syncSalaryFilters() {
        eligible.disabled = form.elements.salary_band.value === "negotiable";
        if (eligible.disabled) eligible.checked = false;
    }

    function setSidebarOpen(open) {
        sidebar.classList.toggle("is-open", open);
        filterToggle.setAttribute("aria-expanded", String(open));
    }

    function searchText(text) {
        return text.toLocaleLowerCase("vi").normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d").trim();
    }

    function readSkills() {
        return [...skillValues.options].map((option) => ({
            option,
            name: option.textContent,
            searchName: searchText(option.textContent),
        }));
    }

    let skills = readSkills();
    let skillRequest;
    let matches = [];
    let activeIndex = -1;

    function closeSuggestions() {
        suggestions.classList.add("hidden");
        skillStatus.classList.add("hidden");
        search.setAttribute("aria-expanded", "false");
        search.removeAttribute("aria-activedescendant");
        activeIndex = -1;
    }

    function renderChips() {
        chips.replaceChildren();
        for (const skill of skills) {
            if (!skill.option.selected) continue;
            const chip = document.createElement("button");
            chip.type = "button";
            chip.className = "salary-skill-chip";
            chip.textContent = skill.name + " ×";
            chip.setAttribute("aria-label", "Bỏ kỹ năng " + skill.name);
            chip.addEventListener("click", () => {
                skill.option.selected = false;
                renderChips();
                search.focus();
                showSuggestions();
            });
            chips.append(chip);
        }
    }

    function chooseSkill(skill) {
        skill.option.selected = true;
        search.value = "";
        renderChips();
        search.focus();
        showSuggestions();
    }

    function showSuggestions() {
        const term = searchText(search.value);
        matches = skills.filter((skill) => !skill.option.selected && skill.searchName.includes(term)).slice(0, 10);
        closeSuggestions();
        suggestions.replaceChildren();

        if (!matches.length) {
            skillStatus.textContent = term ? "Không tìm thấy kỹ năng phù hợp." : "Không còn kỹ năng để chọn.";
            skillStatus.classList.remove("hidden");
            return;
        }

        matches.forEach((skill, index) => {
            const item = document.createElement("li");
            item.className = "salary-skill-option";
            item.id = "jobs-skill-option-" + index;
            item.textContent = skill.name;
            item.setAttribute("role", "option");
            item.setAttribute("aria-selected", "false");
            item.addEventListener("pointerdown", (event) => event.preventDefault());
            item.addEventListener("click", () => chooseSkill(skill));
            suggestions.append(item);
        });
        suggestions.classList.remove("hidden");
        search.setAttribute("aria-expanded", "true");
    }

    function refreshPicker() {
        skills = readSkills();
        search.disabled = skills.length === 0;
        search.placeholder = skills.length ? "Tìm và chọn kỹ năng" : "Chưa có kỹ năng cho vị trí này";
        renderChips();
    }

    async function loadSkills() {
        skillRequest?.abort();
        const controller = new AbortController();
        skillRequest = controller;
        const selected = new Set([...skillValues.selectedOptions].map((option) => option.value));
        const url = new URL(picker.dataset.skillsUrl, window.location.href);
        url.searchParams.set("role", role.value);

        closeSuggestions();
        search.value = "";
        search.disabled = true;
        search.placeholder = "Đang tải kỹ năng…";
        apply.disabled = true;
        skillValues.disabled = true;
        chips.classList.add("hidden");
        retrySkills.classList.add("hidden");
        skillStatus.textContent = "Đang tải kỹ năng…";
        skillStatus.classList.remove("hidden");
        try {
            const response = await fetch(url, { signal: controller.signal });
            if (!response.ok) throw new Error("Cannot load skills");
            const { items } = await response.json();
            if (controller.signal.aborted) return;
            skillValues.replaceChildren(...items.map(({ id, name }) => new Option(name, id, false, selected.has(id))));
            skillValues.disabled = false;
            skillStatus.classList.add("hidden");
            refreshPicker();
            chips.classList.remove("hidden");
        } catch {
            if (controller.signal.aborted) return;
            search.placeholder = "Chưa tải được kỹ năng";
            skillStatus.textContent = "Không tải được kỹ năng cho vị trí này.";
            retrySkills.classList.remove("hidden");
        } finally {
            if (!controller.signal.aborted) apply.disabled = false;
        }
    }

    role.addEventListener("change", loadSkills);
    retrySkills.addEventListener("click", loadSkills);

    search.addEventListener("focus", showSuggestions);
    search.addEventListener("click", showSuggestions);
    search.addEventListener("input", showSuggestions);
    search.addEventListener("blur", closeSuggestions);
    search.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            event.preventDefault();
            closeSuggestions();
        } else if (event.key === "Enter") {
            event.preventDefault();
            if (activeIndex >= 0) chooseSkill(matches[activeIndex]);
        } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            if (suggestions.classList.contains("hidden")) showSuggestions();
            if (!matches.length) return;

            const step = event.key === "ArrowDown" ? 1 : -1;
            const last = matches.length - 1;
            activeIndex = activeIndex === -1 && step === -1
                ? last
                : (activeIndex + step + matches.length) % matches.length;
            [...suggestions.children].forEach((item, index) => {
                item.setAttribute("aria-selected", String(index === activeIndex));
            });
            const active = suggestions.children[activeIndex];
            search.setAttribute("aria-activedescendant", active.id);
            active.scrollIntoView({ block: "nearest" });
        }
    });

    mode.addEventListener("change", syncExperience);
    form.querySelectorAll('[name="salary_band"]').forEach((radio) => {
        radio.addEventListener("change", syncSalaryFilters);
    });

    filterToggle.classList.remove("hidden");
    setSidebarOpen(false);
    filterToggle.addEventListener("click", () => setSidebarOpen(!sidebar.classList.contains("is-open")));
    syncExperience();
    syncSalaryFilters();

    skillValues.classList.add("hidden");
    picker.classList.remove("hidden");
    document.getElementById("job-skills-label").htmlFor = search.id;
    refreshPicker();
})();
