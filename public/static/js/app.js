/* Library Management System — progressive enhancements */
(function () {
  "use strict";

  // ---------------------------------------------------------------- sidebar
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const toggles = document.querySelectorAll("[data-sidebar-toggle]");

  function closeSidebar() {
    if (!sidebar) return;
    sidebar.classList.remove("is-open");
    if (backdrop) backdrop.classList.remove("is-open");
  }

  toggles.forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (!sidebar) return;
      const open = sidebar.classList.toggle("is-open");
      if (backdrop) backdrop.classList.toggle("is-open", open);
    });
  });

  if (backdrop) backdrop.addEventListener("click", closeSidebar);
  if (sidebar) {
    sidebar.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", closeSidebar);
    });
  }

  // ------------------------------------------------------------------ flash
  const alerts = document.querySelectorAll(".alert");
  alerts.forEach(function (alert) {
    const closeBtn = alert.querySelector(".alert__close");
    if (closeBtn) {
      closeBtn.addEventListener("click", function () {
        alert.remove();
      });
    }
  });
  window.setTimeout(function () {
    document.querySelectorAll(".flash-stack .alert").forEach(function (alert) {
      alert.style.transition = "opacity .3s ease";
      alert.style.opacity = "0";
      window.setTimeout(function () {
        alert.remove();
      }, 320);
    });
  }, 6500);

  // -------------------------------------------------------------- confirm
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      const message = form.getAttribute("data-confirm") || "آیا مطمئن هستید؟";
      if (!window.confirm(message)) {
        event.preventDefault();
      }
    });
  });

  // ----------------------------------------------------- upload file preview
  const coverInput = document.querySelector("[data-cover-input]");
  if (coverInput) {
    const preview = document.querySelector("[data-cover-preview]");
    const nameLabel = document.querySelector("[data-cover-name]");
    coverInput.addEventListener("change", function () {
      const file = coverInput.files && coverInput.files[0];
      if (!file) return;
      if (nameLabel) nameLabel.textContent = file.name;
      if (preview && file.type.indexOf("image/") === 0) {
        const reader = new FileReader();
        reader.onload = function (e) {
          preview.src = e.target.result;
          preview.classList.remove("hidden");
        };
        reader.readAsDataURL(file);
      }
    });
  }

  // ------------------------------------------------- auto-submit filter forms
  document.querySelectorAll("form[data-auto-submit] select").forEach(function (select) {
    select.addEventListener("change", function () {
      select.form.submit();
    });
  });

  // ------------------------------------------ loading state on form submission
  document.querySelectorAll("form[data-loading]").forEach(function (form) {
    form.addEventListener("submit", function () {
      if (form.dataset.submitting === "1") return;
      form.dataset.submitting = "1";
      // Defer disabling until after the browser has serialised the form, so
      // the submit button's name/value is still included in the POST data.
      window.setTimeout(function () {
        form.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (btn) {
          btn.classList.add("is-disabled");
          btn.setAttribute("disabled", "disabled");
        });
      }, 0);
    });
  });

  // -------------------------------------------------- smooth scroll for hashes
  if (window.location.hash) {
    const target = document.querySelector(window.location.hash);
    if (target) {
      window.setTimeout(function () {
        target.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 80);
    }
  }
})();
