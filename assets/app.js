(function () {
  "use strict";

  function norm(value) {
    return (value || "").toLowerCase().replace(/[\s\-().]/g, "");
  }

  var grid = document.getElementById("num-grid");
  var input = document.getElementById("q");
  var resultLine = document.getElementById("result-line");
  var empty = document.getElementById("empty");
  var chips = Array.prototype.slice.call(document.querySelectorAll(".chip"));
  var currentCat = "all";
  var total = grid ? grid.querySelectorAll(".num-card").length : 0;

  function filter() {
    if (!grid) return;
    var q = norm(input ? input.value : "");
    var shown = 0;
    var cards = grid.querySelectorAll(".num-card");
    Array.prototype.forEach.call(cards, function (card) {
      var hay = norm(card.getAttribute("data-search"));
      var cat = card.getAttribute("data-cat");
      var okCat = currentCat === "all" || cat === currentCat;
      var okText = !q || hay.indexOf(q) !== -1;
      var show = okCat && okText;
      card.hidden = !show;
      if (show) shown += 1;
    });
    if (empty) empty.hidden = shown !== 0;
    if (resultLine) {
      if (q) {
        resultLine.innerHTML = "‘" + escapeHtml(input.value.trim()) + "’ 검색 결과 <b>" + shown + "</b>곳";
      } else if (currentCat !== "all") {
        var active = chips.filter(function (c) { return c.classList.contains("is-active"); })[0];
        resultLine.innerHTML = (active ? escapeHtml(active.textContent.trim()) : "선택") + " <b>" + shown + "</b>곳";
      } else {
        resultLine.innerHTML = "전체 <b>" + total + "</b>곳";
      }
    }
  }

  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (c) { c.classList.remove("is-active"); });
      chip.classList.add("is-active");
      currentCat = chip.getAttribute("data-cat") || "all";
      filter();
    });
  });

  if (input) {
    input.addEventListener("input", filter);
    var form = document.getElementById("search-form");
    if (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        filter();
        var first = grid && grid.querySelector(".num-card:not([hidden])");
        if (first) first.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }
    // 다른 페이지에서 넘어온 검색어 채우기
    var params = new URLSearchParams(window.location.search);
    var q = params.get("q");
    if (q) {
      input.value = q;
      filter();
    }
  }

  // 번호 복사
  Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), function (btn) {
    btn.addEventListener("click", function () {
      var value = btn.getAttribute("data-copy");
      var done = function () {
        btn.classList.add("is-copied");
        btn.setAttribute("aria-label", "복사됨");
        setTimeout(function () {
          btn.classList.remove("is-copied");
          btn.setAttribute("aria-label", "전화번호 복사");
        }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(value).then(done, function () {});
      } else {
        var ta = document.createElement("textarea");
        ta.value = value;
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand("copy"); done(); } catch (err) {}
        document.body.removeChild(ta);
      }
    });
  });
})();
