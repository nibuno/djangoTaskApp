const filter = document.querySelector("details.filter");

document.addEventListener("click", event => {
    if (!filter.contains(event.target)) filter.open = false;
});
filter.addEventListener("keydown", event => {
    if (event.key === "Escape") {
        filter.open = false;
        filter.querySelector("summary").focus();
    }
});
