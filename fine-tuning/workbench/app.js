const byId = (id) => document.getElementById(id);
const state = { active: null, library: [] };

async function request(path, body) {
  const response = await fetch(path, body ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  } : {});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "요청을 처리할 수 없습니다.");
  return data;
}

function element(tag, text = "", className = "") {
  const el = document.createElement(tag);
  el.className = className;
  el.textContent = text;
  return el;
}

function card(row, selectable) {
  const article = element("article", "", "card");
  const heading = element("div", "", "case-heading");
  const left = element("div");
  if (selectable) {
    const check = document.createElement("input");
    check.type = "checkbox";
    check.value = row.id;
    check.checked = row.status !== "근거 보완";
    check.setAttribute("aria-label", row.title + " 선택");
    left.append(check);
  }
  left.append(element("h3", row.title));
  heading.append(left, element("span", row.status, "badge" + (row.status === "근거 보완" ? " pending" : "")));
  const details = element("dl", "", "details");
  for (const [label, value] of [
    ["앱 · ID", row.app + " · " + row.id], ["사전조건", row.precondition], ["절차", row.procedure], ["기대 결과", row.expected],
  ]) details.append(element("dt", label), element("dd", value));
  const evidence = element("details");
  evidence.append(element("summary", "원본 근거 · " + row.evidence.source + " / " + row.evidence.location),
    element("p", row.evidence.text));
  article.append(heading, details, evidence);
  return article;
}

function renderLibrary() {
  const term = byId("search").value.trim().toLocaleLowerCase();
  const rows = state.library.filter((r) => [r.id, r.app, r.title, r.procedure, r.expected].some((s) => s.toLocaleLowerCase().includes(term)));
  byId("case-list").replaceChildren(...(rows.length ? rows.map((r) => card(r, false)) :
    [element("p", term ? "검색 조건에 맞는 TC가 없습니다." : "등록한 TC가 여기에 표시됩니다.", "empty")]));
  byId("count").textContent = state.library.length ? String(state.library.length) : "";
}

async function openView(view) {
  for (const id of ["generate","library"]) byId(id).hidden = id !== view;
  for (const button of document.querySelectorAll("[data-view]")) {
    if (button.dataset.view === view) button.setAttribute("aria-current","page");
    else button.removeAttribute("aria-current");
  }
  if (view === "library") {
    try {
      state.library = (await request("/api/cases")).cases;
      renderLibrary();
    } catch (error) {
      byId("case-list").replaceChildren(element("p", error.message, "empty"));
    }
  }
}

function status(message, error=false) {
  byId("status").textContent = message;
  byId("status").classList.toggle("error", error);
}

function encoded(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error(file.name + " 파일을 읽을 수 없습니다."));
    reader.onload = () => resolve({name:file.name,data:String(reader.result).split(",",2)[1]});
    reader.readAsDataURL(file);
  });
}

document.querySelectorAll("[data-view]").forEach((button) => button.addEventListener("click", () => openView(button.dataset.view)));
byId("search").addEventListener("input",renderLibrary);
byId("design-form").addEventListener("submit",async (event) => {
  event.preventDefault();
  const files = [...byId("files").files];
  if (files.length > 5 || files.some((f) => f.size > 10*1024*1024)) {
    status("파일은 최대 5개이며 파일당 10 MiB까지 올릴 수 있습니다.",true);
    return;
  }
  state.active=null;
  byId("review").hidden=true;
  byId("generate-button").disabled=true;
  status("자료를 읽고 관련 근거를 찾는 중입니다.");
  try {
    state.active = await request("/api/design",{
      app:byId("app").value,focus:byId("focus").value,description:byId("description").value,
      files:await Promise.all(files.map(encoded)),
    });
    byId("summary").textContent = state.active.sources + "개 출처 · 근거 " + state.active.evidence +
      "개 · " + state.active.mode;
    byId("model-drafts").hidden = !state.active.proposed.length;
    byId("model-draft-list").replaceChildren(...state.active.proposed.map(
      (draft) => element("li", draft.evidence + " · " + draft.title)
    ));
    byId("draft-list").replaceChildren(...state.active.cases.map((r) => card(r,true)));
    byId("review").hidden=false;
    status("정제된 절차와 원본 근거를 확인한 후 등록할 TC를 선택하세요.");
  } catch (error) {
    status(error.message,true);
  } finally {
    byId("generate-button").disabled=false;
  }
});
byId("save").addEventListener("click",async () => {
  if (!state.active) return;
  const selected=[...document.querySelectorAll("#draft-list input:checked")].map((c)=>c.value);
  if (!selected.length) { status("등록할 TC를 선택하세요.",true); return; }
  byId("save").disabled=true;
  try {
    await request("/api/save",{run_id:state.active.run_id,case_ids:selected});
    await openView("library");
  } catch (error) {
    status(error.message,true);
  } finally {
    byId("save").disabled=false;
  }
});
request("/api/cases").then((data) => {
  state.library=data.cases;
  byId("count").textContent=state.library.length ? String(state.library.length) : "";
}).catch(()=>{});
