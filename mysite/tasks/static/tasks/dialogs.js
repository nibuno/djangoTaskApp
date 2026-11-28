// With no dialog support the same controls remain available inside <details>.
if (typeof HTMLDialogElement !== "undefined" && HTMLDialogElement.prototype.showModal) {
    document.addEventListener("click", event => {
        const summary = event.target.closest("details[data-modal] > summary");
        if (!summary) return;
        event.preventDefault();
        const details = summary.parentElement;
        const content = details.querySelector(".dialog-content");
        const dialog = document.createElement("dialog");
        dialog.className = "task-dialog";
        dialog.setAttribute("aria-label", content.querySelector("[data-dialog-title]").textContent);
        const cancel = content.querySelector("[data-dismiss]");
        const initial = content.querySelector("select")?.value;
        cancel.hidden = false;
        details.after(dialog);
        dialog.append(content);
        dialog.addEventListener("close", () => {
            if (initial !== undefined) content.querySelector("select").value = initial;
            cancel.hidden = true;
            details.append(content);
            dialog.remove();
            summary.focus();
        }, {once: true});
        cancel.onclick = () => dialog.close();
        dialog.showModal();
        (content.querySelector("select") || cancel).focus();
    });
}
