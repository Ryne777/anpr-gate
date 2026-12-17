"use strict";

const DECISION_LABELS = {
  opened: "Открыто",
  denied: "Отказ",
  manual_open: "Ручное открытие",
};

const REASON_LABELS = {
  not_found: "Не найден",
  expired: "Истёк срок",
  low_confidence: "Низкая уверенность",
};

function decisionLabel(value) {
  return DECISION_LABELS[value] || value || "—";
}

function reasonLabel(value) {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  return REASON_LABELS[value] || value;
}

function emptyCell(value) {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  return value;
}

function cell(text) {
  const td = document.createElement("td");
  td.textContent = text;
  return td;
}

async function apiRequest(url, options) {
  const response = await fetch(url, options);
  if (response.status === 401) {
    window.location.href = "/login";
    const error = new Error("unauthorized");
    error.name = "UnauthorizedError";
    throw error;
  }
  return response;
}

function isUnauthorized(error) {
  return Boolean(error) && error.name === "UnauthorizedError";
}

async function readDetail(response, fallback) {
  try {
    const data = await response.json();
    if (data && typeof data.detail === "string" && data.detail) {
      return data.detail;
    }
  } catch (error) {
    // тело ответа не JSON — показываем запасной текст
  }
  return fallback;
}

function setupLogin() {
  const form = document.getElementById("login-form");
  const passwordInput = document.getElementById("password");
  const errorBox = document.getElementById("login-error");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorBox.hidden = true;
    errorBox.textContent = "";
    try {
      const response = await fetch("/api/login", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({password: passwordInput.value}),
      });
      if (response.ok) {
        window.location.href = "/";
        return;
      }
      errorBox.textContent =
        response.status === 401 ? "Неверный пароль" : "Не удалось выполнить вход";
      errorBox.hidden = false;
    } catch (error) {
      errorBox.textContent = "Не удалось выполнить вход";
      errorBox.hidden = false;
    }
  });
}

function setupLogout() {
  const button = document.getElementById("logout");
  if (!button) {
    return;
  }
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await fetch("/api/logout", {method: "POST"});
    } catch (error) {
      // даже при сбое переходим на страницу входа
    }
    window.location.href = "/login";
  });
}

function renderEvents(events) {
  const tbody = document.getElementById("events-body");
  const rows = events.map((event) => {
    const tr = document.createElement("tr");
    tr.appendChild(cell(new Date(event.created_at).toLocaleString("ru-RU")));
    tr.appendChild(cell(event.plate_normalized || event.plate_raw || "—"));
    tr.appendChild(cell(decisionLabel(event.decision)));
    tr.appendChild(cell(reasonLabel(event.reason)));
    const photoCell = document.createElement("td");
    if (event.photo_path) {
      const link = document.createElement("a");
      link.href = "/photos/" + event.photo_path;
      link.textContent = "Фото";
      link.target = "_blank";
      link.rel = "noopener";
      photoCell.appendChild(link);
    } else {
      photoCell.textContent = "—";
    }
    tr.appendChild(photoCell);
    return tr;
  });
  tbody.replaceChildren(...rows);
}

async function loadEvents() {
  const response = await apiRequest("/api/events?limit=50");
  if (!response.ok) {
    return;
  }
  renderEvents(await response.json());
}

function startEventsPolling() {
  const refresh = () => {
    loadEvents().catch(() => {});
  };
  refresh();
  window.setInterval(refresh, 2000);
}

function setupManualOpen() {
  const button = document.getElementById("manual-open");
  const status = document.getElementById("manual-open-status");

  button.addEventListener("click", async () => {
    button.disabled = true;
    status.textContent = "";
    try {
      const response = await apiRequest("/api/gate/open", {method: "POST"});
      if (response.ok) {
        const data = await response.json().catch(() => ({}));
        const detail = data && data.detail ? data.detail : "";
        if (data && data.ok === false) {
          status.textContent = detail || "Шлагбаум не открылся";
        } else {
          status.textContent = detail || "Шлагбаум открыт";
        }
        await loadEvents().catch(() => {});
      } else {
        status.textContent = await readDetail(
          response,
          "Не удалось открыть шлагбаум"
        );
      }
    } catch (error) {
      if (!isUnauthorized(error)) {
        status.textContent = "Не удалось открыть шлагбаум";
      }
    } finally {
      button.disabled = false;
    }
  });
}

function renderImportReport(container, report) {
  container.replaceChildren();
  const errors = Array.isArray(report.errors) ? report.errors : [];
  const summary = document.createElement("p");
  summary.textContent =
    "Добавлено: " + report.added +
    ", дубликатов: " + report.duplicates +
    ", ошибок: " + errors.length;
  container.appendChild(summary);
  if (errors.length > 0) {
    const list = document.createElement("ul");
    for (const item of errors) {
      const li = document.createElement("li");
      li.textContent = "Строка " + item.line + ": " + item.message;
      list.appendChild(li);
    }
    container.appendChild(list);
  }
}

function setupPermits() {
  const form = document.getElementById("permit-form");
  const status = document.getElementById("permit-status");
  const importForm = document.getElementById("import-form");
  const importFile = document.getElementById("import-file");
  const importReport = document.getElementById("import-report");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const payload = {
      plate: String(data.get("plate") || "").trim(),
      valid_from: String(data.get("valid_from") || "") || null,
      valid_until: String(data.get("valid_until") || "") || null,
      note: String(data.get("note") || "").trim() || null,
    };
    try {
      const response = await apiRequest("/api/permits", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      if (response.ok) {
        status.textContent = "Пропуск добавлен";
        form.reset();
        await loadPermits();
      } else {
        status.textContent = await readDetail(
          response,
          "Не удалось добавить пропуск"
        );
      }
    } catch (error) {
      if (!isUnauthorized(error)) {
        status.textContent = "Не удалось добавить пропуск";
      }
    }
  });

  importForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!importFile.files || importFile.files.length === 0) {
      importReport.textContent = "Выберите CSV-файл";
      return;
    }
    const data = new FormData();
    data.append("file", importFile.files[0]);
    try {
      const response = await apiRequest("/api/permits/import", {
        method: "POST",
        body: data,
      });
      if (!response.ok) {
        importReport.textContent = await readDetail(
          response,
          "Не удалось импортировать CSV"
        );
        return;
      }
      renderImportReport(importReport, await response.json());
      importForm.reset();
      await loadPermits();
    } catch (error) {
      if (!isUnauthorized(error)) {
        importReport.textContent = "Не удалось импортировать CSV";
      }
    }
  });

  loadPermits().catch(() => {});
}

async function loadPermits() {
  const response = await apiRequest("/api/permits");
  if (!response.ok) {
    return;
  }
  const permits = await response.json();
  const tbody = document.getElementById("permits-body");
  tbody.replaceChildren(...permits.map(buildPermitRow));
}

function buildPermitRow(permit) {
  const tr = document.createElement("tr");
  tr.appendChild(cell(permit.plate_normalized));
  tr.appendChild(cell(emptyCell(permit.valid_from)));
  tr.appendChild(cell(emptyCell(permit.valid_until)));
  tr.appendChild(cell(emptyCell(permit.note)));

  const actions = document.createElement("td");
  actions.className = "actions";

  const editButton = document.createElement("button");
  editButton.type = "button";
  editButton.textContent = "Изменить";
  editButton.addEventListener("click", () => {
    editPermit(permit).catch(() => {});
  });

  const deleteButton = document.createElement("button");
  deleteButton.type = "button";
  deleteButton.className = "danger";
  deleteButton.textContent = "Удалить";
  deleteButton.addEventListener("click", () => {
    deletePermit(permit).catch(() => {});
  });

  actions.append(editButton, deleteButton);
  tr.appendChild(actions);
  return tr;
}

async function editPermit(permit) {
  const status = document.getElementById("permit-status");
  const plate = window.prompt("Номер пропуска", permit.plate_normalized);
  if (plate === null) {
    return;
  }
  const validFrom = window.prompt(
    "Действует с (ГГГГ-ММ-ДД)",
    permit.valid_from || ""
  );
  if (validFrom === null) {
    return;
  }
  const validUntil = window.prompt(
    "Действует по (ГГГГ-ММ-ДД)",
    permit.valid_until || ""
  );
  if (validUntil === null) {
    return;
  }
  const note = window.prompt("Примечание", permit.note || "");
  if (note === null) {
    return;
  }
  const payload = {
    plate: plate.trim(),
    valid_from: validFrom.trim() || null,
    valid_until: validUntil.trim() || null,
    note: note.trim() || null,
  };
  try {
    const response = await apiRequest("/api/permits/" + permit.id, {
      method: "PATCH",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    if (response.ok) {
      status.textContent = "Пропуск изменён";
      await loadPermits();
    } else {
      status.textContent = await readDetail(
        response,
        "Не удалось изменить пропуск"
      );
    }
  } catch (error) {
    if (!isUnauthorized(error)) {
      status.textContent = "Не удалось изменить пропуск";
    }
  }
}

async function deletePermit(permit) {
  const status = document.getElementById("permit-status");
  const confirmed = window.confirm(
    "Удалить пропуск " + permit.plate_normalized + "?"
  );
  if (!confirmed) {
    return;
  }
  try {
    const response = await apiRequest("/api/permits/" + permit.id, {
      method: "DELETE",
    });
    if (response.ok) {
      status.textContent = "Пропуск удалён";
      await loadPermits();
    } else {
      status.textContent = await readDetail(
        response,
        "Не удалось удалить пропуск"
      );
    }
  } catch (error) {
    if (!isUnauthorized(error)) {
      status.textContent = "Не удалось удалить пропуск";
    }
  }
}

(function init() {
  setupLogout();
  const page = document.body.dataset.page;
  if (page === "login") {
    setupLogin();
  } else if (page === "dashboard") {
    setupManualOpen();
    startEventsPolling();
  } else if (page === "permits") {
    setupPermits();
  }
})();
