(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function norm(value) {
    return (value || "").toLowerCase().replace(/[\s\-().+]/g, "");
  }

  function digitsOnly(value) {
    return (value || "").replace(/\D/g, "");
  }

  // +82-2-412-9877 / 02-412-9877 / 024129877 은 같은 번호다.
  function nationalDigits(value) {
    var d = digitsOnly(value);
    if (d.slice(0, 2) === "82" && d.length >= 10) {
      var rest = d.slice(2);
      if (rest.charAt(0) === "0") return rest;
      if (rest.length === 8 && rest.charAt(0) === "2") return "0" + rest;
      if (rest.length === 8) return rest;
      if (rest.length === 9 && "23456".indexOf(rest.charAt(0)) !== -1) return "0" + rest;
      return rest;
    }
    return d;
  }

  function formatNumber(value) {
    var d = nationalDigits(value);
    if (d.length === 8) return d.slice(0, 4) + "-" + d.slice(4);
    if (d.length === 9 && d.slice(0, 2) === "02") return d.slice(0, 2) + "-" + d.slice(2, 5) + "-" + d.slice(5);
    if (d.length === 10 && d.slice(0, 2) === "02") return d.slice(0, 2) + "-" + d.slice(2, 6) + "-" + d.slice(6);
    if (d.length === 10) return d.slice(0, 3) + "-" + d.slice(3, 6) + "-" + d.slice(6);
    if (d.length === 11) return d.slice(0, 3) + "-" + d.slice(3, 7) + "-" + d.slice(7);
    return d;
  }

  // 4자리(1355·1390)부터 국내에서 완결된 번호로 보고, 앞자리 일부만 친 검색과 구분한다.
  function looksNumeric(q) {
    return /^\d{4,13}$/.test(q);
  }

  // 숫자·한글 받침에 맞춘 조사. 마지막 글자 읽는 소리로 고른다(일·삼·육·칠·팔은 받침 있음).
  function josa(value, withJong, withoutJong) {
    var s = String(value).replace(/[^0-9A-Za-z가-힣]/g, "");
    var ch = s.slice(-1);
    if (/[0-9]/.test(ch)) return "13678".indexOf(ch) !== -1 ? withJong : withoutJong;
    var code = ch.charCodeAt(0);
    if (code >= 0xac00 && code <= 0xd7a3) {
      return (code - 0xac00) % 28 !== 0 ? withJong : withoutJong;
    }
    return withoutJong;
  }

  var grid = document.getElementById("num-grid");
  var input = document.getElementById("q");
  var resultLine = document.getElementById("result-line");
  var empty = document.getElementById("empty");
  var emptyLead = document.getElementById("empty-lead");
  var unlisted = document.getElementById("unlisted");
  var suggestBtn = document.getElementById("suggest-btn");
  var lookalike = document.getElementById("lookalike");
  var lookalikeTitle = document.getElementById("lookalike-title");
  var lookalikeBody = document.getElementById("lookalike-body");
  var lookalikeOfficial = document.getElementById("lookalike-official");
  var chips = Array.prototype.slice.call(document.querySelectorAll(".chip"));
  var currentCat = "all";

  var cards = grid ? Array.prototype.slice.call(grid.querySelectorAll(".num-card")) : [];
  // 상세 페이지 '함께 쓰는 번호' 카드는 그 페이지의 목록이라, 검색할 때만 꺼낸다.
  var listed = cards.filter(function (c) { return !c.hasAttribute("data-other"); });
  var total = listed.length;

  function clearLookalike() {
    if (lookalike) lookalike.hidden = true;
  }

  // 공식 번호에서 한 자리만 다른 번호가 사칭·스미싱의 전형이다.
  function showLookalike(q) {
    if (!lookalike) return;
    var nd = nationalDigits(q);
    if (nd.length < 4) { clearLookalike(); return; }
    var hit = null;
    var pool = listed.concat(cards.filter(function (c) { return c.hasAttribute("data-other"); }));
    for (var i = 0; i < pool.length; i += 1) {
      var d = pool[i].getAttribute("data-digits") || "";
      if (d.length !== nd.length || d === nd) continue;
      var diffs = 0;
      for (var j = 0; j < d.length; j += 1) {
        if (d.charAt(j) !== nd.charAt(j)) {
          diffs += 1;
          if (diffs > 1) break;
        }
      }
      if (diffs === 1) { hit = pool[i]; break; }
    }
    if (!hit) { clearLookalike(); return; }
    var brand = hit.getAttribute("data-name") || "공식 번호";
    var official = hit.getAttribute("data-phone") || "";
    var shown = formatNumber(q);
    if (lookalikeTitle) {
      lookalikeTitle.innerHTML = esc(brand) + " 공식 번호 " + esc(official) + " &mdash; 한 자리만 다릅니다";
    }
    if (lookalikeBody) {
      lookalikeBody.textContent = "검색한 번호 " + shown + josa(shown, "은", "는") + " " + brand + " 공식 번호 " +
        official + josa(official, "과", "와") + " 숫자 한 자리만 다릅니다. 이런 번호는 발신번호 표시를 공식 번호처럼 " +
        "꾸민 사칭·스미싱에 쓰이기 쉽습니다. 다시 걸거나 문자에 답하지 말고, 공식 페이지에서 번호를 확인한 뒤 걸어주세요.";
    }
    if (lookalikeOfficial) {
      lookalikeOfficial.setAttribute("href", hit.getAttribute("href"));
      lookalikeOfficial.textContent = brand + " 공식 번호 페이지 열기";
    }
    lookalike.hidden = false;
  }

  function labelForChips() {
    var active = chips.filter(function (c) { return c.classList.contains("is-active"); })[0];
    return active ? active.textContent.trim() : "선택";
  }

  function filter() {
    if (!grid) return;
    var raw = input ? input.value.trim() : "";
    var q = norm(raw);
    var shown = 0;
    cards.forEach(function (card) {
      var isOther = card.hasAttribute("data-other");
      var hay = norm(card.getAttribute("data-search"));
      var okCat = currentCat === "all" || card.getAttribute("data-cat") === currentCat;
      var okText = !q || hay.indexOf(q) !== -1;
      // 추가 번호는 검색할 때만 보여준다.
      var show = okCat && okText && (!!q || !isOther);
      card.hidden = !show;
      if (show) shown += 1;
    });

    if (empty) empty.hidden = shown !== 0;

    if (resultLine) {
      if (q) {
        resultLine.innerHTML = "&lsquo;" + esc(raw) + "&rsquo; 검색 결과 <b>" + shown + "</b>곳";
      } else if (currentCat !== "all") {
        resultLine.innerHTML = esc(labelForChips()) + " <b>" + shown + "</b>곳";
      } else {
        resultLine.innerHTML = "전체 <b>" + total + "</b>곳";
      }
    }

    if (!q) {
      clearLookalike();
      if (emptyLead) emptyLead.hidden = false;
      if (unlisted) unlisted.hidden = true;
      return;
    }

    if (shown === 0 && looksNumeric(q)) {
      clearLookalike();
      if (emptyLead) emptyLead.hidden = true;
      if (unlisted) unlisted.hidden = false;
      if (suggestBtn) suggestBtn.setAttribute("href", "./contact.html?number=" + nationalDigits(q));
      showLookalike(q);
    } else {
      clearLookalike();
      if (emptyLead) emptyLead.hidden = false;
      if (unlisted) unlisted.hidden = true;
    }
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
        if (lookalike && !lookalike.hidden) {
          lookalike.scrollIntoView({ behavior: "smooth", block: "center" });
        } else {
          var first = grid && grid.querySelector(".num-card:not([hidden])");
          if (first) first.scrollIntoView({ behavior: "smooth", block: "center" });
        }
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

  // 첫 화면도 한 번 계산해 둔다(추가 번호 카드는 검색 전까지 숨김).
  if (grid) filter();

  // 검색에서 '이 번호 제보하기'를 누르면 문의 페이지에 번호가 채워진 메일 동선이 열린다.
  var suggest = document.getElementById("suggest");
  if (suggest) {
    var wanted = new URLSearchParams(window.location.search).get("number");
    var digits = nationalDigits(wanted || "");
    if (digits.length >= 5) {
      var pretty = formatNumber(digits);
      var label = document.getElementById("suggest-number");
      if (label) label.textContent = pretty;
      var mail = document.getElementById("suggest-mail");
      if (mail) {
        mail.setAttribute("href", "mailto:hello@harutest.com" +
          "?subject=" + encodeURIComponent("[번호 제보] " + pretty) +
          "&body=" + encodeURIComponent(
            "번호: " + pretty + "\n\n어느 업체·기관 번호인지:\n그 번호가 적힌 공식 홈페이지 주소:\n\n"));
      }
      suggest.hidden = false;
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
