const form = document.querySelector("form");
const query = document.querySelector("#query");
const byNumber = () => form.elements.mode.value === "number";

form.addEventListener("change", () => {
  document.querySelector("#prompt").textContent = byNumber()
    ? "Company number" : "Registered company name";
  query.setCustomValidity("");
});
query.addEventListener("input", () => query.setCustomValidity(""));

form.addEventListener("submit", event => {
  event.preventDefault();
  const value = query.value.trim();
  const url = new URL(form.action);
  if (!value) {
    query.setCustomValidity("Enter a company name or number.");
  } else if (!byNumber()) {
    url.searchParams.set("q", value);
  } else if (!/^[a-zA-Z0-9]{1,8}$/.test(value)) {
    query.setCustomValidity("Enter up to eight letters or digits.");
  } else {
    const number = /^\d+$/.test(value) ? value.padStart(8, "0") : value.toUpperCase();
    url.pathname = `/company/${number}`;
  }
  if (query.reportValidity()) location.assign(url);
});
