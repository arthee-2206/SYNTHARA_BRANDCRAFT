(function () {
  const page = document.body.dataset.page;
  const THEME_KEY = "bizforge_theme";
  const LANGUAGE_KEY = "bizforge_language";

  function $(id) {
    return document.getElementById(id);
  }

  function setTheme(theme) {
    document.body.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_KEY, theme);
  }

  function initThemeToggle() {
    const initialTheme = localStorage.getItem(THEME_KEY) || "light";
    setTheme(initialTheme);
    const toggle = $("themeToggle");
    if (!toggle) return;

    toggle.addEventListener("click", () => {
      const current = document.body.getAttribute("data-theme") || "light";
      setTheme(current === "dark" ? "light" : "dark");
    });
  }

  function initLanguageSelector() {
    const selector = $("globalLanguage") || $("contextLanguage");
    if (!selector) return;

    const savedLanguage = localStorage.getItem(LANGUAGE_KEY) || "English";
    selector.value = savedLanguage;
    selector.addEventListener("change", (event) => {
      const language = event.target.value;
      localStorage.setItem(LANGUAGE_KEY, language);
      if ($("contextLanguage")) {
        $("contextLanguage").value = language;
      }
    });
  }

  async function apiRequest(path, payload, formDataMode = false) {
    const options = {
      method: "POST",
      headers: {},
    };
    if (formDataMode) {
      options.body = payload;
    } else {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(payload);
    }

    const response = await fetch(path, options);
    const body = await response.json().catch(() => ({
      success: false,
      error: `Invalid response from server (${response.status})`,
    }));
    if (!response.ok || !body.success) {
      throw new Error(body.error || `Request failed (${response.status})`);
    }
    return body.data;
  }

  function setButtonLoading(button, loading, loadingLabel) {
    if (!button) return;
    if (!button.dataset.idleLabel) {
      button.dataset.idleLabel = button.textContent;
    }
    button.disabled = loading;
    button.textContent = loading ? loadingLabel : button.dataset.idleLabel;
  }

  function setResultBox(box, mode, content) {
    if (!box) return;
    box.classList.remove("error", "loading");
    box.textContent = "";
    box.replaceChildren();
    if (mode) {
      box.classList.add(mode);
    }

    if (typeof content === "string") {
      box.textContent = content;
      return;
    }
    if (content) {
      box.appendChild(content);
    }
  }

  function getContext() {
    const toneField = $("contextTone");
    const industryField = $("contextIndustry");
    const languageField = $("contextLanguage");
    return {
      tone: toneField ? toneField.value : "professional",
      industry: industryField ? industryField.value.trim() : "",
      language: languageField
        ? languageField.value
        : localStorage.getItem(LANGUAGE_KEY) || "English",
    };
  }

  function applyContextToForms() {
    const context = getContext();
    const languageFields = ["brandLanguage", "contentLanguage"];
    const toneFields = ["brandTone", "contentTone", "designTone", "sentimentTone"];
    const industryFields = ["brandIndustry", "logoIndustry", "designIndustry"];

    languageFields.forEach((id) => {
      const field = $(id);
      if (field) field.value = context.language;
    });
    toneFields.forEach((id) => {
      const field = $(id);
      if (field) field.value = context.tone;
    });
    industryFields.forEach((id) => {
      const field = $(id);
      if (field && !field.value.trim() && context.industry) {
        field.value = context.industry;
      }
    });
  }

  function initTabs() {
    const tabButtons = Array.from(document.querySelectorAll(".tab-button"));
    const tabPanels = Array.from(document.querySelectorAll(".tab-panel"));
    if (!tabButtons.length) return;

    function activateTab(tabName) {
      tabButtons.forEach((button) => {
        button.classList.toggle("active", button.dataset.tab === tabName);
      });
      tabPanels.forEach((panel) => {
        panel.classList.toggle("active", panel.dataset.panel === tabName);
      });
    }

    tabButtons.forEach((button) => {
      button.addEventListener("click", () => {
        activateTab(button.dataset.tab);
      });
    });

    const initialTab = new URLSearchParams(window.location.search).get("tab");
    if (initialTab) {
      activateTab(initialTab);
    }
  }

  function buildBrandList(items) {
    const list = document.createElement("ol");
    list.className = "name-list";
    items.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item.reason ? `${item.name} - ${item.reason}` : item.name;
      list.appendChild(li);
    });
    return list;
  }

  function buildColorPalette(data) {
    const container = document.createElement("div");
    container.className = "color-grid";

    data.colors.forEach((color) => {
      const row = document.createElement("div");
      row.className = "color-chip";

      const swatch = document.createElement("div");
      swatch.className = "swatch";
      swatch.style.backgroundColor = color.hex;

      const text = document.createElement("div");
      text.textContent = `${color.hex} (${color.name}) - ${color.usage}`;

      row.appendChild(swatch);
      row.appendChild(text);
      container.appendChild(row);
    });

    const guidance = document.createElement("p");
    guidance.textContent = `Guidance: ${data.guidance || "No additional guidance."}`;
    container.appendChild(guidance);
    return container;
  }

  function mapLanguageToSpeechCode(language) {
    const map = {
      English: "en-US",
      Spanish: "es-ES",
      French: "fr-FR",
      German: "de-DE",
      Hindi: "hi-IN",
    };
    return map[language] || "en-US";
  }

  function initBrandingForms() {
    initTabs();
    applyContextToForms();

    const applyContextBtn = $("applyContextBtn");
    if (applyContextBtn) {
      applyContextBtn.addEventListener("click", applyContextToForms);
    }

    const brandForm = $("brandForm");
    const brandOutput = $("brandOutput");
    const brandSubmit = $("brandSubmit");
    brandForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      setButtonLoading(brandSubmit, true, "Generating...");
      setResultBox(brandOutput, "loading", "Generating 10-20 brand names...");
      try {
        const context = getContext();
        const data = await apiRequest("/api/generate-brand", {
          industry: $("brandIndustry").value.trim() || context.industry,
          keywords: $("brandKeywords").value.trim(),
          tone: $("brandTone").value,
          language: $("brandLanguage").value || context.language,
        });
        setResultBox(brandOutput, "", buildBrandList(data.names));
      } catch (error) {
        setResultBox(brandOutput, "error", error.message);
      } finally {
        setButtonLoading(brandSubmit, false);
      }
    });

    const logoPromptForm = $("logoPromptForm");
    const logoPromptSubmit = $("logoPromptSubmit");
    const logoImageSubmit = $("logoImageSubmit");
    const logoPromptText = $("logoPromptText");
    const logoOutput = $("logoOutput");
    const logoPreview = $("logoPreview");

    logoPromptForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      setButtonLoading(logoPromptSubmit, true, "Generating...");
      setResultBox(logoOutput, "loading", "Crafting a polished SDXL prompt...");
      try {
        const data = await apiRequest("/api/generate-logo", {
          brand_name: $("logoBrandName").value.trim(),
          industry: $("logoIndustry").value.trim(),
          keywords: $("logoKeywords").value.trim(),
        });
        logoPromptText.value = data.logo_prompt;
        setResultBox(logoOutput, "", "Logo prompt generated. You can edit it before image generation.");
      } catch (error) {
        setResultBox(logoOutput, "error", error.message);
      } finally {
        setButtonLoading(logoPromptSubmit, false);
      }
    });

    logoImageSubmit.addEventListener("click", async () => {
      setButtonLoading(logoImageSubmit, true, "Rendering...");
      setResultBox(logoOutput, "loading", "Generating logo image with SDXL...");
      logoPreview.classList.add("hidden");

      const promptValue = logoPromptText.value.trim();
      const payload = promptValue
        ? { logo_prompt: promptValue }
        : {
            brand_name: $("logoBrandName").value.trim(),
            industry: $("logoIndustry").value.trim(),
            keywords: $("logoKeywords").value.trim(),
          };

      try {
        const data = await apiRequest("/api/generate-logo-image", payload);
        logoPromptText.value = data.logo_prompt;
        logoPreview.src = `${data.url}?t=${Date.now()}`;
        logoPreview.classList.remove("hidden");
        setResultBox(logoOutput, "", `Image saved as ${data.filename}`);
      } catch (error) {
        setResultBox(logoOutput, "error", error.message);
      } finally {
        setButtonLoading(logoImageSubmit, false);
      }
    });

    const contentForm = $("contentForm");
    const contentSubmit = $("contentSubmit");
    const contentOutput = $("contentOutput");
    contentForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      setButtonLoading(contentSubmit, true, "Generating...");
      setResultBox(contentOutput, "loading", "Generating marketing content...");
      try {
        const context = getContext();
        const data = await apiRequest("/api/generate-content", {
          brand_description: $("brandDescription").value.trim(),
          tone: $("contentTone").value || context.tone,
          content_type: $("contentType").value,
          language: $("contentLanguage").value || context.language,
        });
        setResultBox(contentOutput, "", data.content);
      } catch (error) {
        setResultBox(contentOutput, "error", error.message);
      } finally {
        setButtonLoading(contentSubmit, false);
      }
    });

    const designForm = $("designForm");
    const designSubmit = $("designSubmit");
    const designOutput = $("designOutput");
    designForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      setButtonLoading(designSubmit, true, "Generating...");
      setResultBox(designOutput, "loading", "Building palette recommendations...");
      try {
        const context = getContext();
        const data = await apiRequest("/api/get-colors", {
          tone: $("designTone").value || context.tone,
          industry: $("designIndustry").value.trim() || context.industry,
        });
        setResultBox(designOutput, "", buildColorPalette(data));
      } catch (error) {
        setResultBox(designOutput, "error", error.message);
      } finally {
        setButtonLoading(designSubmit, false);
      }
    });

    const sentimentForm = $("sentimentForm");
    const sentimentSubmit = $("sentimentSubmit");
    const sentimentOutput = $("sentimentOutput");
    sentimentForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      setButtonLoading(sentimentSubmit, true, "Analyzing...");
      setResultBox(sentimentOutput, "loading", "Analyzing sentiment and tone alignment...");
      try {
        const context = getContext();
        const data = await apiRequest("/api/analyze-sentiment", {
          text: $("sentimentText").value.trim(),
          brand_tone: $("sentimentTone").value || context.tone,
        });

        const lines = [
          `Sentiment: ${data.sentiment}`,
          `Confidence: ${Math.round((data.confidence || 0) * 100)}%`,
          `Tone Alignment: ${data.tone_alignment || "n/a"}`,
        ];
        if (data.insights && data.insights.length) {
          lines.push("Insights:");
          data.insights.forEach((item) => lines.push(`- ${item}`));
        }
        if (data.rewrite) {
          lines.push("", "Suggested Rewrite:", data.rewrite);
        }
        setResultBox(sentimentOutput, "", lines.join("\n"));
      } catch (error) {
        setResultBox(sentimentOutput, "error", error.message);
      } finally {
        setButtonLoading(sentimentSubmit, false);
      }
    });

    const chatForm = $("chatForm");
    const chatSubmit = $("chatSubmit");
    const chatOutput = $("chatOutput");
    chatForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      setButtonLoading(chatSubmit, true, "Sending...");
      setResultBox(chatOutput, "loading", "Consulting IBM Granite...");
      try {
        const data = await apiRequest("/api/chat", {
          message: $("chatMessage").value.trim(),
        });
        setResultBox(chatOutput, "", data.reply);
      } catch (error) {
        setResultBox(chatOutput, "error", error.message);
      } finally {
        setButtonLoading(chatSubmit, false);
      }
    });

    const voiceForm = $("voiceForm");
    const voiceSubmit = $("voiceSubmit");
    const voiceOutput = $("voiceOutput");
    voiceForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const fileInput = $("voiceFile");
      if (!fileInput.files.length) {
        setResultBox(voiceOutput, "error", "Select an audio file first.");
        return;
      }

      const formData = new FormData();
      formData.append("audio_file", fileInput.files[0]);
      formData.append("language", mapLanguageToSpeechCode(getContext().language));

      setButtonLoading(voiceSubmit, true, "Transcribing...");
      setResultBox(voiceOutput, "loading", "Transcribing voice input...");
      try {
        const data = await apiRequest("/api/transcribe-voice", formData, true);
        $("chatMessage").value = data.transcript;
        setResultBox(voiceOutput, "", `Transcript: ${data.transcript}`);
      } catch (error) {
        setResultBox(voiceOutput, "error", error.message);
      } finally {
        setButtonLoading(voiceSubmit, false);
      }
    });
  }

  initThemeToggle();
  initLanguageSelector();
  if (page === "branding") {
    initBrandingForms();
  }
})();
