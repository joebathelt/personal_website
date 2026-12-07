// Shows the email address only after a click, so it never appears in the page source.
(function () {
  var parts = ["nl", "uva", "j.m.c.bathelt"];
  document.querySelectorAll("[data-email]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var addr = parts[2] + "@" + parts[1] + "." + parts[0];
      var a = document.createElement("a");
      a.href = "mailto:" + addr;
      a.textContent = addr;
      a.className = "email-out";
      btn.replaceWith(a);
      a.focus();
    });
  });
})();
