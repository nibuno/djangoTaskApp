const workspace = document.querySelector("#task-workspace");
const message = document.querySelector("#board-message");
const filter = document.querySelector("details.filter");
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

filter.addEventListener("keydown", event => {
    if (event.key === "Escape") {
        filter.open = false;
        filter.querySelector("summary").focus();
    }
});

let drag = null;
let busy = false;
let suppressClick = false;

function movePreview(x, y) {
    drag.preview.style.translate = `${x - drag.offsetX}px ${y - drag.offsetY}px`;
}

function lift(event) {
    const {card, offsetX, offsetY} = drag;
    const bounds = card.getBoundingClientRect();
    const preview = card.cloneNode(true);
    preview.removeAttribute("data-id");
    preview.removeAttribute("data-move-url");
    preview.setAttribute("aria-hidden", "true");
    preview.inert = true;
    preview.classList.add("drag-preview");
    preview.style.width = `${bounds.width}px`;
    preview.style.height = `${bounds.height}px`;
    preview.style.transformOrigin = `${offsetX}px ${offsetY}px`;
    drag.preview = preview;
    movePreview(event.clientX, event.clientY);
    document.body.append(preview);
    card.classList.add("drag-slot");
    workspace.setPointerCapture(event.pointerId);
    document.documentElement.classList.add("moving-ticket");
    message.hidden = true;
}

function place(item, zone, before) {
    if (item.parentElement !== zone || item.nextElementSibling !== before) {
        zone.insertBefore(item, before);
    }
}

function pointAt(x, y) {
    const hit = document.elementFromPoint(x, y);
    const zone = hit?.closest("[data-dropzone]") || hit?.closest(".lane")?.querySelector("[data-dropzone]");
    if (zone !== drag.zone) drag.zone?.classList.remove("receiving");
    drag.zone = zone;
    if (!zone) {
        place(drag.card, drag.origin, drag.next);
        return;
    }
    zone.classList.add("receiving");
    if (drag.card.contains(hit)) return;
    const before = Array.from(zone.querySelectorAll("[data-id]")).find(other => {
        if (other === drag.card) return false;
        const bounds = other.getBoundingClientRect();
        return y < bounds.top + bounds.height / 2;
    });
    place(drag.card, zone, before || null);
}

async function settle({preview, card}) {
    if (!reduceMotion.matches) {
        const target = card.getBoundingClientRect();
        const motion = preview.animate([
            {translate: preview.style.translate, transform: getComputedStyle(preview).transform},
            {translate: `${target.left}px ${target.top}px`, transform: "none", boxShadow: "0 1px 2px #173d2912"},
        ], {duration: 145, easing: "cubic-bezier(.22,.75,.25,1)", fill: "forwards"});
        await motion.finished;
    }
    preview.remove();
    card.classList.remove("drag-slot");
}

async function saveMove(item) {
    const body = new URLSearchParams();
    const nextCard = item.card.nextElementSibling;
    if (nextCard?.dataset.id) body.set("before", nextCard.dataset.id);
    if (item.zone.hasAttribute("data-status")) body.set("status", item.zone.dataset.status);
    const response = await fetch(item.card.dataset.moveUrl, {
        method: "POST",
        headers: {"X-CSRFToken": workspace.dataset.csrf},
        body,
    });
    if (!response.ok) throw new Error();
}

async function refreshBoard() {
    // 絞り込み、件数、期限の表示をサーバーの保存結果に合わせる。
    const response = await fetch(window.location.href, {cache: "no-store"});
    if (!response.ok) throw new Error();
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    workspace.replaceChildren(...page.querySelector("#task-workspace").childNodes);
    document.querySelector(".results").replaceWith(page.querySelector(".results"));
    setupLanePicker();
    updateSelection();
}

async function finishDrag(commit) {
    const item = drag;
    drag = null;
    if (!item?.preview) return;
    if (workspace.hasPointerCapture(item.id)) workspace.releasePointerCapture(item.id);
    document.documentElement.classList.remove("moving-ticket");
    item.zone?.classList.remove("receiving");
    suppressClick = true;
    busy = true;
    if (!commit || !item.zone) place(item.card, item.origin, item.next);
    const changed = item.card.parentElement !== item.origin || item.card.nextElementSibling !== item.next;
    const landing = settle(item);
    try {
        if (changed) await saveMove(item);
        await landing;
        if (changed) await refreshBoard().catch(() => window.location.reload());
    } catch {
        await landing;
        place(item.card, item.origin, item.next);
        message.textContent = "タスクを移動できませんでした。画面を再読み込みしてから、もう一度お試しください。";
        message.hidden = false;
    } finally {
        busy = false;
    }
}

workspace.addEventListener("pointerdown", event => {
    suppressClick = false;
    const card = event.target.closest("[data-id]");
    if (event.target.closest("input, button, details, dialog") || !card || busy || !event.isPrimary || event.button !== 0) return;
    if (event.pointerType === "touch" && !event.target.closest("[data-grip]")) return;
    const bounds = card.getBoundingClientRect();
    drag = {
        card, id: event.pointerId, x: event.clientX, y: event.clientY,
        offsetX: event.clientX - bounds.left, offsetY: event.clientY - bounds.top,
        origin: card.parentElement, next: card.nextElementSibling, zone: null, preview: null,
    };
});

document.addEventListener("pointermove", event => {
    if (!drag || drag.id !== event.pointerId) return;
    if (!drag.preview) {
        if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 5) return;
        lift(event);
    }
    movePreview(event.clientX, event.clientY);
    pointAt(event.clientX, event.clientY);
});
document.addEventListener("pointerup", event => {
    if (drag?.id !== event.pointerId) return;
    if (drag.preview) pointAt(event.clientX, event.clientY);
    finishDrag(true);
});
document.addEventListener("pointercancel", event => {
    if (drag?.id === event.pointerId) finishDrag(false);
});
workspace.addEventListener("lostpointercapture", event => {
    if (drag?.preview && drag.id === event.pointerId && event.target === workspace) finishDrag(false);
});
document.addEventListener("keydown", event => {
    if (event.key === "Escape" && drag) finishDrag(false);
});
window.addEventListener("blur", () => { if (drag) finishDrag(false); });
workspace.addEventListener("dragstart", event => event.preventDefault());
workspace.addEventListener("click", event => {
    if (suppressClick && event.detail) {
        event.preventDefault();
        event.stopPropagation();
    }
}, true);

// Keep named searches in this browser. Only the list's query string is stored.
const savedSearches = document.querySelector("#saved-searches");
const storageKey = "task-searches:" + savedSearches.dataset.listUrl;
function readSearches() {
    const entries = JSON.parse(localStorage.getItem(storageKey) || "[]");
    return Array.isArray(entries) ? entries.filter(entry =>
        typeof entry?.name === "string" && typeof entry.query === "string") : [];
}
function renderSearches() {
    const list = savedSearches.querySelector("ul");
    list.replaceChildren();
    const entries = readSearches();
    if (!entries.length) {
        const item = document.createElement("li");
        item.textContent = "保存した条件はありません。";
        list.append(item);
    }
    for (const entry of entries) {
        const item = document.createElement("li");
        const link = document.createElement("a");
        link.href = savedSearches.dataset.listUrl + "?" + new URLSearchParams(entry.query);
        link.textContent = entry.name;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.textContent = "削除";
        remove.setAttribute("aria-label", entry.name + "を削除");
        remove.addEventListener("click", () => changeSearches(entry.name));
        item.append(link, remove);
        list.append(item);
    }
}
function changeSearches(name, query) {
    const status = savedSearches.querySelector("[role=status]");
    try {
        const entries = readSearches().filter(entry => entry.name !== name);
        if (query !== undefined) entries.push({name, query});
        localStorage.setItem(storageKey, JSON.stringify(entries));
        renderSearches();
        status.textContent = query !== undefined ? "検索条件を保存しました。" : "検索条件を削除しました。";
    } catch {
        status.textContent = "ブラウザーに検索条件を保存できません。";
    }
}
try {
    renderSearches();
    savedSearches.hidden = false;
} catch { /* The board also works when browser storage is unavailable. */ }
savedSearches.querySelector("form")?.addEventListener("submit", event => {
    event.preventDefault();
    const input = event.target.elements.name;
    if (!input.value.trim()) return;
    changeSearches(input.value.trim(), location.search);
});

const narrowBoard = window.matchMedia("(max-width: 620px)");
let selectedLane = location.hash.match(/^#lane-(\d+)$/)?.[1];

function setupLanePicker() {
    const picker = workspace.querySelector(".lane-picker");
    if (!picker) return;
    const lanes = Array.from(workspace.querySelectorAll(".lane"));
    const select = picker.querySelector("select");
    if (!lanes.some(lane => lane.querySelector("[data-status]").dataset.status === selectedLane)) {
        const first = lanes.find(lane => lane.querySelector(".card")) || lanes[0];
        selectedLane = first.querySelector("[data-status]").dataset.status;
    }
    select.value = selectedLane;
    picker.hidden = !narrowBoard.matches;
    lanes.forEach(lane => {
        lane.hidden = narrowBoard.matches && lane.querySelector("[data-status]").dataset.status !== selectedLane;
    });
}
function updateSelection() {
    const count = workspace.querySelector("[data-selection-count]");
    if (!count) return;
    const selected = workspace.querySelectorAll('input[form="bulk-form"]:checked').length;
    count.textContent = selected + " 件選択";
    document.querySelector("#bulk-form button[type=submit]").disabled = selected === 0;
}
workspace.addEventListener("change", event => {
    if (event.target.id === "lane-picker") {
        selectedLane = event.target.value;
        setupLanePicker();
    }
    if (event.target.matches('input[form="bulk-form"]')) updateSelection();
});
narrowBoard.addEventListener("change", setupLanePicker);
setupLanePicker();
updateSelection();
