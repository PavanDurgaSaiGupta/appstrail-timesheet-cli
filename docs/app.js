(() => {
  // Tab switching
  const tabs = document.querySelectorAll(".tab");
  const panels = document.querySelectorAll(".tab-panel");
  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      tabs.forEach((t) => t.classList.remove("active"));
      panels.forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      const target = document.getElementById(`tab-${tab.dataset.tab}`);
      if (target) target.classList.add("active");
    });
  });

  // Copy buttons
  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = document.getElementById(btn.dataset.copy);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent.trim());
        const prev = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => {
          btn.textContent = prev;
        }, 1400);
      } catch {
        btn.textContent = "Copy failed";
      }
    });
  });

  // Direct token MCP URL builder
  const tokenInput = document.getElementById("tokenInput");
  const builtUrl = document.getElementById("builtUrl");
  if (tokenInput && builtUrl) {
    tokenInput.addEventListener("input", () => {
      const tok = tokenInput.value.trim();
      builtUrl.textContent = tok
        ? `https://appstrail-timesheet.vercel.app/mcp/?token=${encodeURIComponent(tok)}`
        : "https://appstrail-timesheet.vercel.app/mcp/";
    });
  }
})();
