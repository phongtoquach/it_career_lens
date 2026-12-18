/**
 * IT Career Lens — Page 5: Job Detail Controller (/jobs/<id>)
 *
 * Static prototype URL: job-detail.html?id=<id>
 * Future Flask / SQLite Integration Point:
 *   Replace Data.getJobById(id) with server-rendered context in route /jobs/<id>
 *   querying `job_postings` (including `url`, `work_schedule`, `description`,
 *   and `requirements`), joined with `job_posting_provinces`,
 *   `job_posting_skills`, `skills`, `sources`, and `education_levels`.
 *
 * Security Note:
 *   Crawler-provided fields (`work_schedule`, `description`, `requirements`, `url`)
 *   are treated as untrusted input. Plain text is rendered exclusively via DOM
 *   text nodes, and HTML snippets are sanitized through an allowlist DOM builder
 *   before insertion. External URLs are restricted to http: / https: schemes.
 */
(function (global) {
    "use strict";

    var Data = global.ITCareerLensData;
    var EMPTY_FIELD_TEXT = "Chưa có thông tin";

    // Elements whose entire subtree must be dropped when sanitizing crawler HTML
    var DROP_SUBTREE_TAGS = {
        script: true,
        style: true,
        iframe: true,
        object: true,
        embed: true,
        svg: true,
        math: true,
        template: true,
        noscript: true,
        form: true,
        input: true,
        button: true,
        textarea: true,
        select: true,
        option: true,
        meta: true,
        link: true,
        base: true,
        head: true,
        title: true,
        img: true,
        video: true,
        audio: true,
        source: true,
        picture: true,
        canvas: true
    };

    // Strict allowlist of safe formatting/structural tags (copied with zero attributes)
    var ALLOWED_TAGS = {
        p: true,
        br: true,
        ul: true,
        ol: true,
        li: true,
        strong: true,
        b: true,
        em: true,
        i: true
    };

    var BLOCK_WRAPPER_TAGS = {
        div: true,
        section: true,
        article: true,
        blockquote: true
    };

    var HEADING_TAGS = {
        h1: true,
        h2: true,
        h3: true,
        h4: true,
        h5: true,
        h6: true
    };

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

    function looksLikeHtml(str) {
        return /<\/?(?:p|br|ul|ol|li|div|section|article|strong|b|em|i|span|a|h[1-6]|script|style|iframe|img|svg|object|embed|form|table|tr|td|th)\b[^>]*>/i.test(
            str
        );
    }

    /**
     * Renders plain text safely into DOM paragraphs and bullet/numbered lists
     * using only document.createElement and document.createTextNode.
     */
    function buildPlainTextFragment(rawText) {
        var fragment = document.createDocumentFragment();
        var lines = String(rawText).replace(/\r\n?/g, "\n").split("\n");

        var currentParagraphLines = [];
        var currentListEl = null;
        var currentListType = null;

        function flushParagraph() {
            if (currentParagraphLines.length === 0) return;
            var p = document.createElement("p");
            for (var i = 0; i < currentParagraphLines.length; i++) {
                if (i > 0) {
                    p.appendChild(document.createElement("br"));
                }
                p.appendChild(document.createTextNode(currentParagraphLines[i]));
            }
            fragment.appendChild(p);
            currentParagraphLines = [];
        }

        function flushList() {
            if (!currentListEl) return;
            fragment.appendChild(currentListEl);
            currentListEl = null;
            currentListType = null;
        }

        for (var i = 0; i < lines.length; i++) {
            var trimmed = lines[i].trim();

            if (trimmed === "") {
                flushParagraph();
                flushList();
                continue;
            }

            var bulletMatch = trimmed.match(/^[-•*+–—]\s+(.+)$/);
            if (bulletMatch) {
                flushParagraph();
                if (currentListType !== "ul") {
                    flushList();
                    currentListEl = document.createElement("ul");
                    currentListType = "ul";
                }
                var bulletLi = document.createElement("li");
                bulletLi.textContent = bulletMatch[1].trim();
                currentListEl.appendChild(bulletLi);
                continue;
            }

            var orderedMatch = trimmed.match(/^\d+[.)]\s+(.+)$/);
            if (orderedMatch) {
                flushParagraph();
                if (currentListType !== "ol") {
                    flushList();
                    currentListEl = document.createElement("ol");
                    currentListType = "ol";
                }
                var orderedLi = document.createElement("li");
                orderedLi.textContent = orderedMatch[1].trim();
                currentListEl.appendChild(orderedLi);
                continue;
            }

            flushList();
            currentParagraphLines.push(trimmed);
        }

        flushParagraph();
        flushList();
        return fragment;
    }

    function hasBlockDescendant(node) {
        for (var i = 0; i < node.childNodes.length; i++) {
            var child = node.childNodes[i];
            if (child.nodeType === 1) {
                var tag = child.nodeName.toLowerCase();
                if (tag === "p" || tag === "ul" || tag === "ol" || BLOCK_WRAPPER_TAGS[tag] || HEADING_TAGS[tag]) {
                    return true;
                }
            }
        }
        return false;
    }

    /**
     * Sanitizes untrusted crawler HTML by parsing in a detached DOMParser document
     * and rebuilding a fresh DocumentFragment containing only allowlisted tags
     * with zero untrusted attributes.
     */
    function sanitizeHtmlToFragment(rawHtml) {
        var parser = new global.DOMParser();
        var parsedDoc = parser.parseFromString(String(rawHtml), "text/html");
        var fragment = document.createDocumentFragment();

        function appendSanitizedChildren(sourceNode, targetParent) {
            var children = sourceNode.childNodes;
            for (var i = 0; i < children.length; i++) {
                var child = children[i];

                if (child.nodeType === 3) {
                    var textVal = child.nodeValue;
                    if (textVal && textVal.length > 0) {
                        targetParent.appendChild(document.createTextNode(textVal));
                    }
                    continue;
                }

                if (child.nodeType !== 1) {
                    continue;
                }

                var tag = child.nodeName.toLowerCase();

                // Drop scripts, styles, embeds, media, forms, etc. along with their entire subtrees
                if (DROP_SUBTREE_TAGS[tag]) {
                    continue;
                }

                if (ALLOWED_TAGS[tag]) {
                    if (tag === "li" && targetParent.nodeName !== "UL" && targetParent.nodeName !== "OL") {
                        var orphanP = document.createElement("p");
                        appendSanitizedChildren(child, orphanP);
                        if (orphanP.textContent.trim() !== "") {
                            targetParent.appendChild(orphanP);
                        }
                        continue;
                    }
                    var safeEl = document.createElement(tag);
                    if (tag !== "br") {
                        appendSanitizedChildren(child, safeEl);
                        // Skip empty block elements that contained only dropped nodes/whitespace
                        if ((tag === "p" || tag === "li" || tag === "ul" || tag === "ol") && safeEl.textContent.trim() === "") {
                            continue;
                        }
                    }
                    targetParent.appendChild(safeEl);
                    continue;
                }

                if (HEADING_TAGS[tag]) {
                    var headingP = document.createElement("p");
                    var headingStrong = document.createElement("strong");
                    appendSanitizedChildren(child, headingStrong);
                    if (headingStrong.textContent.trim() !== "") {
                        headingP.appendChild(headingStrong);
                        targetParent.appendChild(headingP);
                    }
                    continue;
                }

                if (tag === "a") {
                    var safeHref = getSafeExternalUrl(child.getAttribute("href"));
                    if (safeHref) {
                        var safeLink = document.createElement("a");
                        safeLink.setAttribute("href", safeHref);
                        safeLink.setAttribute("target", "_blank");
                        safeLink.setAttribute("rel", "noopener noreferrer");
                        appendSanitizedChildren(child, safeLink);
                        if (safeLink.textContent.trim() !== "") {
                            targetParent.appendChild(safeLink);
                        }
                    } else {
                        // Strip javascript:/data:/invalid URLs down to safe plain text
                        appendSanitizedChildren(child, targetParent);
                    }
                    continue;
                }

                if (BLOCK_WRAPPER_TAGS[tag]) {
                    if (hasBlockDescendant(child)) {
                        appendSanitizedChildren(child, targetParent);
                    } else {
                        var blockP = document.createElement("p");
                        appendSanitizedChildren(child, blockP);
                        if (blockP.textContent.trim() !== "") {
                            targetParent.appendChild(blockP);
                        }
                    }
                    continue;
                }

                // Any other benign unknown inline tag (e.g. span): unwrap its sanitized children safely
                appendSanitizedChildren(child, targetParent);
            }
        }

        if (parsedDoc && parsedDoc.body) {
            appendSanitizedChildren(parsedDoc.body, fragment);
        }

        // Wrap bare top-level text/inline nodes into a paragraph for consistent readability
        var normalized = document.createDocumentFragment();
        var inlineBuffer = [];

        function flushInlineBuffer() {
            if (inlineBuffer.length === 0) return;
            var combinedText = "";
            for (var j = 0; j < inlineBuffer.length; j++) {
                combinedText += inlineBuffer[j].textContent || "";
            }
            if (combinedText.trim() !== "") {
                var wrapperP = document.createElement("p");
                for (var k = 0; k < inlineBuffer.length; k++) {
                    wrapperP.appendChild(inlineBuffer[k]);
                }
                normalized.appendChild(wrapperP);
            }
            inlineBuffer = [];
        }

        while (fragment.firstChild) {
            var node = fragment.firstChild;
            fragment.removeChild(node);
            var isTopBlock =
                node.nodeType === 1 &&
                (node.nodeName === "P" || node.nodeName === "UL" || node.nodeName === "OL");
            if (isTopBlock) {
                flushInlineBuffer();
                normalized.appendChild(node);
            } else {
                inlineBuffer.push(node);
            }
        }
        flushInlineBuffer();

        return normalized;
    }

    /**
     * Safely renders untrusted crawler text or HTML into a target container.
     * Falls back to "Chưa có thông tin" when empty or blank after sanitization.
     */
    function renderUntrustedRichContent(containerEl, rawContent) {
        while (containerEl.firstChild) {
            containerEl.removeChild(containerEl.firstChild);
        }

        var text =
            rawContent === null || rawContent === undefined ? "" : String(rawContent).trim();

        if (!text) {
            var emptyP = document.createElement("p");
            emptyP.className = "job-detail-empty-field";
            emptyP.textContent = EMPTY_FIELD_TEXT;
            containerEl.appendChild(emptyP);
            return;
        }

        var renderedFragment = looksLikeHtml(text)
            ? sanitizeHtmlToFragment(text)
            : buildPlainTextFragment(text);

        var hasVisibleText = false;
        for (var i = 0; i < renderedFragment.childNodes.length; i++) {
            if ((renderedFragment.childNodes[i].textContent || "").trim() !== "") {
                hasVisibleText = true;
                break;
            }
        }

        if (!hasVisibleText) {
            var fallbackP = document.createElement("p");
            fallbackP.className = "job-detail-empty-field";
            fallbackP.textContent = EMPTY_FIELD_TEXT;
            containerEl.appendChild(fallbackP);
            return;
        }

        containerEl.appendChild(renderedFragment);
    }

    function renderJobDetail() {
        var emptyEl = document.getElementById("job-detail-empty");
        var emptyTextEl = document.getElementById("job-detail-empty-text");
        var contentEl = document.getElementById("job-detail-content");

        var params = new URLSearchParams(global.location.search);
        var rawId = params.get("id");
        var trimmedId = rawId ? rawId.trim() : "";

        if (!trimmedId) {
            emptyTextEl.textContent =
                "Đường dẫn chưa có mã tin tuyển dụng (?id=...). Vui lòng chọn một tin từ danh sách tin tuyển dụng.";
            emptyEl.classList.remove("hidden");
            contentEl.classList.add("hidden");
            return;
        }

        // Future Flask integration: server renders posting directly from SQLite in /jobs/<id>
        var job = Data.getJobById(trimmedId);
        if (!job) {
            emptyTextEl.textContent =
                'Không tìm thấy tin tuyển dụng với mã "' +
                trimmedId +
                '" trong bộ dữ liệu minh họa hiện tại.';
            emptyEl.classList.remove("hidden");
            contentEl.classList.add("hidden");
            return;
        }

        document.title = job.title + " — IT Career Lens";

        document.getElementById("detail-id-source").textContent =
            "Mã tin: " + job.id + " · Nguồn: " + job.source_name + " · Đăng ngày " + job.posted_date_vn;
        document.getElementById("detail-title").textContent = job.title;
        document.getElementById("detail-company").textContent = job.company;

        // Prominent original posting link using validated http/https job_postings.url
        var originalLinkEl = document.getElementById("detail-original-link");
        var safeOriginalUrl = getSafeExternalUrl(job.url);
        if (safeOriginalUrl) {
            originalLinkEl.setAttribute("href", safeOriginalUrl);
            originalLinkEl.classList.remove("hidden");
        } else {
            originalLinkEl.removeAttribute("href");
            originalLinkEl.classList.add("hidden");
        }
        originalLinkEl.textContent = "Xem tin gốc trên " + job.source_name;

        var salaryEl = document.getElementById("detail-salary");
        salaryEl.textContent = job.salary_display;
        salaryEl.classList.toggle("job-detail-salary--eligible", job.salary_eligible);

        var salaryNoteEl = document.getElementById("detail-salary-note");
        salaryNoteEl.textContent = job.salary_eligible
            ? "Tin này đủ điều kiện tính trong thống kê mức lương VND/tháng."
            : "Tin này không dùng để tính thống kê lương VND/tháng bằng số.";

        document.getElementById("detail-location").textContent = job.location_text;
        document.getElementById("detail-experience").textContent = job.experience_display;

        var scheduleEl = document.getElementById("detail-work-schedule");
        var hasSchedule = Boolean(job.work_schedule && String(job.work_schedule).trim() !== "");
        scheduleEl.textContent = hasSchedule ? String(job.work_schedule).trim() : EMPTY_FIELD_TEXT;
        scheduleEl.classList.toggle("job-detail-empty-value", !hasSchedule);

        document.getElementById("detail-role").textContent = job.job_role_name;
        document.getElementById("detail-education").textContent = job.education_display;
        document.getElementById("detail-posted-date").textContent = job.posted_date_vn;
        document.getElementById("detail-source").textContent = job.source_name;

        // Safely render untrusted crawler description and requirements
        renderUntrustedRichContent(document.getElementById("detail-description"), job.description);
        renderUntrustedRichContent(document.getElementById("detail-requirements"), job.requirements);

        // Skills list rendered cleanly via DOM nodes
        var skillsListEl = document.getElementById("detail-skills-list");
        while (skillsListEl.firstChild) {
            skillsListEl.removeChild(skillsListEl.firstChild);
        }

        if (!job.skills || job.skills.length === 0) {
            var emptySkillLi = document.createElement("li");
            emptySkillLi.className = "field-hint";
            emptySkillLi.textContent = "Không có kỹ năng cụ thể được ghi nhận.";
            skillsListEl.appendChild(emptySkillLi);
        } else {
            for (var i = 0; i < job.skills.length; i++) {
                var sk = job.skills[i];
                var li = document.createElement("li");
                var a = document.createElement("a");
                a.className = "detail-skill-link";
                a.setAttribute("href", "jobs.html?skill=" + encodeURIComponent(sk.id));
                a.textContent = sk.name;
                li.appendChild(a);
                skillsListEl.appendChild(li);
            }
        }

        emptyEl.classList.add("hidden");
        contentEl.classList.remove("hidden");
    }

    // Expose safe renderer helper for unit verification / future modular reuse
    global.ITCareerLensJobDetail = {
        renderUntrustedRichContent: renderUntrustedRichContent,
        getSafeExternalUrl: getSafeExternalUrl
    };

    document.addEventListener("DOMContentLoaded", renderJobDetail);
})(window);
