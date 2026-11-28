const projectField = document.querySelector("#id_project");
function updateProjectOptions() {
    for (const select of document.querySelectorAll("#id_milestone, #id_parent")) {
        for (const option of select.options) {
            const otherProject = option.hasAttribute("data-project") && option.dataset.project !== projectField.value;
            option.hidden = otherProject;
            option.disabled = otherProject;
            if (otherProject && option.selected) select.value = "";
        }
    }
}
projectField.addEventListener("change", updateProjectOptions);
updateProjectOptions();
