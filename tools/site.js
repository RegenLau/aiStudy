(function () {
  function getScopePath() {
    if (window.__md_scope && window.__md_scope.pathname) {
      return window.__md_scope.pathname.endsWith("/")
        ? window.__md_scope.pathname
        : window.__md_scope.pathname + "/";
    }
    return "/";
  }

  function bypassInstantOnHomeLinks() {
    var scopePath = getScopePath();
    var homePaths = new Set([scopePath, scopePath + "index.html"]);
    var links = document.querySelectorAll("a[href]");
    for (var i = 0; i < links.length; i++) {
      var a = links[i];
      if (a.getAttribute("target")) continue;
      try {
        var resolved = new URL(a.href, window.location.href);
        if (resolved.origin === window.location.origin && homePaths.has(resolved.pathname)) {
          a.setAttribute("target", "_self");
        }
      } catch (e) {}
    }
  }

  function syncTopNavActive() {
    var scopePath = getScopePath();
    var rawPath = window.location.pathname;
    var rel = rawPath.indexOf(scopePath) === 0 ? rawPath.slice(scopePath.length) : rawPath;
    try {
      rel = decodeURIComponent(rel);
    } catch (e) {}

    var activeKey = "";
    if (rel.indexOf("学习路线") === 0) {
      activeKey = "roadmap";
    } else if (rel.indexOf("进度") === 0) {
      activeKey = "progress";
    } else if (rel.indexOf("课程/") === 0) {
      activeKey = "courses";
    } else if (rel.indexOf("问答/") === 0) {
      activeKey = "qa";
    }

    var navLinks = document.querySelectorAll(".vp-top-nav__link[data-nav-key]");
    for (var i = 0; i < navLinks.length; i++) {
      var link = navLinks[i];
      link.classList.toggle("is-active", link.getAttribute("data-nav-key") === activeKey);
    }
  }

  function enhancePage() {
    bypassInstantOnHomeLinks();
    syncTopNavActive();
  }

  if (window.document$ && typeof window.document$.subscribe === "function") {
    window.document$.subscribe(enhancePage);
  } else if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", enhancePage);
  } else {
    enhancePage();
  }
})();
