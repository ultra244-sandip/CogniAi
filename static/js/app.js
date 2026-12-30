let allProjects = [];
let currentFilter = "ALL";

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg, isError = false) {
  const toast = document.getElementById("toast");
  toast.textContent = msg;
  toast.style.background = isError ? "#8f1d2c" : "#14224f";
  toast.classList.remove("hidden");
  setTimeout(() => toast.classList.add("hidden"), 4000);
}

/* ---------------- Load Public Overview ---------------- */
const statusOf = (p) => String(p.status || "").toUpperCase();
const STATUS_RANK = { OPEN: 0, UPCOMING: 1, CLOSED: 2 };
async function loadOverview() {
  try {
    const res = await fetch("/api/public/overview");
    const data = await res.json();
    // OPEN first, then UPCOMING, then CLOSED (newest first inside each group)
    allProjects = (data.projects || []).slice().sort((x, y) =>
      (STATUS_RANK[statusOf(x)] ?? 3) - (STATUS_RANK[statusOf(y)] ?? 3));

    setStat("statOpen", data.stats.open_projects);
    setStat("statClosed", data.stats.closed_projects);
    setStat("statMembers", data.stats.workforce_members);
    setStat("statReviews", data.stats.community_reviews);
    document.getElementById("feedbackAvgBadge").textContent = `★ ${Number(data.stats.avg_rating).toFixed(1)}`;

    renderProjects();
    renderFeedbacks(data.feedbacks || []);
    populateOpenProjectsDropdown();
  } catch (err) {
    showToast("Failed to load live data.", true);
  }
}

function deadlineInfo(d, isOpen) {
  if (!d) return { text: "Not specified", cls: "" };
  const dt = new Date(String(d) + "T23:59:59");
  if (isNaN(dt)) return { text: escapeHtml(d), cls: "" };
  const text = dt.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  const days = Math.ceil((dt - new Date()) / 864e5);
  if (!isOpen) return { text, cls: "" };
  if (days < 0) return { text: `${text} · passed`, cls: "urgent" };
  if (days <= 7) return { text: `${text} · ${days}d left`, cls: "urgent" };
  return { text: `${text} · ${days}d left`, cls: "" };
}

function reqList(text) {
  const lines = String(text || "").split(/\r?\n/).map((l) => l.replace(/^[-•*]\s*/, "").trim()).filter(Boolean);
  if (!lines.length) return `<p class="muted">No extra requirements listed yet. Please contact us for details.</p>`;
  return `<ul>${lines.map((l) => `<li>${escapeHtml(l)}</li>`).join("")}</ul>`;
}

function renderProjects() {
  const container = document.getElementById("projectsList");
  const q = (document.getElementById("projectSearch")?.value || "").toLowerCase().trim();
  const filtered = allProjects.filter((p) => {
    const st = String(p.status).toUpperCase();
    if (currentFilter !== "ALL" && st !== currentFilter) return false;
    return !q || [p.title, p.category, p.description, p.id].some((v) => String(v || "").toLowerCase().includes(q));
  });

  if (!filtered.length) {
    container.innerHTML = `<div class="empty-state"><i class="fa-regular fa-folder-open" style="font-size:2rem;color:var(--gold)"></i><p style="margin-top:8px">No projects found.</p></div>`;
    return;
  }

  container.innerHTML = filtered.map((p, i) => {
    const st = statusOf(p);
    const isOpen = st === "OPEN";
    const isUpcoming = st === "UPCOMING";
    const dl = deadlineInfo(p.deadline, isOpen);
    const badge = isOpen ? ["badge-open", "OPEN"] : isUpcoming ? ["badge-upcoming", "UPCOMING"] : ["badge-closed", "CLOSED"];
    return `
      <article class="project-card ${isOpen ? "" : isUpcoming ? "is-upcoming" : "is-closed"}" style="--i:${i}">
        <div class="project-top">
          <h3>${escapeHtml(p.title)}</h3>
          <span class="${badge[0]}">${badge[1]}</span>
        </div>
        <div class="project-meta">
          <span class="meta-chip"><i class="fa-solid fa-hashtag"></i>${escapeHtml(p.id)}</span>
          <span class="meta-chip"><i class="fa-solid fa-user-tag"></i>${escapeHtml(p.category)}</span>
          <span class="meta-chip"><i class="fa-solid fa-coins"></i>${escapeHtml(p.payout || "—")}</span>
          <span class="meta-chip deadline ${dl.cls}"><i class="fa-regular fa-calendar"></i>Deadline: ${dl.text}</span>
        </div>
        <p class="project-desc">${escapeHtml(p.description)}</p>
        <div class="project-actions">
          <button type="button" class="req-toggle" aria-expanded="false"><span>View Full Requirements</span> <i class="fa-solid fa-chevron-down"></i></button>
          <button class="btn-apply-sm" ${isOpen ? `onclick="selectProjectForSubmission('${escapeHtml(p.id)}')"` : "disabled"}>
            ${isOpen ? 'Apply / Submit Work <i class="fa-solid fa-arrow-right"></i>' : isUpcoming ? '<i class="fa-regular fa-clock"></i> Opens Soon' : "Submissions Closed"}
          </button>
        </div>
        <div class="req-panel"><div class="req-inner"><div class="req-body"><h4>Full Requirements</h4>${reqList(p.requirements)}</div></div></div>
      </article>`;
  }).join("");
}

function populateOpenProjectsDropdown() {
  const select = document.getElementById("subProjectSelect");
  const openProjects = allProjects.filter((p) => String(p.status).toUpperCase() === "OPEN");
  select.innerHTML = `<option value="">-- Choose an OPEN project --</option>` +
    openProjects.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.title)} (${escapeHtml(p.id)})</option>`).join("");
}

window.selectProjectForSubmission = function (projectId) {
  const select = document.getElementById("subProjectSelect");
  select.value = projectId;
  document.getElementById("submission").scrollIntoView({ behavior: "smooth", block: "center" });
  select.focus();
};

function renderFeedbacks(feedbacks) {
  const list = document.getElementById("feedbackList");
  if (!feedbacks.length) {
    list.innerHTML = `<p class="muted">No feedback yet. Be the first!</p>`;
    return;
  }
  list.innerHTML = feedbacks.map((f, i) => {
    const n = Math.min(5, Math.max(1, Number(f.rating || 5)));
    const initial = escapeHtml(String(f.name || "?").trim().charAt(0).toUpperCase() || "?");
    return `
      <div class="fb-card" style="--i:${i}">
        <div class="fb-avatar">${initial}</div>
        <div>
          <div class="fb-head"><strong>${escapeHtml(f.name)} <span class="muted">· ${escapeHtml(f.role)}</span></strong>
            <span class="fb-stars">${"★".repeat(n)}${"☆".repeat(5 - n)}</span></div>
          <p class="fb-msg">${escapeHtml(f.message)}</p>
        </div>
      </div>`;
  }).join("");
}

/* ---------------- Filter Buttons ---------------- */
document.querySelectorAll(".filter-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentFilter = btn.dataset.filter;
    renderProjects();
  });
});

/* ---------------- Modals & Conditional 'Others' Field ---------------- */
const enrollModal = document.getElementById("enrollModal");
const adminModal = document.getElementById("adminModal");

document.querySelectorAll("[data-open]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    document.getElementById("navLinks").classList.remove("open");
    document.getElementById(btn.dataset.open).classList.remove("hidden");
    if (btn.dataset.open === "adminModal") await checkAdminSession();
  });
});

document.querySelectorAll(".close-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.getElementById(btn.dataset.close).classList.add("hidden");
  });
});

// Toggle 'Others' specification input
const othersCheckbox = document.getElementById("roleOthersCheckbox");
const otherRoleWrapper = document.getElementById("otherRoleWrapper");
const otherRoleInput = document.getElementById("otherRoleInput");

othersCheckbox.addEventListener("change", () => {
  if (othersCheckbox.checked) {
    otherRoleWrapper.classList.remove("hidden");
    otherRoleInput.required = true;
  } else {
    otherRoleWrapper.classList.add("hidden");
    otherRoleInput.required = false;
    otherRoleInput.value = "";
  }
});

/* ---------------- Form Submissions ---------------- */
document.getElementById("enrollForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(e.target);
  const res = await fetch("/api/enroll", { method: "POST", body: formData });
  const data = await res.json();
  if (!res.ok) return showToast(data.error || "Enrollment failed.", true);

  showToast(data.message);
  e.target.reset();
  otherRoleWrapper.classList.add("hidden");
  enrollModal.classList.add("hidden");
  loadOverview();
});

document.getElementById("jobSubmissionForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(e.target);
  const res = await fetch("/api/submit-job", { method: "POST", body: formData });
  const data = await res.json();
  if (!res.ok) return showToast(data.error || "Submission failed.", true);

  showToast(data.message);
  e.target.reset();
});

document.getElementById("feedbackForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    name: document.getElementById("fbName").value,
    role: document.getElementById("fbRole").value || "Workforce Member",
    rating: Number(document.getElementById("fbRating").value),
    message: document.getElementById("fbMessage").value,
  };
  const res = await fetch("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) return showToast(data.error || "Failed to post feedback.", true);

  showToast(data.message);
  e.target.reset();
  loadOverview();
});

/* ---------------- Admin Portal Logic ---------------- */
async function checkAdminSession() {
  const res = await fetch("/api/admin/session");
  const data = await res.json();
  if (data.authenticated) {
    document.getElementById("adminLoginForm").classList.add("hidden");
    document.getElementById("adminDashboardView").classList.remove("hidden");
    loadAdminDashboard();
  } else {
    document.getElementById("adminLoginForm").classList.remove("hidden");
    document.getElementById("adminDashboardView").classList.add("hidden");
  }
}

document.getElementById("adminLoginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch("/api/admin/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: document.getElementById("adminEmailInput").value,
      password: document.getElementById("adminPasswordInput").value,
    }),
  });
  const data = await res.json();
  if (!res.ok) return showToast(data.error || "Login failed.", true);

  showToast("Welcome back, Admin.");
  e.target.reset();
  checkAdminSession();
});

document.getElementById("adminLogoutBtn").addEventListener("click", async () => {
  await fetch("/api/admin/logout", { method: "POST" });
  showToast("Logged out securely.");
  checkAdminSession();
});

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".admin-tab-content").forEach((t) => t.classList.add("hidden"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.tab).classList.remove("hidden");
  });
});

let adminProjects = [];
let editingProjectId = null;

async function loadAdminDashboard() {
  const res = await fetch("/api/admin/dashboard");
  if (!res.ok) return;
  const data = await res.json();
  adminProjects = data.projects;

  // Projects Table
  document.getElementById("adminProjectsTable").innerHTML = `
    <table>
      <thead><tr><th>ID</th><th>Title</th><th>Role</th><th>Deadline</th><th>Status</th><th>Action</th></tr></thead>
      <tbody>
        ${data.projects.map((p) => {
          const st = statusOf(p);
          const isOpen = st === "OPEN";
          const badgeCls = isOpen ? "badge-open" : st === "UPCOMING" ? "badge-upcoming" : "badge-closed";
          const mainBtn = st === "UPCOMING"
            ? `<button class="btn-apply-sm" onclick="toggleProject('${escapeHtml(p.id)}', 'OPEN')"><i class="fa-solid fa-play"></i> Start / Open</button>`
            : `<button class="btn-apply-sm" onclick="toggleProject('${escapeHtml(p.id)}', '${isOpen ? "CLOSED" : "OPEN"}')">Set ${isOpen ? "CLOSED" : "OPEN"}</button>`;
          return `<tr>
            <td>${escapeHtml(p.id)}</td>
            <td>${escapeHtml(p.title)}</td>
            <td>${escapeHtml(p.category)}</td>
            <td>${escapeHtml(p.deadline || "—")}</td>
            <td><span class="${badgeCls}">${escapeHtml(p.status)}</span></td>
            <td>
              <div class="row-actions">
                <button class="btn-edit-sm" onclick="editProject('${escapeHtml(p.id)}')"><i class="fa-solid fa-pen"></i> Edit</button>
                ${mainBtn}
                <button class="btn-danger-sm" onclick="deleteProject('${escapeHtml(p.id)}')"><i class="fa-solid fa-trash"></i> Delete</button>
              </div>
            </td>
          </tr>`;
        }).join("")}
      </tbody>
    </table>`;

  // Enrollments Table
  document.getElementById("adminEnrollmentsTable").innerHTML = `
    <table>
      <thead><tr><th>Date/Time (IST)</th><th>Name & Contact</th><th>Roles & Languages</th><th>Resume</th><th>Reply</th></tr></thead>
      <tbody>
        ${data.enrollments.map((e) => `
          <tr>
            <td>${escapeHtml(e.timestamp_ist)}</td>
            <td><strong>${escapeHtml(e.full_name)}</strong><br/>${escapeHtml(e.email)}<br/>${escapeHtml(e.phone)}</td>
            <td>${escapeHtml(e.roles || "—")}${e.other_role_details ? ` <em>(${escapeHtml(e.other_role_details)})</em>` : ""}<br/><strong>Lang:</strong> ${escapeHtml(e.languages)}</td>
            <td>
              ${e.resume_file_url ? `<a href="${escapeHtml(e.resume_file_url)}" target="_blank">Drive File</a>` : ""}
              ${e.resume_drive_link ? `<br/><a href="${escapeHtml(e.resume_drive_link)}" target="_blank">Drive Link</a>` : ""}
              ${!e.resume_file_url && !e.resume_drive_link ? "Optional / None" : ""}
            </td>
            <td><button class="btn-apply-sm" onclick="replyToUser('${escapeHtml(e.email)}', '${escapeHtml(e.full_name)}')">Email Reply</button></td>
          </tr>`).join("")}
      </tbody>
    </table>`;

  // Submissions Table
  document.getElementById("adminSubmissionsTable").innerHTML = `
    <table>
      <thead><tr><th>Date/Time (IST)</th><th>Project</th><th>Applicant</th><th>Deliverables</th><th>Optional Info</th><th>UPI ID</th></tr></thead>
      <tbody>
        ${data.submissions.map((s) => `
          <tr>
            <td>${escapeHtml(s.timestamp_ist)}</td>
            <td><strong>${escapeHtml(s.project_title)}</strong> (${escapeHtml(s.project_id)})</td>
            <td>${escapeHtml(s.applicant_name)}<br/>${escapeHtml(s.applicant_email)}</td>
            <td>
              ${s.submission_file_url ? `<a href="${escapeHtml(s.submission_file_url)}" target="_blank">Uploaded File</a><br/>` : ""}
              ${s.submission_doc_link ? `<a href="${escapeHtml(s.submission_doc_link)}" target="_blank">Doc/Drive Link</a>` : ""}
            </td>
            <td>
              ${s.portfolio_link ? `<a href="${escapeHtml(s.portfolio_link)}" target="_blank">Portfolio</a><br/>` : ""}
              ${escapeHtml(s.summary_note || "—")}
            </td>
            <td>${escapeHtml(s.upi_id || "—")}</td>
          </tr>`).join("")}
      </tbody>
    </table>`;

  // Feedbacks Table
  document.getElementById("adminFeedbacksTable").innerHTML = `
    <table>
      <thead><tr><th>Date/Time</th><th>Name</th><th>Rating</th><th>Message</th><th>Action</th></tr></thead>
      <tbody>
        ${data.feedbacks.map((f) => `
          <tr>
            <td>${escapeHtml(f.timestamp_ist)}</td>
            <td>${escapeHtml(f.name)} (${escapeHtml(f.role)})</td>
            <td>${escapeHtml(f.rating)} ★</td>
            <td>${escapeHtml(f.message)}</td>
            <td><button class="btn-danger-sm" onclick="deleteFeedback('${escapeHtml(f.feedback_id)}')">Delete</button></td>
          </tr>`).join("")}
      </tbody>
    </table>`;

  // Audit Logs Table
  document.getElementById("adminAuditLogsTable").innerHTML = `
    <table>
      <thead><tr><th>Timestamp (IST)</th><th>Actor</th><th>Action</th><th>Details</th></tr></thead>
      <tbody>
        ${data.audit_logs.map((l) => `
          <tr>
            <td>${escapeHtml(l.timestamp_ist)}</td>
            <td>${escapeHtml(l.actor)}</td>
            <td><strong>${escapeHtml(l.action)}</strong></td>
            <td>${escapeHtml(l.details)}</td>
          </tr>`).join("")}
      </tbody>
    </table>`;
}

const projectForm = document.getElementById("addProjectForm");

function resetProjectForm() {
  editingProjectId = null;
  projectForm.reset();
  projectForm.classList.remove("editing");
  document.getElementById("projFormTitle").textContent = "Publish New Project";
  document.getElementById("projSubmitBtn").innerHTML = '<i class="fa-solid fa-plus"></i> Add Project';
  document.getElementById("projCancelEdit").classList.add("hidden");
}

window.editProject = function (id) {
  const p = adminProjects.find((x) => String(x.id) === String(id));
  if (!p) return showToast("Project not found. Refresh and try again.", true);
  editingProjectId = p.id;
  document.getElementById("newProjTitle").value = p.title || "";
  document.getElementById("newProjCategory").value = p.category || "";
  document.getElementById("newProjPayout").value = p.payout || "";
  document.getElementById("newProjStatus").value = ["OPEN", "UPCOMING", "CLOSED"].includes(statusOf(p)) ? statusOf(p) : "OPEN";
  document.getElementById("newProjDeadline").value = p.deadline || "";
  document.getElementById("newProjDesc").value = p.description || "";
  document.getElementById("newProjReq").value = p.requirements || "";
  projectForm.classList.add("editing");
  document.getElementById("projFormTitle").textContent = `Edit Project ${p.id}`;
  document.getElementById("projSubmitBtn").innerHTML = '<i class="fa-solid fa-floppy-disk"></i> Save Changes';
  document.getElementById("projCancelEdit").classList.remove("hidden");
  projectForm.scrollIntoView({ behavior: "smooth", block: "center" });
  document.getElementById("newProjTitle").focus({ preventScroll: true });
};

document.getElementById("projCancelEdit").addEventListener("click", resetProjectForm);

projectForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = JSON.stringify({
    title: document.getElementById("newProjTitle").value,
    category: document.getElementById("newProjCategory").value,
    payout: document.getElementById("newProjPayout").value,
    status: document.getElementById("newProjStatus").value,
    description: document.getElementById("newProjDesc").value,
    deadline: document.getElementById("newProjDeadline").value,
    requirements: document.getElementById("newProjReq").value,
  });
  const editing = editingProjectId;
  const res = await fetch(editing ? `/api/admin/projects/${editing}` : "/api/admin/projects", {
    method: editing ? "PATCH" : "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });
  const data = await res.json();
  if (!res.ok) return showToast(data.error, true);

  showToast(editing ? `${editing} updated.` : "Project saved to Google Sheet!");
  resetProjectForm();
  loadAdminDashboard();
  loadOverview();
});

window.deleteProject = async function (id) {
  const p = adminProjects.find((x) => String(x.id) === String(id));
  const name = p ? `${p.id} - ${p.title}` : id;
  if (!confirm(`Delete project "${name}"?\n\nThis cannot be undone. Past applications stay saved in the Job_Submissions sheet.`)) return;
  const res = await fetch(`/api/admin/projects/${id}`, { method: "DELETE" });
  const data = await res.json();
  if (!res.ok) return showToast(data.error, true);
  if (editingProjectId === id) resetProjectForm();
  showToast(data.message);
  loadAdminDashboard();
  loadOverview();
};

window.toggleProject = async function (id, newStatus) {
  const res = await fetch(`/api/admin/projects/${id}/toggle`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: newStatus }),
  });
  const data = await res.json();
  if (res.ok) {
    showToast(data.message);
    loadAdminDashboard();
    loadOverview();
  }
};

window.deleteFeedback = async function (id) {
  const res = await fetch(`/api/admin/feedback/${id}`, { method: "DELETE" });
  if (res.ok) {
    showToast("Feedback deleted.");
    loadAdminDashboard();
    loadOverview();
  }
};

window.replyToUser = async function (email, name) {
  const msg = prompt(`Write your email reply to ${name} (${email}):`);
  if (!msg) return;
  const res = await fetch("/api/admin/reply-email", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      to_email: email,
      subject: "Update from Cogni. Ai Workforce",
      body: msg,
    }),
  });
  const data = await res.json();
  showToast(data.message || data.error, !res.ok);
};

document.getElementById("runAuditBtn").addEventListener("click", async () => {
  showToast("Generating 30-day Audit Report...");
  const res = await fetch("/api/admin/audit-report", { method: "POST" });
  const data = await res.json();
  if (!res.ok) return showToast(data.error || "Audit failed.", true);

  const s = data.summary;
  const box = document.getElementById("auditResultBox");
  box.innerHTML = `
    <strong>Audit Report Generated (${escapeHtml(s.period)})</strong><br/>
    Enrollments (30d): ${s.new_enrollments} | Submissions (30d): ${s.new_submissions} | Feedbacks: ${s.new_feedbacks} (Avg ${s.avg_rating}★)<br/>
    Drive File: <a href="${escapeHtml(s.drive_url)}" target="_blank">${escapeHtml(s.filename)}</a>
  `;
  box.classList.remove("hidden");
  showToast(data.message);
  loadAdminDashboard();
});


/* ================= UI polish: stats, stars, search, menu, reveal ================= */
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function setStat(id, value) {
  const el = document.getElementById(id);
  if (!el) return;
  const target = Number(value) || 0;
  const from = Number(el.dataset.v || 0);
  el.dataset.v = target;
  if (reduceMotion || from === target) { el.textContent = target; return; }
  const t0 = performance.now();
  (function tick(t) {
    const k = Math.min(1, (t - t0) / 900);
    el.textContent = Math.round(from + (target - from) * (1 - Math.pow(1 - k, 3)));
    if (k < 1) requestAnimationFrame(tick);
  })(t0);
}

// Search + "View Full Requirements" toggle (event delegation)
document.getElementById("projectSearch").addEventListener("input", renderProjects);
document.getElementById("projectsList").addEventListener("click", (e) => {
  const btn = e.target.closest(".req-toggle");
  if (!btn) return;
  const card = btn.closest(".project-card");
  const open = card.classList.toggle("open-req");
  btn.setAttribute("aria-expanded", open);
  btn.querySelector("span").textContent = open ? "Hide Requirements" : "View Full Requirements";
});

// Interactive star picker
const STAR_WORDS = ["", "Needs work", "Fair", "Average", "Good", "Excellent"];
const starPicker = document.getElementById("starPicker");
const fbRating = document.getElementById("fbRating");
function paintStars(n) {
  starPicker.querySelectorAll("button").forEach((b, i) => b.classList.toggle("on", i < n));
  starPicker.querySelector(".star-label").textContent = STAR_WORDS[n] || "";
}
starPicker.innerHTML = [1, 2, 3, 4, 5].map((n) => `<button type="button" data-n="${n}" aria-label="${n} star">★</button>`).join("") + '<span class="star-label"></span>';
starPicker.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { fbRating.value = b.dataset.n; paintStars(+b.dataset.n); } });
starPicker.addEventListener("mouseover", (e) => { const b = e.target.closest("button"); if (b) paintStars(+b.dataset.n); });
starPicker.addEventListener("mouseleave", () => paintStars(+fbRating.value));
document.getElementById("feedbackForm").addEventListener("reset", () => setTimeout(() => paintStars(5), 0));
paintStars(5);

// Mobile menu, navbar shadow, active-section highlight
const navLinks = document.getElementById("navLinks");
document.getElementById("burger").addEventListener("click", () => navLinks.classList.toggle("open"));
navLinks.querySelectorAll("a").forEach((a) => a.addEventListener("click", () => navLinks.classList.remove("open")));
window.addEventListener("scroll", () => document.getElementById("navbar").classList.toggle("scrolled", window.scrollY > 10), { passive: true });
const spy = new IntersectionObserver((entries) => entries.forEach((en) => {
  if (en.isIntersecting) navLinks.querySelectorAll("a.nl").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#" + en.target.id));
}), { rootMargin: "-45% 0px -50% 0px" });
["overview", "jobs", "feedback", "how", "about"].forEach((id) => { const el = document.getElementById(id); if (el) spy.observe(el); });

// Scroll reveal
const revealer = new IntersectionObserver((entries) => entries.forEach((en) => {
  if (en.isIntersecting) { en.target.classList.add("in"); revealer.unobserve(en.target); }
}), { threshold: 0.12 });
document.querySelectorAll(".reveal").forEach((el) => revealer.observe(el));

// Close modals with Esc / backdrop click
document.addEventListener("keydown", (e) => { if (e.key === "Escape") document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden")); });
document.querySelectorAll(".modal").forEach((m) => m.addEventListener("mousedown", (e) => { if (e.target === m) m.classList.add("hidden"); }));

// Loading state + double-submit protection for every form
let pendingFetches = 0;
const _fetch = window.fetch.bind(window);
window.fetch = (...args) => {
  pendingFetches++;
  return _fetch(...args).finally(() => {
    if (--pendingFetches === 0) document.querySelectorAll("button.loading").forEach((b) => { b.disabled = false; b.classList.remove("loading"); });
  });
};
document.addEventListener("submit", (e) => {
  const b = e.target.querySelector('button[type="submit"]');
  if (!b) return;
  if (b.disabled) { e.preventDefault(); e.stopImmediatePropagation(); return; }
  b.classList.add("loading");
  setTimeout(() => { b.disabled = true; }, 0);
}, true);


/* ================= Dark / Light switch ================= */
const themeBtn = document.getElementById("themeToggle");
function applyTheme(t, save = true) {
  document.documentElement.classList.add("theme-switching");
  document.documentElement.setAttribute("data-theme", t);
  themeBtn.setAttribute("aria-checked", String(t === "light"));
  themeBtn.title = t === "light" ? "Switch to dark mode" : "Switch to light mode";
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = t === "light" ? "#eef1f6" : "#060a17";
  if (save) { try { localStorage.setItem("cogni-theme", t); } catch (e) {} }
  setTimeout(() => document.documentElement.classList.remove("theme-switching"), 450);
}
applyTheme(document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark", false);
themeBtn.addEventListener("click", () => applyTheme(document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light"));

/* ================= Language multi-select dropdown ================= */
const LANGUAGES = ["English", "Assamese", "Bengali", "Bhojpuri", "Bodo", "Dogri", "Gujarati", "Hindi", "Kannada", "Kashmiri", "Konkani", "Maithili", "Malayalam", "Manipuri (Meitei)", "Marathi", "Nepali", "Odia", "Punjabi", "Rajasthani", "Sanskrit", "Santali", "Sindhi", "Tamil", "Telugu", "Tulu", "Urdu"];
(function initLanguageSelect() {
  const root = document.getElementById("langSelect");
  const trigger = document.getElementById("langTrigger");
  const panel = document.getElementById("langPanel");
  const list = document.getElementById("langList");
  const search = document.getElementById("langSearch");
  const valueBox = document.getElementById("langValue");
  const count = document.getElementById("langCount");
  list.innerHTML = LANGUAGES.map((l) => `<label class="ms-option"><input type="checkbox" name="languages" value="${l}" /><span>${l}</span></label>`).join("") + '<p class="ms-empty hidden" id="langEmpty">No matching language</p>';
  const empty = document.getElementById("langEmpty");
  const boxes = () => [...list.querySelectorAll("input")];
  const selected = () => boxes().filter((b) => b.checked).map((b) => b.value);

  function render() {
    const sel = selected();
    count.textContent = `${sel.length} selected`;
    valueBox.innerHTML = sel.length
      ? sel.slice(0, 3).map((v) => `<span class="ms-tag">${v}</span>`).join("") + (sel.length > 3 ? `<span class="ms-tag more">+${sel.length - 3} more</span>` : "")
      : '<span class="ms-placeholder">Select one or more languages</span>';
    root.classList.remove("invalid");
  }
  function setOpen(open) {
    panel.classList.toggle("hidden", !open);
    trigger.setAttribute("aria-expanded", String(open));
    root.classList.toggle("open", open);
    if (open) { setTimeout(() => { search.focus({ preventScroll: true }); panel.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, 30); }
  }
  trigger.addEventListener("click", () => setOpen(panel.classList.contains("hidden")));
  list.addEventListener("change", render);
  search.addEventListener("input", () => {
    const q = search.value.toLowerCase().trim();
    let shown = 0;
    list.querySelectorAll(".ms-option").forEach((o) => { const ok = o.textContent.toLowerCase().includes(q); o.classList.toggle("hidden", !ok); if (ok) shown++; });
    empty.classList.toggle("hidden", shown > 0);
  });
  search.addEventListener("keydown", (e) => { if (e.key === "Enter") e.preventDefault(); });
  document.getElementById("langClear").addEventListener("click", () => { boxes().forEach((b) => (b.checked = false)); render(); });
  document.addEventListener("click", (e) => { if (!root.contains(e.target)) setOpen(false); });
  root.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.classList.contains("hidden")) { e.stopPropagation(); setOpen(false); trigger.focus(); }
  });
  document.getElementById("enrollForm").addEventListener("reset", () => setTimeout(() => { render(); setOpen(false); }, 0));
  // at least one language is mandatory (runs before the loading-state listener)
  window.addEventListener("submit", (e) => {
    if (e.target.id !== "enrollForm" || selected().length) return;
    e.preventDefault(); e.stopImmediatePropagation();
    root.classList.add("invalid"); setOpen(true);
    showToast("Please select at least one language.", true);
  }, true);
  render();
})();

loadOverview();
