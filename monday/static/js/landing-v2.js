(function () {
  "use strict";

  /* Mobile navigation drawer toggle */
  var burger = document.querySelector("[data-ma-burger]");
  var drawer = document.getElementById("ma-mobile-drawer");
  if (burger && drawer) {
    function setOpen(open) {
      burger.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) {
        drawer.removeAttribute("hidden");
      } else {
        drawer.setAttribute("hidden", "");
      }
    }

    burger.addEventListener("click", function () {
      var isOpen = burger.getAttribute("aria-expanded") === "true";
      setOpen(!isOpen);
    });

    drawer.addEventListener("click", function (e) {
      if (e.target && e.target.closest("a")) {
        setOpen(false);
      }
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && burger.getAttribute("aria-expanded") === "true") {
        setOpen(false);
        burger.focus();
      }
    });
  }

  /* Student portrait fallback when image fails to load */
  var imgs = document.querySelectorAll(".ma-photo-card__media img");
  imgs.forEach(function (img) {
    function activateFallback() {
      var box = img.closest(".ma-photo-card__media");
      if (box) {
        box.classList.add("is-fallback");
      }
      img.setAttribute("hidden", "");
    }

    img.addEventListener("error", activateFallback);
    if (img.complete && img.naturalWidth === 0) {
      activateFallback();
    }
  });
})();
