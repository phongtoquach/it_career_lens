const form = document.querySelector("#demand-filter");
const tableBody = document.querySelector("#demand-rows");
const statusMessage = document.querySelector("#demand-status");
const submitButton = form.querySelector("button[type='submit']");

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const query = new URLSearchParams(new FormData(form));
    const url = new URL(form.dataset.apiUrl, window.location.origin);
    url.search = query.toString();

    submitButton.disabled = true;
    statusMessage.textContent = "Đang tải dữ liệu…";

    try {
        const response = await fetch(url);

        if (!response.ok) {
            throw new Error("HTTP " + response.status);
        }

        const { items } = await response.json();
        tableBody.replaceChildren();

        for (const item of items) {
            const row = tableBody.insertRow();
            row.insertCell().textContent = item.role_name;
            row.insertCell().textContent = item.job_count;
        }

        if (items.length === 0) {
            const cell = tableBody.insertRow().insertCell();
            cell.colSpan = 2;
            cell.textContent = "Chưa có dữ liệu.";
        }

        statusMessage.textContent = "";
    } catch {
        statusMessage.textContent = "Không tải được dữ liệu. Bạn thử lại nhé.";
    } finally {
        submitButton.disabled = false;
    }
});
